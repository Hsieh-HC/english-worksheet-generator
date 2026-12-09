import os
from dotenv import load_dotenv
from notion_client import Client
from src.export_utils import display_pos, clean_example, combined_cloze
from src.models import Worksheet
from src.fetcher import ArticleBlock

load_dotenv()
NOTION_TEXT_LIMIT = 2000


def _heading(level: int, text: str) -> dict:
    key = f"heading_{level}"
    return {
        "object": "block",
        "type": key,
        key: {"rich_text": _build_rich_text(text)},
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

def export_combined_to_notion(
    items: list[tuple[Worksheet, str, list[ArticleBlock] | None]],
    page_title: str | None = None,
) -> str:
    """Create a Notion page with articles, vocabulary, questions, and an answer key.

    Args:
        items: Worksheet, fallback article text, and optional structured blocks.
        page_title: Explicit title, including an empty string for no title.
            None derives the title from the worksheets.

    Returns:
        The URL of the created Notion page.

    Raises:
        ValueError: If items is empty or Notion credentials are missing.
    """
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
    all_cloze_questions = combined_cloze([w for w, _, _ in items])
    answer_children: list[dict] = []

    for idx, (worksheet, article_text, article_blocks) in enumerate(items, start=1):
        if is_multi:
            blocks.append(_heading(1, f"{worksheet.article_title}"))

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

        for item in worksheet.vocab_list:
            all_vocab_words.append(item.word)
            abbr_pos = display_pos(item.word, item.part_of_speech)
            if not abbr_pos:
                header_line = f"{item.word}    {item.chinese_meaning}"
            else:
                header_line = f"{item.word} ({abbr_pos}) {item.chinese_meaning}"

            example = clean_example(item.extra_example)

            vocab_text = (
                f"{header_line}\n"
                f"例：{example}\n"
                f"\t{item.extra_example_zh}"
            )
            blocks.append(_numbered(vocab_text))

        blocks.append(_divider())

        blocks.append(_paragraph("Q:", bold=True))
        for rq in worksheet.reading_questions:
            blocks.append(_numbered(rq.question))

        blocks.append(_divider())

        ans_label = (
            f"Article {idx} Q Answers (Verbatim Quotes):"
            if is_multi
            else "Q Answers (Verbatim Quotes):"
        )
        answer_children.append(_paragraph(ans_label, bold=True))
        for rq in worksheet.reading_questions:
            answer_children.append(_numbered(rq.exact_quote_answer))

    blank_label = "Blank (Please make appropriate word forms according to the meaning of the sentence):" if is_multi else "Blank:"
    blocks.append(_paragraph(blank_label, bold=True))
    word_bank = " / ".join(sorted(all_vocab_words, key=str.lower))
    blocks.append(_paragraph(word_bank))
    for cq in all_cloze_questions:
        sentence = cq.sentence_with_blank.replace("______", "__________")
        blocks.append(_numbered(sentence))

    blocks.append(_divider())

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

    # Notion accepts at most 100 child blocks per request.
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
    """Create a Notion page for a single worksheet and return its URL.

    Args:
        worksheet: Worksheet to publish.
        article_text: Fallback text when structured blocks are absent.
        article_blocks: Optional article content in document order.

    Raises:
        ValueError: If Notion credentials are missing.
    """
    return export_combined_to_notion([(worksheet, article_text, article_blocks)])
