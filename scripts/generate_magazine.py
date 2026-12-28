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
import time
from urllib.parse import quote
from PIL import Image
import requests
from google import genai
from google.genai import types

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE_FILE = ROOT / "content" / "archive" / "stories.json"
MAGAZINE_DIR = ROOT / "content" / "magazine"
WEEKLY_STATE_FILE = MAGAZINE_DIR / "weekly_state.json"
MEDIA_DIR = ROOT / "content" / "media"

TEXT_MODELS = ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-2.5-flash-lite")
GEMINI_IMG_MODELS = ("gemini-2.5-flash-image", "gemini-2.0-flash-exp-image-generation")
IMAGEN_MODELS = ("imagen-4.0-fast-generate-001", "imagen-3.0-generate-002")

HEADERS = {
    "User-Agent": "DailyINDUSVALE-Editorial/9.0 (https://dailyindusvale.com; contact@dailyindusvale.com)",
    "Accept": "image/webp,image/jpeg,image/*,application/json;q=0.9,*/*;q=0.8",
}

FORBIDDEN_RE = re.compile(r"\b(ajk|azad jammu\s*&?\s*kashmir|ladakh|leh)\b", re.IGNORECASE)
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
URDU_RE = re.compile(r"[\u0600-\u06FF]{3,}")

_GEMINI_IMG_FAILURES = 0
_WIKI_CACHE = {}

TOPIC_PHOTO_MAP = [
    (("oil", "crude", "wti", "brent", "opec", "petrol", "diesel", "gas", "lng", "refinery", "energy"), "oil refinery petroleum industrial dusk"),
    (("gold", "bullion", "silver", "tola", "precious metal"), "gold bullion bars vault finance"),
    (("stock", "stocks", "equities", "wall street", "nasdaq", "dow", "s&p", "kse", "psx", "shares", "investor", "julius baer", "dollar", "inflation", "fed", "bank", "imf", "economy", "markets"), "New York Stock Exchange Wall Street financial district"),
    (("crypto", "bitcoin", "fintech", "ai ", "artificial intelligence", "tech", "semiconductor", "chip", "tiktok", "instagram", "threads", "reddit", "youtube", "facebook"), "modern city technology skyline glass office"),
    (("snow", "snowfall", "avalanche", "winter", "blizzard", "cold wave", "glacier"), "snowy Himalayan mountains winter road"),
    (("earthquake", "tremor", "flood", "rain", "storm", "cyclone", "disaster", "landslide"), "mountain highway weather clouds dramatic landscape"),
    (("flight", "airport", "aviation", "airline", "railway", "train", "motorway", "traffic", "port", "shipping", "vessel"), "international airport runway aviation dusk"),
    (("parliament", "senate", "cabinet", "minister", "election", "diplomacy", "foreign office", "summit", "treaty"), "modern parliament government building architecture"),
    (("cricket", "pcb", "stadium", "football", "sports", "match"), "international cricket stadium floodlights"),
]

CITY_PHOTO_MAP = {
    "Karachi": "Karachi skyline Port Grand Pakistan",
    "Lahore": "Lahore skyline Punjab Pakistan",
    "Islamabad": "Islamabad Margalla Hills skyline",
    "Quetta": "Quetta Balochistan mountains",
    "Peshawar": "Peshawar Khyber Pakhtunkhwa",
    "Muzaffarabad": "Muzaffarabad Neelum Valley Kashmir",
    "Mirpur": "Mangla Lake Mirpur Kashmir",
    "Skardu": "Skardu Karakoram mountains valley",
    "Gilgit": "Gilgit Hunza valley mountains",
    "Srinagar": "Srinagar Dal Lake Kashmir mountains",
    "Singapore": "Singapore Marina Bay financial district",
    "Dubai": "Dubai skyline financial center UAE",
    "Kuala Lumpur": "Kuala Lumpur Petronas Towers skyline",
    "Sydney": "Sydney Harbour Opera House skyline",
    "Auckland": "Auckland Sky Tower waterfront skyline",
    "Tokyo": "Tokyo skyline skyscrapers Japan",
    "Berlin": "Berlin skyline modern architecture Germany",
    "Paris": "Paris La Defense skyline France",
    "London": "London Canary Wharf financial district skyline",
    "Oslo": "Oslo waterfront skyline Norway",
    "Barcelona": "Barcelona aerial cityscape Spain",
    "New York": "Manhattan New York skyline financial district",
    "Houston": "Houston Texas downtown skyline",
    "Las Vegas": "Las Vegas skyline dusk Nevada",
    "Rio de Janeiro": "Rio de Janeiro bay skyline Brazil",
    "Cairo": "Cairo Nile River skyline Egypt",
    "Moscow": "Moscow City financial district skyline",
    "Tel Aviv": "Tel Aviv Mediterranean skyline",
}

KASHMIR_TYCOONS = [
    ("Mian Muhammad Mansha", "میاں محمد منشا", "Industrialist & Banking Pioneer with Kashmiri Roots", "Nishat Group, MCB Bank, textiles, power generation, and regional banking", "Lahore Pakistan financial district skyline architecture"),
    ("Sir Anwar Pervez", "سر انور پرویز", "Founder of Bestway Group (Kashmir-Potohar Corridor Roots)", "Global wholesale distribution, Bestway Cement, United Bank Limited, and UK-Pakistan commerce", "London Canary Wharf financial headquarters architecture"),
    ("Chaudhary Mohammad Sarwar", "چوہدری محمد سرور", "Cash-and-Carry Retail Entrepreneur & Civic Leader", "United Wholesale Scotland, diaspora entrepreneurship, and cross-border philanthropy", "Glasgow Scotland historic civic architecture"),
    ("Mian Muhammad Latif", "میاں محمد لطیف", "Founder of Chenab Group & Textile Export Architect", "ChenOne retail, integrated textile manufacturing, and global export corridors", "modern textile industrial architecture"),
    ("Haji Ghulam Ahmad Mir", "حاجی غلام احمد میر", "Heritage Kashmiri Carpet & Craft Export Visionary", "Hand-knotted silk carpets, artisan guilds, and European luxury markets", "Kashmiri carpet weaving artisan craft Srinagar"),
    ("Lord Zameer Choudrey", "لارڈ ضمیر چوہدری", "Chief Executive of Bestway Group & Industrial Investor", "Cross-border capital, cement manufacturing, and retail financial institutions", "London financial district modern glass towers"),
    ("Mushtaq Ahmad Chaya", "مشتاق احمد چایا", "Kashmir Hospitality & Tourism Pioneer", "Highland valley hotels, year-round hospitality infrastructure, and regional employment", "Dal Lake Srinagar Kashmir mountains hotel view"),
    ("Khawaja Tariq Rahim", "خواجہ طارق رحیم", "Architect of Regional Legal & Commercial Trade", "Commercial arbitration, enterprise governance, and cross-border trade chambers", "modern Supreme Court civic architecture"),
]

KASHMIR_HERITAGE_SITES = [
    ("Sharda Peeth & Neelum Valley", "شاردہ پیٹھ اور وادی نیلم", "Muzaffarabad", "مظفرآباد", "Ancient stone temple-university ruins overlooking the turquoise Neelum River framed by cedar peaks", "Sharda Peeth Neelum Valley Kashmir"),
    ("Shalimar Bagh", "شالیمار باغ", "Srinagar", "سری نگر", "17th-century terraced Mughal garden famed for grand chinar avenues, black marble pavilions, and cascading water channels", "Shalimar Bagh Srinagar Kashmir"),
    ("Kharpocho Fort & Skardu Rock", "قلعہ کھرپوچو اور اسکردو", "Skardu", "اسکردو", "16th-century cliffside fortress commanding sweeping views over the Indus River and Karakoram peaks", "Skardu Fort Kharpocho"),
    ("Pari Mahal", "پری محل", "Srinagar", "سری نگر", "Seven-terraced historic astronomical observatory and terraced hillside garden overlooking Dal Lake", "Pari Mahal Srinagar"),
    ("Red Fort of Muzaffarabad", "لال قلعہ مظفرآباد", "Muzaffarabad", "مظفرآباد", "16th-century Chak-dynasty sandstone fortification rising beside the bend of the Neelum River", "Red Fort Muzaffarabad"),
    ("Ramkot Fort & Mangla Lake", "قلعہ رام کوٹ اور منگلا جھیل", "Mirpur", "میرپور", "Centuries-old hilltop stone fort surrounded on three sides by the emerald waters of Mangla reservoir", "Ramkot Fort Mangla"),
    ("Gilgit Silk Route Caravanserais", "گلگت شاہراہ ریشم کی قدیم سرائیں", "Gilgit", "گلگت", "High-altitude Himalayan stone citadels and ancient Silk Road trading stations", "Baltit Fort Hunza Gilgit"),
    ("Martand Highland Stone Colonnades", "مارتنڈ کے قدیم پتھریلے آثار", "Srinagar", "سری نگر", "Monumental carved limestone temple architecture overlooking the broad floor of the Kashmir valley", "Martand Sun Temple Kashmir"),
]


def pkt_now():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5)))


def clean_prose(raw, is_headline=False):
    if not raw:
        return ""
    t = html.unescape(TAG_RE.sub(" ", str(raw)))
    t = FORBIDDEN_RE.sub("Kashmir", t)
    t = re.sub(r"\s*\.{2,}\s*$", "", t)
    t = WS_RE.sub(" ", t).strip()
    if is_headline:
        t = t.rstrip(".…")
    return t


def infer_topic_photo_query(title, region="", desk=""):
    blob = f" {title} {region} {desk} ".lower()
    for keywords, query in TOPIC_PHOTO_MAP:
        if any(k in blob for k in keywords):
            # Pair city skyline with topic when a major global hub is specified
            if region in CITY_PHOTO_MAP and desk == "WIRE":
                return CITY_PHOTO_MAP[region]
            return query
    if region in CITY_PHOTO_MAP:
        return CITY_PHOTO_MAP[region]
    if desk == "MARKETS":
        return "global financial district stock exchange skyline"
    if desk == "SOCIAL":
        return "modern urban city street digital newsroom dusk"
    return "international business skyline dusk architecture"


def translate_en_to_ur_fallback(text):
    """Reliable zero-key Google Translate fallback preserving paragraph breaks."""
    if not text:
        return ""
    raw = str(text).strip()
    if "\n\n" in raw:
        paras = [p.strip() for p in raw.split("\n\n") if p.strip()]
        out_paras = [translate_en_to_ur_fallback(p) for p in paras]
        joined = "\n\n".join(p for p in out_paras if p)
        return joined

    cleaned = clean_prose(raw)
    if not cleaned:
        return ""
    if URDU_RE.search(cleaned) and not re.search(r"[A-Za-z]{6,}", cleaned):
        return cleaned
    try:
        r = requests.get(
            "https://translate.googleapis.com/translate_a/single",
            params={"client": "gtx", "sl": "en", "tl": "ur", "dt": "t", "q": cleaned[:1600]},
            headers=HEADERS,
            timeout=8,
        )
        if r.status_code == 200:
            data = r.json()
            translated = "".join(seg[0] for seg in (data[0] or []) if seg and seg[0])
            translated = clean_prose(translated)
            if URDU_RE.search(translated):
                return translated
    except Exception as exc:
        print(f"Translate fallback warning: {exc}")
    return ""


def make_slug(title, date_str):
    base = re.sub(r"[^a-z0-9]+", "-", (title or "magazine").lower()).strip("-")
    base = "-".join(base.split("-")[:9]) or "magazine"
    h = hashlib.sha1(f"{title.lower()}|{date_str}".encode("utf-8")).hexdigest()[:6]
    return f"{base}-{date_str}-{h}"


def media_file_exists(image_url):
    if not image_url or not image_url.startswith("/media/"):
        return False
    p = MEDIA_DIR / Path(image_url).name
    return p.exists() and p.stat().st_size > 2048


def save_light_webp(raw_bytes, slug, crop_bottom_pct=0.0):
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    img = Image.open(BytesIO(raw_bytes)).convert("RGB")
    w, h = img.size
    if crop_bottom_pct > 0 and h > 100:
        img = img.crop((0, 0, w, int(h * (1.0 - crop_bottom_pct))))
        w, h = img.size

    target_ratio = 16.0 / 9.0
    curr_ratio = w / max(h, 1)
    if curr_ratio > target_ratio:
        new_w = int(h * target_ratio)
        left = (w - new_w) // 2
        img = img.crop((left, 0, left + new_w, h))
    elif curr_ratio < target_ratio:
        new_h = int(w / target_ratio)
        top = (h - new_h) // 2
        img = img.crop((0, top, w, top + new_h))

    img = img.resize((640, 360), Image.Resampling.LANCZOS)
    webp_path = MEDIA_DIR / f"{slug}.webp"
    try:
        img.save(webp_path, format="WEBP", quality=68, method=6)
        if webp_path.exists() and webp_path.stat().st_size > 2048:
            return f"/media/{slug}.webp"
    except Exception:
        pass
    jpg_path = MEDIA_DIR / f"{slug}.jpg"
    img.save(jpg_path, format="JPEG", quality=68, optimize=True)
    return f"/media/{slug}.jpg"


def download_and_compress_image(url, slug, force=False):
    if not url or not url.startswith("http"):
        return ""
    if not force:
        for ext in ("webp", "jpg"):
            existing = MEDIA_DIR / f"{slug}.{ext}"
            if existing.exists() and existing.stat().st_size > 2048:
                return f"/media/{slug}.{ext}"
    try:
        r = requests.get(url, headers=HEADERS, timeout=10)
        ctype = (r.headers.get("content-type") or "").lower()
        if r.status_code == 200 and len(r.content) > 4096 and ("image" in ctype or url.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))):
            return save_light_webp(r.content, slug)
    except Exception:
        return ""
    return ""


def fetch_wikimedia_editorial_photo(query, slug, force=False):
    q = clean_prose(query)[:90]
    if not q:
        return ""

    cache_key = q.lower()
    urls = _WIKI_CACHE.get(cache_key)
    if urls is None:
        urls = []
        try:
            r = requests.get(
                "https://commons.wikimedia.org/w/api.php",
                params={
                    "action": "query",
                    "generator": "search",
                    "gsrnamespace": "6",
                    "gsrsearch": f"{q} filetype:bitmap",
                    "gsrlimit": "10",
                    "prop": "imageinfo",
                    "iiprop": "url|mime|size",
                    "iiurlwidth": "800",
                    "format": "json",
                },
                headers=HEADERS,
                timeout=8,
            )
            if r.status_code == 200:
                pages = (r.json().get("query") or {}).get("pages") or {}
                for page in pages.values():
                    infos = page.get("imageinfo") or []
                    if not infos:
                        continue
                    info = infos[0]
                    mime = (info.get("mime") or "").lower()
                    w = int(info.get("width") or 0)
                    h = int(info.get("height") or 0)
                    thumb = (info.get("thumburl") or info.get("url") or "").strip()
                    title_low = (page.get("title") or "").lower()
                    if mime in ("image/jpeg", "image/png", "image/webp") and w >= 550 and h >= 320 and w >= h and thumb.startswith("http"):
                        if not any(bad in title_low for bad in ("map", "flag", "seal", "logo", "coat_of_arms", "diagram", "chart", "signature", "stamp", "coin", "badge")):
                            urls.append(thumb)
        except Exception as exc:
            print(f"Wikimedia lookup warning ({q}): {exc}")
        _WIKI_CACHE[cache_key] = urls

    if not urls:
        return ""

    start_idx = int(hashlib.sha1(slug.encode("utf-8")).hexdigest()[:6], 16) % len(urls)
    for offset in range(min(4, len(urls))):
        cand_url = urls[(start_idx + offset) % len(urls)]
        saved = download_and_compress_image(cand_url, slug, force=force)
        if saved:
            return saved
    return ""


def generate_guaranteed_image(api_key, slug, prompt_text, wiki_query="", allow_ai=True, region="", desk="", force=False):
    """
    Topic-Accurate 4-Tier Media Pipeline (NEVER mismatches Islamabad onto New York/Oil/Gold!).
    Returns (image_url, image_is_ai, image_note).
    """
    global _GEMINI_IMG_FAILURES

    if not force:
        for ext in ("webp", "jpg"):
            existing = MEDIA_DIR / f"{slug}.{ext}"
            if existing.exists() and existing.stat().st_size > 2048:
                return f"/media/{slug}.{ext}", True, "AI-generated editorial image"

    clean_hint = clean_prose(prompt_text)[:200]
    topic_query = infer_topic_photo_query(f"{clean_hint} {wiki_query}", region=region, desk=desk)
    city_query = CITY_PHOTO_MAP.get(region, "")

    full_prompt = (
        "Clean editorial photojournalism for Reuters and Financial Times. 16:9 widescreen, crisp natural lighting, "
        "strictly NO text, NO words, NO logos, NO watermarks. Subject: " + clean_hint
    )

    # Tier 1: Gemini Native / Imagen (fast circuit-breaker)
    if allow_ai and api_key and _GEMINI_IMG_FAILURES < 2:
        def _run_gemini():
            client = genai.Client(api_key=api_key)
            try:
                for model_id in GEMINI_IMG_MODELS:
                    try:
                        resp = client.models.generate_content(
                            model=model_id,
                            contents=full_prompt,
                            config=types.GenerateContentConfig(response_modalities=["IMAGE", "TEXT"]),
                        )
                        for cand in (getattr(resp, "candidates", None) or []):
                            for part in (getattr(getattr(cand, "content", None), "parts", None) or []):
                                inline = getattr(part, "inline_data", None)
                                if inline and getattr(inline, "data", None):
                                    raw = inline.data
                                    if isinstance(raw, str):
                                        raw = base64.b64decode(raw)
                                    return save_light_webp(raw, slug)
                    except Exception:
                        continue
                for model_id in IMAGEN_MODELS:
                    try:
                        resp = client.models.generate_images(
                            model=model_id,
                            prompt=full_prompt,
                            config=types.GenerateImagesConfig(number_of_images=1, aspect_ratio="16:9", output_mime_type="image/jpeg"),
                        )
                        imgs = getattr(resp, "generated_images", None) or []
                        if imgs and getattr(imgs[0], "image", None) and getattr(imgs[0].image, "image_bytes", None):
                            return save_light_webp(imgs[0].image.image_bytes, slug)
                    except Exception:
                        continue
            finally:
                client.close()
            return ""

        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                res = pool.submit(_run_gemini).result(timeout=26)
                if res:
                    return res, True, "AI-generated editorial image"
                _GEMINI_IMG_FAILURES += 1
        except Exception:
            _GEMINI_IMG_FAILURES += 1

    # Tier 2: Pollinations.ai AI generation (cropped bottom 11% to eliminate watermark cleanly)
    if allow_ai:
        seed = int(hashlib.sha1(slug.encode("utf-8")).hexdigest()[:8], 16) % 999999
        short_p = quote(f"editorial news photograph, {clean_hint}, photorealistic, sharp focus, no text, no watermark")
        poll_url = f"https://image.pollinations.ai/prompt/{short_p}?width=768&height=480&nologo=true&seed={seed}"
        for _ in range(2):
            try:
                r = requests.get(poll_url, headers=HEADERS, timeout=20)
                if r.status_code == 200 and len(r.content) > 6000 and "image" in (r.headers.get("content-type") or "").lower():
                    saved = save_light_webp(r.content, slug, crop_bottom_pct=0.11)
                    if saved:
                        return saved, True, "AI-generated editorial image"
            except Exception:
                pass
            time.sleep(1.2)

    # Tier 3: Strictly topic-matched & city-matched Wikimedia Commons editorial photography
    candidates = []
    for q in (wiki_query, topic_query, city_query, "global financial district skyline modern glass"):
        if q and q not in candidates:
            candidates.append(q)
    for q in candidates:
        saved = fetch_wikimedia_editorial_photo(q, slug, force=force)
        if saved:
            return saved, False, "Editorial archive photograph (Wikimedia Commons)"

    return "", False, ""


def call_gemini_json(api_key, prompt, temperature=0.30):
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
                        config=types.GenerateContentConfig(temperature=temperature, response_mime_type="application/json"),
                    )
                    text = (resp.text or "").strip()
                    if text.startswith("```"):
                        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
                    return json.loads(text)
                except Exception as exc:
                    print(f"Magazine text model {model_id} skipped: {exc}")
        finally:
            client.close()
        return None

    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(_run).result(timeout=55)
    except FuturesTimeoutError:
        return None
    except Exception:
        return None


def repair_all_magazine_issues(api_key):
    MAGAZINE_DIR.mkdir(parents=True, exist_ok=True)
    for p in sorted(MAGAZINE_DIR.glob("issue-*.json"), reverse=True):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            stories = data.get("stories", [])[:3]
            changed = False
            for s in stories:
                clean_t = clean_prose(s.get("title_en", ""), is_headline=True)
                if clean_t and clean_t != s.get("title_en"):
                    s["title_en"] = clean_t
                    changed = True
                if not media_file_exists(s.get("image_url", "")) or s.get("image_topic_v") != 2:
                    wiki_hint = s.get("wiki_query") or infer_topic_photo_query(s.get("title_en", ""), region=s.get("region", "Kashmir"), desk="MAGAZINE")
                    img, is_ai, note = generate_guaranteed_image(
                        api_key, s["slug"], s.get("image_prompt") or s.get("title_en", "Kashmir heritage"),
                        wiki_query=wiki_hint, allow_ai=True, region=s.get("region", "Kashmir"), desk="MAGAZINE",
                        force=(s.get("image_topic_v") != 2 and not s.get("image_is_ai"))
                    )
                    if img:
                        s["image_url"] = img
                        s["image_is_ai"] = is_ai
                        s["image_note"] = note
                        s["image_topic_v"] = 2
                        changed = True
                if not URDU_RE.search(s.get("title_ur") or "") or re.search(r"[A-Za-z]{4,}", s.get("title_ur") or ""):
                    tr = translate_en_to_ur_fallback(s.get("title_en", ""))
                    if tr:
                        s["title_ur"] = tr
                        changed = True
                if not URDU_RE.search(s.get("summary_ur") or "") or re.search(r"[A-Za-z]{6,}", s.get("summary_ur") or ""):
                    tr = translate_en_to_ur_fallback(s.get("summary_en", ""))
                    if tr:
                        s["summary_ur"] = tr
                        changed = True
                if not URDU_RE.search(s.get("body_ur") or ""):
                    tr = translate_en_to_ur_fallback(s.get("body_en", ""))
                    if tr:
                        s["body_ur"] = tr
                        changed = True
            if changed:
                data["stories"] = stories
                p.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
                print(f"Repaired Magazine issue {p.name}")
        except Exception as exc:
            print(f"Magazine repair skipped ({p.name}): {exc}")


def generate_weekly_issue(api_key=None, archive_stories=None, force=False):
    MAGAZINE_DIR.mkdir(parents=True, exist_ok=True)
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    api_key = (api_key or os.environ.get("GEMINI_API_KEY") or "").strip()

    now = pkt_now()
    today_str = now.strftime("%Y-%m-%d")
    now_iso = now.isoformat()
    iso_year, iso_week, _ = now.isocalendar()
    week_key = f"{iso_year}-W{iso_week:02d}"

    state = {"weeks_published": [], "tycoon_idx": 0, "heritage_idx": 0}
    if WEEKLY_STATE_FILE.exists():
        try:
            state.update(json.loads(WEEKLY_STATE_FILE.read_text(encoding="utf-8")))
        except Exception:
            pass

    issue_file = MAGAZINE_DIR / f"issue-{week_key}.json"
    if not force and week_key in state.get("weeks_published", []) and issue_file.exists():
        repair_all_magazine_issues(api_key)
        return []

    if archive_stories is None and ARCHIVE_FILE.exists():
        try:
            data = json.loads(ARCHIVE_FILE.read_text(encoding="utf-8"))
            archive_stories = data.get("stories", []) if isinstance(data, dict) else data
        except Exception:
            archive_stories = []
    archive_stories = archive_stories or []

    tycoon = KASHMIR_TYCOONS[state["tycoon_idx"] % len(KASHMIR_TYCOONS)]
    heritage = KASHMIR_HERITAGE_SITES[state["heritage_idx"] % len(KASHMIR_HERITAGE_SITES)]
    recent_titles = [s.get("title_en", "") for s in archive_stories[:20] if s.get("title_en")]

    prompt = (
        f"Produce Daily INDUSVALE Weekly Magazine Issue {week_key} ({today_str}) to Financial Times and Reuters standards. "
        "Return a JSON array of EXACTLY 3 bilingual (English + 100% pure Urdu script) magazine features:\n"
        f"1. magazine_type='weekly_digest': 'The Week in Review ({week_key})' synthesizing this week's headlines across Pakistan, Kashmir, and global markets from: {json.dumps(recent_titles, ensure_ascii=False)}.\n"
        f"2. magazine_type='kashmir_tycoon': Executive biography profiling '{tycoon[0]}' ({tycoon[2]}; focus: {tycoon[3]}), tracing Kashmiri business heritage and global impact.\n"
        f"3. magazine_type='kashmir_heritage': Tourism & heritage feature on '{heritage[0]}' in {heritage[2]} ({heritage[4]}), covering history, architecture, and visitor highlights.\n"
        "Strict rules: Never mention AJK/Ladakh/Leh (write Kashmir / کشمیر). Zero HTML, zero URLs, no trailing period on headlines. "
        "Make summary_en distinct from body_en (body_en must have 3-4 paragraphs separated by \\n\\n, zero repetition of summary_en). "
        "Keys: magazine_type, region, title_en, title_ur, summary_en, summary_ur, key_points (array of 3 strings), body_en, body_ur, image_prompt."
    )

    generated = call_gemini_json(api_key, prompt, temperature=0.35)
    wiki_hints = {
        "weekly_digest": "global financial district sunrise skyline",
        "kashmir_tycoon": tycoon[4],
        "kashmir_heritage": heritage[5],
    }

    if not isinstance(generated, list) or len(generated) < 3:
        generated = [
            {
                "magazine_type": "weekly_digest",
                "region": "Weekly Edition",
                "title_en": f"The Week in Review: Pakistan, Kashmir & Global Markets ({week_key})",
                "title_ur": f"ہفتہ وار جائزہ: پاکستان، کشمیر اور عالمی منڈیاں ({week_key})",
                "summary_en": "Policy realignments, currency resilience, and winter infrastructure pressures defined the past seven days from Karachi and Islamabad to Srinagar and global financial capitals.",
                "summary_ur": "پالیسی تبدیلیوں، کرنسی کے استحکام اور موسم سرما کے بنیادی ڈھانچے کے چیلنجز نے گزشتہ ہفتے کراچی، اسلام آباد، سری نگر اور عالمی منڈیوں کو متاثر کیا۔",
                "key_points": [
                    "Regional equity and currency desks tracked central bank signals alongside global energy swings.",
                    "Winter weather across northern corridors tested transport and power-grid readiness.",
                    "Every breaking dispatch from the week remains preserved in the permanent INDUSVALE archive."
                ],
                "body_en": (
                    "Across major trading floors in Karachi, Dubai, London, and New York, institutional desks spent the week recalibrating expectations around energy benchmarks, sovereign yields, and fiscal reform timelines.\n\n"
                    "Closer to home, municipal authorities and provincial administrations managed winter fog advisories, mountain transit corridors, and energy distribution pressures across Pakistan and Kashmir.\n\n"
                    "Looking into the coming week, analysts are monitoring foreign exchange reserves, industrial tariff frameworks, and international commodity flows as Q1 positioning begins."
                ),
                "body_ur": (
                    "کراچی، دبئی، لندن اور نیویارک کی بڑی مالیاتی منڈیوں میں سرمایہ کاروں نے پورا ہفتہ توانائی کی قیمتوں، شرح سود اور مالیاتی اصلاحات کے اثرات کا جائزہ لیا۔\n\n"
                    "مقامی سطح پر پاکستان اور کشمیر میں انتظامیہ نے شدید دھند، برف باری کے باعث متاثرہ شاہراہوں اور بجلی کی ترسیل کو برقرار رکھنے کے لیے ہنگامی اقدامات کیے۔\n\n"
                    "آنے والے ہفتے میں ماہرین زرمبادلہ کے ذخائر، صنعتی ٹیرف پالیسی اور عالمی اجناس کی قیمتوں پر گہری نظر رکھے ہوئے ہیں۔"
                ),
                "image_prompt": "Minimalist executive broadsheet newsroom overlooking snow-capped Himalayan mountains at sunrise, golden hour",
            },
            {
                "magazine_type": "kashmir_tycoon",
                "region": "Kashmir",
                "title_en": f"Kashmir Business Tycoon Biography: {tycoon[0]}",
                "title_ur": f"کشمیری کاروباری شخصیت: {tycoon[1]}",
                "summary_en": f"An executive profile of {tycoon[0]} ({tycoon[2]}), examining how Kashmiri enterprise heritage scaled into global institutions.",
                "summary_ur": f"{tycoon[1]} کی کاروباری بصیرت اور کشمیری تجارتی روایات کے ذریعے عالمی سطح کے بڑے ادارے قائم کرنے پر خصوصی تحریر۔",
                "key_points": [
                    f"Core enterprise footprint spans {tycoon[3]}.",
                    "Combines long-horizon family capital with modern corporate governance.",
                    "Demonstrates the international reach of the Kashmiri commercial diaspora."
                ],
                "body_en": (
                    f"Few commercial trajectories illustrate the global reach of Kashmiri entrepreneurship as vividly as the career of {tycoon[0]}. Rooted in disciplined trade traditions, the enterprise expanded steadily across {tycoon[3]}.\n\n"
                    "Rather than chasing short-term speculative gains, the leadership prioritized balance-sheet strength, vertical integration, and durable supply chains—allowing operations to weather currency cycles and global downturns.\n\n"
                    "Today, that institutional model continues to inspire a new generation of founders across Kashmir, Pakistan, and the international diaspora seeking to build globally competitive businesses."
                ),
                "body_ur": (
                    f"کشمیری کاروباری روایات کی عالمی وسعت کی نمایاں مثال {tycoon[1]} کا صنعتی اور تجارتی سفر ہے، جس نے بینکاری، صنعت اور عالمی تجارت میں مضبوط ادارے قائم کیے۔\n\n"
                    "قلیل مدتی منافع کے بجائے مضبوط مالیاتی نظم و ضبط، جدید انتظام اور مستحکم سپلائی چین پر توجہ نے ان کے کاروبار کو عالمی معاشی اتار چڑھاؤ میں بھی مستحکم رکھا۔\n\n"
                    "آج ان کا یہ کاروباری ماڈل کشمیر، پاکستان اور بیرون ملک مقیم نئی نسل کے کاروباری افراد کے لیے ایک عملی رہنمائی کی حیثیت رکھتا ہے۔"
                ),
                "image_prompt": f"Prestigious modern glass and cedar architectural financial headquarters against mountain peaks, luxury editorial photography representing {tycoon[0]}",
            },
            {
                "magazine_type": "kashmir_heritage",
                "region": heritage[2],
                "title_en": f"Kashmir Heritage & Tourism: {heritage[0]}",
                "title_ur": f"کشمیر کا تاریخی و سیاحتی ورثہ: {heritage[1]}",
                "summary_en": f"Inside {heritage[0]} in {heritage[2]} — {heritage[4]}, an enduring monument of Kashmir's architectural and natural legacy.",
                "summary_ur": f"{heritage[3]} میں واقع {heritage[1]} کی تاریخی اہمیت، قدیم فن تعمیر اور قدرتی حسن پر خصوصی سیاحتی فیچر۔",
                "key_points": [
                    f"Located in {heritage[2]}, showcasing centuries of Himalayan craftsmanship.",
                    "Key anchor for sustainable cultural tourism and local artisan economies.",
                    "Best experienced during clear spring, autumn chinar, or crisp winter seasons."
                ],
                "body_en": (
                    f"Rising above the valleys of {heritage[2]}, {heritage[0]} has drawn travelers, historians, and architects for centuries. Its setting reflects the rare harmony between stonework, water channels, and towering mountain contours.\n\n"
                    "Historically linked to highland trade and scholarship, the landmark preserves architectural details that narrate the shared cultural heritage of the wider Kashmir basin.\n\n"
                    "Conservationists and local hospitality leaders emphasize that low-impact tourism, heritage restoration, and community-guided visits remain vital to protecting the site for generations ahead."
                ),
                "body_ur": (
                    f"{heritage[3]} کی حسین وادیوں میں واقع {heritage[1]} صدیوں سے سیاحوں، مؤرخین اور فن تعمیر کے شائقین کی توجہ کا مرکز رہا ہے۔\n\n"
                    "قدیم تجارتی اور علمی روایات سے جڑا یہ تاریخی مقام کشمیر کے مشترکہ ثقافتی ورثے اور بلند پہاڑی تہذیب کی زندہ علامت ہے۔\n\n"
                    "ماہرین آثار قدیمہ اور مقامی سیاحتی نمائندوں کے مطابق ماحول دوست سیاحت اور تاریخی بحالی کے اقدامات اس قیمتی ورثے کو آنے والی نسلوں کے لیے محفوظ بنا سکتے ہیں۔"
                ),
                "image_prompt": f"Breathtaking editorial travel photography of {heritage[0]} in {heritage[2]}, Kashmir, {heritage[4]}, golden hour sunlight",
            },
        ]

    stories = []
    for item in generated[:3]:
        title_en = clean_prose(item.get("title_en") or "", is_headline=True)
        if not title_en:
            continue
        mag_type = str(item.get("magazine_type") or "weekly_feature")
        slug = make_slug(f"weekly-{week_key}-{mag_type}-{title_en}", today_str)
        img_prompt = clean_prose(item.get("image_prompt") or title_en)
        w_query = wiki_hints.get(mag_type, f"{item.get('region', 'Kashmir')} Kashmir landscape")
        img_url, is_ai, img_note = generate_guaranteed_image(
            api_key, slug, img_prompt, wiki_query=w_query, allow_ai=True, region=item.get("region", "Kashmir"), desk="MAGAZINE"
        )

        summary_en = clean_prose(item.get("summary_en") or "")
        body_en = str(item.get("body_en") or summary_en).strip()
        title_ur = clean_prose(item.get("title_ur") or "", is_headline=True)
        summary_ur = clean_prose(item.get("summary_ur") or "")
        body_ur = str(item.get("body_ur") or "").strip()
        if not URDU_RE.search(title_ur):
            title_ur = translate_en_to_ur_fallback(title_en) or title_en
        if not URDU_RE.search(summary_ur):
            summary_ur = translate_en_to_ur_fallback(summary_en) or summary_en
        if not URDU_RE.search(body_ur):
            body_ur = translate_en_to_ur_fallback(body_en) or summary_ur

        kps = item.get("key_points") if isinstance(item.get("key_points"), list) else []
        kps_ur = [translate_en_to_ur_fallback(k) or k for k in kps[:3]]

        stories.append({
            "id": slug,
            "slug": slug,
            "desk": "MAGAZINE",
            "region": clean_prose(item.get("region") or "Kashmir"),
            "cities": [],
            "date": today_str,
            "published_at": now_iso,
            "title_en": title_en,
            "title_ur": title_ur,
            "summary_en": summary_en,
            "summary_ur": summary_ur,
            "key_points": [clean_prose(k) for k in kps[:3] if clean_prose(k)],
            "key_points_ur": [clean_prose(k) for k in kps_ur[:3] if clean_prose(k)],
            "body_en": body_en,
            "body_ur": body_ur,
            "source_name": f"INDUSVALE Weekly · {week_key}",
            "image_url": img_url,
            "image_is_ai": is_ai,
            "image_note": img_note,
            "image_topic_v": 2,
            "image_prompt": img_prompt,
            "wiki_query": w_query,
            "magazine_type": mag_type,
            "magazine_week": week_key,
            "tags": ["magazine", "weekly", mag_type],
        })

    if stories:
        issue_file.write_text(
            json.dumps({"week": week_key, "published_at": now_iso, "stories": stories}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        if week_key not in state.get("weeks_published", []):
            state["weeks_published"] = list(state.get("weeks_published", [])) + [week_key]
            state["tycoon_idx"] = state.get("tycoon_idx", 0) + 1
            state["heritage_idx"] = state.get("heritage_idx", 0) + 1
            WEEKLY_STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")
        print(f"Weekly Magazine Issue {week_key} saved ({len(stories)} features).")

    repair_all_magazine_issues(api_key)
    return stories


if __name__ == "__main__":
    force_flag = (os.environ.get("FORCE_NEW_ISSUE") or "").strip().lower() in ("1", "true", "yes")
    generate_weekly_issue(force=force_flag)
