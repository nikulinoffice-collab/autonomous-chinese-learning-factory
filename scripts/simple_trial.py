"""Trial outside the factory: two easy requests instead of a hard one, on four models.

python scripts/simple_trial.py          shows both requests, sends nothing
python scripts/simple_trial.py go OUT   4 models, 3 first lessons each, 2 requests a lesson: 24 at most, no retries.
                                        Ask the owner first. Answers go to the new file OUT.
python scripts/simple_trial.py show OUT

Step 1 is a talk in English only, step 2 its translation. Code does the rest: names, commas, traditional
characters, length, repeats, number of words. Fixed before sending: a lesson is usable if, read by a person,
both talks are natural and at most one line must be written again. The way works if three models of four
write at least two usable lessons of three.
"""
import json,os,re,sys,threading,time
sys.path[:0]=["src","scripts"]
from talk_trial import check,load,repair,starter,used

GROQ="openai/gpt-oss-120b","openai/gpt-oss-20b","qwen/qwen3.8-27b"
GLM="z-ai/glm-5.3:free"
PAIRS=[("Anna","Tom"),("Li Ming","Wang Fang"),("Tom","Li Ming")]
ZH={v:k for k,v in starter.NAMES.items()}

def english(a,b):
    lines=json.dumps([f"{x}: ..." for x in (a,b,a,b)])
    return (f"Write two short chats in natural American English. Chat 1: {a} and {b} meet for the first time and learn each other's names. "
            f"Chat 2: later that day they meet again and ask how the other one is. Each chat has 4 lines: {a}, {b}, {a}, {b}. "
            f'Use very simple everyday sentences of 2 to 7 words. Return JSON only: {{"chat1":{lines},"chat2":{lines}}}')

def chinese(a,b,talks):
    return ("Translate these two chats for people who start to learn Chinese. Write what a Chinese speaker would really say there, "
            f"in the simplest everyday words, at most 6 simplified characters a line. {a} is {ZH[a]}, {b} is {ZH[b]}. "
            f'Keep the 4 lines of each chat. Return JSON only: {{"chat1":["中文","中文","中文","中文"],"chat2":["中文","中文","中文","中文"]}} '
            +json.dumps(talks,ensure_ascii=False))

def body(model,text):
    x={"model":model,"messages":[{"role":"user","content":text}],"max_tokens":3000,"response_format":{"type":"json_object"}}
    if model==GLM: x["reasoning"]={"effort":"low"}; x["provider"]={"max_price":{"prompt":0,"completion":0}}
    else: x["reasoning_effort"]="none" if model.startswith("qwen") else "medium"
    return x

def plain(x):
    """Four lines of each chat without the names of the speakers, or None."""
    try:
        out=[[re.sub(r"^[^:：]{1,12}[:：]\s*","",str(l)).strip() for l in x[k]] for k in ("chat1","chat2")]
        return out if [len(c) for c in out]==[4,4] and all(map(all,out)) else None
    except (KeyError,TypeError): return None

def run(t,model,out,lock):
    key=os.environ["OPENROUTER_API_KEY" if model==GLM else "GROQ_API_KEY"]; path="/api/v1/chat/completions" if model==GLM else "/openai/v1/chat/completions"
    def send(i,step,text):
        t0=time.time()
        try: st,d,h=t.fetch(path,key,body(model,text))
        except Exception as e: st,d,h=0,{"error":type(e).__name__},{}
        h={k.lower():v for k,v in h.items()}
        with lock: open(out,"a").write(json.dumps([model,i,step,st,d,text],ensure_ascii=False)+"\n"); print(model,i,step,st,round(time.time()-t0,1),flush=True)
        left=int(h.get("x-ratelimit-remaining-tokens",8000) or 0); time.sleep(4 if model==GLM else max(0,(3700-left)/130)+1)
        try: return json.loads(re.sub(r"^```(?:json)?|```$","",d["choices"][0]["message"]["content"].strip()).strip()) if st==200 else None
        except (ValueError,KeyError,TypeError,AttributeError,IndexError): return None
    for i,(a,b) in enumerate(PAIRS,1):
        x=send(i,1,english(a,b))
        if plain(x): send(i,2,chinese(a,b,{k:x[k] for k in ("chat1","chat2")}))

def tidy(z):
    z=repair.simplify({"x":z})["x"]
    return re.sub("^([我你很他她])，",r"\1",z)  # nobody pauses after the first pronoun

def show(out):
    got={}
    for l in open(out):
        m,i,step,st,d,_=json.loads(l)
        try: x=json.loads(re.sub(r"^```(?:json)?|```$","",d["choices"][0]["message"]["content"].strip()).strip()) if st==200 else None
        except (ValueError,KeyError,TypeError,AttributeError,IndexError): x=None
        got.setdefault((m,i),{})[step]=plain(x)
    for (m,i),x in sorted(got.items()):
        print(f"\n{m} lesson {i}",PAIRS[i-1])
        if not x.get(1): print("   no English"); continue
        if not x.get(2): print("   no Chinese",x[1]); continue
        A,bad1=check([[tidy(z),e] for z,e in zip(x[2][0],x[1][0])]); B,bad2=check([[tidy(z),e] for z,e in zip(x[2][1],x[1][1])],A)
        print("   code:",bad1,bad2,"words",len(w:=used([*A,*B],{}))," ".join(w))
        for part in (0,1):
            for e,z in zip(x[1][part],x[2][part]): print("     ",tidy(z),"|",e)

if __name__=="__main__":
    if sys.argv[1:2]==["show"]: show(sys.argv[2])
    elif sys.argv[1:2]!=["go"]:
        a,b=PAIRS[0]; print(english(a,b),chinese(a,b,{"chat1":["..."],"chat2":["..."]}),sep="\n\n")
    else:
        out=sys.argv[2]; assert not os.path.exists(out); t=load(); lock=threading.Lock()
        jobs=[threading.Thread(target=run,args=(t,m,out,lock)) for m in (*GROQ,GLM)]
        [j.start() for j in jobs]; [j.join() for j in jobs]
