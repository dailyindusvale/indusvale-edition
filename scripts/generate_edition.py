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
import sys
import feedparser
from PIL import Image
import requests
from google import genai
from google.genai import types

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
import generate_magazine

ROOT = SCRIPT_DIR.parent
AUTO_DIR = ROOT / "content" / "auto"
ARCHIVE_DIR = ROOT / "content" / "archive"
ARCHIVE_FILE = ARCHIVE_DIR / "stories.json"
MEDIA_DIR = ROOT / "content" / "media"
MARKET_FILE = ROOT / "data" / "market.json"

HTTP_TIMEOUT = 10
GEMINI_TIMEOUT_SECONDS = 70
IMAGE_TIMEOUT_SECONDS = 48
MAX_NEW_STORIES_PER_RUN = 18
MAX_AI_IMAGES_PER_RUN = 10
MAX_URDU_BACKFILL_PER_RUN = 24

TEXT_MODELS = ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-2.5-flash-lite")
GEMINI_IMG_MODELS = ("gemini-2.5-flash-image", "gemini-2.0-flash-exp-image-generation")
IMAGEN_MODELS = ("imagen-4.0-fast-generate-001", "imagen-3.0-generate-002")

TOLA_PER_TROY_OZ = 11.6638038 / 31.1034768

NEWS_FEEDS = [
    ("WIRE", "Dawn", "https://www.dawn.com/feeds/home"),
    ("WIRE", "Pakistan", "https://news.google.com/rss/search?q=(Islamabad+OR+Karachi+OR+Lahore+OR+Peshawar+OR+Quetta)+Pakistan+when:2d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("WIRE", "Kashmir", "https://news.google.com/rss/search?q=(Srinagar+OR+Muzaffarabad+OR+Mirpur+OR+Gilgit+OR+Skardu)+Kashmir+when:5d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("MARKETS", "Business Recorder", "https://www.brecorder.com/feeds/latest-news"),
    ("MARKETS", "Markets", "https://news.google.com/rss/search?q=(PSX+OR+KSE-100+OR+SBP+OR+IMF+OR+gold+OR+crude+OR+rupee)+Pakistan+when:2d&hl=en-PK&gl=PK&ceid=PK:en"),
    ("MAGAZINE", "Enterprise", "https://news.google.com/rss/search?q=(Kashmir+tourism+OR+heritage+OR+entrepreneurship+OR+South+Asia+economy)+when:7d&hl=en-US&gl=US&ceid=US:en"),
]

SOCIAL_FEEDS = [
    ("SOCIAL", "Reddit", "https://www.reddit.com/r/pakistan+Kashmir/hot/.rss?limit=20"),
    ("SOCIAL", "Global East", "https://news.google.com/rss/search?q=(Dubai+OR+Singapore+OR+Tokyo+OR+Sydney+OR+Auckland+OR+%22Kuala+Lumpur%22)+(markets+OR+economy+OR+policy)+when:2d&hl=en-US&gl=US&ceid=US:en"),
    ("SOCIAL", "Global West", "https://news.google.com/rss/search?q=(London+OR+Berlin+OR+Paris+OR+Oslo+OR+Barcelona+OR+%22New+York%22+OR+Houston+OR+Cairo+OR+Moscow)+(markets+OR+trade+OR+diplomacy)+when:2d&hl=en-US&gl=US&ceid=US:en"),
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json, application/rss+xml, application/xml, text/html;q=0.9, */*;q=0.8",
}

CITY_RULES = {
    "Karachi": ["karachi", "sindh", "psx", "kse", "sbp", "state bank", "port qasim", "mqm", "hyderabad"],
    "Lahore": ["lahore", "punjab", "multan", "faisalabad", "sialkot", "rawalpindi", "motorway"],
    "Islamabad": ["islamabad", "parliament", "senate", "national assembly", "ecc", "fo ", "foreign office", "federal", "imf", "petrol", "diesel", "pm ", "president", "cabinet", "pakistan"],
    "Quetta": ["quetta", "balochistan", "gwadar", "kalat", "chaman"],
    "Peshawar": ["peshawar", "khyber", "kp ", "kpk", "swat", "bannu", "afghan", "taliban", "kabul", "northwest"],
    "Muzaffarabad": ["muzaffarabad", "neelum", "sharda", "poonch", "bagh", "rawalakot", "kashmir"],
    "Mirpur": ["mirpur", "mangla", "kotli", "bhimber", "kashmir"],
    "Skardu": ["skardu", "baltistan", "karakoram", "kharpocho", "kashmir"],
    "Gilgit": ["gilgit", "hunza", "silk route", "kashmir"],
    "Srinagar": ["srinagar", "dal lake", "shalimar", "sonamarg", "gurez", "jammu", "valley", "kashmir"],
    "Singapore": ["singapore", "asean", "palm oil", "malacca", "asia"],
    "Dubai": ["dubai", "uae", "gulf", "emirates", "middle east", "abu dhabi"],
    "Kuala Lumpur": ["kuala lumpur", "malaysia", "malaysian", "palm oil"],
    "Sydney": ["sydney", "australia", "australian"],
    "Auckland": ["auckland", "new zealand"],
    "Tokyo": ["tokyo", "japan", "japanese", "yen", "nikkei"],
    "Berlin": ["berlin", "germany", "german", "europe", "eu "],
    "Paris": ["paris", "france", "french", "europe"],
    "London": ["london", "uk ", "britain", "british", "sterling", "ftse"],
    "Oslo": ["oslo", "norway", "nordic", "north sea", "brent"],
    "Barcelona": ["barcelona", "spain", "spanish", "mediterranean"],
    "New York": ["new york", "wall street", "us ", "u.s.", "trump", "washington", "fed", "nasdaq", "dollar"],
    "Houston": ["houston", "texas", "wti", "crude", "oil", "energy", "lng"],
    "Las Vegas": ["las vegas", "vegas", "nevada", "ces ", "us "],
    "Rio de Janeiro": ["rio de janeiro", "brazil", "latin america", "chile", "cuba", "havana"],
    "Cairo": ["cairo", "egypt", "suez", "red sea", "middle east"],
    "Moscow": ["moscow", "russia", "russian", "ukraine", "kyiv", "kremlin"],
    "Tel Aviv": ["tel aviv", "israel", "israeli", "levant", "middle east"],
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
URDU_SCRIPT_RE = re.compile(r"[\u0600-\u06FF]{3,}")
DANGLING_WORDS = {
    "the", "a", "an", "of", "in", "to", "for", "with", "on", "at", "by",
    "from", "and", "or", "as", "is", "are", "was", "were", "that", "which",
    "into", "over", "after", "under", "its", "their", "his", "her", "since",
    "while", "where", "when", "because", "about", "between", "through",
}


def pkt_now():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5)))


def has_urdu(text):
    return bool(URDU_SCRIPT_RE.search(str(text or "")))


# ---------------------------------------------------------------------------
# FOOLPROOF MULTI-SOURCE MARKET ENGINE (YAHOO + STOOQ + PSX + CURRENCY-API)
# ---------------------------------------------------------------------------

def _pct_change(curr, prev):
    try:
        c, p = float(curr), float(prev)
        return round(((c - p) / p) * 100.0, 2) if p != 0 else None
    except Exception:
        return None


def fetch_yahoo_quote(symbol):
    for host in ("query1.finance.yahoo.com", "query2.finance.yahoo.com"):
        url = f"https://{host}/v8/finance/chart/{symbol}?interval=1d&range=7d"
        try:
            res = requests.get(url, headers=HEADERS, timeout=HTTP_TIMEOUT)
            if res.status_code != 200:
                continue
            result = (res.json().get("chart") or {}).get("result") or []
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

            prev_close = None
            if len(closes) >= 2:
                prev_close = closes[-2] if abs(closes[-1] - price) / max(price, 1e-9) < 0.0005 else closes[-1]
            if not prev_close:
                for k in ("previousClose", "chartPreviousClose"):
                    v = meta.get(k)
                    if isinstance(v, (int, float)) and v > 0:
                        prev_close = float(v)
                        break
            if prev_close and abs(prev_close - price) < 1e-9 and len(closes) >= 3:
                for c in reversed(closes[:-1]):
                    if abs(c - price) > 1e-9:
                        prev_close = c
                        break
            return {"price": price, "prev": prev_close, "pct": _pct_change(price, prev_close) if prev_close else None}
        except Exception as exc:
            print(f"Yahoo {symbol} skipped: {exc}")
    return None


def fetch_stooq_quote(symbol):
    """Backup daily OHLC CSV from Stooq (works reliably on cloud CI runners without keys)."""
    try:
        r = requests.get(f"https://stooq.com/q/d/l/?s={symbol}&i=d", headers=HEADERS, timeout=HTTP_TIMEOUT)
        if r.status_code != 200 or "Close" not in r.text:
            return None
        lines = [ln.strip() for ln in r.text.splitlines() if ln.strip() and not ln.startswith("Date")]
        closes = []
        for ln in lines[-8:]:
            parts = ln.split(",")
            if len(parts) >= 5:
                try:
                    c = float(parts[4])
                    if c > 0:
                        closes.append(c)
                except ValueError:
                    continue
        if len(closes) >= 2:
            price = closes[-1]
            prev = closes[-2]
            for c in reversed(closes[:-1]):
                if abs(c - price) > 1e-9:
                    prev = c
                    break
            return {"price": price, "prev": prev, "pct": _pct_change(price, prev)}
    except Exception as exc:
        print(f"Stooq {symbol} skipped: {exc}")
    return None


def fetch_psx_kse100():
    """Official PSX Data Portal scraper/JSON fallback for KSE-100."""
    for url in ("https://dps.psx.com.pk/indices", "https://dps.psx.com.pk/"):
        try:
            res = requests.get(url, headers=HEADERS, timeout=HTTP_TIMEOUT)
            if res.status_code != 200:
                continue
            text = res.text
            m = re.search(
                r'KSE100.*?(\d{2,3},\d{3}(?:\.\d{1,2})?).*?([+-]?\d{1,4}(?:,\d{3})*\.\d{1,2})\s*\(\s*([+-]?\d+\.\d{1,2})%\s*\)',
                text,
                re.IGNORECASE | re.DOTALL,
            )
            if m:
                price = float(m.group(1).replace(",", ""))
                delta_pts = float(m.group(2).replace(",", ""))
                pct = float(m.group(3))
                return {"price": round(price, 2), "prev": round(price - delta_pts, 2), "pct": round(pct, 2)}
        except Exception as exc:
            print(f"PSX {url} skipped: {exc}")
    return None


def fetch_fawaz_fx_pair():
    today_utc = datetime.datetime.now(datetime.timezone.utc).date()

    def _get(tag):
        for base in (
            f"https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@{tag}/v1/currencies/usd.json",
            f"https://{tag}.currency-api.pages.dev/v1/currencies/usd.json",
        ):
            try:
                r = requests.get(base, headers=HEADERS, timeout=HTTP_TIMEOUT)
                if r.status_code == 200:
                    usd = (r.json() or {}).get("usd") or {}
                    if usd.get("pkr"):
                        return usd
            except Exception:
                continue
        return None

    latest = _get("latest")
    if not latest:
        return None, None
    latest_pkr = float(latest["pkr"])
    prev = None
    for d in range(1, 6):
        cand = _get((today_utc - datetime.timedelta(days=d)).strftime("%Y-%m-%d"))
        if cand and cand.get("pkr"):
            prev = cand
            if abs(float(cand["pkr"]) - latest_pkr) > 1e-6:
                break
    return latest, prev


def _apply_quote(market, prev, changes, key, curr_val, prev_val=None, pct_val=None, decimals=2):
    if curr_val is None:
        return
    curr_r = int(round(float(curr_val))) if decimals == 0 else round(float(curr_val), decimals)
    old_val = market.get(key)
    market[key] = curr_r

    if prev_val is not None and float(prev_val) > 0:
        prev_r = int(round(float(prev_val))) if decimals == 0 else round(float(prev_val), decimals)
        if prev_r != curr_r or key not in prev:
            prev[key] = prev_r
    elif isinstance(old_val, (int, float)) and abs(float(old_val) - float(curr_r)) > 1e-9:
        prev[key] = old_val

    if pct_val is not None and (abs(float(pct_val)) > 0.001 or key not in changes):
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
    sources = []

    y_pkr = fetch_yahoo_quote("PKR=X")
    y_gbp = fetch_yahoo_quote("GBPUSD=X")
    y_inr = fetch_yahoo_quote("INR=X")
    y_wti = fetch_yahoo_quote("CL=F") or fetch_stooq_quote("cl.f")
    y_brent = fetch_yahoo_quote("BZ=F") or fetch_stooq_quote("cb.f")
    y_gold = fetch_yahoo_quote("GC=F") or fetch_stooq_quote("xauusd")
    y_kse = fetch_yahoo_quote("%5EKSE") or fetch_psx_kse100() or fetch_stooq_quote("%5Ekse")
    fw_curr, fw_prev = fetch_fawaz_fx_pair()

    usd_curr = usd_prev = None
    if y_pkr and y_pkr["price"] > 100:
        usd_curr, usd_prev = y_pkr["price"], y_pkr["prev"]
        _apply_quote(market, prev, changes, "usd_pkr", usd_curr, usd_prev, y_pkr["pct"], 2)
        sources.append("YahooFX")
    elif fw_curr and fw_curr.get("pkr"):
        usd_curr = float(fw_curr["pkr"])
        usd_prev = float(fw_prev["pkr"]) if (fw_prev and fw_prev.get("pkr")) else None
        _apply_quote(market, prev, changes, "usd_pkr", usd_curr, usd_prev, _pct_change(usd_curr, usd_prev), 2)
        sources.append("CurrencyAPI")

    if fw_curr and fw_curr.get("pkr"):
        pkr_c = float(fw_curr["pkr"])
        pkr_p = float(fw_prev["pkr"]) if (fw_prev and fw_prev.get("pkr")) else None
        for code in ("gbp", "aed", "sar", "inr"):
            if fw_curr.get(code):
                c_val = pkr_c / float(fw_curr[code])
                p_val = (pkr_p / float(fw_prev[code])) if (pkr_p and fw_prev and fw_prev.get(code)) else None
                _apply_quote(market, prev, changes, f"{code}_pkr", c_val, p_val, _pct_change(c_val, p_val), 2)

    if usd_curr:
        if y_gbp and y_gbp["price"] > 0:
            c_g = usd_curr * y_gbp["price"]
            p_g = (usd_prev * y_gbp["prev"]) if (usd_prev and y_gbp["prev"]) else None
            _apply_quote(market, prev, changes, "gbp_pkr", c_g, p_g, _pct_change(c_g, p_g), 2)
        if y_inr and y_inr["price"] > 0:
            c_i = usd_curr / y_inr["price"]
            p_i = (usd_prev / y_inr["prev"]) if (usd_prev and y_inr["prev"]) else None
            _apply_quote(market, prev, changes, "inr_pkr", c_i, p_i, _pct_change(c_i, p_i), 2)
        if y_pkr:
            _apply_quote(market, prev, changes, "aed_pkr", usd_curr / 3.6725, (usd_prev / 3.6725) if usd_prev else None, y_pkr["pct"], 2)
            _apply_quote(market, prev, changes, "sar_pkr", usd_curr / 3.75, (usd_prev / 3.75) if usd_prev else None, y_pkr["pct"], 2)

    eff_usd = usd_curr or market.get("usd_pkr")
    eff_usd_p = usd_prev or prev.get("usd_pkr") or eff_usd
    if y_gold and eff_usd:
        g_c = y_gold["price"] * TOLA_PER_TROY_OZ * float(eff_usd)
        g_p = (y_gold["prev"] * TOLA_PER_TROY_OZ * float(eff_usd_p)) if y_gold["prev"] else None
        _apply_quote(market, prev, changes, "gold_pkr_tola", g_c, g_p, _pct_change(g_c, g_p), 0)
        sources.append("Gold")
    elif fw_curr and fw_curr.get("xau") and fw_curr.get("pkr"):
        g_c = (1.0 / float(fw_curr["xau"])) * TOLA_PER_TROY_OZ * float(fw_curr["pkr"])
        g_p = ((1.0 / float(fw_prev["xau"])) * TOLA_PER_TROY_OZ * float(fw_prev["pkr"])) if (fw_prev and fw_prev.get("xau") and fw_prev.get("pkr")) else None
        _apply_quote(market, prev, changes, "gold_pkr_tola", g_c, g_p, _pct_change(g_c, g_p), 0)
        sources.append("CurrencyAPI-XAU")

    if y_wti:
        _apply_quote(market, prev, changes, "wti_usd", y_wti["price"], y_wti["prev"], y_wti["pct"], 2)
        sources.append("WTI")
    if y_brent:
        _apply_quote(market, prev, changes, "brent_usd", y_brent["price"], y_brent["prev"], y_brent["pct"], 2)
        sources.append("Brent")
    if y_kse:
        _apply_quote(market, prev, changes, "kse100", y_kse["price"], y_kse["prev"], y_kse["pct"], 2)
        sources.append("KSE100")

    commodities_url = os.environ.get("COMMODITIES_JSON_URL", "").strip()
    if commodities_url:
        try:
            c_data = requests.get(commodities_url, headers=HEADERS, timeout=HTTP_TIMEOUT).json()
            for key, dec in (("gold_pkr_tola", 0), ("wti_usd", 2), ("brent_usd", 2), ("kse100", 2), ("petrol_pkr", 2)):
                if isinstance(c_data.get(key), (int, float)):
                    _apply_quote(market, prev, changes, key, c_data[key], None, None, dec)
        except Exception as exc:
            print(f"Commodities override skipped: {exc}")

    market["prev"] = prev
    market["changes"] = changes
    market["sources"] = sources
    market["updated_at"] = pkt_now().strftime("%Y-%m-%d %H:%M PKT")
    MARKET_FILE.parent.mkdir(parents=True, exist_ok=True)
    MARKET_FILE.write_text(json.dumps(market, indent=2), encoding="utf-8")
    print(f"Market updated ({sources}): changes={changes}")


# ---------------------------------------------------------------------------
# PROSE SCRUBBING, CITY TAGGING, AI WEBP MEDIA & URDU BACKFILL
# ---------------------------------------------------------------------------

def is_valid_prose(text):
    if not text:
        return False
    words = re.findall(r"[A-Za-z0-9\u0600-\u06FF]{2,}", text)
    if len(words) < 5:
        return False
    alnum = sum(1 for ch in text if ch.isalnum() or ("\u0600" <= ch <= "\u06FF"))
    return (alnum / max(len(text), 1)) >= 0.50


def smart_trim(text, max_len=360):
    if not text:
        return ""
    text = WS_RE.sub(" ", text).strip()
    if max_len and len(text) > max_len:
        window = text[:max_len]
        matches = list(re.finditer(r"[.!?۔](?:\s|$)", window))
        if matches and matches[-1].end() >= int(max_len * 0.48):
            text = window[:matches[-1].end()].strip()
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
        while len(parts) > 5 and parts[-1].lower().strip(".,;:'\"()[]") in DANGLING_WORDS:
            parts.pop()
        text = " ".join(parts).rstrip(",;:-–—")
        if text and text[-1] not in ".!?۔":
            text += "."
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
    text = re.sub(r"Editorial teams across Islamabad, Karachi, Kashmir, and\s*\.?", "", text, flags=re.IGNORECASE)
    text = WS_RE.sub(" ", text).strip(" -–—:;\"'<>|&")
    if not is_valid_prose(text):
        return ""
    return smart_trim(text, max_len)


def infer_cities(title, summary, region):
    blob = f" {title} {summary} {region} ".lower()
    matched = []
    for city, keys in CITY_RULES.items():
        if any(k in blob for k in keys):
            matched.append(city)
    if not matched:
        matched = ["Islamabad"]
    return matched[:5]


def make_slug(title, date_str):
    base = re.sub(r"[^a-z0-9]+", "-", (title or "dispatch").lower()).strip("-")
    base = "-".join(base.split("-")[:9]) or "dispatch"
    h = hashlib.sha1(f"{title.lower()}|{date_str}".encode("utf-8")).hexdigest()[:6]
    return f"{base}-{date_str}-{h}"


def fingerprint(title):
    words = re.findall(r"[a-z0-9]{3,}", (title or "").lower())
    stop = {"the", "and", "for", "with", "from", "says", "after", "into", "over", "news", "wire", "pakistan", "kashmir"}
    return " ".join([w for w in words if w not in stop][:6])


def extract_feed_image(entry):
    for key in ("media_content", "media_thumbnail"):
        for item in (entry.get(key) or []):
            url = (item.get("url") or "").strip()
            if url.startswith("http") and not any(b in url.lower() for b in ("logo", "icon", "avatar", "favicon", "googleusercontent.com/s2")):
                return url
    for enc in (entry.get("enclosures") or []):
        url = (enc.get("href") or enc.get("url") or "").strip()
        mime = (enc.get("type") or "").lower()
        if url.startswith("http") and ("image" in mime or url.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))):
            return url
    m = IMG_SRC_RE.search(str(entry.get("summary") or ""))
    if m and not any(b in m.group(1).lower() for b in ("logo", "icon", "pixel", "tracking", "news.google.com")):
        return m.group(1)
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
        if m and not any(b in m.group(1).lower() for b in ("logo", "default", "avatar")):
            return m.group(1).strip()
    except Exception:
        return ""
    return ""


def call_gemini_json(api_key, prompt, temperature=0.25):
    if not api_key:
        return None

    def _run():
        client = genai.Client(api_key=api_key)
        try:
            for model_id in TEXT_MODELS:
                try:
                    resp = client.models.generate_content(
                        model=model_id,
                        contents=prompt,
                        config=types.GenerateContentConfig(
                            temperature=temperature,
                            response_mime_type="application/json",
                        ),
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
                title = SOURCE_SUFFIX_RE.sub("", scrub_prose(raw_title, 145)).strip()
                fp = fingerprint(title)
                if not title or len(fp) < 8 or fp in seen:
                    continue
                seen.add(fp)
                summary = scrub_prose(entry.get("summary") or "", 360)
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
                stories.extend(json.loads(p.read_text(encoding="utf-8")).get("stories", []))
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
    date_str = str(s.get("date") or today_str)[:10]
    source_name = scrub_prose(s.get("source_name") or "INDUSVALE", 35) or "INDUSVALE"

    summary_en = scrub_prose(s.get("summary_en") or "", 320)
    body_en = scrub_prose(s.get("body_en") or "", 1600)
    if not summary_en and body_en:
        summary_en = smart_trim(body_en, 280)
    if not summary_en:
        summary_en = f"{title_en}. Correspondents on the {source_name} desk are verifying official records and regional market developments."
    if not body_en or len(body_en) < len(summary_en):
        body_en = f"{summary_en} Bureaus across Pakistan, Kashmir, and international financial centers continue tracking official briefings and market data."

    cities = s.get("cities") if isinstance(s.get("cities"), list) else []
    cities = [c for c in cities if c in CITY_RULES]
    if not cities:
        cities = infer_cities(title_en, summary_en, s.get("region") or "")
    region = scrub_prose(s.get("region") or cities[0], 35) or cities[0]
    if region.lower() in ("indusvale", "dawn", "business recorder", "pakistan", "global wire", "reddit"):
        region = cities[0]

    title_ur = scrub_prose(s.get("title_ur") or "", 170)
    summary_ur = scrub_prose(s.get("summary_ur") or "", 460)
    body_ur = scrub_prose(s.get("body_ur") or "", 2000)

    slug = str(s.get("slug") or "").strip() or make_slug(title_en, date_str)
    image_url = str(s.get("image_url") or "").strip()
    image_is_ai = bool(s.get("image_is_ai", False))
    image_note = str(s.get("image_note") or ("AI-generated editorial image" if image_is_ai else "")).strip()

    return {
        "id": str(s.get("id") or slug),
        "slug": slug,
        "desk": desk,
        "region": region,
        "cities": cities,
        "date": date_str,
        "published_at": str(s.get("published_at") or now_iso),
        "title_en": title_en,
        "title_ur": title_ur if has_urdu(title_ur) else "",
        "summary_en": summary_en,
        "summary_ur": summary_ur if has_urdu(summary_ur) else "",
        "body_en": body_en,
        "body_ur": body_ur if has_urdu(body_ur) else "",
        "source_name": source_name,
        "image_url": image_url,
        "image_is_ai": image_is_ai,
        "image_note": image_note,
        "image_prompt": str(s.get("image_prompt") or ""),
        "magazine_type": str(s.get("magazine_type") or ""),
        "magazine_week": str(s.get("magazine_week") or ""),
        "tags": s.get("tags") if isinstance(s.get("tags"), list) else [desk.lower()],
    }


def synthesize_edition(api_key, items, today_str, now_iso):
    if not api_key or not items:
        return [s for s in (normalize_story({
            "desk": it.get("desk", "WIRE"), "region": it.get("source", "Islamabad"),
            "date": today_str, "title_en": it.get("title", ""), "summary_en": it.get("summary", ""),
            "source_name": it.get("source", "INDUSVALE"), "image_url": it.get("image_url", ""),
        }, today_str, now_iso) for it in items[:MAX_NEW_STORIES_PER_RUN]) if s]

    img_lookup = {fingerprint(it["title"]): it.get("image_url", "") for it in items if it.get("image_url")}
    city_names = ", ".join(CITY_RULES.keys())
    prompt = (
        "You are Editor-in-Chief of Daily INDUSVALE, a calm, authoritative bilingual (English + Urdu) broadsheet "
        "built to Reuters and Financial Times standards. Synthesize 16 deduplicated stories from the inputs.\n"
        "Desk balance: 5 WIRE, 4 MARKETS, 4 SOCIAL, 3 MAGAZINE.\n"
        "Strict rules:\n"
        "- Zero HTML, zero URLs, zero unfinished sentences.\n"
        "- Never mention AJK, Azad Jammu & Kashmir, Ladakh, or Leh; strictly write Kashmir.\n"
        f"- Pick the exact primary city for `region` and 1-3 relevant cities for `cities` from: [{city_names}].\n"
        "- EVERY story MUST include authentic Urdu script translations (`title_ur`, `summary_ur`, `body_ur`) alongside crisp English (`title_en`, `summary_en`, `body_en`).\n"
        "- Include a concise visual `image_prompt` for editorial photography.\n"
        "Return a JSON array of objects with keys: "
        "desk, region, cities, date, title_en, title_ur, summary_en, summary_ur, body_en, body_ur, source_name, image_prompt.\n\n"
        f"Inputs:\n{json.dumps(items[:48], ensure_ascii=False)}"
    )
    data = call_gemini_json(api_key, prompt, temperature=0.22)
    if not isinstance(data, list) or len(data) < 4:
        return [s for s in (normalize_story({
            "desk": it.get("desk", "WIRE"), "region": it.get("source", "Islamabad"),
            "date": today_str, "title_en": it.get("title", ""), "summary_en": it.get("summary", ""),
            "source_name": it.get("source", "INDUSVALE"), "image_url": it.get("image_url", ""),
        }, today_str, now_iso) for it in items[:MAX_NEW_STORIES_PER_RUN]) if s]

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
            out.append(s)
    return out


def backfill_missing_urdu(api_key, stories):
    """Ensure EVERY archived & new story has real Urdu script translations."""
    if not api_key:
        return
    needs_ur = [s for s in stories if not has_urdu(s.get("title_ur")) or not has_urdu(s.get("summary_ur"))][:MAX_URDU_BACKFILL_PER_RUN]
    if not needs_ur:
        return
    batch_in = [
        {"slug": s["slug"], "title_en": s["title_en"], "summary_en": s["summary_en"], "body_en": s["body_en"][:700]}
        for s in needs_ur
    ]
    prompt = (
        "You are the senior Urdu news editor of Daily INDUSVALE. Translate every item into crisp, natural, "
        "journalistic Urdu script (اردو). Never leave any text in English. Never use AJK/Ladakh/Leh (write کشمیر).\n"
        "Return a JSON array of objects with exact keys: slug, title_ur, summary_ur, body_ur.\n\n"
        f"Items:\n{json.dumps(batch_in, ensure_ascii=False)}"
    )
    translated = call_gemini_json(api_key, prompt, temperature=0.15)
    if not isinstance(translated, list):
        return
    by_slug = {item.get("slug"): item for item in translated if isinstance(item, dict) and item.get("slug")}
    fixed = 0
    for s in needs_ur:
        tr = by_slug.get(s["slug"])
        if not tr:
            continue
        if has_urdu(tr.get("title_ur")):
            s["title_ur"] = scrub_prose(tr["title_ur"], 170)
        if has_urdu(tr.get("summary_ur")):
            s["summary_ur"] = scrub_prose(tr["summary_ur"], 460)
        if has_urdu(tr.get("body_ur")):
            s["body_ur"] = scrub_prose(tr["body_ur"], 2000)
        elif has_urdu(s.get("summary_ur")):
            s["body_ur"] = s["summary_ur"]
        if has_urdu(s.get("title_ur")):
            fixed += 1
    print(f"Urdu backfill translated {fixed}/{len(needs_ur)} stories.")


def backfill_missing_images(api_key, stories):
    """Generate lightweight WebP AI images for stories missing a photo, prioritizing Weekly Magazine & front page."""
    if not api_key:
        return
    ordered = sorted(
        [s for s in stories if not s.get("image_url")],
        key=lambda x: (0 if x.get("magazine_week") else 1, x.get("date", "")),
        reverse=False,
    )
    # Prioritize newest front-page stories first while keeping magazine first
    mag_missing = [s for s in stories if not s.get("image_url") and s.get("magazine_week")]
    other_missing = [s for s in stories if not s.get("image_url") and not s.get("magazine_week")]
    queue = (mag_missing + other_missing)[:MAX_AI_IMAGES_PER_RUN]

    done = 0
    for s in queue:
        prompt_hint = s.get("image_prompt") or f"{s['title_en']} in {s['region']}, editorial newsroom photography"
        img_path = generate_magazine.generate_editorial_image(api_key, s["slug"], prompt_hint)
        if img_path:
            s["image_url"] = img_path
            s["image_is_ai"] = True
            s["image_note"] = "AI-generated editorial image"
            done += 1
    print(f"AI WebP images generated this run: {done}/{len(queue)}.")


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
    weekly_stories = generate_magazine.generate_weekly_issue(api_key=api_key, archive_stories=fresh_stories + existing_archive, force=False)

    permanent_archive = merge_permanent_archive(existing_archive, weekly_stories + fresh_stories, today_str, now_iso)
    backfill_missing_urdu(api_key, permanent_archive)
    backfill_missing_images(api_key, permanent_archive)

    ARCHIVE_FILE.write_text(
        json.dumps({"updated_at": now.strftime("%Y-%m-%d %H:%M PKT"), "total_stories": len(permanent_archive), "stories": permanent_archive}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    (AUTO_DIR / "latest.json").write_text(
        json.dumps({"generated_at": now.strftime("%Y-%m-%d %H:%M PKT"), "total_archive": len(permanent_archive), "stories": permanent_archive[:24]}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"Edition complete: {len(permanent_archive)} permanent archive stories.")


if __name__ == "__main__":
    main()
