import json
from pathlib import Path
import spacy

# Load spaCy English model once when module is imported
nlp = spacy.load("en_core_web_sm")


def load_gsat_vocab(file_path: str = "data/gsat_vocab.json") -> dict[str, int]:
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


def lookup_gsat_level(word: str, vocab_db: dict[str, int]) -> str:
    """Look up the GSAT level (Level 1-6) with lemmatization and UK/US fallback."""
    lemma = lemmatize_word(word)

    # 1. Direct match
    if lemma in vocab_db:
        return f"Level {vocab_db[lemma]}"

    # 2. Fallback: UK to US spelling (e.g., characterise -> characterize)
    us_lemma = normalize_uk_to_us(lemma)
    if us_lemma in vocab_db:
        return f"Level {vocab_db[us_lemma]}"

    return "Outside GSAT (課外補充)"