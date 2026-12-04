import pytest
from src.fetcher import fetch_rss_articles, is_readable_article_url


def test_readable_article_url_filter():
    assert is_readable_article_url("https://www.bbc.com/news/articles/c1234567890o") is True
    assert is_readable_article_url("https://www.bbc.com/news/videos/c9876543210o") is False
    assert is_readable_article_url("https://www.bbc.com/news/live/c1111111111o") is False
    assert is_readable_article_url("") is False


def test_invalid_category_raises_value_error():
    with pytest.raises(ValueError, match="Unknown category"):
        fetch_rss_articles(category="invalid_topic")