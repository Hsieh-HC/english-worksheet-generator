import re
from src.models import Worksheet


def normalize_text(text: str) -> str:
    """Normalize quotes and whitespace for reliable verbatim matching."""
    text = text.replace("\u2018", "'").replace("\u2019", "'")
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    text = re.sub(r"\s+", " ", text)
    return text.strip().lower()


def validate_worksheet(worksheet: Worksheet, article_text: str) -> list[str]:
    """Validate generated worksheet against deterministic quality rules.

    Returns a list of error messages. An empty list means all checks passed.
    """
    errors: list[str] = []
    norm_article = normalize_text(article_text)

    # 1. Check reading questions for verbatim quotes and complete sentences
    for idx, rq in enumerate(worksheet.reading_questions, start=1):
        quote = rq.exact_quote_answer.strip()
        norm_quote = normalize_text(quote)

        if norm_quote not in norm_article:
            errors.append(
                f"Reading Question {idx}: exact_quote_answer was NOT found verbatim in the article: '{quote}'"
            )

        if not quote or quote[-1] not in ".?!\"'":
            errors.append(
                f"Reading Question {idx}: exact_quote_answer appears to be a fragment (must be a complete sentence ending with punctuation): '{quote}'"
            )

    # 2. Check cloze questions for proper blank formatting
    for idx, cq in enumerate(worksheet.cloze_questions, start=1):
        if "______" not in cq.sentence_with_blank:
            errors.append(
                f"Cloze Question {idx}: missing '______' blank in sentence: '{cq.sentence_with_blank}'"
            )

    return errors