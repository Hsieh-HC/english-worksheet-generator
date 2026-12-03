from typing import Optional
from pydantic import BaseModel, Field


class VocabItem(BaseModel):
    word: str = Field(..., description="Target English word or phrase.")
    part_of_speech: str = Field(
        ..., description="Part of speech (e.g., n., v., adj., phr.)."
    )
    chinese_meaning: str = Field(
        ..., description="Concise Traditional Chinese meaning for Taiwanese high school students."
    )
    original_sentence: str = Field(
        ..., description="Exact sentence from the article containing the target word or phrase."
    )
    collocations: list[str] = Field(
        default_factory=list, description="1 to 3 common collocations."
    )
    extra_example: str = Field(
        ..., description="An additional English example sentence suitable for high school level."
    )
    cefr_level: str = Field(
        ..., description="Estimated CEFR level (e.g., B1, B2, C1)."
    )


class ReadingQuestion(BaseModel):
    question: str = Field(
        ..., description="Short-answer reading comprehension question in English."
    )
    exact_quote_answer: str = Field(
        ..., description="Verbatim sentence copied directly from the article without paraphrasing."
    )


class ClozeQuestion(BaseModel):
    sentence_with_blank: str = Field(
        ..., description="English fill-in-the-blank sentence using '______' for the blank."
    )
    answer: str = Field(
        ..., description="The exact target word or phrase that fits the blank."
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