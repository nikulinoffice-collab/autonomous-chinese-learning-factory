"""Exercise the installed package including the actual course audio files."""
from array import array
import math
from pathlib import Path
import subprocess

from acl_factory.studio import recorded_voice, timeline, script, RATE

for number in range(1,31):
    speak = recorded_voice(number)
    segments = list(timeline(script(number), speak))
    assert segments[-1][1] == 6000
    assert len([s for s in segments if s[3] == "Your turn"]) == 40
    for start, end, _, label, _, pcm in segments:
        if label == "Your turn":
            assert not pcm
            continue
        assert 0 < len(pcm) <= (end-start)*RATE//5
        samples = array("h", pcm)
        peak = max(abs(min(samples)),abs(max(samples)))
        assert 500 < peak < 32767, (number, label, peak)
    print("Validated",number,flush=True)
    if number == 1:
        snippets = [speak("a", "A panda runs the tea shop. Your tea is ready before you even order!", False),
                    speak("a", "Follow the pitch of each syllable. Start with hello.", False),
                    speak("z", "你好", False), speak("a", "Echo this slowly.", False),
                    speak("z","你好",True), speak("a","Now compare that with thanks.",False),
                    speak("z","谢谢",False)]
        subprocess.run(["ffmpeg","-v","error","-f","s16le","-ar",str(RATE),"-ac","1","-i","-",
                        "-b:a","96k","male-voice.mp3"],
                       input=bytes(RATE).join(snippets),check=True)
