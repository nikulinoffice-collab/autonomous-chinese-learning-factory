"""Fixed free-tier routes for a single bounded team run. No automatic paid fallback."""

import http.client
import json
import os
import re
import time

from . import free_routes as free
from .quota import Denied

# (provider, secret, host, path, model). Never accept URLs or keys from agents.
ROUTES = {
    free.CF: (
        "cloudflare",
        "CLOUDFLARE_API_TOKEN",
        "api.cloudflare.com",
        "/client/v4/accounts/{account}/ai/v1/chat/completions",
        free.CF_MODEL,
    ),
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


def rejection(data):
    """Reduce untrusted errors to fixed categories. Never persist echoed input."""
    err = data.get("error") if isinstance(data, dict) else None
    if not isinstance(err, dict):
        return "bad_request"
    meta = err.get("metadata")
    parts = [err.get(k) for k in ("code", "type", "param", "message")]
    if isinstance(meta, dict):
        parts.extend(meta.get(k) for k in ("error_type", "raw", "param"))
    msg = " ".join(x[:4096].lower() for x in parts if isinstance(x, str))
    if any(
        x in msg for x in ("moderation", "content_filter", "safety", "content policy")
    ):
        return "policy"
    if "json_validate_failed" in msg or BROKEN.search(msg):
        return "output"
    if "context_length" in msg or "context length" in msg or "context window" in msg:
        return "context"
    if "max_tokens_exceeded" in msg or "finish_reason_length" in msg:
        return "output"
    if "token_limit_exceeded" in msg:
        return "token_budget"
    if "response_format" in msg or "json_object" in msg:
        return "format"
    if "reasoning" in msg or "thinking" in msg:
        return "reasoning"
    if "max_tokens" in msg or "max_completion_tokens" in msg:
        return "limit"
    return "bad_request"


BROKEN = re.compile("failed to (?:generate|validate) json")


def garbled(data):
    """Groq answers 400 when the model wrote broken JSON. The request itself was right."""
    err = data.get("error") if isinstance(data, dict) else None
    text = f"{err.get('code')} {err.get('message')}".lower() if isinstance(err, dict) else ""
    return "json_validate_failed" in text or bool(BROKEN.search(text))


def scope429(data):
    error = data.get("error") if isinstance(data, dict) else None
    meta = error.get("metadata") if isinstance(error, dict) else None
    if isinstance(meta, dict) and meta.get("scope") == "model":
        return "model"
    return "provider"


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
            if host == "openrouter.ai":
                try:
                    detail = json.loads(response.read(16384))
                except (ValueError, RecursionError):
                    detail = {}
                return (
                    response.status,
                    {
                        "category": rejection(detail),
                        **(
                            {
                                "scope": scope429(detail),
                                "signals": free.rate(detail, response.headers),
                            }
                            if response.status == 429
                            else {}
                        ),
                    },
                    response.headers,
                )
            if host == "api.groq.com" and response.status == 400:
                # Only the kind of the mistake goes on. The body repeats what the model wrote.
                try:
                    broken = garbled(json.loads(response.read(65536)))
                except (ValueError, RecursionError):
                    broken = False
                return 400, {"error": {"code": "json_validate_failed"}} if broken else {}, response.headers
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
        self.truncated = False
        # A whole talk by GPT-OSS on Groq gets time to think. The database says when it allows that much.
        from .model_routing import ROOM, THINKING

        long = getattr(self, "roomy", False) and getattr(self, "smart", False) and route == "openai/gpt-oss-20b"
        most = ROOM if long else 4000
        ceiling = THINKING if long else 2500 if getattr(self, "lesson_mode", False) else 1024
        if route not in ROUTES or type(limit) is not int or not 1 <= limit <= ceiling:
            raise Denied("route")
        name, key, host, path, model = ROUTES[route]
        if name in self.blocked:
            raise Denied("cooldown")
        # UTF-8 bytes plus wrapper allowance provide a conservative input estimate.
        reserve = len(prompt.encode()) + 256 + limit
        if (
            reserve > most
            or self.reserved + reserve > 16000
            or sum(self.calls.values()) >= (5 if getattr(self, "split", False) else 4)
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
                free.CF,
            ):
                raise Denied("not_free")
            if name in ("groq", "cloudflare") and not isinstance(
                self.ledger, RemoteLedger
            ):
                raise Denied("not_free")
            limit_calls = 5 if getattr(self, "split", False) else 4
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
        body = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": limit,
        }
        if route == free.CF:
            if not getattr(self, "smart", False) or not self.probes.get(
                "cloudflare", {}
            ).get("listed"):
                raise Denied("not_free")
            body["chat_template_kwargs"] = {"enable_thinking": False}
        if name == "groq":
            body["reasoning_effort"] = "medium" if long else "low"
            target = getattr(self, "groq_model", None)
            if target:
                if not (
                    getattr(self, "smart", False)
                    and target in free.groq_targets(self)
                ):
                    raise Denied("not_free")
                body["model"] = target
                if target.startswith("qwen/"):
                    body["reasoning_effort"] = "none"
                if target.startswith("qwen/") or self.role == "reviewer":
                    body["response_format"] = {"type": "json_object"}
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
                if getattr(self, "reasoning_supported", False):
                    brief = getattr(self, "brief_thinking", None)
                    if brief is None:
                        body["reasoning"] = {"enabled": False}
                    elif brief:
                        body["reasoning"] = {"effort": "low"}
                if getattr(self, "role", "") == "writer":
                    body["response_format"] = {"type": "json_object"}
                if getattr(self, "plain_json", False):
                    body.pop("response_format", None)
            body["provider"] = {"max_price": {"prompt": 0, "completion": 0}}
        structured = False
        # Only the plain JSON mode of Qwen is confirmed by real answers.
        supports_schema = (name == "groq" and not body["model"].startswith("qwen/")) or (
            name == "openrouter"
            and "structured_outputs"
            in getattr(getattr(self, "free_ids", None), "params", {}).get(
                getattr(self, "direct_free", None), ()
            )
            and not getattr(self, "plain_json", False)
        )
        if (
            supports_schema
            and getattr(self, "smart", False)
            and getattr(self, "shape", None)
        ):
            from .section_repair import schema

            spec = schema(self.shape)
            extra = len(json.dumps(spec).encode())
            if (
                not self.profile.get("skip_schema")
                and reserve + extra <= most
                and self.reserved + reserve + extra <= 16000
            ):
                reserve += extra
                structured = True
                body["response_format"] = spec
            elif name == "groq":
                # The schema was refused or has no room beside a long draft, the plain JSON mode costs nothing.
                body["response_format"] = {"type": "json_object"}
        self.failure = None
        if name == "openrouter" and getattr(self, "sync_router", False):
            free.check_router(self)
        if self.ledger is not None:
            self.ledger.reserve(name, reserve)
        self.calls[name] = self.calls.get(name, 0) + 1
        self.reserved += reserve
        start = time.monotonic()
        try:
            from .recovery import current

            job = current.get()
            # The finally block reads headers even when the transport raises.
            status, data, headers = 0, {}, []
            try:
                status, data, *headers = self.transport(host, path, token, body)
                if name == "groq" and status == 400 and garbled(data):
                    self.failure = "output"
                if name == "openrouter" and isinstance(data, dict):
                    if status == 200 and isinstance(data.get("error"), dict):
                        embedded = data["error"].get("code")
                        status = (
                            embedded
                            if type(embedded) is int and 400 <= embedded <= 599
                            else 502
                        )
                    if status == 400:
                        reason = data.get("category")
                        if reason not in (
                            "format",
                            "reasoning",
                            "limit",
                            "output",
                            "context",
                            "token_budget",
                            "policy",
                            "bad_request",
                        ):
                            reason = rejection(data)
                        self.failure = reason
                        print(
                            "OpenRouter 400",
                            reason,
                            "model",
                            body["model"],
                            "parameters",
                            sorted(body),
                            "limit",
                            limit,
                            flush=True,
                        )
            finally:
                from .script_state import metrics

                self.measurements = metrics(data)
                if name == "groq" and getattr(self, "smart", False):
                    from .quota import _number

                    self.measurements["structured"] = structured
                    hdr = {
                        k.lower(): v for k, v in (headers[0] if headers else {}).items()
                    }
                    for label in (
                        "limit-requests",
                        "limit-tokens",
                        "remaining-requests",
                        "remaining-tokens",
                    ):
                        value = _number(hdr.get("x-ratelimit-" + label))
                        if value is not None:
                            self.measurements["groq_" + label.replace("-", "_")] = value
                    if (
                        self.measurements.get("groq_remaining_requests", 1) == 0
                        and not getattr(self, "groq_model", None)
                        or self.measurements.get("groq_remaining_tokens", 4000) < 4000
                    ):
                        self.blocked.add(name)
                self.http_status = status or None
                if status == 429:
                    signals = free.rate(data, headers[0] if headers else {})
                    if (
                        name == "openrouter"
                        and self.transport is post
                        and isinstance(data, dict)
                        and isinstance(data.get("signals"), dict)
                    ):
                        signals = data["signals"]
                    self.measurements.update(signals)
                self.usage = (data.get("usage") or {}) if isinstance(data, dict) else {}
                if job:
                    usage = data.get("usage") if isinstance(data, dict) else None
                    job.call(
                        "usage",
                        value={
                            "role": self.role,
                            **self.measurements,
                            "route": route,
                            "status": status,
                            "model": (
                                data.get("model")
                                if isinstance(data, dict)
                                and isinstance(data.get("model"), str)
                                and re.fullmatch(
                                    r"[a-zA-Z0-9@_:./-]{1,120}", data["model"]
                                )
                                else None
                            ),
                            "reserve": reserve,
                            "tokens": {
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
                        },
                    )
            observed = headers[0] if headers else {}
            if getattr(self, "v161", False):
                from .lesson_budget import throttle

                direct = getattr(self, "direct_free", None)
                # Groq counts each model on its own, so one busy model says nothing about the others.
                groq = getattr(self, "groq_model", None) if name == "groq" else None
                own = groq or direct
                if status == 429:
                    observed = {
                        **dict(observed),
                        "retry-after": str(self.measurements["reset_seconds"]),
                    }
                scoped = status == 429 and bool(
                    groq
                    or direct
                    and isinstance(data, dict)
                    and (
                        data.get("scope") == "model"
                        or scope429(data) == "model"
                        or self.measurements.get("limit_source")
                        in ("upstream_provider_shared_pool", "model")
                    )
                )
                self.scope = (
                    ("model" if scoped else "provider") if status == 429 else None
                )
                self.wait_seconds = throttle(
                    self.rate_state, own if scoped else name, status, observed
                )
                if (
                    status == 429
                    and name == "openrouter"
                    and self.measurements.get("limit_source")
                    == "openrouter_free_tier_per_day"
                ):
                    self.wait_seconds = max(
                        self.measurements.get("reset_seconds", 0),
                        86400 - int(time.time()) % 86400,
                    )
                if own and status == 200:
                    self.rate_state.pop(own, None)
                if groq and scoped:
                    # The model waits in route_holds. The database pauses the provider for a minute.
                    observed = {**dict(observed), "retry-after": "60"}
                if status == 429 and not scoped:
                    observed = {**dict(observed), "retry-after": str(self.wait_seconds)}
                if scoped and self.ledger is not None:
                    # DB enforces a brief provider-wide cooling period as well.
                    self.blocked.add(name)
            if self.ledger is not None:
                self.ledger.observe(name, status, observed)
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
                    and (
                        status == 400
                        or (
                            getattr(self, "direct_free", None)
                            and status in (404, 502, 503)
                        )
                    )
                ):
                    self.blocked.add(name)
                raise Denied("quota" if status == 429 else "http_" + str(status))
            if not isinstance(data, dict):
                raise Denied("transport_or_schema")
            choices = data.get("choices")
            if (
                not isinstance(choices, list)
                or not choices
                or not isinstance(choices[0], dict)
            ):
                raise Denied("transport_or_schema")
            actual = data.get("model", model)
            if not isinstance(actual, str) or not re.fullmatch(
                r"[a-zA-Z0-9@_:./-]{1,120}", actual
            ):
                raise Denied("model")
            self.models[route] = actual
            if getattr(self, "lesson_mode", False) and (
                not data.get("model")
                or data["choices"][0].get("finish_reason") != "stop"
            ):
                choice = data["choices"][0]
                finish = choice.get("finish_reason")
                usage = data.get("usage")
                used = (
                    usage.get("completion_tokens") if isinstance(usage, dict) else None
                )
                self.truncated = bool(data.get("model")) and (
                    finish in ("length", "max_tokens", "max_output_tokens")
                    or (
                        finish in (None, "incomplete")
                        and type(used) is int
                        and used >= limit
                    )
                )
                if (
                    self.truncated
                    and getattr(self, "v161", False)
                    and isinstance(choice.get("message"), dict)
                ):
                    self.fragment = choice["message"].get("content")
                raise Denied("incomplete")
            if not isinstance(choices[0].get("message"), dict):
                raise Denied("transport_or_schema")
            answer = data["choices"][0]["message"]["content"]
            if not isinstance(answer, str) or not answer.strip() or len(answer) > 5000:
                raise Denied("empty")
            return answer
        except (
            OSError,
            ValueError,
            TypeError,
            RecursionError,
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
