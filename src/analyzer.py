import json
from pathlib import Path
import spacy

# Load spaCy English model once when module is imported
nlp = spacy.load("en_core_web_sm")


def load_gsat_vocab(file_path: str = "data/gsat_vocab.json") -> dict[str, str]:
    """Load Taiwan CEEC (GSAT) vocabulary levels (1-6) from JSON."""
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

    # 1. Direct match
    if lemma in vocab_db:
            return vocab_db[lemma]

    # 2. Fallback: UK to US spelling (e.g., characterise -> characterize)
    us_lemma = normalize_uk_to_us(lemma)
    if us_lemma in vocab_db:
        return vocab_db[us_lemma]

    return "Outside GSAT (課外補充)"

def extract_priority_candidates(
    article_text: str,
    vocab_db: dict[str, str],
    learned_vocab: set[str] | None = None,
    max_candidates: int = 25,
) -> list[str]:
    """Extract and prioritize GSAT vocabulary candidates from an article.

    Priority order:
      1. Level 4 & Level 5 (core GSAT targets)
      2. Level 3 & Level 6 (fallback if tier 1 is not enough)
    """
    learned = {w.strip().lower() for w in (learned_vocab or set())}
    doc = nlp(article_text)

    tier1: list[str] = []  # Level 4, Level 5
    tier2: list[str] = []  # Level 3, Level 6
    seen: set[str] = set()

    for token in doc:
        # Only retain English letters, non-stop words, and content words longer than 2.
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