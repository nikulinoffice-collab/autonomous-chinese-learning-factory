"""Bounded, zero-extra-service organic growth. No title churn or guessed metrics."""
import csv
import io
import json
import re
import time
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode, quote, urlsplit
from zoneinfo import ZoneInfo
from .recovery import request

REPORT_TYPE = "channel_reach_basic_a1"
REPORT_HOST = "youtubereporting.googleapis.com"
VIDEO = re.compile(r"[A-Za-z0-9_-]{11}")
PLAYLIST = re.compile(r"[A-Za-z0-9_-]{10,100}")
NAV_LINE = re.compile(r"^(?:(?:Previous|Next) lesson: https://youtu\.be/[A-Za-z0-9_-]{11}|Course playlist: https://www\.youtube\.com/playlist\?list=[A-Za-z0-9_-]{10,100})$")
DEADLINE = ContextVar("growth_deadline", default=None)
METRICS = "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained,likes,comments,shares"

def call(yt, method, path, body=None, host="www.googleapis.com", raw=False):
    # All optional network calls have a short deadline. No retries inside this worker.
    deadline=DEADLINE.get()
    left=deadline-time.monotonic() if deadline is not None else 8
    if left<1: raise TimeoutError("growth budget")
    return yt.call(method,path,body,host=host,raw=raw,timeout=min(8,left))

def playlist_title(level):
    return f"HSK {level} (3.0)" + (" — Chinese for Beginners" if level == 1 else "") + " | Mandarin Minutes"

def playlist(yt, task, guard):
    title = playlist_title(task["level"])
    matches=[]
    page=""
    for _ in range(3):
        data=call(yt,"GET","/youtube/v3/playlists?"+urlencode(dict(part="snippet,status",mine="true",maxResults=50,**({"pageToken":page} if page else {}))))
        matches += [x for x in data.get("items",[]) if x["snippet"].get("title")==title and x["snippet"].get("channelId")==yt.channel]
        page=data.get("nextPageToken","")
        if not page: break
    if page or len(matches)>1:
        raise ValueError("playlist ambiguity")
    if matches:
        item=matches[0]
        if item.get("status",{}).get("privacyStatus")!="public":
            raise ValueError("existing playlist is not public")
    else:
        guard()
        item=call(yt,"POST","/youtube/v3/playlists?part=snippet,status",dict(
            snippet=dict(title=title,description=f"Mandarin Minutes HSK {task['level']} (3.0) lessons in course order. Independent learning materials.",defaultLanguage="en"),
            status=dict(privacyStatus="public")))
    ident=item["id"]
    if not PLAYLIST.fullmatch(ident): raise ValueError("playlist identity")
    return {"playlist_id":ident, **({"created":True} if not matches else {})}

def navigation(text, playlist_id, previous=None, following=None):
    if not PLAYLIST.fullmatch(playlist_id): raise ValueError("playlist identity")
    for video in (previous,following):
        if video and not VIDEO.fullmatch(video): raise ValueError("video identity")
    rows=[x for x in text.split("\n") if not NAV_LINE.fullmatch(x)]
    while rows and not rows[-1].strip(): rows.pop()
    links=["Course playlist: https://www.youtube.com/playlist?list="+playlist_id]
    if previous: links.append("Previous lesson: https://youtu.be/"+previous)
    if following: links.append("Next lesson: https://youtu.be/"+following)
    result="\n".join(rows+[""]+links)
    if len(result.encode())>5000: raise ValueError("description size")
    return result

def own_public(yt, video):
    if not VIDEO.fullmatch(video): raise ValueError("video identity")
    data=call(yt,"GET","/youtube/v3/videos?part=snippet,status,statistics&id="+video)
    items=data.get("items",[])
    if (len(items)!=1 or items[0].get("id")!=video or items[0]["snippet"].get("channelId")!=yt.channel
        or items[0]["status"].get("privacyStatus")!="public" or items[0]["status"].get("uploadStatus")!="processed"):
        raise ValueError("not public or not owned")
    return items[0]

def organize(yt, task, guard):
    video=task["video"]
    info=own_public(yt,video)
    # Lazy creation avoids empty playlists; reconcile exact titles on every new level.
    level=next(i for i,end in enumerate((105,182,322,623,1148,1750),1) if task["n"]<=end)
    found_playlist=playlist(yt,{"level":level},guard)
    pid=found_playlist["playlist_id"]
    if not PLAYLIST.fullmatch(pid): raise ValueError("playlist identity")
    if found_playlist.get("created"):
        return {"complete":False,"status":"playlist_created"}
    found=call(yt,"GET","/youtube/v3/playlistItems?"+urlencode(dict(part="snippet",playlistId=pid,videoId=video,maxResults=2)))
    if not found.get("items"):
        guard()
        call(yt,"POST","/youtube/v3/playlistItems?part=snippet",dict(
            snippet=dict(playlistId=pid,resourceId=dict(kind="youtube#video",videoId=video))))
        return {"complete":False,"status":"membership_added"}
    if len(found["items"])!=1 or found.get("nextPageToken") or found["items"][0]["snippet"]["resourceId"].get("videoId")!=video:
        raise ValueError("playlist membership")
    adjacent=[v for v in (task.get("previous"),task.get("next")) if v]
    if any(not VIDEO.fullmatch(v) for v in adjacent): raise ValueError("neighbor identity")
    visible=set()
    if adjacent:
        neighbors=call(yt,"GET","/youtube/v3/videos?"+urlencode(dict(part="snippet,status",id=",".join(adjacent))))
        visible={x["id"] for x in neighbors.get("items",[]) if x.get("id") in adjacent
            and x.get("snippet",{}).get("channelId")==yt.channel and x.get("status",{}).get("privacyStatus")=="public"
            and x.get("status",{}).get("uploadStatus")=="processed"}
    live=info["snippet"]
    desc=navigation(live["description"],pid,task.get("previous") if task.get("previous") in visible else None,
                    task.get("next") if task.get("next") in visible else None)
    if desc!=live["description"]:
        # Preserve the title, localization defaults and all mutable snippet fields.
        kept={k:live[k] for k in ("title","categoryId","tags","defaultLanguage","defaultAudioLanguage") if k in live}
        guard()
        call(yt,"PUT","/youtube/v3/videos?part=snippet",dict(id=video,snippet=dict(kept,description=desc)))
    return {"playlist_id":pid,"complete":True}

def analytics(yt, args):
    data=call(yt,"GET","/v2/reports?"+urlencode(args),host="youtubeanalytics.googleapis.com")
    names=[x["name"] for x in data.get("columnHeaders",[])]
    rows=data.get("rows",[])
    return [dict(zip(names,row)) for row in rows] if names else []

def diagnosis(views, reach, average):
    # Thresholds are conservative internal screening rules, not YouTube ranking rules.
    if reach is None: return "reach_unavailable"
    impressions=reach["impressions"]
    if impressions<1000: return "insufficient_impressions"
    if reach.get("ctr") is not None and reach["ctr"]<2: return "review_packaging"
    if views>=100 and average is not None and average<30: return "review_retention"
    return "observe"

def observe(yt,task):
    video=task["video"]
    item=own_public(yt,video)
    counts={k:int(item["statistics"][k]) for k in ("viewCount","likeCount","commentCount") if k in item.get("statistics",{})}
    # These are observed values, not invented exact 24/72-hour historical counters.
    result={"counts":counts,"checkpoint_hours":task["milestone"],"analytics":None,"retention":None,"traffic":None}
    start=datetime.fromisoformat(task["published"].replace("Z","+00:00")).astimezone(ZoneInfo("America/Los_Angeles")).date()
    end=datetime.now(ZoneInfo("America/Los_Angeles")).date()-timedelta(days=2)
    if end>=start and yt.report.get("analytics"):
        args=dict(ids="channel==MINE",startDate=str(start),endDate=str(end),filters="video=="+video,metrics=METRICS)
        try:
            rows=analytics(yt,args)
            result["analytics"]=rows[0] if rows else None
            result["analytics_window"]=[str(start),str(end)]
        except Exception as exc:
            result["analytics_error"]=type(exc).__name__
        if counts.get("viewCount",0)>=100:
            for name,metrics,dim in (("traffic","views,estimatedMinutesWatched","insightTrafficSourceType"),
                                     ("retention","audienceWatchRatio,relativeRetentionPerformance","elapsedVideoTimeRatio")):
                try: result[name]=analytics(yt,dict(args,metrics=metrics,dimensions=dim)) or None
                except Exception as exc: result[name+"_error"]=type(exc).__name__
    # Reach rows have their own retention clock; don't copy them into a newer sample.
    result["diagnosis"]=diagnosis(counts.get("viewCount",0),task.get("reach"),(result["analytics"] or {}).get("averageViewPercentage"))
    result["complete"]=True
    return result

def parse_reach(data,channel):
    rows=[]
    reader=csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
    required={"date","channel_id","video_id","video_thumbnail_impressions","video_thumbnail_impressions_ctr"}
    if not required<=set(reader.fieldnames or []): raise ValueError("reach columns")
    for row in reader:
        if row.get("channel_id")!=channel or not VIDEO.fullmatch(row.get("video_id","")): continue
        date=row["date"]
        if re.fullmatch(r"\d{8}",date): date=f"{date[:4]}-{date[4:6]}-{date[6:]}"
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",date): raise ValueError("reach date")
        impressions=int(row["video_thumbnail_impressions"])
        value=row.get("video_thumbnail_impressions_ctr")
        ctr=float(value) if value not in (None,"") else None
        if impressions<0 or (ctr is not None and not 0<=ctr<=100): raise ValueError("reach metric")
        rows.append(dict(video=row["video_id"],day=date,impressions=impressions,ctr=ctr))
        if len(rows)>1750: raise ValueError("reach row cap")
    return rows

def reach(yt, task, guard):
    # List before create, including after a lost response. Never invent zero reach.
    jobs=call(yt,"GET","/v1/jobs?pageSize=100",host=REPORT_HOST)
    if jobs.get("nextPageToken"): raise ValueError("report job pagination")
    matches=[j for j in jobs.get("jobs",[]) if j.get("reportTypeId")==REPORT_TYPE and not j.get("expireTime")]
    if not matches:
        types=call(yt,"GET","/v1/reportTypes?pageSize=100",host=REPORT_HOST)
        if not any(t.get("id")==REPORT_TYPE for t in types.get("reportTypes",[])):
            return {"status":"reach_type_unavailable"}
        guard()
        job=call(yt,"POST","/v1/jobs",dict(reportTypeId=REPORT_TYPE,name="Mandarin Minutes reach"),host=REPORT_HOST)
    else:
        job=sorted(matches,key=lambda j:j["id"])[0]
    jobid=job["id"]
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,160}",jobid): raise ValueError("report job identity")
    data=call(yt,"GET","/v1/jobs/"+quote(jobid,safe="")+"/reports?"+urlencode(dict(pageSize=100,startTimeAtOrAfter=(datetime.now(timezone.utc)-timedelta(days=29)).isoformat())),host=REPORT_HOST)
    if data.get("nextPageToken"): raise ValueError("report pagination")
    # The live schema stores a complete daily replacement. Refresh the newest
    # daily report each day; do not falsely mark historical backfills as ingested.
    candidates=sorted(data.get("reports",[]),key=lambda r:(r["startTime"],r["createTime"]))
    if not candidates: return {"status":"awaiting_report","job_id":jobid}
    report=candidates[-1]
    u=urlsplit(report["downloadUrl"])
    if u.scheme!="https" or u.netloc not in (REPORT_HOST,"www.googleapis.com") or not u.path.startswith(("/v1/","/download/","/youtube/")):
        raise ValueError("report download host")
    status,headers,raw=call(yt,"GET",u.path+("?" + u.query if u.query else ""),host=u.hostname,raw=True)
    if status!=200 or len(raw)>=1000000: raise ValueError("report download size or status")
    rows=parse_reach(raw,yt.channel)
    day=str(datetime.fromisoformat(report["startTime"].replace("Z","+00:00")).astimezone(ZoneInfo("America/Los_Angeles")).date())
    if any(row["day"]!=day for row in rows) or len({row["video"] for row in rows})!=len(rows):
        raise ValueError("reach daily identity")
    return {"status":"ready","day":day,"job_id":jobid,"report_id":report["id"],"rows":rows}

def tick(yt,store,lease,guard):
    # Only one reserved optional task per distribution tick. Failure is isolated.
    task={}
    deadline=DEADLINE.set(time.monotonic()+35)
    try:
        task=request(store,"growth22_task",lease=lease) or {}
        if not task.get("kind"): return
        kind=task["kind"]
        if kind=="navigation": value=organize(yt,task,guard)
        elif kind=="metrics": value=observe(yt,task)
        elif kind=="reach": value=reach(yt,task,guard)
        else: raise ValueError("growth task")
        if not request(store,"growth22_save",lease=lease,task=task,result=value).get("ok"):
            raise ValueError("growth receipt")
        yt.report["growth22"]={"task":kind,"status":value.get("status","ok"),"diagnosis":value.get("diagnosis")}
    except Exception as exc:
        # Never leak OAuth, raw external response, or let optional work stop publication.
        yt.report["growth22"]={"task":task.get("kind"),"status":"deferred","error":type(exc).__name__}
        if task.get("kind"):
            try: request(store,"growth22_save",lease=lease,task=task,result={"error":type(exc).__name__,"status":"error","complete":False})
            except Exception: pass
    finally:
        DEADLINE.reset(deadline)
