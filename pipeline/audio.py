"""Mixes the voiceover and sound effects under a finished reel. The voice itself comes from pipeline/voice.py."""
import subprocess
from pathlib import Path
import numpy as np
SR = 48000
ROOT = Path(__file__).resolve().parent.parent
SFX = ROOT / "studio"


def load(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"], check=True, capture_output=True).stdout
    a = np.frombuffer(raw, "<f4").astype(float); on = np.flatnonzero(np.abs(a) > .15 * np.abs(a).max())
    return a[max(0, on[0] - 240):] / np.abs(a).max()      # starts on the hit, so it lands with the picture


def mix(video, out, kind, voice, fx):
    """voice: samples at SR, or None. fx: [(sound name, start second, loudness 0 to 1)]."""
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)], check=True, capture_output=True, text=True).stdout)
    n = int(dur * SR); v = np.zeros(n); wanted, fx, cache = fx, np.zeros(n), {}
    if voice is not None: a = voice[:n]; v[:len(a)] = a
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
    wav.unlink()
