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
MAX_STORIES = 16

NEWS_FEEDS = [
    ("WIRE", "Dawn", "https://www.dawn.com/feeds/home"),
    ("MARKETS", "Business Recorder", "https://www.brecorder.com/feeds/latest-news"),
    ("WIRE", "Pakistan", "https://news.google.com/rss/search?q=Pakistan+(economy+OR+parliament+OR+trade+OR+infrastructure+OR+Karachi+OR+Lahore+OR+Islamabad+OR+Quetta+OR+Peshawar)+when:1d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("WIRE", "Kashmir", "https://news.google.com/rss/search?q=(Srinagar+OR+Muzaffarabad+OR+Mirpur+OR+Gilgit+OR+Skardu)+Kashmir+when:3d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("MARKETS", "Markets", "https://news.google.com/rss/search?q=(PSX+OR+KSE-100+OR+SBP+OR+IMF+OR+gold+OR+crude+OR+remittances)+Pakistan+when:2d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("MAGAZINE", "Enterprise", "https://news.google.com/rss/search?q=(Kashmir+enterprise+OR+South+Asia+trade+OR+global+capital)+when:7d&hl=en-US&gl=US&ceid=US:en"),
]

SOCIAL_FEEDS = [
    ("SOCIAL", "Reddit", "https://www.reddit.com/r/pakistan+Kashmir/hot/.rss?limit=20"),
    ("SOCIAL", "Global Wire", "https://news.google.com/rss/search?q=(Singapore+OR+Dubai+OR+London+OR+Tokyo+OR+Berlin+OR+Paris+OR+New+York+OR+Sydney)+(markets+OR+policy+OR+trade)+when:2d&hl=en-US&gl=US&ceid=US:en"),
]

HEADERS = {
    "User-Agent": "DailyINDUSVALE-Wire/6.0 (+https://indusvale.gt.tc)",
    "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
}

TAG_RE = re.compile(r"<[^>]+>")
ENCODED_TAG_RE = re.compile(r"&lt;[^&]*&gt;", re.IGNORECASE)
FRAGMENT_TAG_RE = re.compile(r"</?\s*(?:a|p|div|span|br|font|href|target)[^>]*>", re.IGNORECASE)
URL_RE = re.compile(r"https?://\S+|www\.\S+|href\s*=\s*['\"]?[^'\">\s]+|target\s*=\s*['\"]?[^'\">\s]+", re.IGNORECASE)
WS_RE = re.compile(r"\s+")
SOURCE_SUFFIX_RE = re.compile(r"\s+[-|–—]\s+[A-Za-z0-9 .&/]+$")
FORBIDDEN_TERMS_RE = re.compile(r"\b(ajk|azad jammu\s*&?\s*kashmir|ladakh|leh)\b", re.IGNORECASE)


def scrub_prose(raw, max_len=420):
    if not raw:
        return ""
    text = str(raw)
    for _ in range(4):
        text = html.unescape(text)
        text = TAG_RE.sub(" ", text)
        text = ENCODED_TAG_RE.sub(" ", text)
        text = FRAGMENT_TAG_RE.sub(" ", text)
    text = URL_RE.sub(" ", text)
    text = FORBIDDEN_TERMS_RE.sub("Kashmir", text)
    text = WS_RE.sub(" ", text).strip(" -–—:;\"'<>")
    if max_len and len(text) > max_len:
        text = text[:max_len].rsplit(" ", 1)[0].rstrip(".,;:") + "."
    return text


def fingerprint(title):
    words = re.findall(r"[a-z0-9]{3,}", scrub_prose(title, 160).lower())
    stop = {"the", "and", "for", "with", "from", "says", "after", "into", "over", "news", "wire", "pakistan", "kashmir"}
    return " ".join([w for w in words if w not in stop][:6])


def pkt_now():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5)))


def update_market_snapshot():
    market = {}
    if MARKET_FILE.exists():
        try:
            market = json.loads(MARKET_FILE.read_text(encoding="utf-8"))
        except Exception:
            market = {}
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
        print(f"FX skipped: {exc}")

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


def fetch_feeds(feeds, limit_per_feed=5, channel="news"):
    out = []
    seen = set()
    for desk, label, url in feeds:
        try:
            res = requests.get(url, headers=HEADERS, timeout=HTTP_TIMEOUT)
            res.raise_for_status()
            parsed = feedparser.parse(res.content)
            for entry in parsed.entries[:limit_per_feed]:
                title = SOURCE_SUFFIX_RE.sub("", scrub_prose(entry.get("title") or "", 150)).strip()
                fp = fingerprint(title)
                if not title or len(fp) < 8 or fp in seen:
                    continue
                seen.add(fp)
                summary = scrub_prose(entry.get("summary") or "", 360)
                if summary.lower() == title.lower():
                    summary = ""
                out.append({
                    "channel": channel,
                    "desk": desk,
                    "source": label,
                    "title": title,
                    "summary": summary,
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
        title = scrub_prose(item.get("title", ""), 130)
        fp = fingerprint(title)
        if not title or fp in seen:
            continue
        seen.add(fp)
        desk = item.get("desk", "WIRE")
        source = scrub_prose(item.get("source", "INDUSVALE"), 30)
        summary = scrub_prose(item.get("summary", ""), 280)
        if not summary:
            summary = f"{title}. Correspondents on the {source} desk are tracking official filings, market reactions, and policy developments."
        body = (
            f"{summary} Editorial teams across Islamabad, Karachi, Kashmir, and international bureaus "
            f"continue verifying primary records, institutional statements, and cross-border trade impacts for this edition."
        )
        stories.append({
            "id": f"wire-{today_str}-{i}",
            "desk": desk,
            "region": source,
            "date": today_str,
            "title_en": title,
            "title_ur": title,
            "summary_en": summary,
            "summary_ur": summary,
            "body_en": body,
            "source_name": source,
            "tags": [desk.lower()],
        })
    return stories


def _normalize(data, today_str):
    stories = []
    seen = set()
    for i, s in enumerate(data[:MAX_STORIES]):
        if not isinstance(s, dict):
            continue
        title_en = scrub_prose(s.get("title_en") or "", 135)
        fp = fingerprint(title_en)
        if not title_en or fp in seen:
            continue
        seen.add(fp)
        desk = str(s.get("desk") or "WIRE").upper()
        if desk not in {"WIRE", "MARKETS", "SOCIAL", "MAGAZINE"}:
            desk = "WIRE"
        summary_en = scrub_prose(s.get("summary_en") or "", 300)
        body_en = scrub_prose(s.get("body_en") or summary_en, 1100)
        title_ur = scrub_prose(s.get("title_ur") or title_en, 155)
        summary_ur = scrub_prose(s.get("summary_ur") or summary_en, 360)
        stories.append({
            "id": str(s.get("id") or f"edition-{today_str}-{i}"),
            "desk": desk,
            "region": scrub_prose(s.get("region") or "Kashmir", 40),
            "date": str(s.get("date") or today_str),
            "title_en": title_en,
            "title_ur": title_ur,
            "summary_en": summary_en or body_en[:260],
            "summary_ur": summary_ur or title_ur,
            "body_en": body_en or summary_en,
            "source_name": scrub_prose(s.get("source_name") or "INDUSVALE", 35),
            "tags": [desk.lower()],
        })
    return stories


def _call_gemini(api_key, items, today_str):
    prompt = (
        "You are the Editor-in-Chief of Daily INDUSVALE, a global broadsheet and markets terminal built to "
        "Reuters and Financial Times standards. Rewrite the raw inputs into 16 complete, authoritative, "
        "non-duplicate dispatches.\n"
        "Strict rules:\n"
        "- Zero HTML tags, zero URLs, zero links, zero raw source suffixes.\n"
        "- Never use the words AJK, Azad Jammu & Kashmir, Ladakh, or Leh; refer to the region strictly as Kashmir "
        "(covering Skardu, Gilgit, Muzaffarabad, Mirpur, Srinagar).\n"
        "- Every story must have a crisp, complete summary_en (2-3 sentences), natural Urdu summary_ur, and a "
        "complete two-paragraph body_en.\n"
        "- Balance WIRE, MARKETS, SOCIAL, and MAGAZINE across Pakistan cities, Kashmir, and global capitals.\n"
        "Return ONLY a raw JSON array of objects with keys: id, desk, region, date, title_en, title_ur, "
        "summary_en, summary_ur, body_en, source_name, tags.\n\n"
        f"Inputs:\n{json.dumps(items[:42], ensure_ascii=False)}"
    )
    client = genai.Client(api_key=api_key)
    try:
        resp = client.models.generate_content(
            model="gemini-4-hydrogen",
            contents=prompt,
            config=types.GenerateContentConfig(temperature=0.2),
        )
        text = (resp.text or "").strip()
    finally:
        client.close()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    data = json.loads(text)
    return _normalize(data, today_str) if isinstance(data, list) else []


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
        print("Gemini timed out; using clean fallback.")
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
    print(f"Published {len(stories)} stories.")


if __name__ == "__main__":
    main()
