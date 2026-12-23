import pytest


@pytest.fixture(autouse=True)
def no_paid_calls(monkeypatch, tmp_path):
    """Tests can never spend money: the sender is blocked and the key and usage file are out of reach."""
    from pipeline import voice
    def blocked(*a): raise AssertionError("A test tried to contact Sarvam")
    monkeypatch.setattr(voice, "send", blocked); monkeypatch.setattr(voice, "DATA", tmp_path / "voice-data"); monkeypatch.setattr(voice, "ENV", tmp_path / "no.env")
