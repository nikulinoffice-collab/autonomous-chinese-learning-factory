"""Opt-in tools for trusted application inputs only. No arbitrary URL or agent code."""
import base64
import http.client
import json
import os
from urllib.parse import urlencode

from .gateway import Denied


class LessonTools:
    def __init__(self, ledger=None):
        self.ledger = ledger
        self.used = set()

    def _call(self, service, key, host, path, header, payload=None):
        token = os.getenv(key, "").strip()
        if not token or service in self.used:
            raise Denied("missing_key_or_tool_limit")
        if self.ledger is not None:
            self.ledger.reserve(service, 1)
        self.used.add(service)
        headers = {header: ("Bearer " if header == "Authorization" else "") + token,
                   "Client-Agent":"ACLFactory:1.0:github.com/nikulinoffice-collab"}
        if isinstance(payload, dict):
            headers["Content-Type"] = "application/json"
            payload = json.dumps(payload).encode()
        elif payload:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        conn = http.client.HTTPSConnection(host, timeout=25)
        try:
            conn.request("POST" if payload else "GET", path, payload, headers)
            reply = conn.getresponse()
            if self.ledger is not None:
                self.ledger.observe(service, reply.status, reply.headers)
            if reply.status != 200:
                raise Denied(service + "_http_" + str(reply.status))
            return json.loads(reply.read(1000000))
        except (OSError, ValueError, http.client.HTTPException):
            raise Denied(service + "_transport") from None
        finally:
            conn.close()

    def research(self):
        data = self._call("exa", "EXA_API_KEY", "api.exa.ai", "/search", "x-api-key",
                          {"query":"Mandarin greetings tea shop beginner 你好 谢谢",
                           "type":"lite","numResults":2})
        return [(item["title"][:150],item["url"][:500]) for item in data["results"][:2]]

    def dictionary(self):
        data = self._call("firecrawl","FIRECRAWL_API_KEY","api.firecrawl.dev","/v2/scrape",
                          "Authorization", {"url":"https://en.wiktionary.org/wiki/%E8%B0%A2%E8%B0%A2",
                                            "formats":["markdown"]})
        return data["data"]["markdown"][:4000]

    def card_text(self, png):
        if not png.startswith(b"\x89PNG\r\n\x1a\n") or len(png) > 700000:
            raise Denied("card_format")
        payload = urlencode({"base64Image":"data:image/png;base64," + base64.b64encode(png).decode(),
                             "language":"chs","OCREngine":"1"}).encode()
        data = self._call("ocr","OCRSPACE_API_KEY","api.ocr.space","/parse/image","apikey",payload)
        if data.get("IsErroredOnProcessing"):
            raise Denied("ocr_error")
        return data["ParsedResults"][0]["ParsedText"][:1000]

    def image_account_ready(self):
        data = self._call("horde","AI_HORDE_API_KEY","aihorde.net","/api/v2/find_user","apikey")
        return data.get("id",0) > 0 and not data.get("anonymous",False)
