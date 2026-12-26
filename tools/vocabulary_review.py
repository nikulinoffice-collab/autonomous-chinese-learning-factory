"""Generate a private, standalone HSK reading workbook from the frozen course."""
import argparse
import html
import re
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

from acl_factory import course_map, hsk, lesson_audit, readings


def schedule():
    rows = lesson_audit.catalogue()
    if not lesson_audit.catalogue_report()["approved"]:
        raise ValueError("unapproved catalogue")
    taught = {w for row in rows for field in ("words", "new") for w in row.get(field, {})}
    need = {w: level for w, level in hsk.table().items() if 1 <= level <= 6 and w not in taught}
    token, partial, by_level = {}, set(), defaultdict(list)
    for row in rows:
        n = row["number"]
        by_level[course_map.weeks()[(n-1)//7]["level"]].append(n)
        for _, z, en in lesson_audit._pairs(row):
            partial.update(hsk.occurrences(z))
            for clause in re.findall("[一-鿿]+", z):
                for w in readings.cut(clause):
                    token.setdefault(w, (n, z, en))
    cards = []
    for level, lessons in by_level.items():
        # One optional card at most per lesson, all repeats inside this level.
        words = sorted((w for w in need if need[w] == level),
                       key=lambda w: (w in token, w in partial, w))
        slots = lessons[:-14]
        if len(words) > len(slots):
            raise ValueError("not enough review slots")
        for i, w in enumerate(words):
            n = slots[i*len(slots)//len(words)]
            status = "context" if w in token else "substring" if w in partial else "absent"
            variant = w[:-1] if w.endswith("儿") and (w[:-1] in taught or w[:-1] in token) else ""
            cards.append((level, w, status, [n,n+1,n+7,n+14], token.get(w), variant))
    return cards


def workbook(cards):
    page = ['''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mandarin Minutes · Extra practice</title>
<style>
body{background:#fff6e5;color:#18294a;max-width:760px;margin:2em auto;padding:0 16px;font:17px/1.5 system-ui}
h1{line-height:1.15}a,summary,b{color:#006d64}nav,section{background:white;border-radius:20px;padding:16px;margin:12px 0}
summary{cursor:pointer}select,input{font:inherit;padding:5px;border:1px solid #006d64;border-radius:8px;max-width:95px}
strong{font-size:2rem;color:#18294a;margin-right:14px}small{color:#476171}
@media print{details>*{display:block}section{break-inside:avoid}nav{display:none}}
</style><b>MANDARIN MINUTES &nbsp; / &nbsp; HSK 1–6</b>
<h1>Extra word practice</h1>
<p>Choose a lesson. Read each word aloud, recall a meaning, then check it.
Review again after 1, 7 and 14 lessons. These are optional study prompts.
Dictionary links open an external site. Examples translate the entire sentence;
word boundaries were estimated automatically.</p>
<nav>HSK <select id="level"><option value="">All</option>''' +
            ''.join(f'<option>{i}</option>' for i in range(1,7)) +
            '''</select> Lesson <input id="lesson" type="number" min="1" max="1750" placeholder="All">
<p id="total"></p></nav>''']
    for level, w, status, days, context, variant in cards:
        word = html.escape(w)
        text = f'<section data-l="{level}" data-days="{",".join(map(str,days))}"><small>HSK {level} · Lessons {" · ".join(map(str,days))}</small>'
        text += f'<details><summary><strong lang="zh">{word}</strong> Check word</summary>'
        if context:
            n, zh, en = context
            text += f'<p>Course example · {n}<br><span lang="zh">{html.escape(zh)}</span><br>{html.escape(en)}</p>'
        if variant:
            text += f'<p>Compare with <span lang="zh">{html.escape(variant)}</span>. Check usage before substituting.</p>'
        text += f'<a href="https://www.mdbg.net/chinese/dictionary?page=worddict&amp;wdqb={quote(w)}" target="_blank" rel="noreferrer">Look up pronunciation and meaning ↗</a></details></section>'
        page.append(text)
    page.append('''<script>
const level=document.querySelector('#level'),lesson=document.querySelector('#lesson');
function filter(){
 let n=0;
 for(const item of document.querySelectorAll('section')){
   item.hidden=!!((level.value&&item.dataset.l!==level.value)||(lesson.value&&!item.dataset.days.split(',').includes(lesson.value)));
   if(!item.hidden)n++;
 }
 document.querySelector('#total').textContent=n?n+' word(s)':'No extra words for this selection.';
}
level.onchange=lesson.oninput=filter;filter();
</script></html>''')
    return '\n'.join(page)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    target = parser.parse_args().output
    cards = schedule()
    with target.open("x", encoding="utf8") as file:
        file.write(workbook(cards))
