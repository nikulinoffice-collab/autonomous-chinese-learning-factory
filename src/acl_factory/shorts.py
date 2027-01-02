"""Fenced Shorts runner. One optional stage per publisher tick; no TTS/LLM calls."""
import base64
import io
import json
import re
import tempfile
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from . import short_quality as render
from .recovery import request, validate

NY=ZoneInfo("America/New_York")
VIDEO=re.compile(r"[A-Za-z0-9_-]{11}")


class ShortError(Exception):
    pass


class Client:
    def __init__(self,yt):
        self.yt=yt
        self.channel=yt.channel
        self.report=dict(yt.report)
        self.deadline=time.monotonic()+80

    def call(self,method,path,body=None,mime="application/json",extra=None,host="www.googleapis.com",raw=False):
        left=self.deadline-time.monotonic()
        if left<1:
            raise TimeoutError("short optional deadline")
        return self.yt.call(method,path,body,mime,extra,host,raw,timeout=min(15,left))

    def inspect(self,video):
        if not VIDEO.fullmatch(video):
            raise ShortError("video_identity")
        items=self.call("GET","/youtube/v3/videos?part=status,snippet,statistics,processingDetails&id="+video).get("items",[])
        if len(items)!=1 or items[0]["id"]!=video or items[0]["snippet"].get("channelId")!=self.channel:
            raise ShortError("video_identity")
        return items[0]


def metadata(job):
    plan=job["plan"]
    n=job["n"]
    level=next(i for i,end in enumerate((105,182,322,623,1148,1750),1) if n<=end)
    labels={"dialogue":"Mini dialogue","vocabulary":"Chinese words","phrase":"Useful phrase",
            "quiz":"Chinese quiz","pronunciation":"Pronunciation practice","listening":"Listening practice",
            "tone":"Chinese tones","grammar":"Chinese grammar"}
    tail=f" | HSK {level} (3.0) #Shorts"
    topic=plan["topic"]
    title=(f"{labels[plan['format']]}: {topic}")[:100-len(tail)].rstrip()+tail
    marker=f"Mandarin Minutes · Short for lesson #{n}"
    desc=[marker, f"Practise {topic} in Mandarin Chinese.",
          *dict.fromkeys(f"{x['hanzi']} — {x['pinyin']} — {x['gloss']}" for x in plan["cards"]),
          f"Watch full lesson #{n} on the Mandarin Minutes channel: https://youtu.be/{job['source_video']}",
          f"#MandarinMinutes #LearnChinese #HSK{level} #Shorts"]
    text="\n".join(desc)
    if len(text.encode())>5000 or any(c in title+text for c in "<>"):
        raise ShortError("metadata")
    return dict(title=title,description=text,categoryId="27",defaultLanguage="en",defaultAudioLanguage="en-US",
                tags=["Mandarin Minutes","learn Chinese",f"HSK {level}","Chinese Shorts",labels[plan["format"]]])


def next_slot(now,last):
    t=now.astimezone(NY).replace(hour=12,minute=0,second=0,microsecond=0)
    if t<=now+timedelta(minutes=30):
        t+=timedelta(days=1)
    if last:
        previous=datetime.fromisoformat(last).replace(tzinfo=NY,hour=12)
        t=max(t,previous+timedelta(days=1))
    return t.astimezone(timezone.utc)


def source_public(client,job):
    item=client.inspect(job["source_video"])
    if item["status"].get("privacyStatus")!="public" or item["status"].get("uploadStatus")!="processed":
        raise ShortError("source_not_public")


def build(store,job):
    blob=store.request("GET",f"authenticated/mandarin-private/{job['n']:02}.zip")
    if render.hash_bytes(blob)!=job["source_sha"]:
        raise ShortError("source_checksum")
    validate(blob,job["n"])
    with zipfile.ZipFile(io.BytesIO(blob)) as z,tempfile.TemporaryDirectory() as root:
        teaching=json.loads(z.read("teaching.json"))
        script=json.loads(z.read("script.json"))
        srt=z.read("lesson.srt").decode("utf8")
        plan=render.select(job["n"],job["source_sha"],teaching,script,srt,job.get("recent",[]),job.get("observations",[]))
        source=Path(root)/"lesson.mp4"
        source.write_bytes(z.read("lesson.mp4"))
        media,qa=render.render(source,plan,teaching,script,srt)
    plan["qa"]=qa
    return {"state":"verified","plan":plan,"sha":render.hash_bytes(media),"payload":base64.b64encode(media).decode("ascii")}


def observe(client,job):
    item=client.inspect(job["video"])
    if item["status"].get("privacyStatus")!="public":
        raise ShortError("short_not_public")
    counts={k:int(v) for k,v in item.get("statistics",{}).items() if k in ("viewCount","likeCount","commentCount") and str(v).isdigit()}
    result={"counts":counts,"analytics":None,"analytics_status":"pending"}
    pt=ZoneInfo("America/Los_Angeles")
    start=datetime.fromisoformat(job["published"]).astimezone(pt).date()
    end=datetime.now(pt).date()-timedelta(days=2)
    if end<start or not client.report.get("analytics"):
        return result
    args=dict(ids="channel==MINE",filters="video=="+job["video"],startDate=str(start),endDate=str(end),
              metrics="engagedViews,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained,likes,shares")
    try:
        data=client.call("GET","/v2/reports?"+urlencode(args),host="youtubeanalytics.googleapis.com")
        names=[x["name"] for x in data.get("columnHeaders",[])]
        rows=data.get("rows",[])
        if len(rows)==1 and len(rows[0])==len(names):
            result["analytics"]=dict(zip(names,rows[0]))
            result["analytics_status"]="available"
        else:
            result["analytics_status"]="not_yet_available"
    except Exception as exc:
        result["analytics_status"]=type(exc).__name__
    return result


def tick(yt,store,lease,publisher_guard):
    client=Client(yt)
    job={}
    def call(op,**kw):
        return request(store,op,lease=lease,n=job["n"],source_sha=job["source_sha"],**kw)
    def guard():
        publisher_guard()
        if not call("short22_guard").get("ok"):
            raise ShortError("short_guard")
    def save(**changes):
        if not call("short22_save",value=changes).get("ok"):
            raise ShortError("short_receipt")
        job.update(changes)
    try:
        job=request(store,"short22_claim",lease=lease) or {}
        if not job.get("kind"):
            return False
        state=job["state"]
        guard()
        if job.get("replace_requested"):
            # Never reset the database until the actual old upload is verified
            # private and unscheduled. Keep that upload as a private audit copy.
            info=client.inspect(job["video"])
            marker=f"Mandarin Minutes · Short for lesson #{job['n']}\n"
            if not info["snippet"]["description"].startswith(marker) or info["status"].get("privacyStatus")!="private":
                raise ShortError("replacement_identity")
            if info["status"].get("publishAt"):
                guard()
                status=info["status"]
                keep={k:status[k] for k in ("license","embeddable","publicStatsViewable","selfDeclaredMadeForKids") if k in status}
                client.call("PUT","/youtube/v3/videos?part=status",dict(id=job["video"],status=dict(
                    keep,privacyStatus="private",publishAt=None,containsSyntheticMedia=True)))
            final=client.inspect(job["video"])["status"]
            if final.get("privacyStatus")!="private" or final.get("publishAt"):
                raise ShortError("replacement_still_scheduled")
            if not call("short22_replace",video=job["video"],remote_private=True,remote_unscheduled=True).get("ok"):
                raise ShortError("replacement_receipt")
            print("Short22 replacement cancelled old schedule",job["n"],job["video"],flush=True)
            return True
        if job["kind"]=="metrics":
            outcome=observe(client,job)
            if not call("short22_metric",milestone=job["milestone"],value=outcome).get("ok"):
                raise ShortError("metric_receipt")
        elif state=="queued":
            source_public(client,job)
            result=build(store,job)
            guard()
            save(**result)
            print("Short22 verified",job["n"],result["plan"]["format"],result["plan"]["duration"],
                  result["plan"]["qa"]["bytes"],flush=True)
        elif state in ("verified","uploading"):
            source_public(client,job)
            media=base64.b64decode(job["payload"],validate=True)
            if not media or render.hash_bytes(media)!=job["media_sha"] or len(media)>render.MAX_MEDIA:
                raise ShortError("short_checksum")
            if state=="verified" and not call("short22_reserve").get("ok"):
                return True
            from .distribution import upload
            upload(client,job,save,guard,media,metadata(job))
        elif state in ("processing","scheduling","scheduled"):
            info=client.inspect(job["video"])
            status=info["status"]
            if not info["snippet"]["description"].startswith(f"Mandarin Minutes · Short for lesson #{job['n']}\n"):
                raise ShortError("short_identity")
            if status.get("uploadStatus") in ("failed","rejected","deleted"):
                raise ShortError("processing_failed")
            if status.get("uploadStatus")!="processed":
                return True
            if state=="scheduled":
                if status.get("privacyStatus")=="public":
                    save(state="published")
                elif status.get("privacyStatus")!="private" or (status.get("publishAt") and datetime.fromisoformat(status["publishAt"])!=datetime.fromisoformat(job["at"])):
                    raise ShortError("schedule_changed")
                elif datetime.now(timezone.utc)-datetime.fromisoformat(job["at"])>timedelta(hours=6):
                    raise ShortError("missed_slot")
                return True
            if status.get("privacyStatus")!="private":
                raise ShortError("short_visibility")
            source_public(client,job)
            if state=="processing":
                save(state="scheduling",at=next_slot(datetime.now(timezone.utc),job.get("last_slot")).isoformat())
            if status.get("publishAt"):
                if datetime.fromisoformat(status["publishAt"])!=datetime.fromisoformat(job["at"]):
                    raise ShortError("schedule_changed")
            else:
                if datetime.fromisoformat(job["at"])<=datetime.now(timezone.utc)+timedelta(minutes=5):
                    raise ShortError("schedule_expired")
                guard()
                client.call("PUT","/youtube/v3/videos?part=status",dict(id=job["video"],status=dict(
                    privacyStatus="private",publishAt=job["at"],selfDeclaredMadeForKids=False,containsSyntheticMedia=True)))
            save(state="scheduled")
        print("Short22",job["n"],job["state"],flush=True)
        return True
    except render.NoCandidate:
        if job.get("kind"):
            try: save(state="skipped",error="no_eligible_portrait")
            except Exception: pass
        return bool(job.get("kind"))
    except Exception as exc:
        code=str(exc) if isinstance(exc,ShortError) or re.fullmatch(r"reconcile_(404|410)|metadata|session_host|session_400|paused",str(exc)) else type(exc).__name__
        permanent=code in ("source_checksum","short_checksum","video_identity","short_identity","source_not_public",
                           "processing_failed","schedule_changed","missed_slot","schedule_expired","short_visibility",
                           "reconcile_404","reconcile_410","session_host","metadata")
        if job.get("kind"):
            try:
                # A lost resumable session is never silently replaced. Bounded retries
                # of other failures cannot block the primary course.
                if job["kind"]=="work" and not job.get("replace_requested") and (permanent or job.get("attempts",0)>=5):
                    save(state="held",error=code)
                else:
                    save(state="defer",error=code)
            except Exception: pass
        print("Short22 deferred",code,flush=True)
        return bool(job.get("kind"))
