"""Offline comparison of sanitized sent events. No prompts, API calls or generated text."""

import json
import re
import sys

from acl_factory.free_routes import weight
from acl_factory.model_routing import score


def report(events):
    rows = [
        r for r in events if r.get("sent") and r.get("role") in ("dialog1", "dialog2")
    ]
    print(
        "model provider sent accepted limited empty_length known_tokens unknown old_base new_dialog2"
    )
    for model in sorted({e["model"] for e in rows}):
        if not re.fullmatch("[a-z0-9]{1,120}", model):
            continue
        for provider in ("cloudflare", "openrouter", "zai", "groq"):
            sample = [
                e
                for e in rows
                if e["model"] == model
                and e.get("provider", "zai" if model == "glm47flash" else "openrouter")
                == provider
            ]
            if not sample:
                continue
            print(
                model,
                provider,
                len(sample),
                sum(e["code"] == "valid" for e in sample),
                sum(e["code"] == "quota" for e in sample),
                sum(e["code"] == "length" and not e.get("chars") for e in sample),
                sum(e.get("tokens") or 0 for e in sample),
                sum(e.get("tokens") is None for e in sample),
                score(sample, "dialog2", model),
                weight(rows, "dialog2", model, provider),
            )


if __name__ == "__main__":
    report(json.load(sys.stdin))
