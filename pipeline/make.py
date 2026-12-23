"""Everything needed to take one of today's jobs to a finished reel. N is the job number, 1 to 5.

python -m pipeline.make brief            what to make today, in short
python -m pipeline.make check N          fact-checks out/N/script.json and writes caption and variables
python -m pipeline.make voice N          makes the voiceover (the only step that costs money; lines already bought are free)
python -m pipeline.make preview N        a free look at the ready-made design: sound effects, estimated timing, no voice (out/N/preview.mp4)
python -m pipeline.make template N       makes the reel with the ready-made design (writes a plain script if there isn't one)
python -m pipeline.make finish N         adds voice and sound to out/N/silent.mp4, giving out/N/reel.mp4
python -m pipeline.make upload N         sends the reel to the app, where it waits for a tick
python -m pipeline.make usage            sends this month's voice cost to the app
"""
import json, os, re, subprocess, sys
from datetime import date
import requests
from . import store, writer
from .jobs import CITIES, cities, still_open

# ground, deep, pop
THEMES = [("#FF5230", "#8E1D08", "#FFD028"), ("#6A4DFF", "#24107A", "#C9F24B"), ("#00A884", "#004536", "#FFC93C"), ("#FF7EB6", "#7A1145", "#FFE14A"), ("#2F7BFF", "#0A2C78", "#FF9F2E")]
DESIGN = "pictogram"      # the ready-made design. "design": "locked" in script.json picks the older one
# one colour per scene for "pictogram"; the last matches the first so the reel loops
COLOURS = ["teal|navy|coral|sky|teal", "navy|coral|teal|sky|navy", "coral|navy|sky|teal|coral", "teal|coral|navy|sky|teal", "navy|teal|sky|coral|navy"]
ICONS = [("chip", r"asic|chip|hardware|silicon|embedded|vlsi|verification|electronic"), ("data", r"data|analy|database|machine learning|scientist"), ("design", r"design|\bux\b|\bui\b|creative"),
         ("people", r"people|recruit|\bhr\b|support|customer|communicat|success"), ("code", r"software|developer|\bsde\b|engineer|program|web|cloud|devops")]
FIELDS = ("hook", "role", "who", "tip", "caption")
COUNTRIES = {"United States of America": "USA", "United States": "USA", "US": "USA", "USA": "USA", "United Kingdom": "UK", "UK": "UK", **{c: c for c in
             "Germany France Ireland Netherlands Poland Spain Italy Switzerland Sweden Denmark Finland Romania Portugal Czechia Austria Belgium Turkey Israel Egypt China Taiwan Japan Singapore Australia Canada Brazil Mexico Malaysia Thailand Vietnam Indonesia Philippines".split()},
             "South Korea": "South Korea", "Korea": "South Korea", "United Arab Emirates": "UAE", "Saudi Arabia": "Saudi Arabia", "Costa Rica": "Costa Rica", "South Africa": "South Africa", "New Zealand": "New Zealand"}


def icon(role): return next((k for k, words in ICONS if re.search(words, role, re.I)), "bag")


def today(): return store.load(store.JOBS / "today.json", {"day": "", "jobs": []})


def job(n):
    for j in today()["jobs"]:
        if j["n"] == int(n): return j
    sys.exit(f"There is no job number {n} today.")


def folder(n):
    p = store.REELS / str(int(n)); p.mkdir(parents=True, exist_ok=True); return p


def place(j):
    """(main place, the rest) as shown in the reel, taken only from the posting."""
    c = cities(j["location"])
    if c:
        c.sort(key=lambda x: x != "Hyderabad")
        return c[0], "" if len(c) == 1 else f"and {c[1]}" if len(c) == 2 else f"and {len(c) - 1} more cities"
    parts = [p.strip() for p in re.split(r"[,;/]| - ", j["location"]) if p.strip()]
    if j["region"] != "international": return "India", "Remote" if re.search("remote", j["location"], re.I) else ""
    country = next((COUNTRIES[p] for p in parts if p in COUNTRIES), "")
    towns = list(dict.fromkeys(p for p in parts if p not in COUNTRIES and len(p) > 3 and not re.search(r"remote|\d|office|locations", p, re.I)))
    if towns and len(towns[0]) <= 16: return towns[0], country
    return (country or "Outside India"), ""


def place_text(j): return ", ".join([place(j)[0]] + ([place(j)[1]] if place(j)[1] and not place(j)[1].startswith("and ") else [])) + (f" {place(j)[1]}" if place(j)[1].startswith("and ") else "")


def leaks(text, j):
    """The apply link is only for DMs, and a city the posting doesn't name is a wrong fact."""
    if re.search(r"https?://|www\.|\b[\w-]+\.(com|in|io|org|co|net|jobs)\b", str(text), re.I): return "a link"
    wrong = [c for c in cities(str(text)) if c not in cities(j["location"])]
    return f"{wrong[0]}, which the posting doesn't mention" if wrong else None


def plain(j):
    """A safe script made only from the posting. """
    f = writer.fallback(j, j["n"])
    kind = "internship" if re.search(r"\bintern", j["title"], re.I) else "early-career role"
    return {**f, "hook": f"{j['company']} has an {kind} open", "caption": f"{j['company']} is hiring for {f['role']}. {f['who']}."}


def checked(s, j):
    """Returns (script, notes). Anything the posting doesn't support, or that shows the link, is replaced."""
    base, out, notes = plain(j), writer.checked(s, j, j["n"]), []
    for k in FIELDS:
        why = leaks(out[k], j)
        if why or (out[k] != re.sub(r"\s+", " ", str(s.get(k) or "")).strip()):
            notes.append(f"{k}: replaced" + (f", it had {why}" if why else ", it was too long or the posting doesn't say it"))
            out[k] = out[k] if not why and out[k] != writer.fallback(j, j["n"])[k] else base[k]
    out["skills"] = [x for x in out["skills"] if not leaks(x, j)]
    return out, notes


def caption(s, j, cfg):
    skills = f"\nSkills named in the posting: {', '.join(s['skills'])}." if s["skills"] else ""
    tags = ["#jobsearch", "#freshers", "#internship" if re.search(r"\bintern", j["title"], re.I) else "#entryleveljobs", "#careertips", "#jobalert"]
    return (f"{j['company']}: {s['role']}\n\n{s['caption']}\n\nLocation: {place_text(j)}.\nWho can apply: {s['who']}.{skills}\n\n"
            f"Comment {cfg['keyword']} and I'll DM you the official apply link. Check your message requests if you don't follow this page.\n\n"
            f"Found on the company's careers site on {today()['day']}. Not affiliated with {j['company']}. Never pay anyone for a job.\n\n{' '.join(tags)}")


def check(n, quiet=False):
    j, d, cfg = job(n), folder(n), store.settings()
    raw = store.load(d / "script.json", None) or store.load(store.JOBS / "scripts" / today()["day"] / f"{int(n)}.json", None)   # written by hand or by the designer
    if raw is None: raw = plain(j)
    s, notes = checked(raw, j)
    bg, deep, pop = THEMES[(int(n) + int(today()["day"][-2:] or 0)) % 5]
    s = {**raw, **s}; store.save(d / "script.json", s)      # keeps voice_script, design and sound_effects
    store.save(d / "vars.json", {"company": j["company"], "hook": s["hook"], "role": s["role"], "kind": "Internship" if re.search(r"\bintern", j["title"], re.I) else "Early career", "who": s["who"], "skills": "|".join(s["skills"]), "place": place(j)[0], "place_more": place(j)[1],
                                 "checked": f"{date.fromisoformat(today()['day']):%d %b}".lstrip("0"), "wall": today().get("wall") or f"{j['company']}~{s['role']}", "keyword": cfg["keyword"], "bg": bg, "deep": deep, "pop": pop,
                                 "icon": icon(s["role"]), "colours": COLOURS[(int(n) + int(today()["day"][-2:] or 0)) % len(COLOURS)]})
    (d / "caption.txt").write_text(caption(s, j, cfg), encoding="utf-8")
    t = store.load(d / "timing.json", None)
    if t: store.save(d / "vars.json", {**store.load(d / "vars.json", {}), **{k: t[k] for k in ("duration", "warp", "cues")}})
    if quiet: return s
    for x in notes: print("NOTE", x)
    print(f"Job {n} checked: {s['hook']} | {s['role']} | {s['who']} | {', '.join(s['skills'])} | {s['tip']}")
    return s


MAX_SCRIPT = 219                                       # under 220 characters, with the ending
SCENES = [0, 1.9, 4.12, 6.95, 9.45, 12.4]              # when each scene starts in the "locked" design, and its end


def design(s): return "locked" if s.get("design") == "locked" else DESIGN


def full_stop(t): return t if t[-1] in ".!?" else t + "."


def voice_script(s, j):
    """The sentences to say, one per scene, without the ending. Shorter wording is chosen when needed; a sentence is never cut."""
    from . import voice
    own = s.get("voice_script")
    if own:
        own = [full_stop(" ".join(str(x).split())) for x in own if str(x).strip()]; n = len(" ".join(own + [voice.ending()]))
        if n > MAX_SCRIPT: sys.exit(f"The voice script is {n} characters with the ending. Rewrite it to {MAX_SCRIPT} or fewer.")
        return own
    main, more = place(j); skills = s["skills"]; both = lambda x: x[0] if len(x) == 1 else ", ".join(x[:-1]) + " and " + x[-1]
    middle = ([f"Skills like {both(skills[:3])}."] if len(skills) > 2 else []) + ([f"Skills like {both(skills[:2])}."] if skills else []) + [f"For {s['who']}."]
    where = ([f"It's in {main} {more}."] if more.startswith("and ") else [f"It's in {main}, {more}."] if more else []) + [f"It's in {main}."]
    if main == "Outside India": where = ["It's outside India."]
    for m in middle:
        for w in where:
            out = [full_stop(s["hook"]), f"{s['role']} role.", m, w]
            if len(" ".join(out + [voice.ending()])) <= MAX_SCRIPT: return out
    sys.exit("The voice script is too long. Shorten the hook, role or who line.")


def fit(parts, scenes=SCENES, gap=.14, tail=.55):
    """parts: seconds of speech per scene. Returns (when each line starts, reel length, warp), so every scene lasts as long as its line.
    scenes None is for a design that reads the cues itself: no warp."""
    said, edges, t = [], [0.0], 0.0
    for i, sec in enumerate(parts):
        lead = .1 if i == 0 else .06; said.append(round(t + lead, 3))
        t += max(lead + sec + (tail if i == len(parts) - 1 else gap), .72 * (scenes[i + 1] - scenes[i]) if scenes else 0); edges.append(round(t, 3))
    end = round(-(-edges[-1] * 30 // 1) / 30, 3); edges[-1] = end; warp = [[0.0, 0.0]]
    if not scenes: return said, end, []
    for i in range(len(parts)):
        real, own = edges[i + 1] - edges[i], scenes[i + 1] - scenes[i]
        if real > own: warp.append([round(edges[i] + .6 * own, 3), round(scenes[i] + .6 * own, 3)])      # entrances keep their snap; the hold gets longer
        warp.append([edges[i + 1], scenes[i + 1]])
    return said, end, warp


def voice(n):
    """The only step that can cost money. Lines already bought are read from disk."""
    import numpy as np
    from . import audio, voice as tts
    d = folder(n); s = check(n); j = job(n); body = voice_script(s, j)
    for t in body:
        if (why := leaks(t, j)): sys.exit(f"The voice script has {why}: {t}")
    print(f"Voice script ({len(' '.join(body + [tts.ending()]))} characters): {' '.join(body + [tts.ending()])}")
    try: files = [tts.speak(tts.ending()), tts.speak(" ".join(body))]
    except tts.VoiceStopped as e: tts.show(); sys.exit(f"Stopped: {e}")
    (end, sr), (a, sr2) = map(tts.samples_of, files); cuts = tts.split(a, sr2, body)
    if cuts is None: sys.exit("The pauses between sentences weren't clear enough to time the reel. Give the sentences stronger endings, or set voice_script in out/N/script.json.")
    last = tts.split(end, sr, [tts.ending()])[0]; clips = [a[x:y] for x, y in cuts] + [end[slice(*last)]]
    scenes = SCENES if len(clips) == len(SCENES) - 1 and design(s) == "locked" and not s.get("reads_cues") else None
    said, length, warp = fit([len(c) / r for c, r in zip(clips, [sr2] * len(body) + [sr])], scenes)
    out = np.zeros(int(length * audio.SR) + 1)
    for c, r, at in zip(clips, [sr2] * len(body) + [sr], said):
        c = np.interp(np.arange(int(len(c) * audio.SR / r)) * r / audio.SR, np.arange(len(c)), c); k = min(240, len(c) // 4); c[:k] *= np.linspace(0, 1, k); c[-k:] *= np.linspace(1, 0, k)
        c = c / max(1e-6, np.sqrt(np.mean(c[np.abs(c) > .02] ** 2))) * .13; i = int(at * audio.SR); c = c[:len(out) - i]; out[i:i + len(c)] += c
    np.save(d / "voice.npy", out.astype("float32"))
    lines = [{"start": at, "end": round(at + len(c) / r, 3), "text": t} for at, c, r, t in zip(said, clips, [sr2] * len(body) + [sr], body + [tts.ending()])]
    store.save(d / "timing.json", {"script": " ".join(body), "duration": length, "warp": warp, "cues": lines}); check(n, quiet=True)
    for c in lines: print(f"  {c['start']:5.2f} to {c['end']:5.2f}  {c['text']}")
    tts.show()


def timing(n):
    t = store.load(folder(n) / "timing.json", None)
    if not t or not (folder(n) / "voice.npy").exists(): sys.exit(f"Make the voice first: python -m pipeline.make voice {n}")
    if t["script"] != " ".join(voice_script(store.load(folder(n) / "script.json", {}), job(n))): sys.exit(f"The words changed after the voice was made. Run: python -m pipeline.make voice {n}")
    return t


def template(n):
    d = folder(n); check(n, quiet=True)
    t, look = timing(n), design(store.load(d / "script.json", {}))
    if len(t["cues"]) != 5 or (look == "locked") != bool(t["warp"]): sys.exit("The ready-made design needs four sentences and the ending. If you changed the design, make the voice again (lines already bought are free).")
    render(look, d / "vars.json", d / "silent.mp4")
    finish(n)


def render(look, variables, out):
    subprocess.run(["node", str(store.ROOT / "render" / "render.mjs"), str(store.ROOT / "studio" / look), str(variables), str(out)], check=True)


def preview(n):
    """Costs nothing: no voice, and the timing is a guess from the length of each line."""
    from . import audio, voice as tts
    d = folder(n); s = check(n); lines = voice_script(s, job(n)) + [tts.ending()]
    if len(lines) != 5: sys.exit("The ready-made design needs four sentences and the ending.")
    parts = [max(.9, len(t) * .062) for t in lines]; said, length, _ = fit(parts, None)
    cues = [{"start": a, "end": round(a + p, 3), "text": t} for a, p, t in zip(said, parts, lines)]
    v = {k: x for k, x in store.load(d / "vars.json", {}).items() if k != "warp"}; store.save(d / "preview.json", {**v, "duration": length, "cues": cues})
    render(DESIGN, d / "preview.json", d / "preview-silent.mp4"); audio.mix(d / "preview-silent.mp4", d / "preview.mp4", DESIGN, None, cue_sounds(s, store.settings(), cues, length))
    print(f"Job {n} preview, without voice: {verify(d / 'preview.mp4')}")


def cue_sounds(s, cfg, cues, length):
    """Effects for the "pictogram" design, on the same beats as studio/pictogram/index.html, in real seconds."""
    at = [0] + [max(0, c["start"] - .12) for c in cues[1:]]; ends = at[1:] + [length]; rows = 1 + min(3, len(s.get("skills", []))); gap = min(.42, max(.12, (ends[2] - at[2] - .75) / rows))
    follow = cues[4]["start"] + .7 * (cues[4]["end"] - cues[4]["start"]) - .05
    return [("pop", .02, .2)] + [("whoosh-short" if i % 2 else "whoosh", at[i], .26) for i in range(1, 5)] + [("impact-bass-1", at[1] + .3, .36)] + [("click", at[2] + .32 + i * gap, .3) for i in range(rows)] + \
           [("impact-bass-1", at[3] + .44, .42)] + [("key-press", at[4] + .26 + i * .085, .32) for i in range(len(cfg["keyword"]))] + [("pop", at[4] + 1.05, .32), ("whoosh-short", follow, .24), ("pop", follow + .2, .28)]


def sounds(s, cfg):
    """Effects for the "locked" design, on the same beats as studio/locked/index.html, in the design's own time."""
    rows, k = 1 + min(3, len(s.get("skills", []))), len(cfg["keyword"]); step = min(.42, 1.45 / rows); send = 9.98 + .085 * k
    return [("pop", .02, .22), ("pop", .14, .26), ("whoosh", 1.84, .32), ("impact-bass-1", 3.2, .42), ("whoosh-short", 4.2, .26)] + \
           [("click", 4.88 + i * step, .34) for i in range(rows)] + [("whoosh", 6.9, .34)] + [("key-press", 7.3 + i * .09, .13) for i in range(10)] + \
           [("impact-bass-1", 8.14, .46), ("pop", 8.44, .26), ("whoosh-short", 9.42, .3)] + [("key-press", 9.98 + i * .085, .34) for i in range(k)] + \
           [("click-soft", send + .16, .36), ("pop", send + .36, .36)]


def real_time(at, warp):
    """When a moment of the design happens in the finished reel."""
    if not warp: return at
    for (a, x), (b, y) in zip(warp, warp[1:]):
        if at <= y: return a + (b - a) * (max(at, x) - x) / (y - x) if y > x else b
    return warp[-1][0]


def finish(n):
    import numpy as np
    from . import audio
    d, cfg = folder(n), store.settings(); s, t = store.load(d / "script.json", {}), timing(n); look = design(s)
    fx = [(a, real_time(float(b), t["warp"]), float(c)) for a, b, c in s.get("sound_effects") or (sounds(s, cfg) if look == "locked" else cue_sounds(s, cfg, t["cues"], t["duration"]))]
    audio.mix(d / "silent.mp4", d / "reel.mp4", look, np.load(d / "voice.npy").astype(float), fx)
    print(f"Job {n} finished: {verify(d / 'reel.mp4')}")


def verify(path):
    """Instagram's limits, and ours: vertical, has sound, small enough for free storage."""
    p = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)], check=True, capture_output=True, text=True).stdout)
    v = next(x for x in p["streams"] if x["codec_type"] == "video"); a = [x for x in p["streams"] if x["codec_type"] == "audio"]
    secs, mb = float(p["format"]["duration"]), int(p["format"]["size"]) / 1048576
    bad = [m for ok, m in [((v["width"], v["height"]) == (1080, 1920), "not 1080 by 1920"), (v["codec_name"] == "h264", "not H.264"), (v["pix_fmt"] == "yuv420p", "wrong pixel format"), (bool(a), "no sound"), (5 <= secs <= 60, "not 5 to 60 seconds"), (mb <= 24, "over 24 MB")] if not ok]
    if bad: sys.exit("The reel can't be used: " + ", ".join(bad))
    return f"{secs:.1f} s, {mb:.1f} MB"


def app_login():
    """The app's address and upload token, from .env on this computer or from GitHub's secrets."""
    from . import voice as tts
    return (tts.env("APP_URL") or os.environ.get("APP_URL", "")).rstrip("/"), tts.env("INGEST_TOKEN") or os.environ.get("INGEST_TOKEN", "")


def upload_usage():
    """Sends the month's voice total to the app. Totals only: never the key or the text."""
    from . import voice as tts
    base, token = app_login()
    if not base or not token: print("Add INGEST_TOKEN to .env to show the voice cost in the app."); return
    u = tts.usage(); r = requests.post(f"{base}/api/ingest/usage", json={k: u[k] for k in ("month", "characters", "rupees", "limit")}, headers={"Authorization": f"Bearer {token}"}, timeout=30)
    print("The voice cost is up to date in the app." if r.ok else f"The app didn't take the voice cost ({r.status_code}).")


def upload(n):
    base, token = app_login()
    if not base.startswith("https://") or not token: sys.exit("Set APP_URL (https) and INGEST_TOKEN first.")
    j, d = job(n), folder(n); verify(d / "reel.mp4"); s = store.load(d / "script.json", {})
    text = (d / "caption.txt").read_text(encoding="utf-8")
    if (why := leaks(text, j)): sys.exit(f"The caption has {why}.")
    if still_open(j) is False: sys.exit("This job has closed, so its reel wasn't uploaded.")
    rid, h = f"{today()['day']}-{n}", {"Authorization": f"Bearer {token}"}
    with open(d / "reel.mp4", "rb") as f:
        r = requests.put(f"{base}/api/ingest/video/{rid}", data=f, headers={**h, "Content-Type": "video/mp4"}, timeout=180)
    if not r.ok: sys.exit(f"The video upload failed ({r.status_code}): {r.text[:200]}")
    meta = {"id": rid, "day": today()["day"], "n": int(n), "job_id": j["id"], "hook": s["hook"], "role": s["role"], "who": s["who"], "caption": text,
            **{k: j.get(k) for k in ("company", "title", "location", "region", "url", "check", "deadline")}}
    r = requests.post(f"{base}/api/ingest/reel", json=meta, headers=h, timeout=60)
    if not r.ok: sys.exit(f"Saving the reel failed ({r.status_code}): {r.text[:200]}")
    print(f"Job {n} is in the app, waiting for a tick.")
    upload_usage()


def upload_excel():
    base, token = app_login()
    if not base or not token: print("APP_URL and INGEST_TOKEN aren't set, so the Excel file stays in GitHub only."); return
    r = requests.put(f"{base}/api/ingest/excel", data=(store.JOBS / "jobs.xlsx").read_bytes(), headers={"Authorization": f"Bearer {token}"}, timeout=60)
    if not r.ok: sys.exit(f"The Excel upload failed ({r.status_code}).")
    print("The Excel file is in the app.")


def brief():
    for j in today()["jobs"]: print(f"{j['n']}. {j['company']}: {j['title']} [{j['region']}]")


if __name__ == "__main__":
    for x in (sys.stdout, sys.stderr): x.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    if not a or a[0] not in ("brief", "check", "voice", "preview", "template", "finish", "upload", "excel", "usage"): sys.exit(__doc__)
    if a[0] in ("brief", "excel", "usage"): {"brief": brief, "excel": upload_excel, "usage": upload_usage}[a[0]]()
    else: globals()[a[0]](a[1])
