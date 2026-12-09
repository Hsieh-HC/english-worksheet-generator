import html
from pathlib import Path
from weasyprint import HTML
from src.fetcher import ArticleBlock
from src.models import Worksheet
from src.export_utils import display_pos, clean_example, combined_cloze


PDF_CSS = """
@page {
    size: A4;
    margin: 18mm 18mm 20mm 18mm;
    @bottom-center {
        content: counter(page) " / " counter(pages);
        font-size: 9pt;
        color: #666;
    }
}
body {
    font-family: "Noto Sans CJK TC", "Microsoft JhengHei", "PingFang TC", "Helvetica Neue", Arial, sans-serif;
    font-size: 10.5pt;
    line-height: 1.6;
    color: #222;
}
h1.page-title {
    font-size: 18pt;
    border-bottom: 2px solid #222;
    padding-bottom: 6px;
    margin-bottom: 16px;
}
h1.article-title {
    font-size: 15pt;
    margin-top: 18px;
    margin-bottom: 10px;
    color: #111;
}
h2 {
    font-size: 12pt;
    margin-top: 14px;
    margin-bottom: 6px;
    color: #333;
}
p {
    margin: 0 0 8px 0;
    text-align: justify;
}
blockquote {
    border-left: 3px solid #888;
    margin: 10px 0;
    padding: 4px 12px;
    font-style: italic;
    color: #444;
}
figure {
    margin: 10px 0;
    text-align: center;
    page-break-inside: avoid;
}
figure img {
    max-width: 85%;
    max-height: 260px;
    object-fit: contain;
}
figcaption {
    font-size: 8.5pt;
    color: #666;
    margin-top: 4px;
}
hr {
    border: none;
    border-top: 1px solid #ccc;
    margin: 16px 0;
}
.section-label {
    font-weight: bold;
    font-size: 11.5pt;
    margin: 12px 0 6px 0;
    page-break-after: avoid;
}
ol.vocab-list {
    padding-left: 20px;
    margin: 6px 0;
}
ol.vocab-list li {
    margin-bottom: 10px;
    page-break-inside: avoid;
}
.vocab-word {
    font-weight: bold;
}
.vocab-example {
    margin-top: 2px;
}
.vocab-zh {
    color: #444;
    padding-left: 16px;
}
.article-break {
    page-break-before: always;
}
.word-bank {
    border: 1px solid #999;
    background-color: #f9f9f9;
    padding: 8px 12px;
    margin: 8px 0 12px 0;
    font-weight: 500;
    line-height: 1.8;
}
ol.question-list {
    padding-left: 20px;
    margin: 6px 0;
}
ol.question-list li {
    margin-bottom: 8px;
}
.answer-section {
    page-break-before: always;
}
"""


def _esc(text: str) -> str:
    return html.escape(text, quote=True)


def build_worksheet_html(
    items: list[tuple[Worksheet, str, list[ArticleBlock] | None]],
    page_title: str | None = None,
    include_answers: bool = True,
    include_images: bool = True,
    shuffle_cloze: bool = True,
) -> str:
    """Render worksheets as print-ready A4 HTML.

    Args:
        items: Worksheet, fallback article text, and optional structured blocks.
        page_title: Optional heading above the article titles.
        include_answers: Include the teacher answer key when true.
        include_images: Include images from structured article blocks when true.
        shuffle_cloze: Reproducibly shuffle questions for multiple articles.

    Raises:
        ValueError: If items is empty.
    """
    if not items:
        raise ValueError("At least one article is required to export.")

    is_multi = len(items) > 1
    parts: list[str] = []

    if page_title:
        parts.append(f'<h1 class="page-title">{_esc(page_title)}</h1>')

    all_vocab_words: list[str] = []
    answer_parts: list[str] = []

    for idx, (worksheet, article_text, article_blocks) in enumerate(items, start=1):
        title_class = "article-title article-break" if idx > 1 else "article-title"
        parts.append(f'<h1 class="{title_class}">{_esc(worksheet.article_title)}</h1>')

        if article_blocks:
            for b in article_blocks:
                if b.type == "heading":
                    parts.append(f"<h2>{_esc(b.text)}</h2>")
                elif b.type == "image" and include_images and b.url.startswith("http"):
                    cap = f"<figcaption>{_esc(b.caption)}</figcaption>" if b.caption else ""
                    parts.append(f'<figure><img src="{_esc(b.url)}" alt="">{cap}</figure>')
                elif b.type == "quote" and b.text.strip():
                    parts.append(f"<blockquote>{_esc(b.text.strip())}</blockquote>")
                elif b.type == "paragraph" and b.text.strip():
                    parts.append(f"<p>{_esc(b.text.strip())}</p>")
        else:
            for para in article_text.split("\n"):
                cleaned = para.strip()
                if cleaned:
                    parts.append(f"<p>{_esc(cleaned)}</p>")

        parts.append("<hr>")

        parts.append('<ol class="vocab-list">')
        for item in worksheet.vocab_list:
            all_vocab_words.append(item.word)
            abbr_pos = display_pos(item.word, item.part_of_speech)
            if not abbr_pos:
                header_line = f'<span class="vocab-word">{_esc(item.word)}</span>&nbsp;&nbsp;{_esc(item.chinese_meaning)}'
            else:
                header_line = f'<span class="vocab-word">{_esc(item.word)}</span> ({_esc(abbr_pos)}) {_esc(item.chinese_meaning)}'

            example = clean_example(item.extra_example)

            parts.append(
                f"<li>"
                f"<div>{header_line}</div>"
                f'<div class="vocab-example">例：{_esc(example)}</div>'
                f'<div class="vocab-zh">{_esc(item.extra_example_zh)}</div>'
                f"</li>"
            )
        parts.append("</ol><hr>")

        parts.append('<div class="section-label">Q:</div>')
        parts.append('<ol class="question-list">')
        for rq in worksheet.reading_questions:
            parts.append(f"<li>{_esc(rq.question)}</li>")
        parts.append("</ol><hr>")

        ans_label = f"Article {idx} Q Answers (Verbatim Quotes):" if is_multi else "Q Answers (Verbatim Quotes):"
        answer_parts.append(f'<div class="section-label">{_esc(ans_label)}</div>')
        answer_parts.append('<ol class="question-list">')
        for rq in worksheet.reading_questions:
            answer_parts.append(f"<li>{_esc(rq.exact_quote_answer)}</li>")
        answer_parts.append("</ol>")

    cloze_list = combined_cloze([w for w, _, _ in items], shuffle=shuffle_cloze)

    blank_label = (
        "Blank (Please make appropriate word forms according to the meaning of the sentence):"
        if is_multi
        else "Blank:"
    )
    parts.append(f'<div class="section-label">{_esc(blank_label)}</div>')
    word_bank = " / ".join(sorted(all_vocab_words, key=str.lower))
    parts.append(f'<div class="word-bank">{_esc(word_bank)}</div>')

    parts.append('<ol class="question-list">')
    for cq in cloze_list:
        sentence = cq.sentence_with_blank.replace("______", "__________")
        parts.append(f"<li>{_esc(sentence)}</li>")
    parts.append("</ol>")

    if include_answers:
        answer_parts.append('<div class="section-label">Blank Answers:</div>')
        answer_parts.append('<ol class="question-list">')
        for cq in cloze_list:
            answer_parts.append(f"<li>{_esc(cq.answer)}</li>")
        answer_parts.append("</ol>")
        parts.append(
            '<div class="answer-section">'
            '<h1 class="article-title">Answer Key</h1>'
            + "\n".join(answer_parts)
            + "</div>"
        )

    body = "\n".join(parts)
    return (
        "<!DOCTYPE html><html lang='zh-Hant'><head><meta charset='utf-8'>"
        f"<style>{PDF_CSS}</style></head><body>{body}</body></html>"
    )


def export_combined_to_pdf_bytes(
    items: list[tuple[Worksheet, str, list[ArticleBlock] | None]],
    page_title: str | None = None,
    include_answers: bool = True,
    include_images: bool = True,
) -> bytes:
    """Render worksheets as PDF bytes for download.

    Args:
        items: Worksheet, fallback article text, and optional structured blocks.
        page_title: Optional heading above the article titles.
        include_answers: Include the teacher answer key when true.
        include_images: Include images from structured article blocks when true.

    Raises:
        ValueError: If items is empty.
    """
    html_str = build_worksheet_html(
        items=items,
        page_title=page_title,
        include_answers=include_answers,
        include_images=include_images,
    )
    return HTML(string=html_str).write_pdf()


def export_combined_to_pdf(
    items: list[tuple[Worksheet, str, list[ArticleBlock] | None]],
    output_path: str | Path,
    page_title: str | None = None,
    include_answers: bool = True,
    include_images: bool = True,
) -> Path:
    """Write a worksheet PDF, creating parent directories as needed.

    Args:
        items: Worksheet, fallback article text, and optional structured blocks.
        output_path: Destination file; an existing file is replaced.
        page_title: Optional heading above the article titles.
        include_answers: Include the teacher answer key when true.
        include_images: Include images from structured article blocks when true.

    Returns:
        The destination file path.

    Raises:
        ValueError: If items is empty.
    """
    pdf_bytes = export_combined_to_pdf_bytes(
        items=items,
        page_title=page_title,
        include_answers=include_answers,
        include_images=include_images,
    )
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pdf_bytes)
    return path
