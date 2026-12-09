import pytest
from src.models import Worksheet


@pytest.fixture
def export_items():
    items = []
    for index, word in enumerate(("boost", "reward")):
        ws = Worksheet.model_validate({
            "article_title": f"Article {index}",
            "vocab_list": [{
                "word": word, "part_of_speech": "verb", "chinese_meaning": "提升",
                "original_sentence": f"We {word} learning.",
                "extra_example": f"We {word} learning.（中文）",
                "extra_example_zh": "我們鼓勵學習。", "cefr_level": "B1",
            }],
            "reading_questions": [
                {"question": f"Question {n}?", "exact_quote_answer": f"Answer {n}."}
                for n in range(3)
            ],
            "cloze_questions": [
                {"sentence_with_blank": f"Context {index}: ______ learning.", "answer": word},
                {"sentence_with_blank": f"Another {index}: ______ progress.", "answer": word},
            ],
        })
        items.append((ws, "Article body.", None))
    return items
