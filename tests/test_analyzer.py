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