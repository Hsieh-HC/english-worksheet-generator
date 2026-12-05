import json
from pathlib import Path
from src.fetcher import (
    BBC_FEEDS,
    extract_article,
    fetch_rss_articles,
    filter_gsat_articles,
)
from src.generator import (
    enrich_vocab_with_gsat,
    generate_worksheet,
    load_learned_vocab,
    save_learned_vocab,
)
from src.notion_exporter import export_to_notion


def select_article_url() -> str:
    """Let the user pick one or multiple BBC categories (or paste a custom URL)."""
    categories = list(BBC_FEEDS.keys())
    print("\n=== BBC Reading Assistant ===")
    print("0. Paste a custom BBC article URL directly")
    for idx, cat in enumerate(categories, start=1):
        print(f"{idx}. Browse BBC category: {cat}")

    choice = input("\nSelect option(s) (e.g., 1 or 1,2,4): ").strip()
    if choice == "0":
        return input("Paste BBC article URL: ").strip()

    # Parse multi-select input separated by commas or spaces
    tokens = [t for t in choice.replace(",", " ").split() if t]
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
    raw_articles = []
    seen_urls: set[str] = set()
    per_cat_limit = 15 if len(selected_categories) == 1 else 8

    for cat in selected_categories:
        for art in fetch_rss_articles(category=cat, limit=per_cat_limit):
            if art.url not in seen_urls:
                seen_urls.add(art.url)
                raw_articles.append(art)

    recommended = filter_gsat_articles(raw_articles, top_k=5)
    if not recommended:
        raise RuntimeError("No suitable articles found. Try different categories.")

    print("\nRecommended Articles:")
    for idx, (article, reason) in enumerate(recommended, start=1):
        print(f"\n{idx}. {article.title}")
        print(f"   Reason: {reason}")
        print(f"   URL: {article.url}")

    pick = input("\nSelect an article number to generate worksheet: ").strip()
    if not pick.isdigit() or not (1 <= int(pick) <= len(recommended)):
        raise ValueError("Invalid article selection.")

    return recommended[int(pick) - 1][0].url


def main() -> None:
    url = select_article_url()

    print("\nExtracting article blocks (text, headings, images)...")
    extracted = extract_article(url)
    article_text = extracted.text
    img_count = sum(1 for b in extracted.blocks if b.type == "image")
    print(f"Extracted {len(article_text.split())} words and {img_count} image(s).")

    vocab_input = input("Target number of vocabulary items [default: 10]: ").strip()
    target_vocab = int(vocab_input) if vocab_input.isdigit() else 10

    learned_words = load_learned_vocab()
    print(f"Excluding {len(learned_words)} previously learned words...")

    worksheet = generate_worksheet(
        article_text=article_text,
        target_vocab_count=target_vocab,
        excluded_words=learned_words,
    )
    worksheet = enrich_vocab_with_gsat(worksheet)
    if extracted.title:
        worksheet.article_title = extracted.title

    # Save local JSON backup
    backup_path = Path("data/latest_worksheet.json")
    backup_path.write_text(
        json.dumps(worksheet.model_dump(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("\nExporting to Notion...")
    notion_url = export_to_notion(
        worksheet,
        article_text,
        article_blocks=extracted.blocks,
    )
    print(f"\nSuccess! Notion page created:\n{notion_url}")

    # Human-in-the-loop: only record learned vocab after teacher review
    confirm = input(
        f"\nSave these {len(worksheet.vocab_list)} words to learned_vocab.json? [y/N]: "
    ).strip().lower()
    if confirm == "y":
        new_words = [item.word for item in worksheet.vocab_list]
        save_learned_vocab(new_words)
        print("Saved! These words will be excluded in future worksheets.")
    else:
        print("Skipped saving to learned_vocab.json.")


if __name__ == "__main__":
    main()