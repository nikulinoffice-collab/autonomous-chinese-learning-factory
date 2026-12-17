import json
from dataclasses import asdict
from pathlib import Path
import pytest
from acl_factory.configuration import ProductionConfig, load_production

def test_repository_profile():
    assert load_production() == ProductionConfig()
    demo = json.loads((Path(__file__).resolve().parents[1] / "config/project.json").read_text())
    assert demo["explanation_language"] == "ru"
    assert demo["video_duration_minutes"] == 3

@pytest.mark.parametrize("key,value", [
    ("budget_usd", 1), ("budget_usd", False), ("duration_seconds", 600.0),
    ("voice_gender", "female"), ("publication_mode", "public"),
    ("cadence", "weekly"), ("explanation_language", "ru"),
    ("learning_language", "en-US"), ("local_computer_required", True)])
def test_invalid_profile(tmp_path, key, value):
    data = asdict(ProductionConfig())
    data[key] = value
    path = tmp_path / "profile.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        load_production(path)

@pytest.mark.parametrize("change", ["missing", "extra", "duplicate"])
def test_schema(tmp_path, change):
    data = asdict(ProductionConfig())
    if change == "missing":
        del data["schema"]
    if change == "extra":
        data["unknown"] = 1
    raw = json.dumps(data)
    if change == "duplicate":
        raw = raw[:-1] + ', "budget_usd": 0}'
    path = tmp_path / "profile.json"
    path.write_text(raw)
    with pytest.raises(ValueError):
        load_production(path)
