import json
from pathlib import Path
from src.fetcher import (
    BBC_FEEDS,
    ExtractedArticle,
)
from src.generator import (
    load_learned_vocab,
    save_learned_vocab,
)
from src.notion_exporter import export_combined_to_notion
from src.workflow import _format_length_tag, recommend_articles, generate_batch


def select_articles() -> list[tuple[str, ExtractedArticle | None]]:
    """Prompt for BBC categories and article selections, or custom URLs.

    Returns:
        URL and optional cached extraction pairs in selection order.

    Raises:
        ValueError: If a selection is empty or invalid.
        RuntimeError: If no suitable articles are recommended.
    """
    categories = list(BBC_FEEDS.keys())
    print("\n=== English Worksheet Generator ===")
    print("0. Paste custom BBC article URL(s) directly")
    for idx, cat in enumerate(categories, start=1):
        print(f"{idx}. Browse BBC category: {cat}")

    choice = input("\nSelect option(s) (e.g., 1 or 1,2,4): ").strip()
    if choice == "0":
        raw_urls = input("Paste BBC article URL(s) (separate multiple with commas): ").strip()
        urls = [u.strip() for u in raw_urls.replace("\n", ",").split(",") if u.strip()]
        if not urls:
            raise ValueError("No URL provided.")
        return [(u, None) for u in urls]

    tokens = choice.replace(",", " ").split()
    selected_categories: list[str] = []
    for tok in tokens:
        if not tok.isdigit() or not (1 <= int(tok) <= len(categories)):
            raise ValueError(f"Invalid category selection: '{tok}'")
        cat = categories[int(tok) - 1]
        if cat not in selected_categories:
            selected_categories.append(cat)

    if not selected_categories:
        raise ValueError("No categories selected.")

    print(f"\nFetching & filtering GSAT-friendly articles from: {', '.join(selected_categories)}...")
    recommended = recommend_articles(selected_categories)
    if not recommended:
        raise RuntimeError("No suitable articles found. Try different categories.")

    print("\nRecommended Articles:")
    for idx, (article, reason, cached) in enumerate(recommended, start=1):
        length_tag = (
            _format_length_tag(len(cached.text.split()))
            if cached
            else "[Length unavailable]"
        )
        print(f"\n{idx}. {article.title}  {length_tag}")
        print(f"   Reason: {reason}")
        print(f"   URL: {article.url}")

    pick = input("\nSelect article number(s) (e.g., 1 or 1,3 for combined worksheet): ").strip()
    pick_tokens = pick.replace(",", " ").split()
    selected: list[tuple[str, ExtractedArticle | None]] = []
    seen_selected: set[str] = set()
    for tok in pick_tokens:
        if not tok.isdigit() or not (1 <= int(tok) <= len(recommended)):
            raise ValueError(f"Invalid article selection: '{tok}'")
        url = recommended[int(tok) - 1][0].url
        if url not in seen_selected:
            seen_selected.add(url)
            selected.append((url, recommended[int(tok) - 1][2]))

    if not selected:
        raise ValueError("No articles selected.")
    return selected


def _parse_vocab_counts(raw_input: str, num_articles: int, default_each: int) -> list[int]:
    """Parse either a single int (applied to all articles) or per-article counts (e.g., '7,3')."""
    if not raw_input:
        return [default_each] * num_articles

    parts = [p.strip() for p in raw_input.replace(",", " ").split() if p.strip()]
    if not all(p.isdigit() and int(p) > 0 for p in parts):
        raise ValueError(f"Invalid vocabulary count input: '{raw_input}'")

    counts = [int(p) for p in parts]
    if len(counts) == 1:
        return counts * num_articles
    if len(counts) != num_articles:
        raise ValueError(
            f"Expected 1 number or {num_articles} comma-separated numbers, got {len(counts)}."
        )
    return counts


def main() -> None:
    """Run article selection, worksheet generation, Notion export, and history prompts."""
    selected_articles = select_articles()
    num_articles = len(selected_articles)
    is_multi = num_articles > 1
    default_vocab = 5 if is_multi else 10

    prompt_hint = (
        f"\nTarget vocabulary count (e.g., '5' for all, or '7,3' per article) [default: {default_vocab}]: "
        if is_multi
        else f"\nTarget number of vocabulary items [default: {default_vocab}]: "
    )
    vocab_counts = _parse_vocab_counts(
        input(prompt_hint).strip(),
        num_articles=num_articles,
        default_each=default_vocab,
    )

    excluded_words = set(load_learned_vocab())
    print(f"Excluding {len(excluded_words)} previously learned words...")

    batch = generate_batch(
        selected_articles, vocab_counts, list(excluded_words),
        progress_callback=lambda done, total: print(f"[{done}/{total}] Worksheet generated."),
    )
    export_items = [
        (item.result.worksheet, item.article.text, item.article.blocks) for item in batch
    ]
    all_new_words = [word.word for item in batch for word in item.result.worksheet.vocab_list]
    for idx, item in enumerate(batch, start=1):
        if item.result.validation_errors:
            print(f"\nWARNING: Article {idx}: {item.result.worksheet.article_title} "
                  f"still has validation errors after {item.result.attempts} attempts. Please review:")
            for error in item.result.validation_errors:
                print(f"  - {error}")

    backup_path = Path("data/latest_worksheet.json")
    backup_data = (
        [w.model_dump() for w, _, _ in export_items]
        if is_multi
        else export_items[0][0].model_dump()
    )
    backup_path.write_text(
        json.dumps(backup_data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    custom_title: str | None = None
    if is_multi:
        custom_title = input(
            "\nEnter Notion page title (press Enter to leave blank): "
        ).strip()

    print("\nExporting to Notion...")
    notion_url = export_combined_to_notion(export_items, page_title=custom_title)
    print(f"\nSuccess! Notion page created:\n{notion_url}")

    # Human-in-the-loop: only record learned vocab after teacher review
    confirm = input(
        f"\nSave these {len(all_new_words)} words to learned_vocab.json? [y/N]: "
    ).strip().lower()
    if confirm == "y":
        save_learned_vocab(all_new_words)
        print("Saved! These words will be excluded in future worksheets.")
    else:
        print("Skipped saving to learned_vocab.json.")


if __name__ == "__main__":
    main()
