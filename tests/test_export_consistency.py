import random
from unittest.mock import MagicMock

from lxml import html
import pytest

from src.export_utils import combined_cloze, display_pos, clean_example
from src.notion_exporter import export_combined_to_notion, _heading
from src.pdf_exporter import build_worksheet_html, export_combined_to_pdf_bytes
from src.fetcher import ArticleBlock


def rich_text(block):
    return "".join(x["text"]["content"] for x in block[block["type"]].get("rich_text", []))


def test_two_articles_have_identical_questions_and_answers_in_all_exports(export_items, monkeypatch):
    original = [ws.model_dump() for ws, _, _ in export_items]
    client = MagicMock()
    client.pages.create.return_value = {"id": "page", "url": "https://example.com/page"}
    monkeypatch.setattr("src.notion_exporter.Client", lambda **kwargs: client)
    monkeypatch.setenv("NOTION_API_KEY", "test")
    monkeypatch.setenv("NOTION_PAGE_ID", "parent")
    student = html.fromstring(build_worksheet_html(export_items, include_answers=False))
    random.random()  # unrelated randomness must not affect later exports
    teacher = html.fromstring(build_worksheet_html(export_items, include_answers=True))
    export_combined_to_notion(export_items)
    blocks = client.pages.create.call_args.kwargs["children"]
    blank_index = next(i for i, b in enumerate(blocks) if rich_text(b).startswith("Blank ("))
    notion_questions = [rich_text(b) for b in blocks[blank_index + 2:] if b["type"] == "numbered_list_item"]
    answer_blocks = blocks[-1]["toggle"]["children"]
    answer_index = next(i for i, b in enumerate(answer_blocks) if rich_text(b) == "Blank Answers:")
    notion_answers = [rich_text(b) for b in answer_blocks[answer_index + 1:]]
    student_questions = student.xpath('//body/ol[@class="question-list"][last()]/li/text()')
    teacher_questions = teacher.xpath('//body/ol[@class="question-list"][last()]/li/text()')
    teacher_answers = teacher.xpath('//div[@class="answer-section"]/ol[last()]/li/text()')
    expected = combined_cloze([ws for ws, _, _ in export_items])
    assert student_questions == teacher_questions == notion_questions == [q.sentence_with_blank.replace("______", "__________") for q in expected]
    assert teacher_answers == notion_answers == [q.answer for q in expected]
    assert not student.xpath('//div[@class="answer-section"]')
    assert [ws.model_dump() for ws, _, _ in export_items] == original


def test_shuffle_is_local_and_single_article_keeps_order(export_items):
    state = random.getstate()
    worksheets = [ws for ws, _, _ in export_items]
    combined_cloze(worksheets)
    assert random.getstate() == state
    assert combined_cloze(worksheets[:1]) == worksheets[0].cloze_questions
    assert combined_cloze(worksheets, shuffle=False) == [q for ws in worksheets for q in ws.cloze_questions]


def test_pdf_html_escapes_content_and_controls_images(export_items):
    ws = export_items[0][0]
    ws.article_title = '<script>alert("x")</script>'
    blocks = [ArticleBlock(type="paragraph", text="<b>Not markup</b>"),
              ArticleBlock(type="image", url='https://example.com/a.png?x="', caption="<caption>")]
    items = [(ws, "fallback", blocks)]
    document = html.fromstring(build_worksheet_html(items))
    assert not document.xpath('//script')
    assert document.xpath('//h1')[0].text == ws.article_title
    assert document.xpath('//p')[0].text == '<b>Not markup</b>'
    assert document.xpath('//img')[0].get('src') == blocks[1].url
    assert not html.fromstring(build_worksheet_html(items, include_images=False)).xpath('//img')
    assert "Article body." in build_worksheet_html(export_items)
    with pytest.raises(ValueError):
        build_worksheet_html([])


def test_pdf_bytes_delegates_rendering(export_items, monkeypatch):
    renderer = MagicMock()
    renderer.return_value.write_pdf.return_value = b"%PDF-test"
    monkeypatch.setattr("src.pdf_exporter.HTML", renderer)
    assert export_combined_to_pdf_bytes(export_items, include_answers=False) == b"%PDF-test"
    assert 'class="answer-section"' not in renderer.call_args.kwargs['string']


def test_shared_formatting_and_long_heading():
    assert display_pos("boost", "verb") == "v."
    assert display_pos("look up", "verb") == ""
    assert display_pos("example", "idiom") == ""
    assert clean_example("An example.（中文）") == "An example."
    text = "長" * 4500
    chunks = _heading(2, text)["heading_2"]["rich_text"]
    assert [len(c["text"]["content"]) for c in chunks] == [2000, 2000, 500]
    assert "".join(c["text"]["content"] for c in chunks) == text
