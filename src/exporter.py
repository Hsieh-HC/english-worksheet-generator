from pathlib import Path
from src.models import Worksheet


def render_student_markdown(worksheet: Worksheet) -> str:
    """Render the student version of the reading worksheet in Markdown."""
    lines: list[str] = [f"# {worksheet.article_title}", ""]

    # Only render cover image if it is a valid URL
    if worksheet.image_url and worksheet.image_url.startswith("http"):
        lines.extend([f"![Cover Image]({worksheet.image_url})", ""])

    # Section 1: Vocabulary
    lines.extend(["## Part 1: Key Vocabulary & Phrases", ""])
    for idx, item in enumerate(worksheet.vocab_list, start=1):
        level_tag = item.gsat_level or item.cefr_level
        lines.append(
            f"### {idx}. **{item.word}** ({item.part_of_speech}) — {item.chinese_meaning} `[{level_tag}]`"
        )
        lines.append(f"- **From the article:** {item.original_sentence}")
        lines.append(f"- **Example:** {item.extra_example}")
        lines.append(f"  - *{item.extra_example_zh}*")
        lines.append("")

    # Section 2: Reading Comprehension
    lines.extend(["---", "", "## Part 2: Reading Comprehension", ""])
    for idx, rq in enumerate(worksheet.reading_questions, start=1):
        lines.append(f"{idx}. {rq.question}")
        lines.append("")

    # Section 3: Vocabulary Cloze
    lines.extend(["---", "", "## Part 3: Vocabulary Fill-in-the-Blank", ""])
    word_bank = sorted(item.word for item in worksheet.vocab_list)
    lines.append(f"**Word Bank:** {' | '.join(f'`{w}`' for w in word_bank)}")
    lines.append("")
    for idx, cq in enumerate(worksheet.cloze_questions, start=1):
        lines.append(f"{idx}. {cq.sentence_with_blank}")
    lines.append("")

    return "\n".join(lines)


def render_teacher_markdown(worksheet: Worksheet) -> str:
    """Render the teacher version with the full answer key appended."""
    student_md = render_student_markdown(worksheet)
    lines: list[str] = [student_md, "---", "", "## Teacher's Answer Key", ""]

    lines.extend(["### Part 2: Reading Comprehension (Verbatim Quotes)", ""])
    for idx, rq in enumerate(worksheet.reading_questions, start=1):
        lines.append(f"{idx}. {rq.exact_quote_answer}")
    lines.append("")

    lines.extend(["### Part 3: Vocabulary Fill-in-the-Blank Answers", ""])
    for idx, cq in enumerate(worksheet.cloze_questions, start=1):
        lines.append(f"{idx}. **{cq.answer}**")
    lines.append("")

    return "\n".join(lines)


def export_worksheets(
    worksheet: Worksheet, output_dir: str = "data/output"
) -> tuple[Path, Path]:
    """Save both student and teacher Markdown files to the output directory."""
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    student_file = out_path / "student_worksheet.md"
    teacher_file = out_path / "teacher_worksheet.md"

    student_file.write_text(render_student_markdown(worksheet), encoding="utf-8")
    teacher_file.write_text(render_teacher_markdown(worksheet), encoding="utf-8")

    return student_file, teacher_file