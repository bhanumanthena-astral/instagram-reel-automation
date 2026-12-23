"""The reel must stay true to the posting and keep the place for the DM."""
import json, shutil, subprocess
import pytest
from pipeline import make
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
    (tmp_path / "v.json").write_text("{}")
    r = subprocess.run(["node", "render/render.mjs", str(page), str(tmp_path / "v.json"), str(tmp_path / "o.mp4"), "--workers", "1"], capture_output=True, text=True, timeout=90)
    assert r.returncode == 0, r.stderr
    p = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(tmp_path / "o.mp4")], capture_output=True, text=True).stdout)["streams"][0]
    assert (p["width"], p["height"], p["nb_frames"], p["pix_fmt"]) == (1080, 1920, "15", "yuv420p")


def test_a_long_hook_moves_the_voice_instead_of_stopping_the_reel():
    talk = lambda t, room: len(t) * .062
    said = make.voice_plan([["Amazon wants twenty twenty eight graduates."], ["SDE Intern."], ["Is this you? CS students.", "Is this you?"], ["It's in Hyderabad. The apply link is in your DM.", "Hyderabad."], ["Comment link for the apply link."]], talk)
    assert len(said) == 5 and all(a + talk(t, r) <= b + .001 for (a, r, t), (b, _, _) in zip(said, said[1:])) and said[-1][0] + talk(said[-1][2], 0) <= 12.3


def test_a_line_that_never_fits_is_left_out_but_the_ask_stays():
    said = make.voice_plan([["Hook."], ["x" * 200], ["Is this you?"], ["Pune."], ["Comment link for it."]], lambda t, room: len(t) * .062)
    assert [t for _, _, t in said] == ["Hook.", "Is this you?", "Pune.", "Comment link for it."]
