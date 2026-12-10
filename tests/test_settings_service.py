import json

import pytest

from app.services.settings_service import Settings, SettingsService, load_settings, save_settings, validate


@pytest.fixture
def path(tmp_path):
    return tmp_path / "settings.json"


def test_missing_file_gives_defaults(path):
    assert load_settings(path) == Settings()
    assert not path.exists()


def test_save_and_reload_roundtrip(path):
    custom = Settings(interval_seconds=10, topic="Work", position=(120, -40), click_through=True, word_color="#ffcc00")
    save_settings(path, custom)
    assert load_settings(path) == custom
    assert not path.with_name("settings.json.tmp").exists()  # atomic write cleaned up


def test_vietnamese_topic_survives_roundtrip(path):
    save_settings(path, Settings(topic="Đời sống"))
    assert "Đời sống" in path.read_text(encoding="utf-8")
    assert load_settings(path).topic == "Đời sống"


def test_corrupt_json_gives_defaults_and_keeps_backup(path):
    path.write_text("{ not json", encoding="utf-8")
    assert load_settings(path) == Settings()
    assert path.with_name("settings.json.bad").read_text(encoding="utf-8") == "{ not json"


def test_non_object_json_gives_defaults(path):
    path.write_text("[1, 2]", encoding="utf-8")
    assert load_settings(path) == Settings()


def test_invalid_fields_fall_back_individually():
    s = validate(
        {
            "interval_seconds": "fast",  # wrong type
            "background_opacity": 250,  # out of range -> clamped
            "word_font_size": 2,  # too small -> clamped
            "word_color": "red",  # not #rrggbb
            "always_on_top": 1,  # int is not bool
            "position": [10, "x"],  # malformed
            "topic": "   ",  # blank -> all topics
            "font_family": "",
            "hotkey_next": 5,
            "unknown_key": True,  # ignored
        }
    )
    d = Settings()
    assert s.interval_seconds == d.interval_seconds
    assert s.background_opacity == 100
    assert s.word_font_size == 8
    assert s.word_color == d.word_color
    assert s.always_on_top is True
    assert s.position == d.position
    assert s.topic is None
    assert s.font_family == d.font_family
    assert s.hotkey_next == d.hotkey_next


def test_interval_is_clamped():
    assert validate({"interval_seconds": 1}).interval_seconds == 5
    assert validate({"interval_seconds": 10**6}).interval_seconds == 3600


def test_partial_file_keeps_other_defaults(path):
    path.write_text(json.dumps({"interval_seconds": 20}), encoding="utf-8")
    assert load_settings(path) == Settings(interval_seconds=20)


def test_service_update_persists_and_emits(path):
    service = SettingsService(path)
    events = []
    service.changed.connect(lambda old, new: events.append((old.interval_seconds, new.interval_seconds)))

    service.update(interval_seconds=10)
    service.update(interval_seconds=10)  # no change -> no event, no write
    assert events == [(Settings().interval_seconds, 10)]
    assert SettingsService(path).settings.interval_seconds == 10  # reload from disk


def test_service_update_validates(path):
    service = SettingsService(path)
    assert service.update(background_opacity=-5).background_opacity == 0


def test_cefr_setting_accepts_levels_and_unranked_only():
    from app.services.settings_service import validate

    assert validate({"cefr": "B1"}).cefr == "B1"
    assert validate({"cefr": "unranked"}).cefr == "unranked"
    assert validate({"cefr": "Z9"}).cefr is None and validate({"cefr": 3}).cefr is None
