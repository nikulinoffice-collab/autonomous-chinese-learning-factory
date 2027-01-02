"""No provider calls are required for these tests."""
import ast
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import Mock
import pytest
from acl_factory import short_render as s, shorts

def fixture():
    script=[]
    cues=[]
    words=[("你好","nǐ hǎo","Hello"),("你叫什么","nǐ jiào shén me","What's your name?"),
           ("我叫李明","wǒ jiào lǐ míng","I'm Li Ming."),("再见","zài jiàn","Goodbye")]
    for i,(z,py,en) in enumerate(words):
        a=i*3
        script.append(dict(start=a,speech_end=a+1,hidden=False,direction="model",speaker="zm_yunxi",spoken=z,section="Part 1: Listen"))
        cues.append(f"{i+1}\n00:00:{a:02},000 --> 00:00:{a+1:02},000\n{z}   {py}\n{en}\n")
    return dict(topic="Meeting people",introduced=words),script,"\n".join(cues)

def test_source_and_selection():
    t,lines,srt=fixture()
    plan=s.select(1,"a"*64,t,lines,srt)
    assert plan["format"]=="dialogue"
    assert 20<=plan["duration"]<=45 and plan["llm_tokens"]==plan["tts_chars"]==0
    s.verify_plan(plan,t,lines,srt)
    assert all(x["end_ms"]>x["start_ms"] for x in plan["cards"])
    other=s.select(1,"a"*64,t,lines,srt)
    assert plan==other
    plan["cards"][0]["pinyin"]="invented"
    with pytest.raises(ValueError):s.verify_plan(plan,t,lines,srt)

def test_hidden_and_mismatch():
    t,lines,srt=fixture()
    lines[0]["hidden"]=True
    assert len(s.entries(lines,srt))==3
    lines[1]["spoken"]="错"
    assert len(s.entries(lines,srt))==2

def test_portrait_layout():
    t,lines,srt=fixture()
    plan=s.select(1,"a"*64,t,lines,srt)
    for role in ("intro","outro","speak","practice","prompt"):
        im=s.portrait(plan,role,plan["cards"][0])
        assert im.size==(720,1280)

def test_zero_token_render_imports():
    tree=ast.parse(Path(s.__file__).read_text())
    banned={"gateway","agents","aura","google_voice","requests","urllib","openrouter","groq","production_team","directed"}
    assert not any(isinstance(n,(ast.Import,ast.ImportFrom)) and any(x.name.split(".")[0] in banned for x in n.names) for n in ast.walk(tree))

def test_metadata_and_slot():
    t,lines,srt=fixture()
    plan=s.select(1,"a"*64,t,lines,srt)
    meta=shorts.metadata(dict(n=1,source_video="abcdefghijk",plan=plan))
    assert meta["title"].endswith("HSK 1 (3.0) #Shorts")
    assert "https://youtu.be/abcdefghijk" in meta["description"]
    at=shorts.next_slot(datetime(2027,1,1,23,tzinfo=timezone.utc),None)
    assert at.astimezone(shorts.NY).hour==12
    assert at.astimezone(shorts.NY).day==2

def test_end_to_end_local_renderer(tmp_path):
    import subprocess
    t,lines,srt=fixture()
    plan=s.select(1,"a"*64,t,lines,srt)
    source=tmp_path/"source.mp4"
    # Synthetic deterministic tone is only a unit-test fixture, not a lesson asset.
    subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=size=320x180:rate=25:duration=12",
                    "-f","lavfi","-i","sine=frequency=440:sample_rate=24000:duration=12","-t","12",
                    "-c:v","libx264","-c:a","aac",str(source)],check=True,timeout=25)
    media,qa=s.render(source,plan,t,lines,srt)
    assert 0<len(media)<=s.MAX_MEDIA
    assert qa["frame_alignment"]==qa["audio_alignment"]==qa["decode"]=="pass"
    assert qa["duration"]==plan["duration"]


def test_replacement_explicitly_clears_publish_at():
    # The remote API may preserve the schedule if publishAt is omitted.
    from inspect import getsource
    assert 'privacyStatus="private",publishAt=None' in getsource(shorts.tick)
