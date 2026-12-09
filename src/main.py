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
from src.notion_exporter import export_combined_to_notion


def select_article_urls() -> list[str]:
    """Let the user pick one or multiple BBC articles (or paste custom URLs)."""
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
        return urls

    # Parse multi-select input separated by commas or spaces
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

    pick = input("\nSelect article number(s) (e.g., 1 or 1,3 for combined worksheet): ").strip()
    pick_tokens = pick.replace(",", " ").split()
    selected_urls: list[str] = []
    for tok in pick_tokens:
        if not tok.isdigit() or not (1 <= int(tok) <= len(recommended)):
            raise ValueError(f"Invalid article selection: '{tok}'")
        url = recommended[int(tok) - 1][0].url
        if url not in selected_urls:
            selected_urls.append(url)

    if not selected_urls:
        raise ValueError("No articles selected.")
    return selected_urls


def main() -> None:
    urls = select_article_urls()
    is_multi = len(urls) > 1
    default_vocab = 5 if is_multi else 10

    vocab_input = input(
        f"\nTarget number of vocabulary items PER article [default: {default_vocab}]: "
    ).strip()
    target_vocab = int(vocab_input) if vocab_input.isdigit() else default_vocab

    excluded_words = set(load_learned_vocab())
    print(f"Excluding {len(excluded_words)} previously learned words...")

    export_items = []
    all_new_words: list[str] = []

    for idx, url in enumerate(urls, start=1):
        print(f"\n[{idx}/{len(urls)}] Extracting article blocks (text, headings, images)...")
        extracted = extract_article(url)
        article_text = extracted.text
        img_count = sum(1 for b in extracted.blocks if b.type == "image")
        print(f"Extracted {len(article_text.split())} words and {img_count} image(s).")

        print(f"[{idx}/{len(urls)}] Generating worksheet...")
        worksheet = generate_worksheet(
            article_text=article_text,
            target_vocab_count=target_vocab,
            excluded_words=list(excluded_words),
        )
        worksheet = enrich_vocab_with_gsat(worksheet)
        if extracted.title:
            worksheet.article_title = extracted.title

        # Prevent subsequent articles from selecting the same vocabulary words
        current_words = [item.word for item in worksheet.vocab_list]
        all_new_words.extend(current_words)
        excluded_words.update(w.lower() for w in current_words)

        export_items.append((worksheet, article_text, extracted.blocks))

    # Save local JSON backup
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

    # Ask user for a custom title for the Notion page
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