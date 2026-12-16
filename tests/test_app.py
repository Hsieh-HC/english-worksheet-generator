from pathlib import Path
from unittest.mock import MagicMock

import pytest
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app.py"


def setup_app(export_items):
    app = AppTest.from_file(str(APP))
    app.session_state["generation_id"] = "batch1"
    app.session_state["generated_items"] = [
        {"worksheet_dict": ws.model_dump(), "article_text": text, "article_blocks": blocks or []}
        for ws, text, blocks in export_items
    ]
    return app


def test_pdf_only_generated_on_request_and_invalidated_after_edit(export_items, monkeypatch):
    pdf = MagicMock(return_value=b"%PDF-test")
    monkeypatch.setattr("src.pdf_exporter.export_combined_to_pdf_bytes", pdf)
    app = setup_app(export_items).run()
    assert not app.exception
    pdf.assert_not_called()
    app.button(key="pdf_batch1").click().run()
    assert not app.exception
    assert pdf.call_count == 2
    app.run()
    assert pdf.call_count == 2
    app.text_input(key="title_batch1_0").set_value("Edited title").run()
    assert not app.exception
    assert "pdf_bundle" not in app.session_state
    assert pdf.call_count == 2
    app.button(key="pdf_batch1").click().run()
    assert pdf.call_count == 4
    assert pdf.call_args.args[0][0][0].article_title == "Edited title"
    app.checkbox(key="images_batch1").uncheck().run()
    assert "pdf_bundle" not in app.session_state
    assert pdf.call_count == 4


@pytest.mark.parametrize("editor,field,deleted", [
    ("reading", "reading_questions", [0]),
    ("vocab", "vocab_list", [0]),
    ("cloze", "cloze_questions", [0, 1]),
])
def test_invalid_editor_rows_disable_exports_without_crashing(export_items, monkeypatch, editor, field, deleted):
    pdf = MagicMock()
    monkeypatch.setattr("src.pdf_exporter.export_combined_to_pdf_bytes", pdf)
    app = setup_app(export_items).run()
    app.session_state["pdf_bundle"] = {"signature": "old", "student": b"old", "teacher": b"old"}
    # Emulate data_editor deleting rows through its session-state representation.
    app.session_state[f"{editor}_editor_batch1_0"] = {
        "edited_rows": {}, "added_rows": [], "deleted_rows": deleted
    }
    app.run()
    assert not app.exception
    assert any(field in error.value for error in app.error)
    assert "pdf_bundle" not in app.session_state
    assert app.button(key="pdf_batch1").disabled
    assert app.button(key="notion_batch1").disabled
    assert app.button(key="history_batch1").disabled
    pdf.assert_not_called()
    app.session_state[f"{editor}_editor_batch1_0"] = {
        "edited_rows": {}, "added_rows": [], "deleted_rows": []
    }
    app.run()
    assert not app.exception
    assert not app.button(key="pdf_batch1").disabled


def test_new_generation_does_not_reuse_title_state(export_items, monkeypatch):
    from src.fetcher import ExtractedArticle
    from src.generator import GenerationResult
    monkeypatch.setattr("src.workflow.generate_worksheet_with_report", lambda **kwargs: GenerationResult(export_items[0][0].model_copy(deep=True), [], 1))
    monkeypatch.setattr("src.workflow.enrich_vocab_with_gsat", lambda ws: ws)
    monkeypatch.setattr("src.generator.load_learned_vocab", lambda: [])
    monkeypatch.setattr("src.workflow.extract_article", lambda url: ExtractedArticle("New article", "New body", []))
    pdf = MagicMock()
    monkeypatch.setattr("src.pdf_exporter.export_combined_to_pdf_bytes", pdf)
    app = setup_app(export_items).run()
    app.text_input(key="title_batch1_0").set_value("Old edit").run()
    app.radio[0].set_value("Paste Custom URL(s)").run()
    app.text_area[0].set_value("https://www.bbc.com/example").run()
    next(button for button in app.button if button.label == "Generate Worksheet").click().run()
    assert not app.exception
    batch = app.session_state["generation_id"]
    assert batch != "batch1"
    assert app.text_input(key=f"title_{batch}_0").value == "New article"
    pdf.assert_not_called()


def test_generation_validation_warnings_persist(export_items, monkeypatch):
    from src.fetcher import ExtractedArticle
    from src.generator import GenerationResult
    from src.workflow import BatchItem
    error = "Reading answer is not an exact quote."
    monkeypatch.setattr("src.workflow.generate_batch", lambda *args, **kwargs: [
        BatchItem(ExtractedArticle("Article", "Body", []),
                  GenerationResult(export_items[0][0], [error], 3))
    ])
    monkeypatch.setattr("src.generator.load_learned_vocab", lambda: [])
    app = AppTest.from_file(str(APP)).run()
    app.radio[0].set_value("Paste Custom URL(s)").run()
    app.text_area[0].set_value("https://www.bbc.com/example").run()
    next(button for button in app.button if button.label == "Generate Worksheet").click().run()
    assert not app.exception
    assert any("Generation complete with validation errors" in warning.value for warning in app.warning)
    assert not app.success
    assert app.session_state["generated_items"][0]["validation_errors"] == [error]
    assert error in app.expander[0].warning[0].value
    app.run()
    assert error in app.expander[0].warning[0].value


def test_recommendation_refresh_history_and_reset(monkeypatch):
    from src.fetcher import ArticleEntry, ExtractedArticle
    batches = [
        [(ArticleEntry(f"Article {i}", f"url{i}", "", ""), "Reason",
          ExtractedArticle("Title", "Cats sleep.", [])) for i in range(start, start + 5)]
        for start in (0, 5)
    ]
    calls = []

    def recommend(categories, excluded_urls=None):
        calls.append((list(categories), set(excluded_urls or ())))
        return [batches[0], batches[1], [], batches[0]][len(calls) - 1]

    monkeypatch.setattr("src.workflow.recommend_articles", recommend)
    app = AppTest.from_file(str(APP)).run()

    def click(label):
        next(button for button in app.button if button.label == label).click().run()
        assert not app.exception

    assert not any(button.label == "Refresh 5 More" for button in app.button)
    click("Fetch & Filter Articles")
    assert app.session_state["seen_recommended_urls"] == {f"url{i}" for i in range(5)}
    assert "GSAT L4-6]" in app.checkbox[0].label
    app.checkbox[0].check().run()
    click("Refresh 5 More")
    assert calls[-1] == (["earth"], {f"url{i}" for i in range(5)})
    assert app.session_state["seen_recommended_urls"] == {f"url{i}" for i in range(10)}
    assert all(not checkbox.value for checkbox in app.checkbox)
    click("Refresh 5 More")
    assert app.session_state["recommended"] == batches[1]
    assert any("No more new articles" in info.value for info in app.info)
    click("Fetch & Filter Articles")
    assert calls[-1] == (["earth"], set())
    assert app.session_state["seen_recommended_urls"] == {f"url{i}" for i in range(5)}
