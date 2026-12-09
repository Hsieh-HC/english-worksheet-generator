from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from uuid import uuid4
from pydantic import ValidationError
import streamlit as st

from src.fetcher import (
    BBC_FEEDS,
    ExtractedArticle,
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
from src.models import Worksheet
from src.notion_exporter import export_combined_to_notion
from src.pdf_exporter import export_combined_to_pdf_bytes

st.set_page_config(page_title="BBC English Worksheet Generator", layout="wide")


def _prefetch_articles(urls: list[str]) -> dict[str, ExtractedArticle]:
    """Download and parse articles concurrently to display word counts."""
    results: dict[str, ExtractedArticle] = {}

    def _safe_extract(u: str) -> tuple[str, ExtractedArticle | None]:
        try:
            return u, extract_article(u)
        except Exception:
            return u, None

    with ThreadPoolExecutor(max_workers=5) as pool:
        for url, extracted in pool.map(_safe_extract, urls):
            if extracted is not None:
                results[url] = extracted
    return results


def _format_length_tag(word_count: int) -> str:
    if word_count < 650:
        tier = "Short"
    elif word_count < 1000:
        tier = "Medium"
    else:
        tier = "Long"
    return f"[{tier} · {word_count:,} words]"


def _sanitize_rows(rows: list[dict]) -> list[dict]:
    """Replace None values from newly added table rows with empty strings."""
    cleaned = []
    for row in rows:
        if not any(v for v in row.values()):
            continue
        cleaned.append({k: ("" if v is None else v) for k, v in row.items()})
    return cleaned


# Initialize session state
if "recommended" not in st.session_state:
    st.session_state.recommended = []  # list of (ArticleEntry, reason, ExtractedArticle | None)
if "generated_items" not in st.session_state:
    # list of dicts: {"worksheet_dict": dict, "article_text": str, "article_blocks": list}
    st.session_state.generated_items = []

if "generation_id" not in st.session_state:
    st.session_state.generation_id = uuid4().hex
if "recommendation_id" not in st.session_state:
    st.session_state.recommendation_id = uuid4().hex

st.title("BBC English Worksheet Generator")

# ==========================================
# Sidebar: Source Selection & Generation
# ==========================================
with st.sidebar:
    st.header("1. Select Articles")
    mode = st.radio("Source Mode", ["Browse BBC Categories", "Paste Custom URL(s)"])

    selected_targets: list[tuple[str, ExtractedArticle | None]] = []

    if mode == "Browse BBC Categories":
        categories = st.multiselect(
            "BBC Categories",
            options=list(BBC_FEEDS.keys()),
            default=["earth"],
        )
        if st.button("Fetch & Filter Articles", use_container_width=True):
            if not categories:
                st.warning("Please select at least one category.")
            else:
                with st.spinner("Fetching RSS feeds and filtering with Ollama..."):
                    raw_articles = []
                    seen_urls: set[str] = set()
                    per_cat_limit = 15 if len(categories) == 1 else 8
                    for cat in categories:
                        for art in fetch_rss_articles(category=cat, limit=per_cat_limit):
                            if art.url not in seen_urls:
                                seen_urls.add(art.url)
                                raw_articles.append(art)

                    rec = filter_gsat_articles(raw_articles, top_k=5)
                    prefetched = _prefetch_articles([a.url for a, _ in rec])
                    st.session_state.recommendation_id = uuid4().hex
                    st.session_state.recommended = [
                        (a, reason, prefetched.get(a.url)) for a, reason in rec
                    ]

        if st.session_state.recommended:
            st.subheader("Recommended")
            for idx, (art, reason, cached) in enumerate(st.session_state.recommended):
                length_tag = (
                    _format_length_tag(len(cached.text.split()))
                    if cached
                    else "[Length unavailable]"
                )
                checked = st.checkbox(
                    f"{art.title} {length_tag}",
                    key=f"pick_{st.session_state.recommendation_id}_{art.url}",
                    help=reason,
                )
                if checked:
                    selected_targets.append((art.url, cached))
    else:
        raw_urls = st.text_area(
            "BBC Article URL(s) (one per line or comma-separated)",
            height=120,
            placeholder="https://www.bbc.com/future/article/...",
        )
        urls = [u.strip() for u in raw_urls.replace(",", "\n").splitlines() if u.strip()]
        selected_targets = [(u, None) for u in urls]

    st.divider()
    st.header("2. Generate Worksheet")

    vocab_counts: list[int] = []
    if selected_targets:
        default_each = 5 if len(selected_targets) > 1 else 10
        for idx, (url, cached) in enumerate(selected_targets, start=1):
            label = f"Article {idx} vocab count"
            if cached and cached.title:
                label = f"Art. {idx} ({cached.title[:22]}...) vocab"
            count = st.number_input(
                label,
                min_value=1,
                max_value=25,
                value=default_each,
                key=f"vocab_cnt_{st.session_state.generation_id}_{idx}_{url}",
            )
            vocab_counts.append(int(count))

    if st.button("Generate Worksheet", type="primary", use_container_width=True):
        if not selected_targets:
            st.warning("Please select or paste at least one article.")
        else:
            excluded_words = set(load_learned_vocab())
            new_items = []
            progress = st.progress(0)

            for idx, ((url, cached), target_vocab) in enumerate(
                zip(selected_targets, vocab_counts), start=1
            ):
                with st.spinner(f"[{idx}/{len(selected_targets)}] Generating worksheet..."):
                    extracted = cached if cached is not None else extract_article(url)
                    worksheet = generate_worksheet(
                        article_text=extracted.text,
                        target_vocab_count=target_vocab,
                        excluded_words=list(excluded_words),
                    )
                    worksheet = enrich_vocab_with_gsat(worksheet)
                    if extracted.title:
                        worksheet.article_title = extracted.title

                    excluded_words.update(item.word.lower() for item in worksheet.vocab_list)
                    new_items.append(
                        {
                            "worksheet_dict": worksheet.model_dump(),
                            "article_text": extracted.text,
                            "article_blocks": extracted.blocks,
                        }
                    )
                progress.progress(idx / len(selected_targets))

            st.session_state.generated_items = new_items
            st.session_state.generation_id = uuid4().hex
            st.session_state.pop("pdf_bundle", None)
            st.success("Generation complete! You can review and edit below.")

# ==========================================
# Main Area: Live Editor & Export
# ==========================================
if not st.session_state.generated_items:
    st.info("Select one or more BBC articles in the left sidebar and click **Generate Worksheet** to begin.")
else:
    st.header("3. Review & Edit Content")
    st.caption("Edit cells directly, delete unwanted rows, or add new rows before exporting.")

    edited_export_items: list[tuple[Worksheet, str, list]] = []
    all_edited_words: list[str] = []
    has_edit_errors = False
    batch_id = st.session_state.generation_id

    for idx, entry in enumerate(st.session_state.generated_items):
        w_dict = entry["worksheet_dict"]
        with st.expander(f"Article {idx + 1}: {w_dict.get('article_title', '')}", expanded=True):
            new_title = st.text_input(
                "Article Title",
                value=w_dict.get("article_title", ""),
                key=f"title_{batch_id}_{idx}",
            )

            st.markdown("**Vocabulary List**")
            edited_vocab = st.data_editor(
                w_dict.get("vocab_list", []),
                num_rows="dynamic",
                use_container_width=True,
                key=f"vocab_editor_{batch_id}_{idx}",
            )

            st.markdown("**Reading Questions**")
            edited_reading = st.data_editor(
                w_dict.get("reading_questions", []),
                num_rows="dynamic",
                use_container_width=True,
                key=f"reading_editor_{batch_id}_{idx}",
            )

            st.markdown("**Cloze Questions (Blank)**")
            edited_cloze = st.data_editor(
                w_dict.get("cloze_questions", []),
                num_rows="dynamic",
                use_container_width=True,
                key=f"cloze_editor_{batch_id}_{idx}",
            )

            updated_dict = dict(w_dict)
            updated_dict["article_title"] = new_title
            updated_dict["vocab_list"] = _sanitize_rows(edited_vocab)
            updated_dict["reading_questions"] = _sanitize_rows(edited_reading)
            updated_dict["cloze_questions"] = _sanitize_rows(edited_cloze)

            try:
                ws_obj = Worksheet.model_validate(updated_dict)
            except ValidationError as exc:
                has_edit_errors = True
                for error in exc.errors():
                    location = ".".join(
                        f"row {part + 1}" if isinstance(part, int) else str(part)
                        for part in error["loc"]
                    )
                    st.error(f"Article {idx + 1} · {location}: {error['msg']}")
                continue
            all_edited_words.extend(item.word for item in ws_obj.vocab_list)
            edited_export_items.append(
                (ws_obj, entry["article_text"], entry["article_blocks"])
            )

    st.divider()
    st.header("4. Export")

    col_title, col_img = st.columns([3, 1])
    with col_title:
        custom_page_title = st.text_input(
            "Custom Page Title (optional; leave blank for multi-article untitled / single-article default)",
            value="",
            key=f"page_title_{batch_id}",
        )
    with col_img:
        include_images = st.checkbox("Include Images in PDF", value=True, key=f"images_{batch_id}")

    page_title_arg = custom_page_title.strip() if custom_page_title.strip() else (
        "" if len(edited_export_items) > 1 else None
    )

    if has_edit_errors:
        st.warning("Fix the field errors above before exporting or saving vocabulary. Reading Questions must contain exactly 3 rows.")

    # Keep only PDFs for the current edited content and export options.
    pdf_signature = sha256(repr((
        batch_id, edited_export_items, custom_page_title.strip(), include_images
    )).encode("utf-8")).hexdigest()
    bundle = st.session_state.get("pdf_bundle")
    if has_edit_errors or (bundle and bundle["signature"] != pdf_signature):
        st.session_state.pop("pdf_bundle", None)

    c1, c2, c3, c4 = st.columns(4)

    with c1:
        if st.button("Export to Notion", type="primary", use_container_width=True, disabled=has_edit_errors, key=f"notion_{batch_id}"):
            with st.spinner("Exporting to Notion..."):
                url = export_combined_to_notion(
                    edited_export_items,
                    page_title=page_title_arg,
                )
            st.success(f"Created! [Open Notion Page]({url})")

    with c2:
        if st.button("Generate PDFs", use_container_width=True, disabled=has_edit_errors, key=f"pdf_{batch_id}"):
            with st.spinner("Generating student and teacher PDFs..."):
                student_pdf = export_combined_to_pdf_bytes(
                    edited_export_items,
                    page_title=custom_page_title.strip() or None,
                    include_answers=False,
                    include_images=include_images,
                )
                teacher_pdf = export_combined_to_pdf_bytes(
                    edited_export_items,
                    page_title=custom_page_title.strip() or None,
                    include_answers=True,
                    include_images=include_images,
                )
                st.session_state.pdf_bundle = {
                    "signature": pdf_signature,
                    "student": student_pdf,
                    "teacher": teacher_pdf,
                }

    with c3:
        bundle = st.session_state.get("pdf_bundle")
        if bundle and not has_edit_errors:
            for edition in ("student", "teacher"):
                st.download_button(
                    f"Download {edition.title()} PDF",
                    data=bundle[edition],
                    file_name=f"worksheet_{edition}.pdf",
                    mime="application/pdf",
                    use_container_width=True,
                    key=f"download_{edition}_{batch_id}",
                )

    with c4:
        if st.button(
            f"Save {len(all_edited_words)} Vocab to History",
            use_container_width=True,
            disabled=has_edit_errors,
            key=f"history_{batch_id}",
        ):
            save_learned_vocab(all_edited_words)
            st.success("Saved to learned_vocab.json!")
