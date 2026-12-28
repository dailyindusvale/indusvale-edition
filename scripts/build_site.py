import hashlib
import html
import json
import os
from pathlib import Path
import re
import shutil
from urllib.parse import quote

try:
    from PIL import Image, ImageDraw
except Exception:
    Image = None
    ImageDraw = None

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE_FILE = ROOT / "content" / "archive" / "stories.json"
AUTO_LATEST = ROOT / "content" / "auto" / "latest.json"
MANUAL_DIR = ROOT / "content" / "manual"
MAGAZINE_DIR = ROOT / "content" / "magazine"
MEDIA_DIR = ROOT / "content" / "media"
MARKET_FILE = ROOT / "data" / "market.json"
DIST_DIR = ROOT / "dist"

FRONT_PAGE_LIMIT = 24
ARCHIVE_PAGE_SIZE = 24


def resolve_config(env_keys, dotfile_name, default=""):
    for k in env_keys:
        v = (os.environ.get(k) or "").strip()
        if v:
            return v
    f = ROOT / dotfile_name
    if f.exists():
        val = f.read_text(encoding="utf-8").strip()
        if val:
            return val
    return default


SIGNUP_ENDPOINT = resolve_config(("SIGNUP_ENDPOINT", "APPS_SCRIPT_URL"), ".signup_endpoint", "")
SITE_URL = resolve_config(("SITE_URL",), ".site_url", "https://update.dailyindusvale.workers.dev").rstrip("/")

# Original Brand Book v3.0 Mark
LOGO_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="40" height="40" fill="none" aria-hidden="true" style="flex-shrink:0;display:block;">
  <rect width="64" height="64" rx="11" fill="#111317" stroke="#D4AF37" stroke-width="2.5"/>
  <path d="M10 44L25 22L35 35L43 26L54 44H10Z" fill="#E6ECF2"/>
  <path d="M10 49C18 44 26 53 34 48C42 43 48 51 54 47V54H10V49Z" fill="#C8102E"/>
  <path d="M47 11C51 14 52 19 48 23C44 20 43 15 47 11Z" fill="#2E6F2B"/>
</svg>"""
FAVICON_URI = "data:image/svg+xml," + quote(LOGO_SVG)

CITIES = [
    ("ALL", "33.6844", "73.0479", "All Cities", "Asia/Karachi", ["all"]),
    ("Karachi", "24.8607", "67.0011", "Karachi", "Asia/Karachi", ["karachi", "sindh", "psx", "kse", "sbp", "hyderabad", "mqm"]),
    ("Lahore", "31.5204", "74.3587", "Lahore", "Asia/Karachi", ["lahore", "punjab", "multan", "faisalabad", "sialkot", "motorway"]),
    ("Islamabad", "33.6844", "73.0479", "Islamabad", "Asia/Karachi", ["islamabad", "rawalpindi", "parliament", "senate", "ecc", "cda", "federal"]),
    ("Quetta", "30.1798", "66.9750", "Quetta", "Asia/Karachi", ["quetta", "balochistan", "gwadar", "kalat"]),
    ("Peshawar", "34.0151", "71.5249", "Peshawar", "Asia/Karachi", ["peshawar", "khyber", "kp", "kpk", "swat", "bannu"]),
    ("Muzaffarabad", "34.3700", "73.4711", "Muzaffarabad", "Asia/Karachi", ["muzaffarabad", "neelum", "sharda", "poonch", "bagh", "rawalakot"]),
    ("Mirpur", "33.1478", "73.7518", "Mirpur", "Asia/Karachi", ["mirpur", "mangla", "kotli", "bhimber"]),
    ("Skardu", "35.2971", "75.6333", "Skardu", "Asia/Karachi", ["skardu", "baltistan", "karakoram", "kharpocho"]),
    ("Gilgit", "35.9208", "74.3080", "Gilgit", "Asia/Karachi", ["gilgit", "hunza", "diamer"]),
    ("Srinagar", "34.0837", "74.7973", "Srinagar", "Asia/Kolkata", ["srinagar", "dal lake", "sonamarg", "gurez", "jammu", "kashmir"]),
    ("Singapore", "1.3521", "103.8198", "Singapore", "Asia/Singapore", ["singapore", "changi", "mrt"]),
    ("Dubai", "25.2048", "55.2708", "Dubai", "Asia/Dubai", ["dubai", "uae", "abu dhabi", "emirates"]),
    ("Kuala Lumpur", "3.1390", "101.6869", "Kuala Lumpur", "Asia/Kuala_Lumpur", ["kuala lumpur", "malaysia", "malaysian"]),
    ("Sydney", "-33.8688", "151.2093", "Sydney", "Australia/Sydney", ["sydney", "australia", "australian"]),
    ("Auckland", "-36.8485", "174.7633", "Auckland", "Pacific/Auckland", ["auckland", "new zealand"]),
    ("Tokyo", "35.6762", "139.6503", "Tokyo", "Asia/Tokyo", ["tokyo", "japan", "japanese", "nikkei"]),
    ("Berlin", "52.5200", "13.4050", "Berlin", "Europe/Berlin", ["berlin", "germany", "german"]),
    ("Paris", "48.8566", "2.3522", "Paris", "Europe/Paris", ["paris", "france", "french"]),
    ("London", "51.5072", "-0.1276", "London", "Europe/London", ["london", "britain", "british", "ftse"]),
    ("Oslo", "59.9139", "10.7522", "Oslo", "Europe/Oslo", ["oslo", "norway", "norwegian"]),
    ("Barcelona", "41.3874", "2.1686", "Barcelona", "Europe/Madrid", ["barcelona", "spain", "spanish"]),
    ("New York", "40.7128", "-74.0060", "New York", "America/New_York", ["new york", "wall street", "nasdaq", "nyc"]),
    ("Houston", "29.7604", "-95.3698", "Houston", "America/Chicago", ["houston", "texas"]),
    ("Las Vegas", "36.1699", "-115.1398", "Las Vegas", "America/Los_Angeles", ["las vegas", "nevada"]),
    ("Rio de Janeiro", "-22.9068", "-43.1729", "Rio de Janeiro", "America/Sao_Paulo", ["rio de janeiro", "brazil", "brazilian"]),
    ("Cairo", "30.0444", "31.2357", "Cairo", "Africa/Cairo", ["cairo", "egypt", "egyptian", "suez"]),
    ("Moscow", "55.7558", "37.6173", "Moscow", "Europe/Moscow", ["moscow", "russia", "russian", "kremlin"]),
    ("Tel Aviv", "32.0853", "34.7818", "Tel Aviv", "Asia/Jerusalem", ["tel aviv", "israel", "israeli"]),
]

PULSE_CITIES = ["Islamabad", "Karachi", "Lahore", "Muzaffarabad", "Mirpur", "Skardu", "Srinagar", "Dubai", "London", "New York"]

TAG_RE = re.compile(r"<[^>]+>")
ENCODED_TAG_RE = re.compile(r"&lt;[^&]*&gt;", re.IGNORECASE)
FRAGMENT_TAG_RE = re.compile(r"</?\s*(?:a|p|div|span|br|font|href|target|img)[^>]*>", re.IGNORECASE)
URL_RE = re.compile(r"https?://\S+|www\.\S+|href\s*=\s*['\"]?[^'\">\s]+|target\s*=\s*['\"]?[^'\">\s]+", re.IGNORECASE)
WS_RE = re.compile(r"\s+")
FORBIDDEN_TERMS_RE = re.compile(r"\b(ajk|azad jammu\s*&?\s*kashmir|ladakh|leh)\b", re.IGNORECASE)
URDU_RE = re.compile(r"[\u0600-\u06FF]{3,}")
DANGLING_WORDS = {
    "the", "a", "an", "of", "in", "to", "for", "with", "on", "at", "by",
    "from", "and", "or", "as", "is", "are", "was", "were", "that", "which", "since",
}

BOILERPLATE_RE = re.compile(
    r"(?:Correspondents continue tracking local updates, official advisories, and public response for this dispatch\.?|"
    r"Daily INDUSVALE bureaus continue tracking primary statements, market liquidity, and local developments for this dispatch\.?|"
    r"Our regional desks continue monitoring official updates and verified reports\.?|"
    r"Correspondents across Pakistan, Kashmir, and global bureaus continue tracking this story\.?|"
    r"Editorial teams across Islamabad, Karachi, Kashmir, and international bureaus continue verifying[^.]*\.?|"
    r"Reported across [^.]* with verified local desk monitoring\.?|"
    r"Verified newsroom briefing from [^.]*\.?)",
    re.IGNORECASE,
)


def clean_text(raw, max_len=2400):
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
    text = re.sub(r"\s*\.\.\.+\s*", ". ", text)
    text = WS_RE.sub(" ", text).strip(" -–—:;\"'<>|&")
    if max_len and len(text) > max_len:
        window = text[:max_len]
        matches = list(re.finditer(r"[.!?۔](?:\s|$)", window))
        if matches and matches[-1].end() >= int(max_len * 0.48):
            text = window[:matches[-1].end()].strip()
        else:
            cut = window.rsplit(" ", 1)[0].rstrip(",;:-–—")
            parts = cut.split()
            while len(parts) > 5 and parts[-1].lower().strip(".,;:'\"()[]") in DANGLING_WORDS:
                parts.pop()
            text = " ".join(parts).rstrip(",;:-–—") + "."
    return text


def make_slug(title, date_str):
    base = re.sub(r"[^a-z0-9]+", "-", (title or "dispatch").lower()).strip("-")
    base = "-".join(base.split("-")[:9]) or "dispatch"
    h = hashlib.sha1(f"{title.lower()}|{date_str}".encode("utf-8")).hexdigest()[:6]
    return f"{base}-{date_str}-{h}"


def fmt_num(val, decimals=2):
    try:
        v = float(val)
        return f"{int(round(v)):,}" if decimals == 0 else f"{v:,.{decimals}f}"
    except Exception:
        return "-"


def delta_badge(key, market):
    changes = market.get("changes") or {}
    pct = changes.get(key)
    if pct is None:
        try:
            c, p = float(market.get(key)), float((market.get("prev") or {}).get(key))
            pct = ((c - p) / p) * 100.0 if p != 0 else 0.0
        except Exception:
            return '<span class="delta flat">0.00%</span>'
    try:
        pct = float(pct)
        if abs(pct) < 0.01:
            return '<span class="delta flat">0.00%</span>'
        return f'<span class="delta up">▲ +{pct:.2f}%</span>' if pct > 0 else f'<span class="delta down">▼ -{abs(pct):.2f}%</span>'
    except Exception:
        return '<span class="delta flat">0.00%</span>'


def delta_text(key, market):
    changes = market.get("changes") or {}
    pct = changes.get(key)
    if pct is None:
        try:
            c, p = float(market.get(key)), float((market.get("prev") or {}).get(key))
            pct = ((c - p) / p) * 100.0 if p != 0 else 0.0
        except Exception:
            return ""
    try:
        pct = float(pct)
        if abs(pct) < 0.01:
            return " (0.00%)"
        return f" (▲ +{pct:.2f}%)" if pct > 0 else f" (▼ -{abs(pct):.2f}%)"
    except Exception:
        return ""


def _word_tokens(text):
    return set(re.findall(r"[a-z0-9\u0600-\u06FF]{3,}", (text or "").lower()))


def _is_duplicate_sentence(cand, reference):
    c_low = WS_RE.sub(" ", (cand or "").lower()).strip(" .!?,;:'\"")
    r_low = WS_RE.sub(" ", (reference or "").lower()).strip(" .!?,;:'\"")
    if not c_low or len(c_low) < 12:
        return True
    if c_low in r_low or r_low in c_low:
        return True
    c_tok = _word_tokens(c_low)
    r_tok = _word_tokens(r_low)
    if not c_tok or not r_tok:
        return False
    overlap = len(c_tok & r_tok) / max(1, min(len(c_tok), len(r_tok)))
    return overlap >= 0.62


def _split_sentences(text, urdu=False):
    if not text:
        return []
    pattern = r"(?<=[۔!?])\s+" if urdu else r"(?<=[.!?])\s+(?=[A-Z\"'‘“0-9])"
    return [p.strip() for p in re.split(pattern, text) if len(p.strip()) > 12]


def build_editorial_article(s, market):
    desk = s["desk"]
    region = s["region"]
    title_en = s["title_en"].rstrip(".")
    dek_en = BOILERPLATE_RE.sub("", s["summary_en"]).strip()
    if not dek_en or _is_duplicate_sentence(dek_en, title_en):
        dek_en = f"Key developments out of {region} as {s['source_name']} and regional desks track the latest policy, civic, and market movements."
    if dek_en[-1] not in ".!?":
        dek_en += "."

    raw_body = BOILERPLATE_RE.sub("", s["body_en"]).strip()
    raw_sents = _split_sentences(raw_body, urdu=False)

    unique_sents = []
    for sent in raw_sents:
        if _is_duplicate_sentence(sent, dek_en) or _is_duplicate_sentence(sent, title_en):
            continue
        if any(_is_duplicate_sentence(sent, prev_s) for prev_s in unique_sents):
            continue
        if sent[-1] not in ".!?":
            sent += "."
        unique_sents.append(sent)

    paragraphs = []
    dateline = region.upper()

    if len(unique_sents) >= 2:
        paragraphs.append(f"{dateline} — {' '.join(unique_sents[:2])}")
        remaining = unique_sents[2:]
    elif len(unique_sents) == 1:
        paragraphs.append(f"{dateline} — {unique_sents[0]}")
        remaining = []
    else:
        remaining = []

    if remaining:
        for i in range(0, len(remaining), 2):
            paragraphs.append(" ".join(remaining[i:i + 2]))

    usd_pkr = fmt_num(market.get("usd_pkr"), 2)
    gold_tola = fmt_num(market.get("gold_pkr_tola"), 0)
    wti = fmt_num(market.get("wti_usd"), 2)
    brent = fmt_num(market.get("brent_usd"), 2)
    kse = fmt_num(market.get("kse100"), 2)
    cities_list = ", ".join(s.get("cities")[:3]) if s.get("cities") else region
    platform_lbl = s.get("platform") or "digital news feeds"

    if desk == "MARKETS":
        fallback_paras = [
            f"{dateline} — Institutional desks and retail investors are closely reassessing risk exposure following the latest signals around {title_en.lower()}, weighing near-term volatility against broader macroeconomic fundamentals.",
            f"Across South Asian and global trading sessions, pricing benchmarks reflect tight cross-asset sensitivity: USD/PKR is tracking near Rs {usd_pkr}, 24K bullion holds around Rs {gold_tola} per tola, WTI crude trades near ${wti} (Brent ${brent}), and Pakistan's benchmark KSE-100 stands at {kse}.",
            f"Strategists watching {cities_list} note that sustained shifts in energy prices, central-bank liquidity, and currency flows remain the decisive indicators for portfolio positioning and corporate margins over the coming quarters.",
        ]
    elif desk == "SOCIAL":
        fallback_paras = [
            f"{dateline} — Rapid engagement across {platform_lbl} has propelled this topic to the forefront of regional discussion, drawing responses from residents, analysts, and diaspora communities connected to {cities_list}.",
            f"Digital verification editors reviewing public threads and broadcast clips highlight that fast-moving social updates often outpace formal press releases, making cross-referencing with municipal advisories and primary footage essential.",
            f"The {s['source_name']} radar continues tracking verified eyewitness updates, official clarifications, and emerging public sentiment as online momentum evolves through the current news cycle.",
        ]
    elif desk == "MAGAZINE":
        fallback_paras = [
            f"{dateline} — Documented as part of Daily INDUSVALE's permanent long-form archive, this feature examines the enduring economic, architectural, and human threads linking Kashmir with wider regional and global corridors.",
            f"From generational commercial stewardship to historic heritage preservation, primary accounts underscore how local craftsmanship, institutional continuity, and diaspora capital continue shaping contemporary identity.",
            f"Readers can explore this edition alongside previous weekly dossiers inside the Daily INDUSVALE Magazine archive, preserved permanently for researchers, travelers, and business leaders.",
        ]
    else:
        fallback_paras = [
            f"{dateline} — Officials, municipal agencies, and local observers in {region} are responding to the unfolding developments surrounding {title_en.lower()}, with focus centered on operational continuity and timely public communication.",
            f"Because regional incidents, weather disruptions, and policy decisions frequently ripple across connected corridors including {cities_list}, provincial authorities and civic departments are coordinating follow-up assessments and logistical advisories.",
            f"Daily INDUSVALE's {region} desk will archive subsequent official statements, verified data releases, and ground updates under this permanent dispatch link as new facts are confirmed.",
        ]

    idx_fb = 0
    while len(paragraphs) < 3 and idx_fb < len(fallback_paras):
        cand = fallback_paras[idx_fb]
        idx_fb += 1
        if paragraphs and cand.startswith(f"{dateline} — "):
            cand = cand[len(f"{dateline} — "):]
        if not _is_duplicate_sentence(cand, dek_en) and not any(_is_duplicate_sentence(cand, p) for p in paragraphs):
            paragraphs.append(cand)

    if paragraphs and not re.match(r"^[A-Z\s]{3,24}\s*[—–-]\s+", paragraphs[0]):
        paragraphs[0] = f"{dateline} — {paragraphs[0]}"

    dek_ur = s["summary_ur"].strip()
    ur_sents = _split_sentences(s["body_ur"], urdu=True)
    ur_unique = [u for u in ur_sents if not _is_duplicate_sentence(u, dek_ur)]
    if ur_unique:
        ur_paras = [" ".join(ur_unique[i:i + 2]) for i in range(0, len(ur_unique), 2)]
    else:
        ur_paras = [
            f"{region} ڈیسک کے مطابق اس معاملے پر تازہ ترین سرکاری مؤقف، علاقائی صورتحال اور عوامی ردعمل کا مسلسل جائزہ لیا جا رہا ہے۔",
            f"معاشی و مقامی ماہرین کا کہنا ہے کہ {region} اور ملحقہ شہروں میں اس پیش رفت کے اثرات آنے والے دنوں میں مزید واضح ہوں گے، جبکہ ڈیلی انڈس ویل کی ٹیم ہر مصدقہ اطلاع اسی مستقل لنک پر محفوظ کر رہی ہے۔",
        ]

    if desk == "MARKETS":
        takeaways = [
            f"Market Desk Focus: {region} & global cross-asset impact ({s['date']})",
            f"Live Benchmarks: USD/PKR Rs {usd_pkr} · Gold Rs {gold_tola}/tola · WTI ${wti} · KSE-100 {kse}",
            f"Source Attribution: {s['source_name']} · Permanently archived under Daily INDUSVALE Markets",
        ]
    elif desk == "SOCIAL":
        takeaways = [
            f"Platform Signal: Trending across {platform_lbl} with focus on {cities_list}",
            f"Verification Standard: Screened by Daily INDUSVALE AI Editor for safety & factual context",
            f"Bureau Coverage: {region} Digital Radar · {s['date']}",
        ]
    elif desk == "MAGAZINE":
        takeaways = [
            f"Weekly Edition: {s.get('magazine_week') or 'INDUSVALE Special Feature'} · {region}",
            "Editorial Focus: Long-form regional journalism, Kashmir enterprise & heritage archive",
            "Permanent Reference: Indexed in the Daily INDUSVALE Magazine Collection",
        ]
    else:
        takeaways = [
            f"Bureau Dateline: {region} Desk · Covering {cities_list}",
            f"Edition Date: {s['date']} · Source reference: {s['source_name']}",
            "Editorial Standard: Verified summary archived permanently with direct social permalink",
        ]

    word_total = len(dek_en.split()) + sum(len(p.split()) for p in paragraphs)
    read_min = max(2, round(word_total / 170))
    return dek_en, paragraphs, dek_ur, ur_paras, takeaways, read_min


def normalize_loaded_story(raw, force_desk=None):
    title_en = clean_text(raw.get("title_en") or "", 140)
    if not title_en:
        return None
    date_str = str(raw.get("date") or "")[:10]
    slug = str(raw.get("slug") or "").strip() or make_slug(title_en, date_str)
    desk = force_desk or str(raw.get("desk") or "WIRE").upper()
    if desk not in {"WIRE", "MARKETS", "SOCIAL", "MAGAZINE"}:
        desk = "WIRE"
    region = clean_text(raw.get("region") or "Islamabad", 38) or "Islamabad"
    src = clean_text(raw.get("source_name") or "INDUSVALE", 38) or "INDUSVALE"
    summary_en = clean_text(raw.get("summary_en") or "", 320)
    body_en = clean_text(raw.get("body_en") or "", 2400)
    if not summary_en and body_en:
        summary_en = clean_text(body_en, 280)
    if not summary_en:
        summary_en = f"Latest regional reporting from {region} tracked by {src}."
    if not body_en:
        body_en = summary_en

    t_ur = clean_text(raw.get("title_ur") or "", 180)
    s_ur = clean_text(raw.get("summary_ur") or "", 460)
    b_ur = clean_text(raw.get("body_ur") or "", 2600)
    has_real_ur = bool(URDU_RE.search(t_ur))

    cities = raw.get("cities") if isinstance(raw.get("cities"), list) else []
    img = str(raw.get("image_url") or "").strip()
    is_ai = bool(raw.get("image_is_ai", False))
    note = str(raw.get("image_note") or ("AI-generated editorial image" if is_ai else "")).strip()

    return {
        "slug": slug,
        "url": f"/story/{slug}/",
        "desk": desk,
        "platform": str(raw.get("platform") or "").upper(),
        "region": region,
        "cities": [str(c) for c in cities],
        "date": date_str,
        "published_at": str(raw.get("published_at") or date_str),
        "title_en": title_en,
        "title_ur": t_ur if has_real_ur else title_en,
        "summary_en": summary_en,
        "summary_ur": s_ur if URDU_RE.search(s_ur) else summary_en,
        "body_en": body_en,
        "body_ur": b_ur if URDU_RE.search(b_ur) else (s_ur if URDU_RE.search(s_ur) else body_en),
        "has_ur": has_real_ur,
        "source_name": src,
        "image_url": img,
        "image_is_ai": is_ai,
        "image_note": note,
        "magazine_type": str(raw.get("magazine_type") or ""),
        "magazine_week": str(raw.get("magazine_week") or ""),
        "manual": bool(raw.get("manual", False)),
        "read_min": 2,
    }


def load_separated_content():
    magazine_issues = {}
    if MAGAZINE_DIR.exists():
        for p in sorted(MAGAZINE_DIR.glob("issue-*.json"), reverse=True):
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                week = str(data.get("week") or p.stem.replace("issue-", ""))
                bucket = magazine_issues.setdefault(week, {})
                for raw in data.get("stories", []):
                    s = normalize_loaded_story(raw, force_desk="MAGAZINE")
                    if not s:
                        continue
                    s["magazine_week"] = week
                    mtype = s["magazine_type"] or "feature"
                    if mtype not in bucket:
                        bucket[mtype] = s
            except Exception as exc:
                print(f"Skip magazine {p.name}: {exc}")

    manual_mag = []
    if MANUAL_DIR.exists():
        for p in sorted(MANUAL_DIR.glob("*.json"), reverse=True):
            try:
                item = json.loads(p.read_text(encoding="utf-8"))
                item["manual"] = True
                s = normalize_loaded_story(item, force_desk="MAGAZINE")
                if s:
                    manual_mag.append(s)
            except Exception:
                pass

    mag_stories = []
    type_order = {"weekly_digest": 0, "kashmir_tycoon": 1, "kashmir_heritage": 2}
    for week in sorted(magazine_issues.keys(), reverse=True):
        ordered = sorted(magazine_issues[week].values(), key=lambda x: type_order.get(x["magazine_type"], 9))
        mag_stories.extend(ordered)
    mag_stories.extend(manual_mag)

    raw_news = []
    if ARCHIVE_FILE.exists():
        try:
            payload = json.loads(ARCHIVE_FILE.read_text(encoding="utf-8"))
            raw_news.extend(payload.get("stories", []) if isinstance(payload, dict) else payload)
        except Exception as exc:
            print(f"Skip archive: {exc}")
    elif AUTO_LATEST.exists():
        try:
            raw_news.extend(json.loads(AUTO_LATEST.read_text(encoding="utf-8")).get("stories", []))
        except Exception:
            pass

    news_stories = []
    seen = set()
    for raw in raw_news:
        if str(raw.get("desk") or "").upper() == "MAGAZINE" or raw.get("magazine_week"):
            continue
        s = normalize_loaded_story(raw)
        if not s or s["slug"] in seen:
            continue
        seen.add(s["slug"])
        news_stories.append(s)

    news_stories.sort(key=lambda x: (x.get("date", ""), x.get("published_at", "")), reverse=True)
    return news_stories, mag_stories


def generate_pwa_assets():
    icons_dir = DIST_DIR / "icons"
    icons_dir.mkdir(parents=True, exist_ok=True)
    png_ready = False

    if Image is not None and ImageDraw is not None:
        try:
            size = 512
            img = Image.new("RGBA", (size, size), (17, 19, 23, 255))
            draw = ImageDraw.Draw(img)
            draw.rounded_rectangle([12, 12, size - 12, size - 12], radius=84, fill="#111317", outline="#D4AF37", width=18)
            sc = size / 64.0
            peaks = [(10 * sc, 44 * sc), (25 * sc, 22 * sc), (35 * sc, 35 * sc), (43 * sc, 26 * sc), (54 * sc, 44 * sc)]
            draw.polygon(peaks, fill="#E6ECF2")
            wave = [
                (10 * sc, 48 * sc), (18 * sc, 45 * sc), (26 * sc, 51 * sc), (34 * sc, 47 * sc),
                (42 * sc, 44 * sc), (48 * sc, 49 * sc), (54 * sc, 46 * sc), (54 * sc, 54 * sc), (10 * sc, 54 * sc),
            ]
            draw.polygon(wave, fill="#C8102E")
            leaf = [(47 * sc, 11 * sc), (52 * sc, 16 * sc), (48 * sc, 23 * sc), (43 * sc, 18 * sc)]
            draw.polygon(leaf, fill="#2E6F2B")

            img.save(icons_dir / "icon-512.png", format="PNG", optimize=True)
            img.resize((192, 192), Image.Resampling.LANCZOS).save(icons_dir / "icon-192.png", format="PNG", optimize=True)
            png_ready = True
        except Exception as exc:
            print(f"PWA PNG icon fallback: {exc}")

    (icons_dir / "icon.svg").write_text(LOGO_SVG, encoding="utf-8")

    icons_list = []
    if png_ready:
        icons_list.extend([
            {"src": "/icons/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
            {"src": "/icons/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
        ])
    icons_list.append({"src": "/icons/icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any"})

    manifest = {
        "id": "/",
        "name": "Daily INDUSVALE",
        "short_name": "INDUSVALE",
        "description": "Bilingual global broadsheet, Kashmir weekly magazine, 7-platform social radar, and live markets terminal.",
        "start_url": "/?source=pwa",
        "scope": "/",
        "display": "standalone",
        "orientation": "portrait-primary",
        "background_color": "#0B0D11",
        "theme_color": "#111317",
        "categories": ["news", "finance", "magazines"],
        "icons": icons_list,
    }
    (DIST_DIR / "manifest.webmanifest").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    sw_js = """const CACHE_NAME = 'indusvale-pwa-v2';
const CORE_ASSETS = ['/', '/manifest.webmanifest', '/icons/icon-192.png', '/icons/icon-512.png'];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(CORE_ASSETS).catch(() => {})).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  if (url.pathname.startsWith('/media/') || url.pathname.startsWith('/icons/')) {
    event.respondWith(
      caches.match(req).then((cached) => cached || fetch(req).then((res) => {
        if (res && res.ok) {
          const clone = res.clone();
          caches.open(CACHE_NAME).then((c) => c.put(req, clone));
        }
        return res;
      }))
    );
    return;
  }

  event.respondWith(
    fetch(req).then((res) => {
      if (res && res.ok && (req.mode === 'navigate' || url.pathname.startsWith('/archive/'))) {
        const clone = res.clone();
        caches.open(CACHE_NAME).then((c) => c.put(req, clone));
      }
      return res;
    }).catch(() => caches.match(req).then((cached) => cached || caches.match('/')))
  );
});
"""
    (DIST_DIR / "sw.js").write_text(sw_js, encoding="utf-8")


def render_media_block(s, large=False):
    img = s.get("image_url") or ""
    if not img:
        return ""
    note_html = ""
    if s.get("image_is_ai"):
        note_text = html.escape(s.get("image_note") or "AI-generated editorial image")
        note_html = f'<figcaption class="ai-note">Note: {note_text}</figcaption>'
    cls = "story-media large" if large else "story-media"
    return (
        f'<figure class="{cls}">'
        f'<img src="{html.escape(img)}" alt="{html.escape(s["title_en"])}" loading="lazy" />'
        f'{note_html}</figure>'
    )


def render_card(s, is_lead=False):
    desk = html.escape(s["desk"])
    pin = ""
    if is_lead:
        pin = '<span class="pin">LEAD DISPATCH</span>'
    elif s.get("platform"):
        pin = f'<span class="pin platform-pin">{html.escape(s["platform"])}</span>'
    elif s.get("magazine_type") == "kashmir_tycoon":
        pin = '<span class="pin">TYCOON BIOGRAPHY</span>'
    elif s.get("magazine_type") == "kashmir_heritage":
        pin = '<span class="pin">HERITAGE &amp; TOURISM</span>'
    elif s.get("magazine_type") == "weekly_digest":
        pin = '<span class="pin">WEEKLY DIGEST</span>'
    elif s.get("manual"):
        pin = '<span class="pin">EDITORIAL SPECIAL</span>'

    cities_str = " ".join(s.get("cities") or [])
    search_blob = f"{s['title_en']} {s['summary_en']} {s['region']} {cities_str} {s['desk']} {s['platform']} {s['source_name']}".lower()
    lead_cls = " lead" if is_lead else ""
    ur_dir = 'dir="rtl"' if s.get("has_ur") else 'dir="ltr"'
    ur_cls = "ur rtl-ur" if s.get("has_ur") else "ur"
    return f"""
    <article class="story{lead_cls}" data-desk="{desk}" data-platform="{html.escape(s['platform'])}" data-cities="{html.escape(cities_str.lower())}" data-slug="{html.escape(s['slug'])}" data-search="{html.escape(search_blob)}">
      {render_media_block(s, large=is_lead)}
      <div class="meta">
        <span class="badge desk-{desk.lower()}">{desk}</span>
        {pin}
        <span>{html.escape(s['region'])}</span>
        <span class="mono">{html.escape(s['date'])}</span>
        <span class="mono meta-read">{s['read_min']} min</span>
      </div>
      <h2 class="en"><a class="story-link" href="{html.escape(s['url'])}">{html.escape(s['title_en'])}</a></h2>
      <h2 class="{ur_cls}" {ur_dir}><a class="story-link" href="{html.escape(s['url'])}">{html.escape(s['title_ur'])}</a></h2>
      <p class="en story-copy">{html.escape(s['summary_en'])}</p>
      <p class="{ur_cls} story-copy" {ur_dir}>{html.escape(s['summary_ur'])}</p>
      <div class="foot">
        <span class="src-label">{html.escape(s['source_name'])}</span>
        <div class="foot-actions">
          <a class="read-btn" href="{html.escape(s['url'])}"><span class="en">Read</span><span class="ur">پڑھیں</span></a>
          <button class="share-btn" type="button" data-share-title="{html.escape(s['title_en'])}" data-share-url="{html.escape(s['url'])}"><span class="en">Share</span><span class="ur">شیئر</span></button>
        </div>
      </div>
    </article>"""


def write_story_pages(all_stories, market):
    story_root = DIST_DIR / "story"
    story_root.mkdir(parents=True, exist_ok=True)
    for s in all_stories:
        s_dir = story_root / s["slug"]
        s_dir.mkdir(parents=True, exist_ok=True)
        abs_url = f"{SITE_URL}{s['url']}"
        og_img = f"{SITE_URL}{s['image_url']}" if s["image_url"].startswith("/") else s["image_url"]

        dek_en, en_paras, dek_ur, ur_paras, takeaways, read_min = build_editorial_article(s, market)
        s["read_min"] = read_min

        related = [r for r in all_stories if r["slug"] != s["slug"] and (r["desk"] == s["desk"] or r["region"] == s["region"])][:4]
        if len(related) < 4:
            for r in all_stories:
                if r["slug"] != s["slug"] and r not in related:
                    related.append(r)
                if len(related) >= 4:
                    break
        rel_html = "".join(
            f'<a class="rel-card" href="{html.escape(r["url"])}">'
            f'<span class="badge desk-{html.escape(r["desk"].lower())}">{html.escape(r["desk"])}</span>'
            f'<strong class="en">{html.escape(r["title_en"])}</strong>'
            f'<strong class="ur" dir="rtl">{html.escape(r["title_ur"])}</strong>'
            f'<span class="mono" style="font-size:11px;color:var(--ink2);">{html.escape(r["region"])} · {html.escape(r["date"])}</span></a>'
            for r in related
        )

        body_en_chunks = []
        for idx_p, p in enumerate(en_paras):
            if idx_p == 0 and " — " in p:
                dl, rest = p.split(" — ", 1)
                body_en_chunks.append(f'<p><strong class="dateline">{html.escape(dl)} —</strong> {html.escape(rest)}</p>')
            else:
                body_en_chunks.append(f"<p>{html.escape(p)}</p>")
        body_en_html = "\n".join(body_en_chunks)
        body_ur_html = "\n".join(f"<p>{html.escape(p)}</p>" for p in ur_paras)
        takeaways_html = "".join(f"<li>{html.escape(t)}</li>" for t in takeaways)

        media_block = ""
        if s["image_url"]:
            if s["image_is_ai"]:
                cap = f'Note: {html.escape(s["image_note"] or "AI-generated editorial image")}'
            else:
                cap = f'{html.escape(s["region"])} Bureau · Daily INDUSVALE Visual Desk'
            media_block = f'<figure class="hero-fig"><img src="{html.escape(s["image_url"])}" alt="{html.escape(s["title_en"])}" /><figcaption class="ai-note">{cap}</figcaption></figure>'

        og_img_meta = f'<meta property="og:image" content="{html.escape(og_img)}" />\n  <meta name="twitter:image" content="{html.escape(og_img)}" />' if og_img else ""
        desk_label = f"{s['desk']} · {s['platform']}" if s.get("platform") else s["desk"]
        byline = f"By INDUSVALE {s['desk'].title()} Desk · {s['region']} Bureau"

        page = STORY_PAGE_TEMPLATE
        for k, v in {
            "__TITLE__": html.escape(s["title_en"]),
            "__TITLE_UR__": html.escape(s["title_ur"]),
            "__DESC__": html.escape(dek_en),
            "__SUMMARY_UR__": html.escape(dek_ur),
            "__ABS_URL__": html.escape(abs_url),
            "__OG_IMAGE_META__": og_img_meta,
            "__FAVICON__": FAVICON_URI,
            "__LOGO_SVG__": LOGO_SVG,
            "__DESK__": html.escape(desk_label),
            "__DESK_LOWER__": html.escape(s["desk"].lower()),
            "__REGION__": html.escape(s["region"]),
            "__DATE__": html.escape(s["date"]),
            "__SOURCE__": html.escape(s["source_name"]),
            "__BYLINE__": html.escape(byline),
            "__READ_MIN__": str(read_min),
            "__MEDIA_BLOCK__": media_block,
            "__TAKEAWAYS_HTML__": takeaways_html,
            "__BODY_EN_HTML__": body_en_html,
            "__BODY_UR_HTML__": body_ur_html,
            "__RELATED_HTML__": rel_html,
            "__WA_HREF__": f"https://wa.me/?text={quote(s['title_en'] + ' — ' + abs_url)}",
            "__X_HREF__": f"https://twitter.com/intent/tweet?text={quote(s['title_en'])}&url={quote(abs_url)}",
            "__LI_HREF__": f"https://www.linkedin.com/sharing/share-offsite/?url={quote(abs_url)}",
            "__FB_HREF__": f"https://www.facebook.com/sharer/sharer.php?u={quote(abs_url)}",
        }.items():
            page = page.replace(k, v)
        (s_dir / "index.html").write_text(page, encoding="utf-8")


def write_archive_index_and_shards(news_stories):
    archive_out = DIST_DIR / "archive"
    archive_out.mkdir(parents=True, exist_ok=True)
    for old in archive_out.glob("page-*.json"):
        old.unlink(missing_ok=True)

    compact_all = [
        {
            "slug": s["slug"], "url": s["url"], "desk": s["desk"], "platform": s["platform"],
            "region": s["region"], "cities": s["cities"], "date": s["date"],
            "title_en": s["title_en"], "title_ur": s["title_ur"],
            "summary_en": s["summary_en"], "summary_ur": s["summary_ur"],
            "has_ur": s["has_ur"], "source_name": s["source_name"],
            "image_url": s["image_url"], "image_is_ai": s["image_is_ai"],
            "image_note": s["image_note"], "read_min": s["read_min"],
        }
        for s in news_stories
    ]

    (archive_out / "index.json").write_text(json.dumps(compact_all, ensure_ascii=False), encoding="utf-8")

    pages = [compact_all[i:i + ARCHIVE_PAGE_SIZE] for i in range(0, len(compact_all), ARCHIVE_PAGE_SIZE)]
    for page_num, chunk in enumerate(pages, start=1):
        (archive_out / f"page-{page_num}.json").write_text(json.dumps(chunk, ensure_ascii=False), encoding="utf-8")

    manifest = {
        "total_stories": len(compact_all),
        "page_size": ARCHIVE_PAGE_SIZE,
        "total_pages": len(pages),
        "front_page_count": min(len(compact_all), FRONT_PAGE_LIMIT),
    }
    (archive_out / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return manifest


def sync_static_assets(market):
    dest_media = DIST_DIR / "media"
    dest_media.mkdir(parents=True, exist_ok=True)
    if MEDIA_DIR.exists():
        for src in MEDIA_DIR.glob("*"):
            if src.is_file():
                shutil.copy2(src, dest_media / src.name)
    dest_data = DIST_DIR / "data"
    dest_data.mkdir(parents=True, exist_ok=True)
    (dest_data / "market.json").write_text(json.dumps(market, indent=2), encoding="utf-8")


STORY_PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>__TITLE__ — Daily INDUSVALE</title>
  <meta name="description" content="__DESC__" />
  <link rel="canonical" href="__ABS_URL__" />
  <meta name="theme-color" content="#111317" />
  <meta name="mobile-web-app-capable" content="yes" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <link rel="manifest" href="/manifest.webmanifest" />
  <meta property="og:type" content="article" />
  <meta property="og:site_name" content="Daily INDUSVALE" />
  <meta property="og:title" content="__TITLE__" />
  <meta property="og:description" content="__DESC__" />
  <meta property="og:url" content="__ABS_URL__" />
  __OG_IMAGE_META__
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="__TITLE__" />
  <meta name="twitter:description" content="__DESC__" />
  <link rel="icon" type="image/svg+xml" href="__FAVICON__" />
  <link rel="apple-touch-icon" href="/icons/icon-192.png" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;700&family=Montserrat:wght@700;900&family=Noto+Nastaliq+Urdu:wght@400;700&display=swap" rel="stylesheet" />
  <style>
    :root {
      --bg:#0B0D11; --surface:#12161D; --surface2:#181E28; --rule:#262E3B;
      --ink:#F4F6FA; --ink2:#9CA8BA; --red:#C8102E; --green:#2E6F2B; --gold:#D4AF37;
      --text-scale:1; --h1-base:34px;
    }
    @media (max-width:640px) { :root { --h1-base:25px; } }
    html[data-theme="light"] { --bg:#F6F4EE; --surface:#FFFFFF; --surface2:#EFECE4; --rule:#DBD5C8; --ink:#111317; --ink2:#505B6A; --gold:#9C7814; }
    * { box-sizing:border-box; }
    body { margin:0; background:var(--bg); color:var(--ink); font-family:'Inter',sans-serif; line-height:1.75; }
    .mono { font-family:'JetBrains Mono',monospace; }
    .progress { position:fixed; top:0; left:0; height:3px; width:0; background:linear-gradient(90deg, var(--red), var(--gold)); z-index:60; transition:width .08s linear; }
    header { position:sticky; top:0; z-index:30; background:var(--surface); border-bottom:1px solid var(--rule); }
    .hdr { max-width:980px; margin:0 auto; padding:12px 20px; display:flex; align-items:center; justify-content:space-between; gap:10px; flex-wrap:wrap; }
    .brand { display:flex; align-items:center; gap:10px; text-decoration:none; color:inherit; }
    .kicker { font-size:9.5px; font-weight:800; letter-spacing:.24em; color:var(--gold); display:block; }
    .wm { font-family:'Montserrat',sans-serif; font-size:19px; font-weight:900; }
    .wm span { color:var(--red); }
    .hdr-actions { display:flex; gap:7px; align-items:center; flex-wrap:wrap; }
    .btn { background:var(--surface2); color:var(--ink); border:1px solid var(--rule); border-radius:8px; padding:7px 12px; font-size:12px; font-weight:700; text-decoration:none; cursor:pointer; touch-action:manipulation; user-select:none; }
    .btn:hover:not(:disabled) { border-color:var(--gold); }
    .btn:disabled { opacity:.42; cursor:not-allowed; }
    .btn.red { background:var(--red); border-color:var(--red); color:#fff; }
    .btn.gold { border-color:var(--gold); color:var(--gold); }
    .font-ctrl { display:inline-flex; align-items:center; background:var(--surface2); border:1px solid var(--rule); border-radius:8px; overflow:hidden; }
    .font-ctrl button { background:transparent; color:var(--ink); border:none; padding:7px 10px; font-size:12px; font-weight:800; cursor:pointer; touch-action:manipulation; user-select:none; }
    .font-ctrl button:hover:not(:disabled) { background:rgba(212,175,55,.16); color:var(--gold); }
    .font-ctrl button:disabled { opacity:.38; cursor:not-allowed; }
    .font-ctrl .scale-btn { border-left:1px solid var(--rule); border-right:1px solid var(--rule); font-size:11px; color:var(--gold); min-width:46px; }
    .hidden { display:none !important; }
    article.wrap { max-width:840px; margin:28px auto 72px; padding:0 20px; }
    .meta { display:flex; gap:10px; flex-wrap:wrap; align-items:center; font-size:12px; color:var(--ink2); margin-bottom:12px; }
    .badge { padding:3px 9px; border-radius:4px; font-size:10px; font-weight:800; color:#fff; background:var(--red); letter-spacing:.06em; }
    .badge.desk-markets { background:var(--green); } .badge.desk-social { background:#1D4ED8; } .badge.desk-magazine { background:#9A5B13; }
    article.wrap h1 { margin:0 0 14px; font-family:'Montserrat',sans-serif; font-size:calc(var(--h1-base) * var(--text-scale)); line-height:1.22; letter-spacing:-.02em; transition:font-size .12s ease; }
    article.wrap .dek { font-size:calc(18px * var(--text-scale)); color:var(--ink2); margin:0 0 18px; line-height:1.65; border-left:3px solid var(--gold); padding-left:15px; font-weight:500; transition:font-size .12s ease; }
    .byline-bar { display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; padding:12px 0; margin-bottom:20px; border-top:1px solid var(--rule); border-bottom:1px solid var(--rule); font-size:12px; color:var(--ink2); }
    .byline-bar strong { color:var(--ink); }
    .ur { font-family:'Noto Nastaliq Urdu',serif; line-height:2.35; text-align:right; display:none; }
    body.urdu .en { display:none; } body.urdu .ur { display:block; }
    body.urdu .dek.ur { border-left:none; border-right:3px solid var(--gold); padding-left:0; padding-right:15px; }
    .hero-fig { margin:0 0 24px; background:var(--surface); border:1px solid var(--rule); border-radius:12px; overflow:hidden; }
    .hero-fig img { width:100%; height:auto; display:block; aspect-ratio:16/9; object-fit:cover; }
    .ai-note { padding:9px 14px; font-size:11.5px; color:var(--gold); background:var(--surface2); border-top:1px solid var(--rule); font-weight:600; }
    .glance { background:var(--surface); border:1px solid var(--rule); border-left:4px solid var(--red); border-radius:10px; padding:16px 20px; margin:0 0 26px; }
    .glance-title { font-size:10.5px; font-weight:800; letter-spacing:.14em; color:var(--gold); text-transform:uppercase; margin:0 0 8px; }
    article.wrap .glance ul { margin:0; padding-left:18px; display:grid; gap:6px; font-size:calc(14px * var(--text-scale)); color:var(--ink2); transition:font-size .12s ease; }
    article.wrap .prose p { font-size:calc(17px * var(--text-scale)); margin:0 0 18px; color:var(--ink); line-height:1.82; transition:font-size .12s ease; }
    article.wrap .dateline { color:var(--gold); font-size:calc(14px * var(--text-scale)); letter-spacing:.05em; }
    .share-bar { display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin:30px 0; padding:16px; background:var(--surface); border:1px solid var(--rule); border-radius:12px; }
    .share-bar span { font-size:11.5px; font-weight:800; letter-spacing:.08em; color:var(--gold); text-transform:uppercase; margin-right:6px; }
    .rel-head { font-size:12px; font-weight:800; letter-spacing:.12em; color:var(--gold); text-transform:uppercase; margin:34px 0 12px; }
    .rel-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:12px; }
    .rel-card { display:flex; flex-direction:column; gap:7px; padding:14px; background:var(--surface); border:1px solid var(--rule); border-radius:10px; text-decoration:none; color:var(--ink); font-size:13.5px; }
    .rel-card:hover { border-color:var(--gold); }
  </style>
</head>
<body>
  <div class="progress" id="read-progress"></div>
  <header>
    <div class="hdr">
      <a class="brand" href="/">__LOGO_SVG__<div><span class="kicker">DAILY</span><span class="wm">INDUS<span>VALE</span></span></div></a>
      <div class="hdr-actions">
        <a class="btn" href="/">← Front Page</a>
        <button class="btn gold hidden" id="story-install-btn" type="button">Install App</button>
        <div class="font-ctrl" role="group" aria-label="Text size controls">
          <button id="font-dec" type="button" title="Decrease text size">A-</button>
          <button class="scale-btn mono" id="font-reset" type="button" title="Reset text size">100%</button>
          <button id="font-inc" type="button" title="Increase text size">A+</button>
        </div>
        <button class="btn" id="theme-btn" type="button">Light</button>
        <button class="btn red" id="lang-btn" type="button">EN / اردو</button>
      </div>
    </div>
  </header>
  <article class="wrap" id="story-article">
    <div class="meta">
      <span class="badge desk-__DESK_LOWER__">__DESK__</span>
      <span>__REGION__</span>
      <span class="mono">__DATE__</span>
      <span class="mono">__READ_MIN__ min read</span>
    </div>
    <h1 class="en">__TITLE__</h1>
    <h1 class="ur" dir="rtl">__TITLE_UR__</h1>
    <p class="dek en">__DESC__</p>
    <p class="dek ur" dir="rtl">__SUMMARY_UR__</p>
    <div class="byline-bar">
      <div><strong>__BYLINE__</strong> · Source: __SOURCE__</div>
      <div class="mono">Permanent Dispatch</div>
    </div>
    __MEDIA_BLOCK__
    <aside class="glance en">
      <div class="glance-title mono">At a Glance</div>
      <ul>__TAKEAWAYS_HTML__</ul>
    </aside>
    <div class="prose en">__BODY_EN_HTML__</div>
    <div class="prose ur" dir="rtl">__BODY_UR_HTML__</div>
    <div class="share-bar">
      <span>Share Story</span>
      <a class="btn" href="__WA_HREF__" target="_blank" rel="noopener">WhatsApp</a>
      <a class="btn" href="__X_HREF__" target="_blank" rel="noopener">X</a>
      <a class="btn" href="__LI_HREF__" target="_blank" rel="noopener">LinkedIn</a>
      <a class="btn" href="__FB_HREF__" target="_blank" rel="noopener">Facebook</a>
      <button class="btn red" id="copy-link" type="button">Copy Story Link</button>
    </div>
    <div class="rel-head">More Dispatches</div>
    <div class="rel-grid">__RELATED_HTML__</div>
  </article>
  <script>
    const tb = document.getElementById('theme-btn');
    function setTheme(t){ document.documentElement.dataset.theme = t; tb.textContent = t === 'light' ? 'Dark' : 'Light'; try { localStorage.setItem('indusvale_theme', t); } catch(_){} }
    try { const s = localStorage.getItem('indusvale_theme'); if (s === 'light' || s === 'dark') setTheme(s); } catch(_){}
    tb.addEventListener('click', () => setTheme(document.documentElement.dataset.theme === 'light' ? 'dark' : 'light'));

    function setLang(ur){ document.body.classList.toggle('urdu', ur); try { localStorage.setItem('indusvale_lang', ur ? 'ur' : 'en'); } catch(_){} }
    try { if (localStorage.getItem('indusvale_lang') === 'ur') setLang(true); } catch(_){}
    document.getElementById('lang-btn').addEventListener('click', () => setLang(!document.body.classList.contains('urdu')));

    // Full-Article Live Font Scaler (Headline + Standfirst + At a Glance + EN/UR Body)
    const MIN_SCALE = 0.80, MAX_SCALE = 1.60, STEP_SCALE = 0.15;
    let textScale = 1.00;
    const decBtn = document.getElementById('font-dec');
    const incBtn = document.getElementById('font-inc');
    const resetBtn = document.getElementById('font-reset');
    function applyTextScale(val) {
      textScale = Math.round(Math.min(MAX_SCALE, Math.max(MIN_SCALE, val)) * 100) / 100;
      document.documentElement.style.setProperty('--text-scale', String(textScale));
      resetBtn.textContent = Math.round(textScale * 100) + '%';
      decBtn.disabled = textScale <= MIN_SCALE + 0.001;
      incBtn.disabled = textScale >= MAX_SCALE - 0.001;
      try { localStorage.setItem('indusvale_text_scale', String(textScale)); } catch (_) {}
    }
    try {
      const savedScale = parseFloat(localStorage.getItem('indusvale_text_scale'));
      if (!isNaN(savedScale) && savedScale >= MIN_SCALE && savedScale <= MAX_SCALE) applyTextScale(savedScale);
      else applyTextScale(1.00);
    } catch (_) { applyTextScale(1.00); }
    incBtn.addEventListener('click', () => applyTextScale(textScale + STEP_SCALE));
    decBtn.addEventListener('click', () => applyTextScale(textScale - STEP_SCALE));
    resetBtn.addEventListener('click', () => applyTextScale(1.00));

    window.addEventListener('scroll', () => {
      const h = document.documentElement;
      const pct = (h.scrollTop / Math.max(1, h.scrollHeight - h.clientHeight)) * 100;
      document.getElementById('read-progress').style.width = Math.min(100, Math.max(0, pct)) + '%';
    }, { passive: true });

    document.getElementById('copy-link').addEventListener('click', () => {
      navigator.clipboard.writeText(window.location.href).then(() => {
        const b = document.getElementById('copy-link'); b.textContent = 'Link Copied';
        setTimeout(() => b.textContent = 'Copy Story Link', 1600);
      });
    });

    if ('serviceWorker' in navigator) { navigator.serviceWorker.register('/sw.js').catch(() => {}); }
    let deferredPrompt = null;
    const stInst = document.getElementById('story-install-btn');
    window.addEventListener('beforeinstallprompt', (e) => {
      e.preventDefault(); deferredPrompt = e; stInst.classList.remove('hidden');
    });
    stInst.addEventListener('click', async () => {
      if (!deferredPrompt) return;
      deferredPrompt.prompt();
      await deferredPrompt.userChoice;
      deferredPrompt = null;
      stInst.classList.add('hidden');
    });
  </script>
</body>
</html>"""


HOME_TEMPLATE = """<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Daily INDUSVALE — Global Broadsheet &amp; Markets Terminal</title>
  <meta name="description" content="Bilingual digital broadsheet, weekly Kashmir magazine, permanent archive, 7-platform social radar, and live markets terminal." />
  <meta name="theme-color" content="#111317" />
  <meta name="mobile-web-app-capable" content="yes" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent" />
  <meta name="apple-mobile-web-app-title" content="INDUSVALE" />
  <link rel="manifest" href="/manifest.webmanifest" />
  <link rel="icon" type="image/svg+xml" href="__FAVICON__" />
  <link rel="apple-touch-icon" href="/icons/icon-192.png" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;700&family=Montserrat:wght@700;800;900&family=Noto+Nastaliq+Urdu:wght@400;700&display=swap" rel="stylesheet" />
  <style>
    :root {
      --bg:#0B0D11; --surface:#12161D; --surface2:#181E28; --rule:#262E3B;
      --ink:#F4F6FA; --ink2:#9CA8BA; --red:#C8102E; --green:#2E6F2B; --gold:#D4AF37;
      --tape:#06080B; --hdr:rgba(11,13,17,.94); --shadow:0 12px 32px rgba(0,0,0,.34);
    }
    html[data-theme="light"] {
      --bg:#F6F4EE; --surface:#FFFFFF; --surface2:#EFECE4; --rule:#DBD5C8;
      --ink:#111317; --ink2:#505B6A; --red:#C8102E; --green:#2E6F2B; --gold:#9C7814;
      --tape:#111317; --hdr:rgba(246,244,238,.95); --shadow:0 10px 24px rgba(17,19,23,.07);
    }
    * { box-sizing:border-box; min-width:0; }
    html, body { margin:0; padding:0; overflow-x:hidden; background:var(--bg); color:var(--ink); font-family:'Inter',sans-serif; -webkit-font-smoothing:antialiased; }
    body {
      background:
        radial-gradient(1200px 460px at 90% -8%, rgba(200,16,46,.11), transparent 60%),
        radial-gradient(900px 420px at 8% -4%, rgba(46,111,43,.10), transparent 55%),
        var(--bg);
    }
    .mono { font-family:'JetBrains Mono',monospace; font-variant-numeric:tabular-nums; }
    .hidden { display:none !important; }

    .tape { display:flex; align-items:center; height:32px; background:var(--tape); border-bottom:1px solid var(--rule); overflow:hidden; }
    .tape-tag { flex-shrink:0; height:100%; padding:0 14px; display:flex; align-items:center; gap:6px; background:var(--red); color:#fff; font-size:10.5px; font-weight:800; letter-spacing:.12em; }
    .tape-dot { width:6px; height:6px; border-radius:50%; background:#fff; animation:pulse 1.6s infinite; }
    @keyframes pulse { 0%,100% { opacity:1; } 50% { opacity:.3; } }
    .tape-mask { flex:1; overflow:hidden; }
    .tape-track { display:inline-block; white-space:nowrap; padding-left:18px; font-size:11.5px; color:#E6ECF2; animation:ticker 56s linear infinite; }
    .tape:hover .tape-track { animation-play-state:paused; }
    @keyframes ticker { from { transform:translateX(0); } to { transform:translateX(-50%); } }

    header { position:sticky; top:0; z-index:40; backdrop-filter:blur(14px); background:var(--hdr); border-bottom:1px solid var(--rule); }
    .hdr-inner { max-width:1560px; margin:0 auto; padding:11px 24px; display:flex; align-items:center; justify-content:space-between; gap:14px; flex-wrap:wrap; }
    .brand { display:flex; align-items:center; gap:12px; text-decoration:none; color:inherit; }
    .brand-stack { display:flex; flex-direction:column; line-height:1.05; }
    .brand-kicker { font-size:9.5px; font-weight:800; letter-spacing:.26em; color:var(--gold); }
    .brand-name { font-family:'Montserrat',sans-serif; font-size:21px; font-weight:900; letter-spacing:-.02em; }
    .brand-name span { color:var(--red); }

    .hdr-controls { display:flex; align-items:center; gap:8px; flex-wrap:wrap; }
    .city-pill { display:flex; align-items:center; gap:10px; background:var(--surface); border:1px solid var(--rule); border-radius:8px; padding:5px 11px; font-size:11.5px; flex-wrap:wrap; }
    .city-pill select { background:var(--surface2); color:var(--ink); border:1px solid var(--rule); border-radius:6px; padding:4px 8px; font-size:12px; font-weight:700; }
    .city-meta-item { color:var(--ink2); white-space:nowrap; }
    .city-temp { color:var(--gold); font-weight:700; white-space:nowrap; }
    .btn { background:var(--surface2); color:var(--ink); border:1px solid var(--rule); border-radius:8px; padding:8px 13px; font-size:12px; font-weight:700; cursor:pointer; white-space:nowrap; transition:border-color .15s; touch-action:manipulation; }
    .btn:hover { border-color:var(--gold); }
    .btn.accent { background:var(--red); border-color:var(--red); color:#fff; }
    .btn.install-btn { background:linear-gradient(135deg, #2E6F2B, #1F511D); border-color:var(--gold); color:#fff; }

    .container { max-width:1560px; margin:0 auto; padding:0 24px; }
    .markets-strip { display:grid; grid-template-columns:repeat(7, minmax(0, 1fr)); gap:10px; margin-top:16px; }
    @media (max-width:1180px) { .markets-strip { grid-template-columns:repeat(auto-fit, minmax(155px, 1fr)); } }
    .m-card { background:var(--surface); border:1px solid var(--rule); border-radius:10px; padding:11px 13px; box-shadow:var(--shadow); }
    .m-lbl { font-size:10px; font-weight:700; letter-spacing:.08em; color:var(--ink2); text-transform:uppercase; }
    .m-val { font-size:14px; font-weight:700; margin-top:4px; display:flex; align-items:center; justify-content:space-between; gap:6px; flex-wrap:wrap; }
    .delta { font-size:10.5px; font-weight:800; padding:1px 6px; border-radius:4px; }
    .delta.up { color:#22C55E; background:rgba(34,197,94,.12); }
    .delta.down { color:#F87171; background:rgba(239,68,68,.14); }
    .delta.flat { color:var(--ink2); background:var(--surface2); }

    .toolbar { display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; margin:16px 0 14px; padding-bottom:12px; border-bottom:1px solid var(--rule); }
    .desks { display:flex; gap:6px; flex-wrap:wrap; }
    .desk-tab { background:transparent; color:var(--ink2); border:1px solid var(--rule); border-radius:7px; padding:7px 14px; font-size:11.5px; font-weight:800; letter-spacing:.06em; cursor:pointer; }
    .desk-tab.active { background:var(--ink); color:var(--bg); border-color:var(--ink); }
    .search { background:var(--surface); color:var(--ink); border:1px solid var(--rule); border-radius:8px; padding:8px 14px; font-size:12.5px; width:250px; max-width:100%; }

    .social-pills { display:flex; gap:7px; flex-wrap:wrap; margin-bottom:16px; }
    .soc-pill { background:var(--surface); color:var(--ink2); border:1px solid var(--rule); border-radius:999px; padding:6px 13px; font-size:11.5px; font-weight:800; cursor:pointer; }
    .soc-pill.active { background:#1D4ED8; color:#fff; border-color:#1D4ED8; }

    .filter-bar { display:flex; align-items:center; justify-content:space-between; gap:12px; background:var(--surface); border:1px solid var(--gold); border-left:4px solid var(--green); border-radius:10px; padding:10px 16px; margin-bottom:18px; font-size:13px; font-weight:600; }

    .broadsheet { display:grid; grid-template-columns:minmax(0, 2.3fr) minmax(330px, 1fr); gap:24px; align-items:start; }
    @media (max-width:1080px) { .broadsheet { grid-template-columns:1fr; } }
    .top-grid { display:grid; grid-template-columns:repeat(2, minmax(0, 1fr)); gap:18px; }
    @media (max-width:720px) { .top-grid { grid-template-columns:1fr; } }

    .story { background:var(--surface); border:1px solid var(--rule); border-radius:12px; padding:20px; display:flex; flex-direction:column; gap:11px; box-shadow:var(--shadow); transition:border-color .16s, transform .16s; overflow:hidden; }
    .story:hover { border-color:var(--gold); transform:translateY(-2px); }
    .story.lead { grid-column:1 / -1; border-top:3px solid var(--gold); border-left:4px solid var(--red); padding:24px 26px; background:linear-gradient(155deg, var(--surface) 0%, var(--surface2) 100%); }

    .story-media { margin:-20px -20px 6px; background:var(--surface2); border-bottom:1px solid var(--rule); overflow:hidden; position:relative; }
    .story.lead .story-media { margin:-24px -26px 10px; }
    .story-media img { width:100%; aspect-ratio:16/9; object-fit:cover; display:block; }
    .ai-note { padding:5px 12px; font-size:10.5px; font-weight:700; color:var(--gold); background:rgba(11,13,17,.9); letter-spacing:.03em; }

    .meta { display:flex; align-items:center; gap:8px; flex-wrap:wrap; font-size:11px; color:var(--ink2); }
    .badge { padding:2px 8px; border-radius:4px; font-size:10px; font-weight:800; letter-spacing:.07em; color:#fff; background:var(--red); }
    .badge.desk-markets { background:var(--green); } .badge.desk-social { background:#1D4ED8; } .badge.desk-magazine { background:#9A5B13; }
    .pin { background:var(--gold); color:#111317; padding:2px 8px; border-radius:4px; font-size:10px; font-weight:800; letter-spacing:.05em; }
    .platform-pin { background:#0F172A; color:#93C5FD; border:1px solid #1D4ED8; }
    .meta-read { margin-left:auto; opacity:.8; }
    h2 { margin:0; font-size:18px; line-height:1.34; letter-spacing:-.015em; }
    .story.lead h2 { font-size:25px; line-height:1.25; }
    .story-link { color:inherit; text-decoration:none; }
    .story-link:hover { color:var(--gold); }
    .story-copy { margin:0; color:var(--ink2); font-size:14px; line-height:1.65; display:-webkit-box; -webkit-line-clamp:4; -webkit-box-orient:vertical; overflow:hidden; }

    .ur { display:none; }
    .rtl-ur { font-family:'Noto Nastaliq Urdu',serif; line-height:2.25; text-align:right; }
    body.urdu .en { display:none; }
    body.urdu .ur { display:block; }
    body.urdu .read-btn .ur, body.urdu .share-btn .ur, body.urdu .desk-tab .ur { display:inline; font-family:'Noto Nastaliq Urdu',serif; }

    .foot { margin-top:auto; padding-top:12px; border-top:1px solid var(--rule); display:flex; justify-content:space-between; align-items:center; gap:10px; }
    .src-label { font-size:11px; font-weight:700; color:var(--ink2); letter-spacing:.03em; text-transform:uppercase; }
    .foot-actions { display:flex; gap:6px; }
    .read-btn { background:transparent; color:var(--ink); border:1px solid var(--rule); border-radius:7px; padding:6px 13px; font-size:12px; font-weight:700; text-decoration:none; }
    .read-btn:hover { border-color:var(--gold); }
    .share-btn { background:var(--red); color:#fff; border:none; border-radius:7px; padding:6px 13px; font-size:12px; font-weight:700; cursor:pointer; }

    .sidebar { position:sticky; top:74px; display:flex; flex-direction:column; gap:16px; }
    .rail-card { background:var(--surface); border:1px solid var(--rule); border-radius:12px; padding:18px; box-shadow:var(--shadow); }
    .rail-head { display:flex; align-items:center; justify-content:space-between; margin:0 0 12px; padding-bottom:9px; border-bottom:1px solid var(--rule); }
    .rail-head h3 { margin:0; font-size:11px; font-weight:800; letter-spacing:.12em; color:var(--gold); text-transform:uppercase; }
    .rail-tag { font-size:10px; color:var(--ink2); }
    .rail-list { list-style:none; margin:0; padding:0; display:flex; flex-direction:column; gap:9px; }
    .rail-item a { display:block; background:var(--surface2); border:1px solid transparent; border-radius:8px; padding:10px 12px; font-size:12.8px; line-height:1.45; color:var(--ink); text-decoration:none; }
    .rail-item a:hover { border-color:var(--gold); }
    .rail-desk { color:var(--gold); font-size:10px; font-weight:800; margin-right:6px; }
    .watch-list { display:grid; gap:8px; font-size:12.5px; }
    .watch-row { display:flex; justify-content:space-between; align-items:center; gap:8px; padding:7px 10px; background:var(--surface2); border-radius:7px; }
    .watch-right { display:flex; align-items:center; gap:6px; }
    .pulse-grid { display:flex; flex-wrap:wrap; gap:7px; }
    .pulse-chip { background:var(--surface2); color:var(--ink); border:1px solid var(--rule); border-radius:999px; padding:6px 11px; font-size:11.5px; font-weight:700; cursor:pointer; }
    .pulse-chip:hover { border-color:var(--gold); color:var(--gold); }
    .rail-dispatch { background:linear-gradient(145deg, #161A22 0%, #111317 100%); border:1.5px solid var(--gold); border-radius:12px; padding:18px; color:#F4F6FA; display:flex; flex-direction:column; gap:10px; }
    .rail-dispatch p { margin:0; font-size:12.5px; line-height:1.55; color:#B9C4D4; }
    .rail-cta-row { display:grid; grid-template-columns:1fr 1fr; gap:8px; }

    .band { margin-top:34px; }
    .band-head { display:flex; align-items:center; gap:16px; margin-bottom:18px; }
    .band-kicker { display:block; font-size:10px; font-weight:800; letter-spacing:.16em; color:var(--gold); }
    .band-title { margin:2px 0 0; font-family:'Montserrat',sans-serif; font-size:20px; font-weight:800; }
    .band-rule { flex:1; height:1px; background:linear-gradient(90deg, var(--gold), var(--rule)); }
    .full-grid { display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:18px; }
    @media (max-width:1100px) { .full-grid { grid-template-columns:repeat(2, minmax(0, 1fr)); } }
    @media (max-width:680px) { .full-grid { grid-template-columns:1fr; } }

    .mag-view { display:flex; flex-direction:column; gap:28px; margin-top:4px; }
    .mag-issue-box { background:linear-gradient(145deg, rgba(154,91,19,.12), rgba(212,175,55,.05)); border:1px solid var(--gold); border-radius:16px; padding:24px; }

    .filtered-view { margin-top:4px; }
    .archive-loader { margin:28px 0 10px; display:flex; justify-content:center; align-items:center; gap:14px; flex-wrap:wrap; }
    .empty-global { background:var(--surface); border:1px dashed var(--rule); border-radius:12px; padding:28px; text-align:center; margin-top:16px; }

    .pre-footer {
      margin:42px 0 38px;
      background:radial-gradient(600px 260px at 85% 20%, rgba(200,16,46,.22), transparent 65%), radial-gradient(500px 240px at 12% 85%, rgba(46,111,43,.22), transparent 65%), linear-gradient(135deg, #141820 0%, #0D1015 100%);
      border:1.5px solid var(--gold); border-radius:16px; padding:32px 34px; display:flex; align-items:center; justify-content:space-between; gap:24px; flex-wrap:wrap; color:#F4F6FA; box-shadow:var(--shadow);
    }
    .pf-left { display:flex; align-items:center; gap:18px; max-width:700px; }
    .pf-copy h3 { margin:4px 0 6px; font-family:'Montserrat',sans-serif; font-size:22px; font-weight:900; }
    .pf-copy p { margin:0; font-size:13.5px; line-height:1.6; color:#C2CDDD; }
    .pf-actions { display:flex; align-items:center; gap:12px; flex-wrap:wrap; }

    .cta-nl { background:var(--red); color:#fff; border:1px solid var(--gold); border-radius:9px; padding:12px 20px; font-size:13px; font-weight:800; cursor:pointer; }
    .cta-vol { background:var(--green); color:#fff; border:1px solid var(--gold); border-radius:9px; padding:12px 20px; font-size:13px; font-weight:800; cursor:pointer; }
    .cta-sm { padding:9px 12px; font-size:11.5px; }

    footer { background:var(--surface); border-top:2px solid var(--gold); padding:40px 24px 26px; color:var(--ink2); font-size:12.5px; }
    .ftr-grid { max-width:1560px; margin:0 auto; display:grid; grid-template-columns:1.6fr 1fr 1fr 1fr auto; gap:28px; align-items:start; }
    @media (max-width:1020px) { .ftr-grid { grid-template-columns:1fr 1fr; } }
    @media (max-width:580px) { .ftr-grid { grid-template-columns:1fr; } }
    .ftr-col h4 { margin:0 0 11px; font-size:10.5px; letter-spacing:.14em; text-transform:uppercase; color:var(--gold); }
    .ftr-col ul { list-style:none; margin:0; padding:0; display:grid; gap:7px; }
    .ftr-col button { background:none; border:none; padding:0; color:var(--ink); font-size:12.5px; cursor:pointer; text-align:left; }
    .ftr-col button:hover { color:var(--gold); }
    .ftr-cta { display:flex; flex-direction:column; gap:10px; }
    .ftr-base { max-width:1560px; margin:26px auto 0; padding-top:16px; border-top:1px solid var(--rule); display:flex; justify-content:space-between; flex-wrap:wrap; gap:10px; font-size:11.5px; }

    .pwa-banner {
      position:fixed; bottom:16px; left:16px; right:16px; max-width:460px; margin:0 auto; z-index:85;
      background:#111317; color:#F4F6FA; border:1.5px solid var(--gold); border-radius:14px;
      padding:14px 16px; display:flex; align-items:center; justify-content:space-between; gap:12px;
      box-shadow:0 20px 50px rgba(0,0,0,.65);
    }
    .pwa-left { display:flex; align-items:center; gap:12px; }
    .pwa-copy strong { display:block; font-size:13.5px; color:#fff; }
    .pwa-copy span { font-size:11.5px; color:#9CA8BA; }
    .pwa-actions { display:flex; gap:6px; flex-shrink:0; }

    .modal-bg { position:fixed; inset:0; background:rgba(0,0,0,.76); z-index:70; display:none; backdrop-filter:blur(4px); }
    .modal-bg.open { display:flex; align-items:center; justify-content:center; padding:16px; }
    .modal-card { width:min(450px,100%); background:var(--surface); border:1.5px solid var(--gold); border-radius:16px; padding:26px; display:flex; flex-direction:column; gap:14px; box-shadow:0 24px 64px rgba(0,0,0,.55); }
    .modal-head { display:flex; align-items:center; justify-content:space-between; gap:10px; }
    .form-grid { display:grid; gap:11px; }
    .form-grid input, .form-grid select { width:100%; background:var(--surface2); color:var(--ink); border:1px solid var(--rule); border-radius:9px; padding:12px 14px; font-size:13.5px; font-family:inherit; outline:none; }
    .share-grid { display:grid; grid-template-columns:1fr 1fr; gap:8px; }
    .share-grid a, .share-grid button { text-align:center; text-decoration:none; background:var(--surface2); color:var(--ink); border:1px solid var(--rule); border-radius:8px; padding:10px; font-size:12.5px; font-weight:700; cursor:pointer; }
    .confirm-card { text-align:center; align-items:center; padding:32px 26px; }
    .confirm-badge { width:54px; height:54px; border-radius:50%; background:rgba(46,111,43,.2); border:2px solid #22C55E; display:flex; align-items:center; justify-content:center; }
    .confirm-badge.warn { background:rgba(200,16,46,.2); border-color:var(--red); }
    .toast { position:fixed; bottom:24px; right:24px; z-index:95; opacity:0; pointer-events:none; transform:translateY(16px); display:flex; align-items:center; gap:12px; background:#111317; color:#F4F6FA; border:1.5px solid var(--gold); border-left:5px solid #22C55E; border-radius:12px; padding:14px 18px; transition:opacity .22s, transform .22s; max-width:min(92vw,440px); font-size:13px; font-weight:600; }
    .toast.show { opacity:1; transform:translateY(0); pointer-events:auto; }
    .toast.warn { border-left-color:var(--red); }
  </style>
</head>
<body>
  <div class="tape">
    <div class="tape-tag mono"><span class="tape-dot"></span>LIVE</div>
    <div class="tape-mask"><div class="tape-track mono">__TICKER__ &nbsp;&nbsp; • &nbsp;&nbsp; __TICKER__</div></div>
  </div>

  <header>
    <div class="hdr-inner">
      <a class="brand" href="/">__LOGO_SVG__<div class="brand-stack"><span class="brand-kicker">DAILY</span><span class="brand-name">INDUS<span>VALE</span></span></div></a>
      <div class="hdr-controls">
        <div class="city-pill mono">
          <select id="city-select" aria-label="Select City">__CITY_OPTIONS__</select>
          <span class="city-meta-item" id="city-date">--</span>
          <span class="city-meta-item" id="city-time">--:--</span>
          <span class="city-temp" id="weather-readout">--°C</span>
        </div>
        <button class="btn install-btn hidden" id="install-app-btn" type="button">Install App</button>
        <button class="btn" id="theme-toggle" type="button">Light</button>
        <button class="btn accent" id="lang-toggle" type="button">EN / اردو</button>
      </div>
    </div>
  </header>

  <div class="container">
    <section class="markets-strip mono">
      <div class="m-card"><div class="m-lbl">USD / PKR</div><div class="m-val" id="k-usd"><span class="v">Rs __USD__</span>__USD_D__</div></div>
      <div class="m-card"><div class="m-lbl">GBP / PKR</div><div class="m-val" id="k-gbp"><span class="v">Rs __GBP__</span>__GBP_D__</div></div>
      <div class="m-card"><div class="m-lbl">AED / PKR</div><div class="m-val" id="k-aed"><span class="v">Rs __AED__</span>__AED_D__</div></div>
      <div class="m-card"><div class="m-lbl">SAR / PKR</div><div class="m-val" id="k-sar"><span class="v">Rs __SAR__</span>__SAR_D__</div></div>
      <div class="m-card"><div class="m-lbl">24K Gold / Tola</div><div class="m-val" id="k-gold"><span class="v">Rs __GOLD__</span>__GOLD_D__</div></div>
      <div class="m-card"><div class="m-lbl">WTI Crude</div><div class="m-val" id="k-wti"><span class="v">$__WTI__</span>__WTI_D__</div></div>
      <div class="m-card"><div class="m-lbl">KSE-100</div><div class="m-val" id="k-kse"><span class="v">__KSE__</span>__KSE_D__</div></div>
    </section>

    <div class="toolbar">
      <div class="desks" id="desk-tabs">
        <button class="desk-tab active" type="button" data-desk="ALL"><span class="en">ALL</span><span class="ur">تمام خبریں</span></button>
        <button class="desk-tab" type="button" data-desk="WIRE"><span class="en">WIRE</span><span class="ur">تازہ خبریں</span></button>
        <button class="desk-tab" type="button" data-desk="MARKETS"><span class="en">MARKETS</span><span class="ur">مارکیٹس</span></button>
        <button class="desk-tab" type="button" data-desk="SOCIAL"><span class="en">SOCIAL</span><span class="ur">سوشل ریڈار</span></button>
        <button class="desk-tab" type="button" data-desk="MAGAZINE"><span class="en">MAGAZINE</span><span class="ur">میگزین</span></button>
      </div>
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;">
        <input class="search" type="search" id="search-input" placeholder="Search headlines, cities, archive..." />
        <span class="meta mono" id="fx-stamp">Markets: __UPDATED_AT__ · __TOTAL_STORIES__ archived</span>
      </div>
    </div>

    <div class="social-pills hidden" id="social-pills">
      <button class="soc-pill active" type="button" data-platform="ALL">All Social</button>
      <button class="soc-pill" type="button" data-platform="REDDIT">Reddit</button>
      <button class="soc-pill" type="button" data-platform="X">X</button>
      <button class="soc-pill" type="button" data-platform="THREADS">Threads</button>
      <button class="soc-pill" type="button" data-platform="YOUTUBE">YouTube</button>
      <button class="soc-pill" type="button" data-platform="FACEBOOK">Facebook</button>
      <button class="soc-pill" type="button" data-platform="INSTAGRAM">Instagram</button>
      <button class="soc-pill" type="button" data-platform="TIKTOK">TikTok</button>
    </div>

    <div class="filter-bar hidden" id="filter-bar">
      <span id="filter-label">Filtered</span>
      <button class="btn" type="button" id="reset-filters">Show All</button>
    </div>

    <div id="frontpage-view">
      <main class="broadsheet">
        <section class="top-grid" id="grid">
          __TOP_GRID__
        </section>

        <aside class="sidebar">
          <div class="rail-card">
            <div class="rail-head"><h3>Breaking &amp; Social Radar</h3><span class="rail-tag mono">LIVE</span></div>
            <ul class="rail-list">__RAIL_HTML__</ul>
          </div>
          <div class="rail-card">
            <div class="rail-head"><h3>Market Benchmarks</h3><span class="rail-tag mono">24H</span></div>
            <div class="watch-list mono">
              <div class="watch-row"><span>Brent Crude</span><span class="watch-right"><strong>$__BRENT__</strong>__BRENT_D__</span></div>
              <div class="watch-row"><span>Petrol / Litre</span><span class="watch-right"><strong>Rs __PETROL__</strong>__PETROL_D__</span></div>
              <div class="watch-row" id="k-inr"><span>INR / PKR</span><span class="watch-right"><strong class="v">Rs __INR__</strong>__INR_D__</span></div>
              <div class="watch-row"><span>Permanent Archive</span><strong>__TOTAL_STORIES__ stories</strong></div>
            </div>
          </div>
          <div class="rail-card">
            <div class="rail-head"><h3>City Desk Pulse</h3><span class="rail-tag mono">28 CITIES</span></div>
            <div class="pulse-grid">__PULSE_CHIPS__</div>
          </div>
          <div class="rail-dispatch">
            <div style="display:flex;align-items:center;gap:10px;">
              __LOGO_SVG__
              <div class="brand-stack"><span class="brand-kicker">DAILY INDUSVALE</span><strong style="font-size:14px;">Direct Newsroom Access</strong></div>
            </div>
            <p>Receive our bilingual morning brief or file verified ground dispatches from your city.</p>
            <div class="rail-cta-row">
              <button class="cta-nl cta-sm" type="button" data-open-modal="nl-modal">Join Readers</button>
              <button class="cta-vol cta-sm" type="button" data-open-modal="vol-modal">Become Correspondent</button>
            </div>
          </div>
        </aside>
      </main>

      __LOWER_SECTION__

      <div class="archive-loader" id="archive-loader">
        <button class="btn" type="button" id="load-more-btn">Load Older Archive Stories</button>
        <span class="mono" id="archive-status" style="font-size:12px;color:var(--ink2);"></span>
      </div>
    </div>

    <section class="filtered-view hidden" id="filtered-view">
      <div class="full-grid" id="filtered-grid"></div>
      <div class="empty-global hidden" id="empty-state">
        <p class="story-copy" style="-webkit-line-clamp:unset;margin-bottom:14px;">No dispatches matched this filter yet.</p>
        <button class="btn accent" type="button" id="empty-reset">Show All Stories</button>
      </div>
    </section>

    <section class="mag-view hidden" id="mag-view">
      __MAGAZINE_HTML__
    </section>

    <section class="pre-footer">
      <div class="pf-left">
        __LOGO_SVG__
        <div class="pf-copy">
          <span class="brand-kicker">DAILY INDUSVALE · EDITORIAL NETWORK</span>
          <h3>Independent reporting from mountain to sea.</h3>
          <p>Every dispatch permanently archived and AI-editor verified. Weekly Kashmir biographies, heritage tourism, 7-platform social radar, and live markets.</p>
        </div>
      </div>
      <div class="pf-actions">
        <button class="cta-nl" type="button" data-open-modal="nl-modal">Join Readers</button>
        <button class="cta-vol" type="button" data-open-modal="vol-modal">Become Correspondent</button>
      </div>
    </section>
  </div>

  <footer>
    <div class="ftr-grid">
      <div>
        <div style="display:flex;align-items:center;gap:11px;margin-bottom:10px;">__LOGO_SVG__<div class="brand-stack"><span class="brand-kicker">DAILY</span><span class="brand-name" style="font-size:18px;color:var(--ink);">INDUS<span>VALE</span></span></div></div>
        <p style="margin:0;line-height:1.6;">Bilingual global broadsheet, weekly Kashmir magazine, and live markets terminal.</p>
      </div>
      <div class="ftr-col">
        <h4>Desks</h4>
        <ul>
          <li><button type="button" data-jump-desk="WIRE">Wire</button></li>
          <li><button type="button" data-jump-desk="MARKETS">Markets</button></li>
          <li><button type="button" data-jump-desk="SOCIAL">Social Radar</button></li>
          <li><button type="button" data-jump-desk="MAGAZINE">Weekly Magazine</button></li>
        </ul>
      </div>
      <div class="ftr-col">
        <h4>Pakistan &amp; Kashmir</h4>
        <ul>
          <li><button type="button" data-jump-city="Islamabad">Islamabad</button></li>
          <li><button type="button" data-jump-city="Karachi">Karachi</button></li>
          <li><button type="button" data-jump-city="Lahore">Lahore</button></li>
          <li><button type="button" data-jump-city="Muzaffarabad">Muzaffarabad</button></li>
          <li><button type="button" data-jump-city="Mirpur">Mirpur</button></li>
          <li><button type="button" data-jump-city="Srinagar">Srinagar</button></li>
        </ul>
      </div>
      <div class="ftr-col">
        <h4>Global</h4>
        <ul>
          <li><button type="button" data-jump-city="London">London</button></li>
          <li><button type="button" data-jump-city="Dubai">Dubai</button></li>
          <li><button type="button" data-jump-city="Singapore">Singapore</button></li>
          <li><button type="button" data-jump-city="New York">New York</button></li>
          <li><button type="button" data-jump-city="Tokyo">Tokyo</button></li>
        </ul>
      </div>
      <div class="ftr-cta">
        <button class="cta-nl" type="button" data-open-modal="nl-modal">Join Readers</button>
        <button class="cta-vol" type="button" data-open-modal="vol-modal">Become Correspondent</button>
        <button class="btn install-btn" id="ftr-install-btn" type="button" style="text-align:center;">Download Android App</button>
      </div>
    </div>
    <div class="ftr-base">
      <span>Daily INDUSVALE · Brand Book v3.0 · Permanent Archive (__TOTAL_STORIES__ dispatches)</span>
      <span>AI Editor Verified · Installable Web App</span>
    </div>
  </footer>

  <div class="pwa-banner hidden" id="pwa-banner">
    <div class="pwa-left">
      __LOGO_SVG__
      <div class="pwa-copy">
        <strong>Install Daily INDUSVALE</strong>
        <span>Quick home-screen access on Android</span>
      </div>
    </div>
    <div class="pwa-actions">
      <button class="btn install-btn" id="pwa-install-go" type="button">Install</button>
      <button class="btn" id="pwa-dismiss" type="button">Later</button>
    </div>
  </div>

  <div class="modal-bg" id="pwa-help-modal">
    <div class="modal-card">
      <div class="modal-head">
        <div style="display:flex;align-items:center;gap:10px;">__LOGO_SVG__<strong>Install Daily INDUSVALE App</strong></div>
        <button class="btn" type="button" data-close="pwa-help-modal">Close</button>
      </div>
      <p style="margin:0;color:var(--ink2);font-size:13.5px;line-height:1.6;">Add Daily INDUSVALE directly to your Android home screen for instant full-screen access:</p>
      <ol style="margin:0;padding-left:18px;display:grid;gap:8px;font-size:13.5px;color:var(--ink);">
        <li>Tap the <strong>⋮</strong> menu icon in the top-right corner of Chrome.</li>
        <li>Tap <strong>Install app</strong> (or <strong>Add to Home screen</strong>) and confirm <strong>Install</strong>.</li>
      </ol>
      <button class="cta-vol" type="button" data-close="pwa-help-modal" style="width:100%;">Got It</button>
    </div>
  </div>

  <div class="modal-bg" id="nl-modal">
    <div class="modal-card">
      <div class="modal-head">
        <div style="display:flex;align-items:center;gap:10px;">__LOGO_SVG__<div><div class="brand-kicker">DAILY INDUSVALE</div><strong style="font-size:16px;">Join Readers</strong></div></div>
        <button class="btn" type="button" data-close="nl-modal">Close</button>
      </div>
      <form class="form-grid" id="newsletter-form">
        <input type="text" id="nl-name" placeholder="Full Name" required />
        <input type="email" id="nl-email" placeholder="Email Address" required />
        <input type="tel" id="nl-phone" placeholder="WhatsApp / Phone" required />
        <select id="nl-city" required>
          <option value="Islamabad">Islamabad</option><option value="Karachi">Karachi</option><option value="Lahore">Lahore</option>
          <option value="Peshawar">Peshawar</option><option value="Quetta">Quetta</option><option value="Muzaffarabad">Muzaffarabad</option>
          <option value="Mirpur">Mirpur</option><option value="Skardu">Skardu</option><option value="Gilgit">Gilgit</option><option value="Srinagar">Srinagar</option>
          <option value="London">London</option><option value="Dubai">Dubai</option><option value="Singapore">Singapore</option><option value="New York">New York</option>
        </select>
        <button class="cta-nl" type="submit" id="nl-submit-btn">Join Readers</button>
      </form>
    </div>
  </div>

  <div class="modal-bg" id="vol-modal">
    <div class="modal-card">
      <div class="modal-head">
        <div style="display:flex;align-items:center;gap:10px;">__LOGO_SVG__<div><div class="brand-kicker">DAILY INDUSVALE</div><strong style="font-size:16px;">Become Correspondent</strong></div></div>
        <button class="btn" type="button" data-close="vol-modal">Close</button>
      </div>
      <form class="form-grid" id="volunteer-form">
        <input type="text" id="vol-name" placeholder="Full Name" required />
        <input type="email" id="vol-email" placeholder="Email Address" required />
        <input type="tel" id="vol-phone" placeholder="WhatsApp / Phone" required />
        <input type="text" id="vol-location" placeholder="City" required />
        <select id="vol-beat" required>
          <option value="Kashmir">Kashmir</option><option value="Markets">Markets</option><option value="Urdu Desk">Urdu Desk</option><option value="Global">Global</option>
        </select>
        <input type="text" id="vol-portfolio" placeholder="Portfolio Link (optional)" />
        <button class="cta-vol" type="submit" id="vol-submit-btn">Become Correspondent</button>
      </form>
    </div>
  </div>

  <div class="modal-bg" id="confirm-modal">
    <div class="modal-card confirm-card">
      <div class="confirm-badge" id="confirm-badge"></div>
      <div style="display:flex;align-items:center;gap:8px;">__LOGO_SVG__<strong style="font-size:17px;" id="confirm-title">Done</strong></div>
      <p id="confirm-body" style="margin:0;color:var(--ink2);font-size:14px;line-height:1.6;"></p>
      <button class="cta-nl" type="button" data-close="confirm-modal" style="width:100%;">Done</button>
    </div>
  </div>

  <div class="modal-bg" id="share-modal">
    <div class="modal-card" style="width:min(400px,100%);">
      <div class="modal-head"><strong>Share Story Link</strong><button class="btn" type="button" data-close="share-modal">Close</button></div>
      <div id="share-title" style="font-size:13.5px;font-weight:700;"></div>
      <input type="text" id="share-url-box" readonly style="width:100%;background:var(--surface2);color:var(--ink2);border:1px solid var(--rule);border-radius:8px;padding:9px 11px;font-size:11.5px;" />
      <div class="share-grid">
        <a id="sh-wa" href="#" target="_blank" rel="noopener">WhatsApp</a>
        <a id="sh-x" href="#" target="_blank" rel="noopener">X</a>
        <a id="sh-fb" href="#" target="_blank" rel="noopener">Facebook</a>
        <a id="sh-li" href="#" target="_blank" rel="noopener">LinkedIn</a>
        <button type="button" id="sh-copy" style="grid-column:1/-1;background:var(--red);color:#fff;border-color:var(--red);">Copy Direct Story Link</button>
      </div>
    </div>
  </div>

  <div class="toast" id="toast" role="status" aria-live="polite">__LOGO_SVG__<span id="toast-text"></span></div>

  <script>
    const CITIES = __CITY_META_JS__;
    const ARCHIVE_MANIFEST = __ARCHIVE_MANIFEST_JS__;
    const SIGNUP_ENDPOINT = __ENDPOINT_JS__;
    let activeDesk = 'ALL', activeCity = 'ALL', activePlatform = 'ALL', loadedArchivePage = 1;
    let fullArchiveIndex = null;
    const loadedSlugs = new Set(Array.from(document.querySelectorAll('#frontpage-view article.story[data-slug]')).map(el => el.dataset.slug));

    if ('serviceWorker' in navigator) {
      window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js').catch(() => {}));
    }
    let deferredInstallPrompt = null;
    const isStandalone = window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone === true;
    const isAndroid = /Android/i.test(navigator.userAgent || '');
    const hdrInstallBtn = document.getElementById('install-app-btn');
    const ftrInstallBtn = document.getElementById('ftr-install-btn');
    const pwaBanner = document.getElementById('pwa-banner');
    const pwaHelpModal = document.getElementById('pwa-help-modal');

    if (isStandalone) {
      hdrInstallBtn.classList.add('hidden');
      ftrInstallBtn.classList.add('hidden');
    } else if (isAndroid) {
      hdrInstallBtn.classList.remove('hidden');
      try {
        if (!localStorage.getItem('indusvale_pwa_dismissed')) pwaBanner.classList.remove('hidden');
      } catch (_) { pwaBanner.classList.remove('hidden'); }
    }

    window.addEventListener('beforeinstallprompt', (e) => {
      e.preventDefault();
      deferredInstallPrompt = e;
      if (!isStandalone) {
        hdrInstallBtn.classList.remove('hidden');
        try {
          if (!localStorage.getItem('indusvale_pwa_dismissed')) pwaBanner.classList.remove('hidden');
        } catch (_) { pwaBanner.classList.remove('hidden'); }
      }
    });

    window.addEventListener('appinstalled', () => {
      deferredInstallPrompt = null;
      hdrInstallBtn.classList.add('hidden');
      ftrInstallBtn.classList.add('hidden');
      pwaBanner.classList.add('hidden');
      toast('Daily INDUSVALE app installed on your device.');
    });

    async function triggerAppInstall() {
      if (deferredInstallPrompt) {
        deferredInstallPrompt.prompt();
        const choice = await deferredInstallPrompt.userChoice;
        if (choice && choice.outcome === 'accepted') pwaBanner.classList.add('hidden');
        deferredInstallPrompt = null;
      } else {
        pwaHelpModal.classList.add('open');
      }
    }
    hdrInstallBtn.addEventListener('click', triggerAppInstall);
    ftrInstallBtn.addEventListener('click', triggerAppInstall);
    document.getElementById('pwa-install-go').addEventListener('click', triggerAppInstall);
    document.getElementById('pwa-dismiss').addEventListener('click', () => {
      pwaBanner.classList.add('hidden');
      try { localStorage.setItem('indusvale_pwa_dismissed', '1'); } catch (_) {}
    });

    const themeBtn = document.getElementById('theme-toggle');
    function setTheme(t) {
      document.documentElement.dataset.theme = t;
      themeBtn.textContent = t === 'light' ? 'Dark' : 'Light';
      try { localStorage.setItem('indusvale_theme', t); } catch (_) {}
    }
    try { const s = localStorage.getItem('indusvale_theme'); if (s === 'light' || s === 'dark') setTheme(s); } catch (_) {}
    themeBtn.addEventListener('click', () => setTheme(document.documentElement.dataset.theme === 'light' ? 'dark' : 'light'));

    function setLang(ur) {
      document.body.classList.toggle('urdu', ur);
      try { localStorage.setItem('indusvale_lang', ur ? 'ur' : 'en'); } catch (_) {}
    }
    try { if (localStorage.getItem('indusvale_lang') === 'ur') setLang(true); } catch (_) {}
    document.getElementById('lang-toggle').addEventListener('click', () => setLang(!document.body.classList.contains('urdu')));

    function updateCityClock() {
      const info = CITIES[activeCity] || CITIES['ALL'];
      const tz = info.tz || 'Asia/Karachi';
      const now = new Date();
      try {
        document.getElementById('city-date').textContent = new Intl.DateTimeFormat('en-GB', { weekday:'short', day:'numeric', month:'short', timeZone: tz }).format(now);
        document.getElementById('city-time').textContent = new Intl.DateTimeFormat('en-US', { hour:'2-digit', minute:'2-digit', hour12:true, timeZone: tz }).format(now);
      } catch (_) {}
    }
    async function loadWeather(k) {
      const info = CITIES[k] || CITIES['ALL'];
      updateCityClock();
      try {
        const d = await (await fetch(`https://api.open-meteo.com/v1/forecast?latitude=${info.lat}&longitude=${info.lon}&current=temperature_2m`)).json();
        document.getElementById('weather-readout').textContent = (d.current && typeof d.current.temperature_2m === 'number') ? `${Math.round(d.current.temperature_2m)}°C` : '--°C';
      } catch (_) { document.getElementById('weather-readout').textContent = '--°C'; }
    }
    loadWeather('ALL');
    setInterval(updateCityClock, 30000);

    function toast(msg, warn = false) {
      const el = document.getElementById('toast');
      document.getElementById('toast-text').textContent = msg;
      el.classList.toggle('warn', warn);
      el.classList.add('show');
      clearTimeout(window.__tt);
      window.__tt = setTimeout(() => el.classList.remove('show'), 4800);
    }
    function showConfirm(title, body, warn = false) {
      const badge = document.getElementById('confirm-badge');
      badge.classList.toggle('warn', warn);
      badge.innerHTML = warn
        ? '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#C8102E" stroke-width="3" stroke-linecap="round"><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line></svg>'
        : '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#22C55E" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg>';
      document.getElementById('confirm-title').textContent = title;
      document.getElementById('confirm-body').textContent = body;
      document.getElementById('confirm-modal').classList.add('open');
      toast(title, warn);
    }

    function esc(v) { return String(v || '').replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m])); }
    function buildCardNode(s) {
      const art = document.createElement('article');
      art.className = 'story';
      art.dataset.desk = s.desk;
      art.dataset.slug = s.slug;
      const media = s.image_url
        ? `<figure class="story-media"><img src="${esc(s.image_url)}" alt="${esc(s.title_en)}" loading="lazy" />${s.image_is_ai ? `<figcaption class="ai-note">Note: ${esc(s.image_note || 'AI-generated editorial image')}</figcaption>` : ''}</figure>`
        : '';
      const pin = s.platform ? `<span class="pin platform-pin">${esc(s.platform)}</span>` : '';
      const urCls = s.has_ur ? 'ur rtl-ur' : 'ur';
      const urDir = s.has_ur ? 'dir="rtl"' : 'dir="ltr"';
      art.innerHTML = `${media}
        <div class="meta"><span class="badge desk-${esc(s.desk.toLowerCase())}">${esc(s.desk)}</span>${pin}<span>${esc(s.region)}</span><span class="mono">${esc(s.date)}</span><span class="mono meta-read">${s.read_min || 2} min</span></div>
        <h2 class="en"><a class="story-link" href="${esc(s.url)}">${esc(s.title_en)}</a></h2>
        <h2 class="${urCls}" ${urDir}><a class="story-link" href="${esc(s.url)}">${esc(s.title_ur || s.title_en)}</a></h2>
        <p class="en story-copy">${esc(s.summary_en)}</p>
        <p class="${urCls} story-copy" ${urDir}>${esc(s.summary_ur || s.summary_en)}</p>
        <div class="foot"><span class="src-label">${esc(s.source_name)}</span><div class="foot-actions"><a class="read-btn" href="${esc(s.url)}"><span class="en">Read</span><span class="ur">پڑھیں</span></a><button class="share-btn" type="button" data-share-title="${esc(s.title_en)}" data-share-url="${esc(s.url)}"><span class="en">Share</span><span class="ur">شیئر</span></button></div></div>`;
      return art;
    }

    async function getArchiveIndex() {
      if (fullArchiveIndex) return fullArchiveIndex;
      try { fullArchiveIndex = await (await fetch('/archive/index.json')).json(); }
      catch (_) { fullArchiveIndex = []; }
      return fullArchiveIndex;
    }

    const loadMoreBtn = document.getElementById('load-more-btn');
    const archiveStatus = document.getElementById('archive-status');
    function updateArchiveUI() {
      const total = ARCHIVE_MANIFEST.total_stories || loadedSlugs.size;
      archiveStatus.textContent = `Showing ${loadedSlugs.size} of ${total} permanently archived stories`;
      if (loadedArchivePage >= (ARCHIVE_MANIFEST.total_pages || 1)) loadMoreBtn.classList.add('hidden');
    }
    loadMoreBtn.addEventListener('click', async () => {
      if (loadedArchivePage >= (ARCHIVE_MANIFEST.total_pages || 1)) return;
      loadedArchivePage++;
      loadMoreBtn.disabled = true; loadMoreBtn.textContent = 'Loading archive...';
      try {
        const items = await (await fetch(`/archive/page-${loadedArchivePage}.json`)).json();
        const target = document.getElementById('lower-grid') || document.getElementById('grid');
        items.forEach(s => { if (!loadedSlugs.has(s.slug)) { loadedSlugs.add(s.slug); target.appendChild(buildCardNode(s)); } });
      } catch (_) { toast('Could not load archive page.', true); }
      finally { loadMoreBtn.disabled = false; loadMoreBtn.textContent = 'Load Older Archive Stories'; updateArchiveUI(); }
    });
    updateArchiveUI();

    async function renderActiveView() {
      const q = document.getElementById('search-input').value.trim().toLowerCase();
      const fpView = document.getElementById('frontpage-view');
      const fltView = document.getElementById('filtered-view');
      const magView = document.getElementById('mag-view');
      const socPills = document.getElementById('social-pills');
      const bar = document.getElementById('filter-bar');

      socPills.classList.toggle('hidden', activeDesk !== 'SOCIAL');

      if (activeDesk === 'MAGAZINE') {
        fpView.classList.add('hidden');
        fltView.classList.add('hidden');
        magView.classList.remove('hidden');
        bar.classList.add('hidden');
        return;
      }

      magView.classList.add('hidden');

      if (activeDesk === 'ALL' && activeCity === 'ALL' && !q) {
        fpView.classList.remove('hidden');
        fltView.classList.add('hidden');
        bar.classList.add('hidden');
        return;
      }

      fpView.classList.add('hidden');
      fltView.classList.remove('hidden');
      const all = await getArchiveIndex();
      const ci = CITIES[activeCity] || CITIES['ALL'];
      const kw = activeCity === 'ALL' ? [] : (ci.keywords || []);

      const matches = all.filter(s => {
        if (activeDesk !== 'ALL' && s.desk !== activeDesk) return false;
        if (activeDesk === 'SOCIAL' && activePlatform !== 'ALL' && s.platform !== activePlatform) return false;
        const blob = `${s.title_en} ${s.summary_en} ${s.region} ${(s.cities || []).join(' ')} ${s.desk} ${s.platform || ''} ${s.source_name}`.toLowerCase();
        if (q && !blob.includes(q)) return false;
        if (kw.length) {
          const cityExact = (s.cities || []).some(c => c.toLowerCase() === activeCity.toLowerCase()) || (s.region || '').toLowerCase() === activeCity.toLowerCase();
          const kwMatch = kw.some(k => blob.includes(k));
          if (!cityExact && !kwMatch) return false;
        }
        return true;
      });

      const limit = (activeDesk === 'SOCIAL' && activeCity !== 'ALL' && activePlatform !== 'ALL') ? 12 : 60;
      const grid = document.getElementById('filtered-grid');
      grid.innerHTML = '';
      matches.slice(0, limit).forEach(s => grid.appendChild(buildCardNode(s)));
      document.getElementById('empty-state').classList.toggle('hidden', matches.length > 0);

      const parts = [];
      if (activeDesk !== 'ALL') parts.push(activeDesk);
      if (activeDesk === 'SOCIAL' && activePlatform !== 'ALL') parts.push(activePlatform);
      if (activeCity !== 'ALL') parts.push(ci.label);
      if (q) parts.push(`"${q}"`);
      bar.classList.remove('hidden');
      document.getElementById('filter-label').textContent = `${parts.join(' · ')} — ${matches.length} ${matches.length === 1 ? 'story' : 'stories'}`;
    }

    function resetAll() {
      activeCity = 'ALL'; activeDesk = 'ALL'; activePlatform = 'ALL';
      document.getElementById('city-select').value = 'ALL';
      document.getElementById('search-input').value = '';
      document.querySelectorAll('.desk-tab').forEach(t => t.classList.toggle('active', t.dataset.desk === 'ALL'));
      document.querySelectorAll('.soc-pill').forEach(p => p.classList.toggle('active', p.dataset.platform === 'ALL'));
      loadWeather('ALL');
      renderActiveView();
    }

    document.getElementById('search-input').addEventListener('input', renderActiveView);
    document.getElementById('reset-filters').addEventListener('click', resetAll);
    document.getElementById('empty-reset').addEventListener('click', resetAll);
    document.getElementById('city-select').addEventListener('change', e => {
      activeCity = e.target.value;
      if (activeDesk === 'MAGAZINE') {
        activeDesk = 'ALL';
        document.querySelectorAll('.desk-tab').forEach(t => t.classList.toggle('active', t.dataset.desk === 'ALL'));
      }
      loadWeather(activeCity);
      renderActiveView();
    });
    document.getElementById('desk-tabs').addEventListener('click', e => {
      const b = e.target.closest('.desk-tab');
      if (!b) return;
      document.querySelectorAll('.desk-tab').forEach(t => t.classList.remove('active'));
      b.classList.add('active');
      activeDesk = b.dataset.desk;
      if (activeDesk === 'MAGAZINE') { activeCity = 'ALL'; document.getElementById('city-select').value = 'ALL'; loadWeather('ALL'); }
      renderActiveView();
    });
    document.getElementById('social-pills').addEventListener('click', e => {
      const p = e.target.closest('.soc-pill');
      if (!p) return;
      document.querySelectorAll('.soc-pill').forEach(x => x.classList.remove('active'));
      p.classList.add('active');
      activePlatform = p.dataset.platform;
      renderActiveView();
    });
    document.querySelectorAll('[data-jump-desk]').forEach(b => b.addEventListener('click', () => {
      activeDesk = b.dataset.jumpDesk;
      document.querySelectorAll('.desk-tab').forEach(t => t.classList.toggle('active', t.dataset.desk === activeDesk));
      if (activeDesk === 'MAGAZINE') { activeCity = 'ALL'; document.getElementById('city-select').value = 'ALL'; loadWeather('ALL'); }
      renderActiveView();
      document.getElementById('desk-tabs').scrollIntoView({ behavior: 'smooth' });
    }));
    document.querySelectorAll('[data-jump-city]').forEach(b => b.addEventListener('click', () => {
      activeCity = b.dataset.jumpCity;
      if (activeDesk === 'MAGAZINE') { activeDesk = 'ALL'; document.querySelectorAll('.desk-tab').forEach(t => t.classList.toggle('active', t.dataset.desk === 'ALL')); }
      document.getElementById('city-select').value = activeCity;
      loadWeather(activeCity);
      renderActiveView();
      document.getElementById('desk-tabs').scrollIntoView({ behavior: 'smooth' });
    }));

    const shareModal = document.getElementById('share-modal');
    async function shareStory(title, relUrl) {
      const absUrl = new URL(relUrl, window.location.origin).href;
      if (navigator.share) { try { await navigator.share({ title: 'Daily INDUSVALE — ' + title, text: title, url: absUrl }); return; } catch (_) {} }
      document.getElementById('share-title').textContent = title;
      document.getElementById('share-url-box').value = absUrl;
      document.getElementById('sh-wa').href = `https://wa.me/?text=${encodeURIComponent(title + ' — ' + absUrl)}`;
      document.getElementById('sh-x').href = `https://twitter.com/intent/tweet?text=${encodeURIComponent(title)}&url=${encodeURIComponent(absUrl)}`;
      document.getElementById('sh-fb').href = `https://www.facebook.com/sharer/sharer.php?u=${encodeURIComponent(absUrl)}`;
      document.getElementById('sh-li').href = `https://www.linkedin.com/sharing/share-offsite/?url=${encodeURIComponent(absUrl)}`;
      document.getElementById('sh-copy').onclick = () => navigator.clipboard.writeText(absUrl).then(() => {
        const btn = document.getElementById('sh-copy'); btn.textContent = 'Direct Link Copied!';
        setTimeout(() => btn.textContent = 'Copy Direct Story Link', 1500);
      });
      shareModal.classList.add('open');
    }
    document.addEventListener('click', e => {
      const sh = e.target.closest('[data-share-url]');
      if (sh) shareStory(sh.dataset.shareTitle, sh.dataset.shareUrl);
    });

    const nlModal = document.getElementById('nl-modal'), volModal = document.getElementById('vol-modal'), confirmModal = document.getElementById('confirm-modal');
    document.querySelectorAll('[data-open-modal]').forEach(btn => btn.addEventListener('click', () => document.getElementById(btn.dataset.openModal).classList.add('open')));
    document.querySelectorAll('[data-close]').forEach(btn => btn.addEventListener('click', () => document.getElementById(btn.dataset.close).classList.remove('open')));
    [nlModal, volModal, shareModal, confirmModal, pwaHelpModal].forEach(m => m.addEventListener('click', e => { if (e.target === m) m.classList.remove('open'); }));

    async function postSignup(payload, modalEl, formEl, submitBtn, defaultLabel, okTitle, okBody) {
      if (!SIGNUP_ENDPOINT || !SIGNUP_ENDPOINT.startsWith('https://script.google.com/')) {
        modalEl.classList.remove('open');
        showConfirm('Endpoint Pending', 'Verify .signup_endpoint in repo root and rebuild.', true);
        return;
      }
      submitBtn.disabled = true; submitBtn.textContent = 'Submitting...';
      try {
        await fetch(SIGNUP_ENDPOINT, { method: 'POST', mode: 'no-cors', headers: { 'Content-Type': 'text/plain' }, body: JSON.stringify(payload) });
        formEl.reset(); modalEl.classList.remove('open'); showConfirm(okTitle, okBody, false);
      } catch (_) {
        modalEl.classList.remove('open'); showConfirm('Submission Failed', 'Could not reach the newsroom sheet. Please try again.', true);
      } finally { submitBtn.disabled = false; submitBtn.textContent = defaultLabel; }
    }
    document.getElementById('newsletter-form').addEventListener('submit', e => {
      e.preventDefault();
      const name = document.getElementById('nl-name').value.trim();
      postSignup({ type: 'daily_indusvale_newsletter', name, email: document.getElementById('nl-email').value.trim(), phone: document.getElementById('nl-phone').value.trim(), city: document.getElementById('nl-city').value, ts: new Date().toISOString() }, nlModal, e.target, document.getElementById('nl-submit-btn'), 'Join Readers', 'Welcome to Daily INDUSVALE', `Thank you, ${name}. You are subscribed to our bilingual reader briefings.`);
    });
    document.getElementById('volunteer-form').addEventListener('submit', e => {
      e.preventDefault();
      const name = document.getElementById('vol-name').value.trim();
      const location = document.getElementById('vol-location').value.trim();
      const beat = document.getElementById('vol-beat').value;
      postSignup({ type: 'daily_indusvale_volunteers', name, email: document.getElementById('vol-email').value.trim(), phone: document.getElementById('vol-phone').value.trim(), location, beat, portfolio: document.getElementById('vol-portfolio').value.trim(), ts: new Date().toISOString() }, volModal, e.target, document.getElementById('vol-submit-btn'), 'Become Correspondent', 'Application Received', `Thank you, ${name}. Your correspondent application for ${location} (${beat}) has been received.`);
    });

    function renderDeltaEl(el, pct) {
      if (!el || typeof pct !== 'number' || !isFinite(pct)) return;
      el.classList.remove('up', 'down', 'flat');
      if (Math.abs(pct) < 0.01) { el.classList.add('flat'); el.textContent = '0.00%'; }
      else if (pct > 0) { el.classList.add('up'); el.textContent = `▲ +${pct.toFixed(2)}%`; }
      else { el.classList.add('down'); el.textContent = `▼ -${Math.abs(pct).toFixed(2)}%`; }
    }
    function setQuoteCard(id, formattedVal, pct) {
      const box = document.getElementById(id);
      if (!box) return;
      const vEl = box.querySelector('.v');
      if (vEl) vEl.textContent = formattedVal;
      const dEl = box.querySelector('.delta');
      if (dEl && typeof pct === 'number' && isFinite(pct) && Math.abs(pct) > 0.001) renderDeltaEl(dEl, pct);
    }
    async function fetchCurrencyTag(tag) {
      const r = await fetch(`https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@${tag}/v1/currencies/usd.json`, { cache: 'no-store' });
      if (!r.ok) return null;
      const d = await r.json();
      return d && d.usd && d.usd.pkr ? d.usd : null;
    }
    async function syncLiveMarkets() {
      try {
        const latest = await fetchCurrencyTag('latest');
        if (!latest || !latest.pkr) return;
        let prev = null;
        for (let i = 1; i <= 4; i++) {
          const dt = new Date(Date.now() - i * 86400000).toISOString().slice(0, 10);
          const cand = await fetchCurrencyTag(dt).catch(() => null);
          if (cand && cand.pkr) { prev = cand; if (Math.abs(cand.pkr - latest.pkr) > 1e-6) break; }
        }
        const pct = (c, p) => (p && p > 0) ? ((c - p) / p) * 100 : null;
        const pkrC = latest.pkr, pkrP = prev ? prev.pkr : null;
        setQuoteCard('k-usd', 'Rs ' + pkrC.toFixed(2), pct(pkrC, pkrP));
        if (latest.gbp) setQuoteCard('k-gbp', 'Rs ' + (pkrC / latest.gbp).toFixed(2), prev && prev.gbp ? pct(pkrC / latest.gbp, pkrP / prev.gbp) : null);
        if (latest.aed) setQuoteCard('k-aed', 'Rs ' + (pkrC / latest.aed).toFixed(2), prev && prev.aed ? pct(pkrC / latest.aed, pkrP / prev.aed) : null);
        if (latest.sar) setQuoteCard('k-sar', 'Rs ' + (pkrC / latest.sar).toFixed(2), prev && prev.sar ? pct(pkrC / latest.sar, pkrP / prev.sar) : null);
        if (latest.inr) setQuoteCard('k-inr', 'Rs ' + (pkrC / latest.inr).toFixed(2), prev && prev.inr ? pct(pkrC / latest.inr, pkrP / prev.inr) : null);
        if (latest.xau) {
          const gC = (1 / latest.xau) * 0.375 * pkrC;
          const gP = prev && prev.xau ? (1 / prev.xau) * 0.375 * pkrP : null;
          setQuoteCard('k-gold', 'Rs ' + Math.round(gC).toLocaleString(), pct(gC, gP));
        }
      } catch (_) {}
    }
    syncLiveMarkets();
    setInterval(syncLiveMarkets, 300000);
  </script>
</body>
</html>"""


def main():
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    market = json.loads(MARKET_FILE.read_text(encoding="utf-8")) if MARKET_FILE.exists() else {}
    sync_static_assets(market)
    generate_pwa_assets()

    news_stories, mag_stories = load_separated_content()
    if not news_stories:
        news_stories = [{
            "slug": "edition-warming-up", "url": "/story/edition-warming-up/", "desk": "WIRE", "platform": "",
            "region": "Islamabad", "cities": ["Islamabad"], "date": "", "title_en": "Edition warming up",
            "title_ur": "ایڈیشن تیار ہو رہا ہے", "summary_en": "Live dispatches populate automatically.",
            "summary_ur": "لائیو خبریں خودکار طریقے سے شائع ہوتی ہیں۔", "body_en": "Live dispatches populate automatically.",
            "body_ur": "لائیو خبریں خودکار طریقے سے شائع ہوتی ہیں۔", "has_ur": True, "source_name": "INDUSVALE",
            "image_url": "", "image_is_ai": False, "image_note": "", "magazine_type": "", "magazine_week": "",
            "manual": False, "read_min": 2,
        }]

    all_stories = news_stories + mag_stories
    write_story_pages(all_stories, market)
    manifest = write_archive_index_and_shards(news_stories)

    front_feed = news_stories[:FRONT_PAGE_LIMIT]
    top_stories = front_feed[:7]
    lower_stories = front_feed[7:]

    top_grid_html = "\n".join(render_card(s, is_lead=(i == 0)) for i, s in enumerate(top_stories))
    lower_grid_html = "\n".join(render_card(s, is_lead=False) for s in lower_stories)

    weekly_groups = {}
    special_features = []
    for s in mag_stories:
        wk = s.get("magazine_week")
        if wk:
            weekly_groups.setdefault(wk, []).append(s)
        else:
            special_features.append(s)

    mag_blocks = []
    for wk in sorted(weekly_groups.keys(), reverse=True):
        cards = "\n".join(render_card(s, is_lead=False) for s in weekly_groups[wk])
        mag_blocks.append(f"""
      <div class="mag-issue-box">
        <div class="band-head">
          <div>
            <span class="band-kicker mono">DAILY INDUSVALE WEEKLY MAGAZINE · {html.escape(wk)}</span>
            <h3 class="band-title">Weekly Digest · Kashmir Business Tycoon Biography · Kashmir Heritage &amp; Tourism</h3>
          </div>
          <span class="band-rule"></span>
        </div>
        <div class="full-grid">{cards}</div>
      </div>""")

    if special_features:
        cards = "\n".join(render_card(s, is_lead=False) for s in special_features)
        mag_blocks.append(f"""
      <div class="mag-issue-box">
        <div class="band-head">
          <div>
            <span class="band-kicker mono">DAILY INDUSVALE · ARCHIVE</span>
            <h3 class="band-title">Editorial Specials &amp; Long-Form Dispatches</h3>
          </div>
          <span class="band-rule"></span>
        </div>
        <div class="full-grid">{cards}</div>
      </div>""")

    mag_html = "\n".join(mag_blocks) if mag_blocks else '<div class="empty-global"><p>Weekly Magazine issue is being prepared.</p></div>'

    lower_section_html = f"""
      <section class="band" id="lower-band">
        <div class="band-head">
          <div>
            <span class="band-kicker mono">GLOBAL, MARKETS &amp; SOCIAL EDITION</span>
            <h3 class="band-title">Across the Wire</h3>
          </div>
          <span class="band-rule"></span>
        </div>
        <div class="full-grid" id="lower-grid">{lower_grid_html}</div>
      </section>"""

    rail_source = [s for s in news_stories if s["desk"] == "SOCIAL"][:6]
    if len(rail_source) < 6:
        for s in news_stories:
            if s not in rail_source:
                rail_source.append(s)
            if len(rail_source) >= 6:
                break
    rail_html = "".join(
        f'<li class="rail-item"><a href="{html.escape(s["url"])}"><span class="rail-desk">{html.escape(s["platform"] or s["desk"])}</span>'
        f'<span class="en">{html.escape(s["title_en"])}</span>'
        f'<span class="{"ur rtl-ur" if s.get("has_ur") else "ur"}" {"dir=rtl" if s.get("has_ur") else ""}>{html.escape(s["title_ur"])}</span></a></li>'
        for s in rail_source
    )

    pulse_chips_html = "".join(f'<button class="pulse-chip" type="button" data-jump-city="{html.escape(c)}">{html.escape(c)}</button>' for c in PULSE_CITIES)
    city_options_html = "\n".join(f'<option value="{html.escape(val)}">{html.escape(label)}</option>' for val, _, _, label, _, _ in CITIES)
    city_meta_js = json.dumps({val: {"lat": lat, "lon": lon, "label": label, "tz": tz, "keywords": kw} for val, lat, lon, label, tz, kw in CITIES})

    ticker_text = "  •  ".join([
        f"USD/PKR {fmt_num(market.get('usd_pkr'), 2)}{delta_text('usd_pkr', market)}",
        f"GBP/PKR {fmt_num(market.get('gbp_pkr'), 2)}{delta_text('gbp_pkr', market)}",
        f"AED/PKR {fmt_num(market.get('aed_pkr'), 2)}{delta_text('aed_pkr', market)}",
        f"SAR/PKR {fmt_num(market.get('sar_pkr'), 2)}{delta_text('sar_pkr', market)}",
        f"GOLD/TOLA PKR {fmt_num(market.get('gold_pkr_tola'), 0)}{delta_text('gold_pkr_tola', market)}",
        f"WTI ${fmt_num(market.get('wti_usd'), 2)}{delta_text('wti_usd', market)}",
        f"BRENT ${fmt_num(market.get('brent_usd'), 2)}{delta_text('brent_usd', market)}",
        f"KSE-100 {fmt_num(market.get('kse100'), 2)}{delta_text('kse100', market)}",
        f"PETROL PKR {fmt_num(market.get('petrol_pkr'), 2)}{delta_text('petrol_pkr', market)}",
    ])

    page = HOME_TEMPLATE
    for k, v in {
        "__FAVICON__": FAVICON_URI, "__LOGO_SVG__": LOGO_SVG, "__TICKER__": html.escape(ticker_text),
        "__CITY_OPTIONS__": city_options_html,
        "__USD__": fmt_num(market.get("usd_pkr"), 2), "__USD_D__": delta_badge("usd_pkr", market),
        "__GBP__": fmt_num(market.get("gbp_pkr"), 2), "__GBP_D__": delta_badge("gbp_pkr", market),
        "__AED__": fmt_num(market.get("aed_pkr"), 2), "__AED_D__": delta_badge("aed_pkr", market),
        "__SAR__": fmt_num(market.get("sar_pkr"), 2), "__SAR_D__": delta_badge("sar_pkr", market),
        "__GOLD__": fmt_num(market.get("gold_pkr_tola"), 0), "__GOLD_D__": delta_badge("gold_pkr_tola", market),
        "__WTI__": fmt_num(market.get("wti_usd"), 2), "__WTI_D__": delta_badge("wti_usd", market),
        "__KSE__": fmt_num(market.get("kse100"), 2), "__KSE_D__": delta_badge("kse100", market),
        "__BRENT__": fmt_num(market.get("brent_usd"), 2), "__BRENT_D__": delta_badge("brent_usd", market),
        "__PETROL__": fmt_num(market.get("petrol_pkr"), 2), "__PETROL_D__": delta_badge("petrol_pkr", market),
        "__INR__": fmt_num(market.get("inr_pkr"), 2), "__INR_D__": delta_badge("inr_pkr", market),
        "__UPDATED_AT__": html.escape(str(market.get("updated_at", ""))),
        "__TOTAL_STORIES__": str(len(all_stories)),
        "__TOP_GRID__": top_grid_html, "__RAIL_HTML__": rail_html, "__PULSE_CHIPS__": pulse_chips_html,
        "__MAGAZINE_HTML__": mag_html, "__LOWER_SECTION__": lower_section_html,
        "__CITY_META_JS__": city_meta_js, "__ARCHIVE_MANIFEST_JS__": json.dumps(manifest),
        "__ENDPOINT_JS__": json.dumps(SIGNUP_ENDPOINT),
    }.items():
        page = page.replace(k, v)

    (DIST_DIR / "index.html").write_text(page, encoding="utf-8")
    ur_ok = sum(1 for s in all_stories if s["has_ur"])
    img_ok = sum(1 for s in all_stories if s["image_url"])
    print(f"Built dist/index.html + PWA (manifest/sw/icons) | news={len(news_stories)} | magazine={len(mag_stories)} | urdu={ur_ok}/{len(all_stories)} | images={img_ok}/{len(all_stories)} | endpoint={bool(SIGNUP_ENDPOINT)}")


if __name__ == "__main__":
    main()
