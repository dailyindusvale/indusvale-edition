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
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "image/webp,image/jpeg,image/*,application/json;q=0.9,*/*;q=0.8",
}

FORBIDDEN_RE = re.compile(r"\b(ajk|azad jammu\s*&?\s*kashmir|ladakh|leh)\b", re.IGNORECASE)
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
URDU_RE = re.compile(r"[\u0600-\u06FF]{3,}")

KASHMIR_TYCOONS = [
    ("Mian Muhammad Mansha", "میاں محمد منشا", "Industrialist & Banking Pioneer with Kashmiri Roots", "Nishat Group, MCB Bank, textiles, power generation, and regional banking"),
    ("Sir Anwar Pervez", "سر انور پرویز", "Founder of Bestway Group (Kashmir-Potohar Corridor Roots)", "Global wholesale distribution, Bestway Cement, United Bank Limited, and UK-Pakistan commerce"),
    ("Chaudhary Mohammad Sarwar", "چوہدری محمد سرور", "Cash-and-Carry Retail Entrepreneur & Civic Leader", "United Wholesale Scotland, diaspora entrepreneurship, and cross-border philanthropy"),
    ("Mian Muhammad Latif", "میاں محمد لطیف", "Founder of Chenab Group & Textile Export Architect", "ChenOne retail, integrated textile manufacturing, and global export corridors"),
    ("Haji Ghulam Ahmad Mir", "حاجی غلام احمد میر", "Heritage Kashmiri Carpet & Craft Export Visionary", "Hand-knotted silk carpets, artisan guilds, and European luxury markets"),
    ("Lord Zameer Choudrey", "لارڈ ضمیر چوہدری", "Chief Executive of Bestway Group & Industrial Investor", "Cross-border capital, cement manufacturing, and retail financial institutions"),
    ("Mushtaq Ahmad Chaya", "مشتاق احمد چایا", "Kashmir Hospitality & Tourism Pioneer", "Highland valley hotels, year-round hospitality infrastructure, and regional employment"),
    ("Khawaja Tariq Rahim", "خواجہ طارق رحیم", "Architect of Regional Legal & Commercial Trade", "Commercial arbitration, enterprise governance, and cross-border trade chambers"),
]

KASHMIR_HERITAGE_SITES = [
    ("Sharda Peeth & Neelum Valley", "شاردہ پیٹھ اور وادی نیلم", "Muzaffarabad", "مظفرآباد", "Ancient stone temple-university ruins overlooking the turquoise Neelum River framed by cedar peaks"),
    ("Shalimar Bagh", "شالیمار باغ", "Srinagar", "سری نگر", "17th-century terraced Mughal garden famed for grand chinar avenues, black marble pavilions, and cascading water channels"),
    ("Kharpocho Fort & Skardu Rock", "قلعہ کھرپوچو اور اسکردو", "Skardu", "اسکردو", "16th-century cliffside fortress commanding sweeping views over the Indus River and Karakoram peaks"),
    ("Pari Mahal", "پری محل", "Srinagar", "سری نگر", "Seven-terraced historic astronomical observatory and terraced hillside garden overlooking Dal Lake"),
    ("Red Fort of Muzaffarabad", "لال قلعہ مظفرآباد", "Muzaffarabad", "مظفرآباد", "16th-century Chak-dynasty sandstone fortification rising beside the bend of the Neelum River"),
    ("Ramkot Fort & Mangla Lake", "قلعہ رام کوٹ اور منگلا جھیل", "Mirpur", "میرپور", "Centuries-old hilltop stone fort surrounded on three sides by the emerald waters of Mangla reservoir"),
    ("Gilgit Silk Route Caravanserais", "گلگت شاہراہ ریشم کی قدیم سرائیں", "Gilgit", "گلگت", "High-altitude Himalayan stone citadels and ancient Silk Road trading stations"),
    ("Martand Highland Stone Colonnades", "مارتنڈ کے قدیم پتھریلے آثار", "Srinagar", "سری نگر", "Monumental carved limestone temple architecture overlooking the broad floor of the Kashmir valley"),
]


def pkt_now():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5)))


def clean_prose(raw):
    if not raw:
        return ""
    t = html.unescape(TAG_RE.sub(" ", str(raw)))
    t = FORBIDDEN_RE.sub("Kashmir", t)
    return WS_RE.sub(" ", t).strip()


def translate_en_to_ur_fallback(text):
    """Reliable zero-key Google Translate fallback so Urdu NEVER remains in English."""
    text = clean_prose(text)
    if not text:
        return ""
    if URDU_RE.search(text) and not re.search(r"[A-Za-z]{6,}", text):
        return text
    try:
        r = requests.get(
            "https://translate.googleapis.com/translate_a/single",
            params={"client": "gtx", "sl": "en", "tl": "ur", "dt": "t", "q": text[:1800]},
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


def save_light_webp(raw_bytes, slug):
    """Compress editorial imagery to ultra-light ~18-30KB 768x432 WebP."""
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    img = Image.open(BytesIO(raw_bytes)).convert("RGB")
    img = img.resize((768, 432), Image.Resampling.LANCZOS)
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


def download_and_compress_image(url, slug):
    """Download a press photo and store locally as lightweight WebP."""
    if not url or not url.startswith("http"):
        return ""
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


def generate_editorial_image(api_key, slug, prompt_text):
    """3-Tier Bulletproof AI Image Generator: Gemini Native -> Imagen -> Pollinations.ai (all saved as ~25KB WebP)."""
    for ext in ("webp", "jpg"):
        existing = MEDIA_DIR / f"{slug}.{ext}"
        if existing.exists() and existing.stat().st_size > 2048:
            return f"/media/{slug}.{ext}"

    clean_hint = clean_prose(prompt_text)[:220]
    full_prompt = (
        "Minimalist editorial photojournalism for an international financial broadsheet and luxury travel magazine. "
        "16:9 widescreen, cinematic natural lighting, sharp focus, strictly NO text, NO words, NO logos, NO watermarks. "
        "Scene: " + clean_hint
    )

    if api_key:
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
                    except Exception as exc:
                        print(f"Gemini image {model_id} skipped ({slug}): {exc}")

                for model_id in IMAGEN_MODELS:
                    try:
                        resp = client.models.generate_images(
                            model=model_id,
                            prompt=full_prompt,
                            config=types.GenerateImagesConfig(
                                number_of_images=1,
                                aspect_ratio="16:9",
                                output_mime_type="image/jpeg",
                            ),
                        )
                        imgs = getattr(resp, "generated_images", None) or []
                        if imgs and getattr(imgs[0], "image", None) and getattr(imgs[0].image, "image_bytes", None):
                            return save_light_webp(imgs[0].image.image_bytes, slug)
                    except Exception as exc:
                        print(f"Imagen {model_id} skipped ({slug}): {exc}")
            finally:
                client.close()
            return ""

        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                res = pool.submit(_run_gemini).result(timeout=40)
                if res:
                    return res
        except Exception as exc:
            print(f"Gemini image tier failed ({slug}): {exc}")

    # Tier 3: Free Pollinations.ai editorial generator (zero-key fallback so images NEVER stay blank)
    try:
        seed = int(hashlib.sha1(slug.encode("utf-8")).hexdigest()[:8], 16) % 999999
        short_p = quote(f"editorial photograph, {clean_hint}, realistic, natural lighting, 16:9, no text, no watermark")
        poll_url = f"https://image.pollinations.ai/prompt/{short_p}?width=768&height=432&nologo=true&seed={seed}"
        r = requests.get(poll_url, headers=HEADERS, timeout=28)
        if r.status_code == 200 and len(r.content) > 6000 and "image" in (r.headers.get("content-type") or "").lower():
            return save_light_webp(r.content, slug)
    except Exception as exc:
        print(f"Pollinations fallback skipped ({slug}): {exc}")

    return ""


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
                    print(f"Magazine text model {model_id} skipped: {exc}")
        finally:
            client.close()
        return None

    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(_run).result(timeout=65)
    except FuturesTimeoutError:
        print("Magazine Gemini call timed out.")
        return None
    except Exception as exc:
        print(f"Magazine Gemini error: {exc}")
        return None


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
        # Backfill missing AI images or Urdu text on the current week's existing 3 cards
        try:
            existing_issue = json.loads(issue_file.read_text(encoding="utf-8"))
            stories = existing_issue.get("stories", [])[:3]
            changed = False
            for s in stories:
                if not s.get("image_url"):
                    img = generate_editorial_image(api_key, s["slug"], s.get("image_prompt") or s.get("title_en", "Kashmir heritage"))
                    if img:
                        s["image_url"] = img
                        s["image_is_ai"] = True
                        s["image_note"] = "AI-generated editorial image"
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
                existing_issue["stories"] = stories
                issue_file.write_text(json.dumps(existing_issue, indent=2, ensure_ascii=False), encoding="utf-8")
            return stories
        except Exception as exc:
            print(f"Existing weekly issue check warning: {exc}")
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
        f"You are producing Daily INDUSVALE Weekly Magazine Issue {week_key} ({today_str}). "
        "Return a JSON array of EXACTLY 3 bilingual (English + 100% pure Urdu script) magazine articles:\n"
        f"1. magazine_type='weekly_digest': 'The Week in Review ({week_key})' synthesizing this week's headlines across Pakistan, Kashmir, and global markets from: {json.dumps(recent_titles, ensure_ascii=False)}.\n"
        f"2. magazine_type='kashmir_tycoon': Executive biography profiling '{tycoon[0]}' ({tycoon[2]}; focus: {tycoon[3]}), tracing Kashmiri business heritage and global impact.\n"
        f"3. magazine_type='kashmir_heritage': Cultural & tourism feature on '{heritage[0]}' in {heritage[2]} ({heritage[4]}), covering history, architecture, and tourism.\n"
        "Strict rules:\n"
        "- Never mention AJK, Azad Jammu & Kashmir, Ladakh, or Leh; strictly write Kashmir (کشمیر).\n"
        "- Zero HTML tags, zero URLs. Write Urdu titles/summaries/bodies 100% in Urdu script (transliterate proper names to Urdu too).\n"
        "- Return JSON array of 3 objects with keys: magazine_type, region, title_en, title_ur, summary_en, summary_ur, body_en, body_ur, image_prompt."
    )

    generated = call_gemini_json(api_key, prompt, temperature=0.35)
    if not isinstance(generated, list) or len(generated) < 3:
        generated = [
            {
                "magazine_type": "weekly_digest",
                "region": "Weekly Edition",
                "title_en": f"The Week in Review: Pakistan, Kashmir & Global Markets ({week_key})",
                "title_ur": f"ہفتہ وار جائزہ: پاکستان، کشمیر اور عالمی منڈیاں ({week_key})",
                "summary_en": "Our weekly dossier connects the defining policy shifts, market movements, and regional dispatches across Pakistan, Kashmir, and global financial capitals.",
                "summary_ur": "ہمارا ہفتہ وار خصوصی شمارہ پاکستان، کشمیر اور عالمی مالیاتی مراکز کی اہم پالیسی تبدیلیوں، مارکیٹ کے رجحانات اور علاقائی خبروں کا جامع احاطہ کرتا ہے۔",
                "body_en": (
                    "Across the past seven days, economic desks and civic institutions navigated evolving currency benchmarks, energy pricing, and winter infrastructure demands from Karachi and Islamabad to Srinagar and Muzaffarabad. "
                    "Equity analysts monitored sector liquidity across commercial banks and energy producers while international crude and bullion movements shaped local pricing. "
                    "Daily INDUSVALE preserves every dispatch permanently so readers and researchers can examine regional momentum issue by issue."
                ),
                "body_ur": (
                    "گزشتہ سات دنوں کے دوران کراچی اور اسلام آباد سے لے کر سری نگر اور مظفرآباد تک معاشی ماہرین اور اداروں نے کرنسی، توانائی کی قیمتوں اور موسم سرما کے بنیادی ڈھانچے کے چیلنجز کا جائزہ لیا۔ "
                    "اسٹاک مارکیٹ کے تجزیہ کاروں نے بینکنگ اور توانائی کے شعبوں پر نظر رکھی جبکہ عالمی منڈی میں خام تیل اور سونے کے نرخوں نے مقامی قیمتوں پر اثر ڈالا۔ "
                    "ڈیلی انڈس ویل کا ہفتہ وار شمارہ ہر اہم خبر کو مستقل محفوظ رکھتا ہے تاکہ قارئین خطے کی صورتحال کا تسلسل کے ساتھ مطالعہ کر سکیں۔"
                ),
                "image_prompt": "Minimalist executive broadsheet newsroom overlooking snow-capped Himalayan mountains at sunrise, golden hour",
            },
            {
                "magazine_type": "kashmir_tycoon",
                "region": "Kashmir",
                "title_en": f"Kashmir Business Tycoon Biography: {tycoon[0]}",
                "title_ur": f"کشمیری کاروباری شخصیت: {tycoon[1]}",
                "summary_en": f"An executive profile of {tycoon[0]} ({tycoon[2]}), tracing how Kashmiri commercial heritage built enduring institutions across {tycoon[3]}.",
                "summary_ur": f"{tycoon[1]} کی کاروباری بصیرت اور کشمیری تجارتی روایات کے ذریعے صنعت، بینکاری اور عالمی تجارت میں قائم کیے گئے اداروں پر خصوصی تحریر۔",
                "body_en": (
                    f"{tycoon[0]} stands among the most influential business builders whose family heritage traces back to Kashmir. "
                    f"Spanning {tycoon[3]}, the enterprise demonstrates how disciplined capital allocation, institutional trust, and diaspora trade networks build generational scale. "
                    f"Each week, Daily INDUSVALE Weekly Magazine documents a business leader originating from Kashmir to chronicle the region's global economic footprint."
                ),
                "body_ur": (
                    f"{tycoon[1]} کا شمار ان نمایاں کاروباری شخصیات میں ہوتا ہے جن کی خاندانی اور تجارتی جڑیں کشمیر سے ملتی ہیں۔ "
                    f"ان کے کاروباری سفر نے ثابت کیا کہ دور اندیش سرمایہ کاری، ادارہ جاتی اعتماد اور عالمی تجارتی روابط کس طرح علاقائی ہنر کو عالمی سطح کے بڑے گروپس میں تبدیل کر سکتے ہیں۔ "
                    f"ڈیلی انڈس ویل میگزین ہر ہفتے کشمیر سے تعلق رکھنے والی ایک ممتاز کاروباری شخصیت کی سوانح حیات شائع کرتا ہے۔"
                ),
                "image_prompt": f"Prestigious modern glass and Kashmiri cedar architectural headquarters against misty mountain peaks, luxury editorial photography representing {tycoon[0]}",
            },
            {
                "magazine_type": "kashmir_heritage",
                "region": heritage[2],
                "title_en": f"Kashmir Heritage & Tourism: {heritage[0]}",
                "title_ur": f"کشمیر کا تاریخی و سیاحتی ورثہ: {heritage[1]}",
                "summary_en": f"Discovering {heritage[0]} in {heritage[2]} — {heritage[4]}, a timeless monument of Kashmir's architectural and natural heritage.",
                "summary_ur": f"{heritage[3]} میں واقع {heritage[1]} کی تاریخی اہمیت، قدیم فن تعمیر اور قدرتی حسن پر خصوصی سیاحتی و ثقافتی فیچر۔",
                "body_en": (
                    f"Set amid the dramatic landscape of {heritage[2]}, {heritage[0]} endures as one of Kashmir's premier heritage and tourism landmarks. "
                    f"Renowned for its {heritage[4]}, the site links centuries of highland craftsmanship, scholarship, and mountain ecology. "
                    f"Thoughtful preservation and sustainable community-led tourism ensure future travelers can experience {heritage[0]} in its full historical majesty."
                ),
                "body_ur": (
                    f"{heritage[3]} کے حسین مناظر میں واقع {heritage[1]} کشمیر کے سب سے قیمتی تاریخی اور سیاحتی مقامات میں شمار ہوتا ہے۔ "
                    f"یہ مقام صدیوں پرانے فن تعمیر، علمی روایات اور پہاڑی قدرتی ماحول کی حسین یادگار ہے۔ "
                    f"پائیدار سیاحت اور تاریخی تحفظ کے ذریعے اس ورثے کو آنے والی نسلوں اور دنیا بھر کے سیاحوں کے لیے محفوظ بنایا جا رہا ہے۔"
                ),
                "image_prompt": f"Breathtaking editorial travel photography of {heritage[0]} in {heritage[2]}, Kashmir, {heritage[4]}, golden hour sunlight, ultra detailed",
            },
        ]

    stories = []
    for item in generated[:3]:
        title_en = clean_prose(item.get("title_en") or "")
        if not title_en:
            continue
        mag_type = str(item.get("magazine_type") or "weekly_feature")
        slug = make_slug(f"weekly-{week_key}-{mag_type}-{title_en}", today_str)
        img_prompt = clean_prose(item.get("image_prompt") or title_en)
        img_url = generate_editorial_image(api_key, slug, img_prompt)
        summary_en = clean_prose(item.get("summary_en") or "")
        body_en = clean_prose(item.get("body_en") or summary_en)

        title_ur = clean_prose(item.get("title_ur") or "")
        summary_ur = clean_prose(item.get("summary_ur") or "")
        body_ur = clean_prose(item.get("body_ur") or "")
        if not URDU_RE.search(title_ur):
            title_ur = translate_en_to_ur_fallback(title_en) or title_en
        if not URDU_RE.search(summary_ur):
            summary_ur = translate_en_to_ur_fallback(summary_en) or summary_en
        if not URDU_RE.search(body_ur):
            body_ur = translate_en_to_ur_fallback(body_en) or summary_ur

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
            "body_en": body_en,
            "body_ur": body_ur,
            "source_name": f"INDUSVALE Weekly · {week_key}",
            "image_url": img_url,
            "image_is_ai": bool(img_url),
            "image_note": "AI-generated editorial image" if img_url else "",
            "image_prompt": img_prompt,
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
        print(f"Weekly Magazine Issue {week_key} saved ({len(stories)} features, images={sum(1 for s in stories if s.get('image_url'))}).")
    return stories


if __name__ == "__main__":
    force_flag = (os.environ.get("FORCE_NEW_ISSUE") or "").strip().lower() in ("1", "true", "yes")
    generate_weekly_issue(force=force_flag)
