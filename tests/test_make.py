"""The reel must stay true to the posting, keep the link for the DM, and follow the voice."""
import json, re, shutil, subprocess, wave
import numpy as np
import pytest
from pipeline import make, store, voice
from tests.test_pipeline import by, S


def job(i, n=1): return {**by(i), "n": n}


AZ, VI = job("az:10627794"), job("wd:visa:REF090671W")


def test_good_script_is_kept():
    s, notes = make.checked(S[AZ["id"]], AZ)
    assert s["hook"] == "Code at Amazon before you graduate" and not notes


@pytest.mark.parametrize("text", ["Apply at amazon.jobs.com now", "See https://x.test", "Amazon is hiring in Kolkata"])
def test_links_and_wrong_cities_never_reach_the_reel(text):
    s, notes = make.checked({**S[AZ["id"]], "hook": text}, AZ)
    assert not make.leaks(s["hook"], AZ) and s["hook"] != text and notes


def test_real_city_is_allowed():
    assert make.checked({**S[AZ["id"]], "hook": "Amazon internship in Hyderabad"}, AZ)[0]["hook"] == "Amazon internship in Hyderabad"


@pytest.mark.parametrize("where,region,want", [
    ("Bengaluru, Hyderabad, New Delhi, Pune, Chennai", "hyderabad", ("Hyderabad", "and 4 more cities")), ("IN - Bengaluru, India", "india", ("Bengaluru", "")),
    ("India, Hyderabad, India, Bengaluru", "hyderabad", ("Hyderabad", "and Bengaluru")), ("Remote, India", "india", ("India", "Remote")),
    ("San Francisco, San Jose, United States of America", "international", ("San Francisco", "USA")), ("US, CA, Santa Clara, United States of America", "international", ("Santa Clara", "USA")),
    ("Germany, Munich", "international", ("Munich", "Germany")), ("5 Locations", "international", ("Outside India", ""))])
def test_place_comes_from_the_posting(where, region, want):
    assert make.place({"location": where, "region": region}) == want


def test_invented_pay_is_removed():
    s, _ = make.checked({**S[VI["id"]], "hook": "Earn 12 LPA at Visa"}, VI)
    assert "12" not in s["hook"]


def test_caption_has_the_safety_lines(monkeypatch):
    monkeypatch.setattr(make, "today", lambda: {"day": "2026-12-23", "jobs": []})
    c = make.caption(make.plain(AZ), AZ, {"keyword": "LINK"})
    assert "Location: Hyderabad and 4 more cities." in c and "Comment LINK" in c and "Never pay anyone for a job" in c and "Not affiliated with Amazon" in c and c.count("#") <= 5 and not make.leaks(c, AZ)


@pytest.mark.skipif(not (shutil.which("node") and shutil.which("ffmpeg")), reason="needs node and ffmpeg")
def test_renderer_makes_a_real_video(tmp_path):
    page = tmp_path / "page"; page.mkdir()
    (page / "index.html").write_text("""<!doctype html><html data-composition-variables='[{"id":"a","type":"color","default":"#ff0000"}]'><body style="margin:0;background:var(--a)">
<div id=root data-duration=3 data-fps=5><div class=clip data-start=1 data-duration=1 style="width:500px;height:500px;background:#fff"></div></div>
<script>window.__reel.getVariables();window.__timelines={main:{time(){}}}</script></body></html>""", encoding="utf-8")
    (tmp_path / "v.json").write_text('{"duration": 4, "warp": [[0, 0], [2, 1], [4, 3]]}')
    r = subprocess.run(["node", "render/render.mjs", str(page), str(tmp_path / "v.json"), str(tmp_path / "o.mp4"), "--workers", "1"], capture_output=True, text=True, timeout=90)
    assert r.returncode == 0, r.stderr
    p = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(tmp_path / "o.mp4")], capture_output=True, text=True).stdout)["streams"][0]
    assert (p["width"], p["height"], p["nb_frames"], p["pix_fmt"]) == (1080, 1920, "20", "yuv420p")


CFG = {"keyword": "LINK", "tts": {"speaker": "ishita"}}


def test_script_with_ending_stays_under_220_and_every_sentence_is_whole():
    s = {"hook": "Test NVIDIA chips before they exist", "role": "ASIC Verification Engineer", "who": "CS or electronics grads", "skills": ["Embedded C", "Machine Learning", "Data Structures"]}
    body = make.voice_script(s, AZ); full = " ".join(body + [voice.ending()])
    assert len(full) < 220 and all(x[-1] in ".!?" for x in body) and len(body) == 4 and full.endswith("Follow for daily jobs!")


def test_a_script_that_is_too_long_stops_instead_of_being_cut():
    with pytest.raises(SystemExit, match="Rewrite"): make.voice_script({"voice_script": ["word " * 40]}, AZ)


@pytest.mark.parametrize("parts", [[1, 1, 1, 1, 4], [3.2, 2, 3.5, 2.8, 4.4], [.5, 5, .5, 5, 3]])
def test_each_line_gets_its_scene_and_nothing_overlaps(parts):
    said, end, warp = make.fit(parts)
    assert all(a + p < b for a, p, b in zip(said, parts, said[1:])) and said[-1] + parts[-1] < end
    assert warp[0] == [0, 0] and warp[-1] == [end, 12.4] and all(a[0] < b[0] and a[1] < b[1] for a, b in zip(warp, warp[1:]))
    for at, scene in zip(said, make.SCENES): assert -.001 <= at - make.real_time(scene, warp) < .12


def speech(sentences, sr=24000):
    """Mock speech: a tone for each sentence, as long as its text, with short breaks for words and a longer one after a sentence."""
    out = [np.zeros(2400)]
    for s in sentences:
        for w in s.split(): t = np.arange(int(sr * .055 * len(w))) / sr; out += [.3 * np.sin(2 * np.pi * 180 * t), np.zeros(int(sr * .05))]
        out.append(np.zeros(int(sr * .3)))
    return np.concatenate(out), sr


def test_split_finds_the_sentences():
    lines = ["6 months of experience? Try Visa.", "The role: Data Engineer.", "Skills: Java and Python.", "It's in Bengaluru."]; a, sr = speech(lines); cuts = voice.split(a, sr, lines)
    want = [sum(len(speech([x])[0]) - 2400 for x in lines[:i]) + 2400 for i in range(4)]
    assert len(cuts) == 4 and all(abs(c[0] - w) < sr * .06 for c, w in zip(cuts, want))
    assert voice.split(np.sin(np.arange(sr)) * .3, sr, lines) is None


def test_voice_step_with_mock_audio(tmp_path, monkeypatch):
    j = {**AZ, "n": 1}; said = []
    monkeypatch.setattr(store, "REELS", tmp_path); monkeypatch.setattr(store, "settings", lambda: {**store.DEFAULTS, **CFG}); monkeypatch.setattr(store, "JOBS", tmp_path / "jobs")
    monkeypatch.setattr(make, "today", lambda: {"day": "2026-12-23", "jobs": [j]})
    def speak(text, *a, **k):
        said.append(text); p = tmp_path / f"{len(said)}.wav"; a, sr = speech(re.findall(r"[^.!?]+[.!?]", text))
        with wave.open(str(p), "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((a * 32767).astype("<i2").tobytes())
        return p
    monkeypatch.setattr(voice, "speak", speak); store.save(tmp_path / "1" / "script.json", {**S[AZ["id"]], "hook": "Amazon wants 2028 graduates", "design": "locked"})
    with pytest.raises(SystemExit, match="Make the voice first"): make.timing(1)
    make.voice(1); t = make.timing(1); v = store.load(tmp_path / "1" / "vars.json", {})
    assert said[0] == voice.ending() and len(said) == 2 and len(t["cues"]) == 5 and v["duration"] == t["duration"] == t["warp"][-1][0]
    assert abs(len(np.load(tmp_path / "1" / "voice.npy")) / 48000 - t["duration"]) < .01
    store.save(tmp_path / "1" / "script.json", {**store.load(tmp_path / "1" / "script.json", {}), "design": "pictogram"}); make.voice(1); t = make.timing(1)
    assert t["warp"] == [] and len(t["cues"]) == 5 and t["cues"][-1]["end"] <= t["duration"]      # this design follows the spoken lines itself
    own = ["Amazon wants interns.", "It is a software role.", "Python helps a lot.", "Work from Hyderabad."]
    store.save(tmp_path / "1" / "script.json", {**store.load(tmp_path / "1" / "script.json", {}), "voice_script": own}); make.voice(1); assert said[-1] == " ".join(own) and make.timing(1)
    store.save(tmp_path / "1" / "script.json", {**store.load(tmp_path / "1" / "script.json", {}), "voice_script": None, "hook": "Other words here"})
    with pytest.raises(SystemExit, match="words changed"): make.timing(1)


def test_ready_made_design_has_no_yellow_and_loops():
    for c in make.COLOURS:
        c = c.split("|"); assert len(c) == 5 and c[0] == c[4] and "yellow" not in c and all(a != b for a, b in zip(c, c[1:]))
    assert [make.icon(r) for r in ("ASIC Verification Engineer", "Data Engineer", "Product Designer Intern", "People Support Associate", "SDE Intern", "Associate")] == ["chip", "data", "design", "people", "code", "bag"]


def test_cue_sounds_stay_inside_the_reel():
    said, end, _ = make.fit([2, 1.4, 1.7, 1.1, 3.4], None); cues = [{"start": a, "end": a + 1} for a in said]
    fx = make.cue_sounds({"skills": ["a", "b", "c"]}, {"keyword": "LINK"}, cues, end)
    assert all(0 <= t < end for _, t, _ in fx) and sum(n == "click" for n, _, _ in fx) == 4
