# English Worksheet Generator

![CI](https://github.com/Hsieh-HC/english-worksheet-generator/actions/workflows/ci.yml/badge.svg)

An automated, local-LLM-powered English reading worksheet generator tailored for Taiwan 11th-grade high school students preparing for the **GSAT (學測)** exam.

It fetches evergreen BBC articles, filters out politics and breaking news, generates structured vocabulary and reading comprehension worksheets via a self-correcting **Evaluator-Optimizer Agent Loop**, attaches official **Taiwan CEEC 6,000-word GSAT levels**, and provides a **Streamlit web editor** to export formatted lessons to **print-ready Student/Teacher PDFs** and **Notion**.

## Preview

### Interactive Web Dashboard (Streamlit)
![Streamlit Web UI](docs/images/ui_preview.png)

### Print-Ready A4 Worksheet Output (PDF)
<img src="docs/images/pdf_preview.png" alt="PDF Output Preview" width="600" />

## Architecture

```mermaid
flowchart LR
    A[BBC RSS / Custom URL] --> B[lxml & Trafilatura<br/>Clean Extraction]
    B --> C[Ollama LLM<br/>Structured Output]
    C --> D{Deterministic<br/>Validator}
    D -- Verbatim Fail<br/>(Max 3 Retries) --> C
    D -- Pass --> E[spaCy + CEEC 6k<br/>GSAT Level Tagging]
    E --> F[Streamlit Live Editor]
    F --> G[Student & Teacher PDFs]
    F --> H[Notion Page]
```

## Key Features

- Multi-Category BBC Fetcher & GSAT Topic Filter: Support `earth`, `culture`, `travel`, `science`, `technology`, `health`, `art`, `business`, and `world` feeds, automatically excluding politics, crime, and breaking news.

- Faithful Article Extraction: Preserve exact headlines, subheadings, pull quotes, and all inline images with captions while stripping "More like this" recommendations and footers.

- Validated Generation Loop: Use a rule-based Python validator to verify that every reading comprehension answer appears verbatim in the original article and ends with proper punctuation. If validation fails, specific error messages are sent back to the LLM to self-correct (up to 3 retries); if still failing, the last output is returned with visible warnings for manual review.

- Official Taiwan GSAT Vocabulary Tagging: Use `spaCy` lemmatization paired with a 6,140-word dictionary parsed from the official CEEC 108-curriculum vocabulary list (Levels 1–6).

- Web Live Editor & Multi-Article Merging: Combine multiple articles into a single worksheet, edit vocabulary, questions, and titles directly in the browser, and track learned vocabulary in `data/learned_vocab.json` only after teacher confirmation.

- Dual Export (A4 PDF & Notion): Generate separate **Student** and **Teacher (with Answer Key)** print-ready A4 PDFs via WeasyPrint, or export formatted lessons with collapsible answer toggles to Notion.

- **Article Difficulty & GSAT Density Scoring**: Use spaCy lemmatization and the GSAT word list to measure the Level 4–6 share of unique lemmas, label articles `Easy` / `Moderate` / `Challenging`, and show advanced GSAT word counts.

- **Batch Refresh (`Refresh 5 More`)**: Track recommended URLs in the sidebar and exclude duplicates when fetching the next batch.

## Prerequisites

- Python 3.11+

- Ollama running locally (defaults to `gemma4:e4b` via `ollama pull gemma4:e4b`; configurable via `OLLAMA_MODEL`)

- A Notion Internal Integration connected to a target parent page (optional, only required for Notion export)
## Setup

```bash
# 1. Install dependencies
pip install -r requirements.txt
python -m spacy download en_core_web_sm

# 2. Configure environment variables
cp .env.example .env
# Edit .env and fill in NOTION_API_KEY and NOTION_PAGE_ID (if using Notion export)
```

### Configuration

Optionally set `OLLAMA_MODEL` in `.env` or your shell to choose the local Ollama model for both article filtering and worksheet generation (defaults to `gemma4:e4b`). Pull your chosen model with `ollama pull <model-name>` first. An explicit `model` argument in Python takes precedence over `OLLAMA_MODEL`.

## Usage

### Web App

```bash
streamlit run app.py
```
Browse BBC categories or paste custom article URLs. Select two (or more) articles to combine into one worksheet and set a separate vocabulary count for each article—vocabulary selected earlier in the batch is automatically excluded from subsequent generation. Edit vocabulary, reading questions, cloze questions, and titles directly in the browser before generating separate **student and teacher PDFs** (without / with answers, with optional inline images) or exporting to **Notion**. Save reviewed vocabulary to history when ready.

Use **Refresh 5 More** in the sidebar to fetch another batch of unseen recommendations. Difficulty badges (`Easy` / `Moderate` / `Challenging`) and GSAT L4–6 counts help you choose suitable articles.

On Debian/Ubuntu Linux, install Chinese fonts for WeasyPrint PDF output:
```bash
sudo apt install fonts-noto-cjk
```
If WeasyPrint reports a missing HarfBuzz subset library, optionally install
`sudo apt install libharfbuzz-subset0` (package availability depends on your distro).

### Interactive CLI

```bash
python -m src.main
```
The CLI supports category browsing, custom URLs, multiple articles (including a two-article combined worksheet), and per-article vocabulary counts. It saves a JSON backup to `data/latest_worksheet.json`, exports to Notion, and asks before saving vocabulary history.

Both interfaces retain and display unresolved validation warnings after the final generation attempt. Review these items manually before using the worksheet; warnings do not prevent export.

### Run Tests

```bash
python -m pytest
```

### Local Benchmark

```bash
python -m scripts.benchmark --count 5
```

Runs local Ollama generation and prints Markdown pass rates, average generation time, and article details. BBC RSS/article retrieval still requires internet access. Use `--urls URL [URL ...]` for specific articles, or `--category earth --count 5` for parseable RSS articles; `--vocab-count 10` and `--max-retries 3` control generation (the latter includes the first attempt). Timing excludes retrieval and difficulty scoring. Parse failures are skipped; generation errors count as failures. If the feed has too few parseable articles, the report uses the available total.

#### Sample Benchmark Results (`gemma4:e4b`, 5 BBC Earth Articles)

- **First-pass validation rate:** 80.0% (4/5)
- **Final pass rate (with Evaluator-Optimizer retries):** **100.0% (5/5)**
- **Average generation time:** **16.61s** per worksheet

## Data Source

The GSAT vocabulary levels (`data/gsat_vocab.json`) are parsed from the official **CEEC 108-curriculum Senior High School English Reference Vocabulary List (大學入學考試中心《高中英文參考詞彙表》111學年度起適用)**. This dataset is used strictly for non-commercial educational purposes.

## Content & Copyright Notice

This tool is intended strictly for **personal study and non-commercial classroom preparation**.
All fetched news articles, headlines, and images remain the copyright of the **BBC** (or their respective publishers). Users must not publicly distribute full articles or exported pages (including worksheets, PDFs, and Notion pages) without authorization from the relevant rights holders.


## Roadmap

- Expand question formats to match full GSAT exam sections (discourse structure 篇章結構, fill-in-the-blank context 文意選填, and mixed questions 混合題).
- Add an optional second-pass LLM rubric critic to evaluate distractor quality and question ambiguity beyond deterministic quote checks.
- Support additional export formats (DOCX / Google Docs).

## License

The source code is licensed under the [MIT License](LICENSE). This license does not grant rights to third-party news content.
