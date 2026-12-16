from src.analyzer import lemmatize_word, lookup_gsat_level

SAMPLE_DB = {
    "characterize": "Level 5",
    "gauge": "Level 5",
    "ambitious": "Level 4",
}


def test_lemmatize_ing_form():
    """Verify that present participles are converted to base form."""
    assert lemmatize_word("characterising") == "characterise"
    assert lemmatize_word("gauging") == "gauge"


def test_lookup_uk_spelling_matches_us_gsat():
    """Verify UK spelling (characterising) correctly matches US GSAT entry (characterize)."""
    assert lookup_gsat_level("characterising", SAMPLE_DB) == "Level 5"
    assert lookup_gsat_level("ambitious", SAMPLE_DB) == "Level 4"


def test_lookup_outside_gsat():
    """Verify words not in the GSAT list are clearly labeled."""
    assert lookup_gsat_level("caveat", SAMPLE_DB) == "Outside GSAT (課外補充)"

def test_real_gsat_vocab_lookup():
    from src.analyzer import load_gsat_vocab, lookup_gsat_level

    vocab = load_gsat_vocab()
    assert len(vocab) > 5000
    assert lookup_gsat_level("apple", vocab) == "Level 1"
    assert lookup_gsat_level("abandon", vocab) == "Level 4"

def test_extract_priority_candidates():
    from src.analyzer import extract_priority_candidates

    sample_db = {
        "apple": "Level 1",
        "abandon": "Level 4",
        "ambitious": "Level 4",
        "allocate": "Level 5",
        "accurate": "Level 3",
    }
    article = (
        "The ambitious team decided to allocate funds for an accurate apple study, "
        "and never abandon the project."
    )
    candidates = extract_priority_candidates(
        article, sample_db, learned_vocab={"ambitious"}
    )

    # Levels 4 & 5 should precede Level 3 and should not include Level 1 words or words already learned.
    assert candidates == [
        "allocate (Level 5)",
        "abandon (Level 4)",
        "accurate (Level 3)",
    ]


def test_difficulty_unique_lemmas_and_spelling(monkeypatch):
    from src import analyzer
    monkeypatch.setattr(analyzer, "load_gsat_vocab", lambda: {
        "cat": "Level 4", "characterize": "Level 5", "dog": "Level 6",
    })
    result = analyzer.analyze_article_difficulty("Cats and cats characterise dogs. 123!")
    assert result == {"l4_6_count": 3, "l4_6_ratio": 0.75, "difficulty": "Challenging"}


def test_difficulty_thresholds_and_empty_text(monkeypatch):
    from types import SimpleNamespace
    from src import analyzer
    monkeypatch.setattr(analyzer, "load_gsat_vocab", lambda: {"hard": "Level 4"})
    for count, total, label in [(0, 0, "Easy"), (0, 10, "Easy"),
                                (1, 11, "Easy"), (1, 10, "Moderate"),
                                (4, 25, "Moderate"), (1, 6, "Challenging")]:
        vocab = {f"word{i}": "Level 4" for i in range(count)}
        monkeypatch.setattr(analyzer, "load_gsat_vocab", lambda: vocab)
        monkeypatch.setattr(analyzer, "nlp", lambda text: [
            SimpleNamespace(lemma_=f"word{i}", is_alpha=True) for i in range(total)
        ])
        result = analyzer.analyze_article_difficulty("test")
        assert result["l4_6_count"] == count
        assert result["l4_6_ratio"] == (count / total if total else 0)
        assert result["difficulty"] == label


def test_difficulty_no_words(monkeypatch):
    from src import analyzer
    monkeypatch.setattr(analyzer, "load_gsat_vocab", lambda: SAMPLE_DB)
    for text in ("", "123 ... !"):
        assert analyzer.analyze_article_difficulty(text) == {
            "l4_6_count": 0, "l4_6_ratio": 0.0, "difficulty": "Easy",
        }
