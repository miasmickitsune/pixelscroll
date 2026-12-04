from fastapi.testclient import TestClient
from app.main import app
from app.pipelines.audio import _voice_for_beat, audio_signature
from app.schemas import ProjectSettingsUpdate
import pytest


def test_voice_selection_preserves_existing_character_override():
    settings = {"narrator_voice_id": "am_onyx", "narrator_speed": 0.9}
    beat = {"primary_character_id": "c"}
    chars = {"c": {"voice_id": "af_heart", "voice_speed": 1.15}}
    assert _voice_for_beat({"mode": "single_narrator"}, settings, beat, chars) == ("am_onyx", 0.9)
    assert _voice_for_beat({"mode": "multi_voice"}, settings, beat, chars) == ("af_heart", 1.15)
    assert _voice_for_beat({"mode": "multi_voice"}, settings, beat, {"c": {"voice_id": None}}) == ("am_onyx", 0.9)
    assert _voice_for_beat({"mode": "multi_voice"}, {}, {"primary_character_id": None}, {}) == ("af_heart", 1.0)
    assert audio_signature("sample", "am_onyx", 1.0) != audio_signature("sample", "am_onyx", 0.9)


def test_settings_speed_bounds():
    from pydantic import ValidationError
    assert ProjectSettingsUpdate(narrator_speed=0.9).narrator_speed == 0.9
    for bad in [0.49, 2.01]:
        with pytest.raises(ValidationError):
            ProjectSettingsUpdate(narrator_speed=bad)


def test_audition_endpoint_validation_and_response(monkeypatch):
    import app.main as main
    calls = []
    def fake(text, voice, speed):
        calls.append((text, voice, speed))
        return b"RIFF-test"
    monkeypatch.setattr(main, "audition_voice", fake)
    client = TestClient(app)
    result = client.post("/api/narration/audition", json={"text": "  Custom text  ", "voice_id": "am_onyx", "speed": 0.9})
    assert result.status_code == 200
    assert result.headers["content-type"] == "audio/wav"
    assert result.headers["cache-control"] == "no-store"
    assert calls == [("Custom text", "am_onyx", 0.9)]
    for data in [{"text": "", "voice_id": "am_onyx"}, {"text": "x"*501, "voice_id": "am_onyx"},
                 {"text": "hi", "voice_id": "../unsafe"}, {"text": "hi", "voice_id": "am_onyx", "speed": 3}]:
        assert client.post("/api/narration/audition", json=data).status_code == 422
    assert len(calls) == 1
