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
