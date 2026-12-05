from src.models import ClozeQuestion, ReadingQuestion, VocabItem, Worksheet
from src.validator import validate_worksheet

SAMPLE_ARTICLE = (
    "Regular exercise improves both physical health and mental clarity. "
    "Studies show that walking for thirty minutes a day can reduce stress levels. "
    "Many people also find that morning workouts boost their daily productivity."
)


def _make_worksheet(
    quote: str, cloze_sentence: str = "Morning workouts can ______ productivity."
) -> Worksheet:
    return Worksheet(
        article_title="Test Article",
        vocab_list=[
            VocabItem(
                word="boost",
                part_of_speech="v.",
                chinese_meaning="提升",
                original_sentence="Many people also find that morning workouts boost their daily productivity.",
                extra_example="A good night's sleep can boost your mood.",
                extra_example_zh="睡個好覺能提升你的心情。",
                cefr_level="B2",
            )
        ],
        reading_questions=[
            ReadingQuestion(question="Q1?", exact_quote_answer=quote),
            ReadingQuestion(
                question="Q2?",
                exact_quote_answer="Studies show that walking for thirty minutes a day can reduce stress levels.",
            ),
            ReadingQuestion(
                question="Q3?",
                exact_quote_answer="Many people also find that morning workouts boost their daily productivity.",
            ),
        ],
        cloze_questions=[
            ClozeQuestion(sentence_with_blank=cloze_sentence, answer="boost")
        ],
    )


def test_valid_worksheet_passes():
    ws = _make_worksheet(
        "Regular exercise improves both physical health and mental clarity."
    )
    assert validate_worksheet(ws, SAMPLE_ARTICLE) == []


def test_paraphrased_quote_fails():
    ws = _make_worksheet("Working out often makes your body and mind healthier.")
    errors = validate_worksheet(ws, SAMPLE_ARTICLE)
    assert len(errors) == 1
    assert "NOT found verbatim" in errors[0]


def test_fragment_quote_fails():
    ws = _make_worksheet("walking for thirty minutes a day")
    errors = validate_worksheet(ws, SAMPLE_ARTICLE)
    assert any("fragment" in e for e in errors)


def test_missing_blank_fails():
    ws = _make_worksheet(
        "Regular exercise improves both physical health and mental clarity.",
        cloze_sentence="Morning workouts can boost productivity.",
    )
    errors = validate_worksheet(ws, SAMPLE_ARTICLE)
    assert len(errors) == 1
    assert "missing '______'" in errors[0]

def test_cloze_answer_outside_vocab_fails():
    # Cloze answer does not exist in vocab_list (which only contains "boost")
    ws = _make_worksheet(
        "Regular exercise improves both physical health and mental clarity.",
        cloze_sentence="The company hired an ______ consultant.",
    )
    ws.cloze_questions[0].answer = "organizational"
    errors = validate_worksheet(ws, SAMPLE_ARTICLE)
    assert any("NOT in vocab_list" in e for e in errors)


def test_cloze_inflected_vocab_passes():
    # Inflected form ("boosted") should match base form ("boost") in vocab_list
    ws = _make_worksheet(
        "Regular exercise improves both physical health and mental clarity.",
        cloze_sentence="Morning workouts ______ their daily productivity.",
    )
    ws.cloze_questions[0].answer = "boosted"
    assert validate_worksheet(ws, SAMPLE_ARTICLE) == []