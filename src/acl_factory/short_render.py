"""Zero-token portrait lessons: pure selection and local rendering from approved assets.

No providers, HTTP, LLM or speech APIs are used by this module. Captions are copied
from the verified SRT, and audio is cut from the same verified MP4 at exact script
timestamps. Portrait cards use the existing original artwork, not a crop.
"""
import hashlib
import json
import math
import re
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from statistics import median

from PIL import Image, ImageDraw

from . import art

W, H, FPS, RATE = 720, 1280, 25, 24000
MAX_MEDIA = 1_000_000
HAN = re.compile(r"[\u3400-\u9fff]")
TIME = re.compile(r"(\d{2}):(\d{2}):(\d{2}),(\d{3})")
FORMATS = ("dialogue", "vocabulary", "phrase", "quiz", "pronunciation", "listening", "tone", "grammar")
PUNCT = re.compile(r"[\s，。！？、；：,.!?;:「」『』“”‘’（）()]")


class NoCandidate(ValueError):
    pass


def hash_bytes(blob):
    return hashlib.sha256(blob).hexdigest()


def canonical(text):
    return PUNCT.sub("", text)


def ms(s):
    m = TIME.fullmatch(s)
    if not m:
        raise ValueError("srt time")
    h, m, sec, milli = map(int, m.groups())
    return ((h * 60 + m) * 60 + sec) * 1000 + milli


def captions(srt):
    result = {}
    for block in re.split(r"\n\s*\n", srt.strip().replace("\r\n", "\n")):
        rows = block.splitlines()
        if len(rows) < 3 or " --> " not in rows[1]:
            raise ValueError("srt format")
        a, b = map(ms, rows[1].split(" --> "))
        if (a,b) in result or b <= a:
            raise ValueError("srt duplicate")
        result[a,b] = rows[2:]
    return result


def entries(script, srt):
    cap = captions(srt)
    rows = []
    last = -1
    for i, line in enumerate(script):
        a,b = (round(float(line[k])*1000) for k in ("start","speech_end"))
        if a < last or b <= a:
            raise ValueError("script chronology")
        last = b
        if line.get("hidden") or line.get("direction") == "advert":
            continue
        if line.get("speaker") != "zm_yunxi" or not HAN.search(line["spoken"]):
            continue
        cue = cap.get((a,b), [])
        if len(cue)!=2 or not re.search(r"\s{2,}",cue[0]):
            continue
        hanzi, py = re.split(r"\s{2,}",cue[0],maxsplit=1)
        if canonical(hanzi)!=canonical(line["spoken"]) or not HAN.search(hanzi) or HAN.search(py):
            continue
        gloss=cue[1].strip()
        if not gloss or gloss.startswith(('from "','from “')) or len(hanzi)>30 or len(py)>120 or len(gloss)>135 or b-a>9500:
            continue
        rows.append(dict(index=i,start_ms=a,end_ms=b,hanzi=hanzi,pinyin=py,gloss=gloss,
                         direction=line["direction"],section=line["section"]))
    return rows


def frame_count(row, minimum):
    speech=math.ceil((row["end_ms"]-row["start_ms"])*FPS/1000)
    return max(minimum,speech+35)


def make_plan(n, sha, topic, fmt, rows):
    minimum=200 if len(rows)==2 else 125
    cards=[dict(row,frames=max(frame_count(row,minimum),
                 math.ceil((row["end_ms"]-row["start_ms"])*FPS/1000)+75) if fmt=="quiz" else frame_count(row,minimum))
           for row in rows]
    total=50+75+sum(x["frames"] for x in cards)
    if not 20*FPS<=total<=45*FPS:
        return None
    # Prevent repeated educational content even if the same source is spoken again.
    key="|".join(dict.fromkeys(canonical(x["hanzi"]) for x in rows))
    return dict(version=1,n=n,source_sha=sha,topic=topic,format=fmt,cards=cards,
                frames=total,duration=total/FPS,fingerprint=hash_bytes(key.encode()),
                llm_tokens=0,tts_chars=0,resolution=[W,H],fps=FPS)


def plans(n, sha, teaching, script, srt):
    rows=entries(script,srt)
    topic=teaching["topic"]
    result=[]
    def add(fmt, group):
        if len(group)<2:
            return
        candidate=make_plan(n,sha,topic,fmt,group)
        if candidate:
            result.append(candidate)
    # Whole, consecutive conversation turns; never rearrange a conversation.
    groups={}
    for x in rows:
        if x["direction"]=="model" and "Listen" in x["section"]:
            groups.setdefault(x["section"],[]).append(x)
    for group in groups.values():
        for start in range(0,len(group),4):
            chunk=group[start:start+4]
            if 2<=len(chunk)<=4 and all(b["index"]==a["index"]+1 for a,b in zip(chunk,chunk[1:])):
                add("dialogue",chunk)
                add("listening",chunk)
    targets=teaching.get("targets") or teaching.get("introduced",[])
    chosen=[]
    for z,py,gloss in targets:
        row=next((x for x in rows if canonical(x["hanzi"])==canonical(z) and
                  x["pinyin"]==py and x["gloss"]==gloss and x["direction"]!="step"),None)
        if row and row["hanzi"] not in [x["hanzi"] for x in chosen]:
            chosen.append(row)
    for start in range(0,len(chosen)-2,3):
        add("vocabulary",chosen[start:start+3])
        add("quiz",chosen[start:start+3])
    for i,x in enumerate(rows):
        if x["direction"]!="model" or len(canonical(x["hanzi"]))<2:
            continue
        slow=next((y for y in rows[i+1:i+5] if y["direction"]=="slow" and
                   (y["hanzi"],y["pinyin"],y["gloss"])==(x["hanzi"],x["pinyin"],x["gloss"])),None)
        if slow:
            add("phrase",[x,slow])
            add("pronunciation",[x,slow])
    # Tone exercise only from an actual introductory pronunciation exercise.
    tone_rows=[x for x in rows if x["section"]=="Your plan" and len(canonical(x["hanzi"]))==1]
    if len(tone_rows)>=4 and len({x["hanzi"] for x in tone_rows[:4]})==4:
        add("tone",tone_rows[:4])
    # Grammar examples are kept in the source order; use the actual rule as text
    # only if it was spoken verbatim and captioned in the approved lesson.
    grammar=teaching.get("grammar")
    if grammar and len(grammar)<=125 and any(x.get("spoken")==grammar and not x.get("hidden")
                                             for x in script if x.get("direction")!="advert"):
        rule_rows=[x for x in rows if "Rule" in x["section"] and len(canonical(x["hanzi"]))>=2]
        distinct=[]
        for x in rule_rows:
            if x["hanzi"] not in [v["hanzi"] for v in distinct]:
                distinct.append(x)
        if len(distinct)>=2:
            before=len(result)
            add("grammar",distinct[:2])
            if len(result)>before:
                result[-1]["rule"]=grammar
    return result


def select(n, sha, teaching, script, srt, recent=(), observations=()):
    seen={x.get("fingerprint") for x in recent}
    candidates=[x for x in plans(n,sha,teaching,script,srt) if x["fingerprint"] not in seen]
    if not candidates:
        raise NoCandidate("no approved standalone content")
    # Conservative exploitation, with every third eligible lesson exploring.
    # Only use native retention values for comparable seven-day observations;
    # no extra network queries, no fabricated scores, no automatic edits.
    by_format={}
    for row in observations:
        value=row.get("retention")
        if type(value) in (float,int) and math.isfinite(value) and 0<=value<=300:
            by_format.setdefault(row.get("format"),[]).append(value)
    eligible={k:median(v) for k,v in by_format.items() if len(v)>=5}
    preferred=max(eligible,key=eligible.get) if len(eligible)>=2 and n%3 else None
    if n==1:
        preferred="dialogue"
    rotation=FORMATS[(n-1)%len(FORMATS):]+FORMATS[:(n-1)%len(FORMATS)]
    return min(candidates,key=lambda x:(x["format"]!=preferred,rotation.index(x["format"]),
                                        abs(x["duration"]-30),x["cards"][0]["index"]))


def verify_plan(plan, teaching, script, srt):
    if plan["llm_tokens"] or plan["tts_chars"] or plan["resolution"]!=[W,H] or plan["fps"]!=FPS:
        raise ValueError("plan budget")
    if plan not in plans(plan["n"],plan["source_sha"],teaching,script,srt):
        raise ValueError("plan source mismatch")
    if not 20<=plan["duration"]<=45:
        raise ValueError("plan duration")


HOOKS={
 "dialogue":"Listen to a real mini dialogue", "vocabulary":"Learn three Chinese words",
 "phrase":"Listen, then repeat the phrase", "quiz":"Can you say these in Chinese?",
 "pronunciation":"Practise natural pronunciation", "listening":"Can you follow this conversation?",
 "tone":"Listen to the tones", "grammar":"Practise this Chinese pattern"
}


def wrap(text, font, max_width):
    result=[]
    for paragraph in text.splitlines():
        # Chinese can wrap between characters; pinyin/English only between words.
        words=list(paragraph) if HAN.search(paragraph) and " " not in paragraph else paragraph.split()
        sep="" if HAN.search(paragraph) and " " not in paragraph else " "
        line=""
        for word in words:
            attempt=line+sep+word if line else word
            if line and font.getlength(attempt)>max_width:
                result.append(line)
                line=word
            else:
                line=attempt
        if line:
            result.append(line)
    return result


def block(draw, text, y, size, min_size, height, color, bold=True, width=500):
    if not text:
        return
    while size>=min_size:
        font=art.font(size,bold)
        rows=wrap(text,font,width)
        step=round(size*1.35)
        if rows and len(rows)*step<=height and all(font.getlength(x)<=width for x in rows):
            for i,line in enumerate(rows):
                xy=(310,y+(i+.5)*step)
                box=draw.textbbox(xy,line,font=font,anchor="mm")
                if not (48<=box[0]<=box[2]<=572 and y-5<=box[1]<=box[3]<=y+height+5):
                    raise NoCandidate("portrait text bounds")
                draw.text(xy,line,font=font,anchor="mm",fill=color)
            return
        size-=2
    raise NoCandidate("portrait text fit")


def portrait(plan, role, row=None, mouth=0, turn=0):
    im=Image.new("RGB",(W,H),art.PAPER)
    d=ImageDraw.Draw(im)
    d.rounded_rectangle((36,116,590,216),28,fill=art.INK)
    art.logo(d,57,138)
    block(d,"MANDARIN MINUTES",142,29,25,48,art.WHITE,width=420)
    block(d,f"Lesson {plan['n']}  •  Chinese practice",177,22,18,35,art.GOLD,width=460)
    d.rounded_rectangle((36,250,590,880),32,fill=art.WHITE,outline=art.INK,width=3)
    if role=="intro":
        block(d,HOOKS[plan["format"]],300,48,32,220,art.INK)
        block(d,plan.get("rule",plan["topic"]),545,36,24,220,art.TEAL)
    elif role=="outro":
        block(d,"Keep practising!",320,48,34,170,art.INK)
        block(d,f"Watch full lesson #{plan['n']} on Mandarin Minutes",515,36,24,240,art.TEAL)
    else:
        status="Your turn" if role=="practice" else "Listen"
        if plan["format"]=="quiz" and role=="prompt":
            status="Say it in Chinese"
        block(d,status,278,34,25,70,art.TEAL)
        hidden=role=="prompt" or (plan["format"]=="listening" and role=="speak")
        block(d,row["hanzi"] if not hidden else "?",373,76,38,235,art.INK)
        if not hidden:
            block(d,row["pinyin"],615,37,24,115,art.BLUE,bold=False)
        if plan["format"]!="listening" or role!="speak":
            block(d,row["gloss"],746,33,23,125,art.INK,bold=False)
    # Retain the original fox and rabbit. Use modest speaking pose changes,
    # not a claim of phoneme-perfect lip synchronization.
    art.place(im,False,180,1110,174,mouth=mouth if turn%2==0 else 0)
    art.place(im,True,442,1110,174,mouth=mouth if turn%2 else 0)
    block(d,"Listen • Repeat • Learn",1130,22,18,42,art.TEAL,width=480)
    return im


def ffmpeg(args, timeout=35):
    return subprocess.run(["ffmpeg","-v","error","-nostdin","-y",*args],
                          check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout).stdout


def audio_clip(source, row):
    duration=(row["end_ms"]-row["start_ms"])/1000
    data=ffmpeg(["-ss",f"{row['start_ms']/1000:.3f}","-i",str(source),"-t",f"{duration:.3f}",
                 "-map","0:a:0","-ac","1","-ar",str(RATE),"-f","s16le","pipe:1"],timeout=12)
    expected=round(duration*RATE)*2
    if len(data)%2 or abs(len(data)-expected)>RATE//10*2 or len(data)<1000 or not any(data):
        raise ValueError("source audio clip")
    return data[:expected].ljust(expected,b"\0")


def verify_media(path, plan, pcm, segments, root):
    import numpy as np
    raw=subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(path)],timeout=12)
    info=json.loads(raw)
    streams=info["streams"]
    video=[x for x in streams if x["codec_type"]=="video"]
    audio=[x for x in streams if x["codec_type"]=="audio"]
    if len(video)!=1 or len(audio)!=1 or (video[0]["width"],video[0]["height"])!=(W,H):
        raise ValueError("portrait geometry")
    if video[0]["codec_name"]!="h264" or audio[0]["codec_name"]!="aac" or video[0]["r_frame_rate"]!="25/1":
        raise ValueError("portrait codec")
    if abs(float(info["format"]["duration"])-plan["duration"])>0.15 or not 1<=path.stat().st_size<=MAX_MEDIA:
        raise ValueError("portrait duration or size")
    # Decode the entire video, then compare the decoded audio with the assembled
    # source PCM. Check every voiced card, not only file duration.
    ffmpeg(["-xerror","-threads","1","-i",str(path),"-map","0:v:0","-f","null","-"],timeout=25)
    heard=ffmpeg(["-i",str(path),"-map","0:a:0","-ac","1","-ar",str(RATE),"-f","s16le","pipe:1"],timeout=15)
    a=np.frombuffer(pcm,dtype="<i2").astype(float)
    b=np.frombuffer(heard,dtype="<i2").astype(float)
    if abs(len(a)-len(b))>RATE//5:
        raise ValueError("portrait audio length")
    at=50
    for row in plan["cards"]:
        # A quiz gives the learner two seconds before the recorded answer.
        start=(at+(50 if plan["format"]=="quiz" else 0))*RATE//FPS
        count=round((row["end_ms"]-row["start_ms"])*RATE/1000)
        x=a[start:start+count]
        y=b[start:start+count]
        if len(x)!=len(y) or len(x)<100 or np.std(x)<10 or np.std(y)<10:
            raise ValueError("portrait silent speech")
        if float(np.corrcoef(x,y)[0,1])<.80:
            raise ValueError("portrait audio alignment")
        at+=row["frames"]
    # Inspect one decoded frame in the middle of every planned card/pose.
    # This catches a bad concat time base or a visual cue sliding into another card.
    samples=[]
    offset=0
    for name,frames in segments:
        samples.append((offset+frames//2,name))
        offset+=frames
    filters="select="+ "+".join(f"eq(n\\,{frame})" for frame,_ in samples)+",scale=90:160"
    data=ffmpeg(["-threads","1","-i",str(path),"-map","0:v:0","-vf",filters,
                 "-vsync","0","-pix_fmt","rgb24","-f","rawvideo","pipe:1"],timeout=25)
    unit=90*160*3
    if len(data)!=len(samples)*unit:
        raise ValueError("portrait frame count")
    for i,(_,name) in enumerate(samples):
        reference=np.asarray(Image.open(root/name).convert("RGB").resize((90,160)),dtype=np.int16)
        actual=np.frombuffer(data[i*unit:(i+1)*unit],dtype=np.uint8).reshape((160,90,3)).astype(np.int16)
        if np.mean(np.abs(reference-actual))>18:
            raise ValueError("portrait frame alignment")
    return dict(width=W,height=H,fps=FPS,duration=plan["duration"],bytes=path.stat().st_size,
                audio_alignment="pass",frame_alignment="pass",decode="pass")


def render(source, plan, teaching, script, srt):
    verify_plan(plan,teaching,script,srt)
    if shutil.disk_usage(Path(source).parent).free<64*1024**2:
        raise OSError("short temporary space")
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        segments=[]
        audio=bytearray()
        def add(role, frames, row=None, mouth=0, turn=0, samples=None):
            if frames<=0:
                return
            name=f"card{len(segments):03d}.png"
            portrait(plan,role,row,mouth,turn).save(root/name,optimize=False)
            segments.append((name,frames))
            size=frames*RATE//FPS*2
            data=samples or b""
            if len(data)>size:
                raise ValueError("short audio bounds")
            audio.extend(data.ljust(size,b"\0"))
        add("intro",50)
        for i,row in enumerate(plan["cards"]):
            clip=audio_clip(source,row)
            speech=math.ceil(len(clip)/2*FPS/RATE)
            prompt=50 if plan["format"]=="quiz" else 0
            if prompt:
                add("prompt",prompt,row,turn=i)
            # One speech pose and one listening pose, both custom portrait cards.
            add("speak",speech,row,mouth=2,turn=i,samples=clip)
            add("practice",row["frames"]-speech-prompt,row,turn=i)
        add("outro",75)
        if sum(frames for _,frames in segments)!=plan["frames"] or len(audio)!=plan["frames"]*RATE//FPS*2:
            raise ValueError("short timeline")
        (root/"cards.txt").write_text("".join(f"file '{name}'\nduration {frames/FPS:.2f}\n" for name,frames in segments)
                                      +f"file '{segments[-1][0]}'\n")
        with wave.open(str(root/"audio.wav"),"wb") as w:
            w.setparams((1,2,RATE,0,"NONE","not compressed"))
            w.writeframes(audio)
        out=root/"short.mp4"
        for crf in (29,34):
            ffmpeg(["-f","concat","-safe","1","-i",str(root/"cards.txt"),"-i",str(root/"audio.wav"),
                     "-map","0:v:0","-map","1:a:0","-r",str(FPS),"-t",str(plan["duration"]),
                     "-c:v","libx264","-preset","veryfast","-threads","1","-pix_fmt","yuv420p",
                     "-crf",str(crf),"-maxrate","160k","-bufsize","320k","-c:a","aac","-b:a","48k",
                     "-movflags","+faststart",str(out)],timeout=55)
            if out.stat().st_size<=MAX_MEDIA:
                qa=verify_media(out,plan,bytes(audio),segments,root)
                return out.read_bytes(),qa
        raise NoCandidate("short storage cap")
