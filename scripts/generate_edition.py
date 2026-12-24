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
    ("WIRE", "Google News PK", "https://news.google.com/rss/search?q=Pakistan+OR+Islamabad+OR+Karachi+OR+Lahore+when:1d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("WIRE", "Kashmir & AJK Wire", "https://news.google.com/rss/search?q=Kashmir+OR+AJK+OR+Muzaffarabad+OR+Mirpur+OR+Rawalakot+when:2d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("WIRE", "Northern & GB Wire", "https://news.google.com/rss/search?q=Gilgit+OR+Skardu+OR+Peshawar+OR+Quetta+when:2d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("MARKETS", "Markets & Commodities", "https://news.google.com/rss/search?q=(PSX+OR+SBP+OR+IMF+OR+gold+OR+crude+oil+OR+remittances)+Pakistan+when:2d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("MAGAZINE", "Kashmir Enterprise", "https://news.google.com/rss/search?q=(Kashmiri+business+OR+Mirpur+diaspora+OR+AJK+investment+OR+hospitality)+when:7d&hl=en-PK&gl=PK&ceid=PK:en"),
]

SOCIAL_FEEDS = [
    ("SOCIAL", "Reddit PK & Kashmir", "https://www.reddit.com/r/pakistan+Kashmir+karachi+islamabad+lahore/hot/.rss?limit=25"),
    ("SOCIAL", "X & Threads Radar", "https://news.google.com/rss/search?q=(site:x.com+OR+site:threads.net)+(Pakistan+OR+AJK+OR+Mirpur+OR+PSX+OR+Islamabad)+when:2d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("SOCIAL", "YouTube Dispatches", "https://news.google.com/rss/search?q=site:youtube.com+(Pakistan+markets+OR+AJK+OR+Muzaffarabad+OR+Gilgit)+when:3d&hl=en-US&gl=US&ceid=US:en"),
    ("SOCIAL", "LinkedIn & Substack", "https://news.google.com/rss/search?q=(site:linkedin.com+OR+site:substack.com)+(Pakistan+economy+OR+Kashmir+OR+diaspora)+when:5d&hl=en-US&gl=US&ceid=US:en"),
]

HEADERS = {
    "User-Agent": "DailyINDUSVALE-Wire/3.1 (+https://indusvale.gt.tc; contact@indusvale.gt.tc)",
    "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
}

TRACKED_MARKET_KEYS = [
    "usd_pkr",
    "gbp_pkr",
    "aed_pkr",
    "sar_pkr",
    "inr_pkr",
    "gold_pkr_tola",
    "wti_usd",
    "brent_usd",
    "kse100",
    "petrol_pkr",
]


def pkt_now():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5)))


def update_market_snapshot():
    market = json.loads(MARKET_FILE.read_text(encoding="utf-8")) if MARKET_FILE.exists() else {}
    prev = dict(market.get("prev") or {})

    for k in TRACKED_MARKET_KEYS:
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

    market["prev"] = prev
    market["updated_at"] = pkt_now().strftime("%Y-%m-%d %H:%M PKT")
    MARKET_FILE.write_text(json.dumps(market, indent=2), encoding="utf-8")
    return market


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
                    "snippet": (entry.get("summary") or "")[:280].strip(),
                })
        except Exception as exc:
            print(f"Feed skipped ({label}): {exc}")
    return out


def fallback_stories(items, today_str):
    stories = []
    for i, item in enumerate(items[:14]):
        desk = item.get("desk", "WIRE")
        title = item.get("title", "Dispatch")
        snippet = item.get("snippet") or f"Latest {desk.lower()} update from {item.get('source', 'Daily INDUSVALE')}."
        stories.append({
            "id": f"wire-{today_str}-{i}",
            "desk": desk,
            "region": item.get("source", "Pakistan & AJK"),
            "date": today_str,
            "title_en": title,
            "title_ur": title,
            "summary_en": snippet,
            "summary_ur": snippet,
            "body_en": snippet,
            "source_name": item.get("source", "Daily INDUSVALE"),
            "source_url": item.get("link", "#"),
            "tags": [desk.lower(), "auto-wire"],
        })
    return stories


def synthesize_edition(items, today_str):
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key or not items:
        return fallback_stories(items, today_str)

    prompt = (
        "You are the executive editor of Daily INDUSVALE, a bilingual (English/Urdu) market & news terminal "
        "covering Pakistan, Azad Jammu & Kashmir (Muzaffarabad, Mirpur, Kotli, Bagh, Rawalakot), Gilgit-Baltistan, "
        "the Gulf, UK, and North American diaspora. "
        "Curate 14 fresh, high-signal stories matching the exact schema below:\n"
        "- At least 5 WIRE stories covering distinct cities/regions so city filters work richly.\n"
        "- At least 3 MARKETS stories (PSX, PKR, bullion, crude, remittances).\n"
        "- At least 4 SOCIAL stories (clearly attributed to X, Reddit, YouTube, LinkedIn, or Threads).\n"
        "- At least 2 MAGAZINE stories, including an unapologetically pro-Kashmir heritage business/conglomerate "
        "feature celebrating Kashmiri-rooted founders, diaspora capital, and valley-to-capital enterprise.\n"
        "Return ONLY a raw JSON array (no markdown fences) of objects with keys: "
        "id, desk (WIRE|MARKETS|SOCIAL|MAGAZINE), region, date (YYYY-MM-DD), "
        "title_en, title_ur, summary_en, summary_ur, body_en, source_name, source_url, tags (array of strings).\n\n"
        f"Items:\n{json.dumps(items[:55], ensure_ascii=False)}"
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
                config=types.GenerateContentConfig(temperature=0.35),
            )
            text = (resp.text or "").strip()
        except Exception as exc2:
            print(f"generate_content fallback failed: {exc2}")
            return fallback_stories(items, today_str)
    finally:
        client.close()

    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()

    try:
        data = json.loads(text)
        if isinstance(data, list) and data:
            normalized = []
            for i, s in enumerate(data):
                desk = str(s.get("desk") or "WIRE").upper()
                if desk not in {"WIRE", "MARKETS", "SOCIAL", "MAGAZINE"}:
                    desk = "WIRE"
                normalized.append({
                    "id": s.get("id") or f"edition-{today_str}-{i}",
                    "desk": desk,
                    "region": s.get("region") or "Pakistan & AJK",
                    "date": s.get("date") or today_str,
                    "title_en": s.get("title_en") or "",
                    "title_ur": s.get("title_ur") or s.get("title_en") or "",
                    "summary_en": s.get("summary_en") or "",
                    "summary_ur": s.get("summary_ur") or s.get("summary_en") or "",
                    "body_en": s.get("body_en") or s.get("summary_en") or "",
                    "source_name": s.get("source_name") or "Daily INDUSVALE",
                    "source_url": s.get("source_url") or "#",
                    "tags": s.get("tags") if isinstance(s.get("tags"), list) else [desk.lower()],
                })
            return normalized
    except Exception as exc:
        print(f"JSON parse failed: {exc}")

    return fallback_stories(items, today_str)


def main():
    AUTO_DIR.mkdir(parents=True, exist_ok=True)
    now = pkt_now()
    today_str = now.strftime("%Y-%m-%d")

    update_market_snapshot()
    news = fetch_feeds(NEWS_FEEDS, limit_per_feed=6, channel="news")
    social = fetch_feeds(SOCIAL_FEEDS, limit_per_feed=8, channel="social")
    print(f"Ingested {len(news)} news items and {len(social)} social items.")

    stories = synthesize_edition(news + social, today_str)
    payload = {
        "generated_at": now.strftime("%Y-%m-%d %H:%M PKT"),
        "counts": {"news": len(news), "social": len(social)},
        "stories": stories,
    }
    latest_path = AUTO_DIR / "latest.json"
    archive_path = AUTO_DIR / f"{today_str}.json"
    latest_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    archive_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Repopulated {len(stories)} stories in {latest_path.name} and {archive_path.name}.")


if __name__ == "__main__":
    main()
