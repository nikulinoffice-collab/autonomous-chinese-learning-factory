"""V4 portrait mini-lessons: natural speech rhythm and active recall.

The original verified MP4/SRT/script are the only speech and linguistic sources.
No LLM/TTS/network access. A small original procedural music bed costs no quota.
"""
import base64
import io
import math
import re
import shutil
import tempfile
import wave
from pathlib import Path
from statistics import median
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw

from . import art, short_render as base

W,H,FPS,RATE=base.W,base.H,base.FPS,base.RATE
MAX_MEDIA=base.MAX_MEDIA
NoCandidate=base.NoCandidate
hash_bytes=base.hash_bytes

INK="#14233D"
DARK="#10213B"
LIGHT="#FFF8EC"
ACCENT="#FFD36A"
MINT="#7AE8C7"
PINK="#FF8677"
CX=W//2
LEFT,RIGHT=83,637
COUNTDOWN=4*FPS
STYLE="animated-stage-v4"
MIN_FRAMES=30*FPS
MAX_FRAMES=45*FPS

def english_rows(script,srt):
    caps=base.captions(srt)
    result={}
    for i,x in enumerate(script):
        if x.get("hidden") or x.get("speaker") not in ("orpheus","luna") or "advert" in x.get("direction","").lower():
            continue
        a,b=(round(float(x[k])*1000) for k in ("start","speech_end"))
        text=x["spoken"]
        if caps.get((a,b))==[text] and 300<=b-a<=5500 and not base.HAN.search(text):
            result.setdefault(text,dict(index=i,start_ms=a,end_ms=b,text=text,speaker=x["speaker"]))
    return result

def voiced_frames(clip):
    return math.ceil((clip["end_ms"]-clip["start_ms"])*FPS/1000)

def pause_frames(role,row,fmt):
    """Minimum speech-free tail after the complete, unchanged source cue."""
    question=row["hanzi"].rstrip().endswith(("？","?")) or row["gloss"].rstrip().endswith("?")
    if role=="hook":
        return math.ceil(.8*FPS)
    if role=="speak":
        return math.ceil((1.2 if fmt in ("vocabulary","quiz","pronunciation","phrase") else 1.0)*FPS)
    if role=="translation":
        return math.ceil((.8 if question else .72)*FPS)
    if role=="challenge":
        # Four full seconds, five for longer phrases, after the prompt.
        return (5 if len(base.canonical(row["hanzi"]))>8 else 4)*FPS
    if role=="reveal":
        return math.ceil(1.4*FPS)
    return 0

def timeline(candidate,english):
    cards=candidate["cards"]
    if not 1<=len(cards)<=3:
        return None
    events=[]
    def add(role,row,clip=None,minimum=0):
        tail=pause_frames(role,cards[row],candidate["format"])
        frames=max(minimum,voiced_frames(clip)+tail if clip else tail)
        if frames:
            events.append(dict(role=role,row=row,frames=frames,clip=clip,
                               pause_frames=tail))
    first=cards[0]
    hook=english.get(first["gloss"])
    if candidate["format"]=="grammar":
        hook=english.get(candidate.get("rule"))
        if not hook:
            return None
    # If there is no approved English recording, use the same verified
    # translation as a readable, silent hook. No synthetic speech.
    add("hook",0,hook,minimum=math.ceil(1.6*FPS))
    for i,row in enumerate(cards):
        add("speak",i,row,minimum=50)
        translation=english.get(row["gloss"])
        repeated=i>0 and row["hanzi"]==cards[i-1]["hanzi"]
        if translation and (i or not hook) and not repeated:
            add("translation",i,translation,minimum=38)
        else:
            # The translation is already visible; give the learner a stable
            # reading interval without repeating the same narration.
            add("translation",i,minimum=math.ceil(1.0*FPS))
    def recall(i):
        row=cards[i]
        add("challenge",i,english.get(row["gloss"]))
        add("reveal",i,row,minimum=math.ceil(2.0*FPS))
    recall(0)
    # Use additional meaningful retrieval practice instead of cramming a
    # fourth line or stretching the music. Every answer is an approved clip.
    recalled={base.canonical(cards[0]["hanzi"])}
    for i,row in enumerate(cards[1:],1):
        if sum(e["frames"] for e in events)+30>=MIN_FRAMES:
            break
        key=base.canonical(row["hanzi"])
        if key not in recalled:
            recall(i)
            recalled.add(key)
    if sum(e["frames"] for e in events)+30<MIN_FRAMES:
        recall(0)
    add("outro",0,minimum=30)
    total=sum(e["frames"] for e in events)
    if not MIN_FRAMES<=total<=MAX_FRAMES:
        return None
    return dict(candidate,version=4,style=STYLE,events=events,
                frames=total,duration=total/FPS,hook_voiced=bool(hook))

def candidates(n,sha,teaching,script,srt):
    en=english_rows(script,srt)
    result=[]
    for source in base.plans(n,sha,teaching,script,srt):
        variants=[source]
        if len(source["cards"])>3:
            # Preserve consecutive dialogue turns. A partial conversation must
            # end on a complete non-question response, not an unanswered prompt.
            variants=[]
            if source["format"] in ("dialogue","listening"):
                for length in (3,2):
                    rows=source["cards"][:length]
                    if rows[-1]["gloss"].rstrip().endswith("?") or rows[-1]["hanzi"].rstrip().endswith("？"):
                        continue
                    variant=base.make_plan(n,sha,source["topic"],source["format"],rows)
                    if variant:
                        variants.append(variant)
        for candidate in variants:
            if value:=timeline(candidate,en):
                result.append(value)
    return result

def verify_rhythm(plan):
    """Independent structural check before render, and again on decoded media."""
    if not MIN_FRAMES<=plan["frames"]<=MAX_FRAMES or not 1<=len(plan["cards"])<=3:
        raise ValueError("rhythm density")
    if plan["frames"]!=sum(e["frames"] for e in plan["events"]):
        raise ValueError("rhythm total")
    gaps=[]
    prompts=[]
    for e in plan["events"]:
        row=plan["cards"][e["row"]]
        tail=pause_frames(e["role"],row,plan["format"])
        speech=voiced_frames(e["clip"]) if e["clip"] else 0
        if e["pause_frames"]!=tail or e["frames"]-speech<tail:
            raise ValueError("rhythm pause")
        if e["clip"]:
            gaps.append((e["frames"]-speech)/FPS)
        if e["role"]=="challenge":
            prompts.append(tail/FPS)
    if not gaps or min(gaps)<.6 or not prompts or any(x<3 or x>5 for x in prompts):
        raise ValueError("rhythm gate")
    return dict(minimum_speech_gap=round(min(gaps),2),answer_seconds=prompts,
                teaching_phrases=len(plan["cards"]),speech_segments=len(gaps),
                pause_policy="natural-v4")

def select(n,sha,teaching,script,srt,recent=(),observations=()):
    seen={x.get("fingerprint") for x in recent}
    choices=[x for x in candidates(n,sha,teaching,script,srt) if x["fingerprint"] not in seen]
    if not choices:
        raise NoCandidate("no eligible animated lesson")
    scores={}
    for x in observations:
        value=x.get("retention")
        if type(value) in (float,int) and math.isfinite(value) and 0<=value<=300:
            scores.setdefault(x.get("format"),[]).append(value)
    eligible={k:median(v) for k,v in scores.items() if len(v)>=5}
    rotation=base.FORMATS[(n-1)%len(base.FORMATS):]+base.FORMATS[:(n-1)%len(base.FORMATS)]
    prefer="dialogue" if n==1 else (max(eligible,key=eligible.get) if len(eligible)>=2 and n%3 else rotation[0])
    def question_hook(x):
        return x["hook_voiced"] and x["cards"][0]["gloss"].rstrip().endswith("?")
    return min(choices,key=lambda x:(x["format"]!=prefer,not question_hook(x),not x["hook_voiced"],abs(x["duration"]-34),
                                     rotation.index(x["format"]),x["cards"][0]["index"]))

def verify_plan(plan,teaching,script,srt):
    if plan not in candidates(plan["n"],plan["source_sha"],teaching,script,srt):
        raise ValueError("animated plan source mismatch")
    if plan["llm_tokens"] or plan["tts_chars"] or not 30<=plan["duration"]<=45:
        raise ValueError("animated plan budget")
    verify_rhythm(plan)

def text(d,s,y,size=35,min_size=23,height=90,color=LIGHT,bold=True,width=510):
    if not s:
        return
    while size>=min_size:
        font=art.font(size,bold)
        rows=base.wrap(s,font,width)
        step=round(size*1.35)
        if rows and len(rows)*step<=height and all(font.getlength(x)<=width for x in rows):
            for i,line in enumerate(rows):
                xy=(CX,y+(i+.5)*step)
                box=d.textbbox(xy,line,font=font,anchor="mm")
                if not (LEFT+8<=box[0]<=box[2]<=RIGHT-8 and y-5<=box[1]<=box[3]<=y+height+5):
                    raise NoCandidate("centered text bounds")
                d.text(xy,line,font=font,anchor="mm",fill=color)
            return
        size-=2
    raise NoCandidate("centered text fit")

def countdown(event,local):
    if event["role"]!="challenge":
        return None
    duration=event.get("pause_frames",COUNTDOWN)
    start=event["frames"]-duration
    if local<start or local>=event["frames"]:
        return None
    return math.ceil((event["frames"]-local)/FPS)

def character_edges(hanzi,clip):
    """Estimate syllable boundaries from the original clip's speech envelope.

    One Han character corresponds to one syllable in the ordinary source text.
    This is an acoustic heuristic, not forced alignment or a phoneme transcript.
    Punctuation is never a voiced character. Silence at the ends is excluded.
    """
    positions=[i for i,c in enumerate(hanzi) if base.HAN.fullmatch(c)]
    if not positions or clip is None or not len(clip):
        return ()
    hop=RATE//100
    x=np.asarray(clip,dtype=float)
    padded=np.pad(x,(0,(-len(x))%hop))
    rms=np.sqrt(np.mean(padded.reshape(-1,hop)**2,axis=1))
    peak=float(rms.max())
    if peak<10:
        return ()
    voice=np.flatnonzero(rms>=max(10,peak*.035))
    if not len(voice):
        return ()
    start,end=int(voice[0]),int(voice[-1])+1
    n=len(positions)
    if end-start<n:
        return ()
    weights=np.ones(n)
    if n>1:
        weights[0]+=0.4
        weights[-1]-=0.2
    for j in range(n-1):
        gap=hanzi[positions[j]+1:positions[j+1]]
        if any(c in "，。！？、；：,.!?;:" for c in gap):
            weights[j]+=.5
    inner=start+np.cumsum(weights)[:-1]/weights.sum()*(end-start)
    edges=[start]
    for j,boundary in enumerate(inner,1):
        edges.append(max(edges[-1]+1,min(end-(n-j),round(float(boundary)))))
    edges.append(end)
    return tuple((i,a*hop,min(b*hop,len(x))) for i,a,b in zip(positions,edges,edges[1:]))

def active_character(edges,local):
    sample=local*RATE//FPS
    return next((i for i,a,b in edges if a<=sample<b),-1)

def hanzi_text(d,hanzi,active,y=765,height=132):
    # Use exact original text, keeping the visible line centered even as the
    # highlight moves. Draw by character so punctuation cannot be selected.
    for size in range(63,33,-2):
        font=art.font(size)
        lines=[]
        row=[]
        width=0
        for i,c in enumerate(hanzi):
            advance=font.getlength(c)
            if row and width+advance>500:
                lines.append(row)
                row=[]; width=0
            row.append((i,c,advance)); width+=advance
        if row: lines.append(row)
        step=round(size*1.15)
        if not lines or len(lines)*step>height:
            continue
        for j,row in enumerate(lines):
            x=CX-sum(w for _,_,w in row)/2
            cy=y+(j+.5)*step
            for i,c,w in row:
                if i==active and base.HAN.fullmatch(c):
                    d.rounded_rectangle((round(x),round(cy-size*.49),round(x+w),round(cy+size*.50)),8,fill=ACCENT)
                box=d.textbbox((x+w/2,cy),c,font=font,anchor="mm")
                if not (LEFT+8<=box[0]<=box[2]<=RIGHT-8 and y-5<=box[1]<=box[3]<=y+height+5):
                    raise NoCandidate("centered hanzi bounds")
                d.text((x+w/2,cy),c,font=font,anchor="mm",fill=INK)
                x+=w
        return
    raise NoCandidate("centered hanzi fit")

def theme(topic):
    votes={k:0 for k in art.PLACES}
    for word in re.findall("[a-z]+",topic.lower()):
        place=art.PLACE.get(word) or art.PLACE.get(word.removesuffix("s"))
        if place: votes[place]+=1
    best=max(votes,key=votes.get)
    return best if votes[best] else "park"

@lru_cache(6)
def static_scene(place):
    scene=art.scene(place)
    sw,sh=scene.size
    cropw=sw
    croph=min(sh,round(cropw*430/(RIGHT-LEFT)))
    y0=round((sh-croph)*.68)
    panel=scene.crop((0,y0,cropw,y0+croph)).resize((RIGHT-LEFT,430),Image.Resampling.BICUBIC)
    mask=Image.new("L",panel.size,0)
    ImageDraw.Draw(mask).rounded_rectangle((0,0,panel.width-1,panel.height-1),28,fill=255)
    return panel,mask

def backdrop(plan):
    im=Image.new("RGB",(W,H),DARK)
    d=ImageDraw.Draw(im)
    for y in range(H):
        t=y/H
        d.line((0,y,W,y),fill=(int(15+14*t),int(31+15*t),int(55+21*t)))
    d.ellipse((-260,10,430,700),fill="#193A51")
    d.ellipse((360,700,1050,1390),fill="#193B48")
    # Symmetric windows and margins. Place the static scenery once, not once per frame.
    d.rounded_rectangle((LEFT,116,RIGHT,158),21,fill="#253D57")
    art.logo(d,LEFT+10,114)
    text(d,"MANDARIN MINUTES",123,23,19,30,ACCENT,width=400)
    d.rounded_rectangle((LEFT,744,RIGHT,1056),30,fill=LIGHT)
    d.rounded_rectangle((LEFT+16,1080,RIGHT-16,1090),5,fill="#344B60")
    panel,mask=static_scene(theme(plan["topic"]))
    im.paste(panel,(LEFT,300),mask)
    return im

def stage(plan,event,idx,local,total,bg,clip,edges=()):
    row=plan["cards"][event["row"]]
    role=event["role"]
    im=bg.copy()
    d=ImageDraw.Draw(im)
    global_frac=total/max(1,plan["frames"])
    if role=="hook":
        header="Chinese grammar in action" if plan["format"]=="grammar" else "Can you say this in Chinese?"
    elif role=="challenge":
        header="YOUR TURN"
    elif role=="reveal":
        header="Here is the answer"
    elif role=="outro":
        header="Keep practising"
    else:
        header=plan["topic"] if idx<2 else ("Listen and follow" if role=="speak" else "What it means")
    text(d,header,178,42,27,118,LIGHT)
    # The scene is already baked into bg. Only the actors move.
    active=event["row"]%2
    if role in ("hook","translation","challenge") and event["clip"]:
        active=int(event["clip"].get("speaker")=="luna")
    voiced=event["clip"] is not None and local<voiced_frames(event["clip"])
    speech=0
    if voiced and clip is not None:
        a=local*RATE//FPS
        z=clip[a:a+RATE//12]
        if len(z):
            speech=min(3,max(0,int(np.sqrt(np.mean(z.astype(float)**2))/1000)))
    for i,x in enumerate((CX-129,CX+129)):
        focused=i==active and voiced
        bob=round(4*math.sin(total/8+i)+(3*math.sin(local/3) if focused and speech else 0))
        size=242 if focused else 204
        art.place(im,bool(i),x,712+bob,size,mouth=speech if focused else 0,
                  blink=(total+i*23)%97<4,wave=role=="outro",happy=role=="reveal" and focused)
    d=ImageDraw.Draw(im)
    # No flickering LISTEN/SPEAKING labels. Actor scale conveys the turn.
    if role=="challenge":
        text(d,row["gloss"],770,41,26,120,INK)
        value=countdown(event,local)
        if value is None:
            text(d,"Get ready",915,32,24,80,"#006D64")
        else:
            d.ellipse((CX-42,892,CX+42,976),fill="#006D64")
            d.text((CX,934),str(value),font=art.font(50),anchor="mm",fill=LIGHT)
            text(d,"Say it aloud",979,24,21,34,"#006D64")
        rail=RIGHT-LEFT-56
        x=LEFT+28
        d.rounded_rectangle((x,1027,x+rail,1039),6,fill="#E4DCCB")
        remaining=min(1,max(0,(event["frames"]-local)/event.get("pause_frames",COUNTDOWN)))
        if remaining>0:
            d.rounded_rectangle((x,1027,x+max(12,round(rail*remaining)),1039),6,fill="#E68B26")
    elif role=="hook":
        hook_text=event["clip"]["text"] if event["clip"] else row["gloss"]
        text(d,hook_text,768,44,25,206,INK)
        text(d,"Listen for the answer",988,26,21,50,"#006D64")
    elif role=="outro":
        text(d,"Full lesson "+str(plan["n"]),803,43,29,100,INK)
        text(d,"Mandarin Minutes",929,32,25,80,"#006D64")
    else:
        # Keep the approved caption exact, visible, and large. Listening
        # variants reveal after the audio; quiz answer only on reveal.
        hide=plan["format"]=="listening" and role=="speak"
        # Only Chinese speech gets a moving highlight, based on the source
        # envelope. The full phrase and its pinyin never jump or resize.
        if hide:
            text(d,"Listen closely",765,63,34,132,INK)
        else:
            hanzi_text(d,row["hanzi"],active_character(edges,local) if role in ("speak","reveal") else -1)
        if not hide:
            text(d,row["pinyin"],905,34,23,65,"#006D64",False)
            text(d,row["gloss"],978,28,21,72,INK,False)
        if role=="reveal":
            d.rounded_rectangle((LEFT+9,754,RIGHT-9,1047),24,outline="#008058",width=4)
    if global_frac>0:
        d.rounded_rectangle((LEFT+16,1080,LEFT+16+max(10,round((RIGHT-LEFT-32)*global_frac)),1090),5,fill=MINT)
    return im

def music(total):
    # Original quiet plucked motif (no third-party recording or rights issue).
    out=np.zeros(total,dtype=np.float32)
    scale=(57,64,69,71,64,62,69,64)
    for i,offset in enumerate(range(0,total,int(RATE*.48))):
        length=min(total-offset,int(RATE*.36))
        t=np.arange(length)/RATE
        a=2*np.pi*440*(2**((scale[i%len(scale)]-69)/12))*t
        env=np.minimum(1,t*100)*np.exp(-t/.11)*np.minimum(1,(length-1-np.arange(length))/300)
        out[offset:offset+length]+=.004*(np.sin(a)+.21*np.sin(2*a))*env
    return out

def verify_media(path,plan,pcm,samples):
    import json,subprocess
    info=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(path)],timeout=12))
    v=[x for x in info["streams"] if x["codec_type"]=="video"]
    a=[x for x in info["streams"] if x["codec_type"]=="audio"]
    if len(v)!=1 or len(a)!=1 or (v[0]["width"],v[0]["height"],v[0]["codec_name"],v[0]["r_frame_rate"])!=(W,H,"h264","25/1") or a[0]["codec_name"]!="aac":
        raise ValueError("animated media format")
    if abs(float(info["format"]["duration"])-plan["duration"])>.15 or not 1<=path.stat().st_size<=MAX_MEDIA:
        raise ValueError("animated media size")
    base.ffmpeg(["-xerror","-threads","1","-i",str(path),"-map","0:v:0","-f","null","-"],timeout=25)
    heard=base.ffmpeg(["-i",str(path),"-map","0:a:0","-ac","1","-ar",str(RATE),"-f","s16le","pipe:1"],timeout=15)
    actual=np.frombuffer(heard,dtype="<i2").astype(float)
    expected=np.frombuffer(pcm,dtype="<i2").astype(float)
    if abs(len(actual)-len(expected))>RATE//5:
        raise ValueError("animated audio length")
    at=0
    voiced=0
    quiet_peaks=[]
    rhythm=verify_rhythm(plan)
    for event in plan["events"]:
        if event["clip"]:
            start=at*RATE//FPS
            count=round((event["clip"]["end_ms"]-event["clip"]["start_ms"])*RATE/1000)
            x,y=expected[start:start+count],actual[start:start+count]
            if len(x)!=len(y) or len(x)<100 or min(np.std(x),np.std(y))<10 or np.corrcoef(x,y)[0,1]<.80:
                raise ValueError("animated source audio alignment")
            voiced+=1
        # Independently inspect the actual decoded tail. Allow a short AAC
        # boundary guard; no speech may spill into the protected pause.
        if event["pause_frames"]:
            tail_start=(at+event["frames"]-event["pause_frames"])*RATE//FPS
            tail_end=(at+event["frames"])*RATE//FPS
            quiet=actual[tail_start+RATE//12:tail_end-RATE//12]
            if len(quiet)<RATE//4:
                raise ValueError("decoded pause length")
            # RMS of every 100-ms window, not merely whole-tail average.
            hop=RATE//10
            levels=[float(np.sqrt(np.mean(quiet[i:i+hop]**2)))/32768
                    for i in range(0,len(quiet),hop) if len(quiet[i:i+hop])>=hop//2]
            peak=max(levels,default=0)
            if peak>.015:
                raise ValueError("decoded pause contains loud audio")
            quiet_peaks.append(peak)
        at+=event["frames"]
    if voiced<3:
        raise ValueError("animated voice count")
    filt="select="+"+".join(f"eq(n\\,{frame})" for frame,_ in samples)+",scale=144:256"
    data=base.ffmpeg(["-threads","1","-i",str(path),"-map","0:v:0","-vf",filt,"-vsync","0",
                      "-pix_fmt","rgb24","-f","rawvideo","pipe:1"],timeout=25)
    unit=144*256*3
    if len(data)!=len(samples)*unit: raise ValueError("animated frame samples")
    decoded=[]
    for i,(_,ref) in enumerate(samples):
        frame=np.frombuffer(data[i*unit:(i+1)*unit],dtype=np.uint8).reshape((256,144,3))
        if np.mean(np.abs(frame.astype(np.int16)-ref))>19: raise ValueError("animated frame alignment")
        decoded.append(frame)
    # Private, small contact sheet from the *decoded* video. It is not a
    # replacement render and is not included in public metadata or Telegram logs.
    first=0
    second=next((i for i,e in enumerate(plan["events"]) if e["role"]=="speak"),1)
    sheet=Image.new("RGB",(288,256))
    for j,k in enumerate((first,second)):
        sheet.paste(Image.fromarray(decoded[k]),(j*144,0))
    preview=None
    for quality in (70,55,40):
        stream=io.BytesIO()
        sheet.save(stream,format="JPEG",quality=quality,optimize=True)
        if stream.tell()<=5500:
            preview=base64.b64encode(stream.getvalue()).decode("ascii")
            break
    return dict(width=W,height=H,fps=FPS,duration=plan["duration"],bytes=path.stat().st_size,
                decode="pass",audio_alignment="pass",frame_alignment="pass",style=plan["style"],
                voice_segments=voiced,hook_voiced=plan["hook_voiced"],visual_samples=len(samples),preview_jpeg=preview,
                rhythm=rhythm,quiet_pause_windows=len(quiet_peaks),
                max_pause_rms=round(max(quiet_peaks,default=0),5))

def render(source,plan,teaching,script,srt):
    verify_plan(plan,teaching,script,srt)
    if shutil.disk_usage(Path(source).parent).free<80*1024**2: raise OSError("short temporary space")
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        total=plan["frames"]*RATE//FPS
        audio=music(total)
        bg=backdrop(plan)
        cache={}
        keys=[]
        references=[]
        at=0
        for i,event in enumerate(plan["events"]):
            clip=None
            if event["clip"]:
                row=event["clip"]
                key=(row["start_ms"],row["end_ms"])
                if key not in cache:
                    cache[key]=np.frombuffer(base.audio_clip(source,row),dtype="<i2").copy()
                clip=cache[key]
                pos=at*RATE//FPS
                value=clip.astype(np.float32)/32768
                ramp=min(120,len(value)//2)
                if ramp:
                    value[:ramp]*=np.linspace(0,1,ramp)
                    value[-ramp:]*=np.linspace(1,0,ramp)
                audio[pos:pos+len(value)]=audio[pos:pos+len(value)]*.1+value
            frames=event["frames"]
            # Update motion at 8.33 Hz, output at 25 FPS. Render at most 376 keyframes.
            edges=character_edges(plan["cards"][event["row"]]["hanzi"],clip) if event["role"] in ("speak","reveal") else ()
            ticks=set(range(0,frames,3))
            if event["role"]=="challenge":
                duration=event["pause_frames"]
                ticks.update(frames-duration+i*FPS for i in range(duration//FPS))
            for _,a,b in edges:
                ticks.update((math.ceil(a*FPS/RATE),math.ceil(b*FPS/RATE)))
            ticks=sorted(k for k in ticks if 0<=k<frames)
            mid=ticks[len(ticks)//2]
            for j,k in enumerate(ticks):
                im=stage(plan,event,i,k,at+k,bg,clip,edges)
                name=f"f{len(keys):04d}.jpg"
                im.save(root/name,quality=89,subsampling=0)
                count=(ticks[j+1] if j+1<len(ticks) else frames)-k
                keys.append((name,count))
                if k==mid:
                    references.append((at+k+count//2,np.asarray(im.resize((144,256)),dtype=np.int16)))
            at+=frames
        if at!=plan["frames"] or len(keys)<80:
            raise ValueError("animated keyframe count")
        pcm=(np.clip(audio,-.94,.94)*32767).astype("<i2").tobytes()
        with wave.open(str(root/"audio.wav"),"wb") as w:
            w.setparams((1,2,RATE,0,"NONE","not compressed"))
            w.writeframes(pcm)
        (root/"frames.txt").write_text("".join(f"file '{name}'\nduration {n/FPS:.2f}\n" for name,n in keys)
                                       +f"file '{keys[-1][0]}'\n")
        out=root/"short.mp4"
        for crf,rate in ((26,"245k"),(31,"180k")):
            base.ffmpeg(["-f","concat","-safe","1","-i",str(root/"frames.txt"),"-i",str(root/"audio.wav"),
                         "-map","0:v:0","-map","1:a:0","-r",str(FPS),"-t",str(plan["duration"]),
                         "-c:v","libx264","-preset","veryfast","-threads","1","-pix_fmt","yuv420p",
                         "-crf",str(crf),"-maxrate",rate,"-bufsize","400k","-c:a","aac","-b:a","56k",
                         "-movflags","+faststart",str(out)],timeout=70)
            if out.stat().st_size<=MAX_MEDIA:
                qa=verify_media(out,plan,pcm,references)
                qa["keyframes"]=len(keys)
                qa["answer_seconds"]=qa["rhythm"]["answer_seconds"]
                qa["highlight_alignment"]="source_envelope_estimate"
                qa["layout_center"]=CX
                qa["static_scene"]=True
                return out.read_bytes(),qa
        raise NoCandidate("animated storage cap")
