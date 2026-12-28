from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError, as_completed
import datetime
import hashlib
import html
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import quote
import feedparser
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

HTTP_TIMEOUT = 8
GEMINI_TIMEOUT_SECONDS = 55
MAX_AI_IMAGES_PER_RUN = 14
MAX_URDU_BACKFILL_PER_RUN = 60

TEXT_MODELS = ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-2.5-flash-lite")
TOLA_PER_TROY_OZ = 11.6638038 / 31.1034768

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json, application/rss+xml, application/xml, text/html;q=0.9, */*;q=0.8",
}

# Core Wire & Markets Feeds
CORE_FEEDS = [
    ("WIRE", "Dawn", "", "https://www.dawn.com/feeds/home", 6),
    ("MARKETS", "Business Recorder", "Karachi", "https://www.brecorder.com/feeds/latest-news", 6),
    ("MARKETS", "PSX & Macro", "Karachi", "https://news.google.com/rss/search?q=(PSX+OR+KSE-100+OR+SBP+OR+IMF+OR+rupee+OR+gold+OR+crude)+Pakistan+when:3d&hl=en-PK&gl=PK&ceid=PK:en", 5),
]

# Dedicated 6-Platform Social Radar Feeds (Reddit, Facebook, X, Instagram, TikTok, YouTube)
SOCIAL_FEEDS = [
    ("SOCIAL", "Reddit", "Islamabad", "https://news.google.com/rss/search?q=(site:reddit.com+OR+Reddit)+(Pakistan+OR+Kashmir+OR+Islamabad+OR+Karachi+OR+Lahore)+when:7d&hl=en-US&gl=US&ceid=US:en", 3),
    ("SOCIAL", "X", "Islamabad", "https://news.google.com/rss/search?q=(%22on+X%22+OR+Twitter+OR+site:x.com)+(Pakistan+OR+Kashmir+OR+Islamabad+OR+Karachi)+when:5d&hl=en-PK&gl=PK&ceid=PK:en", 3),
    ("SOCIAL", "Facebook", "Lahore", "https://news.google.com/rss/search?q=(%22on+Facebook%22+OR+Facebook+OR+site:facebook.com)+(Pakistan+OR+Kashmir+OR+Lahore+OR+Karachi)+when:5d&hl=en-PK&gl=PK&ceid=PK:en", 3),
    ("SOCIAL", "Instagram", "Dubai", "https://news.google.com/rss/search?q=(%22on+Instagram%22+OR+Instagram+OR+Reels)+(Pakistan+OR+Kashmir+OR+Dubai+OR+London)+when:7d&hl=en-US&gl=US&ceid=US:en", 3),
    ("SOCIAL", "TikTok", "Karachi", "https://news.google.com/rss/search?q=(TikTok+OR+%22on+TikTok%22)+(Pakistan+OR+Kashmir+OR+Karachi+OR+Lahore+OR+viral)+when:7d&hl=en-PK&gl=PK&ceid=PK:en", 3),
    ("SOCIAL", "YouTube", "Islamabad", "https://news.google.com/rss/search?q=(YouTube+OR+YouTuber+OR+podcast)+(Pakistan+OR+Kashmir+OR+Islamabad+OR+Karachi)+when:7d&hl=en-PK&gl=PK&ceid=PK:en", 3),
]

# Official YouTube News Channel Feeds (Reliable Atom XML with native HD thumbnails!)
YOUTUBE_CHANNELS = [
    ("YouTube · DawnNews", "Islamabad", "https://www.youtube.com/feeds/videos.xml?channel_id=UCaxR-D8FjZ-2otbU0_Y2grg"),
    ("YouTube · Geo News", "Karachi", "https://www.youtube.com/feeds/videos.xml?channel_id=UC_vt34w3szIicOxz1rBV0lA"),
    ("YouTube · Al Jazeera", "Dubai", "https://www.youtube.com/feeds/videos.xml?channel_id=UCNye-wNBqNL5ZzHSJj3l8Bg"),
]

# Dedicated Coverage For ALL 28 Cities (5 Pakistan + 5 Kashmir + 18 Global)
CITY_FEEDS = [
    ("Karachi", "Karachi OR Sindh Pakistan when:3d", "PK"),
    ("Lahore", "Lahore OR Punjab Pakistan when:3d", "PK"),
    ("Islamabad", "Islamabad OR Rawalpindi Pakistan when:3d", "PK"),
    ("Quetta", "Quetta OR Balochistan OR Gwadar when:7d", "PK"),
    ("Peshawar", "Peshawar OR Khyber Pakhtunkhwa when:4d", "PK"),
    ("Muzaffarabad", "Muzaffarabad OR Neelum Valley Kashmir when:14d", "PK"),
    ("Mirpur", "Mirpur OR Mangla OR Kotli Kashmir when:14d", "PK"),
    ("Skardu", "Skardu OR Baltistan OR Karakoram when:14d", "PK"),
    ("Gilgit", "Gilgit OR Hunza northern Pakistan when:14d", "PK"),
    ("Srinagar", "Srinagar OR Kashmir valley when:5d", "US"),
    ("Singapore", "Singapore economy OR markets OR policy when:4d", "US"),
    ("Dubai", "Dubai OR UAE economy OR markets when:4d", "US"),
    ("Kuala Lumpur", "\"Kuala Lumpur\" OR Malaysia economy OR markets when:4d", "US"),
    ("Sydney", "Sydney OR Australia economy OR markets when:4d", "US"),
    ("Auckland", "Auckland OR \"New Zealand\" economy OR news when:7d", "US"),
    ("Tokyo", "Tokyo OR Japan economy OR markets when:4d", "US"),
    ("Berlin", "Berlin OR Germany economy OR policy when:4d", "US"),
    ("Paris", "Paris OR France economy OR policy when:4d", "US"),
    ("London", "London OR UK economy OR markets when:4d", "US"),
    ("Oslo", "Oslo OR Norway economy OR energy when:7d", "US"),
    ("Barcelona", "Barcelona OR Spain economy OR news when:7d", "US"),
    ("New York", "\"New York\" OR \"Wall Street\" markets OR economy when:4d", "US"),
    ("Houston", "Houston OR Texas oil OR energy OR economy when:7d", "US"),
    ("Las Vegas", "\"Las Vegas\" business OR tech OR tourism when:7d", "US"),
    ("Rio de Janeiro", "\"Rio de Janeiro\" OR Brazil economy OR markets when:7d", "US"),
    ("Cairo", "Cairo OR Egypt economy OR trade when:7d", "US"),
    ("Moscow", "Moscow OR Russia economy OR diplomacy when:4d", "US"),
    ("Tel Aviv", "\"Tel Aviv\" OR Israel economy OR markets when:4d", "US"),
]

ALL_CITY_NAMES = [c[0] for c in CITY_FEEDS]

CITY_KEYWORDS = {
    "Karachi": ["karachi", "sindh", "psx", "kse", "sbp", "port qasim", "mqm", "hyderabad"],
    "Lahore": ["lahore", "punjab", "multan", "faisalabad", "sialkot"],
    "Islamabad": ["islamabad", "rawalpindi", "parliament", "senate", "ecc", "federal", "foreign office"],
    "Quetta": ["quetta", "balochistan", "gwadar", "kalat"],
    "Peshawar": ["peshawar", "khyber", "kp ", "kpk", "swat", "bannu"],
    "Muzaffarabad": ["muzaffarabad", "neelum", "sharda", "poonch", "bagh", "rawalakot"],
    "Mirpur": ["mirpur", "mangla", "kotli", "bhimber"],
    "Skardu": ["skardu", "baltistan", "karakoram", "kharpocho"],
    "Gilgit": ["gilgit", "hunza", "diamer"],
    "Srinagar": ["srinagar", "dal lake", "sonamarg", "gurez", "jammu", "kashmir valley"],
    "Singapore": ["singapore"],
    "Dubai": ["dubai", "uae", "abu dhabi", "emirates"],
    "Kuala Lumpur": ["kuala lumpur", "malaysia", "malaysian"],
    "Sydney": ["sydney", "australia", "australian"],
    "Auckland": ["auckland", "new zealand"],
    "Tokyo": ["tokyo", "japan", "japanese", "nikkei"],
    "Berlin": ["berlin", "germany", "german"],
    "Paris": ["paris", "france", "french"],
    "London": ["london", "britain", "british", "ftse", "uk "],
    "Oslo": ["oslo", "norway", "norwegian"],
    "Barcelona": ["barcelona", "spain", "spanish", "catalonia"],
    "New York": ["new york", "wall street", "nasdaq", "manhattan"],
    "Houston": ["houston", "texas"],
    "Las Vegas": ["las vegas", "nevada"],
    "Rio de Janeiro": ["rio de janeiro", "brazil", "brazilian"],
    "Cairo": ["cairo", "egypt", "egyptian", "suez"],
    "Moscow": ["moscow", "russia", "russian", "kremlin"],
    "Tel Aviv": ["tel aviv", "israel", "israeli"],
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
# FOOLPROOF MULTI-SOURCE MARKET ENGINE (FX + GOLD + WTI + BRENT + KSE-100)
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
            quote_d = ((item.get("indicators") or {}).get("quote") or [{}])[0]
            closes = [float(v) for v in (quote_d.get("close") or []) if isinstance(v, (int, float)) and v > 0]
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
        except Exception:
            continue
    return None


def fetch_stooq_quote(symbol):
    try:
        r = requests.get(f"https://stooq.com/q/d/l/?s={symbol}&i=d", headers=HEADERS, timeout=HTTP_TIMEOUT)
        if r.status_code != 200 or "Close" not in r.text:
            return None
        lines = [ln.strip() for ln in r.text.splitlines() if ln.strip() and not ln.startswith("Date")]
        closes = []
        for ln in lines[-10:]:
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
    except Exception:
        return None
    return None


def fetch_psx_kse100():
    """Official PSX Data Portal JSON/HTML fallback for KSE-100."""
    try:
        r = requests.get("https://dps.psx.com.pk/timeseries/eod/KSE100", headers=HEADERS, timeout=HTTP_TIMEOUT)
        if r.status_code == 200:
            pts = (r.json() or {}).get("data") or []
            if len(pts) >= 2:
                # PSX EOD array is newest-first: [timestamp, close, volume]
                vals = [float(p[1]) for p in pts[:6] if isinstance(p, list) and len(p) >= 2 and float(p[1]) > 1000]
                if len(vals) >= 2:
                    price = vals[0]
                    prev = vals[1]
                    for v in vals[1:]:
                        if abs(v - price) > 1e-6:
                            prev = v
                            break
                    return {"price": round(price, 2), "prev": round(prev, 2), "pct": _pct_change(price, prev)}
    except Exception as exc:
        print(f"PSX EOD JSON skipped: {exc}")

    for url in ("https://dps.psx.com.pk/indices", "https://dps.psx.com.pk/"):
        try:
            res = requests.get(url, headers=HEADERS, timeout=HTTP_TIMEOUT)
            if res.status_code != 200:
                continue
            m = re.search(
                r'KSE100.*?(\d{2,3},\d{3}(?:\.\d{1,2})?).*?([+-]?\d{1,4}(?:,\d{3})*\.\d{1,2})\s*\(\s*([+-]?\d+\.\d{1,2})%\s*\)',
                res.text,
                re.IGNORECASE | re.DOTALL,
            )
            if m:
                price = float(m.group(1).replace(",", ""))
                delta_pts = float(m.group(2).replace(",", ""))
                pct = float(m.group(3))
                return {"price": round(price, 2), "prev": round(price - delta_pts, 2), "pct": round(pct, 2)}
        except Exception:
            continue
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
    y_wti = fetch_yahoo_quote("CL=F") or fetch_stooq_quote("cl.f") or fetch_stooq_quote("uso.us")
    y_brent = fetch_yahoo_quote("BZ=F") or fetch_stooq_quote("cb.f") or fetch_stooq_quote("bno.us")
    y_gold = fetch_yahoo_quote("GC=F") or fetch_stooq_quote("xauusd")
    y_kse = fetch_psx_kse100() or fetch_yahoo_quote("%5EKSE") or fetch_stooq_quote("%5Ekse")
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
# PROSE SCRUBBING, PARALLEL 28-CITY + 6-SOCIAL INGEST, URDU & AI WEBP MEDIA
# ---------------------------------------------------------------------------

def is_valid_prose(text):
    if not text:
        return False
    words = re.findall(r"[A-Za-z0-9\u0600-\u06FF]{2,}", text)
    if len(words) < 4:
        return False
    alnum = sum(1 for ch in text if ch.isalnum() or ("\u0600" <= ch <= "\u06FF"))
    return (alnum / max(len(text), 1)) >= 0.48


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


def infer_cities(title, summary, region, seed_city=""):
    blob = f" {title} {summary} {region} ".lower()
    matched = []
    if seed_city and seed_city in CITY_KEYWORDS:
        matched.append(seed_city)
    for city, keys in CITY_KEYWORDS.items():
        if city not in matched and any(k in blob for k in keys):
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


def fetch_single_feed(task):
    desk, label, seed_city, url, limit, platform = task
    items = []
    try:
        res = requests.get(url, headers=HEADERS, timeout=HTTP_TIMEOUT)
        res.raise_for_status()
        parsed = feedparser.parse(res.content)
        for entry in parsed.entries[:limit]:
            raw_title = html.unescape(TAG_RE.sub(" ", str(entry.get("title") or "")))
            title = SOURCE_SUFFIX_RE.sub("", scrub_prose(raw_title, 145)).strip()
            if not title or len(title) < 12:
                continue
            summary = scrub_prose(entry.get("summary") or "", 340)
            if summary.lower().startswith(title.lower()[:30]):
                summary = ""
            link = (entry.get("link") or "").strip()
            img_url = extract_feed_image(entry)
            if not img_url and label in ("Dawn", "Business Recorder"):
                img_url = probe_og_image(link)
            items.append({
                "desk": desk,
                "source": label,
                "platform": platform,
                "seed_city": seed_city,
                "title": title,
                "summary": summary,
                "link": link,
                "image_url": img_url,
            })
    except Exception as exc:
        print(f"Feed skipped ({label}): {exc}")
    return items


def fetch_youtube_channel(task):
    label, seed_city, url = task
    items = []
    try:
        res = requests.get(url, headers=HEADERS, timeout=HTTP_TIMEOUT)
        res.raise_for_status()
        parsed = feedparser.parse(res.content)
        for entry in parsed.entries[:2]:
            title = scrub_prose(entry.get("title") or "", 140)
            if not title or len(title) < 12:
                continue
            vid_id = (entry.get("yt_videoid") or "").strip()
            thumb = f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg" if vid_id else extract_feed_image(entry)
            summary = scrub_prose(entry.get("summary") or "", 280)
            items.append({
                "desk": "SOCIAL",
                "source": label,
                "platform": "YOUTUBE",
                "seed_city": seed_city,
                "title": title,
                "summary": summary or f"Video dispatch from {label}: {title}",
                "link": (entry.get("link") or "").strip(),
                "image_url": thumb,
            })
    except Exception as exc:
        print(f"YouTube feed skipped ({label}): {exc}")
    return items


def fetch_all_sources_parallel():
    tasks = []
    for desk, label, seed_city, url, limit in CORE_FEEDS:
        tasks.append((desk, label, seed_city, url, limit, ""))
    for desk, label, seed_city, url, limit in SOCIAL_FEEDS:
        tasks.append((desk, label, seed_city, url, limit, label.upper()))
    for city, query, country in CITY_FEEDS:
        gl = "PK" if country == "PK" else "US"
        hl = "en-PK" if country == "PK" else "en-US"
        url = f"https://news.google.com/rss/search?q={quote(query)}&hl={hl}&gl={gl}&ceid={gl}:en"
        tasks.append(("WIRE", f"{city} Desk", city, url, 2, ""))

    collected = []
    with ThreadPoolExecutor(max_workers=12) as pool:
        futs = [pool.submit(fetch_single_feed, t) for t in tasks]
        yt_futs = [pool.submit(fetch_youtube_channel, yt) for yt in YOUTUBE_CHANNELS]
        for fut in as_completed(futs + yt_futs):
            try:
                collected.extend(fut.result())
            except Exception:
                continue

    # Deduplicate by headline fingerprint while keeping balanced representation across desks & cities
    deduped = []
    seen_fps = set()
    for it in collected:
        fp = fingerprint(it["title"])
        if not fp or fp in seen_fps:
            continue
        seen_fps.add(fp)
        deduped.append(it)
    return deduped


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
    # Keep non-magazine archive stories here; weekly magazines live cleanly in content/magazine/issue-*.json
    return [s for s in stories if isinstance(s, dict) and str(s.get("desk") or "").upper() != "MAGAZINE" and not s.get("magazine_week")]


def normalize_story(s, today_str, now_iso):
    title_en = scrub_prose(s.get("title_en") or s.get("title") or "", 140)
    if not title_en:
        return None
    desk = str(s.get("desk") or "WIRE").upper()
    if desk not in {"WIRE", "MARKETS", "SOCIAL"}:
        desk = "WIRE"
    date_str = str(s.get("date") or today_str)[:10]
    source_name = scrub_prose(s.get("source_name") or s.get("source") or "INDUSVALE", 38) or "INDUSVALE"
    platform = str(s.get("platform") or "").upper().strip()

    summary_en = scrub_prose(s.get("summary_en") or s.get("summary") or "", 320)
    body_en = scrub_prose(s.get("body_en") or "", 1500)
    if not summary_en and body_en:
        summary_en = smart_trim(body_en, 280)
    if not summary_en:
        summary_en = f"{title_en}. Correspondents on the {source_name} desk are verifying official briefings and regional impacts."
    if not body_en or len(body_en) < len(summary_en):
        body_en = f"{summary_en} Daily INDUSVALE bureaus continue tracking primary statements, market liquidity, and local developments for this dispatch."

    seed_city = str(s.get("seed_city") or "")
    cities = s.get("cities") if isinstance(s.get("cities"), list) else []
    cities = [c for c in cities if c in CITY_KEYWORDS]
    if not cities:
        cities = infer_cities(title_en, summary_en, s.get("region") or "", seed_city=seed_city)
    elif seed_city and seed_city in CITY_KEYWORDS and seed_city not in cities:
        cities.insert(0, seed_city)

    region = seed_city if seed_city in CITY_KEYWORDS else cities[0]

    title_ur = scrub_prose(s.get("title_ur") or "", 180)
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
        "platform": platform,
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
        "tags": [desk.lower()] + ([platform.lower()] if platform else []),
    }


def call_gemini_json(api_key, prompt, temperature=0.2):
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
                    print(f"Gemini text {model_id} skipped: {exc}")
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


def translate_story_batch_to_urdu(api_key, stories):
    """2-Tier Bulletproof Urdu Translation: Gemini Batch -> Parallel Google Translate Fallback (100% coverage)."""
    needs = [s for s in stories if not has_urdu(s.get("title_ur")) or not has_urdu(s.get("summary_ur"))][:MAX_URDU_BACKFILL_PER_RUN]
    if not needs:
        return

    # Tier 1: Gemini in reliable small chunks of 10
    if api_key:
        for i in range(0, len(needs), 10):
            chunk = needs[i:i + 10]
            payload = [{"slug": s["slug"], "title_en": s["title_en"], "summary_en": s["summary_en"]} for s in chunk]
            prompt = (
                "Translate each item into crisp, natural journalistic Urdu script (اردو). "
                "Never leave text in English. Never use AJK/Ladakh/Leh (write کشمیر). "
                "Return JSON array with exact keys: slug, title_ur, summary_ur.\n"
                f"{json.dumps(payload, ensure_ascii=False)}"
            )
            res = call_gemini_json(api_key, prompt, temperature=0.15)
            if isinstance(res, list):
                by_slug = {x.get("slug"): x for x in res if isinstance(x, dict) and x.get("slug")}
                for s in chunk:
                    tr = by_slug.get(s["slug"])
                    if not tr:
                        continue
                    if has_urdu(tr.get("title_ur")):
                        s["title_ur"] = scrub_prose(tr["title_ur"], 180)
                    if has_urdu(tr.get("summary_ur")):
                        s["summary_ur"] = scrub_prose(tr["summary_ur"], 460)
                        s["body_ur"] = s["summary_ur"]

    # Tier 2: Zero-key parallel Google Translate fallback for ANY story still missing Urdu
    still_missing = [s for s in needs if not has_urdu(s.get("title_ur")) or not has_urdu(s.get("summary_ur"))]
    if still_missing:
        def _tr_one(s):
            if not has_urdu(s.get("title_ur")):
                t = generate_magazine.translate_en_to_ur_fallback(s["title_en"])
                if t:
                    s["title_ur"] = t
            if not has_urdu(s.get("summary_ur")):
                sm = generate_magazine.translate_en_to_ur_fallback(s["summary_en"])
                if sm:
                    s["summary_ur"] = sm
                    s["body_ur"] = sm
            if not has_urdu(s.get("body_ur")):
                bd = generate_magazine.translate_en_to_ur_fallback(s["body_en"][:900])
                if bd:
                    s["body_ur"] = bd

        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(_tr_one, still_missing))

    done = sum(1 for s in needs if has_urdu(s.get("title_ur")))
    print(f"Urdu translation verified: {done}/{len(needs)} stories now in Urdu script.")


def attach_lightweight_images(api_key, stories):
    """Download press photos to local WebP or generate AI WebP images (always lightweight ~25KB)."""
    # First compress any remote press URLs on newest 20 stories so they load fast and never break
    for s in stories[:24]:
        url = s.get("image_url") or ""
        if url.startswith("http"):
            local = generate_magazine.download_and_compress_image(url, s["slug"])
            if local:
                s["image_url"] = local

    # Then generate AI editorial WebP for stories missing an image (front page & social prioritized)
    missing = [s for s in stories if not s.get("image_url")][:MAX_AI_IMAGES_PER_RUN]
    gen_count = 0
    for s in missing:
        hint = f"{s['title_en']}, {s['region']}, {s['desk'].lower()} journalism"
        img_path = generate_magazine.generate_editorial_image(api_key, s["slug"], hint)
        if img_path:
            s["image_url"] = img_path
            s["image_is_ai"] = True
            s["image_note"] = "AI-generated editorial image"
            gen_count += 1
    print(f"Lightweight WebP AI images generated: {gen_count}/{len(missing)}.")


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

    raw_items = fetch_all_sources_parallel()
    print(f"Parallel ingest fetched {len(raw_items)} unique stories across 28 cities + 6 social platforms + markets.")

    incoming = [s for s in (normalize_story(it, today_str, now_iso) for it in raw_items) if s]

    # Ensure current week's Magazine issue exists (with AI WebP images & Urdu)
    generate_magazine.generate_weekly_issue(api_key=api_key, archive_stories=incoming + existing_archive, force=False)

    permanent_archive = merge_permanent_archive(existing_archive, incoming, today_str, now_iso)
    translate_story_batch_to_urdu(api_key, permanent_archive)
    attach_lightweight_images(api_key, permanent_archive)

    ARCHIVE_FILE.write_text(
        json.dumps({"updated_at": now.strftime("%Y-%m-%d %H:%M PKT"), "total_stories": len(permanent_archive), "stories": permanent_archive}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    (AUTO_DIR / "latest.json").write_text(
        json.dumps({"generated_at": now.strftime("%Y-%m-%d %H:%M PKT"), "total_archive": len(permanent_archive), "stories": permanent_archive[:30]}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    desk_counts = {}
    for s in permanent_archive:
        desk_counts[s["desk"]] = desk_counts.get(s["desk"], 0) + 1
    print(f"Archive saved: total={len(permanent_archive)} desks={desk_counts}")


if __name__ == "__main__":
    main()
