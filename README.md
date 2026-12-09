# English Worksheet Generator

![CI](https://github.com/Hsieh-HC/english-worksheet-generator/actions/workflows/ci.yml/badge.svg)

An automated, local-LLM-powered English reading worksheet generator tailored for Taiwan 11th-grade high school students preparing for the **GSAT (學測)** exam.

It fetches evergreen BBC articles, filters out politics and breaking news, generates structured vocabulary and reading comprehension worksheets via a self-correcting **Evaluator-Optimizer Agent Loop**, attaches official **Taiwan CEEC 6,000-word GSAT levels**, and exports formatted lessons directly to **Notion**.

## Architecture & Pipeline

```text
BBC RSS Feeds (Multi-Category)
       │
       ▼
Two-Stage Topic Filter (Rule Blocklist + Local LLM GSAT Filter)
       │
       ▼
Structured HTML Parser (lxml: h1, headings, paragraphs, quotes, inline images + captions)
       │
       ▼
Evaluator-Optimizer Agent Loop (Ollama gemma4:e4b + Deterministic Quote Validator)
       │
       ▼
Post-Processing (spaCy Lemmatization + CEEC 6,000-word GSAT Level Lookup)
       │
       ▼
Notion API Exporter (Formatted Article + Custom Worksheet + Toggle Answer Key)
```

## Key Features

- Multi-Category BBC Fetcher & GSAT Topic Filter: Support `earth`, `culture`, `travel`, `science`, `technology`, `health`, `art`, `business`, and `world` feeds, automatically excluding politics, crime, and breaking news.

- Faithful Article Extraction: Preserve exact headlines, subheadings, pull quotes, and all inline images with captions while stripping "More like this" recommendations and footers.

- Validated Generation Loop: Use a rule-based Python validator to verify that every reading comprehension answer appears verbatim in the original article and ends with proper punctuation. If validation fails, specific error messages are sent back to the LLM to self-correct (up to 3 retries); if still failing, the last output is returned for manual review.

- Official Taiwan GSAT Vocabulary Tagging: Use `spaCy` lemmatization paired with a 6,140-word dictionary parsed from the official CEEC 108-curriculum vocabulary list (Levels 1–6).

- Duplicate Prevention (Human-in-the-Loop): Track learned vocabulary in data/learned_vocab.json only after teacher confirmation.

- Notion Integration: Export the full article, custom-formatted vocabulary list, reading questions, cloze test with word bank, and a collapsible Teacher's Answer Key.

## Prerequisites

- Python 3.11+

- Ollama running locally with `gemma4:e4b` pulled (`ollama pull gemma4:e4b`)

- A Notion Internal Integration connected to a target parent page (only for Notion export)

## Setup

```bash
# 1. Install dependencies
pip install -r requirements.txt
python -m spacy download en_core_web_sm

# 2. Configure environment variables
cp .env.example .env
# Edit .env and fill in NOTION_API_KEY and NOTION_PAGE_ID
```

### Configuration

Optionally set `OLLAMA_MODEL` in `.env` or your shell to choose the local Ollama
model for both article filtering and worksheet generation. It defaults to
`gemma4:e4b`. Pull your chosen model with `ollama pull <model-name>` first.
An explicit `model` argument in Python takes precedence over `OLLAMA_MODEL`.

## Usage

Start the Streamlit web app:
```bash
streamlit run app.py
```
Browse BBC categories or paste article URLs. Select two (or more) articles to
combine into one worksheet and set a separate vocabulary count for each article.
Vocabulary selected earlier in the batch is excluded from subsequent generation.
Edit vocabulary, reading questions, cloze questions, and titles directly in the
browser before exporting to Notion or downloading separate **student and teacher
PDFs** (without / with answers). PDF images are optional. Save reviewed vocabulary
to history when ready.

On Debian/Ubuntu Linux, install Chinese fonts for WeasyPrint PDF output:
```bash
sudo apt install fonts-noto-cjk
```
If WeasyPrint reports a missing HarfBuzz subset library, optionally install
`sudo apt install libharfbuzz-subset0` (package availability depends on your distro).


Run the interactive CLI:
```bash
python -m src.main
```
The CLI supports category browsing, custom URLs, multiple articles (including a
two-article combined worksheet), and per-article vocabulary counts. It saves a JSON
backup to `data/latest_worksheet.json`, exports to Notion, and asks before saving
vocabulary history. Use the web app for online editing and student/teacher PDF
export.

Both interfaces retain and display unresolved validation warnings after the final
generation attempt. Review these items manually before using the worksheet;
warnings do not prevent export. Web warnings describe the original generation
and remain visible while editing.

Run the test suite:
```bash
python -m pytest
```

## Data Source

- The GSAT vocabulary levels (`data/gsat_vocab.json`) are parsed from the official **CEEC 108-curriculum Senior High School English Reference Vocabulary List (大學入學考試中心《高中英文參考詞彙表》111學年度起適用)**. This dataset is used strictly for non-commercial educational purposes.

## Content & Copyright Notice

This tool is intended strictly for **personal study and non-commercial classroom preparation**.
All fetched news articles, headlines, and images remain the copyright of the **BBC** (or their respective publishers). Users must not publicly distribute full articles or exported pages (including worksheets, PDFs, and Notion pages) without authorization from the relevant rights holders.


## License

The source code is licensed under the [MIT License](LICENSE). This license does not grant rights to third-party news content.
