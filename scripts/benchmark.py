"""Batch benchmark using local Ollama; BBC retrieval requires network access."""
import argparse
from contextlib import redirect_stdout
import os
import sys
from time import perf_counter

from src.analyzer import analyze_article_difficulty
from src.fetcher import BBC_FEEDS, extract_article, fetch_rss_articles
from src.generator import generate_worksheet_with_report


def positive_int(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--urls", nargs="+")
    parser.add_argument("--category", choices=BBC_FEEDS, default="earth")
    parser.add_argument("--count", type=positive_int, default=5)
    parser.add_argument("--vocab-count", type=positive_int, default=10)
    parser.add_argument("--max-retries", type=positive_int, default=3,
                        help="Maximum total attempts, including the first (default: 3)")
    args = parser.parse_args(argv)
    model = os.getenv("OLLAMA_MODEL", "gemma4:e4b")
    rows = []
    first = final = 0
    with redirect_stdout(sys.stderr):
        urls = args.urls if args.urls else [
            entry.url for entry in fetch_rss_articles(category=args.category, limit=sys.maxsize)
        ]
        for url in dict.fromkeys(urls):
            try:
                article = extract_article(url)
            except Exception as exc:
                print(f"Skipping {url}: {exc}", file=sys.stderr)
                continue
            difficulty = analyze_article_difficulty(article.text)["difficulty"]
            start = perf_counter()
            try:
                result = generate_worksheet_with_report(
                    article_text=article.text, target_vocab_count=args.vocab_count,
                    max_retries=args.max_retries, model=model,
                )
                passed = not result.validation_errors
                first += passed and result.attempts == 1
                final += passed
                attempts = result.attempts
                status = "Pass" if passed else "Fail"
            except Exception as exc:
                print(f"Generation failed for {url}: {exc}", file=sys.stderr)
                attempts, status = "N/A", "Error"
            elapsed = perf_counter() - start
            rows.append((article.title or url, difficulty, attempts, elapsed, status))
            if not args.urls and len(rows) >= args.count:
                break
    total = len(rows)
    if not args.urls and total < args.count:
        print(f"Only {total}/{args.count} articles could be parsed.", file=sys.stderr)
    def rate(count):
        return f"{count / total:.1%}" if total else "N/A"
    average = f"{sum(row[3] for row in rows) / total:.2f}" if total else "N/A"
    print(f"# Benchmark\n\n- Model: {model}\n- Total articles: {total}\n"
          f"- First-pass rate: {rate(first)}\n- Final-pass rate: {rate(final)}\n"
          f"- Average generation time (s): {average}\n")
    print("| Article | Difficulty | Attempts | Time (s) | Final status |")
    print("| --- | --- | --- | --- | --- |")
    for title, difficulty, attempts, elapsed, status in rows:
        title = " ".join(title.split()).replace("|", "\\|")
        print(f"| {title} | {difficulty} | {attempts} | {elapsed:.2f} | {status} |")


if __name__ == "__main__":
    main()
