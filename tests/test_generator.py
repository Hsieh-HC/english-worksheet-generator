from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src import generator


@pytest.mark.parametrize("errors,expected_errors,attempts", [
    ([["First failure"], []], [], 2),
    ([["First failure"], ["Final failure"]], ["Final failure"], 2),
    ([[]], [], 1),
])
def test_generation_report_retains_final_validation(export_items, monkeypatch, errors, expected_errors, attempts):
    worksheets = [export_items[0][0].model_copy(deep=True) for _ in errors]
    parse = Mock(side_effect=[
        SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=ws))])
        for ws in worksheets
    ])
    client = Mock()
    client.beta.chat.completions.parse = parse
    monkeypatch.setattr(generator, "OpenAI", Mock(return_value=client))
    monkeypatch.setattr(generator, "load_gsat_vocab", lambda: {})
    monkeypatch.setattr(generator, "extract_priority_candidates", lambda *args, **kwargs: [])
    monkeypatch.setattr(generator, "validate_worksheet", Mock(side_effect=errors))
    report = generator.generate_worksheet_with_report("Article body", max_retries=2)
    assert report.worksheet is worksheets[-1]
    assert report.validation_errors == expected_errors
    assert report.attempts == attempts
    assert parse.call_count == attempts


def test_legacy_generator_returns_worksheet(export_items, monkeypatch):
    worksheet = export_items[0][0]
    generate = Mock(return_value=generator.GenerationResult(worksheet, ["Warning"], 3))
    monkeypatch.setattr(generator, "generate_worksheet_with_report", generate)
    assert generator.generate_worksheet("Body", 5, ["known"], "test-model", 2) is worksheet
    generate.assert_called_once_with("Body", 5, ["known"], "test-model", 2)


@pytest.mark.parametrize("generate", [
    generator.generate_worksheet_with_report,
    generator.generate_worksheet,
])
@pytest.mark.parametrize("env_model,explicit_model,expected", [
    (None, None, "gemma4:e4b"),
    ("custom-model:latest", None, "custom-model:latest"),
    ("custom-model:latest", "explicit-model", "explicit-model"),
])
def test_generation_model_configuration(export_items, monkeypatch, generate, env_model, explicit_model, expected):
    if env_model is None:
        monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    else:
        monkeypatch.setenv("OLLAMA_MODEL", env_model)
    client = Mock()
    client.beta.chat.completions.parse.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(parsed=export_items[0][0]))]
    )
    monkeypatch.setattr(generator, "OpenAI", Mock(return_value=client))
    monkeypatch.setattr(generator, "load_gsat_vocab", lambda: {})
    monkeypatch.setattr(generator, "extract_priority_candidates", lambda *args, **kwargs: [])
    monkeypatch.setattr(generator, "validate_worksheet", lambda *args: [])

    generate("Article body", model=explicit_model)

    assert client.beta.chat.completions.parse.call_args.kwargs["model"] == expected
