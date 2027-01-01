"""One fenced distribution step per tick. No AI calls or public-by-default uploads."""
import io
import json
import os
import re
import time
import zipfile
from datetime import datetime, timedelta, date, timezone
from http.client import HTTPException, HTTPSConnection
from urllib.parse import urlencode, urlsplit
from zoneinfo import ZoneInfo

from . import advert, course_map
from .recovery import request, validate, digest, where
from .youtube_link import google

NY = ZoneInfo("America/New_York")
API = "https://www.googleapis.com/auth/"
EDIT = API + "youtube.force-ssl"
ANALYTICS = API + "yt-analytics.readonly"


# The owner's book follows the lessons of HSK 1, so its link stands only under their videos.
BOOK_URL = "https://www.eduteca.it/downloads/hsk-1-in-15-weeks-chinese-course-for-beginners-with-audio-workbook-and-5-practice-exams/"
BOOK = "\n".join((
    "Get the complete HSK 1 (3.0) study pack: " + BOOK_URL,
    "Paid study materials — HSK 1 in 15 Weeks (digital download):",
    "- 308-page PDF textbook: 105 daily lessons, 300 core words, 5 practice exams, and 2 additional weeks of exam preparation.",
    "- 82-page PDF workbook for extra practice.",
    "- 26-page PDF vocabulary cards for printable revision.",
    "- Anki flashcard deck: 300 notes and 600 cards for spaced repetition.",
    "- 150 MP3 recordings: 105 lesson recordings, 25 listening and exam tracks, 13 weekly vocabulary recordings, and 7 starter tracks.",
    "Study at your own pace with the same HSK 1 dialogues as the Mandarin Minutes video course. Independent learning materials, not an official HSK publication.",
))
# The shop before December 30. The owner does not sell there any more.
OLD_SHOP = "payhip.com/b/GPVmp"


class Stop(Exception):
    """Only fixed reason codes can be written to diagnostics."""


# Faults of one lesson that a retry cannot fix. The lesson leaves the queue for the owner to review.
# Account, quota, permission and network faults are absent: they must stop the whole queue.
HOLD = frozenset({
    "archive","assets","chapters","cover","legacy","metadata","repetition",
    "missed_slot","processing_failed","processing_timeout","reconcile_404","reconcile_410",
    "schedule_changed","schedule_removed","video_identity","visibility",
})


def next_slot(now, last=None):
    local = now.astimezone(NY)
    t = local.replace(hour=18, minute=0, second=0, microsecond=0)
    if t <= local + timedelta(minutes=45):
        t += timedelta(days=1)
    if last:
        t = max(t, datetime.combine(date.fromisoformat(last)+timedelta(days=1), t.time(), NY))
    return t


def with_book(n, description):
    """The link goes under the first line, where YouTube shows it before the text is opened."""
    # Normalize old book lines and remove duplicates, even in restored descriptions.
    details = set(BOOK.splitlines()[1:])
    lines = [x for x in description.split("\n")
             if OLD_SHOP not in x and BOOK_URL not in x and x not in details]
    if not 1 <= n <= course_map.sizes()[0]*course_map.DAYS:
        return "\n".join(lines)
    if not any(x.strip() for x in lines):
        return BOOK
    first, *rest = lines
    return "\n".join([first, BOOK, *rest])


def metadata(n, teaching, lines, previous, prior):
    chapters = {}
    for line in lines:
        if line.get("direction")==advert.STYLE:
            continue
        chapters.setdefault(line["section"], int(line["start"]))
    if len(chapters) != 12 or list(chapters.values())[0] != 0:
        raise Stop("chapters")
    stamps = [f"{s//60:02}:{s%60:02} {label}" for label, s in chapters.items()]
    targets = teaching.get("targets", teaching["introduced"])
    topic = teaching["topic"]
    level_label = " | HSK 1 (3.0)" if 1 <= n <= course_map.sizes()[0]*course_map.DAYS else ""
    title = f"{topic}{level_label} | Mandarin Minutes #{n}"
    phrases = [x["spoken"] for x in lines if x["speaker"]=="zm_yunxi"]
    fingerprints = sorted({digest(x.encode()) for x in phrases if len(x)>=3})
    if not fingerprints or any(len(set(old)&set(fingerprints)) / len(fingerprints) >= .6
                               for old in prior if old):
        raise Stop("repetition")
    weeks = course_map.weeks()
    level = weeks[(n-1)//course_map.DAYS]["level"] if 1 <= n <= len(weeks)*course_map.DAYS else None
    intro = f"Learn Mandarin Chinese: {topic}. " + (
        f"HSK {level} (3.0) lesson {n}" if level else f"Mandarin Minutes lesson {n}")
    intro += " for beginners." if level == 1 else "."
    desc = [intro, "", f"Practice listening, pronunciation and speaking with {teaching['turns']} guided speaking turns."]
    if targets:
        desc += ["", "Vocabulary (Chinese · Pinyin · English):",
                 *(f"{word} — {pinyin} — {meaning}" for word, pinyin, meaning in targets)]
    desc += ["", "Chapters:", *stamps]
    if previous:
        desc += ["", "Previous lesson: https://youtu.be/" + previous]
    hashtags = ["#LearnChinese", "#Mandarin", "#MandarinMinutes"]
    tags = ["Mandarin Minutes", "learn Chinese", "Mandarin Chinese", "Mandarin lessons", topic,
            "Chinese pronunciation", "Chinese listening practice", "Chinese speaking practice"]
    if level:
        hashtags += [f"#HSK{level}", "#HSK30"]
        tags += [f"HSK {level}", f"HSK {level} (3.0)", "HSK 3.0"]
    if level == 1:
        hashtags.append("#ChineseForBeginners")
        tags += ["Chinese for beginners", "beginner Mandarin"]
    desc += ["", "Subscribe to Mandarin Minutes and keep building your Chinese skills, one lesson at a time.",
             " ".join(hashtags)]
    snippet = dict(title=title,description=with_book(n,"\n".join(desc)),categoryId="27",
                   defaultLanguage="en",defaultAudioLanguage="en-US",tags=tags)
    if len(title)>100 or len(snippet["description"].encode())>5000 or any(
            c in json.dumps(snippet) for c in "<>"):
        raise Stop("metadata")
    return snippet, fingerprints


# Waiting helps with these, whatever status they come with.
TEMPORARY = frozenset({"quotaExceeded","dailyLimitExceeded","rateLimitExceeded","userRateLimitExceeded","uploadRateLimitExceeded","uploadLimitExceeded"})
ASSET_TRIES = 4
# The text of this lesson is at fault. Other reasons for 400, such as the daily upload limit, are not.
TEXT = frozenset({"invalidTitle","invalidDescription","invalidTags","invalidCategoryId","invalidVideoMetadata"})


def refusal(data):
    """Google's own one-word reason, never its free text."""
    try:
        reason=json.loads(data)["error"]["errors"][0]["reason"]
        return reason if re.fullmatch("[A-Za-z]{1,40}",reason) else None
    except (ValueError,KeyError,IndexError,TypeError):
        return None


class YouTube:
    def __init__(self, channel, refresh):
        t = google("oauth2.googleapis.com","/token",dict(
            client_id=os.environ["YOUTUBE_CLIENT_ID"].strip(),
            client_secret=os.environ["YOUTUBE_CLIENT_SECRET"].strip(),
            grant_type="refresh_token",refresh_token=refresh))
        self.access = t["access_token"]
        self.scopes = set(t.get("scope","").split())
        self.channel = channel
        self.report = {}
        r = self.call("GET","/youtube/v3/channels?mine=true&part=id,statistics")
        if [x["id"] for x in r["items"]] != [channel] or r.get("nextPageToken"):
            raise Stop("channel")
        self.report = dict(stats=r["items"][0]["statistics"], edit=EDIT in self.scopes,
                           analytics=ANALYTICS in self.scopes, upload=bool(
                               self.scopes & {EDIT,API+"youtube.upload"}))

    def call(self, method, path, body=None, mime="application/json", extra=None,
             host="www.googleapis.com", raw=False, timeout=75):
        conn = HTTPSConnection(host,timeout=timeout)
        try:
            if isinstance(body,dict):
                body=json.dumps(body).encode()
            headers={"Authorization":"Bearer "+self.access,"Content-Type":mime,**(extra or {})}
            conn.request(method,path,body,headers)
            res=conn.getresponse()
            data=res.read(1000000)
            if raw:
                return res.status, res.headers, data
            if not 200<=res.status<300:
                self.report["refusal"]=[method,urlsplit(path).path,res.status,refusal(data)]
                raise Stop("google_"+str(res.status))
            return json.loads(data) if data else {}
        finally:
            conn.close()

    def insights(self):
        if ANALYTICS not in self.scopes:
            return
        end=datetime.now(NY).date()-timedelta(days=2)
        args=dict(ids="channel==MINE",startDate=str(end-timedelta(days=27)),endDate=str(end),
                  metrics="views,estimatedMinutesWatched,averageViewPercentage,subscribersGained")
        try:
            for name,dim in (("month",""),("countries","country"),("top","video")):
                query=args if not dim else dict(args,dimensions=dim,sort="-views",maxResults=10)
                result=self.call("GET","/v2/reports?"+urlencode(query),host="youtubeanalytics.googleapis.com")
                self.report[name]=result.get("rows",[])
        except (Stop,OSError,ValueError,HTTPException) as e:
            # Optional statistics never delay a release.
            self.report["analysis_error"]=str(e) if isinstance(e,Stop) else type(e).__name__

    def inspect(self, video):
        data=self.call("GET","/youtube/v3/videos?part=status,snippet,processingDetails&id="+video)
        if len(data["items"])!=1 or data["items"][0]["snippet"]["channelId"]!=self.channel:
            raise Stop("video_identity")
        return data["items"][0]


def upload(yt, job, save, guard, body, snippet):
    size=len(body)
    if not job.get("session"):
        guard()
        status, headers, answer=yt.call("POST","/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status&notifySubscribers=true",
            dict(snippet=snippet,status=dict(privacyStatus="private",selfDeclaredMadeForKids=False,
                                             containsSyntheticMedia=True)),
            extra={"X-Upload-Content-Length":str(size),"X-Upload-Content-Type":"video/mp4"},raw=True)
        if status not in (200,201):
            why=refusal(answer)
            yt.report["refusal"]=["POST","/upload/youtube/v3/videos",status,why]
            raise Stop("metadata" if status==400 and why in TEXT else "session_"+str(status))
        save(state="uploading",session=headers["Location"])
        start=0
    else:
        start=None
    u=urlsplit(job["session"])
    if u.scheme!="https" or u.netloc not in ("www.googleapis.com","youtube.googleapis.com") or not u.path.startswith("/upload/"):
        raise Stop("session_host")
    path=u.path+"?"+u.query
    for _ in range(2):
        guard()
        probe=start is None
        span="*/"+str(size) if probe else f"{start}-{size-1}/{size}"
        status,h,data=yt.call("PUT",path,b"" if probe else body[start:],"video/mp4",
                              {"Content-Range":"bytes "+span},u.hostname,True)
        if status in (200,201):
            video=json.loads(data)["id"]
            if not re.fullmatch("[a-zA-Z0-9_-]{11}",video):
                raise Stop("video_id")
            save(state="processing",video=video,session=None)
            return
        if status!=308:
            raise Stop("reconcile_"+str(status))
        start=int(h["Range"].split("-")[-1])+1 if h.get("Range") else 0
        if not 0<=start<size:
            raise Stop("reconcile_offset")
    raise Stop("partial")


def attach(yt, video, cover, subtitles, guard):
    yt.call("POST","/upload/youtube/v3/thumbnails/set?uploadType=media&videoId="+video,cover,"image/png")
    if not yt.report["edit"]:
        return
    captions=yt.call("GET","/youtube/v3/captions?part=snippet&videoId="+video)
    if any(c["snippet"]["name"]=="Mandarin Minutes" for c in captions.get("items",[])):
        return
    guard()
    meta=dict(snippet=dict(videoId=video,language="en",name="Mandarin Minutes",isDraft=False))
    data=b'--mm14\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n'+json.dumps(meta).encode()+b'\r\n--mm14\r\nContent-Type: application/octet-stream\r\n\r\n'+subtitles+b'\r\n--mm14--\r\n'
    yt.call("POST","/upload/youtube/v3/captions?uploadType=multipart&part=snippet",data,
            "multipart/related; boundary=mm14")


def link_book(yt, n, video, live, guard):
    """Videos uploaded before the book existed. Everything else in the live text stays, the owner's edits too."""
    description=with_book(n,live["description"])
    if description==live["description"]:
        return
    guard()
    # YouTube erases the fields that an update of the snippet leaves out.
    kept={k:live[k] for k in ("title","categoryId","tags","defaultLanguage","defaultAudioLanguage") if k in live}
    try:
        yt.call("PUT","/youtube/v3/videos?part=snippet",dict(id=video,snippet=dict(kept,description=description)))
    except (Stop,OSError,ValueError,HTTPException) as e:
        # A missing link never delays a release. The next step tries again.
        yt.report["book_error"]=str(e) if isinstance(e,Stop) else type(e).__name__


def process(yt, row, ctx, save, guard, store):
    n=row["n"]
    j=row["data"]
    mode=ctx["mode"]
    if not yt.report["upload"] or mode=="scheduled" and not yt.report["edit"]:
        raise Stop("permission")
    if not j.get("video") or not j.get("assets"):
        raw=store.request("GET",f"authenticated/mandarin-private/{n:02}.zip")
        if digest(raw)!=row["sha"]:
            raise Stop("archive")
        validate(raw,n)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if json.loads(z.read("run.json")).get("release")!=13:
                raise Stop("legacy")
            snippet,fp=metadata(n,json.loads(z.read("teaching.json")),json.loads(z.read("script.json")),
                                ctx["previous"],ctx["prior"] or [])
            cover=z.read("cover.png")
            if len(cover)>2000000 or not cover.startswith(b"\x89PNG") or int.from_bytes(cover[16:20],"big")<640:
                raise Stop("cover")
            if not j.get("video"):
                save(fingerprints=fp,state="uploading",snippet=snippet)
                return upload(yt,j,save,guard,z.read("lesson.mp4"),snippet)
            subtitles=z.read("lesson.srt")
    video=j["video"]
    info=yt.inspect(video)
    status=info["status"]
    if status["uploadStatus"] in ("failed","rejected","deleted"):
        raise Stop("processing_failed")
    if status["uploadStatus"]!="processed":
        if datetime.now(timezone.utc)-datetime.fromisoformat(row["changed"])>timedelta(hours=6):
            raise Stop("processing_timeout")
        return
    link_book(yt,n,video,info["snippet"],guard)
    if status["privacyStatus"]=="public" and j.get("slot") and j.get("assets"):
        return save(state="published")
    if status["privacyStatus"]!="private":
        raise Stop("visibility")
    if not j.get("assets"):
        guard()
        try:
            attach(yt,video,cover,subtitles,guard)
        except Stop as e:
            # 403 is about the channel, so every lesson would fail alike: stop the queue and retry later.
            if str(e)!="google_400" or (yt.report.get("refusal") or [None])[-1] in TEMPORARY:
                raise
            # Only this cover or these subtitles are bad. Never publish without them.
            tries=j.get("asset_tries",0)+1
            save(asset_tries=tries)
            if tries>=ASSET_TRIES:
                raise Stop("assets") from e
            raise
        save(assets=True,state="ready")
    if mode=="private":
        return save(state="private_done")
    if j.get("slot"):
        if status.get("publishAt"):
            if datetime.fromisoformat(status["publishAt"])!=datetime.fromisoformat(j["at"]):
                raise Stop("schedule_changed")
            return save(state="scheduled") if j["state"]!="scheduled" else None
        delay=datetime.now(timezone.utc)-datetime.fromisoformat(j["at"])
        choose=delay>=timedelta(0)
        if j["state"]=="scheduled":
            if choose and delay<timedelta(hours=6):
                return None  # YouTube may still be switching the video to public.
            raise Stop("missed_slot" if choose else "schedule_removed")
    else:
        choose=True
    # A private video without publishAt was never scheduled, so a late slot can be replaced.
    if choose:
        when=next_slot(datetime.now(timezone.utc),ctx["last"])
        save(slot=str(when.date()),at=when.astimezone(timezone.utc).isoformat(),state="scheduling")
    guard()
    yt.call("PUT","/youtube/v3/videos?part=status",dict(id=video,status=dict(
        privacyStatus="private",publishAt=j["at"],selfDeclaredMadeForKids=False,containsSyntheticMedia=True)))
    save(state="scheduled")


def tick(store):
    started=time.monotonic()
    channel=os.environ["YOUTUBE_CHANNEL_ID"].strip()
    ctx=request(store,"yt_claim",channel=channel)
    if ctx.get("busy"):
        return
    row=ctx.get("job") or {}
    if row.get("n") is None:
        row={}  # The database answers an empty queue with a row of nulls.
    lease=ctx["lease"]
    result={}
    def guard():
        if not request(store,"yt_guard",lease=lease,mode=ctx["mode"]).get("ok"):
            raise Stop("paused")
    def save(**changes):
        merged={**row["data"],**changes}
        if not request(store,"yt_save",lease=lease,n=row["n"],sha=row["sha"],data=merged).get("ok"):
            raise Stop("receipt")
        row["data"].update(changes)
    try:
        yt=YouTube(channel,ctx.pop("refresh"))
        result["report"]=yt.report
        yt.insights()
        if ctx.get("audit"):
            audit=ctx["audit"]
            try:
                check_backup(audit["backup"])
                st=yt.inspect(audit["video"])["status"]
                visible=st["privacyStatus"]=="public" and st["uploadStatus"]=="processed"
            except Exception as e:
                # An old release may be deleted. Never let its check block new ones.
                visible=False
                result["report"]["retention_error"]=str(e) if isinstance(e,Stop) else type(e).__name__
            if visible:
                request(store,"public_check",lease=lease,n=audit["n"],video=audit["video"])
            else:
                result["report"]["retention_hold"]=audit["n"]
        restore=request(store,"restore_start",lease=lease)
        if restore.get("backup"):
            success=False
            try:
                rebuild(store,restore["n"],restore["backup"])
                success=True
            finally:
                request(store,"restore_finish",lease=lease,n=restore["n"],success=success)
            return
        if row and ctx["mode"]!="off":
            if os.getenv("MM_RIGHTS_CLEARED")!="true":
                raise Stop("rights_review")
            try:
                process(yt,row,ctx,save,guard,store)
            except Stop as e:
                if str(e) not in HOLD:
                    raise
                save(state="held",held=str(e))
                # The number makes each held lesson a separate Telegram alert.
                raise Stop(f"held_{row['n']}_{e}") from e
        # Growth is optional and follows the release step; it never changes the
        # publisher failure, consumes TTS quota or delays a waiting upload.
        short_attempted=False
        if (ctx.get("short22") and ctx["mode"]=="scheduled" and os.getenv("MM_RIGHTS_CLEARED")=="true"
            and time.monotonic()-started<25
            and (not row or row.get("data",{}).get("state") in ("scheduled","published","private_done"))):
            from . import shorts
            short_attempted=shorts.tick(yt,store,lease,guard)
        if (not short_attempted and ctx.get("growth22") and ctx["mode"]=="scheduled" and os.getenv("MM_RIGHTS_CLEARED")=="true"
            and time.monotonic()-started<30
            and (not row or row.get("data",{}).get("state") in ("scheduled","published","private_done"))):
            from . import growth
            growth.tick(yt,store,lease,guard)
    except Exception as e:
        result["failure"]=str(e) if isinstance(e,Stop) else type(e).__name__
        print("Distribution stopped",result["failure"],where(e),
              (result.get("report") or {}).get("refusal") or "",flush=True)
        if not result["failure"].startswith("held_"):
            # The database reports a failure when it changes. The date repeats a lasting one once a day.
            result["failure"]+=time.strftime("_%m-%d",time.gmtime())
    finally:
        request(store,"yt_finish",lease=lease,n=row.get("n",0),**result)


def check_backup(backup):
    data = {k:v for k,v in backup.items() if k not in ("draft","checksum")}
    if digest(json.dumps(data,sort_keys=True).encode()) != backup["checksum"]:
        raise Stop("backup_checksum")
    if not backup["draft"]["trace"][-1].startswith("reviewed by "):
        raise Stop("backup_approval")


def rebuild(store,n,backup):
    import tempfile
    from pathlib import Path
    from .agents import parse
    from .curriculum import Phrase
    from .directed import render_directed
    from .script_qa import preflight
    from .lesson_v2 import TIPS, lesson_script

    # The readings were corrected since then, and the advice about a tone with them. Everything else stays word for word.
    same=lambda text:"tone" if text in TIPS else text
    check_backup(backup)
    preflight()
    paired=bool(json.loads(backup["teaching.json"]).get("echo_pairs"))
    if (Path(__file__).with_name("standard.json").read_text()!=backup["standard"]
        and digest(backup["standard"].encode()) not in {"e3e63734b0152fb41e5e00851f95db05cd0d786ec0e906ea2851714b4eec519c","e4b15f2f226a57910f0414984c5eb0d739be555357fba94ee6bf1fb09214d4e6","3392cc66b3ff9df25b22496a155d75ee0500485f8672d990f051af2cc588cf0c","7e3c23ee2a3b6f5f3a2fea59ef5e3b351fc0d3a94b0e4fc9c1b792ed4229d301","ecac9b077aad39a00b0c23c9b014288832f1b232d69100507f0239a12b9eec09","3ff71b771dd24f36b0445df95988b9234a364aa4598237369cd4006574cda8ab","432bfa1eef9af54c67b1c274ef7cd622446fb1de8256a73f561a724495cbef78","8eff13697fa6353a435b36e02df489ba8179e96632ff6f3cc74223cc30668839"}):
        raise Stop("standard_changed")
    draft=backup["draft"]
    review=tuple(Phrase(*x) for x in backup["selected"])
    u=parse(json.dumps(draft["body"]),review,draft.get("plan"),draft.get("marks"))
    lines=json.loads(backup["script.json"])
    # Lessons released before the advert come back without it.
    book=any(x.get("direction")==advert.STYLE for x in lines)
    iterator=iter(same(x.text) for b in lesson_script(n,u,paired=paired) for x in b)
    if any(same(x["spoken"]) not in iterator for x in lines if x.get("direction")!=advert.STYLE):
        raise Stop("script_changed")
    with tempfile.TemporaryDirectory() as path:
        root=Path(path)
        out=root/"lesson"
        render_directed(out,n,u,draft["source"],draft["trace"],paired=paired,book=book)
        identity=lambda rows:[(x["speaker"],x["section"],same(x["spoken"])) for x in rows]
        if identity(lines)!=identity(json.loads((out/"script.json").read_text())):
            raise Stop("restore_mismatch")
        store.preview(root,n,"test")
