from typing import Optional
from pydantic import BaseModel, Field


class VocabItem(BaseModel):
    word: str = Field(..., description="Target English word (base/lemma form) or phrase.")
    part_of_speech: str = Field(
        ..., description="Part of speech (e.g., n., v., adj., phr.)."
    )
    chinese_meaning: str = Field(
        ..., description="Concise Traditional Chinese meaning for Taiwanese high school students."
    )
    original_sentence: str = Field(
        ..., description="Full verbatim sentence from the article containing the target word or phrase."
    )
    extra_example: str = Field(
        ..., description="An additional English example sentence suitable for high school level."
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
    question: str = Field(
        ..., description="Short-answer reading comprehension question in English."
    )
    exact_quote_answer: str = Field(
        ...,
        description="One or more COMPLETE verbatim sentences copied from the article that fully answer the question. Never copy sentence fragments.",
    )


class ClozeQuestion(BaseModel):
    sentence_with_blank: str = Field(
        ..., description="English fill-in-the-blank sentence using '______' for the blank."
    )
    answer: str = Field(
        ..., description="The exact target word or phrase that fits the blank grammatically."
    )


class Worksheet(BaseModel):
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