"""Manual live checks. Never log response bodies, headers, URLs or exceptions."""
import json
import base64
import tempfile
from pathlib import Path
from acl_factory.cloud import Remote
from acl_factory.quota import Ledger, Denied
import os
import re
import urllib.error
import urllib.parse
import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


http = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
messages = [{"role": "user", "content": "Write only the two Chinese characters for hello: 你好"}]


def check(name, url, key, valid, payload=None, header="Authorization"):
    if os.getenv("SCOPE") == "recheck" and name not in ("OpenRouter", "Mistral", "Cloudflare", "Firecrawl"):
        return "SKIPPED"
    token = os.getenv(key, "").strip()
    if not token:
        return "MISSING"
    if name == "Horde" and token == "0000000000":
        return "ANONYMOUS"
    headers = {header: ("Bearer " if header == "Authorization" else "") + token,
               "User-Agent": "ACLFactory/1.0", "Accept": "application/json"}
    data = None
    if isinstance(payload, dict):
        data = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    elif payload:
        data = payload
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    if name == "Horde":
        headers["Client-Agent"] = "ACLFactory:1.0:github.com/nikulinoffice-collab"
    status = 0
    service = "mistral-list" if name == "Mistral" else name.lower()
    if service == "mistral-list" and (data is not None or url != "https://api.mistral.ai/v1/models"):
        return "BLOCKED"
    units = 1500 if service in {"groq","zai","cloudflare","openrouter"} else 1
    try:
        ledger.reserve(service, units)
    except Denied:
        return "BLOCKED"
    try:
        req = urllib.request.Request(url, data=data, headers=headers)
        with http.open(req, timeout=30) as resp:
            status = resp.status
            ledger.observe(service, status, resp.headers)
            obj = json.loads(resp.read(2_000_000).decode("utf-8-sig"))
        if obj.get("error") or obj.get("success") is False:
            return f"{status} API_ERROR"
        if obj.get("choices") and obj["choices"][0].get("finish_reason") == "length":
            return f"{status} TRUNCATED"
        if valid(obj):
            return f"{status} PASS"
        return f"{status} UNVERIFIED"
    except urllib.error.HTTPError as error:
        ledger.observe(service, error.code, error.headers)
        return f"{error.code} HTTP_ERROR"
    except (TimeoutError, urllib.error.URLError):
        return "NETWORK_ERROR"
    except ValueError:
        return f"{status} INVALID_JSON"
    except (KeyError, TypeError, IndexError):
        return f"{status} SCHEMA"
    except Exception:
        return f"{status} INVALID_RESPONSE"


def chat(model):
    return {"model": model, "messages": messages, "max_tokens": 128}


def greeting(obj):
    return "你好" in (obj["choices"][0]["message"]["content"] or "")


def run():
    yield "Groq", check("Groq", "https://api.groq.com/openai/v1/chat/completions",
        "GROQ_API_KEY", greeting, chat("openai/gpt-oss-20b") | {"reasoning_effort": "low"})
    yield "OpenRouter", check("OpenRouter", "https://openrouter.ai/api/v1/chat/completions",
        "OPENROUTER_API_KEY", greeting, chat("openrouter/free") | {"max_tokens": 768})
    yield "Mistral-model-list", check("Mistral", "https://api.mistral.ai/v1/models",
        "MISTRAL_API_KEY", lambda x: bool(x["data"]))
    yield "ZAI", check("ZAI", "https://api.z.ai/api/paas/v4/chat/completions",
        "ZAI_API_KEY", greeting, chat("glm-4.7-flash") | {"thinking": {"type": "disabled"}})
    account = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
    if re.fullmatch("[a-fA-F0-9]{32}", account):
        yield "Cloudflare", check("Cloudflare",
            f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/v1/chat/completions",
            "CLOUDFLARE_API_TOKEN", greeting,
            chat("@cf/openai/gpt-oss-20b") | {"max_tokens": 512})
    else:
        yield "Cloudflare", "ACCOUNT_FORMAT"
    yield "Exa", check("Exa", "https://api.exa.ai/search", "EXA_API_KEY",
        lambda x: x["results"][0]["url"].startswith("http"),
        {"query": "Mandarin greetings", "type": "lite", "numResults": 1}, "x-api-key")
    yield "Firecrawl", check("Firecrawl", "https://api.firecrawl.dev/v2/scrape",
        "FIRECRAWL_API_KEY", lambda x: "python" in x["data"]["markdown"].lower(),
        {"url": "https://www.python.org/", "formats": ["markdown"], "onlyMainContent": False})
    yield "Horde", check("Horde", "https://aihorde.net/api/v2/find_user",
        "AI_HORDE_API_KEY", lambda x: x["id"] > 0 and not x.get("anonymous", False),
        header="apikey")
    yield "OCR", check("OCR", "https://api.ocr.space/parse/image", "OCRSPACE_API_KEY",
        lambda x: not x["IsErroredOnProcessing"] and x["ParsedResults"][0]["ParsedText"].strip(),
        urllib.parse.urlencode({"url": "https://dl.a9t9.com/ocr/solarcell.jpg",
                                "language": "eng"}).encode(), "apikey")


if __name__ == "__main__":
    work = tempfile.TemporaryDirectory()
    path = Path(work.name) / "probe.sqlite"
    remote = Remote(path, base64.b64decode(os.environ["FACTORY_STATE_KEY"].strip(),validate=True))
    remote.restore()
    ledger = Ledger(path,remote.checkpoint)
    failed = False
    for provider, result in run():
        if result == "SKIPPED":
            continue
        print("PROBE", provider, result, flush=True)
        failed |= not result.endswith(" PASS")
    raise SystemExit(int(failed))
