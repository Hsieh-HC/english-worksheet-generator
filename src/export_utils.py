"""Shared, renderer-independent worksheet presentation helpers."""
import hashlib
import json
import random
import re

from src.models import Worksheet, ClozeQuestion


def abbreviate_pos(pos: str) -> str:
    """Deterministically normalize part of speech to standard abbreviations."""
    p = pos.strip().lower()
    mapping = {
        "noun": "n.",
        "verb": "v.",
        "adjective": "adj.",
        "adverb": "adv.",
        "preposition": "prep.",
        "conjunction": "conj.",
        "phrase": "phr.",
        "idiom": "phr.",
    }
    for full, abbr in mapping.items():
        if p.startswith(full):
            return abbr
    return pos.strip()


def display_pos(word: str, pos: str) -> str:
    abbreviation = abbreviate_pos(pos)
    return "" if abbreviation == "phr." or " " in word.strip() else abbreviation


def clean_example(text: str) -> str:
    return re.sub(r"[\s_\-—:：(\（]*[\u4e00-\u9fff].*$", "", text, flags=re.DOTALL).strip()


def combined_cloze(worksheets: list[Worksheet], shuffle: bool = True) -> list[ClozeQuestion]:
    """Use a content-derived local seed so every export has the same order.

    Only cloze content affects the order; titles and PDF options do not.
    Neither the input lists nor the process-wide random state are mutated.
    Single-article worksheets retain their generated question order.
    """
    questions = [q.model_copy() for worksheet in worksheets for q in worksheet.cloze_questions]
    if shuffle and len(worksheets) > 1:
        payload = json.dumps([q.model_dump() for q in questions], sort_keys=True, ensure_ascii=False)
        seed = hashlib.sha256(payload.encode("utf-8")).digest()
        random.Random(seed).shuffle(questions)
    return questions
