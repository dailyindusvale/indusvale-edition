from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
import datetime
import html
import json
import os
from pathlib import Path
import re
import feedparser
import requests
from google import genai
from google.genai import types

ROOT = Path(__file__).resolve().parent.parent
AUTO_DIR = ROOT / "content" / "auto"
MARKET_FILE = ROOT / "data" / "market.json"

HTTP_TIMEOUT = 8
GEMINI_TIMEOUT_SECONDS = 60
MAX_STORIES = 15

NEWS_FEEDS = [
    ("WIRE", "Dawn", "https://www.dawn.com/feeds/home"),
    ("MARKETS", "Business Recorder", "https://www.brecorder.com/feeds/latest-news"),
    ("WIRE", "Pakistan Desk", "https://news.google.com/rss/search?q=Pakistan+(economy+OR+parliament+OR+trade+OR+infrastructure)+when:1d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("WIRE", "Kashmir Desk", "https://news.google.com/rss/search?q=(Srinagar+OR+Muzaffarabad+OR+Gilgit+OR+Skardu+OR+Leh)+Kashmir+when:3d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("MARKETS", "Markets Desk", "https://news.google.com/rss/search?q=(PSX+OR+KSE-100+OR+SBP+OR+IMF+OR+gold+OR+remittances)+Pakistan+when:2d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("MAGAZINE", "Enterprise Desk", "https://news.google.com/rss/search?q=(Kashmir+enterprise+OR+South+Asia+trade+OR+diaspora+investment)+when:7d&hl=en-US&gl=US&ceid=US:en"),
]

SOCIAL_FEEDS = [
    ("SOCIAL", "Reddit Desk", "https://www.reddit.com/r/pakistan+Kashmir/hot/.rss?limit=20"),
    ("SOCIAL", "Global Dispatch", "https://news.google.com/rss/search?q=(Singapore+OR+Dubai+OR+London+OR+Tokyo+OR+Berlin+OR+New+York)+(trade+OR+markets+OR+policy)+when:2d&hl=en-US&gl=US&ceid=US:en"),
]

HEADERS = {
    "User-Agent": "DailyINDUSVALE-Wire/4.0 (+https://indusvale.gt.tc)",
    "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
}

TAG_RE = re.compile(r"<[^>]+>")
ENCODED_TAG_RE = re.compile(r"&lt;[^&]*&gt;", re.IGNORECASE)
URL_RE = re.compile(r"https?://\S+|href\s*=\s*['\"]?\S+", re.IGNORECASE)
WS_RE = re.compile(r"\s+")
SOURCE_SUFFIX_RE = re.compile(r"\s+[-|–—]\s+[A-Za-z0-9 .&/]+$")


def clean_editorial_text(raw, max_len=360):
    if not raw:
        return ""
    text = str(raw)
    for _ in range(3):
        text = html.unescape(text)
        text = TAG_RE.sub(" ", text)
        text = ENCODED_TAG_RE.sub(" ", text)
    text = URL_RE.sub(" ", text)
    text = text.replace('target="_blank"', " ").replace("target='_blank'", " ")
    text = WS_RE.sub(" ", text).strip(" -–—:;\"'")
    if max_len and len(text) > max_len:
        text = text[:max_len].rsplit(" ", 1)[0].rstrip(".,;:") + "..."
    return text


def normalize_region_label(region):
    cleaned = clean_editorial_text(region, 80) or "Pakistan & Kashmir"
    cleaned = re.sub(r"\b(AJK|Azad Jammu\s*&?\s*Kashmir|Ladakh)\b", "Kashmir", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bKashmir\s*(?:&|/|,)?\s*Kashmir\b", "Kashmir", cleaned, flags=re.IGNORECASE)
    return WS_RE.sub(" ", cleaned).strip()


def headline_fingerprint(title):
    words = re.findall(r"[a-z0-9]{3,}", clean_editorial_text(title, 140).lower())
    stop = {"the", "and", "for", "with", "from", "says", "after", "into", "over", "news", "wire", "pakistan", "kashmir"}
    tokens = [w for w in words if w not in stop][:6]
    return " ".join(tokens)


def pkt_now():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5)))


def update_market_snapshot():
    market = {}
    if MARKET_FILE.exists():
        try:
            market = json.loads(MARKET_FILE.read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"Existing market.json unreadable: {exc}")

    prev = dict(market.get("prev") or {})
    for k in ("usd_pkr", "gbp_pkr", "aed_pkr", "sar_pkr", "inr_pkr", "gold_pkr_tola", "wti_usd", "brent_usd", "kse100", "petrol_pkr"):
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
            print(f"Commodities skipped: {exc}")

    market["prev"] = prev
    market["updated_at"] = pkt_now().strftime("%Y-%m-%d %H:%M PKT")
    MARKET_FILE.parent.mkdir(parents=True, exist_ok=True)
    MARKET_FILE.write_text(json.dumps(market, indent=2), encoding="utf-8")
    return market


def fetch_feeds(feeds, limit_per_feed=5, channel="news"):
    out = []
    seen_fps = set()
    for desk, label, url in feeds:
        try:
            res = requests.get(url, headers=HEADERS, timeout=HTTP_TIMEOUT)
            res.raise_for_status()
            parsed = feedparser.parse(res.content)
            for entry in parsed.entries[:limit_per_feed]:
                title = clean_editorial_text(entry.get("title") or "", 160)
                title = SOURCE_SUFFIX_RE.sub("", title).strip()
                fp = headline_fingerprint(title)
                if not title or len(fp) < 8 or fp in seen_fps:
                    continue
                seen_fps.add(fp)
                snippet = clean_editorial_text(entry.get("summary") or "", 280)
                if snippet.lower() == title.lower():
                    snippet = ""
                out.append({
                    "channel": channel,
                    "desk": desk,
                    "source": label,
                    "title": title,
                    "link": (entry.get("link") or "#").strip(),
                    "snippet": snippet,
                })
        except Exception as exc:
            print(f"Feed skipped ({label}): {exc}")
    return out


def fallback_stories(items, today_str):
    stories = []
    seen = set()
    for i, item in enumerate(items):
        if len(stories) >= MAX_STORIES:
            break
        title = clean_editorial_text(item.get("title", ""), 140)
        fp = headline_fingerprint(title)
        if not title or fp in seen:
            continue
        seen.add(fp)
        desk = item.get("desk", "WIRE")
        source = clean_editorial_text(item.get("source", "Daily INDUSVALE"), 40)
        summary = clean_editorial_text(item.get("snippet", ""), 260)
        if not summary:
            summary = f"Dispatch from {source} on developments across the {normalize_region_label(source)} desk."
        stories.append({
            "id": f"wire-{today_str}-{i}",
            "desk": desk,
            "region": normalize_region_label(source),
            "date": today_str,
            "title_en": title,
            "title_ur": title,
            "summary_en": summary,
            "summary_ur": summary,
            "body_en": summary,
            "source_name": source,
            "source_url": item.get("link", "#"),
            "tags": [desk.lower(), "kashmir", "pakistan"],
        })
    return stories


def _normalize_stories(data, today_str):
    out = []
    seen = set()
    for i, s in enumerate(data[:MAX_STORIES]):
        if not isinstance(s, dict):
            continue
        title_en = clean_editorial_text(s.get("title_en") or "", 140)
        fp = headline_fingerprint(title_en)
        if not title_en or fp in seen:
            continue
        seen.add(fp)
        desk = str(s.get("desk") or "WIRE").upper()
        if desk not in {"WIRE", "MARKETS", "SOCIAL", "MAGAZINE"}:
            desk = "WIRE"
        summary_en = clean_editorial_text(s.get("summary_en") or "", 280)
        body_en = clean_editorial_text(s.get("body_en") or summary_en, 700)
        title_ur = clean_editorial_text(s.get("title_ur") or title_en, 160)
        summary_ur = clean_editorial_text(s.get("summary_ur") or summary_en, 320)
        out.append({
            "id": str(s.get("id") or f"edition-{today_str}-{i}"),
            "desk": desk,
            "region": normalize_region_label(s.get("region") or "Pakistan & Kashmir"),
            "date": str(s.get("date") or today_str),
            "title_en": title_en,
            "title_ur": title_ur,
            "summary_en": summary_en or body_en[:240],
            "summary_ur": summary_ur or title_ur,
            "body_en": body_en or summary_en,
            "source_name": clean_editorial_text(s.get("source_name") or "Daily INDUSVALE", 45),
            "source_url": str(s.get("source_url") or "#"),
            "tags": s.get("tags") if isinstance(s.get("tags"), list) else [desk.lower()],
        })
    return out


def _call_gemini(api_key, items, today_str):
    prompt = (
        "You are the senior editor of Daily INDUSVALE, a calm, authoritative bilingual (English/Urdu) broadsheet. "
        "Rewrite the raw items into up to 15 clean, non-duplicate, journalist-grade dispatches. "
        "Style rules: "
        "- Never include URLs, HTML tags, raw source suffixes, or sensationalist repetition. "
        "- Never use the abbreviations/terms AJK or Ladakh; refer to the region as Kashmir (covering Skardu, Leh, Gilgit, Muzaffarabad, and Srinagar). "
        "- Write concise, neutral headlines and crisp 2-sentence summaries in English and idiomatic Urdu. "
        "- Balance WIRE (Pakistan cities + Kashmir), MARKETS, SOCIAL, and MAGAZINE. "
        "Return ONLY a raw JSON array of objects with keys: "
        "id, desk, region, date, title_en, title_ur, summary_en, summary_ur, body_en, source_name, source_url, tags.\n\n"
        f"Items:\n{json.dumps(items[:40], ensure_ascii=False)}"
    )
    client = genai.Client(api_key=api_key)
    try:
        resp = client.models.generate_content(
            model="gemini-4-hydrogen",
            contents=prompt,
            config=types.GenerateContentConfig(temperature=0.25),
        )
        text = (resp.text or "").strip()
    finally:
        client.close()

    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    data = json.loads(text)
    return _normalize_stories(data, today_str) if isinstance(data, list) else []


def synthesize_edition(items, today_str):
    api_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not api_key or not items:
        return fallback_stories(items, today_str)
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            fut = pool.submit(_call_gemini, api_key, items, today_str)
            result = fut.result(timeout=GEMINI_TIMEOUT_SECONDS)
            if len(result) >= 6:
                return result
    except FuturesTimeoutError:
        print(f"Gemini timed out after {GEMINI_TIMEOUT_SECONDS}s; using clean fallback.")
    except Exception as exc:
        print(f"Gemini error ({exc}); using clean fallback.")
    return fallback_stories(items, today_str)


def main():
    AUTO_DIR.mkdir(parents=True, exist_ok=True)
    now = pkt_now()
    today_str = now.strftime("%Y-%m-%d")

    update_market_snapshot()
    news = fetch_feeds(NEWS_FEEDS, limit_per_feed=5, channel="news")
    social = fetch_feeds(SOCIAL_FEEDS, limit_per_feed=5, channel="social")
    stories = synthesize_edition(news + social, today_str)
    if not stories:
        return

    payload = {
        "generated_at": now.strftime("%Y-%m-%d %H:%M PKT"),
        "counts": {"news": len(news), "social": len(social), "published": len(stories)},
        "stories": stories,
    }
    (AUTO_DIR / "latest.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    (AUTO_DIR / f"{today_str}.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Published {len(stories)} clean stories.")


if __name__ == "__main__":
    main()
