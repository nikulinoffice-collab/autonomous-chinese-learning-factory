"""Strict production profile; legacy demo configuration remains independent."""
from dataclasses import dataclass, fields
import json
from pathlib import Path

@dataclass(frozen=True)
class ProductionConfig:
    schema: str = "acl.production.v1"
    explanation_language: str = "en-US"
    learning_language: str = "zh-CN"
    audience: str = "US adult beginners"
    duration_seconds: int = 600
    voice_gender: str = "male"
    cadence: str = "daily"
    timezone: str = "America/New_York"
    budget_usd: int = 0
    publication_mode: str = "disabled"
    runtime: str = "cloud_only"
    operator_device: str = "phone"
    local_computer_required: bool = False

    def __post_init__(self):
        for field in fields(self):
            value = getattr(self, field.name)
            if type(value) is not type(field.default) or value != field.default:
                raise ValueError("invalid production setting: " + field.name)

def load_production(path=None):
    if path is None:
        path = Path(__file__).resolve().parents[2] / "config/production.json"
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate setting: " + key)
            result[key] = value
        return result
    data = json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique)
    if not isinstance(data, dict) or set(data) != {f.name for f in fields(ProductionConfig)}:
        raise ValueError("invalid production profile fields")
    return ProductionConfig(**data)
