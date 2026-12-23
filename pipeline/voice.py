"""Voiceover from Sarvam AI (bulbul:v3), with a hard spending limit. It runs only when you start it; nothing here runs by itself.

python -m pipeline.voice samples     makes the five voice samples in voice-samples/
python -m pipeline.voice usage       shows this month's characters and cost (free, no call)
"""
import base64, hashlib, io, json, os, re, sys, time, wave
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import requests
from . import store

URL, MODEL = "https://api.sarvam.ai/text-to-speech", "bulbul:v3"
RATE, MONTH_LIMIT, DAY_LIMIT, RETRIES = 3 / 1000, 100.0, 5, 2      # rupees per character, rupees, new voiceovers, extra tries
DATA, SAMPLES, ENV = store.ROOT / "data", store.ROOT / "voice-samples", store.ROOT / ".env"
DEFAULTS = {"speaker": "", "language_code": "en-IN", "pace": 1.1, "temperature": 0.6, "speech_sample_rate": 48000}
SAMPLE_SPEAKERS = ("ishita", "ratan", "shubh", "ritu", "simran")
SAMPLE_LINE = "Infosys is hiring freshers in Hyderabad! Role: Systems Engineer. Skills: Java and SQL. Comment LINK and I'll send you the apply link. Follow for daily jobs!"
IST = timezone(timedelta(hours=5, minutes=30))


class VoiceStopped(Exception):
    """No audio was made. The message says why, in words for the owner, and never contains the key."""


def now(): return datetime.now(IST)
def config(): return {**DEFAULTS, **store.settings().get("tts", {})}


def env(name):
    try: rows = ENV.read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError: rows = []
    return next((r.split("=", 1)[1].strip().strip("\"'") for r in rows if r.strip().startswith(name + "=")), "")


def key():
    k = env("SARVAM_API_KEY")
    if not k: raise VoiceStopped("SARVAM_API_KEY is empty. Paste your key into the .env file and save it.")
    return k


def calls():
    try: return [json.loads(r) for r in (DATA / "voice-usage.jsonl").read_text(encoding="utf-8").splitlines() if r.strip()]
    except FileNotFoundError: return []


def usage():
    t = now(); rows = calls(); month = [r for r in rows if r["date"][:7] == f"{t:%Y-%m}"]
    chars = sum(r["characters"] for r in month if r["charged"])
    return {"month": f"{t:%Y-%m}", "characters": chars, "rupees": round(chars * RATE, 4), "limit": MONTH_LIMIT,
            "today": sum(r["charged"] for r in rows if r["date"][:10] == f"{t:%Y-%m-%d}"), "day_limit": DAY_LIMIT}


def record(text, speaker, result, charged):
    DATA.mkdir(parents=True, exist_ok=True)
    row = {"date": now().isoformat(timespec="seconds"), "characters": len(text), "rupees": round(len(text) * RATE, 4) if charged else 0, "speaker": speaker, "result": result, "charged": charged}
    with open(DATA / "voice-usage.jsonl", "a", encoding="utf-8") as f: f.write(json.dumps(row) + "\n"); f.flush(); os.fsync(f.fileno())


def allow(text):
    u = usage(); cost = len(text) * RATE
    if u["rupees"] + cost > MONTH_LIMIT: raise VoiceStopped(f"This would pass your ₹{MONTH_LIMIT:.0f} limit for the month (₹{u['rupees']:.2f} used, this needs ₹{cost:.2f}). Nothing was sent.")
    if u["today"] >= DAY_LIMIT: raise VoiceStopped(f"You've made {DAY_LIMIT} new voiceovers today, which is the daily limit. Nothing was sent.")


@contextmanager
def one_at_a_time():
    """Two runs at once could both pass the limit check, so the second one is refused."""
    DATA.mkdir(parents=True, exist_ok=True); p = DATA / "voice.lock"
    try: fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        if time.time() - p.stat().st_mtime < 600: raise VoiceStopped("Another voiceover is being made. Wait for it to finish.")
        p.unlink(); fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try: yield
    finally: os.close(fd); p.unlink(missing_ok=True)


def send(body, k):
    """The only place that contacts Sarvam. Tests replace it."""
    return requests.post(URL, json=body, headers={"api-subscription-key": k}, timeout=60, allow_redirects=False)


def speak(text, speaker=None, pause=time.sleep):
    """Returns the path of a WAV. The same text, voice and settings is paid for once and read from disk after that."""
    c = config(); text = " ".join(text.split()); speaker = speaker or c["speaker"]
    if not text: raise VoiceStopped("There is no text to say.")
    if not speaker: raise VoiceStopped("No voice has been chosen yet.")
    body = {"text": text, "language_code": c["language_code"], "speaker": speaker, "model": MODEL, "pace": c["pace"], "temperature": c["temperature"],
            "speech_sample_rate": c["speech_sample_rate"], "output_audio_codec": "wav"}
    path = DATA / "voice-cache" / (hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:32] + ".wav")
    if path.exists(): return path
    k = key()
    with one_at_a_time():
        for attempt in range(RETRIES + 1):
            allow(text)
            try: r = send(body, k)
            except requests.ConnectionError: record(text, speaker, "no connection", False); raise VoiceStopped("Couldn't reach Sarvam. Check your internet and try again.") from None
            except requests.RequestException:
                record(text, speaker, "no answer", True)            # it may have been made and billed, so it counts
                raise VoiceStopped("Sarvam didn't answer in time. I counted the cost in case it was billed.") from None
            if r.status_code == 200: break
            record(text, speaker, f"error {r.status_code}", False)
            if r.status_code == 402: raise VoiceStopped("Your Sarvam credits have run out. No other voice was used.")
            if r.status_code in (401, 403): raise VoiceStopped("Sarvam didn't accept the key. Check SARVAM_API_KEY in .env.")
            if r.status_code != 429 and r.status_code < 500: raise VoiceStopped(f"Sarvam refused the request ({r.status_code}): {reason(r)}")
            if attempt == RETRIES: raise VoiceStopped(f"Sarvam is busy or down ({r.status_code}). Tried {RETRIES + 1} times.")
            pause(2 * 2 ** attempt)
        record(text, speaker, "ok", True)
        try:
            wav = base64.b64decode(r.json()["audios"][0], validate=True)
            with wave.open(io.BytesIO(wav)) as w: assert w.getnframes() > 0
        except Exception: raise VoiceStopped("Sarvam's answer had no usable audio. It was counted as paid.") from None
        path.parent.mkdir(parents=True, exist_ok=True); tmp = path.with_suffix(".tmp"); tmp.write_bytes(wav); os.replace(tmp, path)
    return path


def ending(): return f"Comment {store.settings()['keyword'].upper()} and I'll send you the apply link. Follow for daily jobs!"


def samples_of(path):
    """The WAV as numbers from -1 to 1, with its rate."""
    import numpy as np
    with wave.open(str(path)) as w:
        if w.getsampwidth() != 2: raise VoiceStopped("The voice file isn't 16-bit, so it can't be mixed.")
        return np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, w.getnchannels()).mean(axis=1) / 32768, w.getframerate()


def split(a, sr, sentences):
    """Cuts one recording into its sentences at the pauses. Returns [(first sample, last sample)], or None if the pauses aren't clear."""
    import numpy as np
    h = max(1, int(sr * .01)); e = np.sqrt(np.convolve(a ** 2, np.ones(h) / h, "same"))[::h]; loud = np.flatnonzero(e > max(.004, .06 * np.percentile(e, 95)))
    if not len(loud): return None
    lo, hi = loud[0], loud[-1]; gaps = [(p, q) for p, q in zip(loud, loud[1:]) if q - p >= 12]          # silences of 0.12 s or more
    need = len(sentences) - 1
    if len(gaps) < need: return None
    size = [len(x) + 6 + 5 * len(re.findall(r"[:,?!](?= )", x)) + 3 * sum(map(len, re.findall(r"\b[A-Z]{2,4}\b", x))) for x in sentences]; unit = (hi - lo) / sum(size)      # expected length of each sentence
    off = lambda p, q, k: ((q - p) / unit - size[k]) ** 2 / size[k]                                             # how wrong a cut makes it
    row = {-1: (0, [])}; begin = lambda i: lo if i < 0 else gaps[i][1]
    for k in range(need):
        row = {i: min((c + off(begin(j), g[0], k) - .15 * min(40, g[1] - g[0]), path + [i]) for j, (c, path) in row.items() if j < i) for i, g in enumerate(gaps) if any(j < i for j in row)}
        if not row: return None
    cuts = [gaps[i] for i in min((c + off(begin(i), hi, need), path) for i, (c, path) in row.items())[1]]
    starts, ends = [lo] + [g[1] for g in cuts], [g[0] for g in cuts] + [hi]
    return [(max(0, int((s - 3) * h)), min(len(a), int((t + 8) * h))) for s, t in zip(starts, ends)]


def reason(r):
    try: return str(r.json()["error"]["message"])[:200]
    except Exception: return "no reason given"


def samples():
    key(); SAMPLES.mkdir(exist_ok=True)
    for s in SAMPLE_SPEAKERS:
        p = speak(SAMPLE_LINE, s); (SAMPLES / f"{s}.wav").write_bytes(p.read_bytes())
        with wave.open(str(p)) as w: print(f"voice-samples/{s}.wav  {w.getnframes() / w.getframerate():.1f} s")


def show():
    u = usage(); print(f"{u['month']}: {u['characters']} characters, about ₹{u['rupees']:.2f} of ₹{u['limit']:.0f}. New voiceovers today: {u['today']} of {u['day_limit']}.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); sys.stderr.reconfigure(encoding="utf-8")
    if sys.argv[1:] not in (["samples"], ["usage"]): sys.exit(__doc__)
    try:
        if sys.argv[1] == "samples": samples()
    except VoiceStopped as e: show(); sys.exit(f"Stopped: {e}")
    show()
