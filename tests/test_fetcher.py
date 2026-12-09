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

@pytest.mark.parametrize("title", ["The science of reward", "Industrial innovation", "A warm day"])
def test_political_keywords_do_not_match_inside_words(title):
    from src.fetcher import is_non_political_topic
    assert is_non_political_topic(title, "")


@pytest.mark.parametrize("title", ["WAR breaks out", "A president speaks", "The prime minister", "A war-related report"])
def test_political_keywords_match_whole_words(title):
    from src.fetcher import is_non_political_topic
    assert not is_non_political_topic(title, "")


def test_filter_deduplicates_indices_and_enforces_limit(monkeypatch):
    from unittest.mock import MagicMock
    from src.fetcher import ArticleEntry, ArticleFilterResult, SelectedArticle, filter_gsat_articles
    client = MagicMock()
    client.beta.chat.completions.parse.return_value.choices[0].message.parsed = ArticleFilterResult(
        selected=[SelectedArticle(index=i, reason=str(i)) for i in (0, 2, 2, 99, 1, 3)]
    )
    monkeypatch.setattr("src.fetcher.OpenAI", lambda **kwargs: client)
    articles = [ArticleEntry(str(i), str(i), "", "") for i in range(3)]
    assert filter_gsat_articles(articles, top_k=2) == [(articles[1], "2"), (articles[0], "1")]
    client.reset_mock()
    assert filter_gsat_articles(articles, top_k=0) == []
    client.beta.chat.completions.parse.assert_not_called()


@pytest.mark.parametrize("env_model,explicit_model,expected", [
    (None, None, "gemma4:e4b"),
    ("custom-model:latest", None, "custom-model:latest"),
    ("custom-model:latest", "explicit-model", "explicit-model"),
])
def test_filter_model_configuration(monkeypatch, env_model, explicit_model, expected):
    from unittest.mock import MagicMock
    from src.fetcher import ArticleEntry, ArticleFilterResult, filter_gsat_articles

    if env_model is None:
        monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    else:
        monkeypatch.setenv("OLLAMA_MODEL", env_model)
    client = MagicMock()
    client.beta.chat.completions.parse.return_value.choices[0].message.parsed = ArticleFilterResult(selected=[])
    monkeypatch.setattr("src.fetcher.OpenAI", lambda **kwargs: client)

    filter_gsat_articles([ArticleEntry("Title", "https://example.com", "", "")], model=explicit_model)

    assert client.beta.chat.completions.parse.call_args.kwargs["model"] == expected
