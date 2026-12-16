from unittest.mock import Mock

from src import workflow
from src.fetcher import ExtractedArticle
from src.generator import GenerationResult


def test_batch_excludes_vocabulary_from_previous_articles(export_items, monkeypatch):
    reports = [GenerationResult(ws, [], 1) for ws, _, _ in export_items]
    reports[0].validation_errors = ["Please review"]
    generate = Mock(side_effect=reports)
    monkeypatch.setattr(workflow, "generate_worksheet_with_report", generate)
    monkeypatch.setattr(workflow, "enrich_vocab_with_gsat", lambda ws: ws)
    extract = Mock(return_value=ExtractedArticle("Second", "Second body", []))
    monkeypatch.setattr(workflow, "extract_article", extract)
    progress = Mock()
    learned = ["KNOWN"]
    batch = workflow.generate_batch(
        [("first", ExtractedArticle("First", "First body", [])), ("second", None)],
        [7, 3], learned, progress,
    )
    assert generate.call_args_list[0].kwargs == {
        "article_text": "First body", "target_vocab_count": 7, "excluded_words": ["known"],
    }
    assert generate.call_args_list[1].kwargs == {
        "article_text": "Second body", "target_vocab_count": 3, "excluded_words": ["boost", "known"],
    }
    assert learned == ["KNOWN"]
    extract.assert_called_once_with("second")
    assert [call.args for call in progress.call_args_list] == [(1, 2), (2, 2)]
    assert batch[0].result.validation_errors == ["Please review"]
    assert batch[1].result.worksheet.article_title == "Second"


def test_recommend_excludes_urls_and_deduplicates(monkeypatch):
    from src.fetcher import ArticleEntry
    articles = [ArticleEntry(str(i), f"url{i}", "", "") for i in range(3)]
    fetch = Mock(return_value=articles)
    select = Mock(return_value=[(articles[1], "reason")])
    cached = ExtractedArticle("Title", "Body", [])
    prefetch = Mock(return_value={"url1": cached})
    monkeypatch.setattr(workflow, "fetch_rss_articles", fetch)
    monkeypatch.setattr(workflow, "filter_gsat_articles", select)
    monkeypatch.setattr(workflow, "_prefetch_articles", prefetch)
    excluded = {"url0"}
    assert workflow.recommend_articles(["earth", "science"], excluded, top_k=1) == [
        (articles[1], "reason", cached),
    ]
    select.assert_called_once_with(articles[1:], top_k=1)
    assert [call.kwargs for call in fetch.call_args_list] == [
        {"category": "earth", "limit": 12}, {"category": "science", "limit": 12},
    ]
    prefetch.assert_called_once_with(["url1"])
    assert excluded == {"url0"}


def test_recommend_exhausted_skips_filter_and_extraction(monkeypatch):
    from src.fetcher import ArticleEntry
    fetch = Mock(return_value=[ArticleEntry("Title", "seen", "", "")])
    select, prefetch = Mock(), Mock()
    monkeypatch.setattr(workflow, "fetch_rss_articles", fetch)
    monkeypatch.setattr(workflow, "filter_gsat_articles", select)
    monkeypatch.setattr(workflow, "_prefetch_articles", prefetch)
    assert workflow.recommend_articles(["earth"], {"seen"}) == []
    fetch.assert_called_once_with(category="earth", limit=25)
    select.assert_not_called()
    prefetch.assert_not_called()


def test_recommend_defaults(monkeypatch):
    from src.fetcher import ArticleEntry
    article = ArticleEntry("Title", "url", "", "")
    monkeypatch.setattr(workflow, "fetch_rss_articles", Mock(return_value=[article]))
    select = Mock(return_value=[(article, "reason")])
    monkeypatch.setattr(workflow, "filter_gsat_articles", select)
    monkeypatch.setattr(workflow, "_prefetch_articles", Mock(return_value={}))
    assert workflow.recommend_articles(["earth"]) == [(article, "reason", None)]
    select.assert_called_once_with([article], top_k=5)


def test_article_badge(monkeypatch):
    monkeypatch.setattr(workflow, "analyze_article_difficulty", lambda text: {
        "difficulty": "Moderate", "l4_6_count": 34,
    })
    article = ExtractedArticle("Title", "word " * 1511, [])
    assert workflow.format_article_badge(article) == "[Long · 1,511 words · Moderate · 34 GSAT L4-6]"
