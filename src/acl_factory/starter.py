"""The first ten teaching lessons for a complete beginner, and the known-words rule.

Only the word list, one grammar fact and a turn length are fixed. The factory still
writes every dialogue, example, title and task. Later lessons keep the known-words rule.
"""

LESSONS = (
    ("saying hello and asking how someone is", 6,
     "吗 at the end turns a statement into a yes or no question. 你好吗",
     "你好 hello|你 you|我 I|他 he|很 very|好 good|吗 question ending|谢谢 thank you"),
    ("saying who you are, student or teacher", 6,
     "是 links two nouns, 不 before it means not. 我不是老师",
     "是 am, is or are|不 not|学生 student|老师 teacher|呢 and what about|也 also|再见 goodbye"),
    ("asking what someone drinks", 6,
     "什么 stays where the answer goes. 你喝什么",
     "喝 drink|什么 what|茶 tea|水 water|咖啡 coffee|她 she"),
    ("offering a guest something to drink", 7,
     "要 before a noun means want, 不要 politely refuses. 我要茶",
     "要 want|请 please|牛奶 milk|糖 sugar|加 add|和 and"),
    ("asking who is in a family photo", 7,
     "有 means have, its negative is always 没有. 我没有茶",
     "这 this|谁 who|妈妈 mom|爸爸 dad|有 have|没 not|朋友 friend"),
    ("saying how many friends someone has", 8,
     "a number needs 个 before a person, two people is 两个. 我有两个朋友",
     "一 one|两 two of something|三 three|四 four|五 five|几 how many|个 counting word"),
    ("asking the price of a drink", 8,
     "多少钱 comes right after the thing you ask about. 茶多少钱",
     "六 six|七 seven|八 eight|九 nine|十 ten|多少 how much|钱 money|块 yuan"),
    ("buying a drink in a small shop", 8,
     "a number and 杯 come before the drink. 我要一杯茶",
     "买 buy|想 would like to|杯 cup of|大 big|小 small|给 give"),
    ("talking about food you like", 8,
     "喜欢 goes before another verb. 我喜欢吃面",
     "吃 eat|喜欢 like|面 noodles|米饭 rice|苹果 apple|好吃 tasty"),
    ("saying where you are going today", 8,
     "the time word goes before the verb. 我今天去商店",
     "今天 today|明天 tomorrow|去 go|在 be at|哪里 where|家 home|商店 shop"),
)


def words(i):
    return [entry.split(" ", 1) for entry in LESSONS[i][3].split("|")]


def lineage(history):
    """Courses that began before this plan keep their original rules."""
    return all(x["record"].get("course", {}).get("closed") for x in history)


def extend(p, history):
    """Add the beginner plan to a course that started with it."""
    if not lineage(history):
        return p
    done = sum(x["record"]["course"]["kind"] == "learn" for x in history)
    p["closed"] = True
    p["turn_max"] = LESSONS[min(done, len(LESSONS) - 1)][1]
    if done >= len(LESSONS):
        p["turn_max"] = p["limit"]
    elif p["kind"] == "learn":
        situation, _, fact, _ = LESSONS[done]
        p["starter"] = {"situation": situation, "fact": fact, "words": words(done)}
    return p


def unknown(sentence, known):
    """Return the shortest leftover that cannot be read with the known words."""
    # best[i] is (count of unknown characters, their positions) for the first i characters.
    best = [(0, ())]
    for end in range(1, len(sentence) + 1):
        options = [(best[end - 1][0] + 1, best[end - 1][1] + (end - 1,))]
        for start in range(max(0, end - 4), end):
            if sentence[start:end] in known:
                options.append(best[start])
        best.append(min(options))
    return "".join(sentence[i] for i in best[-1][1])


def defect(sentence, p, known):
    if not p.get("closed"):
        return None
    extra = unknown(sentence, known)
    if extra:
        return "UNKNOWN_WORDS " + extra + " was never taught, use vocab and known only"
    if len(sentence) > p["turn_max"]:
        return f"TOO_LONG at most {p['turn_max']} Hanzi"
    return None


def groups(new, sentences):
    """Pair every new word with the first full sentence that uses it."""
    taught, out = [], []
    for sentence in sentences:
        fresh = [w for w in new if w not in taught and w.hanzi in sentence.hanzi]
        # The order inside the sentence is the order a learner hears.
        fresh.sort(key=lambda w: (sentence.hanzi.index(w.hanzi), len(w.hanzi)))
        if fresh:
            taught += fresh
            out.append((fresh, sentence))
    if len(taught) != len(new):
        raise ValueError("unused word")
    return out
