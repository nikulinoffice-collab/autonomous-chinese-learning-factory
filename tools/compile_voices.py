"""Compile reusable narration for the offline course, outside the 512 MB worker."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort
from misaki import en, zh
from pypinyin import lazy_pinyin, Style
from pypinyin.contrib.tone_convert import to_normal
from acl_factory.studio import script

vocab = json.loads(Path("tokenizer.json").read_text())["model"]["vocab"]
for name, digest in {
    "model.onnx": "8fbea51ea711f2af382e88c833d9e288c6dc82ce5e98421ea61c058ce21a34cb",
    "am_michael.bin": "1d1f21dd8da39c30705cd4c75d039d265e9bc4a2a93ed09bc9e1b1225eb95ba1",
    "zm_yunxi.bin": "7243892fb4e560d47014090ddf010f8b8b790f3c6b029ff82b2ac06aa4e27c8b",
}.items():
    if hashlib.sha256(Path(name).read_bytes()).hexdigest() != digest:
        raise ValueError(name)
opts = ort.SessionOptions()
opts.intra_op_num_threads = 2
opts.inter_op_num_threads = 1
opts.enable_cpu_mem_arena = False
model = ort.InferenceSession("model.onnx", opts, providers=["CPUExecutionProvider"])
voices = {k: np.fromfile(v + ".bin", np.float32).reshape(-1,256)
          for k,v in [("a","am_michael"),("z","zm_yunxi")]}
english = en.G2P(trf=False, british=False)


def mandarin(phrase):
    plain = phrase.pinyin.replace(" ", "")
    parts = lazy_pinyin(phrase.hanzi,style=Style.NORMAL)
    if phrase.hanzi == "谁":
        parts = ["shei"]
    tones = []
    for syllable in parts:
        x, plain = plain[:len(syllable)], plain[len(syllable):]
        assert to_normal(x) == syllable
        tones.append(next((str(i+1) for i,t in enumerate(("āēīōū","áéíóú","ǎěǐǒǔ","àèìòù"))
                           if set(t) & set(x)), "5"))
    assert not plain
    for i in range(len(tones)-1):
        if tones[i] == tones[i+1] == "3":
            tones[i] = "2"
    return "".join(zh.ZHG2P.py2ipa(s+t) for s,t in zip(parts,tones)).replace("̯","") + "."


cache = {}
def clip(language, text, phrase):
    if text in cache:
        return cache[text]
    phonemes = mandarin(phrase) if language == "z" else english(text)[0]
    ids = [vocab[x] for x in phonemes]
    samples = model.run(None, {"input_ids":np.array([[0,*ids,0]],np.int64),
        "style":voices[language][len(ids):len(ids)+1],
        "speed":np.array([.96 if language=="a" else .89],np.float32)})[0].flatten()
    active = np.where(np.abs(samples)>.006)[0]
    if not np.isfinite(samples).all() or len(active)<300:
        raise ValueError(text)
    samples = samples[max(0,active[0]-2160):active[-1]+3840]
    if len(samples) < 4000:
        raise ValueError(text)
    samples[:240] *= np.linspace(0,1,240)
    samples[-480:] *= np.linspace(1,0,480)
    rms = np.sqrt(np.mean(samples**2))
    gain = min(.105/rms, .87/np.max(np.abs(samples)))
    pcm = (samples*gain*32767).astype("<i2").tobytes()
    cache[text] = pcm
    return pcm


out = Path("voicepack")
out.mkdir(exist_ok=True)
for n in range(int(sys.argv[1]), int(sys.argv[2])+1):
    audio = bytearray()
    index = {}
    for _,cue,phrase in script(n):
        for lang,text in (("a",cue),("z",phrase.hanzi)):
            if text in index:
                continue
            pcm = clip(lang,text,phrase)
            index[text] = [len(audio),len(pcm)]
            audio.extend(pcm)
            audio.extend(bytes(4800))
    path = out / f"{n:02}.opus"
    subprocess.run(["ffmpeg","-v","error","-y","-f","s16le","-ar","24000","-ac","1","-i","-",
                    "-c:a","libopus","-b:a","64k",str(path)],input=bytes(audio),check=True)
    path.with_suffix(".json").write_text(json.dumps({"clips":index,
        "sha256":hashlib.sha256(path.read_bytes()).hexdigest()},ensure_ascii=False))
    print("compiled",n,len(index),flush=True)
