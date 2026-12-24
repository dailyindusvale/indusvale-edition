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

NEWS_FEEDS = [
    ("WIRE", "Dawn", "https://www.dawn.com/feeds/home"),
    ("MARKETS", "Business Recorder", "https://www.brecorder.com/feeds/latest-news"),
    ("WIRE", "Google News PK", "https://news.google.com/rss/search?q=Pakistan+OR+Islamabad+OR+Karachi+when:1d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("WIRE", "Kashmir/AJK Wire", "https://news.google.com/rss/search?q=Kashmir+OR+AJK+OR+Muzaffarabad+when:2d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("MARKETS", "Global Markets", "https://news.google.com/rss/search?q=(PSX+OR+SBP+OR+IMF+OR+crude+oil+OR+gold)+Pakistan+when:2d&hl=en-PK&gl=PK&ceid=PK:en"),
]

SOCIAL_FEEDS = [
    ("SOCIAL", "Reddit PK+AJK", "https://www.reddit.com/r/pakistan+Kashmir+karachi+islamabad/hot/.rss?limit=20"),
    ("SOCIAL", "X / Threads Radar", "https://news.google.com/rss/search?q=(site:x.com+OR+site:threads.net)+(Pakistan+OR+AJK+OR+PSX+OR+Islamabad)+when:2d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("SOCIAL", "YouTube Briefings", "https://news.google.com/rss/search?q=site:youtube.com+(Pakistan+economy+OR+AJK+OR+Muzaffarabad)+when:3d&hl=en-US&gl=US&ceid=US:en"),
    ("SOCIAL", "LinkedIn / Substack", "https://news.google.com/rss/search?q=(site:linkedin.com+OR+site:substack.com)+(Pakistan+markets+OR+South+Asia)+when:5d&hl=en-US&gl=US&ceid=US:en"),
]

HEADERS = {
    "User-Agent": "INDUSVALE-Wire/3.0 (+https://indusvale.gt.tc; contact@indusvale.gt.tc)",
    "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
}


def update_market_snapshot():
    market = json.loads(MARKET_FILE.read_text(encoding="utf-8")) if MARKET_FILE.exists() else {}
    prev = dict(market.get("prev", {}))

    tracked = ["usd_pkr", "gbp_pkr", "aed_pkr", "sar_pkr", "gold_pkr_tola", "wti_usd", "brent_usd", "kse100", "petrol_pkr"]
    for k in tracked:
        if isinstance(market.get(k), (int, float)):
            prev[k] = market[k]

    try:
        res = requests.get("https://open.er-api.com/v6/latest/USD", timeout=12)
        res.raise_for_status()
        data = res.json()
        rates = data.get("rates") or {}
        if data.get("result") == "success" and rates.get("PKR"):
            pkr = float(rates["PKR"])
            market["usd_pkr"] = round(pkr, 2)
            for code in ("GBP", "AED", "SAR", "INR"):
                if rates.get(code):
                    market[f"{code.lower()}_pkr"] = round(pkr / float(rates[code]), 2)
    except Exception as exc:
        print(f"FX update skipped: {exc}")

    # Optional external commodities endpoint if configured in GitHub Secrets/env
    commodities_url = os.environ.get("COMMODITIES_JSON_URL", "").strip()
    if commodities_url:
        try:
            c_res = requests.get(commodities_url, headers=HEADERS, timeout=12)
            c_res.raise_for_status()
            c_data = c_res.json()
            for key in ("gold_pkr_tola", "wti_usd", "brent_usd", "kse100", "petrol_pkr"):
                if isinstance(c_data.get(key), (int, float)):
                    market[key] = c_data[key]
        except Exception as exc:
            print(f"Commodities feed skipped: {exc}")

    pkt_now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5)))
    market["prev"] = prev
    market["updated_at"] = pkt_now.strftime("%Y-%m-%d %H:%M PKT")
    MARKET_FILE.write_text(json.dumps(market, indent=2), encoding="utf-8")


def fetch_feeds(feeds, limit_per_feed=6, channel="news"):
    out = []
    seen_links = set()
    for desk, label, url in feeds:
        try:
            res = requests.get(url, headers=HEADERS, timeout=14)
            res.raise_for_status()
            parsed = feedparser.parse(res.content)
            for entry in parsed.entries[:limit_per_feed]:
                title = (entry.get("title") or "").strip()
                link = (entry.get("link") or "").strip()
                if not title or not link or link in seen_links:
                    continue
                seen_links.add(link)
                out.append({
                    "channel": channel,
                    "desk": desk,
                    "source": label,
                    "title": title,
                    "link": link,
                    "snippet": (entry.get("summary") or "")[:260].strip(),
                })
        except Exception as exc:
            print(f"Feed skipped ({label}): {exc}")
    return out


def synthesize_edition(items):
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key or not items:
        return []

    prompt = (
        "You are the executive editor of INDUSVALE, a bilingual (English/Urdu) market & news terminal "
        "covering Pakistan, Azad Jammu & Kashmir, and global diaspora affairs. "
        "From the items below, curate 10 high-signal stories: at least 6 wire/market stories and "
        "at least 3 social-radar pickups (clearly attributed to the platform/community, never stating unverified rumors as fact). "
        "Return ONLY a raw JSON array (no markdown fences) of objects with keys: "
        "id, desk (WIRE|MARKETS|SOCIAL|MAGAZINE), region, date (YYYY-MM-DD), "
        "title_en, title_ur, summary_en, summary_ur, body_en, source_name, source_url.\n\n"
        f"Items:\n{json.dumps(items[:45], ensure_ascii=False)}"
    )

    client = genai.Client(api_key=api_key)
    text = ""
    try:
        interaction = client.interactions.create(model="gemini-4-hydrogen", input=prompt)
        text = (getattr(interaction, "output_text", "") or "").strip()
    except Exception as exc:
        print(f"interactions.create failed, fallback to generate_content: {exc}")
        try:
            resp = client.models.generate_content(
                model="gemini-4-hydrogen",
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.25),
            )
            text = (resp.text or "").strip()
        except Exception as exc2:
            print(f"generate_content fallback failed: {exc2}")
            return []
    finally:
        client.close()

    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()

    try:
        data = json.loads(text)
        return data if isinstance(data, list) else []
    except Exception as exc:
        print(f"JSON parse failed: {exc}")
        return []


def main():
    AUTO_DIR.mkdir(parents=True, exist_ok=True)
    update_market_snapshot()
    news = fetch_feeds(NEWS_FEEDS, limit_per_feed=6, channel="news")
    social = fetch_feeds(SOCIAL_FEEDS, limit_per_feed=8, channel="social")
    print(f"Ingested {len(news)} news items and {len(social)} social items.")

    stories = synthesize_edition(news + social)
    if stories:
        now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5)))
        payload = {
            "generated_at": now.strftime("%Y-%m-%d %H:%M PKT"),
            "counts": {"news": len(news), "social": len(social)},
            "stories": stories,
        }
        (AUTO_DIR / "latest.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        (AUTO_DIR / f"{now.strftime('%Y-%m-%d')}.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Saved {len(stories)} stories.")
    else:
        print("No new stories synthesized; retaining existing edition.")


if __name__ == "__main__":
    main()
