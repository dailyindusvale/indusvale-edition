import datetime
import json
import os
from pathlib import Path
import feedparser
import requests
from google import genai
from google.genai import types

ROOT = Path(__file__).resolve().parent.parent
AUTO_DIR = ROOT / "content" / "auto"
MARKET_FILE = ROOT / "data" / "market.json"

# Standard news RSS feeds
RSS_FEEDS = [
    ("Pakistan", "https://www.dawn.com/feeds/home"),
    ("Business", "https://www.brecorder.com/feeds/latest-news"),
    ("Kashmir", "https://news.google.com/rss/search?q=Kashmir+OR+AJK+OR+Muzaffarabad&hl=en-PK&gl=PK&ceid=PK:en"),
]

# Social media pickup feeds (no paid API keys required)
SOCIAL_FEEDS = [
    ("Social-X", "https://news.google.com/rss/search?q=site:x.com+(Pakistan+OR+Kashmir+OR+AJK+OR+Islamabad+OR+PSX)&hl=en-PK&gl=PK&ceid=PK:en"),
    ("Social-Reddit-PK", "https://www.reddit.com/r/pakistan/hot/.rss?limit=6"),
    ("Social-Reddit-Kashmir", "https://www.reddit.com/r/Kashmir/hot/.rss?limit=6"),
    ("Social-YouTube", "https://news.google.com/rss/search?q=site:youtube.com+(Pakistan+news+OR+AJK+OR+Muzaffarabad)&hl=en-PK&gl=PK&ceid=PK:en"),
    ("Social-Meta", "https://news.google.com/rss/search?q=(site:facebook.com+OR+site:instagram.com+OR+site:threads.net)+(Pakistan+OR+Kashmir+OR+AJK)&hl=en-PK&gl=PK&ceid=PK:en"),
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; INDUSVALE-Bot/1.0; +https://indusvale.gt.tc)"
}


def update_fx_rates():
    market = json.loads(MARKET_FILE.read_text(encoding="utf-8")) if MARKET_FILE.exists() else {}
    try:
        res = requests.get("https://open.er-api.com/v6/latest/USD", timeout=10)
        data = res.json()
        if data.get("result") == "success" and data.get("rates", {}).get("PKR"):
            rates = data["rates"]
            pkr = float(rates["PKR"])
            market["usd_pkr"] = round(pkr, 2)
            for code in ("GBP", "AED", "SAR", "INR"):
                if rates.get(code):
                    market[f"{code.lower()}_pkr"] = round(pkr / float(rates[code]), 2)
    except Exception as exc:
        print(f"FX update skipped: {exc}")

    pkt_now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5)))
    market["updated_at"] = pkt_now.strftime("%Y-%m-%d %H:%M PKT")
    MARKET_FILE.write_text(json.dumps(market, indent=2), encoding="utf-8")


def fetch_feed_entries(feeds, max_per_feed=5, source_type="news"):
    items = []
    for desk, url in feeds:
        try:
            res = requests.get(url, headers=HEADERS, timeout=12)
            feed = feedparser.parse(res.content)
            for entry in feed.entries[:max_per_feed]:
                title = entry.get("title", "").strip()
                link = entry.get("link", "").strip()
                if not title or not link:
                    continue
                items.append({
                    "source_type": source_type,
                    "desk": desk,
                    "title": title,
                    "link": link,
                    "summary": entry.get("summary", "")[:240].strip(),
                })
        except Exception as exc:
            print(f"Feed error ({desk}): {exc}")
    return items


def collect_all_sources():
    news_items = fetch_feed_entries(RSS_FEEDS, max_per_feed=5, source_type="news")
    social_items = fetch_feed_entries(SOCIAL_FEEDS, max_per_feed=4, source_type="social")
    print(f"Collected {len(news_items)} news items and {len(social_items)} social items.")
    return news_items + social_items


def generate_stories(raw_items):
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key or not raw_items:
        return []

    prompt = (
        "You are the senior editor of INDUSVALE (bilingual EN/UR Pakistan, Kashmir/AJK & Business digital broadsheet). "
        "Select the 8 most important stories from the news RSS and social media items below "
        "(include at least 2 verified, high-interest stories picked up from social media alongside core news). "
        "Ignore memes, spam, or unverified rumors. "
        "Return ONLY a valid JSON array (no markdown fences) where each object has keys: "
        "id (slug), desk (WIRE | MARKETS | MAGAZINE), region, date (YYYY-MM-DD), "
        "title_en, title_ur, summary_en, summary_ur, body_en, source_name, source_url.\n\n"
        f"Items:\n{json.dumps(raw_items, ensure_ascii=False)}"
    )

    client = genai.Client(api_key=api_key)
    text = ""
    try:
        interaction = client.interactions.create(
            model="gemini-4-hydrogen",
            input=prompt,
        )
        text = (getattr(interaction, "output_text", "") or "").strip()
    except Exception as exc:
        print(f"interactions.create failed, trying generate_content: {exc}")
        try:
            response = client.models.generate_content(
                model="gemini-4-hydrogen",
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.3),
            )
            text = (response.text or "").strip()
        except Exception as exc2:
            print(f"generate_content fallback also failed: {exc2}")
            return []
    finally:
        client.close()

    if not text:
        return []
    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()

    try:
        return json.loads(text)
    except Exception as exc:
        print(f"JSON parse failed: {exc}\nRaw output snippet: {text[:300]}")
        return []


def main():
    AUTO_DIR.mkdir(parents=True, exist_ok=True)
    update_fx_rates()
    raw_items = collect_all_sources()
    stories = generate_stories(raw_items)
    if stories:
        now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5)))
        payload = {
            "generated_at": now.strftime("%Y-%m-%d %H:%M PKT"),
            "stories": stories,
        }
        (AUTO_DIR / "latest.json").write_text(
            json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        (AUTO_DIR / f"{now.strftime('%Y-%m-%d')}.json").write_text(
            json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(f"Wrote {len(stories)} stories to content/auto/")
    else:
        print("No new stories generated; keeping previous edition.")


if __name__ == "__main__":
    main()
