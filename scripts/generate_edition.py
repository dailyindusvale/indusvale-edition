from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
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

HTTP_TIMEOUT = 8
GEMINI_TIMEOUT_SECONDS = 60
MAX_STORIES = 18

NEWS_FEEDS = [
    ("WIRE", "Dawn", "https://www.dawn.com/feeds/home"),
    ("MARKETS", "Business Recorder", "https://www.brecorder.com/feeds/latest-news"),
    ("WIRE", "Pakistan National", "https://news.google.com/rss/search?q=Pakistan+OR+Islamabad+OR+Rawalpindi+OR+Karachi+OR+Lahore+when:1d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("WIRE", "Kashmir & AJK Wire", "https://news.google.com/rss/search?q=Kashmir+OR+AJK+OR+Muzaffarabad+OR+Mirpur+OR+Kotli+OR+Bagh+OR+Rawalakot+when:2d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("WIRE", "Provinces & North", "https://news.google.com/rss/search?q=Gilgit+OR+Skardu+OR+Peshawar+OR+Quetta+OR+Multan+OR+Faisalabad+OR+Sialkot+when:2d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("WIRE", "Diaspora Wire", "https://news.google.com/rss/search?q=(Pakistani+OR+Kashmiri)+(London+OR+Birmingham+OR+Bradford+OR+Dubai+OR+Riyadh+OR+Toronto)+when:3d&hl=en-US&gl=US&ceid=US:en"),
    ("MARKETS", "PSX & Macro", "https://news.google.com/rss/search?q=(PSX+OR+KSE-100+OR+SBP+OR+IMF+OR+gold+OR+crude+oil+OR+remittances+OR+rupee)+Pakistan+when:2d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("MAGAZINE", "Kashmir Enterprise", "https://news.google.com/rss/search?q=(Kashmiri+business+OR+Mirpur+diaspora+OR+AJK+investment+OR+hospitality+OR+tourism)+when:7d&hl=en-PK&gl=PK&ceid=PK:en"),
]

SOCIAL_FEEDS = [
    ("SOCIAL", "Reddit PK & Kashmir", "https://www.reddit.com/r/pakistan+Kashmir+karachi+islamabad+lahore/hot/.rss?limit=25"),
    ("SOCIAL", "X & Threads Radar", "https://news.google.com/rss/search?q=(site:x.com+OR+site:threads.net)+(Pakistan+OR+AJK+OR+Mirpur+OR+PSX+OR+Islamabad)+when:2d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("SOCIAL", "YouTube Dispatches", "https://news.google.com/rss/search?q=site:youtube.com+(Pakistan+markets+OR+AJK+OR+Muzaffarabad+OR+Gilgit)+when:3d&hl=en-US&gl=US&ceid=US:en"),
    ("SOCIAL", "LinkedIn & Substack", "https://news.google.com/rss/search?q=(site:linkedin.com+OR+site:substack.com)+(Pakistan+economy+OR+Kashmir+OR+diaspora)+when:5d&hl=en-US&gl=US&ceid=US:en"),
]

HEADERS = {
    "User-Agent": "DailyINDUSVALE-Wire/3.2 (+https://indusvale.gt.tc; contact@indusvale.gt.tc)",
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
    market = {}
    if MARKET_FILE.exists():
        try:
            market = json.loads(MARKET_FILE.read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"Existing market.json unreadable, resetting: {exc}")

    prev = dict(market.get("prev") or {})
    for k in TRACKED_MARKET_KEYS:
        if isinstance(market.get(k), (int, float)):
            prev[k] = market[k]

    try:
        res = requests.get("https://open.er-api.com/v6/latest/USD", timeout=HTTP_TIMEOUT)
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
            c_res = requests.get(commodities_url, headers=HEADERS, timeout=HTTP_TIMEOUT)
            c_res.raise_for_status()
            c_data = c_res.json()
            for key in ("gold_pkr_tola", "wti_usd", "brent_usd", "kse100", "petrol_pkr"):
                if isinstance(c_data.get(key), (int, float)):
                    market[key] = c_data[key]
        except Exception as exc:
            print(f"Commodities feed skipped: {exc}")

    market["prev"] = prev
    market["updated_at"] = pkt_now().strftime("%Y-%m-%d %H:%M PKT")
    MARKET_FILE.parent.mkdir(parents=True, exist_ok=True)
    MARKET_FILE.write_text(json.dumps(market, indent=2), encoding="utf-8")
    return market


def fetch_feeds(feeds, limit_per_feed=6, channel="news"):
    out = []
    seen_links = set()
    for desk, label, url in feeds:
        try:
            res = requests.get(url, headers=HEADERS, timeout=HTTP_TIMEOUT)
            res.raise_for_status()
            parsed = feedparser.parse(res.content)
            for entry in parsed.entries[:limit_per_feed]:
                title = (entry.get("title") or "").strip()
                link = (entry.get("link") or "").strip()
                if not title or not link or link in seen_links:
                    continue
                seen_links.add(link)
                snippet = (entry.get("summary") or "").strip()
                out.append({
                    "channel": channel,
                    "desk": desk,
                    "source": label,
                    "title": title,
                    "link": link,
                    "snippet": snippet[:320],
                })
        except Exception as exc:
            print(f"Feed skipped ({label}): {exc}")
    return out


def fallback_stories(items, today_str):
    stories = []
    for i, item in enumerate(items[:MAX_STORIES]):
        desk = item.get("desk", "WIRE")
        title = item.get("title", "Dispatch")
        source = item.get("source", "Daily INDUSVALE")
        snippet = item.get("snippet") or f"Latest {desk.lower()} update from {source}."
        stories.append({
            "id": f"wire-{today_str}-{i}",
            "desk": desk,
            "region": source,
            "date": today_str,
            "title_en": title,
            "title_ur": title,
            "summary_en": snippet,
            "summary_ur": snippet,
            "body_en": snippet,
            "source_name": source,
            "source_url": item.get("link", "#"),
            "tags": [desk.lower(), "auto-wire"],
        })
    return stories


def _normalize_stories(data, today_str):
    normalized = []
    for i, s in enumerate(data[:MAX_STORIES]):
        if not isinstance(s, dict):
            continue
        desk = str(s.get("desk") or "WIRE").upper()
        if desk not in {"WIRE", "MARKETS", "SOCIAL", "MAGAZINE"}:
            desk = "WIRE"
        title_en = str(s.get("title_en") or "").strip()
        if not title_en:
            continue
        summary_en = str(s.get("summary_en") or "").strip()
        normalized.append({
            "id": str(s.get("id") or f"edition-{today_str}-{i}"),
            "desk": desk,
            "region": str(s.get("region") or "Pakistan & AJK"),
            "date": str(s.get("date") or today_str),
            "title_en": title_en,
            "title_ur": str(s.get("title_ur") or title_en),
            "summary_en": summary_en,
            "summary_ur": str(s.get("summary_ur") or summary_en),
            "body_en": str(s.get("body_en") or summary_en),
            "source_name": str(s.get("source_name") or "Daily INDUSVALE"),
            "source_url": str(s.get("source_url") or "#"),
            "tags": s.get("tags") if isinstance(s.get("tags"), list) else [desk.lower()],
        })
    return normalized


def _call_gemini(api_key, items, today_str):
    prompt = (
        "You are the executive editor of Daily INDUSVALE, a bilingual (English/Urdu) broadsheet and market terminal "
        "covering Pakistan, Azad Jammu & Kashmir (Muzaffarabad, Mirpur, Kotli, Bagh, Rawalakot), Gilgit-Baltistan, "
        "Gulf (Dubai, Abu Dhabi, Riyadh, Jeddah, Doha), UK (London, Birmingham, Bradford, Manchester), "
        "and North America (Toronto, New York). "
        f"Curate up to {MAX_STORIES} fresh, high-signal, non-duplicate stories with exact coverage:\n"
        "- 6 WIRE stories across distinct cities/regions so city filters populate richly.\n"
        "- 4 MARKETS stories (PSX/KSE-100, PKR, bullion, crude, remittances, inflation).\n"
        "- 5 SOCIAL stories (attributed to Reddit, X, Threads, YouTube, LinkedIn, or Substack).\n"
        "- 3 MAGAZINE stories, including a feature on Kashmiri-rooted enterprise, diaspora capital, or valley-to-capital business.\n"
        "Return ONLY a raw JSON array (no markdown fences) of objects with keys: "
        "id, desk (WIRE|MARKETS|SOCIAL|MAGAZINE), region, date (YYYY-MM-DD), "
        "title_en, title_ur, summary_en, summary_ur, body_en, source_name, source_url, tags (array of strings).\n\n"
        f"Items:\n{json.dumps(items[:60], ensure_ascii=False)}"
    )

    client = genai.Client(api_key=api_key)
    text = ""
    try:
        resp = client.models.generate_content(
            model="gemini-4-hydrogen",
            contents=prompt,
            config=types.GenerateContentConfig(temperature=0.35),
        )
        text = (resp.text or "").strip()
    finally:
        client.close()

    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()

    data = json.loads(text)
    if isinstance(data, list) and data:
        return _normalize_stories(data, today_str)
    return []


def synthesize_edition(items, today_str):
    api_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not api_key or not items:
        return fallback_stories(items, today_str)

    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            fut = pool.submit(_call_gemini, api_key, items, today_str)
            result = fut.result(timeout=GEMINI_TIMEOUT_SECONDS)
            if result:
                return result
    except FuturesTimeoutError:
        print(f"Gemini timed out after {GEMINI_TIMEOUT_SECONDS}s; using fallback stories.")
    except Exception as exc:
        print(f"Gemini error ({exc}); using fallback stories.")

    return fallback_stories(items, today_str)


def main():
    AUTO_DIR.mkdir(parents=True, exist_ok=True)
    now = pkt_now()
    today_str = now.strftime("%Y-%m-%d")

    update_market_snapshot()
    news = fetch_feeds(NEWS_FEEDS, limit_per_feed=6, channel="news")
    social = fetch_feeds(SOCIAL_FEEDS, limit_per_feed=7, channel="social")
    print(f"Ingested {len(news)} news items and {len(social)} social items.")

    stories = synthesize_edition(news + social, today_str)
    if not stories:
        latest_path = AUTO_DIR / "latest.json"
        if latest_path.exists():
            print("No new items fetched; keeping existing latest.json.")
            return

    payload = {
        "generated_at": now.strftime("%Y-%m-%d %H:%M PKT"),
        "counts": {"news": len(news), "social": len(social), "published": len(stories)},
        "stories": stories,
    }
    latest_path = AUTO_DIR / "latest.json"
    archive_path = AUTO_DIR / f"{today_str}.json"
    latest_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    archive_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Repopulated {len(stories)} stories in {latest_path.name} and {archive_path.name}.")


if __name__ == "__main__":
    main()
