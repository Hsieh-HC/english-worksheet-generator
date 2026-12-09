import re
from src.models import Worksheet
from src.analyzer import lemmatize_word


def normalize_text(text: str) -> str:
    """Normalize quotes and whitespace for reliable verbatim matching."""
    text = text.replace("\u2018", "'").replace("\u2019", "'")
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    text = re.sub(r"\s+", " ", text)
    return text.strip().lower()


def validate_worksheet(worksheet: Worksheet, article_text: str) -> list[str]:
    """Check verbatim answers, sentence endings, cloze blanks, and vocabulary coverage.

    Returns:
        Validation error messages, or an empty list when all checks pass.
    """
    errors: list[str] = []
    norm_article = normalize_text(article_text)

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

    for idx, cq in enumerate(worksheet.cloze_questions, start=1):
        if "______" not in cq.sentence_with_blank:
            errors.append(
                f"Cloze Question {idx}: missing '______' blank in sentence: '{cq.sentence_with_blank}'"
            )

    vocab_raw = {item.word.strip().lower() for item in worksheet.vocab_list}
    vocab_lemmas = {
        lemmatize_word(w) if " " not in w else w for w in vocab_raw
    }

    matched_lemmas: set[str] = set()

    for idx, cloze in enumerate(worksheet.cloze_questions, start=1):
        ans_raw = cloze.answer.strip().lower()
        ans_lemma = lemmatize_word(ans_raw) if " " not in ans_raw else ans_raw

        if ans_raw in vocab_raw or ans_lemma in vocab_lemmas:
            matched_lemmas.add(ans_lemma)
        else:
            errors.append(
                f"Cloze Q{idx} answer '{cloze.answer}' is NOT in vocab_list "
                f"(allowed words: {', '.join(sorted(vocab_raw))})."
            )

    missing_vocab = [
        item.word
        for item in worksheet.vocab_list
        if (
            lemmatize_word(item.word.strip().lower())
            if " " not in item.word.strip()
            else item.word.strip().lower()
        )
        not in matched_lemmas
    ]
    if missing_vocab:
        errors.append(
            f"Cloze questions are missing these vocab_list items: {', '.join(missing_vocab)}."
        )

    return errors
