"""Everything needed to take one of today's jobs to a finished reel. N is the job number, 1 to 5.

python -m pipeline.make brief            what to make today, in short
python -m pipeline.make check N          fact-checks out/N/script.json and writes caption and variables
python -m pipeline.make template N       makes the reel with the ready-made "locked" design (writes a plain script if there isn't one)
python -m pipeline.make finish N         adds voice and sound to out/N/silent.mp4, giving out/N/reel.mp4
python -m pipeline.make upload N         sends the reel to the app, where it waits for a tick
"""
import json, os, re, subprocess, sys
from datetime import date
import requests
from . import store, writer
from .jobs import CITIES, cities, still_open

# ground, deep, pop
THEMES = [("#FF5230", "#8E1D08", "#FFD028"), ("#6A4DFF", "#24107A", "#C9F24B"), ("#00A884", "#004536", "#FFC93C"), ("#FF7EB6", "#7A1145", "#FFE14A"), ("#2F7BFF", "#0A2C78", "#FF9F2E")]
FIELDS = ("hook", "role", "who", "tip", "caption")
SLOTS = [(0.1, 1.85), (2.2, 1.95), (4.3, 2.55), (7.15, 2.25), (9.6, 2.7)]      # voice, for the "locked" design: start, seconds available
COUNTRIES = {"United States of America": "USA", "United States": "USA", "US": "USA", "USA": "USA", "United Kingdom": "UK", "UK": "UK", **{c: c for c in
             "Germany France Ireland Netherlands Poland Spain Italy Switzerland Sweden Denmark Finland Romania Portugal Czechia Austria Belgium Turkey Israel Egypt China Taiwan Japan Singapore Australia Canada Brazil Mexico Malaysia Thailand Vietnam Indonesia Philippines".split()},
             "South Korea": "South Korea", "Korea": "South Korea", "United Arab Emirates": "UAE", "Saudi Arabia": "Saudi Arabia", "Costa Rica": "Costa Rica", "South Africa": "South Africa", "New Zealand": "New Zealand"}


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


def check(n):
    j, d, cfg = job(n), folder(n), store.settings()
    raw = store.load(d / "script.json", None) or store.load(store.JOBS / "scripts" / today()["day"] / f"{int(n)}.json", None)   # written by hand or by the designer
    if raw is None: raw = plain(j)
    s, notes = checked(raw, j)
    bg, deep, pop = THEMES[(int(n) + int(today()["day"][-2:] or 0)) % 5]
    store.save(d / "script.json", {**raw, **s})
    store.save(d / "vars.json", {"company": j["company"], "hook": s["hook"], "role": s["role"], "kind": "Internship" if re.search(r"\bintern", j["title"], re.I) else "Early career", "who": s["who"], "skills": "|".join(s["skills"]), "place": place(j)[0], "place_more": place(j)[1],
                                 "checked": f"{date.fromisoformat(today()['day']):%d %b}".lstrip("0"), "wall": today().get("wall") or f"{j['company']}~{s['role']}", "keyword": cfg["keyword"], "bg": bg, "deep": deep, "pop": pop})
    (d / "caption.txt").write_text(caption(s, j, cfg), encoding="utf-8")
    for x in notes: print("NOTE", x)
    print(f"Job {n} checked: {s['hook']} | {s['role']} | {s['who']} | {', '.join(s['skills'])} | {s['tip']}")
    return s


def template(n):
    d = folder(n); check(n)
    subprocess.run(["node", str(store.ROOT / "render" / "render.mjs"), str(store.ROOT / "studio" / "locked"), str(d / "vars.json"), str(d / "silent.mp4")], check=True)
    finish(n)


def lines(s, cfg, j):
    """What the voice says in each scene, longest version first."""
    k = cfg["keyword"].lower()
    return [[s["hook"] + ".", s["hook"].split(".")[0] + "."], [f"{s['role']}.", "Applications are open."],
            [f"Is this you? {s['who']}.", "Is this you?"], [f"It's in {place(j)[0]}. The apply link is in your DM.", f"{place(j)[0]}. Link in your DM.", f"{place(j)[0]}."],
            [f"Comment {k}, and I'll send you the apply link.", f"Comment {k} for the apply link."]]


def sounds(s, cfg):
    """Effects for the "locked" design, on the same beats as studio/locked/index.html."""
    rows, k = 1 + min(3, len(s.get("skills", []))), len(cfg["keyword"]); step = min(.42, 1.45 / rows); send = 9.98 + .085 * k
    return [("pop", .02, .22), ("pop", .14, .26), ("whoosh", 1.84, .32), ("impact-bass-1", 3.2, .42), ("whoosh-short", 4.2, .26)] + \
           [("click", 4.88 + i * step, .34) for i in range(rows)] + [("whoosh", 6.9, .34)] + [("key-press", 7.3 + i * .09, .13) for i in range(10)] + \
           [("impact-bass-1", 8.14, .46), ("pop", 8.44, .26), ("whoosh-short", 9.42, .3)] + [("key-press", 9.98 + i * .085, .34) for i in range(k)] + \
           [("click-soft", send + .16, .36), ("pop", send + .36, .36)]


def voice_plan(scenes, seconds, spill=.85, end=12.3):
    """Fits the voice to the picture. A line may run a little into the next scene, as a real voiceover does; the next one then waits for it."""
    said, free = [], 0
    for i, options in enumerate(scenes):
        at = round(max(SLOTS[i][0], free + .06), 2)
        room = round((SLOTS[i + 1][0] + spill if i + 1 < len(SLOTS) else end) - at, 2)
        text = next((t for t in options if seconds(t, room) <= room), None)
        if text is None: continue                                   # better silent for one scene than a stopped reel: the words are on screen
        said.append((at, room, text)); free = at + seconds(text, room)
    if not said or cfg_word(scenes) not in said[-1][2].lower(): sys.exit("The line asking for the comment doesn't fit. Shorten the hook.")
    return said


def cfg_word(scenes): return scenes[-1][-1].split()[1].lower()


def finish(n):
    from . import audio
    d, cfg = folder(n), store.settings(); s = store.load(d / "script.json", {}); said = s.get("voice_lines")
    if said:                                   # a custom design brings its own timing: [[start, seconds, text], ...]
        said = [(float(a), float(b), str(t)) for a, b, t in said]
        for (a, b, _), (c, _, _) in zip(said, said[1:]):
            if a + b > c + .01: sys.exit(f"Voice lines overlap at {c} s. Give the earlier one less room.")
    else:
        said = voice_plan(lines(s, cfg, job(n)), lambda t, room: len(audio.tts(t, cfg["voice"], room)[0]) / audio.SR)
    for _, _, t in said:
        if (why := leaks(t, job(n))): sys.exit(f"A voice line has {why}: {t}")
    notes, _ = audio.mix(d / "silent.mp4", d / "reel.mp4", "locked", said, voice=cfg["voice"], fx=s.get("sound_effects") or sounds(s, cfg))
    late = [t for (_, _, _, ok), (_, _, t) in zip(notes, said) if not ok]
    if late: sys.exit("These lines are too long for their scene: " + " / ".join(late))
    print(f"Job {n} finished: {verify(d / 'reel.mp4')}")


def verify(path):
    """Instagram's limits, and ours: vertical, has sound, small enough for free storage."""
    p = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)], check=True, capture_output=True, text=True).stdout)
    v = next(x for x in p["streams"] if x["codec_type"] == "video"); a = [x for x in p["streams"] if x["codec_type"] == "audio"]
    secs, mb = float(p["format"]["duration"]), int(p["format"]["size"]) / 1048576
    bad = [m for ok, m in [((v["width"], v["height"]) == (1080, 1920), "not 1080 by 1920"), (v["codec_name"] == "h264", "not H.264"), (v["pix_fmt"] == "yuv420p", "wrong pixel format"), (bool(a), "no sound"), (5 <= secs <= 60, "not 5 to 60 seconds"), (mb <= 24, "over 24 MB")] if not ok]
    if bad: sys.exit("The reel can't be used: " + ", ".join(bad))
    return f"{secs:.1f} s, {mb:.1f} MB"


def upload(n):
    base, token = os.environ.get("APP_URL", "").rstrip("/"), os.environ.get("INGEST_TOKEN", "")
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


def upload_excel():
    base, token = os.environ.get("APP_URL", "").rstrip("/"), os.environ.get("INGEST_TOKEN", "")
    if not base or not token: print("APP_URL and INGEST_TOKEN aren't set, so the Excel file stays in GitHub only."); return
    r = requests.put(f"{base}/api/ingest/excel", data=(store.JOBS / "jobs.xlsx").read_bytes(), headers={"Authorization": f"Bearer {token}"}, timeout=60)
    if not r.ok: sys.exit(f"The Excel upload failed ({r.status_code}).")
    print("The Excel file is in the app.")


def brief():
    for j in today()["jobs"]: print(f"{j['n']}. {j['company']}: {j['title']} [{j['region']}]")


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] not in ("brief", "check", "template", "finish", "upload", "excel"): sys.exit(__doc__)
    if a[0] in ("brief", "excel"): {"brief": brief, "excel": upload_excel}[a[0]]()
    else: globals()[a[0]](a[1])
