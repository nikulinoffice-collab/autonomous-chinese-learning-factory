"""Fixed free-tier routes for a single bounded team run. No automatic paid fallback."""

import http.client
import json
import os
import re
import time

from .quota import Denied

# (provider, secret, host, path, model). Never accept URLs or keys from agents.
ROUTES = {
    "openai/gpt-oss-20b": (
        "groq",
        "GROQ_API_KEY",
        "api.groq.com",
        "/openai/v1/chat/completions",
        "openai/gpt-oss-20b",
    ),
    "glm-4.7-flash": (
        "zai",
        "ZAI_API_KEY",
        "api.z.ai",
        "/api/paas/v4/chat/completions",
        "glm-4.7-flash",
    ),
    "cf/gpt-oss-120b": (
        "cloudflare",
        "CLOUDFLARE_API_TOKEN",
        "api.cloudflare.com",
        "/client/v4/accounts/{account}/ai/v1/chat/completions",
        "@cf/openai/gpt-oss-120b",
    ),
    "cf/gpt-oss-20b": (
        "cloudflare",
        "CLOUDFLARE_API_TOKEN",
        "api.cloudflare.com",
        "/client/v4/accounts/{account}/ai/v1/chat/completions",
        "@cf/openai/gpt-oss-20b",
    ),
    "openrouter/free": (
        "openrouter",
        "OPENROUTER_API_KEY",
        "openrouter.ai",
        "/api/v1/chat/completions",
        "openrouter/free",
    ),
}


def post(host, path, token, body):
    connection = http.client.HTTPSConnection(
        host, timeout=85 if host == "api.z.ai" else 40
    )
    try:
        connection.request(
            "POST",
            path,
            json.dumps(body).encode(),
            {
                "Authorization": "Bearer " + token,
                "Content-Type": "application/json",
                "User-Agent": "ACLFactory/1.0",
            },
        )
        response = connection.getresponse()
        if response.status != 200:
            if host == "api.z.ai":
                try:
                    code = json.loads(response.read(4096))["error"]["code"]
                    if re.fullmatch("[0-9]{3,5}", str(code)):
                        print("ZAI response code", code, flush=True)
                except (KeyError, TypeError, ValueError):
                    pass
            return response.status, {}, response.headers
        return 200, json.loads(response.read(256000)), response.headers
    finally:
        connection.close()


class Budget:
    def __init__(self, transport=post, *, ledger=None):
        self.ledger = ledger
        self.transport = transport
        self.calls = {}
        self.reserved = 0
        self.blocked = set()
        self.models = {}

    def generate(self, route, prompt, limit):
        if route not in ROUTES or not 1 <= limit <= 1024:
            raise Denied("route")
        name, key, host, path, model = ROUTES[route]
        if name in self.blocked:
            raise Denied("cooldown")
        # UTF-8 bytes plus wrapper allowance provide a conservative input estimate.
        reserve = len(prompt.encode()) + 256 + limit
        if (
            reserve > 4000
            or self.reserved + reserve > 16000
            or sum(self.calls.values()) >= 4
        ):
            raise Denied("run_budget")
        # A second Groq request can cover the writer. Two reservations fit 8K TPM.
        limit_calls = 2 if name == "groq" else 1
        if getattr(self, "lesson_mode", False):
            from .lesson_budget import RemoteLedger

            if route not in (
                "openrouter/free",
                "glm-4.7-flash",
                "openai/gpt-oss-20b",
                "cf/gpt-oss-120b",
            ):
                raise Denied("not_free")
            if name in ("groq", "cloudflare") and not isinstance(
                self.ledger, RemoteLedger
            ):
                raise Denied("not_free")
            limit_calls = 4
        if self.calls.get(name, 0) >= limit_calls:
            raise Denied("provider_budget")
        token = os.getenv(key, "").strip()
        if not token:
            raise Denied("missing_key")
        if name == "cloudflare":
            account = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
            if not re.fullmatch("[a-fA-F0-9]{32}", account):
                raise Denied("account")
            path = path.format(account=account)
        if self.ledger is not None:
            self.ledger.reserve(name, reserve)
        self.calls[name] = self.calls.get(name, 0) + 1
        self.reserved += reserve
        body = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": limit,
        }
        if name == "groq":
            body["reasoning_effort"] = "low"
        if name == "zai":
            body["thinking"] = {"type": "disabled"}
            if (
                getattr(self, "lesson_mode", False)
                and getattr(self, "role", "") == "writer"
            ):
                body["response_format"] = {"type": "json_object"}
        if name == "zai" and getattr(self, "structured_review", False):
            body["response_format"] = {"type": "json_object"}
        if name == "openrouter":
            if getattr(self, "lesson_mode", False):
                direct = getattr(self, "direct_free", None)
                if direct:
                    if direct not in getattr(self, "free_ids", ()) or not re.fullmatch(
                        r"[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+:free", direct
                    ):
                        raise Denied("not_free")
                    body["model"] = direct
                if getattr(self, "structured_review", False):
                    body["response_format"] = {"type": "json_object"}
                body["reasoning"] = {"enabled": False}
                if getattr(self, "role", "") == "writer":
                    body["response_format"] = {"type": "json_object"}
            body["provider"] = {"max_price": {"prompt": 0, "completion": 0}}
        start = time.monotonic()
        try:
            from .recovery import current

            job = current.get()
            status, data = 0, {}
            try:
                status, data, *headers = self.transport(host, path, token, body)
            finally:
                self.usage = (data.get("usage") or {}) if isinstance(data, dict) else {}
                if job:
                    usage = data.get("usage") if isinstance(data, dict) else None
                    job.call(
                        "usage",
                        value=dict(
                            role=self.role,
                            route=route,
                            status=status,
                            model=(
                                data.get("model")
                                if isinstance(data, dict)
                                and isinstance(data.get("model"), str)
                                and re.fullmatch(
                                    r"[a-zA-Z0-9@_:./-]{1,120}", data["model"]
                                )
                                else None
                            ),
                            reserve=reserve,
                            tokens={
                                k: v
                                for k, v in (
                                    usage if isinstance(usage, dict) else {}
                                ).items()
                                if k
                                in (
                                    "prompt_tokens",
                                    "completion_tokens",
                                    "total_tokens",
                                )
                                and type(v) == int
                            },
                        ),
                    )
            if self.ledger is not None:
                self.ledger.observe(name, status, headers[0] if headers else {})
            print(
                "API",
                name,
                status,
                "reserved",
                reserve,
                "seconds",
                round(time.monotonic() - start, 1),
                flush=True,
            )
            if status != 200:
                if not (
                    name == "openrouter"
                    and getattr(self, "direct_free", None)
                    and status in (400, 404, 502, 503)
                ):
                    self.blocked.add(name)
                raise Denied("quota" if status == 429 else "http_" + str(status))
            actual = data.get("model", model) if isinstance(data, dict) else model
            if not isinstance(actual, str) or not re.fullmatch(
                r"[a-zA-Z0-9@_:./-]{1,120}", actual
            ):
                raise Denied("model")
            if getattr(self, "lesson_mode", False) and (
                not data.get("model")
                or data["choices"][0].get("finish_reason") != "stop"
            ):
                raise Denied("incomplete")
            self.models[route] = actual
            answer = data["choices"][0]["message"]["content"]
            if not isinstance(answer, str) or not answer.strip() or len(answer) > 5000:
                raise Denied("empty")
            return answer
        except (
            OSError,
            ValueError,
            TypeError,
            IndexError,
            KeyError,
            http.client.HTTPException,
        ):
            raise Denied("transport_or_schema") from None

    def complete(self, route, prompt, limit):
        try:
            return self.generate(route, prompt, limit)
        except Denied as exc:
            if str(exc) not in {
                "quota",
                "transport_or_schema",
                "empty",
                "http_503",
                "http_502",
            }:
                raise
            print("RESERVE", str(exc), flush=True)
            if route == "glm-4.7-flash" and "groq" not in self.blocked:
                return self.generate("openai/gpt-oss-20b", prompt, limit)
            return self.generate("openrouter/free", prompt, limit)
