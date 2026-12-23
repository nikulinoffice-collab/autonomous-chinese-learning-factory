"""Verdict on the answers of talk_trial.py. The rules were fixed before the requests were sent.

good      both talks pass every check of the factory and have at most starter.MOST new words
one line  the same after one line is written again
bad       everything else, a missing talk too. Whether a talk sounds natural is judged by reading.
"""
import json,sys
from talk_trial import api,check,draft,repair,rows_of,starter,used

def judge(first,second):
    if not first or not second: return "bad",["a talk is missing"],[]
    first,second=repair.simplify(first),repair.simplify(second)  # as the factory does
    A,bad1=check(rows_of(first)); B,bad2=check(rows_of(second),A)
    own=draft.listed_words(first.get("words"),api)|draft.listed_words(second.get("words"),api)
    P=[*A,*B]; bad={**bad1,**{str(int(k)+4) if k.isdigit() else "second "+k:v for k,v in bad2.items()}}
    words=used(P,own)
    if not bad and len(words)<=starter.MOST: return "good",[],words
    if all(k.isdigit() for k in bad) and len(bad)<2:
        for i in ([int(k)-1 for k in bad] or range(8)):
            if len(used([p for j,p in enumerate(P) if j!=i],own))<=starter.MOST: return "one line",[bad or f"line {i+1} has a word too many"],words
    return "bad",[bad or "too many words"],words

if __name__=="__main__":
    talks={}
    for l in open(sys.argv[1]):
        i,part,st,d,h,_=json.loads(l)
        try: talks.setdefault(i,{})[part]=json.loads(d["choices"][0]["message"]["content"]) if st==200 else None
        except (ValueError,KeyError): talks[i][part]=None
    total={}
    for i,x in sorted(talks.items()):
        v,why,w=judge(x.get(1),x.get(2)); total[v]=total.get(v,0)+1
        print(f"\n{i} {v.upper()} {why} words {len(w)}: {' '.join(w)} | {(x.get(1) or {}).get('title')}")
        for part in (1,2):
            for e,r in zip((x.get(part) or {}).get("english",[]),rows_of(x.get(part) or {})): print("   ",e,"|",*(r or ["-"]))
    print("\n",total)
