"""Voice (Kokoro, Apache 2.0, runs on this computer) and sound effects, mixed and laid under a finished reel."""
import os, re, subprocess
from pathlib import Path
import numpy as np
SR = 48000
ROOT = Path(__file__).resolve().parent.parent
MODELS = Path(os.environ.get("JOBREELS_VOICE", ROOT / "voice"))
SFX = ROOT / "studio"
_k = None
_said = {}


def tts(text, voice, room):
    """Speaks a line. It is sped up a little, never past 1.18x, when it wouldn't fit its scene."""
    global _k
    text = re.sub(r"(\d)\s*-\s*(\d)", r"\1 to \2", text)      # "0-2 years" is said "0 to 2 years"
    if _k is None:
        from kokoro_onnx import Kokoro
        _k = Kokoro(str(MODELS / "kokoro-v1.0.onnx"), str(MODELS / "voices-v1.0.bin"))
    for speed in (1.0, 1.06, 1.12, 1.18):
        if (text, voice, speed) not in _said:
            a, sr = _k.create(text, voice=voice, speed=speed, lang="en-us")
            on = np.flatnonzero(np.abs(a) > .012); _said[text, voice, speed] = a[max(0, on[0] - 240):on[-1] + 1200], sr
        a, sr = _said[text, voice, speed]
        if len(a) / sr <= room: break
    x = np.interp(np.arange(int(len(a) * SR / sr)) * sr / SR, np.arange(len(a)), a)
    f = min(480, len(x) // 4); x[:f] *= np.linspace(0, 1, f); x[-f:] *= np.linspace(1, 0, f)
    return x / np.sqrt(np.mean(x[np.abs(x) > .02] ** 2)) * .13, speed, len(a) / sr <= room


def load(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"], check=True, capture_output=True).stdout
    a = np.frombuffer(raw, "<f4").astype(float); on = np.flatnonzero(np.abs(a) > .15 * np.abs(a).max())
    return a[max(0, on[0] - 240):] / np.abs(a).max()      # starts on the hit, so it lands with the picture


def effects(kind, keyword="LINK", rows=5):
    if kind == "badge":
        k = 12.6; send = k + .08 * len(keyword) + .12
        return [("whoosh", 2.72, .30), ("click-soft", 3.24, .16), ("click-soft", 3.64, .16), ("whoosh-short", 6.02, .24)] + \
               [("pop", 6.24 + i * .27, .17) for i in range(rows)] + [("whoosh-short", 8.42, .24), ("impact-bass-1", 12.23, .40)] + \
               [("key-press", k + .02 + .08 * i, .26) for i in range(len(keyword))] + [("click-soft", send + .05, .34), ("pop", send + .36, .32)]
    out = []
    for r, t in enumerate([.55 + 1.55 * i for i in range(rows - 1)] + [9.6 + .12 * i for i in range(5)]):
        n = 11 if t < 9 else 7
        out += [(("click-soft", "key-press")[i % 2], t + i * .065, .15 + .05 * ((i * 7) % 3) / 2) for i in range(n)]
    return out + [("impact-bass-1", 10.62, .32)]


def mix(video, out, kind, lines, voice="hf_alpha", rows=5, keyword="LINK", fx=None):
    """lines: [(start second, seconds available, text)]. fx: [(sound name, start second, loudness 0 to 1)] for a custom design."""
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)], check=True, capture_output=True, text=True).stdout)
    n = int(dur * SR); v = np.zeros(n); wanted = effects(kind, keyword, rows) if fx is None else fx; fx = np.zeros(n); notes = []; cache = {}
    for at, room, text in lines:
        a, speed, ok = tts(text, voice, room); i = int(at * SR); a = a[:n - i]; v[i:i + len(a)] += a
        notes.append((round(at, 2), round(at + len(a) / SR, 2), speed, ok))
    folder = SFX / kind / "assets" / "sfx"
    for name, at, g in wanted:
        a = cache.setdefault(name, load(folder / f"{Path(name).name}.mp3")); i = int((float(at) + 1 / 30) * SR); a = a[:max(0, min(len(a), n - i, int(1.6 * SR)))].copy()
        if len(a) > 2000: a[-2000:] *= np.linspace(1, 0, 2000)
        fx[i:i + len(a)] += a * g
    env = np.convolve(np.abs(v)[::480], np.ones(24) / 24, "same"); duck = 1 - .45 * np.clip(np.interp(np.arange(n), np.arange(len(env)) * 480, env) / .05, 0, 1)
    y = v + fx * duck
    wav = Path(out).with_suffix(".f32"); y.astype("<f4").tofile(wav)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", str(wav), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                    "-af", "highpass=f=70,acompressor=threshold=-20dB:ratio=2.5:attack=8:release=120,loudnorm=I=-15:TP=-1.5:LRA=9,aresample=48000", "-ac", "2", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)], check=True)
    wav.unlink(); return notes, v
