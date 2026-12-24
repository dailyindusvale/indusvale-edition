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

RSS_FEEDS = [
    ("Pakistan", "https://www.dawn.com/feeds/home"),
    ("Business", "https://www.brecorder.com/feeds/latest-news"),
    ("Kashmir", "https://news.google.com/rss/search?q=Kashmir+OR+AJK+OR+Muzaffarabad&hl=en-PK&gl=PK&ceid=PK:en"),
]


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


def collect_headlines():
    items = []
    for desk, url in RSS_FEEDS:
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:6]:
                items.append({
                    "desk": desk,
                    "title": entry.get("title", "").strip(),
                    "link": entry.get("link", "").strip(),
                    "summary": entry.get("summary", "")[:240].strip(),
                })
        except Exception as exc:
            print(f"RSS error ({desk}): {exc}")
    return items


def generate_stories(raw_items):
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key or not raw_items:
        return []

    prompt = (
        "You are the senior editor of INDUSVALE (bilingual EN/UR Pakistan, Kashmir/AJK & Business digital broadsheet). "
        "Select the 8 most important stories from the RSS headlines below. "
        "Return ONLY a valid JSON array (no markdown fences) where each object has keys: "
        "id (slug), desk (WIRE | MARKETS | MAGAZINE), region, date (YYYY-MM-DD), "
        "title_en, title_ur, summary_en, summary_ur, body_en, source_name, source_url.\n\n"
        f"Headlines:\n{json.dumps(raw_items, ensure_ascii=False)}"
    )

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model="gemini-3.8-flash",
        contents=prompt,
        config=types.GenerateContentConfig(temperature=0.3),
    )
    client.close()

    text = (response.text or "").strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    return json.loads(text)


def main():
    AUTO_DIR.mkdir(parents=True, exist_ok=True)
    update_fx_rates()
    raw_items = collect_headlines()
    stories = generate_stories(raw_items)
    if stories:
        now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5)))
        payload = {"generated_at": now.strftime("%Y-%m-%d %H:%M PKT"), "stories": stories}
        (AUTO_DIR / "latest.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        (AUTO_DIR / f"{now.strftime('%Y-%m-%d')}.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Wrote {len(stories)} stories to content/auto/")
    else:
        print("No new stories generated; keeping previous edition.")


if __name__ == "__main__":
    main()
