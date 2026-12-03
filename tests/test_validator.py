from src.models import ClozeQuestion, ReadingQuestion, VocabItem, Worksheet
from src.validator import validate_worksheet

SAMPLE_ARTICLE = (
    "Tech being trialled in Japan might be able to gauge it from nothing more than the way our eyes move. "
    "The researchers hope that better ways of measuring mental wellbeing could one day lead to support tailored to each person."
)


def _make_worksheet(quote: str, cloze_sentence: str = "She tried to ______ his mood.") -> Worksheet:
    return Worksheet(
        article_title="Test Article",
        vocab_list=[
            VocabItem(
                word="gauge",
                part_of_speech="v.",
                chinese_meaning="衡量",
                original_sentence="Tech being trialled in Japan might be able to gauge it.",
                extra_example="She tried to gauge his mood.",
                extra_example_zh="她試著判斷他的情緒。",
                cefr_level="B2",
            )
        ],
        reading_questions=[
            ReadingQuestion(question="Q1?", exact_quote_answer=quote),
            ReadingQuestion(
                question="Q2?",
                exact_quote_answer="Tech being trialled in Japan might be able to gauge it from nothing more than the way our eyes move.",
            ),
            ReadingQuestion(
                question="Q3?",
                exact_quote_answer="The researchers hope that better ways of measuring mental wellbeing could one day lead to support tailored to each person.",
            ),
        ],
        cloze_questions=[
            ClozeQuestion(sentence_with_blank=cloze_sentence, answer="gauge")
        ],
    )


def test_valid_worksheet_passes():
    ws = _make_worksheet(
        "Tech being trialled in Japan might be able to gauge it from nothing more than the way our eyes move."
    )
    assert validate_worksheet(ws, SAMPLE_ARTICLE) == []


def test_paraphrased_quote_fails():
    ws = _make_worksheet("Japanese tech can measure mood by looking at eye movement.")
    errors = validate_worksheet(ws, SAMPLE_ARTICLE)
    assert len(errors) == 1
    assert "NOT found verbatim" in errors[0]


def test_fragment_quote_fails():
    ws = _make_worksheet("the way our eyes move")
    errors = validate_worksheet(ws, SAMPLE_ARTICLE)
    assert any("fragment" in e for e in errors)


def test_missing_blank_fails():
    ws = _make_worksheet(
        "Tech being trialled in Japan might be able to gauge it from nothing more than the way our eyes move.",
        cloze_sentence="She tried to gauge his mood.",
    )
    errors = validate_worksheet(ws, SAMPLE_ARTICLE)
    assert len(errors) == 1
    assert "missing '______'" in errors[0]