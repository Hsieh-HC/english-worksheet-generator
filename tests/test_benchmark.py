from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from scripts import benchmark


def setup_mocks(monkeypatch, results):
    monkeypatch.setattr(benchmark, 'extract_article', Mock(return_value=SimpleNamespace(title='A | title', text='text')))
    monkeypatch.setattr(benchmark, 'analyze_article_difficulty', lambda text: {'difficulty': 'Moderate'})
    generator = Mock(side_effect=results)
    monkeypatch.setattr(benchmark, 'generate_worksheet_with_report', generator)
    monkeypatch.setattr(benchmark, 'perf_counter', Mock(side_effect=[0, 2, 3, 7, 8, 14]))
    return generator


def test_statistics_and_options(monkeypatch, capsys):
    generator = setup_mocks(monkeypatch, [SimpleNamespace(attempts=a, validation_errors=e) for a, e in [(1, []), (2, []), (3, ['bad'])]])
    monkeypatch.setenv('OLLAMA_MODEL', 'custom')
    benchmark.main(['--urls', 'a', 'b', 'c', '--vocab-count', '12', '--max-retries', '4'])
    output = capsys.readouterr().out
    for expected in ['Model: custom', 'Total articles: 3', 'First-pass rate: 33.3%', 'Final-pass rate: 66.7%', 'Average generation time (s): 4.00', r'A \| title', 'Moderate | 3 | 6.00 | Fail']:
        assert expected in output
    generator.assert_called_with(article_text='text', target_vocab_count=12, max_retries=4, model='custom')


def test_rss_skips_failed_extraction(monkeypatch, capsys):
    setup_mocks(monkeypatch, [SimpleNamespace(attempts=1, validation_errors=[])])
    monkeypatch.delenv('OLLAMA_MODEL', raising=False)
    fetch = Mock(return_value=[SimpleNamespace(url=u) for u in ['bad', 'good', 'unused']])
    monkeypatch.setattr(benchmark, 'fetch_rss_articles', fetch)
    benchmark.extract_article.side_effect = [ValueError('bad'), SimpleNamespace(title='Good', text='text')]
    benchmark.main(['--count', '1'])
    assert benchmark.extract_article.call_count == 2
    assert fetch.call_args.kwargs['category'] == 'earth'
    output = capsys.readouterr().out
    assert 'Model: gemma4:e4b' in output
    assert 'First-pass rate: 100.0%' in output


def test_empty_feed(monkeypatch, capsys):
    monkeypatch.setattr(benchmark, 'fetch_rss_articles', lambda **kwargs: [])
    benchmark.main([])
    captured = capsys.readouterr()
    assert 'Total articles: 0' in captured.out
    assert 'First-pass rate: N/A' in captured.out
    assert 'Only 0/5' in captured.err


def test_generation_error_counts_as_failure(monkeypatch, capsys):
    setup_mocks(monkeypatch, [RuntimeError('offline')])
    benchmark.main(['--urls', 'a'])
    output = capsys.readouterr().out
    assert 'Final-pass rate: 0.0%' in output
    assert 'N/A | 2.00 | Error' in output


@pytest.mark.parametrize('option', ['--count', '--vocab-count', '--max-retries'])
def test_invalid_counts(option):
    with pytest.raises(SystemExit):
        benchmark.main([option, '0'])
