import json
import re
from pathlib import Path
from pypdf import PdfReader

PDF_PATH = Path("data/ceec_vocab.pdf")
OUTPUT_PATH = Path("data/gsat_vocab.json")

POS_TOKEN = r"\(?(?:n|v|adj|adv|prep|conj|pron|art|aux|det|interj|num|modal)\.?\s*\)?"
ENTRY_PATTERN = re.compile(
    rf"(?P<word>[A-Za-z][A-Za-z0-9'\-\./()]*(?:\s*\([A-Za-z,\s]+\))?)\s+"
    rf"(?P<pos>{POS_TOKEN}(?:/{POS_TOKEN})*)\s+"
    rf"(?P<level>[1-6])(?=\s|$)"
)


def expand_variants(raw_word: str) -> list[str]:
    """Expand slash variants and parenthesized forms like agree(ment) or shoe(s)."""
    results: list[str] = []
    # Handle pronoun lists like "he (him, his, himself)" -> keep base word
    if "(" in raw_word and "," in raw_word:
        raw_word = raw_word.split("(", 1)[0].strip()

    for part in raw_word.split("/"):
        part = part.strip()
        if not part:
            continue

        m = re.match(r"^([A-Za-z'\-\.]+)\(([A-Za-z]+)\)$", part)
        if m:
            base, inner = m.group(1), m.group(2)
            results.append(base.lower())
            if inner.lower() in ("ment", "ism"):
                results.append((base + inner).lower())
            elif inner.lower() != "s":
                # e.g., argue(argument) -> argue, argument
                results.append(inner.lower())
        else:
            cleaned = re.sub(r"[^A-Za-z'\-\.]", "", part).lower()
            if cleaned:
                results.append(cleaned)

    return results


def build_vocab_dict(pdf_path: Path) -> dict[str, str]:
    reader = PdfReader(str(pdf_path))
    vocab: dict[str, str] = {}
    in_alpha_section = False

    for page_idx, page in enumerate(reader.pages):
        # Skip cover, TOC, and preface pages
        if page_idx < 15:
            continue

        raw_text = page.extract_text() or ""

        # Start when we reach the alphabetical section ("依字母排序")
        if not in_alpha_section:
            if "依字母排序" in raw_text:
                in_alpha_section = True
            else:
                continue

        # Stop when we reach the appendix ("附錄")
        if "附錄" in raw_text and "Cardinal Numbers" in raw_text:
            break

        # Remove headers, single-letter section titles, and 2-3 digit page numbers
        cleaned_lines: list[str] = []
        for line in raw_text.splitlines():
            s = line.strip()
            if not s or s in ("高中英文參考詞彙表", "依字母排序"):
                continue
            if re.fullmatch(r"[A-Z]", s) or re.fullmatch(r"\d{2,3}", s):
                continue
            cleaned_lines.append(s)

        # Merge wrapped lines and fix line-broken slashes (e.g. "chairperson/\nchairman")
        page_text = " ".join(cleaned_lines)
        page_text = re.sub(r"/\s+", "/", page_text)

        for match in ENTRY_PATTERN.finditer(page_text):
            level = f"Level {match.group('level')}"
            for word in expand_variants(match.group("word")):
                if word not in vocab:
                    vocab[word] = level

    return dict(sorted(vocab.items()))


if __name__ == "__main__":
    if not PDF_PATH.exists():
        raise FileNotFoundError(f"Please place the CEEC PDF at {PDF_PATH} first.")

    vocab_db = build_vocab_dict(PDF_PATH)
    OUTPUT_PATH.write_text(
        json.dumps(vocab_db, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    counts: dict[str, int] = {}
    for lvl in vocab_db.values():
        counts[lvl] = counts.get(lvl, 0) + 1

    print(f"Total words parsed: {len(vocab_db)}")
    for lvl in sorted(counts):
        print(f"  {lvl}: {counts[lvl]} words")