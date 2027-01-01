import ast
import subprocess
from pathlib import Path
from acl_factory import short_quality as q

def source():
    rows=[]; caps=[]
    phrases=[("你好","nǐ hǎo","Hello!"),("你叫什么","nǐ jiào shén me","What's your name?"),
             ("我叫李明","wǒ jiào lǐ míng","I'm Li Ming."),("再见","zài jiàn","Goodbye!")]
    for i,(z,py,en) in enumerate(phrases):
        a=i*2
        rows.append(dict(start=a,speech_end=a+1,hidden=False,direction="model",speaker="zm_yunxi",spoken=z,section="Part 1: Listen"))
        caps.append(f"{i+1}\n00:00:{a:02},000 --> 00:00:{a+1:02},000\n{z}   {py}\n{en}\n")
    for i,(_,_,en) in enumerate(phrases):
        a=10+i*2
        rows.append(dict(start=a,speech_end=a+1,hidden=False,direction="story",speaker="luna",spoken=en,section="Part 1: Repeat"))
        caps.append(f"{i+5}\n00:00:{a:02},000 --> 00:00:{a+1:02},000\n{en}\n")
    return dict(topic="Meeting new people",introduced=phrases),rows,"\n".join(caps)

def test_quality_plan_and_zero_token():
    t,lines,srt=source()
    p=q.select(1,"a"*64,t,lines,srt)
    assert p["style"]==q.STYLE and p["hook_voiced"]
    assert p["events"][0]["role"]=="hook" and p["events"][0]["clip"]["speaker"]=="luna"
    assert any(e["role"]=="challenge" for e in p["events"])
    assert any(e["role"]=="reveal" for e in p["events"])
    assert p["llm_tokens"]==p["tts_chars"]==0
    q.verify_plan(p,t,lines,srt)
    tree=ast.parse(Path(q.__file__).read_text())
    banned={"gateway","agents","aura","google_voice","requests","urllib","openrouter","groq","production_team","directed"}
    assert not any(isinstance(n,(ast.Import,ast.ImportFrom)) and any(x.name.split(".")[0] in banned for x in n.names) for n in ast.walk(tree))

def test_render_dynamic_frames(tmp_path):
    t,lines,srt=source()
    p=q.select(1,"a"*64,t,lines,srt)
    src=tmp_path/"source.mp4"
    subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=size=320x180:rate=25:duration=18",
                    "-f","lavfi","-i","sine=frequency=440:sample_rate=24000:duration=18","-t","18",
                    "-c:v","libx264","-c:a","aac",str(src)],check=True,timeout=25)
    media,qa=q.render(src,p,t,lines,srt)
    assert 0<len(media)<=q.MAX_MEDIA
    assert qa["frame_alignment"]==qa["audio_alignment"]==qa["decode"]=="pass"
    assert qa["hook_voiced"] and qa["keyframes"]>=80 and qa["voice_segments"]>=4
    assert qa["rhythm"]["minimum_speech_gap"]>=.6
    assert qa["quiet_pause_windows"]>0 and qa["max_pause_rms"]<=.015

def test_question_hook_preferred_over_greeting():
    t,lines,srt=source()
    choices=q.candidates(1,"a"*64,t,lines,srt)
    assert any(p["hook_voiced"] for p in choices)
    # Two equal format options: a question should outrank an easier greeting.
    import unittest.mock
    a=choices[0]
    b=dict(a,cards=[dict(a["cards"][0],gloss="What's your name?"),*a["cards"][1:]])
    with unittest.mock.patch.object(q,"candidates",return_value=[a,b]):
        assert q.select(1,"a"*64,t,lines,srt)==b

def test_centered_scene_and_exact_countdown():
    import numpy as np
    t,lines,srt=source()
    p=q.select(1,"a"*64,t,lines,srt)
    bg=q.backdrop(p)
    assert q.LEFT+q.RIGHT==q.W
    c=next(e for e in p["events"] if e["role"]=="challenge")
    duration=c["pause_frames"]
    start=c["frames"]-duration
    assert start>=q.voiced_frames(c["clip"]) if c["clip"] else start==0
    assert q.countdown(c,start-1) is None
    assert [q.countdown(c,start+i*q.FPS) for i in range(duration//q.FPS)]==list(range(duration//q.FPS,0,-1))
    assert q.countdown(c,c["frames"]) is None
    e=next(e for e in p["events"] if e["role"]=="speak")
    # Scenery in the upper stage (above both actors) never changes.
    x=q.stage(p,e,1,0,0,bg,None)
    y=q.stage(p,e,1,20,20,bg,None)
    assert np.array_equal(np.asarray(x)[315:390,110:610],np.asarray(y)[315:390,110:610])

def test_source_envelope_hanzi_highlight():
    import numpy as np
    audio=np.zeros(q.RATE*2,dtype=np.int16)
    audio[2400:-2400]=1200
    edges=q.character_edges("你好，王芳！",audio)
    assert [i for i,_,_ in edges]==[0,1,3,4]
    assert all(a<b for _,a,b in edges)
    assert q.active_character(edges,0)==-1
    assert q.active_character(edges,49)==-1
    for i,a,b in edges:
        frame=(a+b)*q.FPS//(2*q.RATE)
        assert q.active_character(edges,frame)==i
    assert q.character_edges("你好",np.zeros(q.RATE))==()

def test_natural_rhythm_and_density():
    import copy
    import pytest
    t,lines,srt=source()
    p=q.select(1,"a"*64,t,lines,srt)
    assert 30<=p["duration"]<=45 and len(p["cards"])<=3
    assert all(e["frames"]>=q.voiced_frames(e["clip"])+e["pause_frames"]
               for e in p["events"] if e["clip"])
    assert all(e["pause_frames"]>=q.FPS for e in p["events"] if e["role"]=="speak")
    assert all(e["pause_frames"]>=4*q.FPS for e in p["events"] if e["role"]=="challenge")
    assert p["cards"][-1]["gloss"][-1]!="?"
    broken=copy.deepcopy(p)
    e=next(e for e in broken["events"] if e["role"]=="speak")
    e["frames"]-=e["pause_frames"]
    broken["frames"]=sum(e["frames"] for e in broken["events"])
    with pytest.raises(ValueError):q.verify_rhythm(broken)
