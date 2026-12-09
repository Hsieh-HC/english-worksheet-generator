import os
import re
import random
from dotenv import load_dotenv
from notion_client import Client
from src.models import Worksheet
from src.fetcher import ArticleBlock

load_dotenv()
NOTION_TEXT_LIMIT = 2000


def _heading(level: int, text: str) -> dict:
    key = f"heading_{level}"
    return {
        "object": "block",
        "type": key,
        key: {"rich_text": [{"type": "text", "text": {"content": text}}]},
    }


def _split_text_chunks(text: str, limit: int = NOTION_TEXT_LIMIT) -> list[str]:
    """Split text into chunks within Notion's 2000-character rich_text limit."""
    if not text:
        return []
    return [text[i : i + limit] for i in range(0, len(text), limit)]


def _build_rich_text(
    text: str,
    bold: bool = False,
    italic: bool = False,
) -> list[dict]:
    """Build a Notion rich_text list without truncating strings over 2000 chars."""
    annotations: dict[str, bool] = {}
    if bold:
        annotations["bold"] = True
    if italic:
        annotations["italic"] = True

    rich_text: list[dict] = []
    for chunk in _split_text_chunks(text):
        item: dict = {"type": "text", "text": {"content": chunk}}
        if annotations:
            item["annotations"] = annotations
        rich_text.append(item)
    return rich_text


def _paragraph(text: str, bold: bool = False) -> dict:
    return {
        "object": "block",
        "type": "paragraph",
        "paragraph": {
            "rich_text": _build_rich_text(text, bold=bold)
        },
    }


def _numbered(text: str) -> dict:
    return {
        "object": "block",
        "type": "numbered_list_item",
        "numbered_list_item": {
            "rich_text": _build_rich_text(text)
        },
    }


def _divider() -> dict:
    return {"object": "block", "type": "divider", "divider": {}}

def _image(url: str, caption: str = "") -> dict:
    image_block: dict = {
        "type": "external",
        "external": {"url": url},
    }
    if caption:
        image_block["caption"] = _build_rich_text(caption)
    return {"object": "block", "type": "image", "image": image_block}

def _quote(text: str) -> dict:
    return {
        "object": "block",
        "type": "quote",
        "quote": {
            "rich_text": _build_rich_text(text, italic=True)
        },
    }

def _abbreviate_pos(pos: str) -> str:
    """Deterministically normalize part of speech to standard abbreviations."""
    p = pos.strip().lower()
    mapping = {
        "noun": "n.",
        "verb": "v.",
        "adjective": "adj.",
        "adverb": "adv.",
        "preposition": "prep.",
        "conjunction": "conj.",
        "phrase": "phr.",
        "idiom": "phr.",
    }
    for full, abbr in mapping.items():
        if p.startswith(full):
            return abbr
    return pos.strip()


def export_combined_to_notion(
    items: list[tuple[Worksheet, str, list[ArticleBlock] | None]],
    page_title: str | None = None,
) -> str:
    """Create a Notion page for one or multiple articles with a mixed cloze test."""
    if not items:
        raise ValueError("At least one article is required to export.")

    api_key = os.getenv("NOTION_API_KEY")
    parent_page_id = os.getenv("NOTION_PAGE_ID")
    if not api_key or not parent_page_id:
        raise ValueError("Missing NOTION_API_KEY or NOTION_PAGE_ID in .env file.")

    notion = Client(auth=api_key)
    blocks: list[dict] = []
    is_multi = len(items) > 1

    all_vocab_words: list[str] = []
    all_cloze_questions = []
    answer_children: list[dict] = []

    for idx, (worksheet, article_text, article_blocks) in enumerate(items, start=1):
        # Add an article header when combining multiple articles
        if is_multi:
            blocks.append(_heading(1, f"{worksheet.article_title}"))

        # 1. Full Article
        if article_blocks:
            for b in article_blocks:
                if b.type == "heading":
                    blocks.append(_heading(2, b.text))
                elif b.type == "image" and b.url.startswith("http"):
                    blocks.append(_image(b.url, b.caption))
                elif b.type == "quote" and b.text.strip():
                    blocks.append(_quote(b.text.strip()))
                elif b.type == "paragraph" and b.text.strip():
                    blocks.append(_paragraph(b.text.strip()))
        else:
            for para in article_text.split("\n"):
                cleaned = para.strip()
                if cleaned:
                    blocks.append(_paragraph(cleaned))

        blocks.append(_divider())

        # 2. Vocabulary List
        for item in worksheet.vocab_list:
            all_vocab_words.append(item.word)
            abbr_pos = _abbreviate_pos(item.part_of_speech)
            if abbr_pos == "phr." or " " in item.word.strip():
                header_line = f"{item.word}    {item.chinese_meaning}"
            else:
                header_line = f"{item.word} ({abbr_pos}) {item.chinese_meaning}"

            clean_example = re.sub(
                r"[\s_\-—:：(\（]*[\u4e00-\u9fff].*$",
                "",
                item.extra_example,
                flags=re.DOTALL,
            ).strip()

            vocab_text = (
                f"{header_line}\n"
                f"例：{clean_example}\n"
                f"\t{item.extra_example_zh}"
            )
            blocks.append(_numbered(vocab_text))

        blocks.append(_divider())

        # 3. Reading Questions
        q_label = f"Q:" if is_multi else "Q:"
        blocks.append(_paragraph(q_label, bold=True))
        for rq in worksheet.reading_questions:
            blocks.append(_numbered(rq.question))

        blocks.append(_divider())

        # Collect reading answers for the Answer Key
        ans_label = (
            f"Article {idx} Q Answers (Verbatim Quotes):"
            if is_multi
            else "Q Answers (Verbatim Quotes):"
        )
        answer_children.append(_paragraph(ans_label, bold=True))
        for rq in worksheet.reading_questions:
            answer_children.append(_numbered(rq.exact_quote_answer))

        # Collect cloze questions for the mixed test at the end
        all_cloze_questions.extend(worksheet.cloze_questions)

    # 4. Combined & Shuffled Vocabulary Cloze ("Blank:")
    if is_multi:
        random.shuffle(all_cloze_questions)

    blank_label = "Blank (Please make appropriate word forms according to the meaning of the sentence):" if is_multi else "Blank:"
    blocks.append(_paragraph(blank_label, bold=True))
    word_bank = " / ".join(sorted(all_vocab_words, key=str.lower))
    blocks.append(_paragraph(word_bank))
    for cq in all_cloze_questions:
        sentence = cq.sentence_with_blank.replace("______", "__________")
        blocks.append(_numbered(sentence))

    blocks.append(_divider())

    # 5. Teacher's Answer Key (Toggle block)
    answer_children.append(_paragraph("Blank Answers:", bold=True))
    for cq in all_cloze_questions:
        answer_children.append(_numbered(cq.answer))

    blocks.append(
        {
            "object": "block",
            "type": "toggle",
            "toggle": {
                "rich_text": [
                    {
                        "type": "text",
                        "text": {"content": "Answer Key (Click to expand)"},
                        "annotations": {"bold": True},
                    }
                ],
                "children": answer_children,
            },
        }
    )

    # Determine Notion page title (allow empty string to leave title blank)
    if page_title is not None:
        final_title = page_title
    elif is_multi:
        final_title = " + ".join(w.article_title for w, _, _ in items)
    else:
        final_title = items[0][0].article_title

    page = notion.pages.create(
        parent={"page_id": parent_page_id},
        properties={
            "title": {
                "title": _build_rich_text(final_title)
            }
        },
        children=blocks[:100],
    )

    page_id = page["id"]
    for i in range(100, len(blocks), 100):
        notion.blocks.children.append(block_id=page_id, children=blocks[i : i + 100])

    return page["url"]


def export_to_notion(
    worksheet: Worksheet,
    article_text: str,
    article_blocks: list[ArticleBlock] | None = None,
) -> str:
    """Create a single-article Notion page (wrapper around export_combined_to_notion)."""
    return export_combined_to_notion([(worksheet, article_text, article_blocks)])