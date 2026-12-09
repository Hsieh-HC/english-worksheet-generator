"""Generate worksheets with Ollama, validate results, and manage vocabulary history."""

from dataclasses import dataclass
import os
from dotenv import load_dotenv
import json
import random
import re
from pathlib import Path
from openai import OpenAI
from src.models import Worksheet
from src.analyzer import (
    extract_priority_candidates,
    lemmatize_word,
    load_gsat_vocab,
    lookup_gsat_level,
)
from src.validator import validate_worksheet
from src.exporter import export_worksheets
from src.notion_exporter import export_to_notion

load_dotenv()

@dataclass
class GenerationResult:
    """Store a worksheet, its final validation errors, and the attempt count."""
    worksheet: Worksheet
    validation_errors: list[str]
    attempts: int

SYSTEM_PROMPT = """You are an experienced English teacher in Taiwan designing reading worksheets for 11th-grade high school students (CEFR B1-B2, preparing for GSAT / 學測).

Follow these rules strictly:
1. Vocabulary Selection:
   - Select the requested number of useful high-school-level words (in base/lemma form) from the article, AND include 0 to 2 useful idioms or phrases found in the article (e.g., "as though", "stand out", "catch someone off guard", "be associated with") if suitable ones appear.
   - Always use abbreviated parts of speech ONLY: n., v., adj., adv., prep., conj., or phr.
   - Avoid overly basic words (A1-A2), overly obscure jargon, and ANY words listed in the excluded/learned list.
   - For `chinese_meaning`, always put the meaning matching the article's context FIRST, followed by 1-3 common meanings separated by '；'.
   - Put ONLY English in `extra_example` (never append Chinese translations in parentheses). Put the natural Traditional Chinese translation strictly in `extra_example_zh`.
2. Reading Questions:
   - Create exactly 3 short-answer reading comprehension questions in English covering different parts of the article.
   - CRITICAL: Each `exact_quote_answer` MUST be one or more COMPLETE, full sentences copied verbatim (word-for-word) from the original article that directly and completely answer the question. Do NOT copy incomplete fragments or paraphrase.
3. Cloze Questions:
  - Create exactly one fill-in-the-blank sentence for EACH item in `vocab_list`, in the EXACT SAME ORDER as `vocab_list` (item 1 -> Q1, item 2 -> Q2, ..., item N -> QN).
  - Do NOT invent answers outside `vocab_list`, do NOT repeat the same word, and do NOT skip any item.
  - Each `answer` MUST be either the exact word/phrase from `vocab_list` or its grammatically inflected form (e.g., "absorb" -> "absorbed", "reward" -> "rewarding").
  - Use '______' for the blank, and provide enough context clues so that only the target word fits naturally.
  - Do NOT include words sharing the same root or word family as the answer in the same sentence (e.g., do not use "associations" when the answer is "associate").
  - Write self-contained sentences that can be solved from context alone, without relying on article-specific proper nouns (such as people's names or publication titles).
"""


def load_article(file_path: str) -> str:
    """Read and strip UTF-8 article text from a local file.

    Raises:
        FileNotFoundError: If file_path does not exist.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Article file not found: {file_path}")
    return path.read_text(encoding="utf-8").strip()


def load_learned_vocab(file_path: str = "data/learned_vocab.json") -> list[str]:
    """Load learned vocabulary from JSON, or return an empty list if absent."""
    path = Path(file_path)
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def save_learned_vocab(new_words: list[str], file_path: str = "data/learned_vocab.json") -> None:
    """Merge words into a sorted, lowercase vocabulary history without duplicates."""
    existing = set(w.lower() for w in load_learned_vocab(file_path))
    updated = sorted(existing.union(w.lower() for w in new_words))
    Path(file_path).write_text(
        json.dumps(updated, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

def format_chinese_meaning(meaning: str) -> str:
    """Join adjacent meanings with '、' if they share any character, otherwise '；'."""
    parts = [p.strip() for p in re.split(r"[；;、,，]", meaning) if p.strip()]
    if len(parts) <= 1:
        return meaning.strip()
    result = parts[0]
    for prev, curr in zip(parts, parts[1:]):
        sep = "、" if set(prev) & set(curr) else "；"
        result += sep + curr
    return result

def enrich_vocab_with_gsat(worksheet: Worksheet) -> Worksheet:
    """Update vocabulary forms, GSAT levels, and meaning separators in place.

    Single-word adjectives retain their original form.

    Returns:
        The modified worksheet.
    """
    vocab_db = load_gsat_vocab()
    for item in worksheet.vocab_list:
        pos = item.part_of_speech.strip().lower()
        if " " not in item.word.strip() and pos != "adj.":
            item.word = lemmatize_word(item.word)
        item.gsat_level = lookup_gsat_level(item.word, vocab_db)
        item.chinese_meaning = format_chinese_meaning(item.chinese_meaning)
    return worksheet


def generate_worksheet_with_report(
    article_text: str,
    target_vocab_count: int = 10,
    excluded_words: list[str] | None = None,
    model: str | None = None,
    max_retries: int = 3,
) -> GenerationResult:
    """Generate a worksheet with validation feedback and bounded retries.

    Args:
        article_text: Source text for vocabulary and verbatim answers.
        target_vocab_count: Requested vocabulary count, excluding optional phrases.
        excluded_words: Previously learned words to exclude.
        model: Ollama model; defaults to OLLAMA_MODEL or gemma4:e4b.
        max_retries: Maximum total generation attempts, including the first.

    Returns:
        The last worksheet, validation errors, and attempt count. Exhausted
        retries return a report for manual review rather than raising.

    Raises:
        ValueError: If max_retries is below one or no worksheet is parsed.
    """
    if max_retries < 1:
        raise ValueError("max_retries must be at least 1")
    if model is None:
        model = os.getenv("OLLAMA_MODEL", "gemma4:e4b")

    client = OpenAI(
        base_url="http://localhost:11434/v1",
        api_key="ollama",
    )

    exclude_note = ""
    if excluded_words:
        exclude_note = (
            f"\nDO NOT select any of these previously learned words: "
            f"{', '.join(excluded_words)}\n"
        )

    vocab_db = load_gsat_vocab()
    priority_candidates = extract_priority_candidates(
        article_text,
        vocab_db,
        learned_vocab=set(excluded_words or []),
    )

    candidate_note = ""
    if priority_candidates:
        candidate_note = (
            "\nPrioritize selecting vocabulary from this pre-screened Taiwan GSAT candidate list "
            "(ordered by priority: Level 4-5 first, then Level 3 & 6):\n"
            f"{', '.join(priority_candidates)}\n"
            "Only pick words outside this list if fewer than the required number of good candidates exist.\n"
        )

    user_prompt = (
        f"Select {target_vocab_count} vocabulary items from the following article "
        f"and generate the complete reading worksheet.\n"
        f"{exclude_note}"
        f"{candidate_note}\n"
        f"Article:\n{article_text}"
    )

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]

    last_worksheet: Worksheet | None = None

    for attempt in range(1, max_retries + 1):
        print(f"Attempt {attempt}/{max_retries}: Generating worksheet...")
        completion = client.beta.chat.completions.parse(
            model=model,
            temperature=0.2,
            max_tokens=4096,
            reasoning_effort="none",
            messages=messages,
            response_format=Worksheet,
        )

        worksheet = completion.choices[0].message.parsed
        if worksheet is None:
            raise ValueError("Model failed to return a valid Worksheet object.")
        last_worksheet = worksheet

        errors = validate_worksheet(worksheet, article_text)
        if not errors:
            print(f"Validation passed on attempt {attempt}!")
            random.shuffle(worksheet.cloze_questions)
            return GenerationResult(worksheet, [], attempt)

        print(f"Validation failed on attempt {attempt} with {len(errors)} error(s):")
        for err in errors:
            print(f"  - {err}")

        # Feed errors back to the model for self-correction
        messages.append({"role": "assistant", "content": worksheet.model_dump_json()})
        error_feedback = "\n".join(f"- {e}" for e in errors)
        messages.append(
            {
                "role": "user",
                "content": (
                    f"Your previous output failed validation with these errors:\n"
                    f"{error_feedback}\n\n"
                    f"Please fix ALL errors (copy exact complete sentences for reading answers, "
                    f"and ensure cloze_questions has exactly one sentence per vocab_list item in order) "
                    f"and return the complete corrected worksheet."
                ),
            }
        )

    print("Warning: Max retries reached. Returning the last generated worksheet for manual review.")
    assert last_worksheet is not None
    random.shuffle(last_worksheet.cloze_questions)
    return GenerationResult(last_worksheet, errors, max_retries)


def generate_worksheet(
    article_text: str,
    target_vocab_count: int = 10,
    excluded_words: list[str] | None = None,
    model: str | None = None,
    max_retries: int = 3,
) -> Worksheet:
    """Generate a worksheet using the same options as generate_worksheet_with_report.

    Returns:
        The final worksheet, even if validation errors remain. Use
        generate_worksheet_with_report to inspect those errors.

    Raises:
        ValueError: If max_retries is below one or no worksheet is parsed.
    """
    return generate_worksheet_with_report(
        article_text, target_vocab_count, excluded_words, model, max_retries
    ).worksheet


if __name__ == "__main__":
    print("Loading article and vocabulary history...")
    article = load_article("data/sample_article.txt")
    learned_words = load_learned_vocab()

    result = generate_worksheet(
        article,
        target_vocab_count=10,
        excluded_words=learned_words,
    )
    result = enrich_vocab_with_gsat(result)

    output_path = Path("data/output_sample.json")
    output_path.write_text(
        json.dumps(result.model_dump(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    student_path, teacher_path = export_worksheets(result)
    print(f"\nDone! Saved JSON to {output_path}")
    print(f"Student worksheet: {student_path}")
    print(f"Teacher worksheet: {teacher_path}")

    notion_url = export_to_notion(result, article)
    print(f"Notion page created: {notion_url}")
