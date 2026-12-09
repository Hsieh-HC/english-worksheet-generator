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
    """Return an abbreviated part of speech, hiding labels for phrases."""
    abbreviation = abbreviate_pos(pos)
    return "" if abbreviation == "phr." or " " in word.strip() else abbreviation


def clean_example(text: str) -> str:
    """Remove trailing Chinese text and adjacent separators from an English example."""
    return re.sub(r"[\s_\-—:：(\（]*[\u4e00-\u9fff].*$", "", text, flags=re.DOTALL).strip()


def combined_cloze(worksheets: list[Worksheet], shuffle: bool = True) -> list[ClozeQuestion]:
    """Copy cloze questions into a reproducible order shared by all exports.

    A SHA-256 seed derived only from cloze content keeps exports consistent
    across processes without changing global random state or input lists.

    Args:
        worksheets: Worksheets whose questions are combined in input order.
        shuffle: Shuffle only when combining multiple worksheets.

    Returns:
        Copied questions; single-article question order is preserved.
    """
    questions = [q.model_copy() for worksheet in worksheets for q in worksheet.cloze_questions]
    if shuffle and len(worksheets) > 1:
        payload = json.dumps([q.model_dump() for q in questions], sort_keys=True, ensure_ascii=False)
        seed = hashlib.sha256(payload.encode("utf-8")).digest()
        random.Random(seed).shuffle(questions)
    return questions
