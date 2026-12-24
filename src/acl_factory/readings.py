"""How the factory reads Chinese, and how it notices that it is not sure.

1. A sentence is cut into the words of the course first. The big dictionary only gets the
   rest. Taking the longest dictionary word instead found hào xué, fond of learning, in
   hǎo xué sheng, a good student.
2. Rules read the few characters whose sound depends on their neighbours.
3. doubts() names every character where a dictionary disagrees (pypinyin or CC-CEDICT, see
   second) or where a character on its own has several common readings.
4. unclear() drops the doubts about words the learner knows: they are read as they were taught.
   A line with any other doubt is written in another way. No model is asked: in a trial the best
   one chose 5 of 8 readings correctly and repeated the usual mistakes of the dictionary.
"""

import json
import re
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

FALLING = set("àèìòùǜ")
PLAIN = str.maketrans("āēīōūǖáéíóúǘǎěǐǒǔǚàèìòùǜ", "aeiouü" * 4)
VERBS = "说走跑做写学唱吃睡长来过玩画讲读开打起穿听看考住卖游骑飞洗笑哭贵快慢好大小高多少早晚热冷忙累远近难"
NEXT = "去来走学工上下吃喝买做写看说回起睡练等找打带给想多早快把先问帮坐开休准复"
# (pattern, sound): the last matched character gets the sound.
ALONE = [
    (re.compile(pattern), sound)
    for pattern, sound in (
        # Length is cháng, growth and looks are zhǎng.
        ("长(?![大高胖得出满辈成]|什么|这么|那么|这样|那样)", "cháng"),
        ("长(?=[大高胖得出满辈成]|什么|这么|那么|这样|那样)", "zhǎng"),
        # Have to: a person, then 得, then a verb.
        ("(?<=[我你您他她它们谁都也就还])得(?![到了分出病第奖]|$)", "děi"),
        (f"(?<![{VERBS}])得(?=[{NEXT}])", "děi"),
        # How well it is done.
        (f"(?<=[{VERBS}])得(?=.)", "de"),
        ("(?<![请宗佛指])教(?![室师育授材练堂导]|学(?!生)|科书)", "jiāo"),
        ("教(?=[室师育授材练堂导徒会]|学(?!生)|科书)", "jiào"),
        ("[两几这那哪每三四五六七八九十]只(?![是有要能会想好])", "zhī"),
    )
]
ALWAYS = [
    (re.compile(pattern), sound)
    for pattern, sound in (
        ("[觉记值懂认舍省晓显]得", "de"),
        # An adverb: a doubled word or a manner word before 地.
        (r"(.)\1地(?!方|铁|图|上|下|点|址|球|区)", "de"),
        ("(?:高兴|开心|认真|安静|努力|仔细|小心|快乐|轻松|大声|小声|生气|着急|热情)地", "de"),
        ("[去吃来学喝见听说买做用住写读坐玩看](?:过)(?![去来年程头节桥河]|生日|马路|周末)", "guo"),
        ("(?<![士卿])大(?=夫(?!人))", "dài"),
        ("(?<![士卿])大夫(?!人)", "fu"),
    )
]
# 一 keeps its first tone in ordinals, dates, long numbers and a few fixed words.
# After 周 or 期 it is Monday, unless it starts a word of its own: once a week, together.
MONDAY = re.compile("(?<=[周期])一(?!次|直|定|共|样|遍|些|起(?![床来])|下(?![午班课雨雪]))(?<![这下上每]周一(?=起来))")
COUNTED = re.compile(
    "(?<=[第十拜百千零〇统唯万专单])一(?![些样定])|一(?=[月号日二三四五六七八九十])"
)


# Readings that dictionary words show only as a light syllable, or not at all.
# After a verb 过 means "ever": 吃过午饭, not 过午. These words keep their own guò, 吃过期的面.
PASSED = frozenset(
    "过期 过敏 过分 过份 过时 过夜 过冬 过节 过年 过量 过度 过多 过热 过错 过道 过滤 过渡 过瘾 过关 过世 过奖 过头 过程 过去 过来".split()
)
EVER = re.compile("[去吃来学喝见听说买做用住写读坐玩看]过(?![去来])")
EXTRA = {"得": ("de", "děi"), "地": ("de",), "教": ("jiāo",), "过": ("guo",), "着": ("zhe",), "了": ("le",)}
SPLIT = frozenset("得地着过了的吗呢吧教只还长")  # they stand alone more often than inside a listed word
FULL = set("āēīōūǖáéíóúǘǎěǐǒǔǚàèìòùǜ")
# Both cuts are made of course words. Here the dictionary word is the usual one.
KEEP = frozenset(("爱好", "少年", "年少", "茶几", "看家"))
NEVER = frozenset(("得很", "地学", "把手", "一场", "受过", "了事"))  # 我得很早去, 认真地学, 把手给我, 一场比赛, 受过教育, 出了事


@lru_cache(1)
def listed():
    from pypinyin.phrases_dict import phrases_dict

    return phrases_dict


@lru_cache(1)
def course():
    from .starter import GLOSS

    return frozenset(GLOSS)


@lru_cache(1)
def second():
    """What other dictionaries say. Built by tools/build_second.py, see second.LICENSE.txt."""
    data = json.loads(Path(__file__).with_name("second.json").read_text("utf8"))
    other = {z: tuple(tuple(x.split()) for x in rows) for z, rows in data["other"].items()}
    return {"fixed": data["fixed"], "other": other, "guard": frozenset(data["guard"])}


@lru_cache(1)
def official():
    """The HSK syllabus: readings, verbs, adjectives. Built by tools/build_official.py, see official.LICENSE.txt."""
    data = json.loads(Path(__file__).with_name("official.json").read_text("utf8"))
    from .hsk import table

    return data | {k: frozenset(data[k].split()) for k in ("verbs", "adjectives", "adverbs", "measures")} | {"taught": table(), "others": frozenset(data["others"].split())}


@lru_cache(8192)
def word(z):
    """The reading of one word, with its light syllables."""
    from pypinyin import Style, lazy_pinyin

    from .agents import lighten

    out = lighten(z, lazy_pinyin(z, style=Style.TONE))
    # Two other dictionaries agree against this one: zhào piàn, dù zi.
    for i, sound in second()["fixed"].get(z, {}).items():
        out[int(i)] = sound
    # The syllabus has the last word: qī zi, not qī zǐ.
    if z in official()["reads"]:
        out = official()["reads"][z].split()
    return tuple(out)


def apart(a, b):
    """Two readings that a listener would call different. A light syllable is not one."""
    return a != b and bool(set(a) & FULL) and bool(set(b) & FULL) and {a, b} != {"shuí", "shéi"}


def splits(z):
    """The course words that make up a dictionary word, or None."""
    if not z:
        return ()
    for k in range(min(4, len(z)), 0, -1):
        if z[:k] in course():
            rest = splits(z[k:])
            if rest is not None:
                return (z[:k], *rest)
    return None


@lru_cache(8192)
def lexical(z):
    """True when the dictionary may join these characters."""
    if z in course() or z in KEEP or z in second()["guard"]:
        return True
    from .agents import neutral

    if len(z) < 2 or z in NEVER or not (
        z in listed() or z in neutral() or z in second()["fixed"] or z in official()["taught"]
    ):
        return False
    if len(z) == 2 and z[1] == "了" and z not in ("不了", "得了", "为了", "除了"):
        return False  # 自私了 is not 自 + 私了
    parts = splits(z)
    # 都会 is all can, not a metropolis: the course taught 都 and 会.
    return parts is None or not any(
        apart(a, b) for a, b in zip(word(z), [s for w in parts for s in word(w)], strict=True)
    )


def cut(z):
    """Words of the sentence: fewest unknown characters, then fewest words."""
    best = [((0, 0, 0), ())]
    for end in range(1, len(z) + 1):
        options = []
        for start in range(max(0, end - 5), end):
            w, (cost, words) = z[start:end], best[start]
            if lexical(w):
                extra = (0, 1, int(w not in course()))
            elif len(w) == 1:
                extra = (int(w not in SPLIT), 1, 1)
            else:
                continue
            options.append((tuple(map(sum, zip(cost, extra))), (*words, w)))
        best.append(min(options, key=lambda x: x[0]))
    return best[-1][1]


@lru_cache(1)
def table():
    """Common readings of every character, counted in the dictionary words."""
    count = defaultdict(Counter)
    for z, rows in listed().items():
        if len(z) == len(rows):
            for ch, row in zip(z, rows):
                if set(row[0]) & FULL:
                    count[ch][row[0]] += 1
    return count


@lru_cache(4096)
def choices(ch):
    seen = table().get(ch, Counter())
    often = [r for r, k in seen.items() if k >= max(3, 0.08 * sum(seen.values()))]
    return tuple(sorted({*often, *EXTRA.get(ch, ())}))


def read(z):
    return adjust(z, [s for w in cut(z) for s in word(w)])


@lru_cache(4096)
def doubts(z):
    """[(position, possible readings)] where a second opinion is needed."""
    ours, found, at = read(z), {}, 0
    inside = []
    for w in cut(z):
        inside.append((at, at + len(w)))
        if len(w) == 1 and w not in course() and w not in "一不" and len({*choices(w), ours[at]}) > 1:
            found[at] = set(choices(w))
        elif len(w) > 1:
            if w not in course() and w not in KEEP:
                # The word may have swallowed one the learner knows: 都 in 国都, 了 in 明了.
                for a in range(len(w)):
                    for b in range(a + 1, len(w) + 1):
                        if w[a:b] in course() and w[a:b] != w:
                            for k, own in enumerate(word(w[a:b]), at + a):
                                if z[k] not in "一不" and apart(own, ours[k]):
                                    found.setdefault(k, set()).add(own)
                if w[-1] == "了" and ours[at + len(w) - 1] == "liǎo" and w[-2] not in "不得":
                    found.setdefault(at + len(w) - 1, set()).add("le")
            # A rule changed a dictionary word.
            for k, usual in enumerate(word(w)):
                if w[k] not in "一不" and usual != ours[at + k] and (
                    w[k] in EXTRA or usual.translate(PLAIN) != ours[at + k]
                ):
                    found.setdefault(at + k, set()).add(usual)
        at += len(w)
    # He eats expired noodles, or he has eaten: 吃 + 过期, 吃过 + 期.
    for m in EVER.finditer(z):
        found.setdefault(m.end() - 1, set()).update(("guo", "guò"))
    for start in range(len(z)):
        for end in range(start + 2, min(len(z), start + 5) + 1):
            w = z[start:end]
            rows = list(second()["other"].get(w, ()))
            if any(a <= start and end <= b for a, b in inside):
                if any(z[a:b] in course() and a <= start and end <= b for a, b in inside):
                    continue
            elif w in listed():
                rows.append(word(w))
            for row in rows:
                for k, other in enumerate(row):
                    mine = ours[start + k]
                    # guān xi against jì: a light syllable, but another sound.
                    if w[k] not in "一不" and (apart(other, mine) or other.translate(PLAIN) != mine.translate(PLAIN)):
                        found.setdefault(start + k, set()).add(other)
    return tuple((i, tuple(sorted({*r, ours[i]}))) for i, r in sorted(found.items()))


PERSON = "(?:[我你您他她它谁]们?|大家)"
MODAL = frozenset("会 能 要 想 可以 可能 应该 应 需要 希望 必须 愿意 肯 敢 该".split())
MOVING = frozenset("走 飞 跑 穿 跳 转 渡 越 跨 流 绕 游 爬 度 吹 漫 逃".split())
DEGREE = re.compile("[不很太更最]|非常|十分|特别|这么|那么|这样|那样|越来|像")
COUNT = frozenset("两 几 这 那 哪 多少 好几 十几 几十 另一 同一".split())
ACTS = frozenset("有 没 没有 不 在 是 要 会 能 想 可以 得 这么 那么 把 跟 和 给 对 向 从 往 叫 让".split())
# The own sound of these says nothing: only the words around them do.
TWOFOLD = frozenset("得过着地了还只种为")
DIGIT = set("一二三四五六七八九十百千万")


def kind(z):
    """What the syllabus says about a word: v for a verb, a for an adjective, or both."""
    official_ = official()
    said = ("v" if z in official_["verbs"] else "") + ("a" if z in official_["adjectives"] else "")
    if said or not z:
        return said
    # 下雨 stands there without a kind, 走路 may not stand there at all.
    listed_ = official_["taught"].get(z)
    if listed_ == 0:
        return ""  # 上海 is a place
    return "v" if z[-1] in VERBS and listed_ is None or z[1:] and z[0] in official_["verbs"] and z not in official_["others"] else ""


def settle(z, words):
    """Readings that the words next to a character decide: {position: sound}. Silent when they do not.

    The rules above look at single characters. These know the words and what kind they are:
    工作得很好 is how well, 我得工作 is must, 得了第一名 is to get."""
    out, at, adverbs = {}, 0, official()["adverbs"]
    for k, w in enumerate(words):
        before, after = words[k - 1] if k else "", words[k + 1] if k + 1 < len(words) else ""
        said, rest, was, will = z[:at], z[at + len(w) :], kind(before), kind(after)
        doing = before not in MODAL and bool(was)
        person = re.fullmatch(PERSON, before)
        counted = bool(before) and (set(before) <= DIGIT or before in COUNT or before[-1] in "多各某每")
        acts = bool(will) or after in adverbs or after in ACTS
        sound = None
        if w == "得":
            if re.match("[了到分]", rest) and after != "到处" and doing:
                sound = None  # 看得到, 没有得到: to see, or to get
            elif doing and after and before not in ("有", "没有", "是"):
                sound = "de"
            elif re.match("[了到第过奖病分出]|(?!十分)[一二三四五六七八九十百]+[个名等分]", rest):
                sound = "dé"
            elif after and before and not person and (DEGREE.match(rest) or rest == "多"):
                sound = "de"
            elif acts and not doing and not re.search("[不很用]$", before):
                sound = "děi"
        elif w == "过":
            if before in ("", "不", "没", "没有", "在", "快", "要", "会", "能") or re.match("得|马路|生日|周末|[年节桥河冬夜关]", rest):
                sound = "guò"
            elif before in MOVING:
                # 走过这条街 is to walk past, 没走过 is never walked.
                sound = "guo" if re.search("(?:没有?|从来|曾经?)" + before + "$", said) else None
            elif doing and "v" in was:
                sound = "guo"
            elif not was and before in official()["taught"]:
                sound = "guò"
        elif w == "着":
            sound = "zháo" if before in ("得", "不") else "zhe" if doing and before not in ("找", "睡", "点", "猜", "见") else None
        elif w == "地":
            manner = "a" in was or before in adverbs or re.search(r"(.)\1$|一(.)一\2$|[大小高低]声$", said)
            if before and after and manner and (acts or after in "把向对跟给往从"):
                sound = "de"
            elif not before or before in ("的", "这", "那", "在", "扫", "拖", "种", "块"):
                sound = "dì"
        elif w == "了":
            sound = {"不": "liǎo" if k > 1 else None, "得": "le" if out.get(at - 1) == "dé" else None}.get(before, "le")
        elif w == "还":
            if re.match(f"给{PERSON}[吧吗了]*$|{PERSON}?的?[书钱车笔款债]|了", rest):
                sound = "huán"
            elif acts and after != "给":
                sound = "hái"
        elif w == "只":
            if after or counted:
                sound = "zhī" if counted and not re.match("[是有要能会想好为在]|不是", rest) else "zhǐ"
        elif w[0] == "种" and (counted or len(w) == 1 and after):
            # 种花 is to grow flowers, 这种花 is this kind of flower.
            sound = "zhǒng" if counted else "zhòng" if before != "是" else None
        elif w == "还给":
            helped = any("v" in kind(x) for x in words[k + 1 :])
            sound = "hái" if helped else "huán"
        elif w == "心得" and re.search("[开伤担小热耐粗细]$", said):
            out[at + 1] = "de"
        elif w == "为":
            if rest.startswith("的是"):  # 他努力工作, 为的是孩子
                sound = "wèi"
            elif re.search("以[^为]+$|(?<![工合写动])[称视选分变定改译化作成认列评聘]$", said) or "所" in words[k:]:
                sound = "wéi"
            elif after:
                sound = "wèi" if re.match(PERSON, rest) or any("v" in kind(x) for x in words[k + 1 :]) else "wéi"
        elif w == "长":
            if re.match("[大高胖得成满出]", rest):
                sound = "zhǎng"
            elif DEGREE.search(before) or before in ("多", "真", "好", "比较", "又"):
                sound = "cháng"
        if sound:
            out[at] = sound
        at += len(w)
    return out


UNCLEAR = "UNCLEAR_PRONUNCIATION %s can be read in two ways, use other words"


def vouched(z):
    """A word of the syllabus that is read as printed there. 还 has two readings there, the lesson then teaches ours."""
    return z in official()["taught"] and (len(z) > 1 or word(z)[0] in official()["sounds"].get(z, word(z)))


def unclear(z, known=(), new=()):
    """The characters whose reading nobody can vouch for, as one string.

    说中文 is 说 and 中文. The dictionary word 说中 inside it is no reason to doubt.
    new: words this very lesson explains. Their card shows one reading, so a line cannot use the other one."""
    if vouched(z):
        return ""
    words = cut(z)
    ours, at, settled = read(z), 0, settle(z, words)
    sure = set(settled)
    for w in words:
        same = {at + k for k, own in enumerate(read(w)) if own == ours[at + k]}
        if w in new:
            sure = sure - set(range(at, at + len(w))) | same
        elif (w in course() or w in known) and w not in TWOFOLD:
            sure |= same
        at += len(w)
    return "".join(z[i] for i, _ in doubts(z) if i not in sure)


def one(z, i, following):
    # Look, have a look: V一V. In 一个一个 the second 一 is a number again.
    if 0 < i < len(z) - 1 and z[i - 1] == z[i + 1] and z[max(0, i - 2)] != "一":
        return "yi"
    if MONDAY.match(z, i) or COUNTED.match(z, i) or not following:
        return "yī"
    # A light 个 is still a falling tone for the syllable before it.
    falling = z[i + 1] == "个" or set(following) & FALLING
    return "yí" if falling else "yì"


def adjust(z, syllables):
    # begins: words with a guò of their own, also after a verb.
    out, free, begins, at = list(syllables), set(), set(), 0
    for w in cut(z):
        if len(w) == 1:
            free.add(at)
        elif w in PASSED:
            begins.add(at)
        at += len(w)
    for rules, anywhere in ((ALONE, False), (ALWAYS, True)):
        for pattern, sound in rules:
            for m in pattern.finditer(z):
                i = m.end() - 1
                # 过期 is a word of its own, also after 用.
                if (anywhere or i in free) and not (z[i] == "过" and i in begins):
                    out[m.end() - 1] = sound
    for i, sound in settle(z, cut(z)).items():
        out[i] = sound
    for i, ch in enumerate(z):
        if ch == "一":
            out[i] = one(z, i, out[i + 1] if i + 1 < len(z) else "")
        elif ch == "谁":
            out[i] = "shéi"  # Textbooks teach shéi, the dictionary lists shuí first.
    # The screen shows the spoken tone of 不 as it does for 一: bú shì, bù hǎo.
    for i, ch in enumerate(z[:-1]):
        if ch == "不" and out[i] == "bù" and set(out[i + 1]) & FALLING:
            out[i] = "bú"
    return out
