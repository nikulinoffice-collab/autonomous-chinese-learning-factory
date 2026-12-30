"""Owner consent only. Never upload or publish from this handler."""
import base64
import hashlib
import json
import os
import re
import secrets
import threading
import time
from http.client import HTTPSConnection
from http.cookies import SimpleCookie
from urllib.parse import parse_qs, urlencode, urlsplit

START = "/oauth/youtube/start"
CALLBACK = "/oauth/youtube/callback"
URI = "https://mandarin-studio-ha33.onrender.com" + CALLBACK
SCOPES = {"https://www.googleapis.com/auth/youtube." + s for s in ("upload", "readonly")}
COOKIE = "__Host-mm-consent"
sessions = {}
lock = threading.Lock()


def google(host, path, form=None, bearer=None):
    conn = HTTPSConnection(host, timeout=20)
    try:
        if form:
            conn.request("POST", path, urlencode(form), {"Content-Type":"application/x-www-form-urlencoded"})
        else:
            conn.request("GET", path, headers={"Authorization":"Bearer "+bearer})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("Google request rejected")
        return json.loads(response.read(65536))
    finally:
        conn.close()


def begin(client, extended=False):
    scopes = SCOPES | ({"https://www.googleapis.com/auth/youtube.force-ssl", "https://www.googleapis.com/auth/yt-analytics.readonly"} if extended else set())
    state, cookie, verifier = [secrets.token_urlsafe(48) for _ in range(3)]
    now = time.monotonic()
    with lock:
        for key in list(sessions):
            if sessions[key][0] <= now:
                del sessions[key]
        if len(sessions)>=256:
            raise ValueError("busy")
        sessions[state] = (now+600,cookie,verifier,scopes)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    return cookie, "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(dict(
        client_id=client,redirect_uri=URI,response_type="code",scope=" ".join(sorted(scopes)),
        state=state,access_type="offline",prompt="consent select_account",
        code_challenge=challenge,code_challenge_method="S256"))


def finish(query, cookie, client, secret, channel, store):
    params=parse_qs(query,max_num_fields=20)
    state,=params["state"]
    code,=params["code"]
    with lock:
        expiry,expected,verifier,requested=sessions[state]
        if expiry<=time.monotonic() or not secrets.compare_digest(expected,cookie):
            raise ValueError("session")
        del sessions[state]
    tokens=google("oauth2.googleapis.com","/token",dict(code=code,client_id=client,
        client_secret=secret,redirect_uri=URI,grant_type="authorization_code",code_verifier=verifier))
    if not requested.issubset(tokens["scope"].split()) or not tokens.get("refresh_token"):
        raise ValueError("permissions")
    result=google("www.googleapis.com","/youtube/v3/channels?part=id&mine=true",bearer=tokens["access_token"])
    if [item["id"] for item in result["items"]] != [channel] or result.get("nextPageToken"):
        raise ValueError("channel")
    body=json.dumps(dict(op="youtube_link",channel=channel,refresh=tokens["refresh_token"])).encode()
    if json.loads(store.request("POST","job",body)).get("ok") is not True:
        raise ValueError("storage")


def handle(h,store):
    def reply(status,message="",location=None,cookie=""):
        h.send_response(status)
        h.send_header("Cache-Control","no-store")
        h.send_header("Referrer-Policy","no-referrer")
        h.send_header("Content-Type","text/plain; charset=utf-8")
        h.send_header("Set-Cookie",f"{COOKIE}={cookie}; Path=/; Secure; HttpOnly; SameSite=Lax; Max-Age={600 if cookie else 0}")
        if location:
            h.send_header("Location",location)
        h.end_headers()
        h.wfile.write(message.encode())

    client,secret,channel=(os.getenv("YOUTUBE_"+k,"").strip() for k in ("CLIENT_ID","CLIENT_SECRET","CHANNEL_ID"))
    if not client.endswith(".apps.googleusercontent.com") or not secret or not re.fullmatch(r"UC[\w-]{22}",channel,re.ASCII):
        return reply(503,"YouTube configuration incomplete")
    try:
        if h.command == "POST" and h.path in (START, START+"/extended"):
            cookie,url=begin(client,h.path!=START)
            return reply(303,location=url,cookie=cookie)
        if urlsplit(h.path).path!=CALLBACK:
            return reply(404)
        cookie=SimpleCookie(h.headers.get("Cookie",""))[COOKIE].value
        finish(urlsplit(h.path).query,cookie,client,secret,channel,store)
    except Exception:
        return reply(400,"Не удалось подключить канал. Проверьте аккаунт и оба разрешения. Начните вход заново.")
    reply(200,"Mandarin Minutes — канал подключён. Автопубликация выключена.")
