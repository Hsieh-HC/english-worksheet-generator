import json
from pathlib import Path
import spacy

nlp = spacy.load("en_core_web_sm")


def load_gsat_vocab(file_path: str = "data/gsat_vocab.json") -> dict[str, str]:
    """Load Taiwan GSAT vocabulary levels from a JSON file.

    Raises:
        FileNotFoundError: If file_path does not exist.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"GSAT vocab file not found: {file_path}")
    return json.loads(path.read_text(encoding="utf-8"))


def normalize_uk_to_us(word: str) -> str:
    """Convert common British spellings to American spellings for GSAT lookup."""
    replacements = [
        ("ise", "ize"),
        ("isation", "ization"),
        ("our", "or"),
        ("ogue", "og"),
    ]
    for uk, us in replacements:
        if word.endswith(uk) and len(word) > len(uk) + 2:
            return word[: -len(uk)] + us
    return word


def lemmatize_word(word: str) -> str:
    """Convert an English word into its base/lemma form (e.g., characterising -> characterise)."""
    doc = nlp(word.strip().lower())
    if not doc:
        return word.strip().lower()
    return doc[0].lemma_


def lookup_gsat_level(word: str, vocab_db: dict[str, str]) -> str:
    """Look up the GSAT level (Level 1-6) with lemmatization and UK/US fallback."""
    lemma = lemmatize_word(word)

    if lemma in vocab_db:
            return vocab_db[lemma]

    us_lemma = normalize_uk_to_us(lemma)
    if us_lemma in vocab_db:
        return vocab_db[us_lemma]

    return "Outside GSAT (課外補充)"

def analyze_article_difficulty(text: str) -> dict:
    """Count GSAT L4–6 among unique lowercase alphabetic lemmas.

    Stop words and words outside GSAT remain in the denominator. Empty text
    has a ratio of zero. British spellings use the existing US fallback.
    """
    vocab = load_gsat_vocab()
    lemmas = {token.lemma_.lower() for token in nlp(text) if token.is_alpha}
    count = sum(
        vocab.get(lemma, vocab.get(normalize_uk_to_us(lemma)))
        in {"Level 4", "Level 5", "Level 6"}
        for lemma in lemmas
    )
    ratio = count / len(lemmas) if lemmas else 0.0
    label = "Easy" if ratio < 0.10 else "Moderate" if ratio <= 0.16 else "Challenging"
    return {"l4_6_count": count, "l4_6_ratio": ratio, "difficulty": label}


def extract_priority_candidates(
    article_text: str,
    vocab_db: dict[str, str],
    learned_vocab: set[str] | None = None,
    max_candidates: int = 25,
) -> list[str]:
    """Extract unlearned content words, prioritizing GSAT levels 4 and 5.

    Args:
        article_text: Source text to analyze.
        vocab_db: Mapping from words to GSAT level labels.
        learned_vocab: Words to exclude after lowercasing and trimming.
        max_candidates: Maximum number of candidates to return.

    Returns:
        Word and level labels, with levels 4 and 5 before levels 3 and 6.
        Each group preserves first occurrence order.
    """
    learned = {w.strip().lower() for w in (learned_vocab or set())}
    doc = nlp(article_text)

    tier1: list[str] = []
    tier2: list[str] = []
    seen: set[str] = set()

    for token in doc:
        if not token.is_alpha or token.is_stop or len(token.text) <= 2:
            continue
        if token.pos_ not in {"NOUN", "VERB", "ADJ", "ADV"}:
            continue

        lemma = token.lemma_.lower()
        if lemma in seen or lemma in learned:
            continue
        seen.add(lemma)

        level = lookup_gsat_level(lemma, vocab_db)
        if level in {"Level 4", "Level 5"}:
            tier1.append(f"{lemma} ({level})")
        elif level in {"Level 3", "Level 6"}:
            tier2.append(f"{lemma} ({level})")

    combined = tier1 + tier2
    return combined[:max_candidates]
