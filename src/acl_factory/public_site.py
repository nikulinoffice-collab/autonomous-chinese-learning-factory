"""Public information only. No channel data or credentials in templates."""
import os
import re
from base64 import b64decode
from pathlib import Path
from urllib.parse import urlsplit

ORIGIN = "https://mandarin-studio-ha33.onrender.com"
EMAIL = "mandarinminuteschannel@gmail.com"
START = "/oauth/youtube/start"
CONNECT = (START, START + "/extended")
ART = b64decode(Path(__file__).with_name("mascot.b64").read_bytes())
HOME = """
<section class="hero"><div><b>CHINESE FOR BEGINNERS</b>
<h1>Mandarin Minutes <span>Factory</span></h1>
<p>Ten-minute Mandarin lessons with English explanations, listening practice and time to speak.</p>
<a class="cta" href="#workflow">How the factory works ↓</a></div>
<img src="/mascot.webp" width="350" height="350" alt="Alex the fox and Mia the rabbit"></section>
<section id="workflow"><h2>From script to screen</h2>
<p>Mandarin Minutes Factory is a private production tool for the creator of the Mandarin Minutes YouTube channel. Viewers do not need to sign in.</p>
<div class="grid"><article><b>01 / TEACH</b><h3>Build the lesson</h3>AI tools draft and review the script. The factory adds voices, subtitles and animated character strokes.</article>
<article><b>02 / PUBLISH</b><h3>Prepare a release</h3>With owner permission, the app uses YouTube API Services to upload videos, set thumbnails, add captions and schedule releases.</article>
<article><b>03 / REVIEW</b><h3>Learn from viewers</h3>The owner can check processing status and review aggregate viewing and engagement statistics in a private Telegram chat.</article></div></section>
<h2>Channel access</h2><p>Only the configured channel can be linked. Read the <a href="/privacy">Privacy Policy</a> and <a href="/terms">Terms of Service</a> before connecting.</p>
<a href="/oauth/youtube/start">Channel owner sign-in →</a>"""
PRIVACY = """
<b>UPDATED 20 DECEMBER 2026</b><h1>Privacy Policy</h1>
<p>Mandarin Minutes Factory is a private tool operated by the Mandarin Minutes channel owner. It uses YouTube API Services. Public visitors can read this site without linking Google.</p>
<h2>What we access and why</h2>
<p>Google OAuth supplies authorization codes and tokens. We use them to verify the configured channel ID, refresh access, read channel statistics and check video IDs, processing and publication status. We never ask for your Google password.</p>
<p>When enabled, the factory sends lesson videos, titles, descriptions, thumbnails, captions and scheduling settings to YouTube. Optional YouTube Analytics reports provide views, watch time, average percentage viewed, subscriber gains, top videos and country totals to evaluate lessons. We do not request individual viewer identities.</p>
<h2>Storage and sharing</h2>
<p>Render runs the worker. Supabase Vault stores the refresh token. Supabase stores the lesson files, upload session references, release history, statistics and operational records. The linked Telegram account can receive reports, files, links and alerts. Telegram processes chat identifiers, commands and messages. Channel data is not sold, used for advertising or supplied to the lesson-writing models. AI and speech providers receive lesson content for production.</p>
<p>The sign-in flow uses a secure first-party session cookie for up to ten minutes. Hosting providers may process network details such as IP addresses and request timestamps. These pages use no advertising cookies or third-party tracking scripts.</p>
<h2>Retention and control</h2>
<p>The current refresh token is kept for unattended operation until replaced or deleted. Reports are refreshed during successful checks. Lesson archives, release records and backups can remain until manually removed. Telegram messages may remain in chat history. Disconnecting does not remove videos from YouTube.</p>
<p>To stop Google access, open <a href="https://myaccount.google.com/permissions">Google Account permissions</a>, select Mandarin Minutes Factory and remove access. To request deletion of stored data, contact the operator below from the connected account. Identify the channel and data to remove. Never send passwords or tokens. Revoking access alone does not erase our stored copies.</p>
<p>Our use of Google API information follows the <a href="https://developers.google.com/terms/api-services-user-data-policy">Google API Services User Data Policy</a>, including the Limited Use requirements. See also the <a href="https://policies.google.com/privacy">Google Privacy Policy</a>.</p>"""
TERMS = """
<b>UPDATED 20 DECEMBER 2026</b><h1>Terms of Service</h1>
<p>Mandarin Minutes Factory is a private educational production tool. Only the authorized channel owner may link an account or operate the publisher. By using the app you agree to these terms and to be bound by the <a href="https://www.youtube.com/t/terms">YouTube Terms of Service</a>.</p>
<h2>Responsible use</h2><p>Use only accounts and materials you are authorized to manage. Protect credentials and review permissions, licensing, audience settings, disclosures and publication schedules. Do not bypass quotas, access controls or platform rules.</p>
<h2>Automation and availability</h2><p>Lessons use automated writing, review and voice tools. Errors and interruptions are possible. Check educational accuracy before relying on a lesson. No specific availability, reach or monetization outcome is guaranteed.</p>
<h2>Stopping the service</h2><p>Pause the queue before disconnecting. Check YouTube Studio for existing schedules. Removing access does not cancel scheduled releases. See our <a href="/privacy">Privacy Policy</a> for data use, revocation and deletion requests.</p>"""
CSS = """
*{box-sizing:border-box}body{margin:0;background:#18294a;color:#fff6e5;font:17px/1.6 system-ui,sans-serif}
header,main,footer{width:min(1100px,90%);margin:auto}header,nav,footer,.hero,.grid{display:flex;align-items:center;gap:24px;flex-wrap:wrap}
header,footer{justify-content:space-between;padding:25px 0;border-bottom:1px solid #405072}nav,footer{font-size:15px}
strong{font-size:21px}em{background:#ee503d;color:white;padding:4px 10px;border-radius:50%;font-style:normal}
a,span{color:#64e2bd}a{text-underline-offset:4px}a:hover{color:white}b{color:#ffd064;font-size:14px;letter-spacing:2px}
.hero{justify-content:space-between;padding:65px 0 28px}.hero div{flex:1;min-width:280px}.hero p{font-size:21px;max-width:520px}
img{width:min(37%,365px);height:auto;border-radius:50%}h1,h2,h3{line-height:1.1;letter-spacing:-.035em}
h1{font-size:clamp(40px,5vw,72px);margin:18px 0}h2{font-size:31px;margin:44px 0 14px}h3{font-size:23px;margin:14px 0}
p{max-width:760px}.grid{align-items:stretch}article{background:#243d6e;padding:25px;border-radius:22px;flex:1;min-width:240px}
.cta{display:inline-block;margin-top:14px;background:#64e2bd;color:#18294a;border:none;border-radius:30px;padding:12px 22px;font:inherit;font-weight:700;text-decoration:none;cursor:pointer}
.cta:hover{background:#ffd064;color:#18294a}footer{margin-top:60px;border-top:1px solid #405072;overflow-wrap:anywhere}
.read{max-width:800px;padding-top:50px}label{display:block;margin:25px 0 5px}
@media(max-width:700px){.hero{flex-direction:column-reverse;align-items:start;padding-top:30px}img{width:160px}nav,footer{gap:14px}.hero p{font-size:18px}}
"""


def consent(path):
    extra = ("Also request permission to manage videos and captions and read YouTube Analytics. "
             "Google's management permission includes deletion capabilities. Connecting does not start publication."
             if path == CONNECT[1] else "Basic access does not include scheduling or YouTube Analytics.")
    return f"""<b>CHANNEL OWNER ONLY</b><h1>Connect YouTube</h1>
    <p>Allow the factory to read channel and video data, upload lessons and keep a refresh token in Supabase Vault for offline access. {extra}</p>
    <p>Review the <a href="/privacy">Privacy Policy</a>, <a href="/terms">Terms of Service</a> and <a href="https://www.youtube.com/t/terms">YouTube Terms</a>.</p>
    <form method="post" action="{path}"><label><input type="checkbox" required name="agree" value="yes"> I agree to the Privacy Policy and Terms of Service.</label>
    <button class="cta">Continue to Google</button></form>"""


def page(path):
    body = {"/": HOME, "/privacy": PRIVACY, "/terms": TERMS}.get(path)
    if path in CONNECT:
        body = consent(path)
    if not body:
        return None
    token = os.getenv("GOOGLE_SITE_VERIFICATION", "")
    tag = ""
    if path == "/" and re.fullmatch(r"[A-Za-z0-9_-]{10,256}", token):
        tag = f'<meta name="google-site-verification" content="{token}">'
    title = {"/":"", "/privacy":"Privacy Policy · ", "/terms":"Terms of Service · "}.get(path,"Connect · ")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">{tag}
<title>{title}Mandarin Minutes Factory</title><style>{CSS}</style></head>
<body><header><strong><em>M</em> Mandarin Minutes</strong><nav><a href="/">Home</a>
<a href="/privacy">Privacy Policy</a><a href="/terms">Terms of Service</a></nav></header>
<main class="{'read' if path!='/' else 'home'}">{body}</main>
<footer><a href="mailto:{EMAIL}">{EMAIL}</a><a href="https://www.youtube.com/t/terms">YouTube Terms</a>
<a href="https://myaccount.google.com/permissions">Revoke Google access</a></footer></body></html>""".encode()


def serve(h):
    path = urlsplit(h.path).path
    image = path == "/mascot.webp"
    data = ART if image else page(path)
    if not data:
        return False
    h.send_response(200)
    h.send_header("Content-Type", "image/webp" if image else "text/html; charset=utf-8")
    h.send_header("Content-Length", str(len(data)))
    h.send_header("Cache-Control", "public, max-age=86400" if image else "no-store")
    h.send_header("Content-Security-Policy", "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self' https://accounts.google.com")
    h.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
    h.send_header("X-Content-Type-Options", "nosniff")
    h.end_headers()
    if h.command != "HEAD":
        h.wfile.write(data)
    return True
