import pytest
from src.fetcher import fetch_rss_articles, is_readable_article_url
from src.fetcher import clean_article_text


def test_readable_article_url_filter():
    assert is_readable_article_url("https://www.bbc.com/news/articles/c1234567890o") is True
    assert is_readable_article_url("https://www.bbc.com/news/videos/c9876543210o") is False
    assert is_readable_article_url("https://www.bbc.com/news/live/c1111111111o") is False
    assert is_readable_article_url("") is False


def test_invalid_category_raises_value_error():
    with pytest.raises(ValueError, match="Unknown category"):
        fetch_rss_articles(category="invalid_topic")

def test_clean_article_text_removes_more_like_this_and_footer():
    raw = (
        "First paragraph of the article.\n\n"
        "More like this:\n\n"
        "- Parents weren't always this tired. What changed?\n\n"
        "- Dad brains: How fatherhood remakes the male mind\n\n"
        "Second paragraph of the article.\n\n"
        "--\n"
        "Follow us on Instagram and subscribe to our newsletter."
    )
    cleaned = clean_article_text(raw)
    assert "More like this" not in cleaned
    assert "Dad brains" not in cleaned
    assert "Follow us on Instagram" not in cleaned
    assert "First paragraph of the article." in cleaned
    assert "Second paragraph of the article." in cleaned