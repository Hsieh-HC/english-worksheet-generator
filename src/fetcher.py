from dataclasses import dataclass
import os
from dotenv import load_dotenv
import feedparser
import trafilatura
import re
from lxml import html as lxml_html
from openai import OpenAI
from pydantic import BaseModel, Field

load_dotenv()

BBC_FEEDS: dict[str, str] = {
    "earth": "https://www.bbc.com/future/feed.rss",  # BBC Future / Future Planet
    "culture": "https://www.bbc.com/culture/feed.rss",
    "travel": "https://www.bbc.com/travel/feed.rss",
    "science": "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml",
    "technology": "https://feeds.bbci.co.uk/news/technology/rss.xml",
    "health": "https://feeds.bbci.co.uk/news/health/rss.xml",
    "art": "https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml",
    "business": "https://feeds.bbci.co.uk/news/business/rss.xml",
    "world": "https://feeds.bbci.co.uk/news/world/rss.xml",
}

EXCLUDED_URL_PATTERNS = ("/videos/", "/av/", "/live/", "/sounds/", "/iplayer/")

# Deterministic blocklist to quickly drop politics, war, crime, and breaking news
EXCLUDED_KEYWORDS = (
    "election", "president", "prime minister", "parliament", "senate",
    "government", "political", "politics", "tariff", "sanction",
    "war", "military", "army", "killed", "dead", "murder", "police",
    "court", "trial", "arrest", "prison", "protest", "strike",
    "trump", "biden", "putin", "gaza", "ukraine", "israel",
)


@dataclass
class ArticleEntry:
    """Store article metadata retrieved from a BBC RSS feed."""
    title: str
    url: str
    published: str
    summary: str

@dataclass
class ArticleBlock:
    """Represent a heading, paragraph, image, or quote in document order."""
    type: str  # "heading", "paragraph", "image", or "quote"
    text: str = ""
    url: str = ""
    caption: str = ""

@dataclass
class ExtractedArticle:
    """Store an article headline, model input text, and ordered export blocks."""
    title: str  # Headline from <h1>, with Open Graph metadata as a fallback.
    text: str  # Plain text (headings + paragraphs) fed to the LLM
    blocks: list[ArticleBlock]  # Ordered blocks shared by Notion and PDF exports.

class SelectedArticle(BaseModel):
    """Pair a one-based catalog index with the model's selection reason."""
    index: int = Field(..., description="1-based index of the selected article.")
    reason: str = Field(..., description="Brief reason why it fits Taiwan GSAT reading style.")


class ArticleFilterResult(BaseModel):
    """Validate the model's list of recommended articles."""
    selected: list[SelectedArticle] = Field(
        ..., description="List of articles best suited for high school reading comprehension."
    )


def is_readable_article_url(url: str) -> bool:
    """Filter out BBC video, live-blog, and audio URLs."""
    return bool(url) and not any(pattern in url for pattern in EXCLUDED_URL_PATTERNS)


def is_non_political_topic(title: str, summary: str) -> bool:
    """Fast keyword check to exclude obvious politics, crime, and breaking news."""
    # Word boundaries prevent "war" from matching inside "reward".
    combined = f"{title} {summary}".lower()
    return not any(re.search(r"\b" + re.escape(kw) + r"\b", combined) for kw in EXCLUDED_KEYWORDS)


def fetch_rss_articles(
    category: str = "earth",
    limit: int = 15,
    exclude_politics: bool = True,
) -> list[ArticleEntry]:
    """Fetch recent readable articles from a BBC RSS category.

    Args:
        category: Feed key from BBC_FEEDS.
        limit: Maximum number of matching entries to collect.
        exclude_politics: Apply the topic keyword blocklist when true.

    Raises:
        ValueError: If category is not a configured feed key.
    """
    if category not in BBC_FEEDS:
        valid = ", ".join(BBC_FEEDS.keys())
        raise ValueError(f"Unknown category '{category}'. Choose from: {valid}")

    feed = feedparser.parse(BBC_FEEDS[category])
    articles: list[ArticleEntry] = []

    for entry in feed.entries:
        url = entry.get("link", "")
        title = entry.get("title", "").strip()
        summary = entry.get("summary", "").strip()

        if not is_readable_article_url(url):
            continue
        if exclude_politics and not is_non_political_topic(title, summary):
            continue

        articles.append(
            ArticleEntry(
                title=title,
                url=url,
                published=entry.get("published", ""),
                summary=summary,
            )
        )
        if len(articles) >= limit:
            break

    return articles


def filter_gsat_articles(
    articles: list[ArticleEntry],
    top_k: int = 5,
    model: str | None = None,
) -> list[tuple[ArticleEntry, str]]:
    """Select GSAT-suitable articles using local Ollama.

    Returns:
        Unique article and reason pairs, capped at top_k. An unparsed model
        response falls back to the first top_k articles.
    """
    if not articles or top_k <= 0:
        return []

    if model is None:
        model = os.getenv("OLLAMA_MODEL", "gemma4:e4b")

    client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama")

    catalog = "\n".join(
        f"{idx}. Title: {a.title}\n   Summary: {a.summary}"
        for idx, a in enumerate(articles, start=1)
    )

    system_prompt = (
        "You are an English teacher in Taiwan selecting BBC articles for 11th-grade students "
        "preparing for the GSAT (學測) reading comprehension exam.\n"
        "STRICTLY REJECT articles about: politics, elections, wars, crimes, specific politicians/celebrities, "
        "or short-term national breaking news.\n"
        "PREFER evergreen, informative articles about: science, nature, psychology, culture, history, "
        "technology trends, architecture, travel, or human behavior."
    )

    user_prompt = (
        f"From the list below, select up to {top_k} articles that are best suited for a GSAT-style "
        f"English reading worksheet.\n\n{catalog}"
    )

    completion = client.beta.chat.completions.parse(
        model=model,
        temperature=0.1,
        reasoning_effort="none",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        response_format=ArticleFilterResult,
    )

    parsed = completion.choices[0].message.parsed
    if not parsed:
        return [(a, "Default selection") for a in articles[:top_k]]

    results: list[tuple[ArticleEntry, str]] = []
    seen_indices: set[int] = set()
    for item in parsed.selected:
        if 1 <= item.index <= len(articles) and item.index not in seen_indices:
            seen_indices.add(item.index)
            results.append((articles[item.index - 1], item.reason))
            if len(results) >= top_k:
                break
    return results

def clean_article_text(text: str) -> str:
    """Fallback text cleaner: truncate at '--' and strip any 'More like this:' block."""
    text = re.split(r"\n\s*--+\s*(?:\n|$)", text, maxsplit=1)[0]
    text = re.sub(
        r"(?im)^more like this:?\s*\n(?:\s*\n|\s*[-•*].*\n?)*",
        "",
        text,
    )
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _get_best_image_url(figure_el) -> str | None:
    """Extract the highest-resolution image URL from a BBC <figure> element."""
    for img in figure_el.xpath(".//img"):
        # Prefer srcset (highest resolution is usually the last entry)
        srcset = img.get("srcset", "").strip()
        if srcset:
            candidates = [part.strip().split(" ")[0] for part in srcset.split(",") if part.strip()]
            valid = [u for u in candidates if u.startswith("http") and "grey-placeholder" not in u]
            if valid:
                return valid[-1]

        src = img.get("src", "").strip()
        if src.startswith("http") and "grey-placeholder" not in src:
            return src
    return None


def _is_inside_get_to_know_box(el) -> bool:
    """Detect BBC 'Get to know...' expert/callout boxes by checking nearby container elements."""
    for ancestor in el.iterancestors():
        tag = ancestor.tag.lower()
        if tag in ("article", "main", "body"):
            break
        first_texts = [t.strip() for t in ancestor.xpath(".//text()") if t.strip()]
        if first_texts and first_texts[0].lower().startswith("get to know"):
            return True
    return False

def _extract_el_text(el) -> str:
    """Join inline HTML text nodes without inserting spaces before punctuation."""
    raw = "".join(el.xpath(".//text()"))
    return re.sub(r"\s+", " ", raw).strip()

STOP_HEADINGS = {
    "related topics",
    "more on this story",
    "related",
    "read more",
    "top stories",
    "more from the bbc",
}


def _parse_article_blocks(raw_html: str) -> list[ArticleBlock]:
    """Walk BBC HTML in document order to preserve headings, paragraphs, quotes, and all images."""
    tree = lxml_html.fromstring(raw_html)
    roots = tree.xpath("//article") or tree.xpath("//main")
    if not roots:
        return []

    root = roots[0]
    blocks: list[ArticleBlock] = []
    skip_more_like_this = False
    seen_images: set[str] = set()

    elements = root.xpath(
        ".//h2 | .//h3 | .//p | .//figure | .//blockquote "
        "| .//div[contains(@class, 'QuoteStyle')] | .//hr | .//ul"
    )

    for el in elements:
        # Skip sidebar, footer, navigation, callout/promo boxes, and BBC recommendation widgets
        if el.xpath("ancestor::aside | ancestor::nav | ancestor::footer | ancestor::header"):
            continue
        if el.xpath(
            "ancestor::*["
            "@data-component='links-block' or @data-component='tag-list' "
            "or @data-component='tags' or @data-component='topic-list' "
            "or @data-component='callout-block' or @data-component='promo-block' "
            "or @data-testid='chester-article' or @data-testid='dundee-card' "
            "or @data-testid='related-topics' or @data-testid='topic-list'"
            "]"
        ):
            continue
        if _is_inside_get_to_know_box(el):
            continue

        tag = el.tag.lower()


        # BBC dividers mark the end of the article body.
        if tag == "hr":
            break

        if tag == "blockquote" or (tag == "div" and "QuoteStyle" in el.get("class", "")):
            skip_more_like_this = False
            quote_text = _extract_el_text(el)
            if quote_text:
                blocks.append(ArticleBlock(type="quote", text=quote_text))
            continue

        # Ignore <p> nested inside <blockquote> or QuoteStyle div (already captured above)
        if el.xpath("ancestor::blockquote | ancestor::div[contains(@class, 'QuoteStyle')]"):
            continue

        if tag == "figure":
            skip_more_like_this = False
            img_url = _get_best_image_url(el)
            if img_url and img_url not in seen_images:
                seen_images.add(img_url)
                captions = el.xpath(".//figcaption//text()")
                caption = " ".join(c.strip() for c in captions if c.strip())
                blocks.append(ArticleBlock(type="image", url=img_url, caption=caption))
            continue

        # Ignore <p> or <ul> nested inside <figure>
        if el.xpath("ancestor::figure"):
            continue

        if tag == "ul":
            if skip_more_like_this:
                continue
            for li in el.xpath("./li"):
                li_text = _extract_el_text(li)
                # Skip BBC related-article cards that end with "Published<date>"
                if not li_text or re.search(r"Published\s*\d+\s+[A-Za-z]+$", li_text):
                    continue
                blocks.append(ArticleBlock(type="paragraph", text=f"• {li_text}"))
            continue

        if el.xpath("ancestor::ul"):
            continue

        text = _extract_el_text(el)
        if not text:
            continue

        if re.fullmatch(r"[-_*]{2,}", text):
            break

        if re.match(r"(?i)^more like this:?", text):
            skip_more_like_this = True
            continue

        if skip_more_like_this:
            is_bullet = text.startswith(("-", "•", "*"))
            is_link_only = bool(el.xpath("./a")) and len(text) < 150
            if is_bullet or is_link_only:
                continue
            skip_more_like_this = False

        if tag == "p" and re.match(r"(?i)^(read more|watch|listen|see also|more on this)\s*:", text):
            continue

        if tag in ("h2", "h3"):
            if text.strip().lower() in STOP_HEADINGS:
                break
            blocks.append(ArticleBlock(type="heading", text=text))
        elif tag == "p":
            blocks.append(ArticleBlock(type="paragraph", text=text))

    return blocks

def _extract_article_title(raw_html: str) -> str:
    """Extract the first nonempty <h1> headline, falling back to Open Graph metadata."""
    tree = lxml_html.fromstring(raw_html)
    h1_nodes = tree.xpath("//article//h1 | //main//h1 | //h1")
    for h1 in h1_nodes:
        title = _extract_el_text(h1)
        if title:
            return title

    og_title = tree.xpath("//meta[@property='og:title']/@content")
    if og_title:
        return og_title[0].strip()
    return ""

def extract_article(url: str, min_words: int = 150) -> ExtractedArticle:
    """Download an article and extract its headline, text, and ordered blocks.

    Args:
        url: Article URL to download.
        min_words: Minimum text length; also triggers fallback extraction.

    Raises:
        RuntimeError: If the article cannot be downloaded.
        ValueError: If extracted text is empty or shorter than min_words.
    """
    downloaded = trafilatura.fetch_url(url)
    if not downloaded:
        raise RuntimeError(f"Failed to download URL: {url}")

    blocks = _parse_article_blocks(downloaded)
    plain_text = "\n\n".join(b.text for b in blocks if b.type in ("heading", "paragraph"))

    # Fallback to trafilatura if HTML structure is unusual
    if len(plain_text.split()) < min_words:
        raw_text = trafilatura.extract(downloaded, include_comments=False, include_tables=False)
        if not raw_text:
            raise ValueError(f"Extracted text is empty for URL: {url}")
        plain_text = clean_article_text(raw_text)
        blocks = [ArticleBlock(type="paragraph", text=p.strip()) for p in plain_text.split("\n") if p.strip()]

    if len(plain_text.split()) < min_words:
        raise ValueError(f"Article text is too short (< {min_words} words) for URL: {url}")

    title = _extract_article_title(downloaded)
    return ExtractedArticle(title=title, text=plain_text, blocks=blocks)

if __name__ == "__main__":
    print("Fetching & filtering GSAT-friendly BBC articles (category: earth)...\n")
    raw_items = fetch_rss_articles(category="earth", limit=15)
    recommended = filter_gsat_articles(raw_items, top_k=5)

    for idx, (item, reason) in enumerate(recommended, start=1):
        print(f"{idx}. {item.title}")
        print(f"   Reason: {reason}")
        print(f"   URL: {item.url}\n")
