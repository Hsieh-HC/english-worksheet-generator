import os
import re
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


def export_to_notion(
    worksheet: Worksheet,
    article_text: str,
    article_blocks: list[ArticleBlock] | None = None,
) -> str:
    """Create a Notion page matching the teacher's custom worksheet format."""
    api_key = os.getenv("NOTION_API_KEY")
    parent_page_id = os.getenv("NOTION_PAGE_ID")
    if not api_key or not parent_page_id:
        raise ValueError("Missing NOTION_API_KEY or NOTION_PAGE_ID in .env file.")

    notion = Client(auth=api_key)
    blocks: list[dict] = []

    # 1. Full BBC Article (preserving headings, paragraphs, and all inline images + captions)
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

    # 2. Vocabulary List (Custom 3-line format per item)
    for item in worksheet.vocab_list:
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

    # 3. Reading Questions ("Q:")
    blocks.append(_paragraph("Q:", bold=True))
    for rq in worksheet.reading_questions:
        blocks.append(_numbered(rq.question))

    blocks.append(_divider())

    # 4. Vocabulary Cloze ("Blank:")
    blocks.append(_paragraph("Blank:", bold=True))
    word_bank = " / ".join(sorted(item.word for item in worksheet.vocab_list))
    blocks.append(_paragraph(word_bank))
    for cq in worksheet.cloze_questions:
        sentence = cq.sentence_with_blank.replace("______", "__________")
        blocks.append(_numbered(sentence))

    blocks.append(_divider())

    # 5. Teacher's Answer Key (Toggle block)
    answer_children: list[dict] = [_paragraph("Q Answers (Verbatim Quotes):", bold=True)]
    for rq in worksheet.reading_questions:
        answer_children.append(_numbered(rq.exact_quote_answer))

    answer_children.append(_paragraph("Blank Answers:", bold=True))
    for cq in worksheet.cloze_questions:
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

    page = notion.pages.create(
        parent={"page_id": parent_page_id},
        properties={
            "title": {
                "title": [{"type": "text", "text": {"content": worksheet.article_title}}]
            }
        },
        children=blocks[:100],
    )

    page_id = page["id"]
    for i in range(100, len(blocks), 100):
        notion.blocks.children.append(block_id=page_id, children=blocks[i : i + 100])

    return page["url"]