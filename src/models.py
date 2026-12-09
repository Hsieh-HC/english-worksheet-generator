from typing import Optional
from pydantic import BaseModel, Field


class VocabItem(BaseModel):
    """Describe a vocabulary item with bilingual examples and proficiency levels."""
    word: str = Field(..., description="Target English word (base/lemma form) or phrase.")
    part_of_speech: str = Field(
        ...,
        description="Abbreviated part of speech ONLY: use 'n.', 'v.', 'adj.', 'adv.', 'prep.', 'conj.', or 'phr.' (never full words like 'verb' or 'noun').",
    )
    chinese_meaning: str = Field(
        ...,
        description=(
            "Traditional Chinese meanings. List the meaning used in the article FIRST, "
            "followed by other common meanings. Separate similar/synonymous meanings with '、' "
            "and distinct meanings with '；' (e.g., '容納、提供空間；滿足需求')."
        ),
    )
    original_sentence: str = Field(
        ..., description="Full verbatim sentence from the article containing the target word or phrase."
    )
    extra_example: str = Field(
        ...,
        description="An additional English example sentence suitable for high school level. ENGLISH ONLY—do NOT include Chinese translations or parentheses.",
    )
    extra_example_zh: str = Field(
        ..., description="Natural Traditional Chinese translation of the extra_example."
    )
    cefr_level: str = Field(
        ..., description="Estimated CEFR level (e.g., B1, B2, C1)."
    )
    gsat_level: Optional[str] = Field(
        default=None, description="Official Taiwan GSAT level filled deterministically by Python."
    )

class ReadingQuestion(BaseModel):
    """Pair a comprehension question with a verbatim article answer."""
    question: str = Field(
        ..., description="Short-answer reading comprehension question in English."
    )
    exact_quote_answer: str = Field(
        ...,
        description="One or more COMPLETE verbatim sentences copied from the article that fully answer the question. Never copy sentence fragments.",
    )


class ClozeQuestion(BaseModel):
    """Pair a fill-in-the-blank sentence with its expected answer."""
    sentence_with_blank: str = Field(
        ..., description="English fill-in-the-blank sentence using '______' for the blank."
    )
    answer: str = Field(
        ..., description="The exact target word or phrase that fits the blank grammatically."
    )


class Worksheet(BaseModel):
    """Collect article metadata, vocabulary, and validated question lists."""
    article_title: str = Field(..., description="Title of the BBC article.")
    image_url: Optional[str] = Field(
        default=None, description="Optional cover image URL for the article."
    )
    vocab_list: list[VocabItem] = Field(
        ..., min_length=1, description="Selected vocabulary and phrases."
    )
    reading_questions: list[ReadingQuestion] = Field(
        ..., min_length=3, max_length=3, description="Exactly 3 short-answer reading questions."
    )
    cloze_questions: list[ClozeQuestion] = Field(
        ..., min_length=1, description="Fill-in-the-blank vocabulary questions."
    )
