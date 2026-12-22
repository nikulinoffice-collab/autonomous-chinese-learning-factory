"""Versioned, offline curriculum foundation; no network or publication rights."""
from dataclasses import dataclass, field

@dataclass(frozen=True)
class Phrase:
    hanzi: str
    pinyin: str
    gloss: str
    # The same characters with the writer's own pauses. Never part of the identity.
    author: str = field(default="", compare=False)

@dataclass(frozen=True)
class Lesson:
    number: int
    topic: str
    phrases: tuple[Phrase, ...]
    review: tuple[int, ...]
    duration_seconds: int = 600
    explanation_language: str = "en-US"
    voice_gender: str = "male"

    @property
    def lesson_id(self):
        return f"mandarin-v1-{self.number:02d}"

_ROWS = [
  [
    "Tea shop greetings",
    "你好",
    "nǐ hǎo",
    "hello",
    "谢谢",
    "xièxie",
    "thanks"
  ],
  [
    "Introductions",
    "我叫",
    "wǒ jiào",
    "my name is",
    "你呢",
    "nǐ ne",
    "and you"
  ],
  [
    "Polite requests",
    "请",
    "qǐng",
    "please",
    "对不起",
    "duìbuqǐ",
    "sorry"
  ],
  [
    "Yes and no",
    "是",
    "shì",
    "yes / to be",
    "不是",
    "bú shì",
    "is not"
  ],
  [
    "Understanding",
    "我懂了",
    "wǒ dǒng le",
    "I understand",
    "我不懂",
    "wǒ bù dǒng",
    "I don't understand"
  ],
  [
    "Numbers",
    "一",
    "yī",
    "one",
    "二",
    "èr",
    "two"
  ],
  [
    "Numbers continued",
    "三",
    "sān",
    "three",
    "四",
    "sì",
    "four"
  ],
  [
    "Counting",
    "五",
    "wǔ",
    "five",
    "六",
    "liù",
    "six"
  ],
  [
    "More numbers",
    "七",
    "qī",
    "seven",
    "八",
    "bā",
    "eight"
  ],
  [
    "Ten",
    "九",
    "jiǔ",
    "nine",
    "十",
    "shí",
    "ten"
  ],
  [
    "Drinks",
    "水",
    "shuǐ",
    "water",
    "茶",
    "chá",
    "tea"
  ],
  [
    "Food",
    "米饭",
    "mǐfàn",
    "rice",
    "面条",
    "miàntiáo",
    "noodles"
  ],
  [
    "Ordering",
    "我要",
    "wǒ yào",
    "I want",
    "不要",
    "bú yào",
    "do not want"
  ],
  [
    "Prices",
    "多少钱",
    "duōshao qián",
    "how much",
    "太贵了",
    "tài guì le",
    "too expensive"
  ],
  [
    "Family",
    "妈妈",
    "māma",
    "mom",
    "爸爸",
    "bàba",
    "dad"
  ],
  [
    "Friends",
    "朋友",
    "péngyou",
    "friend",
    "同学",
    "tóngxué",
    "classmate"
  ],
  [
    "Time",
    "今天",
    "jīntiān",
    "today",
    "明天",
    "míngtiān",
    "tomorrow"
  ],
  [
    "Yesterday and now",
    "昨天",
    "zuótiān",
    "yesterday",
    "现在",
    "xiànzài",
    "now"
  ],
  [
    "Morning and evening",
    "早上",
    "zǎoshang",
    "morning",
    "晚上",
    "wǎnshang",
    "evening"
  ],
  [
    "Locations",
    "这里",
    "zhèlǐ",
    "here",
    "那里",
    "nàlǐ",
    "there"
  ],
  [
    "Directions",
    "左边",
    "zuǒbian",
    "left",
    "右边",
    "yòubian",
    "right"
  ],
  [
    "Transport",
    "公交车",
    "gōngjiāochē",
    "bus",
    "地铁",
    "dìtiě",
    "subway"
  ],
  [
    "Weather",
    "下雨",
    "xiàyǔ",
    "to rain",
    "很冷",
    "hěn lěng",
    "very cold"
  ],
  [
    "Feelings",
    "很高兴",
    "hěn gāoxìng",
    "very happy",
    "很累",
    "hěn lèi",
    "very tired"
  ],
  [
    "Preferences",
    "喜欢",
    "xǐhuan",
    "like",
    "不喜欢",
    "bù xǐhuan",
    "dislike"
  ],
  [
    "Abilities",
    "我会",
    "wǒ huì",
    "I can",
    "我不会",
    "wǒ bú huì",
    "I cannot"
  ],
  [
    "Questions",
    "什么",
    "shénme",
    "what",
    "谁",
    "shéi",
    "who"
  ],
  [
    "Where and when",
    "哪里",
    "nǎlǐ",
    "where",
    "什么时候",
    "shénme shíhou",
    "when"
  ],
  [
    "Help",
    "请帮我",
    "qǐng bāng wǒ",
    "please help me",
    "没关系",
    "méi guānxi",
    "it's okay"
  ],
  [
    "Farewell",
    "再见",
    "zàijiàn",
    "goodbye",
    "明天见",
    "míngtiān jiàn",
    "see you tomorrow"
  ]
]

def select_lesson(completed_ids):
    """Select the first unfinished lesson; never silently wrap the curriculum."""
    done = set(completed_ids)
    known = {f"mandarin-v1-{n:02d}" for n in range(1, len(_ROWS)+1)}
    if not done <= known:
        raise ValueError("unknown curriculum identity")
    for n, row in enumerate(_ROWS, 1):
        if f"mandarin-v1-{n:02d}" not in done:
            topic, h1, p1, g1, h2, p2, g2 = row
            return Lesson(n, topic, (Phrase(h1,p1,g1), Phrase(h2,p2,g2)),
                          tuple(n-d for d in (1,3,7,14) if n>d and f"mandarin-v1-{n-d:02d}" in done))
    return None
