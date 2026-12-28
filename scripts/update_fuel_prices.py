import datetime
import html
import json
import os
from pathlib import Path
import re
from urllib.parse import quote
import feedparser
import requests
from google import genai
from google.genai import types

ROOT = Path(__file__).resolve().parent.parent
FUEL_FILE = ROOT / "data" / "fuel.json"
MARKET_FILE = ROOT / "data" / "market.json"

PKT = datetime.timezone(datetime.timedelta(hours=5))
HTTP_TIMEOUT = 10

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

# Official Pakistan Public Holidays (2026–2027) — no OGRA price revisions on holidays or weekends
PAKISTAN_PUBLIC_HOLIDAYS = {
    "2026-12-25": "Quaid-e-Azam Day / Christmas",
    "2027-01-01": "New Year Bank Holiday",
    "2027-02-05": "Kashmir Solidarity Day",
    "2027-03-10": "Eid-ul-Fitr",
    "2027-03-11": "Eid-ul-Fitr Holiday",
    "2027-03-12": "Eid-ul-Fitr Holiday",
    "2027-03-23": "Pakistan Day",
    "2027-05-01": "Labour Day",
    "2027-05-17": "Eid-ul-Azha",
    "2027-05-18": "Eid-ul-Azha Holiday",
    "2027-05-28": "Youm-e-Takbeer",
    "2027-06-14": "Ashura (9th Muharram)",
    "2027-06-15": "Ashura (10th Muharram)",
    "2027-08-14": "Independence Day",
    "2027-08-15": "Eid Milad-un-Nabi",
    "2027-11-09": "Allama Iqbal Day",
    "2027-12-25": "Quaid-e-Azam Day / Christmas",
}

# Verified baseline rates (Effective Dec 28–29, 2026, OGRA / PSO Pakistan)
DEFAULT_PRODUCTS = {
    "petrol": {
        "name_en": "Petrol (Super / MS)",
        "name_ur": "پیٹرول (سپر)",
        "unit": "Litre",
        "yesterday": 305.00,
        "today": 305.00,
        "effective_date": "2026-12-25",
        "min_bound": 150.0,
        "max_bound": 600.0,
    },
    "hsd": {
        "name_en": "High-Speed Diesel (HSD)",
        "name_ur": "ہائی اسپیڈ ڈیزل",
        "unit": "Litre",
        "yesterday": 314.00,
        "today": 314.00,
        "effective_date": "2026-12-24",
        "min_bound": 150.0,
        "max_bound": 600.0,
    },
    "kerosene": {
        "name_en": "Kerosene Oil (SKO)",
        "name_ur": "مٹی کا تیل (کیروسین)",
        "unit": "Litre",
        "yesterday": 229.34,
        "today": 229.16,
        "effective_date": "2026-12-26",
        "min_bound": 100.0,
        "max_bound": 500.0,
    },
    "ldo": {
        "name_en": "Light Diesel Oil (LDO)",
        "name_ur": "لائٹ ڈیزل آئل",
        "unit": "Litre",
        "yesterday": 182.39,
        "today": 183.55,
        "effective_date": "2026-12-24",
        "min_bound": 100.0,
        "max_bound": 450.0,
    },
    "hobc": {
        "name_en": "Hi-Octane (HOBC)",
        "name_ur": "ہائی آکٹین",
        "unit": "Litre",
        "yesterday": 385.00,
        "today": 385.00,
        "effective_date": "2026-12-08",
        "min_bound": 200.0,
        "max_bound": 700.0,
    },
    "lpg": {
        "name_en": "LPG (Domestic)",
        "name_ur": "ایل پی جی (فی کلو)",
        "unit": "Kg",
        "yesterday": 478.51,
        "today": 478.51,
        "effective_date": "2026-12-09",
        "min_bound": 150.0,
        "max_bound": 850.0,
    },
}

FUEL_SEARCH_FEEDS = [
    ("OGRA / News", "https://news.google.com/rss/search?q=(OGRA+OR+OGDCL+OR+PSO)+(petrol+OR+diesel)+price+Pakistan+when:2d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("OGDCL / Facebook", "https://www.bing.com/news/search?q=OGRA+OR+OGDCL+Facebook+petrol+diesel+price+Pakistan+today&format=rss"),
    ("Finance / Profit", "https://news.google.com/rss/search?q=%22petrol+price%22+Pakistan+Rs+litre+diesel+when:2d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("Kerosene / LDO", "https://news.google.com/rss/search?q=(kerosene+OR+%22light+diesel%22)+price+Pakistan+OGRA+when:5d&hl=en-PK&gl=PK&ceid=PK:en"),
]

TRACKER_URLS = [
    ("Shareide Tracker", "https://shareide.com/petrol-price-pakistan"),
    ("StartupPakistan OGRA", "https://startuppakistan.com.pk/kerosene-oil-price-in-pakistan/"),
    ("OGRA Official", "https://www.ogra.org.pk/"),
]

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")


def pkt_now():
    return datetime.datetime.now(PKT)


def load_fuel_state():
    if FUEL_FILE.exists():
        try:
            data = json.loads(FUEL_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("products"), dict):
                # Ensure all 6 products exist with bounds
                for k, default_v in DEFAULT_PRODUCTS.items():
                    if k not in data["products"]:
                        data["products"][k] = dict(default_v)
                    else:
                        for field in ("name_en", "name_ur", "unit", "min_bound", "max_bound"):
                            data["products"][k].setdefault(field, default_v[field])
                return data
        except Exception as exc:
            print(f"Fuel JSON read warning: {exc}")
    now = pkt_now()
    return {
        "updated_at": now.strftime("%Y-%m-%d %H:%M PKT"),
        "price_date": now.strftime("%Y-%m-%d"),
        "status": "Active — Working Day Rate",
        "is_holiday_or_weekend": False,
        "holiday_name": "",
        "sources_checked": ["OGRA", "OGDCL / Facebook", "PSO", "Pakistan News Wires"],
        "products": {k: dict(v) for k, v in DEFAULT_PRODUCTS.items()},
        "history": [
            {"date": "2026-12-28", "petrol": 305.00, "hsd": 314.00, "kerosene": 229.16, "ldo": 183.55, "note": "Rates retained by OGRA"},
            {"date": "2026-12-25", "petrol": 305.00, "hsd": 314.00, "kerosene": 229.34, "ldo": 183.55, "note": "Petrol revised +Rs 2.00/L"},
        ],
    }


def collect_live_snippets():
    snippets = []
    sources_hit = []

    for label, url in FUEL_SEARCH_FEEDS:
        try:
            r = requests.get(url, headers=HEADERS, timeout=HTTP_TIMEOUT)
            if r.status_code != 200:
                continue
            parsed = feedparser.parse(r.content)
            if parsed.entries:
                sources_hit.append(label)
            for entry in parsed.entries[:5]:
                t = WS_RE.sub(" ", html.unescape(TAG_RE.sub(" ", str(entry.get("title") or "")))).strip()
                s = WS_RE.sub(" ", html.unescape(TAG_RE.sub(" ", str(entry.get("summary") or "")))).strip()
                if t:
                    snippets.append(f"[{label}] {t} — {s[:260]}")
        except Exception as exc:
            print(f"Fuel feed skipped ({label}): {exc}")

    for label, url in TRACKER_URLS:
        try:
            r = requests.get(url, headers=HEADERS, timeout=HTTP_TIMEOUT)
            if r.status_code != 200:
                continue
            text = WS_RE.sub(" ", html.unescape(TAG_RE.sub(" ", r.text[:160000]))).strip()
            # Pull compact windows around petrol / diesel / kerosene mentions
            for kw in ("Petrol (Super)", "High Speed Diesel", "Kerosene", "Light diesel", "Hi-Octane", "LPG"):
                idx = text.lower().find(kw.lower())
                if idx != -1:
                    snippets.append(f"[{label}] {text[max(0, idx - 60): idx + 220]}")
            sources_hit.append(label)
        except Exception as exc:
            print(f"Fuel page skipped ({label}): {exc}")

    return snippets, sorted(set(sources_hit))


def regex_extract_prices(snippets):
    blob = "\n".join(snippets)
    found = {}
    patterns = {
        "petrol": [
            r"petrol(?:\s*\(super\)|\s+super|\s+price)?[^0-9]{0,45}rs\.?\s*(\d{3}(?:\.\d{1,2})?)",
            r"motor\s+spirit[^0-9]{0,35}rs\.?\s*(\d{3}(?:\.\d{1,2})?)",
        ],
        "hsd": [
            r"high[\s-]+speed\s+diesel(?:\s*\(hsd\))?[^0-9]{0,45}rs\.?\s*(\d{3}(?:\.\d{1,2})?)",
            r"\bdiesel(?:\s+price|\s+rate)?[^0-9]{0,35}rs\.?\s*(\d{3}(?:\.\d{1,2})?)",
        ],
        "kerosene": [
            r"kerosene(?:\s+oil)?[^0-9]{0,40}rs\.?\s*(\d{3}(?:\.\d{1,2})?)",
        ],
        "ldo": [
            r"light\s+diesel(?:\s+oil)?[^0-9]{0,40}rs\.?\s*(\d{3}(?:\.\d{1,2})?)",
        ],
        "hobc": [
            r"hi[\s-]+octane[^0-9]{0,40}rs\.?\s*(\d{3}(?:\.\d{1,2})?)",
        ],
        "lpg": [
            r"\blpg\b[^0-9]{0,45}rs\.?\s*(\d{3}(?:\.\d{1,2})?)\s*(?:/|per)\s*kg",
        ],
    }
    for key, plist in patterns.items():
        bounds = DEFAULT_PRODUCTS[key]
        for pat in plist:
            matches = re.findall(pat, blob, flags=re.IGNORECASE)
            valid = []
            for m in matches:
                try:
                    val = round(float(m), 2)
                    if bounds["min_bound"] <= val <= bounds["max_bound"]:
                        valid.append(val)
                except ValueError:
                    continue
            if valid:
                # Most frequent consensus value across snippets
                found[key] = max(set(valid), key=valid.count)
                break
    return found


def gemini_extract_prices(api_key, snippets, current_products):
    if not api_key or not snippets:
        return {}
    prompt = (
        "You are a Pakistan energy markets data verifier. Extract the latest official Pakistan petroleum prices in PKR "
        "from the snippets below (OGRA / Ministry of Finance / PSO / OGDCL / news reports).\n"
        "Only return a number if explicitly stated in the snippets; otherwise return null for that key.\n"
        f"Current known values for sanity reference: {json.dumps({k: v['today'] for k, v in current_products.items()})}\n"
        "Return ONLY a JSON object with exact keys: petrol, hsd, kerosene, ldo, hobc, lpg, announcement_note.\n\n"
        + "\n".join(snippets[:24])
    )
    client = genai.Client(api_key=api_key)
    try:
        for model_id in ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-2.5-flash-lite"):
            try:
                resp = client.models.generate_content(
                    model=model_id,
                    contents=prompt,
                    config=types.GenerateContentConfig(temperature=0.0, response_mime_type="application/json"),
                )
                text = (resp.text or "").strip()
                if text.startswith("```"):
                    text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
                data = json.loads(text)
                if isinstance(data, dict):
                    out = {}
                    for k, bounds in DEFAULT_PRODUCTS.items():
                        val = data.get(k)
                        if isinstance(val, (int, float)) and bounds["min_bound"] <= float(val) <= bounds["max_bound"]:
                            out[k] = round(float(val), 2)
                    if data.get("announcement_note"):
                        out["_note"] = str(data["announcement_note"])[:140]
                    return out
            except Exception as exc:
                print(f"Fuel Gemini {model_id} skipped: {exc}")
    finally:
        client.close()
    return {}


def sync_petrol_to_market_json(petrol_today, petrol_yesterday):
    if not MARKET_FILE.exists():
        return
    try:
        m = json.loads(MARKET_FILE.read_text(encoding="utf-8"))
        m["petrol_pkr"] = round(float(petrol_today), 2)
        m.setdefault("prev", {})["petrol_pkr"] = round(float(petrol_yesterday), 2)
        pct = round(((petrol_today - petrol_yesterday) / petrol_yesterday) * 100.0, 2) if petrol_yesterday > 0 else 0.0
        m.setdefault("changes", {})["petrol_pkr"] = pct
        MARKET_FILE.write_text(json.dumps(m, indent=2), encoding="utf-8")
    except Exception as exc:
        print(f"Market petrol sync warning: {exc}")


def main():
    FUEL_FILE.parent.mkdir(parents=True, exist_ok=True)
    state = load_fuel_state()
    now = pkt_now()
    today_str = now.strftime("%Y-%m-%d")
    force_check = (os.environ.get("FORCE_CHECK") or "").strip().lower() in ("1", "true", "yes")

    # Pakistan weekend (Saturday=5, Sunday=6) or Public Holiday check
    holiday_name = PAKISTAN_PUBLIC_HOLIDAYS.get(today_str, "")
    is_weekend = now.weekday() >= 5
    is_closed = is_weekend or bool(holiday_name)

    if is_closed and not force_check:
        reason = holiday_name if holiday_name else f"{now.strftime('%A')} (Weekend)"
        # Prices do not change on weekends or Pakistan public holidays: carry forward unchanged
        if state.get("price_date") != today_str:
            for item in state["products"].values():
                item["yesterday"] = item["today"]
            state["price_date"] = today_str
        state["is_holiday_or_weekend"] = True
        state["holiday_name"] = reason
        state["status"] = f"No Revision — {reason} (OGRA Working-Day Schedule)"
        state["updated_at"] = now.strftime("%Y-%m-%d %H:%M PKT")
        FUEL_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
        sync_petrol_to_market_json(state["products"]["petrol"]["today"], state["products"]["petrol"]["yesterday"])
        print(f"Fuel check skipped (non-working day: {reason}). Previous tariff held.")
        return

    # Working day 11:00 PM PKT check across OGRA, OGDCL/Facebook mentions, PSO & news wires
    snippets, sources_hit = collect_live_snippets()
    api_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    extracted = gemini_extract_prices(api_key, snippets, state["products"])
    note = extracted.pop("_note", "")
    regex_found = regex_extract_prices(snippets)

    # Merge Gemini + regex consensus (reject unrealistic >15% single-day jumps)
    merged_new = {}
    for k in DEFAULT_PRODUCTS:
        cand = extracted.get(k) if k in extracted else regex_found.get(k)
        if cand is None:
            continue
        curr = float(state["products"][k]["today"])
        if curr > 0 and abs(cand - curr) / curr > 0.15:
            print(f"Fuel sanity guard rejected outlier for {k}: {cand} vs {curr}")
            continue
        merged_new[k] = round(float(cand), 2)

    is_new_day = state.get("price_date") != today_str
    any_changed = False

    # Effective date for an 11:00 PM PKT announcement is the upcoming midnight day (or today if forced daytime check)
    eff_date = (now + datetime.timedelta(days=1)).strftime("%Y-%m-%d") if now.hour >= 21 else today_str

    for k, item in state["products"].items():
        old_today = round(float(item["today"]), 2)
        new_val = merged_new.get(k, old_today)
        if is_new_day:
            item["yesterday"] = old_today
        if abs(new_val - old_today) >= 0.01:
            if not is_new_day:
                item["yesterday"] = old_today
            item["today"] = new_val
            item["effective_date"] = eff_date
            any_changed = True

    state["price_date"] = today_str
    state["is_holiday_or_weekend"] = False
    state["holiday_name"] = ""
    state["updated_at"] = now.strftime("%Y-%m-%d %H:%M PKT")
    state["sources_checked"] = sorted(set((state.get("sources_checked") or []) + sources_hit))
    if any_changed:
        state["status"] = note or f"Revised Rates Notified (Effective {eff_date})"
    else:
        state["status"] = note or f"Verified at {now.strftime('%I:%M %p PKT')} — Rates Unchanged"

    # Append daily record to permanent fuel price history (deduplicated by date)
    hist = [h for h in (state.get("history") or []) if h.get("date") != eff_date]
    hist.insert(0, {
        "date": eff_date,
        "petrol": state["products"]["petrol"]["today"],
        "hsd": state["products"]["hsd"]["today"],
        "kerosene": state["products"]["kerosene"]["today"],
        "ldo": state["products"]["ldo"]["today"],
        "note": state["status"],
    })
    state["history"] = hist[:90]

    FUEL_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    sync_petrol_to_market_json(state["products"]["petrol"]["today"], state["products"]["petrol"]["yesterday"])
    print(f"Fuel update complete ({today_str}): petrol={state['products']['petrol']['today']} hsd={state['products']['hsd']['today']} changed={any_changed} sources={sources_hit}")


if __name__ == "__main__":
    main()
