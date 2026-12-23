"""No test contacts Sarvam: the sender is always replaced and the audio is a made-up beep."""
import base64, io, json, wave
import pytest, requests
from pipeline import voice

KEY = "test-key-not-real"


def beep():
    b = io.BytesIO()
    with wave.open(b, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000); w.writeframes(b"\1\0" * 4800)
    return base64.b64encode(b.getvalue()).decode()


class Reply:
    def __init__(s, code=200, data=None): s.status_code, s.data = code, data if data is not None else {"audios": [beep()]}
    def json(s): return s.data


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(voice, "DATA", tmp_path / "data"); monkeypatch.setattr(voice, "SAMPLES", tmp_path / "samples"); monkeypatch.setattr(voice, "ENV", tmp_path / ".env")
    (tmp_path / ".env").write_text(f"SARVAM_API_KEY={KEY}\n"); sent, replies = [], []
    def send(body, k):
        sent.append((body, k)); r = replies.pop(0) if replies else Reply()
        if isinstance(r, Exception): raise r
        return r
    monkeypatch.setattr(voice, "send", send)
    return type("Api", (), {"sent": sent, "replies": replies, "dir": tmp_path})


def say(text="Hello there", speaker="ishita"): return voice.speak(text, speaker, pause=lambda s: None)


def test_request_uses_v3_and_the_current_field_names(api):
    assert say().read_bytes()[:4] == b"RIFF"; body, k = api.sent[0]
    assert body["model"] == "bulbul:v3" and body["language_code"] == "en-IN" and "target_language_code" not in body and k == KEY


def test_same_line_is_paid_for_once(api):
    assert say() == say(" Hello   there ") and len(api.sent) == 1
    say(speaker="ratan"); assert len(api.sent) == 2


def test_month_limit_is_checked_before_sending(api, monkeypatch):
    monkeypatch.setattr(voice, "DAY_LIMIT", 999)
    voice.record("x" * 33300, "ishita", "ok", True)                       # 99.90 rupees
    with pytest.raises(voice.VoiceStopped, match="limit for the month"): say("y" * 34)
    assert not api.sent
    say("y" * 33); assert len(api.sent) == 1


def test_last_months_spending_does_not_count(api):
    voice.record("x" * 33300, "ishita", "ok", True); f = voice.DATA / "voice-usage.jsonl"; row = json.loads(f.read_text()); row["date"] = "2020-01-31T10:00:00+05:30"
    f.write_text(json.dumps(row) + "\n"); assert voice.usage()["rupees"] == 0


def test_five_new_voiceovers_a_day(api):
    for i in range(5): say(f"line {i}")
    with pytest.raises(voice.VoiceStopped, match="daily limit"): say("line 6")
    say("line 1"); assert len(api.sent) == 5


@pytest.mark.parametrize("code,tries", [(429, 3), (500, 3), (503, 3), (402, 1), (403, 1), (400, 1)])
def test_retries(api, code, tries):
    api.replies.extend([Reply(code, {"error": {"message": "no"}})] * 5)
    with pytest.raises(voice.VoiceStopped) as e: say()
    assert len(api.sent) == tries and voice.usage()["rupees"] == 0 and KEY not in str(e.value)
    assert len(voice.calls()) == tries


def test_a_retry_that_works(api):
    api.replies.append(Reply(503, {})); say(); assert [r["result"] for r in voice.calls()] == ["error 503", "ok"] and voice.usage()["characters"] == 11


def test_no_answer_counts_as_spent_and_is_not_repeated(api):
    api.replies.append(requests.ReadTimeout("slow"))
    with pytest.raises(voice.VoiceStopped): say()
    assert len(api.sent) == 1 and voice.usage()["characters"] == 11


def test_empty_key_stops_before_any_call(api):
    (api.dir / ".env").write_text("SARVAM_API_KEY=\n")
    with pytest.raises(voice.VoiceStopped, match="empty"): voice.samples()
    assert not api.sent


def test_samples_and_the_key_is_never_written(api, capsys):
    voice.samples(); voice.show()
    assert sorted(p.stem for p in voice.SAMPLES.iterdir()) == sorted(voice.SAMPLE_SPEAKERS) and voice.usage()["characters"] == 5 * len(voice.SAMPLE_LINE)
    assert KEY not in capsys.readouterr().out and all(KEY.encode() not in p.read_bytes() for d in (voice.DATA, voice.SAMPLES) for p in d.rglob("*") if p.is_file())


def test_two_runs_at_once_are_refused(api):
    with voice.one_at_a_time():
        with pytest.raises(voice.VoiceStopped, match="Another"): say()
    assert not api.sent
