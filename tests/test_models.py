import pytest
from pydantic import ValidationError
from src.models import VocabItem, ReadingQuestion, ClozeQuestion, Worksheet


def test_valid_worksheet():
    """Verify that a valid worksheet passes Pydantic validation."""
    worksheet = Worksheet(
        article_title="Sample BBC Article",
        vocab_list=[
            VocabItem(
                word="resilient",
                part_of_speech="adj.",
                chinese_meaning="有韌性的",
                original_sentence="Humans are surprisingly resilient.",
                extra_example="She remained resilient despite the setbacks.",
                extra_example_zh="她在挫折中依然保持韌性。",
                cefr_level="B2",
            )
        ],
        reading_questions=[
            ReadingQuestion(question="Q1?", exact_quote_answer="Quote 1."),
            ReadingQuestion(question="Q2?", exact_quote_answer="Quote 2."),
            ReadingQuestion(question="Q3?", exact_quote_answer="Quote 3."),
        ],
        cloze_questions=[
            ClozeQuestion(
                sentence_with_blank="She remained ______ despite the setbacks.",
                answer="resilient",
            )
        ],
    )
    assert worksheet.article_title == "Sample BBC Article"
    assert len(worksheet.reading_questions) == 3


def test_invalid_reading_question_count():
    """Verify that fewer than 3 reading questions raises a ValidationError."""
    with pytest.raises(ValidationError):
        Worksheet(
            article_title="Broken Article",
            vocab_list=[
                VocabItem(
                    word="test",
                    part_of_speech="n.",
                    chinese_meaning="測試",
                    original_sentence="This is a test.",
                    extra_example="Take a test.",
                    extra_example_zh="參加一次測驗。",
                    cefr_level="A2",
                )
            ],
            reading_questions=[
                ReadingQuestion(question="Only one?", exact_quote_answer="Yes.")
            ],
            cloze_questions=[
                ClozeQuestion(sentence_with_blank="Take a ______.", answer="test")
            ],
        )
