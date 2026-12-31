"""How the factory reads Chinese, and how it notices that it is not sure.

1. A sentence is cut into the words of the course first. The big dictionary only gets the
   rest. Taking the longest dictionary word instead found hào xué, fond of learning, in
   hǎo xué sheng, a good student.
2. Rules read the few characters whose sound depends on their neighbours.
3. doubts() names every character where a dictionary disagrees (pypinyin or CC-CEDICT, see
   second) or where a character on its own has several common readings.
4. unclear() drops the doubts about words the learner knows: they are read as they were taught.
   A character that the syllabus lists with two sounds is no such word: its neighbours decide, see BESIDE.
   A line with any other doubt is written in another way. No model is asked: in a trial the best
   one chose 5 of 8 readings correctly and repeated the usual mistakes of the dictionary.
"""

import json
import re
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

from .repair import CURL
from .tones import CURLED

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
        # In this course 倒车 is to back up a car, not to change trains.
        ("倒(?=车)", "dào"),
    )
]
# These rules intentionally run after lexical settling.  A dictionary entry
# such as 明教 or 还回来 can otherwise overwrite the contextual reading.
CONTEXT = [
    (re.compile(pattern), sound)
    for pattern, sound in (
        ("(?<=[一二三四五六七八九十几那这])行(?=[字小脚])", "háng"),
        ("(?<![这那哪一二两几])种(?=(?:了|菜|树|地|花|粮|米|玉米|西红柿|蔬菜))", "zhòng"),
        ("(?<!公)教(?=(?:他|她|汤姆|你|我|孩子|大家|人))", "jiāo"),
        ("还(?=(?:回来|回去|钱|书|债|贷款|清))", "huán"),
        ("(?<=^不)了(?![解了])", "le"),  # 不了，我还很忙 refuses politely, 来不了 is another word
        # As the HSK syllabus and the printed book write them, one way in every lesson.
        ("(?<=学)生(?!词|字)", "shēng"),
        ("(?<=那)里", "lǐ"),
        ("(?<=那)边", "biān"),
        ("(?<=小朋)友", "yǒu"),
        ("(?<=回)来", "lái"),
        ("(?<=几)个", "gè"),
        ("(?<=[这那哪])个", "ge"),
        ("是(?=什么)", "shì"),
        ("(?<=那)是(?!$)", "shì"),  # 那是谁的杯子. Alone 那是 means "of course" and stays light.
        ("(?<=[这那])不(?!$)", "bù"),  # 这不公平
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
# 我得很早去, 认真地学, 把手给我, 一场比赛, 受过教育, 出了事, 吸着果汁, 聊天哪个好, 很好奇想点, 还没过, 归省管
NEVER = frozenset(("得很", "地学", "把手", "一场", "受过", "了事", "吸着", "天哪", "奇想", "没过", "归省"))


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
        if len(w) == 1 and w not in course() and w not in "一不" and (w in twice() or len({*choices(w), ours[at]}) > 1):
            found[at] = {*choices(w), *official()["sounds"].get(w, ())}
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
    # A contextual override is deterministic, so it must not be sent back to
    # the writer as an unresolved pronunciation choice.
    for pattern, _ in CONTEXT:
        for match in pattern.finditer(z):
            found.pop(match.start(), None)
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
# Characters that the syllabus itself lists with two full sounds, and the neighbours that show which one is meant.
# @ is the character, {a} a person, {n} a number. A sound without a rule is the usual one, the other one shows itself.
# Where no rule fits and nothing is usual, or where both fit, unclear() asks for another line.
WHOM, HOWMANY = "(?:[我你您他她它谁]们?|大家|人家|别人)", "(?:[一两二三四五六七八九十百半几多]+)"
LIQUID = "(?:热|冷|开|凉)?(?:水|茶|酒|咖啡|牛奶|果汁|汤|油|垃圾)"
BESIDE = {
    "倒": {"dǎo": "[摔跌晕病打推吹撞滑累绊砍刮拉踢醉击压]@|@(?=了?下|闭|塌|在[地床雪血])|[人树车子机牌墙]都?@(?=了?$)",
          "dào": "@(?=[进掉出是也没觉很挺更]|不如|在(?:杯|碗|盘|锅|瓶)|[了过好满]*{n}?(?:点儿?|些|[杯碗壶瓶])?{l})|把.*{l}@"},
    "背": {"bēi": "[帮替]{a}@(?=$|吧|一下)|@(?=[着了起上]*(?:{n}个|{a}的|大|小|新|红)*(?:书?包|背包|行李|孩子|东西|吉他|相机|电脑))",
          "bèi": "[的后手]@|@(?=[疼痛上后面熟]|[下出]来|很|有点|[了过完会好]*(?:{n}[个篇首句遍])?(?:单词|生词|词|课文|书(?!包)|诗|歌词|句子|台词))"},
    "数": {"shǔ": "数一@|@(?=一数|[了着到过清]|[不得]清|一下|钱|羊|星星)|(?:会|想|来|再|别|在|[帮给]{a})@(?!学|字)",
          "shù": "[的个这那总次双单整]@(?![了着到过清一])|@(?=[千百万十]|[年月日天周]|小时|分钟|[名艘次家位]|[很太是最])"},
    "量": {"liáng": "量一@|@(?=一量|一下|[了过好出着]|不出|体温|血压|身高|尺寸|体重)|[帮给]{a}@",
          "liàng": "[的大小销产用药雨气流数质重音电水饭酒力热定]@(?![了过好一])|@(?=[很太大小多少最是])"},
    "干": {"gàn": "@(?=什么|啥|吗|嘛|活|完|过|得|掉|不|起[来活]|家务|工作|重活|一会儿?|一下|{n}[天年])|(?:{a}|[想能敢去来在别所])@|[会要]@(?!了$)",
          "gān": "[很太真最更擦吹烤口晒晾喝]@|是@(?=的)|[服发巾子手脸地裤衫鞋袜被单嘴花土漆汗](?:都|也|已经|快|还没|没|全|不|很)*@(?=了?[吗呢吧]?$)|@(?=净|燥|衣服|毛巾|果|手)"},
    "重": {"zhòng": "(?:[不很太真最更多好]|有点儿?|比较|这么|那么|越来越)@|有{n}(?:公?斤)?@|@(?=$|[吗呢吧啊了的得]|不重|[活病伤物担点箱包]|东西|一点|{n}(?:公?斤|吨|克|倍)|多少)",
          "chóng": "@(?=[做写说看来放读听唱画拍算试录建排装选考练打])"},
    "空": {"kòng": "(?:有|没有?|抽)@(?=$|[吗呢吧了啊就再来去时陪]|的时候|一起)|@(?=位|白|格|闲|地)",
          "kōng": "[是很太全半]@(?!位|白|格|闲|地)|@(?=[着手杯瓶房箱盒车碗袋桌椅篮罐盘屋教]|的(?!时候))"},
    "转": {"zhuàn": "@(?=.{{0,3}}圈|来转|悠|个不停)|转来@|[绕围]着?.{{1,4}}@", "zhuǎn": "[左右前后]@|@(?=[给到向过回身弯钱账学业告让换成])"},
    "待": {"dāi": "@(?=[了着在]|一?会儿?|{n}[天年周]|{n}个|[不得]住|下去|多久)", "dài": "@(?={a}|客)"},
    "落": {"là": "把(?!.*(?:目光|视线)).+@(?=在|了)|@(?=了{n}|下了)", "luò": "[叶花雪雨阳日掉]子?(?:都|也|已经|在|慢慢)*@|@(?=[山叶]|在(?:地|水|草)|下(?!了))"},
    "调": {"tiáo": "@(?=[大小高低好匀快慢亮暗冷热]|一下|一调|音|整|味)", "diào": "被@|@(?=[走来去动]|到.*(?:公司|部门|学校|工作))"},
    "划": {"huá": "@(?=着?船|桨|破|伤|[了着]?{n}?根?火柴|水|拳|算|得来|不来)", "huà": "@(?=[分定掉去]|重点|[了着]?{n}?条?线)"},
    "系": {"jì": "@(?=[好上紧着住]*(?:安全|保险|鞋|皮|裤|领)?(?:带|围巾|扣)|[好上紧着住在])", "xì": "[文史学语理化物生个这哪外法机律]@|@(?=里|主任|的)"},
    "散": {"sàn": "散?@(?=散?步|[了开去]|会儿?)|不@", "sǎn": "[很太松]@|@(?=[装文座架])"},
    "炸": {"zhá": "@(?=[了着好]*(?:{n}[份点些盘个])?(?:鸡|鱼|虾|薯|油条|土豆|肉|香肠|豆腐|排骨|猪|馒头|酱|糕|丸|春卷|洋葱|茄))|油@",
          "zhà": "[爆轰气]@|@(?=[毁掉死伤弹药开]|了$)"},
    "露": {"lòu": "@(?=馅|马脚|{n}手|面)", "lù": "@(?=[出营天台水珠])"},
    "撒": {"sā": "@(?=[谎娇手尿网腿野])", "sǎ": "@(?=[了点些上]*(?:盐|糖|种子|粉|水|胡椒|花))"},
    "吐": {"tù": "[想要呕]@|@(?=了$|血|奶)", "tǔ": "@(?=[气痰舌丝字口]|出(?!来))"},
    "扇": {"shàn": "(?:{n}|[这那哪每])@", "shān": "@(?=扇子|风|[了着])"},
    "尽": {"jǐn": "@(?=[快早量管先速]|可能)", "jìn": ""},
    "当": {"dàng": "把.+@|@(?=[作成真])", "dāng": ""},
    "处": {"chǔ": "@(?=[在于得])", "chù": ""},
    "冲": {"chòng": "@(?={a}|着)", "chōng": ""},
    "结": {"jiē": "@(?=[出满了着]*(?:很多|不少|{n}个?)?(?:果|穗|苹果|实|子|籽|瓜|葡萄))", "jié": ""},
    "折": {"shé": "[腿枝断]@", "zhé": ""},
    "挑": {"tiǎo": "@(?=[战起动拨明])", "tiāo": ""},
    "卷": {"juàn": "第.@|[试答万]@|@(?=子)", "juǎn": ""},
    "率": {"shuài": "@(?=[领先团队])", "lǜ": ""},
    "涨": {"zhàng": "[脸头]@|@(?=红)", "zhǎng": ""},
    "传": {"zhuàn": "[自外]@", "chuán": ""},
    "圈": {"juàn": "[猪羊牛]@", "quān": ""},
    "中": {"zhòng": "[猜打射击选抽考命]@(?=$|了)|@(?=大?奖|毒|暑|枪|计|彩票|了(?:大|头|一|彩))", "zhōng": ""},
    "行": {"háng": "(?:第.|[两二三四五六七八九十几每]|[有写]一)@(?![人李吗])", "xíng": ""},
    "看": {"kān": "[帮替]{a}照?@(?=着?(?:一下)?(?:孩子|行李|家|门|店|狗|猫|东西|包))", "kàn": ""},
    "好": {"hǎo": ""},
    "卡": {"kǎ": ""},
}


@lru_cache(1)
def twice():
    """Characters that the syllabus lists with two sounds a listener would call different."""
    return frozenset(z for z, rows in official()["sounds"].items() if any(apart(a, b) for a in rows for b in rows))


@lru_cache(256)
def rule(text):
    return re.compile(text.format(a=WHOM, n=HOWMANY, l=LIQUID))


def beside(z, at):
    """The sound of one character that its neighbours show, or None when they show nothing or two things."""
    rows, line = BESIDE.get(z[at], {}), z[:at] + "@" + z[at + 1 :]
    found = [sound for sound, text in rows.items() if text and rule(text).search(line)]
    usual = next((sound for sound, text in rows.items() if not text), None)
    return found[0] if len(found) == 1 else None if found else usual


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
            # Close enough, and able to: 站得近, 跟得上, 想得起来.
            if before[-1:] in tuple("站坐住离") and re.match("[近远高低直稳]", rest) or before[-1:] in tuple("跟赶追想比配") and re.match("[上起]", rest):
                sound = "de"
            elif before[-1:] in tuple("月年天") and rest.startswith("来的"):
                sound = "dé"
            elif re.match("[了到分]", rest) and after != "到处" and doing:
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
        elif w == "着手" and re.search("手[拉牵挽]$", said):  # hand in hand, not to begin
            sound = "zhe"
        elif w == "学生" and re.match("物(?!品)", rest):  # to study biology, not a student and a thing
            out[at + 1] = "shēng"
        elif w == "睡着" and re.match("[一二两三几很]", rest):
            out[at + 1] = "zhe"
        elif w == "为":
            if rest.startswith("的是") or not said and not re.match("人[^们]|期|难|止|首|主", rest):  # 他努力工作, 为的是孩子. 为以后的孩子
                sound = "wèi"
            elif re.search("以[^为]+$|(?<![工合写动])[称视选分变定改译化作成认列评聘]$", said) or "所" in words[k:]:
                sound = "wéi"
            elif after:
                sound = "wèi" if re.match(PERSON, rest) or any("v" in kind(x) for x in words[k + 1 :]) else "wéi"
        elif w == "长":
            if re.match("[大高胖得成满出着]|胡子|个子|虫", rest) or before in ("没", "没有", "还没", "会") or before == "在" and re.match("$|呢", rest):
                sound = "zhǎng"
            elif DEGREE.search(before) or before in ("多", "真", "好", "比较", "又", "有点", "有点儿", "是") or before in official()["measures"] or re.match("$|[吗呢吧啊的得]|不长|一点|头发|裤|裙|袖|时间|距离|桌|路|假|城", rest):
                sound = "cháng"
        elif w in BESIDE:
            sound = beside(z, at)
        if sound:
            out[at] = sound
        at += len(w)
    return out


def heard(z, lines):
    """The sound a character has in the talk when it differs from the one on its own: 只 in 一只猫, 空 in 有空. Or None."""
    if len(z) != 1 or z in "一不":
        return None
    found = set()
    for line in lines:
        at, ours = 0, read(line)
        for w in cut(line):
            # 有空 and 一只 are said with the word itself, 间接 is another word than 间.
            if z in w and (len(w) == 1 or w in ("有空", "没空") or w[0] in "一两几三四五六七八九十百这那每" and w[-1] == z):
                found.add(ours[at + w.index(z)])
            at += len(w)
    if z == "只" and len(found) > 1:
        found.discard("zhǐ")  # the course explains 只 as a counting word, 只有 and 只要 are words of their own
    return found.pop() if len(found) == 1 and apart(*found, word(z)[0]) else None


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
        # A character with two sounds is known only when its neighbours show which one is meant: 树倒了 or 倒水.
        shown = same if len(w) > 1 or w not in twice() and w not in TWOFOLD else same & set(settled)
        if w in new:
            sure = sure - set(range(at, at + len(w))) | (same if w in TWOFOLD else shown)
        elif w in course() or w in known:
            sure |= shown
        at += len(w)
    return "".join(z[i] for i, _ in doubts(z) if i not in sure and ours[i] != CURLED)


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
    for pattern, sound in CONTEXT:
        for match in pattern.finditer(z):
            out[match.start()] = sound
    for i, ch in enumerate(z):
        if ch == "一":
            out[i] = one(z, i, out[i + 1] if i + 1 < len(z) else "")
        elif ch == "谁":
            out[i] = "shéi"  # Textbooks teach shéi, the dictionary lists shuí first.
    # The screen shows the spoken tone of 不 as it does for 一: bú shì, bù hǎo.
    for i, ch in enumerate(z[:-1]):
        if ch == "不" and i and z[i - 1] == z[i + 1] != "得":
            out[i] = "bu"  # 大不大, 是不是: light between the two halves of the question.
        elif ch == "不" and out[i] in ("bù", "bu") and z[i + 1] == "是" or ch == "不" and out[i] == "bù" and set(out[i + 1]) & FALLING:
            out[i] = "bú"
    for m in CURL.finditer(z):
        out[m.start()] = CURLED  # 女孩儿 is nǚ háir, two syllables. In 女儿 and 儿子 it stays ér.
    return out
