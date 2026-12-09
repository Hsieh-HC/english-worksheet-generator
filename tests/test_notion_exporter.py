from src.notion_exporter import NOTION_TEXT_LIMIT, _build_rich_text


def test_build_rich_text_splits_long_text_without_truncation():
    long_text = "a" * 2000 + "b" * 2000 + "c" * 500
    rich_text = _build_rich_text(long_text)

    assert len(rich_text) == 3
    assert all(len(item["text"]["content"]) <= NOTION_TEXT_LIMIT for item in rich_text)
    reconstructed = "".join(item["text"]["content"] for item in rich_text)
    assert reconstructed == long_text
