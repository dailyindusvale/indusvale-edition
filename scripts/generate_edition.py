from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime
import hashlib
import html
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, quote, urlparse
import feedparser
import requests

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
TOLA_PER_TROY_OZ = 11.6638038 / 31.1034768

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json, application/rss+xml, application/xml, text/html;q=0.9, */*;q=0.8",
}

SOCIAL_PLATFORMS = ["REDDIT", "X", "THREADS", "FACEBOOK", "INSTAGRAM", "TIKTOK", "YOUTUBE"]

# Core Wire & Markets Feeds (no blind MARKETS/Karachi forcing on general news feeds)
CORE_FEEDS = [
    ("WIRE", "Dawn", "", "https://www.dawn.com/feeds/home", 8, ""),
    ("WIRE", "Business Recorder", "", "https://www.brecorder.com/feeds/latest-news", 8, ""),
    ("MARKETS", "PSX & Macro", "Karachi", "https://news.google.com/rss/search?q=(PSX+OR+KSE-100+OR+SBP+OR+IMF+OR+rupee+OR+gold+OR+crude)+Pakistan+when:3d&hl=en-PK&gl=PK&ceid=PK:en", 6, ""),
    ("MARKETS", "Global Markets", "New York", "https://www.bing.com/news/search?q=oil+gold+stock+market+economy+global&format=rss", 6, ""),
]

YOUTUBE_CHANNELS = [
    ("YouTube · DawnNews", "Islamabad", "https://www.youtube.com/feeds/videos.xml?channel_id=UCaxR-D8FjZ-2otbU0_Y2grg"),
    ("YouTube · Geo News", "Karachi", "https://www.youtube.com/feeds/videos.xml?channel_id=UC_vt34w3szIicOxz1rBV0lA"),
    ("YouTube · ARY News", "Lahore", "https://www.youtube.com/feeds/videos.xml?channel_id=UCMmpLL2ucRHAXbNHiCPyIyg"),
    ("YouTube · Al Jazeera", "Dubai", "https://www.youtube.com/feeds/videos.xml?channel_id=UCNye-wNBqNL5ZzHSJj3l8Bg"),
    ("YouTube · BBC News", "London", "https://www.youtube.com/feeds/videos.xml?channel_id=UC16niRr50-MSBwiO3YDb3RA"),
    ("YouTube · Bloomberg", "New York", "https://www.youtube.com/feeds/videos.xml?channel_id=UCIALMKvObZNtJ6AmdCLP7Lg"),
]

SOCIAL_PLATFORM_QUERIES = [
    ("REDDIT", "Islamabad", "Reddit Pakistan OR Islamabad OR Karachi OR Lahore trending discussion"),
    ("REDDIT", "Srinagar", "Reddit Kashmir OR Srinagar OR Muzaffarabad OR Dubai OR London trending"),
    ("REDDIT", "New York", "Reddit worldnews OR technology OR markets trending viral"),
    ("X", "Islamabad", "X Twitter Pakistan OR Islamabad OR Karachi OR Lahore trending viral"),
    ("X", "Srinagar", "X Twitter Kashmir OR Srinagar OR Dubai OR London alert traffic weather"),
    ("X", "New York", "X Twitter breaking trending global markets New York Tokyo Berlin"),
    ("THREADS", "Islamabad", "Threads Meta app Pakistan OR India OR Asia trending viral discussion"),
    ("THREADS", "Dubai", "Threads social media Dubai OR London OR New York OR Singapore trending"),
    ("THREADS", "London", "Meta Threads trending viral news conversation technology"),
    ("FACEBOOK", "Karachi", "Facebook viral Pakistan OR Karachi OR Lahore OR Islamabad road weather incident"),
    ("FACEBOOK", "Muzaffarabad", "Facebook Kashmir OR Muzaffarabad OR Mirpur OR Peshawar OR Quetta local update"),
    ("FACEBOOK", "Singapore", "Facebook trending Singapore OR Kuala Lumpur OR Sydney OR Cairo local news"),
    ("INSTAGRAM", "Lahore", "Instagram Reels viral Pakistan OR Lahore OR Karachi OR Islamabad trending"),
    ("INSTAGRAM", "Dubai", "Instagram trending Dubai OR London OR Paris OR Barcelona OR Tokyo travel"),
    ("INSTAGRAM", "Srinagar", "Instagram Kashmir OR Skardu OR Gilgit OR Srinagar snow travel viral"),
    ("TIKTOK", "Karachi", "TikTok viral Pakistan OR Karachi OR Lahore OR Islamabad trending video"),
    ("TIKTOK", "London", "TikTok trending London OR New York OR Las Vegas OR Sydney OR Tokyo"),
    ("TIKTOK", "Dubai", "TikTok viral Dubai OR Cairo OR Kuala Lumpur OR Singapore trending"),
    ("YOUTUBE", "Islamabad", "YouTube podcast OR vlog OR viral Pakistan OR Islamabad OR Karachi OR Kashmir"),
    ("YOUTUBE", "London", "YouTube trending documentary markets London OR New York OR Dubai"),
]

CITY_FEEDS = [
    ("Karachi", "Karachi traffic OR road OR police OR weather OR incident OR business", "PK"),
    ("Lahore", "Lahore motorway OR fog OR traffic OR incident OR Punjab news", "PK"),
    ("Islamabad", "Islamabad Rawalpindi traffic OR CDA OR weather OR capital news", "PK"),
    ("Quetta", "Quetta Balochistan weather OR highway OR security OR local news", "PK"),
    ("Peshawar", "Peshawar Khyber weather OR earthquake OR road OR local news", "PK"),
    ("Muzaffarabad", "Muzaffarabad Neelum Kashmir snow OR road OR landslide OR local news", "PK"),
    ("Mirpur", "Mirpur Mangla Kotli Kashmir road OR local OR diaspora news", "PK"),
    ("Skardu", "Skardu Baltistan highway OR flight OR snow OR tourism news", "PK"),
    ("Gilgit", "Gilgit Hunza Karakoram highway OR snow OR weather news", "PK"),
    ("Srinagar", "Srinagar Kashmir highway OR snow OR flight OR power OR local news", "US"),
    ("Singapore", "Singapore MRT OR traffic OR weather OR economy OR local news", "US"),
    ("Dubai", "Dubai RTA OR traffic OR weather OR economy OR UAE news", "US"),
    ("Kuala Lumpur", "Kuala Lumpur Malaysia traffic OR flood OR weather OR economy news", "US"),
    ("Sydney", "Sydney Australia weather OR transport OR incident OR economy news", "US"),
    ("Auckland", "Auckland New Zealand weather OR transport OR local news", "US"),
    ("Tokyo", "Tokyo Japan earthquake OR weather OR transport OR economy news", "US"),
    ("Berlin", "Berlin Germany transport OR weather OR policy OR local news", "US"),
    ("Paris", "Paris France transport OR weather OR policy OR local news", "US"),
    ("London", "London UK transport OR weather OR economy OR local news", "US"),
    ("Oslo", "Oslo Norway weather OR energy OR transport OR local news", "US"),
    ("Barcelona", "Barcelona Spain transport OR weather OR tourism OR local news", "US"),
    ("New York", "New York City weather OR subway OR markets OR incident news", "US"),
    ("Houston", "Houston Texas traffic OR weather OR energy OR local news", "US"),
    ("Las Vegas", "Las Vegas Nevada traffic OR weather OR event OR local news", "US"),
    ("Rio de Janeiro", "Rio de Janeiro Brazil weather OR traffic OR economy OR local news", "US"),
    ("Cairo", "Cairo Egypt traffic OR Suez OR economy OR local news", "US"),
    ("Moscow", "Moscow Russia weather OR transport OR economy OR news", "US"),
    ("Tel Aviv", "Tel Aviv Israel alert OR markets OR transport OR local news", "US"),
]

CITY_KEYWORDS = {
    "Karachi": ["karachi", "sindh", "psx", "kse-100", "kse100", "sbp", "state bank", "port qasim", "mqm", "hyderabad"],
    "Lahore": ["lahore", "punjab", "multan", "faisalabad", "sialkot", "motorway"],
    "Islamabad": ["islamabad", "rawalpindi", "parliament", "senate", "national assembly", "ecc", "cda", "federal", "foreign office", "taliban", "afghanistan", "kabul", "pakistan"],
    "Quetta": ["quetta", "balochistan", "gwadar", "kalat", "chaman"],
    "Peshawar": ["peshawar", "khyber", "kp ", "kpk", "swat", "bannu"],
    "Muzaffarabad": ["muzaffarabad", "neelum", "sharda", "poonch", "bagh", "rawalakot"],
    "Mirpur": ["mirpur", "mangla", "kotli", "bhimber"],
    "Skardu": ["skardu", "baltistan", "karakoram", "kharpocho"],
    "Gilgit": ["gilgit", "hunza", "diamer"],
    "Srinagar": ["srinagar", "dal lake", "sonamarg", "gurez", "jammu", "kashmir"],
    "Singapore": ["singapore", "changi", "mrt"],
    "Dubai": ["dubai", "uae", "abu dhabi", "emirates"],
    "Kuala Lumpur": ["kuala lumpur", "malaysia", "malaysian"],
    "Sydney": ["sydney", "australia", "australian", "nsw"],
    "Auckland": ["auckland", "new zealand"],
    "Tokyo": ["tokyo", "japan", "japanese", "nikkei"],
    "Berlin": ["berlin", "germany", "german"],
    "Paris": ["paris", "france", "french"],
    "London": ["london", "britain", "british", "ftse", "uk "],
    "Oslo": ["oslo", "norway", "norwegian"],
    "Barcelona": ["barcelona", "spain", "spanish", "catalonia"],
    "New York": ["new york", "wall street", "nasdaq", "manhattan", "nyc", "trump", "white house", "washington", "cuba", "havana", "u.s.", "united states", "us strikes", "pentagon"],
    "Houston": ["houston", "texas"],
    "Las Vegas": ["las vegas", "nevada"],
    "Rio de Janeiro": ["rio de janeiro", "brazil", "brazilian"],
    "Cairo": ["cairo", "egypt", "egyptian", "suez"],
    "Moscow": ["moscow", "russia", "russian", "kremlin", "ukraine", "kyiv"],
    "Tel Aviv": ["tel aviv", "israel", "israeli"],
}

MARKET_KEYWORDS_RE = re.compile(
    r"\b(psx|kse-?100|sbp|imf|fbr|ecc|rupee|pkr|dollar|forex|bullion|gold|crude|brent|wti|oil\s+price|"
    r"petrol|diesel|tariff|tariffs|inflation|gdp|budget|circular\s+debt|tax|exports|imports|trade\s+deficit|"
    r"stocks|stock\s+market|equities|interest\s+rate|central\s+bank|remittances|privatisation|privatization|"
    r"revenue|profit|earnings|investor|investors|bond\s+yield|cryptocurrency|bitcoin|economy|economic|lpg|refinery)\b",
    re.IGNORECASE,
)

TAG_RE = re.compile(r"<[^>]+>")
ENCODED_TAG_RE = re.compile(r"&lt;[^&]*&gt;", re.IGNORECASE)
FRAGMENT_TAG_RE = re.compile(r"</?\s*(?:a|p|div|span|br|font|href|target|img)[^>]*>", re.IGNORECASE)
URL_RE = re.compile(r"https?://\S+|www\.\S+|href\s*=\s*['\"]?[^'\">\s]+|target\s*=\s*['\"]?[^'\">\s]+", re.IGNORECASE)
IMG_SRC_RE = re.compile(r'<img[^>]+src=["\'](https?://[^"\']+)["\']', re.IGNORECASE)
OG_IMAGE_RE = re.compile(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\'](https?://[^"\']+)["\']', re.IGNORECASE)
P_TAG_RE = re.compile(r"<p(?:\s[^>]*)?>(.*?)</p>", re.IGNORECASE | re.DOTALL)
SCRIPT_STYLE_RE = re.compile(r"<(?:script|style|noscript|header|footer|nav|aside)[^>]*>.*?</(?:script|style|noscript|header|footer|nav|aside)>", re.IGNORECASE | re.DOTALL)
WS_RE = re.compile(r"\s+")
SOURCE_SUFFIX_RE = re.compile(r"\s+[-|–—]\s+[A-Za-z0-9 .&/]+$")
FORBIDDEN_TERMS_RE = re.compile(r"\b(ajk|azad jammu\s*&?\s*kashmir|ladakh|leh)\b", re.IGNORECASE)
URDU_SCRIPT_RE = re.compile(r"[\u0600-\u06FF]{3,}")

NOISE_PARA_RE = re.compile(
    r"(cookie|subscribe|sign\s+up|sign\s+in|log\s+in|all\s+rights\s+reserved|copyright\s*©|"
    r"privacy\s+policy|terms\s+of\s+(?:use|service)|advertisement|follow\s+us\s+on|whatsapp\s+channel|"
    r"download\s+(?:our|the)\s+app|read\s+more:|also\s+read:|published\s+in\s+dawn|javascript\s+is\s+disabled|"
    r"enable\s+javascript|comments\s+are\s+closed|share\s+this\s+article)",
    re.IGNORECASE,
)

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
# LIVE MULTI-SOURCE MARKET ENGINE (FX + GOLD + WTI + BRENT + KSE-100)
# ---------------------------------------------------------------------------

def _pct_change(curr, prev):
    try:
        c, p = float(curr), float(prev)
        return round(((c - p) / p) * 100.0, 2) if p != 0 else None
    except Exception:
        return None


def fetch_yahoo_quote(symbol):
    for host in ("query1.finance.yahoo.com", "query2.finance.yahoo.com"):
        try:
            res = requests.get(f"https://{host}/v8/finance/chart/{symbol}?interval=1d&range=7d", headers=HEADERS, timeout=HTTP_TIMEOUT)
            if res.status_code != 200:
                continue
            result = (res.json().get("chart") or {}).get("result") or []
            if not result:
                continue
            item = result[0]
            meta = item.get("meta") or {}
            q = ((item.get("indicators") or {}).get("quote") or [{}])[0]
            closes = [float(v) for v in (q.get("close") or []) if isinstance(v, (int, float)) and v > 0]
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
    try:
        r = requests.get("https://dps.psx.com.pk/timeseries/eod/KSE100", headers=HEADERS, timeout=HTTP_TIMEOUT)
        if r.status_code == 200:
            pts = (r.json() or {}).get("data") or []
            vals = [float(p[1]) for p in pts[:6] if isinstance(p, list) and len(p) >= 2 and 50000 < float(p[1]) < 280000]
            if len(vals) >= 2:
                price, prev = vals[0], vals[1]
                for v in vals[1:]:
                    if abs(v - price) > 1e-6:
                        prev = v
                        break
                return {"price": round(price, 2), "prev": round(prev, 2), "pct": _pct_change(price, prev)}
    except Exception:
        pass
    for url in ("https://dps.psx.com.pk/indices", "https://dps.psx.com.pk/"):
        try:
            res = requests.get(url, headers=HEADERS, timeout=HTTP_TIMEOUT)
            if res.status_code != 200:
                continue
            m = re.search(
                r'KSE100.*?(\d{2,3},\d{3}(?:\.\d{1,2})?).*?([+-]?\d{1,4}(?:,\d{3})*\.\d{1,2})\s*\(\s*([+-]?\d+\.\d{1,2})%\s*\)',
                res.text, re.IGNORECASE | re.DOTALL,
            )
            if m:
                price = float(m.group(1).replace(",", ""))
                if 50000 < price < 280000:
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
    y_wti = fetch_yahoo_quote("CL=F") or fetch_stooq_quote("cl.f")
    y_brent = fetch_yahoo_quote("BZ=F") or fetch_stooq_quote("cb.f")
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
    if y_kse and 50000 < y_kse["price"] < 280000:
        _apply_quote(market, prev, changes, "kse100", y_kse["price"], y_kse["prev"], y_kse["pct"], 2)
        sources.append("KSE100")

    commodities_url = os.environ.get("COMMODITIES_JSON_URL", "").strip()
    if commodities_url:
        try:
            c_data = requests.get(commodities_url, headers=HEADERS, timeout=HTTP_TIMEOUT).json()
            for key, dec in (("gold_pkr_tola", 0), ("wti_usd", 2), ("brent_usd", 2), ("kse100", 2), ("petrol_pkr", 2)):
                if isinstance(c_data.get(key), (int, float)):
                    _apply_quote(market, prev, changes, key, c_data[key], None, None, dec)
        except Exception:
            pass

    market["prev"] = prev
    market["changes"] = changes
    market["sources"] = sources
    market["updated_at"] = pkt_now().strftime("%Y-%m-%d %H:%M PKT")
    MARKET_FILE.parent.mkdir(parents=True, exist_ok=True)
    MARKET_FILE.write_text(json.dumps(market, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# REAL ARTICLE EXTRACTION + ACCURATE DESK/CITY CLASSIFICATION
# ---------------------------------------------------------------------------

def is_valid_prose(text):
    if not text:
        return False
    words = re.findall(r"[A-Za-z0-9\u0600-\u06FF]{2,}", text)
    if len(words) < 4:
        return False
    alnum = sum(1 for ch in text if ch.isalnum() or ("\u0600" <= ch <= "\u06FF"))
    return (alnum / max(len(text), 1)) >= 0.48


def smart_trim(text, max_len=340):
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


def scrub_prose(raw, max_len=380):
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


def unwrap_real_url(raw_url):
    """Unwrap Bing News apiclick redirects into the direct publisher URL."""
    url = (raw_url or "").strip()
    if not url.startswith("http"):
        return ""
    try:
        parsed = urlparse(url)
        if "bing.com" in parsed.netloc.lower() and "apiclick" in parsed.path.lower():
            qs = parse_qs(parsed.query)
            if qs.get("url") and qs["url"][0].startswith("http"):
                return qs["url"][0]
    except Exception:
        pass
    return url


def extract_article_paragraphs_and_image(article_url, max_paras=4):
    """Fetch real publisher HTML and return (paragraphs_list, og_image_url) for authentic multi-paragraph copy."""
    url = unwrap_real_url(article_url)
    if not url or "news.google.com" in url or "youtube.com" in url or "youtu.be" in url:
        return [], ""
    try:
        res = requests.get(url, headers=HEADERS, timeout=6, stream=True)
        if res.status_code != 200:
            return [], ""
        ctype = (res.headers.get("content-type") or "").lower()
        if "html" not in ctype and "text" not in ctype:
            return [], ""
        raw_html = res.raw.read(140000, decode_content=True).decode("utf-8", errors="ignore")
    except Exception:
        return [], ""

    og_img = ""
    m_og = OG_IMAGE_RE.search(raw_html)
    if m_og:
        cand = m_og.group(1).strip()
        if cand.startswith("http") and not any(b in cand.lower() for b in ("logo", "default", "avatar", "icon")):
            og_img = cand

    cleaned_html = SCRIPT_STYLE_RE.sub(" ", raw_html)
    paras = []
    seen = set()
    for match in P_TAG_RE.finditer(cleaned_html):
        raw_p = match.group(1)
        p = scrub_prose(raw_p, max_len=420)
        if len(p) < 60 or NOISE_PARA_RE.search(p):
            continue
        norm = p.lower()[:60]
        if norm in seen:
            continue
        seen.add(norm)
        paras.append(p)
        if len(paras) >= max_paras:
            break
    return paras, og_img


def classify_desk(raw_desk, title, summary, platform=""):
    if raw_desk == "SOCIAL" or platform:
        return "SOCIAL"
    blob = f"{title} {summary}"
    if MARKET_KEYWORDS_RE.search(blob):
        return "MARKETS"
    return "WIRE"


def infer_cities(title, summary, region, seed_city=""):
    blob = f" {title} {summary} {region} ".lower()
    matched = []
    for city, keys in CITY_KEYWORDS.items():
        if any(k in blob for k in keys):
            matched.append(city)
    if seed_city and seed_city in CITY_KEYWORDS:
        if seed_city not in matched:
            if not matched:
                matched.insert(0, seed_city)
            else:
                matched.append(seed_city)
    if not matched:
        matched = ["Islamabad"]
    return matched[:5]


def make_slug(title, date_str, platform=""):
    prefix = f"{platform.lower()}-" if platform else ""
    base = re.sub(r"[^a-z0-9]+", "-", (title or "dispatch").lower()).strip("-")
    base = "-".join(base.split("-")[:8]) or "dispatch"
    h = hashlib.sha1(f"{platform}|{title.lower()}|{date_str}".encode("utf-8")).hexdigest()[:6]
    return f"{prefix}{base}-{date_str}-{h}"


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


def fetch_single_feed(task):
    desk, label, seed_city, url, limit, platform = task
    items = []
    try:
        res = requests.get(url, headers=HEADERS, timeout=HTTP_TIMEOUT)
        res.raise_for_status()
        parsed = feedparser.parse(res.content)
        for entry in parsed.entries[:limit]:
            raw_title = html.unescape(TAG_RE.sub(" ", str(entry.get("title") or "")))
            title = SOURCE_SUFFIX_RE.sub("", scrub_prose(raw_title, 140)).strip()
            if not title or len(title) < 12:
                continue
            summary = scrub_prose(entry.get("summary") or "", 320)
            if summary.lower().startswith(title.lower()[:30]):
                summary = ""
            raw_link = unwrap_real_url(entry.get("link") or "")
            img_url = extract_feed_image(entry)

            body_paras = []
            # Try RSS content:encoded first
            for content_block in (entry.get("content") or []):
                val = content_block.get("value") or ""
                for m in P_TAG_RE.finditer(val):
                    p = scrub_prose(m.group(1), 400)
                    if len(p) >= 60 and not NOISE_PARA_RE.search(p):
                        body_paras.append(p)
                    if len(body_paras) >= 4:
                        break

            # Extract real paragraphs from direct publisher articles (Dawn, Business Recorder, Bing-unwrapped URLs)
            if len(body_paras) < 2 and raw_link and "news.google.com" not in raw_link:
                ext_paras, og_img = extract_article_paragraphs_and_image(raw_link, max_paras=4)
                if ext_paras:
                    body_paras = ext_paras
                if not img_url and og_img:
                    img_url = og_img

            if not summary and body_paras:
                summary = smart_trim(body_paras[0], 260)

            items.append({
                "desk": desk,
                "source": label,
                "platform": platform,
                "seed_city": seed_city,
                "title": title,
                "summary": summary,
                "body_en": "\n\n".join(body_paras) if body_paras else summary,
                "source_url": raw_link,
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
        for entry in parsed.entries[:3]:
            title = scrub_prose(entry.get("title") or "", 140)
            if not title or len(title) < 12:
                continue
            vid_id = (entry.get("yt_videoid") or "").strip()
            thumb = f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg" if vid_id else extract_feed_image(entry)
            summary = scrub_prose(entry.get("summary") or "", 300)
            items.append({
                "desk": "SOCIAL",
                "source": label,
                "platform": "YOUTUBE",
                "seed_city": seed_city,
                "title": title,
                "summary": summary or title,
                "body_en": summary or title,
                "source_url": (entry.get("link") or "").strip(),
                "image_url": thumb,
            })
    except Exception as exc:
        print(f"YouTube feed skipped ({label}): {exc}")
    return items


def fetch_all_sources_parallel():
    tasks = list(CORE_FEEDS)

    for platform, seed_city, query in SOCIAL_PLATFORM_QUERIES:
        bing_url = f"https://www.bing.com/news/search?q={quote(query)}&format=rss"
        gnews_url = f"https://news.google.com/rss/search?q={quote(query + ' when:7d')}&hl=en-US&gl=US&ceid=US:en"
        tasks.append(("SOCIAL", f"{platform.title()} Pulse", seed_city, bing_url, 4, platform))
        tasks.append(("SOCIAL", f"{platform.title()} Radar", seed_city, gnews_url, 3, platform))

    for city, query, country in CITY_FEEDS:
        gl = "PK" if country == "PK" else "US"
        hl = "en-PK" if country == "PK" else "en-US"
        g_url = f"https://news.google.com/rss/search?q={quote(query + ' when:7d')}&hl={hl}&gl={gl}&ceid={gl}:en"
        b_url = f"https://www.bing.com/news/search?q={quote(query)}&format=rss"
        tasks.append(("WIRE", f"{city} Desk", city, g_url, 3, ""))
        tasks.append(("WIRE", f"{city} Wire", city, b_url, 2, ""))

    collected = []
    with ThreadPoolExecutor(max_workers=16) as pool:
        futs = [pool.submit(fetch_single_feed, t) for t in tasks]
        yt_futs = [pool.submit(fetch_youtube_channel, yt) for yt in YOUTUBE_CHANNELS]
        for fut in as_completed(futs + yt_futs):
            try:
                collected.extend(fut.result())
            except Exception:
                continue

    deduped = []
    seen_keys = set()
    city_plat_counts = {}
    for it in collected:
        fp = fingerprint(it["title"])
        if not fp:
            continue
        d_key = (it["desk"], it["platform"], fp)
        if d_key in seen_keys:
            continue
        cp_key = (it["seed_city"] or "Global", it["desk"], it["platform"])
        if city_plat_counts.get(cp_key, 0) >= 12:
            continue
        seen_keys.add(d_key)
        city_plat_counts[cp_key] = city_plat_counts.get(cp_key, 0) + 1
        deduped.append(it)
    return deduped


def load_permanent_archive():
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    stories = []
    if ARCHIVE_FILE.exists():
        try:
            data = json.loads(ARCHIVE_FILE.read_text(encoding="utf-8"))
            stories = data.get("stories") or [] if isinstance(data, dict) else data
        except Exception:
            stories = []
    return [s for s in stories if isinstance(s, dict) and str(s.get("desk") or "").upper() != "MAGAZINE" and not s.get("magazine_week")]


def normalize_story(s, today_str, now_iso):
    title_en = scrub_prose(s.get("title_en") or s.get("title") or "", 140)
    if not title_en:
        return None
    raw_desk = str(s.get("desk") or "WIRE").upper()
    platform = str(s.get("platform") or "").upper().strip()
    if raw_desk == "SOCIAL" and platform not in SOCIAL_PLATFORMS:
        platform = "X"
    summary_en = scrub_prose(s.get("summary_en") or s.get("summary") or "", 300) or title_en
    desk = classify_desk(raw_desk, title_en, summary_en, platform=platform)

    date_str = str(s.get("date") or today_str)[:10]
    source_name = scrub_prose(s.get("source_name") or s.get("source") or "INDUSVALE", 38) or "INDUSVALE"

    # Preserve genuine multi-paragraph \n\n bodies (zero canned boilerplate!)
    raw_body = str(s.get("body_en") or "").strip()
    body_blocks = [scrub_prose(b, 480) for b in re.split(r"\n\s*\n+", raw_body) if scrub_prose(b, 480)]
    body_en = "\n\n".join(body_blocks) if body_blocks else summary_en

    seed_city = str(s.get("seed_city") or "")
    cities = s.get("cities") if isinstance(s.get("cities"), list) else []
    cities = [c for c in cities if c in CITY_KEYWORDS]
    if not cities:
        cities = infer_cities(title_en, summary_en, s.get("region") or "", seed_city=seed_city)
    region = cities[0]

    title_ur = scrub_prose(s.get("title_ur") or "", 180)
    summary_ur = scrub_prose(s.get("summary_ur") or "", 460)
    body_ur_raw = str(s.get("body_ur") or "").strip()
    body_ur_blocks = [scrub_prose(b, 600) for b in re.split(r"\n\s*\n+", body_ur_raw) if scrub_prose(b, 600)]
    body_ur = "\n\n".join(body_ur_blocks) if body_ur_blocks else ""

    slug = str(s.get("slug") or "").strip() or make_slug(title_en, date_str, platform=platform)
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
        "highlights_en": s.get("highlights_en") if isinstance(s.get("highlights_en"), list) else [],
        "editorial_expanded": bool(s.get("editorial_expanded", False)),
        "source_name": source_name,
        "source_url": str(s.get("source_url") or "").strip(),
        "image_url": image_url,
        "image_is_ai": image_is_ai,
        "image_note": image_note,
        "tags": [desk.lower()] + ([platform.lower()] if platform else []),
    }


def merge_permanent_archive(existing, incoming, today_str, now_iso):
    merged = []
    seen_slugs = set()
    seen_desk_fps = set()
    for raw in incoming + existing:
        s = normalize_story(raw, raw.get("date") or today_str, raw.get("published_at") or now_iso)
        if not s:
            continue
        fp = fingerprint(s["title_en"])
        dfp = (s["desk"], s["platform"], fp)
        if s["slug"] in seen_slugs or (fp and dfp in seen_desk_fps):
            continue
        seen_slugs.add(s["slug"])
        if fp:
            seen_desk_fps.add(dfp)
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
    incoming = [s for s in (normalize_story(it, today_str, now_iso) for it in raw_items) if s]
    multi_p = sum(1 for s in incoming if "\n\n" in s["body_en"])
    print(f"Fetched {len(incoming)} fresh stories ({multi_p} with extracted multi-paragraph publisher text).")

    generate_magazine.generate_weekly_issue(api_key=api_key, archive_stories=incoming + existing_archive, force=False)
    permanent_archive = merge_permanent_archive(existing_archive, incoming, today_str, now_iso)

    ARCHIVE_FILE.write_text(
        json.dumps({"updated_at": now.strftime("%Y-%m-%d %H:%M PKT"), "total_stories": len(permanent_archive), "stories": permanent_archive}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    (AUTO_DIR / "latest.json").write_text(
        json.dumps({"generated_at": now.strftime("%Y-%m-%d %H:%M PKT"), "total_archive": len(permanent_archive), "stories": permanent_archive[:30]}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    desk_counts = {}
    plat_counts = {}
    for s in permanent_archive:
        desk_counts[s["desk"]] = desk_counts.get(s["desk"], 0) + 1
        if s["platform"]:
            plat_counts[s["platform"]] = plat_counts.get(s["platform"], 0) + 1
    print(f"Archive saved: total={len(permanent_archive)} desks={desk_counts} social_platforms={plat_counts}")


if __name__ == "__main__":
    main()
