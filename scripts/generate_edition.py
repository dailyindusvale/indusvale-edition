import base64
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
import datetime
import hashlib
import html
from io import BytesIO
import json
import os
from pathlib import Path
import re
import feedparser
from PIL import Image
import requests
from google import genai
from google.genai import types

ROOT = Path(__file__).resolve().parent.parent
AUTO_DIR = ROOT / "content" / "auto"
ARCHIVE_DIR = ROOT / "content" / "archive"
ARCHIVE_FILE = ARCHIVE_DIR / "stories.json"
MAGAZINE_DIR = ROOT / "content" / "magazine"
WEEKLY_STATE_FILE = MAGAZINE_DIR / "weekly_state.json"
MEDIA_DIR = ROOT / "content" / "media"
MARKET_FILE = ROOT / "data" / "market.json"

HTTP_TIMEOUT = 10
GEMINI_TIMEOUT_SECONDS = 65
IMAGE_TIMEOUT_SECONDS = 45
MAX_NEW_STORIES_PER_RUN = 16
MAX_AI_IMAGES_PER_RUN = 6

TEXT_MODELS = ("gemini-4-hydrogen", "gemini-3.8-flash", "gemini-2.5-flash")
IMAGE_MODELS = ("gemini-3.1-flash-lite-image", "gemini-nano-banana-3")

# 1 Pakistani tola = 11.6638038 g; 1 troy oz = 31.1034768 g => exact ratio 0.375
TOLA_PER_TROY_OZ = 11.6638038 / 31.1034768

NEWS_FEEDS = [
    ("WIRE", "Dawn", "https://www.dawn.com/feeds/home"),
    ("WIRE", "Pakistan", "https://news.google.com/rss/search?q=Pakistan+(economy+OR+parliament+OR+policy+OR+Karachi+OR+Lahore+OR+Islamabad+OR+Quetta+OR+Peshawar)+when:2d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("WIRE", "Kashmir", "https://news.google.com/rss/search?q=(Srinagar+OR+Muzaffarabad+OR+Mirpur+OR+Gilgit+OR+Skardu)+Kashmir+when:4d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("MARKETS", "Business Recorder", "https://www.brecorder.com/feeds/latest-news"),
    ("MARKETS", "Markets", "https://news.google.com/rss/search?q=(PSX+OR+KSE-100+OR+SBP+OR+IMF+OR+gold+OR+crude+OR+remittances+OR+rupee)+Pakistan+when:2d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("MAGAZINE", "Enterprise", "https://news.google.com/rss/search?q=(Kashmir+business+OR+tourism+OR+heritage+OR+South+Asia+entrepreneurship+OR+diaspora+capital)+when:7d&hl=en-US&gl=US&ceid=US:en"),
]

SOCIAL_FEEDS = [
    ("SOCIAL", "Reddit", "https://www.reddit.com/r/pakistan+Kashmir/hot/.rss?limit=20"),
    ("SOCIAL", "Global Wire", "https://news.google.com/rss/search?q=(Singapore+OR+Dubai+OR+London+OR+Tokyo+OR+Berlin+OR+Paris+OR+New+York+OR+Sydney)+(markets+OR+policy+OR+trade)+when:2d&hl=en-US&gl=US&ceid=US:en"),
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json, application/rss+xml, application/xml, text/html;q=0.9, */*;q=0.8",
}

TAG_RE = re.compile(r"<[^>]+>")
ENCODED_TAG_RE = re.compile(r"&lt;[^&]*&gt;", re.IGNORECASE)
FRAGMENT_TAG_RE = re.compile(r"</?\s*(?:a|p|div|span|br|font|href|target|img)[^>]*>", re.IGNORECASE)
URL_RE = re.compile(r"https?://\S+|www\.\S+|href\s*=\s*['\"]?[^'\">\s]+|target\s*=\s*['\"]?[^'\">\s]+", re.IGNORECASE)
IMG_SRC_RE = re.compile(r'<img[^>]+src=["\'](https?://[^"\']+)["\']', re.IGNORECASE)
OG_IMAGE_RE = re.compile(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\'](https?://[^"\']+)["\']', re.IGNORECASE)
WS_RE = re.compile(r"\s+")
SOURCE_SUFFIX_RE = re.compile(r"\s+[-|–—]\s+[A-Za-z0-9 .&/]+$")
FORBIDDEN_TERMS_RE = re.compile(r"\b(ajk|azad jammu\s*&?\s*kashmir|ladakh|leh)\b", re.IGNORECASE)
DANGLING_WORDS = {
    "the", "a", "an", "of", "in", "to", "for", "with", "on", "at", "by",
    "from", "and", "or", "as", "is", "are", "was", "were", "that", "which",
    "into", "over", "after", "under", "its", "their", "his", "her",
}

KASHMIR_TYCOONS = [
    ("Mian Muhammad Mansha", "Industrialist & Banking Pioneer with Kashmiri Roots", "Nishat Group, MCB Bank, textiles, power, and regional banking"),
    ("Sir Anwar Pervez", "Founder of Bestway Group (Originating from Kashmir-Potohar Corridor)", "Global wholesale, Bestway Cement, United Bank Limited, and UK-Pakistan enterprise"),
    ("Chaudhary Mohammad Sarwar", "Cash-and-Carry Retail Entrepreneur & Philanthropist", "United Wholesale Scotland, diaspora entrepreneurship, and civic leadership"),
    ("Mian Muhammad Latif", "Founder of Chenab Group & Textile Export Architect", "ChenOne retail, integrated textiles, and international export corridors"),
    ("Haji Ghulam Ahmad Mir", "Heritage Kashmiri Carpet & Craft Export Visionary", "Hand-knotted silk carpets, artisan cooperatives, and European luxury markets"),
    ("Lord Zameer Choudrey", "Chief Executive of Bestway Group & Industrial Investor", "Cross-border capital, cement manufacturing, and retail finance"),
    ("Mushtaq Ahmad Chaya", "Kashmir Hospitality & Tourism Pioneer", "Luxury valley hotels, year-round mountain hospitality, and local employment"),
    ("Khawaja Tariq Rahim & Kashmiri Legal-Commercial Guilds", "Builders of Modern Trade Chambers", "Cross-regional commercial arbitration, enterprise associations, and trade"),
]

KASHMIR_HERITAGE_SITES = [
    ("Sharda Peeth & Neelum Valley", "Muzaffarabad", "Ancient temple-university ruins overlooking the turquoise Neelum River amid cedar peaks"),
    ("Shalimar Bagh", "Srinagar", "17th-century terraced Mughal garden with chinar avenues, marble pavilions, and cascading fountains"),
    ("Kharpocho Fort & Skardu Rock", "Skardu", "16th-century hilltop fortress commanding panoramic views of the Indus River and Karakoram peaks"),
    ("Pari Mahal", "Srinagar", "Seven-terraced historic astronomical observatory and garden overlooking Dal Lake"),
    ("Red Fort of Muzaffarabad", "Muzaffarabad", "16th-century Chak-dynasty sandstone fortification perched along the bend of the Neelum River"),
    ("Ramkot Fort & Mangla Lake", "Mirpur", "Centuries-old hillside stone fort surrounded on three sides by the blue waters of Mangla reservoir"),
    ("Baltit & Gilgit Silk Route Caravanserais", "Gilgit", "High-altitude Himalayan heritage citadels and ancient Silk Road trading passes"),
    ("Martand & Valley Stone Architecture", "Srinagar", "Monumental carved limestone temple colonnades set on a highland plateau above the Kashmir valley"),
]


def pkt_now():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5)))


# ---------------------------------------------------------------------------
# FOOLPROOF MULTI-SOURCE MARKET ENGINE (TRUE PRIOR-SESSION CLOSE & DELTAS)
# ---------------------------------------------------------------------------

def _pct_change(curr, prev):
    try:
        c, p = float(curr), float(prev)
        if p == 0:
            return None
        return round(((c - p) / p) * 100.0, 2)
    except Exception:
        return None


def fetch_yahoo_quote(symbol):
    """Fetch latest price & true previous trading-session close from Yahoo Finance."""
    for host in ("query1.finance.yahoo.com", "query2.finance.yahoo.com"):
        url = f"https://{host}/v8/finance/chart/{symbol}?interval=1d&range=7d"
        try:
            res = requests.get(url, headers=HEADERS, timeout=HTTP_TIMEOUT)
            if res.status_code != 200:
                continue
            payload = res.json()
            result = (payload.get("chart") or {}).get("result") or []
            if not result:
                continue
            item = result[0]
            meta = item.get("meta") or {}
            quote = ((item.get("indicators") or {}).get("quote") or [{}])[0]
            closes = [float(v) for v in (quote.get("close") or []) if isinstance(v, (int, float)) and v > 0]

            price = meta.get("regularMarketPrice")
            if not isinstance(price, (int, float)) or price <= 0:
                price = closes[-1] if closes else None
            if not price:
                continue
            price = float(price)

            # Determine true prior trading-day close (never equal to current bar on flat weekends)
            prev_close = None
            if len(closes) >= 2:
                # If last bar matches live price, closes[-2] is the prior session's close
                if abs(closes[-1] - price) / max(price, 1e-9) < 0.0005:
                    prev_close = closes[-2]
                else:
                    prev_close = closes[-1]
            if not prev_close:
                for k in ("previousClose", "chartPreviousClose"):
                    v = meta.get(k)
                    if isinstance(v, (int, float)) and v > 0:
                        prev_close = float(v)
                        break

            # If still equal (e.g. illiquid/holiday duplicate bar), step back one bar in closes
            if prev_close and abs(prev_close - price) < 1e-9 and len(closes) >= 3:
                for c in reversed(closes[:-1]):
                    if abs(c - price) > 1e-9:
                        prev_close = c
                        break

            pct = _pct_change(price, prev_close) if prev_close else None
            return {"price": price, "prev": prev_close, "pct": pct}
        except Exception as exc:
            print(f"Yahoo {symbol} ({host}) skipped: {exc}")
    return None


def fetch_fawaz_fx_pair():
    """Fetch live + prior-day USD rates (FX + XAU gold) from jsDelivr CDN (zero rate-limits)."""
    today_utc = datetime.datetime.now(datetime.timezone.utc).date()

    def _get_tag(tag):
        for base in (
            f"https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@{tag}/v1/currencies/usd.json",
            f"https://{tag}.currency-api.pages.dev/v1/currencies/usd.json",
        ):
            try:
                r = requests.get(base, headers=HEADERS, timeout=HTTP_TIMEOUT)
                if r.status_code == 200:
                    data = r.json()
                    usd = data.get("usd") or {}
                    if usd.get("pkr"):
                        return usd
            except Exception:
                continue
        return None

    latest = _get_tag("latest")
    if not latest:
        return None, None

    latest_pkr = float(latest["pkr"])
    prev = None
    # Look back 1 to 5 days to find the most recent distinct trading snapshot (handles weekends)
    for days_back in range(1, 6):
        tag = (today_utc - datetime.timedelta(days=days_back)).strftime("%Y-%m-%d")
        cand = _get_tag(tag)
        if cand and cand.get("pkr"):
            prev = cand
            if abs(float(cand["pkr"]) - latest_pkr) > 1e-6:
                break
    return latest, prev


def fetch_psx_kse100():
    """Fallback official PSX Data Portal scraper for KSE-100 current & daily % change."""
    try:
        res = requests.get("https://dps.psx.com.pk/", headers=HEADERS, timeout=HTTP_TIMEOUT)
        if res.status_code != 200:
            return None
        text = res.text
        # Match KSE100 block on PSX Data Portal
        m = re.search(
            r'KSE100.*?(\d{2,3},\d{3}\.\d{2}).*?([+-]?\d{1,4}(?:,\d{3})*\.\d{2})\s*\(\s*([+-]?\d+\.\d{1,2})%\s*\)',
            text,
            re.IGNORECASE | re.DOTALL,
        )
        if m:
            price = float(m.group(1).replace(",", ""))
            delta_pts = float(m.group(2).replace(",", ""))
            pct = float(m.group(3))
            prev = round(price - delta_pts, 2)
            return {"price": round(price, 2), "prev": prev, "pct": round(pct, 2)}
    except Exception as exc:
        print(f"PSX portal fallback skipped: {exc}")
    return None


def _apply_quote(market, prev, changes, key, curr_val, prev_val=None, pct_val=None, decimals=2):
    if curr_val is None:
        return
    curr_r = round(float(curr_val), decimals)
    if decimals == 0:
        curr_r = int(round(float(curr_val)))

    old_val = market.get(key)
    market[key] = curr_r

    if prev_val is not None and float(prev_val) > 0:
        prev_r = int(round(float(prev_val))) if decimals == 0 else round(float(prev_val), decimals)
        # Never overwrite an existing non-zero baseline with an identical flat value
        if prev_r != curr_r or key not in prev:
            prev[key] = prev_r
    elif isinstance(old_val, (int, float)) and abs(float(old_val) - float(curr_r)) > 1e-9:
        prev[key] = old_val

    if pct_val is not None:
        # Preserve last real session move if feed returns identical weekend close
        if abs(float(pct_val)) > 0.001 or key not in changes:
            changes[key] = round(float(pct_val), 2)
    elif isinstance(prev.get(key), (int, float)) and float(prev[key]) > 0:
        calc = _pct_change(curr_r, prev[key])
        if calc is not None and (abs(calc) > 0.001 or key not in changes):
            changes[key] = calc


def update_market_snapshot():
    market = {}
    if MARKET_FILE.exists():
        try:
            market = json.loads(MARKET_FILE.read_text(encoding="utf-8"))
        except Exception:
            market = {}

    prev = dict(market.get("prev") or {})
    changes = dict(market.get("changes") or {})
    sources_used = []

    # 1. Yahoo Finance live quotes + true prior-session closes
    y_pkr = fetch_yahoo_quote("PKR=X")
    y_gbp_usd = fetch_yahoo_quote("GBPUSD=X")
    y_inr = fetch_yahoo_quote("INR=X")
    y_wti = fetch_yahoo_quote("CL=F")
    y_brent = fetch_yahoo_quote("BZ=F")
    y_gold = fetch_yahoo_quote("GC=F")
    y_kse = fetch_yahoo_quote("%5EKSE") or fetch_psx_kse100()

    # 2. jsDelivr Currency API (FX + XAU Gold with real daily historical delta)
    fw_curr, fw_prev = fetch_fawaz_fx_pair()

    # --- FX: USD, GBP, AED, SAR, INR vs PKR ---
    usd_curr = usd_prev = None
    if y_pkr and y_pkr["price"] > 100:
        usd_curr, usd_prev = y_pkr["price"], y_pkr["prev"]
        _apply_quote(market, prev, changes, "usd_pkr", usd_curr, usd_prev, y_pkr["pct"], 2)
        sources_used.append("YahooFX")
    elif fw_curr and fw_curr.get("pkr"):
        usd_curr = float(fw_curr["pkr"])
        usd_prev = float(fw_prev["pkr"]) if (fw_prev and fw_prev.get("pkr")) else None
        _apply_quote(market, prev, changes, "usd_pkr", usd_curr, usd_prev, _pct_change(usd_curr, usd_prev), 2)
        sources_used.append("CurrencyAPI")
    else:
        try:
            r = requests.get("https://open.er-api.com/v6/latest/USD", timeout=HTTP_TIMEOUT).json()
            rates = r.get("rates") or {}
            if r.get("result") == "success" and rates.get("PKR"):
                usd_curr = float(rates["PKR"])
                _apply_quote(market, prev, changes, "usd_pkr", usd_curr, None, None, 2)
                for code in ("GBP", "AED", "SAR", "INR"):
                    if rates.get(code):
                        _apply_quote(market, prev, changes, f"{code.lower()}_pkr", usd_curr / float(rates[code]), None, None, 2)
                sources_used.append("ER-API")
        except Exception as exc:
            print(f"ER-API fallback skipped: {exc}")

    # Cross rates with true daily prior closes
    if fw_curr and fw_curr.get("pkr"):
        pkr_c = float(fw_curr["pkr"])
        pkr_p = float(fw_prev["pkr"]) if (fw_prev and fw_prev.get("pkr")) else None
        for code in ("gbp", "aed", "sar", "inr"):
            if fw_curr.get(code):
                c_val = pkr_c / float(fw_curr[code])
                p_val = (pkr_p / float(fw_prev[code])) if (pkr_p and fw_prev and fw_prev.get(code)) else None
                _apply_quote(market, prev, changes, f"{code}_pkr", c_val, p_val, _pct_change(c_val, p_val), 2)

    # Override GBP/INR/AED/SAR with fresher Yahoo intraday ticks when available
    if usd_curr:
        if y_gbp_usd and y_gbp_usd["price"] > 0:
            c_gbp = usd_curr * y_gbp_usd["price"]
            p_gbp = (usd_prev * y_gbp_usd["prev"]) if (usd_prev and y_gbp_usd["prev"]) else None
            _apply_quote(market, prev, changes, "gbp_pkr", c_gbp, p_gbp, _pct_change(c_gbp, p_gbp), 2)
        if y_inr and y_inr["price"] > 0:
            c_inr = usd_curr / y_inr["price"]
            p_inr = (usd_prev / y_inr["prev"]) if (usd_prev and y_inr["prev"]) else None
            _apply_quote(market, prev, changes, "inr_pkr", c_inr, p_inr, _pct_change(c_inr, p_inr), 2)
        # AED (3.6725 peg) & SAR (3.75 peg) stay strictly synced to live USD/PKR
        if y_pkr:
            _apply_quote(market, prev, changes, "aed_pkr", usd_curr / 3.6725, (usd_prev / 3.6725) if usd_prev else None, y_pkr["pct"], 2)
            _apply_quote(market, prev, changes, "sar_pkr", usd_curr / 3.75, (usd_prev / 3.75) if usd_prev else None, y_pkr["pct"], 2)

    # --- 24K Gold / Tola in PKR (International bullion parity: GC=F or CurrencyAPI XAU) ---
    effective_usd = usd_curr or market.get("usd_pkr")
    effective_usd_prev = usd_prev or prev.get("usd_pkr") or effective_usd
    if y_gold and effective_usd:
        g_curr = y_gold["price"] * TOLA_PER_TROY_OZ * float(effective_usd)
        g_prev = (y_gold["prev"] * TOLA_PER_TROY_OZ * float(effective_usd_prev)) if y_gold["prev"] else None
        _apply_quote(market, prev, changes, "gold_pkr_tola", g_curr, g_prev, _pct_change(g_curr, g_prev), 0)
        sources_used.append("YahooGold")
    elif fw_curr and fw_curr.get("xau") and fw_curr.get("pkr"):
        oz_usd_c = 1.0 / float(fw_curr["xau"])
        g_curr = oz_usd_c * TOLA_PER_TROY_OZ * float(fw_curr["pkr"])
        g_prev = None
        if fw_prev and fw_prev.get("xau") and fw_prev.get("pkr"):
            g_prev = (1.0 / float(fw_prev["xau"])) * TOLA_PER_TROY_OZ * float(fw_prev["pkr"])
        _apply_quote(market, prev, changes, "gold_pkr_tola", g_curr, g_prev, _pct_change(g_curr, g_prev), 0)
        sources_used.append("CurrencyAPI-XAU")

    # --- Crude Oil (WTI & Brent) ---
    if y_wti:
        _apply_quote(market, prev, changes, "wti_usd", y_wti["price"], y_wti["prev"], y_wti["pct"], 2)
        sources_used.append("WTI")
    if y_brent:
        _apply_quote(market, prev, changes, "brent_usd", y_brent["price"], y_brent["prev"], y_brent["pct"], 2)
        sources_used.append("Brent")

    # --- PSX KSE-100 ---
    if y_kse:
        _apply_quote(market, prev, changes, "kse100", y_kse["price"], y_kse["prev"], y_kse["pct"], 2)
        sources_used.append("KSE100")

    # --- Optional Custom Override Endpoint ---
    commodities_url = os.environ.get("COMMODITIES_JSON_URL", "").strip()
    if commodities_url:
        try:
            c_res = requests.get(commodities_url, headers=HEADERS, timeout=HTTP_TIMEOUT)
            c_res.raise_for_status()
            c_data = c_res.json()
            for key, dec in (("gold_pkr_tola", 0), ("wti_usd", 2), ("brent_usd", 2), ("kse100", 2), ("petrol_pkr", 2)):
                if isinstance(c_data.get(key), (int, float)):
                    _apply_quote(market, prev, changes, key, c_data[key], None, None, dec)
        except Exception as exc:
            print(f"Commodities override skipped: {exc}")

    market["prev"] = prev
    market["changes"] = changes
    market["sources"] = sources_used
    market["updated_at"] = pkt_now().strftime("%Y-%m-%d %H:%M PKT")
    MARKET_FILE.parent.mkdir(parents=True, exist_ok=True)
    MARKET_FILE.write_text(json.dumps(market, indent=2), encoding="utf-8")
    print(f"Market snapshot updated via {sources_used}: changes={changes}")


# ---------------------------------------------------------------------------
# EDITORIAL SCRUBBING, PERMANENT ARCHIVE, WEEKLY MAGAZINE & AI IMAGERY
# ---------------------------------------------------------------------------

def is_valid_prose(text):
    if not text:
        return False
    words = re.findall(r"[A-Za-z0-9\u0600-\u06FF]{2,}", text)
    if len(words) < 5:
        return False
    alnum_count = sum(1 for ch in text if ch.isalnum() or ("\u0600" <= ch <= "\u06FF"))
    return (alnum_count / max(len(text), 1)) >= 0.50


def smart_trim(text, max_len=360):
    if not text:
        return ""
    text = WS_RE.sub(" ", text).strip()
    if max_len and len(text) > max_len:
        window = text[:max_len]
        sent_matches = list(re.finditer(r"[.!?۔](?:\s|$)", window))
        if sent_matches and sent_matches[-1].end() >= int(max_len * 0.50):
            text = window[:sent_matches[-1].end()].strip()
        else:
            cut = window.rsplit(" ", 1)[0].rstrip(",;:-–—•·&'\"")
            parts = cut.split()
            while len(parts) > 5 and parts[-1].lower().strip(".,;:'\"()[]") in DANGLING_WORDS:
                parts.pop()
            text = " ".join(parts).rstrip(",;:-–—")
            if text and text[-1] not in ".!?۔":
                text += "."
    else:
        parts = text.split()
        if len(parts) > 5 and parts[-1].lower().strip(".,;:'\"()[]") in DANGLING_WORDS:
            while len(parts) > 5 and parts[-1].lower().strip(".,;:'\"()[]") in DANGLING_WORDS:
                parts.pop()
            text = " ".join(parts).rstrip(",;:-–—") + "."
    return text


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
    text = re.sub(r"[•·▪▫◦■□]+", " ", text)
    text = WS_RE.sub(" ", text).strip(" -–—:;\"'<>|&")
    if not is_valid_prose(text):
        return ""
    return smart_trim(text, max_len)


def make_slug(title, date_str):
    base = re.sub(r"[^a-z0-9]+", "-", (title or "dispatch").lower()).strip("-")
    base = "-".join(base.split("-")[:9]) or "dispatch"
    short_hash = hashlib.sha1(f"{title.lower()}|{date_str}".encode("utf-8")).hexdigest()[:6]
    return f"{base}-{date_str}-{short_hash}"


def fingerprint(title):
    words = re.findall(r"[a-z0-9]{3,}", (title or "").lower())
    stop = {"the", "and", "for", "with", "from", "says", "after", "into", "over", "news", "wire", "pakistan", "kashmir"}
    return " ".join([w for w in words if w not in stop][:6])


def extract_feed_image(entry):
    for key in ("media_content", "media_thumbnail"):
        media = entry.get(key) or []
        for item in media:
            url = (item.get("url") or "").strip()
            if url.startswith("http") and not any(bad in url.lower() for bad in ("logo", "icon", "avatar", "favicon", "googleusercontent.com/s2")):
                return url
    for enc in entry.get("enclosures") or []:
        url = (enc.get("href") or enc.get("url") or "").strip()
        mime = (enc.get("type") or "").lower()
        if url.startswith("http") and ("image" in mime or url.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))):
            return url
    raw_sum = str(entry.get("summary") or "")
    m = IMG_SRC_RE.search(raw_sum)
    if m:
        url = m.group(1)
        if not any(bad in url.lower() for bad in ("logo", "icon", "pixel", "tracking", "news.google.com")):
            return url
    return ""


def probe_og_image(article_url):
    if not article_url or not article_url.startswith("http") or "news.google.com" in article_url or "reddit.com" in article_url:
        return ""
    try:
        res = requests.get(article_url, headers=HEADERS, timeout=5, stream=True)
        if res.status_code != 200:
            return ""
        chunk = res.raw.read(32768, decode_content=True).decode("utf-8", errors="ignore")
        m = OG_IMAGE_RE.search(chunk)
        if m:
            url = m.group(1).strip()
            if url.startswith("http") and not any(bad in url.lower() for bad in ("logo", "default", "avatar")):
                return url
    except Exception:
        return ""
    return ""


def generate_ai_image(api_key, slug, prompt_text):
    if not api_key:
        return ""
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    out_path = MEDIA_DIR / f"{slug}.jpg"
    if out_path.exists() and out_path.stat().st_size > 4096:
        return f"/media/{slug}.jpg"

    full_prompt = (
        "Clean editorial photojournalism style, 16:9 widescreen composition, crisp natural lighting, "
        "no text, no logos, no watermarks, broadsheet newspaper standard. Subject: " + prompt_text
    )

    def _run():
        client = genai.Client(api_key=api_key)
        try:
            for model_id in IMAGE_MODELS:
                try:
                    resp = client.models.generate_content(
                        model=model_id,
                        contents=full_prompt,
                        config=types.GenerateContentConfig(
                            response_modalities=["IMAGE"],
                            image_config=types.ImageConfig(aspect_ratio="16:9"),
                        ),
                    )
                    candidates = getattr(resp, "candidates", None) or []
                    for cand in candidates:
                        parts = getattr(getattr(cand, "content", None), "parts", None) or []
                        for part in parts:
                            inline = getattr(part, "inline_data", None)
                            if inline and getattr(inline, "data", None):
                                raw_data = inline.data
                                if isinstance(raw_data, str):
                                    raw_data = base64.b64decode(raw_data)
                                img = Image.open(BytesIO(raw_data)).convert("RGB")
                                img = img.resize((960, 540), Image.Resampling.LANCZOS)
                                img.save(out_path, format="JPEG", quality=78, optimize=True)
                                return f"/media/{slug}.jpg"
                except Exception as exc:
                    print(f"Image model {model_id} skipped for {slug}: {exc}")
        finally:
            client.close()
        return ""

    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(_run).result(timeout=IMAGE_TIMEOUT_SECONDS)
    except Exception as exc:
        print(f"AI image timeout/error for {slug}: {exc}")
        return ""


def fetch_feeds(feeds, limit_per_feed=6, channel="news"):
    out = []
    seen = set()
    for desk, label, url in feeds:
        try:
            res = requests.get(url, headers=HEADERS, timeout=HTTP_TIMEOUT)
            res.raise_for_status()
            parsed = feedparser.parse(res.content)
            for entry in parsed.entries[:limit_per_feed]:
                raw_title = html.unescape(TAG_RE.sub(" ", str(entry.get("title") or "")))
                title = SOURCE_SUFFIX_RE.sub("", scrub_prose(raw_title, 150)).strip()
                fp = fingerprint(title)
                if not title or len(fp) < 8 or fp in seen:
                    continue
                seen.add(fp)
                summary = scrub_prose(entry.get("summary") or "", 380)
                if summary.lower() == title.lower():
                    summary = ""
                link = (entry.get("link") or "").strip()
                img_url = extract_feed_image(entry)
                if not img_url and label in ("Dawn", "Business Recorder"):
                    img_url = probe_og_image(link)
                out.append({
                    "channel": channel,
                    "desk": desk,
                    "source": label,
                    "title": title,
                    "summary": summary,
                    "link": link,
                    "image_url": img_url,
                })
        except Exception as exc:
            print(f"Feed skipped ({label}): {exc}")
    return out


def load_permanent_archive():
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    stories = []
    if ARCHIVE_FILE.exists():
        try:
            data = json.loads(ARCHIVE_FILE.read_text(encoding="utf-8"))
            stories = data.get("stories") or [] if isinstance(data, dict) else data
        except Exception as exc:
            print(f"Archive read warning: {exc}")
    if not stories and AUTO_DIR.exists():
        for p in sorted(AUTO_DIR.glob("*.json"), reverse=True):
            try:
                payload = json.loads(p.read_text(encoding="utf-8"))
                stories.extend(payload.get("stories", []))
            except Exception:
                continue
    return stories


def normalize_story(s, today_str, now_iso):
    title_en = scrub_prose(s.get("title_en") or "", 140)
    if not title_en:
        return None
    desk = str(s.get("desk") or "WIRE").upper()
    if desk not in {"WIRE", "MARKETS", "SOCIAL", "MAGAZINE"}:
        desk = "WIRE"
    region = scrub_prose(s.get("region") or "Kashmir", 40) or "Kashmir"
    date_str = str(s.get("date") or today_str)[:10]
    source_name = scrub_prose(s.get("source_name") or "INDUSVALE", 35) or "INDUSVALE"

    summary_en = scrub_prose(s.get("summary_en") or "", 320)
    body_en = scrub_prose(s.get("body_en") or "", 1500)
    if not summary_en and body_en:
        summary_en = smart_trim(body_en, 300)
    if not summary_en:
        summary_en = f"{title_en}. Correspondents on the {source_name} desk are verifying official records and regional market impacts."
    if not body_en or len(body_en) < len(summary_en):
        body_en = (
            f"{summary_en} Reporting teams across Islamabad, Karachi, Lahore, Kashmir, and international bureaus "
            f"continue tracking institutional briefings, economic data, and policy responses as this story develops."
        )

    title_ur = scrub_prose(s.get("title_ur") or title_en, 160) or title_en
    summary_ur = scrub_prose(s.get("summary_ur") or summary_en, 420) or summary_en
    slug = str(s.get("slug") or "").strip() or make_slug(title_en, date_str)
    image_url = str(s.get("image_url") or "").strip()
    image_is_ai = bool(s.get("image_is_ai", False))
    image_note = str(s.get("image_note") or ("AI-generated editorial image" if image_is_ai else "")).strip()

    return {
        "id": str(s.get("id") or slug),
        "slug": slug,
        "desk": desk,
        "region": region,
        "date": date_str,
        "published_at": str(s.get("published_at") or now_iso),
        "title_en": title_en,
        "title_ur": title_ur,
        "summary_en": summary_en,
        "summary_ur": summary_ur,
        "body_en": body_en,
        "source_name": source_name,
        "image_url": image_url,
        "image_is_ai": image_is_ai,
        "image_note": image_note,
        "magazine_type": str(s.get("magazine_type") or ""),
        "magazine_week": str(s.get("magazine_week") or ""),
        "tags": s.get("tags") if isinstance(s.get("tags"), list) else [desk.lower()],
    }


def call_gemini_json(api_key, prompt, temperature=0.25):
    def _run():
        client = genai.Client(api_key=api_key)
        try:
            for model_id in TEXT_MODELS:
                try:
                    resp = client.models.generate_content(
                        model=model_id,
                        contents=prompt,
                        config=types.GenerateContentConfig(temperature=temperature),
                    )
                    text = (resp.text or "").strip()
                    if text.startswith("```"):
                        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
                    return json.loads(text)
                except Exception as exc:
                    print(f"Text model {model_id} skipped: {exc}")
        finally:
            client.close()
        return None

    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(_run).result(timeout=GEMINI_TIMEOUT_SECONDS)
    except FuturesTimeoutError:
        print("Gemini text timed out.")
        return None
    except Exception as exc:
        print(f"Gemini text error: {exc}")
        return None


def build_fallback_stories(items, today_str, now_iso):
    out = []
    seen = set()
    for item in items:
        if len(out) >= MAX_NEW_STORIES_PER_RUN:
            break
        fp = fingerprint(item.get("title", ""))
        if not fp or fp in seen:
            continue
        seen.add(fp)
        s = normalize_story({
            "desk": item.get("desk", "WIRE"),
            "region": item.get("source", "Kashmir"),
            "date": today_str,
            "title_en": item.get("title", ""),
            "summary_en": item.get("summary", ""),
            "source_name": item.get("source", "INDUSVALE"),
            "image_url": item.get("image_url", ""),
        }, today_str, now_iso)
        if s:
            out.append(s)
    return out


def synthesize_edition(api_key, items, today_str, now_iso):
    if not api_key or not items:
        return build_fallback_stories(items, today_str, now_iso)

    img_lookup = {fingerprint(it["title"]): it.get("image_url", "") for it in items if it.get("image_url")}
    prompt = (
        "You are the Editor-in-Chief of Daily INDUSVALE, an authoritative bilingual (English/Urdu) broadsheet "
        "modeled on Reuters and Financial Times standards. Synthesize 16 complete, deduplicated stories from the inputs.\n"
        "Mandatory desk quota (EVERY desk must be populated):\n"
        "- 5 WIRE stories (Pakistan cities + Kashmir: Muzaffarabad, Mirpur, Skardu, Gilgit, Srinagar)\n"
        "- 4 MARKETS stories (PSX/KSE-100, PKR, bullion, crude, policy, trade)\n"
        "- 4 SOCIAL stories (trending discussions from Reddit, X, and global capitals)\n"
        "- 3 MAGAZINE stories (enterprise, culture, and long-form analysis)\n"
        "Strict rules:\n"
        "- Zero HTML tags, zero URLs, zero raw symbols, zero unfinished sentences.\n"
        "- Never use AJK, Azad Jammu & Kashmir, Ladakh, or Leh; write Kashmir.\n"
        "- Every story MUST have complete prose: summary_en (2-3 full sentences), summary_ur (idiomatic Urdu), "
        "and body_en (2 complete paragraphs).\n"
        "- Include `image_prompt` (1 short visual description for an editorial photo if no source image exists).\n"
        "Return ONLY a raw JSON array of objects with keys: "
        "desk, region, date, title_en, title_ur, summary_en, summary_ur, body_en, source_name, image_prompt.\n\n"
        f"Inputs:\n{json.dumps(items[:44], ensure_ascii=False)}"
    )
    data = call_gemini_json(api_key, prompt, temperature=0.22)
    if not isinstance(data, list) or len(data) < 4:
        return build_fallback_stories(items, today_str, now_iso)

    out = []
    seen = set()
    for raw in data[:MAX_NEW_STORIES_PER_RUN]:
        if not isinstance(raw, dict):
            continue
        fp = fingerprint(raw.get("title_en", ""))
        if not fp or fp in seen:
            continue
        seen.add(fp)
        if not raw.get("image_url") and fp in img_lookup:
            raw["image_url"] = img_lookup[fp]
        s = normalize_story(raw, today_str, now_iso)
        if s:
            s["_image_prompt"] = str(raw.get("image_prompt") or s["title_en"])
            out.append(s)
    return out


def ensure_weekly_magazine(api_key, archive_stories, today_str, now_iso):
    MAGAZINE_DIR.mkdir(parents=True, exist_ok=True)
    iso_year, iso_week, _ = pkt_now().isocalendar()
    week_key = f"{iso_year}-W{iso_week:02d}"

    state = {"weeks_published": [], "tycoon_idx": 0, "heritage_idx": 0}
    if WEEKLY_STATE_FILE.exists():
        try:
            state.update(json.loads(WEEKLY_STATE_FILE.read_text(encoding="utf-8")))
        except Exception:
            pass

    if week_key in state.get("weeks_published", []):
        return []

    tycoon = KASHMIR_TYCOONS[state["tycoon_idx"] % len(KASHMIR_TYCOONS)]
    heritage = KASHMIR_HERITAGE_SITES[state["heritage_idx"] % len(KASHMIR_HERITAGE_SITES)]
    recent_titles = [s.get("title_en", "") for s in archive_stories[:18] if s.get("title_en")]

    prompt = (
        f"You are producing the Daily INDUSVALE Weekly Magazine Issue {week_key} ({today_str}). "
        "Generate EXACTLY 3 rich, magazine-grade bilingual articles in a raw JSON array:\n"
        f"1. magazine_type='weekly_digest': 'The Week in Review ({week_key})' synthesizing the week's key developments across Pakistan, Kashmir, and global markets from: {json.dumps(recent_titles, ensure_ascii=False)}.\n"
        f"2. magazine_type='kashmir_tycoon': Factual executive biography profiling '{tycoon[0]}' ({tycoon[1]}; focus: {tycoon[2]}), highlighting Kashmiri enterprise and global impact.\n"
        f"3. magazine_type='kashmir_heritage': Cultural & tourism feature on '{heritage[0]}' in {heritage[1]} ({heritage[2]}), covering history, architecture, and visitor heritage.\n"
        "Strict rules: Zero HTML, zero URLs, never mention AJK/Ladakh/Leh (use Kashmir). Each article needs 3 complete paragraphs in body_en, 2-3 sentences in summary_en, idiomatic Urdu title_ur & summary_ur, and an editorial image_prompt.\n"
        "Return ONLY a raw JSON array of 3 objects with keys: magazine_type, region, title_en, title_ur, summary_en, summary_ur, body_en, image_prompt."
    )

    generated = call_gemini_json(api_key, prompt, temperature=0.35) if api_key else None
    if not isinstance(generated, list) or len(generated) < 3:
        generated = [
            {
                "magazine_type": "weekly_digest",
                "region": "Islamabad",
                "title_en": f"Weekly Magazine Digest: Key Dispatches Across Pakistan, Kashmir & Global Markets ({week_key})",
                "title_ur": f"ہفتہ وار میگزین خلاصہ: پاکستان، کشمیر اور عالمی منڈیوں کی اہم خبریں ({week_key})",
                "summary_en": "Our weekly editors' dossier connects the biggest policy shifts, market movements, and regional dispatches shaping the past seven days across Pakistan, Kashmir, and global financial centers.",
                "summary_ur": "ہمارا ہفتہ وار خصوصی شمارہ پاکستان، کشمیر اور عالمی منڈیوں کی اہم ترین معاشی اور علاقائی تبدیلیوں کا جامع احاطہ کرتا ہے۔",
                "body_en": (
                    "Across the past seven days, policymakers, traders, and civic institutions navigated shifting macro indicators, "
                    "winter infrastructure pressures, and evolving diplomatic alignments from Karachi and Islamabad to Srinagar and Muzaffarabad. "
                    "Market desks tracked currency stability, bullion benchmarks, and energy pricing alongside international commodity swings. "
                    "Daily INDUSVALE's weekly review preserves every key dispatch in our permanent archive so readers and researchers can trace policy momentum week by week."
                ),
                "image_prompt": "Minimalist broadsheet newsroom desk overlooking Himalayan peaks at dawn, warm editorial golden light",
            },
            {
                "magazine_type": "kashmir_tycoon",
                "region": "Kashmir",
                "title_en": f"Kashmir Enterprise Biography: {tycoon[0]}",
                "title_ur": f"کشمیری کاروباری شخصیت: {tycoon[0]}",
                "summary_en": f"Profiling {tycoon[0]}, {tycoon[1]}, examining how Kashmiri commercial heritage shaped lasting institutions across {tycoon[2]}.",
                "summary_ur": f"{tycoon[0]} کی کاروباری زندگی اور کشمیری تجارتی روایات کے عالمی اثرات پر خصوصی تحریر۔",
                "body_en": (
                    f"{tycoon[0]} represents a defining generation of entrepreneurs whose commercial discipline and family ties trace back to Kashmir. "
                    f"Operating across {tycoon[2]}, the enterprise legacy demonstrates how long-horizon capital allocation, institutional trust, "
                    f"and cross-border diaspora networks turn regional craftsmanship and trade into resilient conglomerates. "
                    f"Each week, Daily INDUSVALE Magazine profiles a business leader rooted in Kashmir to document the economic history of the valley and its global diaspora."
                ),
                "image_prompt": f"Editorial architectural portrait of a modern financial headquarters inspired by Kashmir cedar and stone geometry representing {tycoon[0]}",
            },
            {
                "magazine_type": "kashmir_heritage",
                "region": heritage[1],
                "title_en": f"Kashmir Heritage & Tourism: {heritage[0]}",
                "title_ur": f"کشمیر کا سیاحتی اور تاریخی ورثہ: {heritage[0]}",
                "summary_en": f"Exploring {heritage[0]} in {heritage[1]}—{heritage[2]}, a landmark of enduring architectural and natural significance.",
                "summary_ur": f"{heritage[1]} میں واقع {heritage[0]} کی تاریخی اہمیت، فن تعمیر اور قدرتی حسن پر خصوصی فیچر۔",
                "body_en": (
                    f"Set against the dramatic contours of {heritage[1]}, {heritage[0]} stands as one of Kashmir's most treasured cultural and tourism landmarks. "
                    f"Celebrated for its {heritage[2]}, the site bridges centuries of craftsmanship, caravan routes, and highland ecology. "
                    f"Preserving sustainable access, local artisan livelihoods, and heritage conservation around {heritage[0]} remains central to Kashmir's year-round cultural tourism economy."
                ),
                "image_prompt": f"Breathtaking editorial travel photography of {heritage[0]} in {heritage[1]}, Kashmir, {heritage[2]}, golden hour light, National Geographic style",
            },
        ]

    weekly_stories = []
    for item in generated[:3]:
        s = normalize_story({
            "desk": "MAGAZINE",
            "region": item.get("region") or "Kashmir",
            "date": today_str,
            "title_en": item.get("title_en") or "",
            "title_ur": item.get("title_ur") or "",
            "summary_en": item.get("summary_en") or "",
            "summary_ur": item.get("summary_ur") or "",
            "body_en": item.get("body_en") or "",
            "source_name": f"INDUSVALE Weekly · {week_key}",
            "magazine_type": item.get("magazine_type") or "weekly_feature",
            "magazine_week": week_key,
            "tags": ["magazine", "weekly", "kashmir", item.get("magazine_type") or "feature"],
        }, today_str, now_iso)
        if s:
            s["_image_prompt"] = str(item.get("image_prompt") or s["title_en"])
            weekly_stories.append(s)

    if weekly_stories:
        (MAGAZINE_DIR / f"issue-{week_key}.json").write_text(
            json.dumps({"week": week_key, "published_at": now_iso, "stories": weekly_stories}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        state["weeks_published"] = list(state.get("weeks_published", [])) + [week_key]
        state["tycoon_idx"] = state.get("tycoon_idx", 0) + 1
        state["heritage_idx"] = state.get("heritage_idx", 0) + 1
        WEEKLY_STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")
        print(f"Published Weekly Magazine Issue {week_key} ({len(weekly_stories)} features).")

    return weekly_stories


def ensure_desk_coverage(stories, today_str, now_iso):
    present = {s["desk"] for s in stories}
    defaults = {
        "WIRE": ("Islamabad", "Regional Administrative & Infrastructure Brief", "Municipal and federal desks across Pakistan and Kashmir continue seasonal infrastructure reviews, transit coordination, and public utility monitoring."),
        "MARKETS": ("Karachi", "Rupee, Bullion & Equities Session Desk", "Currency dealers, bullion exchanges, and equity analysts track live FX liquidity, KSE-100 sector rotation, and global crude benchmarks across Asian and Gulf trading hours."),
        "SOCIAL": ("London", "Global & Diaspora Discussion Pulse", "Readers across Islamabad, Karachi, Kashmir, Dubai, London, and New York are tracking economic reforms, winter travel updates, and cross-border trade conversations."),
        "MAGAZINE": ("Kashmir", "Kashmir Enterprise & Heritage Chronicles", "Weekly deep dives into Kashmiri industrialists, diaspora commerce, and historic highland heritage sites curated by the INDUSVALE editorial desk."),
    }
    for desk, (region, title, summary) in defaults.items():
        if desk not in present:
            s = normalize_story({
                "desk": desk,
                "region": region,
                "date": today_str,
                "title_en": title,
                "summary_en": summary,
                "source_name": "INDUSVALE Desk",
            }, today_str, now_iso)
            if s:
                stories.append(s)
    return stories


def attach_missing_images(api_key, new_stories):
    if not api_key:
        return
    generated_count = 0
    ordered = sorted(new_stories, key=lambda x: (0 if x.get("magazine_week") else 1))
    for s in ordered:
        if generated_count >= MAX_AI_IMAGES_PER_RUN:
            break
        if s.get("image_url"):
            continue
        prompt_hint = s.pop("_image_prompt", None) or s.get("title_en") or "Global financial broadsheet scene"
        img_path = generate_ai_image(api_key, s["slug"], prompt_hint)
        if img_path:
            s["image_url"] = img_path
            s["image_is_ai"] = True
            s["image_note"] = "AI-generated editorial image"
            generated_count += 1
    for s in new_stories:
        s.pop("_image_prompt", None)
    print(f"Generated {generated_count} AI editorial images.")


def merge_permanent_archive(existing, incoming, today_str, now_iso):
    merged = []
    seen_slugs = set()
    seen_fps = set()
    for raw in incoming + existing:
        s = normalize_story(raw, raw.get("date") or today_str, raw.get("published_at") or now_iso)
        if not s:
            continue
        fp = fingerprint(s["title_en"])
        if s["slug"] in seen_slugs or (fp and fp in seen_fps):
            continue
        seen_slugs.add(s["slug"])
        if fp:
            seen_fps.add(fp)
        merged.append(s)
    merged.sort(key=lambda x: (x.get("date", ""), x.get("published_at", "")), reverse=True)
    return merged


def main():
    AUTO_DIR.mkdir(parents=True, exist_ok=True)
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)

    now = pkt_now()
    today_str = now.strftime("%Y-%m-%d")
    now_iso = now.isoformat()
    api_key = (os.environ.get("GEMINI_API_KEY") or "").strip()

    update_market_snapshot()
    existing_archive = load_permanent_archive()

    news = fetch_feeds(NEWS_FEEDS, limit_per_feed=6, channel="news")
    social = fetch_feeds(SOCIAL_FEEDS, limit_per_feed=6, channel="social")
    fresh_stories = synthesize_edition(api_key, news + social, today_str, now_iso)
    weekly_stories = ensure_weekly_magazine(api_key, fresh_stories + existing_archive, today_str, now_iso)

    incoming = weekly_stories + fresh_stories
    attach_missing_images(api_key, incoming)

    permanent_archive = merge_permanent_archive(existing_archive, incoming, today_str, now_iso)
    permanent_archive = ensure_desk_coverage(permanent_archive, today_str, now_iso)

    ARCHIVE_FILE.write_text(
        json.dumps({"updated_at": now.strftime("%Y-%m-%d %H:%M PKT"), "total_stories": len(permanent_archive), "stories": permanent_archive}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    latest_payload = {
        "generated_at": now.strftime("%Y-%m-%d %H:%M PKT"),
        "total_archive": len(permanent_archive),
        "stories": permanent_archive[:24],
    }
    (AUTO_DIR / "latest.json").write_text(json.dumps(latest_payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Edition updated: {len(incoming)} fresh, {len(permanent_archive)} total retained in permanent archive.")


if __name__ == "__main__":
    main()
