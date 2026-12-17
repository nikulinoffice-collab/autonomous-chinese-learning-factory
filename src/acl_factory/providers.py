from __future__ import annotations

from typing import Protocol

from .domain import LessonSpec


class LessonWriter(Protocol):
    def write(self, spec: LessonSpec) -> dict[str, str]: ...


class DeterministicLessonWriter:
    """Credential-free provider used for development, CI, and recovery."""

    _lessons = {
        "приветствие": {
            "title": "Как поздороваться по-китайски",
            "hanzi": "你好",
            "pinyin": "nǐ hǎo",
            "translation": "привет; здравствуйте",
        },
        "спасибо": {
            "title": "Как сказать спасибо по-китайски",
            "hanzi": "谢谢",
            "pinyin": "xièxie",
            "translation": "спасибо",
        },
    }

    def write(self, spec: LessonSpec) -> dict[str, str]:
        key = spec.topic.casefold().strip()
        base = self._lessons.get(key)
        if base is None:
            raise ValueError(f"Offline provider has no verified lesson for topic: {spec.topic}")
        script = (
            f"Сегодня изучаем: {base['hanzi']} — {base['pinyin']}. "
            f"Значение: {base['translation']}. Повторите фразу три раза."
        )
        return {**base, "script": script}

