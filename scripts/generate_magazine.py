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
from PIL import Image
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

FORBIDDEN_RE = re.compile(r"\b(ajk|azad jammu\s*&?\s*kashmir|ladakh|leh)\b", re.IGNORECASE)
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")

KASHMIR_TYCOONS = [
    ("Mian Muhammad Mansha", "Industrialist & Banking Pioneer with Kashmiri Roots", "Nishat Group, MCB Bank, textiles, power generation, and regional banking"),
    ("Sir Anwar Pervez", "Founder of Bestway Group (Kashmir-Potohar Corridor Roots)", "Global wholesale distribution, Bestway Cement, United Bank Limited, and UK-Pakistan commerce"),
    ("Chaudhary Mohammad Sarwar", "Cash-and-Carry Retail Entrepreneur & Civic Leader", "United Wholesale Scotland, diaspora entrepreneurship, and cross-border philanthropy"),
    ("Mian Muhammad Latif", "Founder of Chenab Group & Textile Export Architect", "ChenOne retail, integrated textile manufacturing, and global export corridors"),
    ("Haji Ghulam Ahmad Mir", "Heritage Kashmiri Carpet & Craft Export Visionary", "Hand-knotted silk carpets, artisan guilds, and European luxury markets"),
    ("Lord Zameer Choudrey", "Chief Executive of Bestway Group & Industrial Investor", "Cross-border capital, cement manufacturing, and retail financial institutions"),
    ("Mushtaq Ahmad Chaya", "Kashmir Hospitality & Tourism Pioneer", "Highland valley hotels, year-round hospitality infrastructure, and regional employment"),
    ("Khawaja Tariq Rahim & Kashmiri Commercial Guilds", "Architects of Regional Trade Chambers", "Commercial arbitration, family enterprise governance, and inter-regional trade"),
]

KASHMIR_HERITAGE_SITES = [
    ("Sharda Peeth & Neelum Valley", "Muzaffarabad", "Ancient stone temple-university ruins overlooking the turquoise Neelum River framed by cedar peaks"),
    ("Shalimar Bagh", "Srinagar", "17th-century terraced Mughal garden famed for grand chinar avenues, black marble pavilions, and cascading water channels"),
    ("Kharpocho Fort & Skardu Rock", "Skardu", "16th-century cliffside fortress commanding sweeping views over the Indus River and Karakoram peaks"),
    ("Pari Mahal", "Srinagar", "Seven-terraced historic astronomical observatory and terraced hillside garden overlooking Dal Lake"),
    ("Red Fort of Muzaffarabad", "Muzaffarabad", "16th-century Chak-dynasty sandstone fortification rising beside the bend of the Neelum River"),
    ("Ramkot Fort & Mangla Lake", "Mirpur", "Centuries-old hilltop stone fort surrounded on three sides by the emerald waters of Mangla reservoir"),
    ("Gilgit Silk Route Caravanserais", "Gilgit", "High-altitude Himalayan stone citadels and ancient Silk Road trading stations"),
    ("Martand Highland Stone Colonnades", "Srinagar", "Monumental carved limestone temple architecture overlooking the broad floor of the Kashmir valley"),
]


def pkt_now():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5)))


def clean_prose(raw):
    if not raw:
        return ""
    t = html.unescape(TAG_RE.sub(" ", str(raw)))
    t = FORBIDDEN_RE.sub("Kashmir", t)
    return WS_RE.sub(" ", t).strip()


def make_slug(title, date_str):
    base = re.sub(r"[^a-z0-9]+", "-", (title or "magazine").lower()).strip("-")
    base = "-".join(base.split("-")[:9]) or "magazine"
    h = hashlib.sha1(f"{title.lower()}|{date_str}".encode("utf-8")).hexdigest()[:6]
    return f"{base}-{date_str}-{h}"


def save_light_webp(raw_bytes, slug):
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    img = Image.open(BytesIO(raw_bytes)).convert("RGB")
    img = img.resize((768, 432), Image.Resampling.LANCZOS)
    webp_path = MEDIA_DIR / f"{slug}.webp"
    try:
        img.save(webp_path, format="WEBP", quality=72, method=6)
        if webp_path.exists() and webp_path.stat().st_size > 2048:
            return f"/media/{slug}.webp"
    except Exception:
        pass
    jpg_path = MEDIA_DIR / f"{slug}.jpg"
    img.save(jpg_path, format="JPEG", quality=72, optimize=True)
    return f"/media/{slug}.jpg"


def generate_editorial_image(api_key, slug, prompt_text):
    if not api_key:
        return ""
    for ext in ("webp", "jpg"):
        existing = MEDIA_DIR / f"{slug}.{ext}"
        if existing.exists() and existing.stat().st_size > 2048:
            return f"/media/{slug}.{ext}"

    full_prompt = (
        "Minimalist editorial photography for an international financial broadsheet and luxury travel magazine. "
        "16:9 widescreen, cinematic natural lighting, rich depth, strictly NO text, NO words, NO logos, NO watermarks. "
        "Scene: " + prompt_text
    )

    def _run():
        client = genai.Client(api_key=api_key)
        try:
            # Tier 1: Gemini native image generation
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
                    print(f"Image model {model_id} skipped ({slug}): {exc}")

            # Tier 2: Imagen 4 / Imagen 3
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
            return pool.submit(_run).result(timeout=50)
    except Exception as exc:
        print(f"Magazine image generation failed ({slug}): {exc}")
        return ""


def call_gemini_json(api_key, prompt, temperature=0.32):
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
            return pool.submit(_run).result(timeout=70)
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
        # Ensure existing weekly magazine stories have images backfilled if they missed earlier
        try:
            existing_issue = json.loads(issue_file.read_text(encoding="utf-8"))
            changed = False
            for s in existing_issue.get("stories", []):
                if not s.get("image_url") and api_key:
                    img = generate_editorial_image(api_key, s["slug"], s.get("image_prompt") or s.get("title_en", "Kashmir heritage"))
                    if img:
                        s["image_url"] = img
                        s["image_is_ai"] = True
                        s["image_note"] = "AI-generated editorial image"
                        changed = True
            if changed:
                issue_file.write_text(json.dumps(existing_issue, indent=2, ensure_ascii=False), encoding="utf-8")
                return existing_issue.get("stories", [])
        except Exception:
            pass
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
        "Return a JSON array of EXACTLY 3 bilingual (English + full idiomatic Urdu) magazine articles:\n"
        f"1. magazine_type='weekly_digest': 'The Week in Review ({week_key})' synthesizing this week's major headlines across Pakistan, Kashmir, and global markets from: {json.dumps(recent_titles, ensure_ascii=False)}.\n"
        f"2. magazine_type='kashmir_tycoon': Executive biography profiling '{tycoon[0]}' ({tycoon[1]}; enterprise focus: {tycoon[2]}), tracing Kashmiri business heritage and global corporate leadership.\n"
        f"3. magazine_type='kashmir_heritage': Cultural & tourism feature on '{heritage[0]}' in {heritage[1]} ({heritage[2]}), highlighting history, architecture, and visitor experience.\n"
        "Strict rules:\n"
        "- Never mention AJK, Azad Jammu & Kashmir, Ladakh, or Leh; strictly write Kashmir.\n"
        "- Zero HTML tags, zero URLs.\n"
        "- Every object MUST include complete English AND authentic Urdu script text: "
        "magazine_type, region, cities (array of city names), title_en, title_ur, summary_en (2-3 sentences), "
        "summary_ur (2-3 Urdu sentences), body_en (3 full paragraphs), body_ur (3 full Urdu paragraphs), image_prompt."
    )

    generated = call_gemini_json(api_key, prompt, temperature=0.35)
    if not isinstance(generated, list) or len(generated) < 3:
        generated = [
            {
                "magazine_type": "weekly_digest",
                "region": "Islamabad",
                "cities": ["Islamabad", "Karachi", "Lahore", "Muzaffarabad", "Srinagar"],
                "title_en": f"The Week in Review: Pakistan, Kashmir & Global Markets ({week_key})",
                "title_ur": f"ہفتہ وار جائزہ: پاکستان، کشمیر اور عالمی منڈیاں ({week_key})",
                "summary_en": "Our weekly dossier connects the defining policy shifts, market movements, and regional dispatches across Pakistan, Kashmir, and global financial capitals.",
                "summary_ur": "ہمارا ہفتہ وار خصوصی شمارہ پاکستان، کشمیر اور عالمی مالیاتی مراکز کی اہم پالیسی تبدیلیوں، مارکیٹ کے رجحانات اور علاقائی خبروں کا جامع احاطہ کرتا ہے۔",
                "body_en": (
                    "Across the past seven days, economic desks and civic institutions navigated evolving currency benchmarks, energy pricing, and winter infrastructure pressures from Karachi and Islamabad to Srinagar and Muzaffarabad. "
                    "Equity analysts monitored sector liquidity across commercial banks and energy producers while international crude and bullion movements shaped local pricing. "
                    "Daily INDUSVALE preserves every dispatch permanently so readers and researchers can examine regional momentum issue by issue."
                ),
                "body_ur": (
                    "گزشتہ سات دنوں کے دوران کراچی اور اسلام آباد سے لے کر سری نگر اور مظفرآباد تک معاشی ماہرین اور اداروں نے کرنسی، توانائی کی قیمتوں اور موسم سرما کے بنیادی ڈھانچے کے چیلنجز کا جائزہ لیا۔ "
                    "اسٹاک مارکیٹ کے تجزیہ کاروں نے بینکنگ اور توانائی کے شعبوں پر نظر رکھی جبکہ عالمی منڈی میں خام تیل اور سونے کے نرخوں نے مقامی قیمتوں پر اثر ڈالا۔ "
                    "ڈیلی انڈس ویل کا ہفتہ وار شمارہ ہر اہم خبر کو مستقل محفوظ رکھتا ہے تاکہ قارئین خطے کی صورتحال کا تسلسل کے ساتھ مطالعہ کر سکیں۔"
                ),
                "image_prompt": "Minimalist broadsheet newsroom table overlooking snow-dusted Himalayan peaks at sunrise, warm editorial light",
            },
            {
                "magazine_type": "kashmir_tycoon",
                "region": "Kashmir",
                "cities": ["Muzaffarabad", "Mirpur", "Lahore", "London"],
                "title_en": f"Kashmir Enterprise Biography: {tycoon[0]}",
                "title_ur": f"کشمیری کاروباری شخصیت: {tycoon[0]}",
                "summary_en": f"An executive profile of {tycoon[0]} ({tycoon[1]}), tracing how Kashmiri commercial heritage built enduring institutions across {tycoon[2]}.",
                "summary_ur": f"{tycoon[0]} کی کاروباری بصیرت اور کشمیری تجارتی روایات کے ذریعے صنعت، بینکاری اور عالمی تجارت میں قائم کیے گئے اداروں پر خصوصی تحریر۔",
                "body_en": (
                    f"{tycoon[0]} stands among the most influential business builders whose family heritage traces back to Kashmir. "
                    f"Spanning {tycoon[2]}, the enterprise demonstrates how disciplined capital allocation, institutional trust, and diaspora trade networks build generational scale. "
                    f"Each week, Daily INDUSVALE Weekly Magazine documents a business leader originating from Kashmir to chronicle the region's global economic footprint."
                ),
                "body_ur": (
                    f"{tycoon[0]} کا شمار ان نمایاں کاروباری شخصیات میں ہوتا ہے جن کی خاندانی اور تجارتی جڑیں کشمیر سے ملتی ہیں۔ "
                    f"ان کے کاروباری سفر نے ثابت کیا کہ دور اندیش سرمایہ کاری، ادارہ جاتی اعتماد اور عالمی تجارتی روابط کس طرح علاقائی ہنر کو عالمی سطح کے بڑے گروپس میں تبدیل کر سکتے ہیں۔ "
                    f"ڈیلی انڈس ویل میگزین ہر ہفتے کشمیر سے تعلق رکھنے والی ایک ممتاز کاروباری شخصیت کی سوانح حیات شائع کرتا ہے۔"
                ),
                "image_prompt": f"Editorial architectural photograph of a prestigious modern glass and cedar-wood financial headquarters with mountain silhouettes representing {tycoon[0]}",
            },
            {
                "magazine_type": "kashmir_heritage",
                "region": heritage[1],
                "cities": [heritage[1], "Muzaffarabad", "Srinagar"],
                "title_en": f"Kashmir Heritage & Tourism: {heritage[0]}",
                "title_ur": f"کشمیر کا تاریخی و سیاحتی ورثہ: {heritage[0]}",
                "summary_en": f"Discovering {heritage[0]} in {heritage[1]}—{heritage[2]}, a timeless monument of Kashmir's architectural and natural heritage.",
                "summary_ur": f"{heritage[1]} میں واقع {heritage[0]} کی تاریخی اہمیت، قدیم فن تعمیر اور قدرتی حسن پر خصوصی سیاحتی و ثقافتی فیچر۔",
                "body_en": (
                    f"Set amid the dramatic landscape of {heritage[1]}, {heritage[0]} endures as one of Kashmir's premier heritage and tourism landmarks. "
                    f"Renowned for its {heritage[2]}, the site links centuries of highland craftsmanship, scholarship, and mountain ecology. "
                    f"Thoughtful preservation and sustainable community-led tourism ensure future travelers can experience {heritage[0]} in its full historical majesty."
                ),
                "body_ur": (
                    f"{heritage[1]} کے حسین مناظر میں واقع {heritage[0]} کشمیر کے سب سے قیمتی تاریخی اور سیاحتی مقامات میں شمار ہوتا ہے۔ "
                    f"یہ مقام صدیوں پرانے فن تعمیر، علمی روایات اور پہاڑی قدرتی ماحول کی حسین یادگار ہے۔ "
                    f"پائیدار سیاحت اور تاریخی تحفظ کے ذریعے اس ورثے کو آنے والی نسلوں اور دنیا بھر کے سیاحوں کے لیے محفوظ بنایا جا رہا ہے۔"
                ),
                "image_prompt": f"Breathtaking editorial travel photography of {heritage[0]} in {heritage[1]}, Kashmir, {heritage[2]}, golden hour light, crisp architectural detail",
            },
        ]

    stories = []
    for item in generated[:3]:
        title_en = clean_prose(item.get("title_en") or "")
        if not title_en:
            continue
        slug = make_slug(title_en, today_str)
        img_prompt = clean_prose(item.get("image_prompt") or title_en)
        img_url = generate_editorial_image(api_key, slug, img_prompt)
        region = clean_prose(item.get("region") or "Kashmir")
        cities = item.get("cities") if isinstance(item.get("cities"), list) else [region]
        stories.append({
            "id": slug,
            "slug": slug,
            "desk": "MAGAZINE",
            "region": region,
            "cities": [clean_prose(c) for c in cities if clean_prose(c)],
            "date": today_str,
            "published_at": now_iso,
            "title_en": title_en,
            "title_ur": clean_prose(item.get("title_ur") or title_en),
            "summary_en": clean_prose(item.get("summary_en") or ""),
            "summary_ur": clean_prose(item.get("summary_ur") or ""),
            "body_en": clean_prose(item.get("body_en") or item.get("summary_en") or ""),
            "body_ur": clean_prose(item.get("body_ur") or item.get("summary_ur") or ""),
            "source_name": f"INDUSVALE Weekly · {week_key}",
            "image_url": img_url,
            "image_is_ai": bool(img_url),
            "image_note": "AI-generated editorial image" if img_url else "",
            "image_prompt": img_prompt,
            "magazine_type": str(item.get("magazine_type") or "weekly_feature"),
            "magazine_week": week_key,
            "tags": ["magazine", "weekly", "kashmir", str(item.get("magazine_type") or "feature")],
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

        # Also merge directly into permanent archive so weekly workflow is standalone
        if ARCHIVE_FILE.exists():
            try:
                arc_data = json.loads(ARCHIVE_FILE.read_text(encoding="utf-8"))
                existing = arc_data.get("stories", []) if isinstance(arc_data, dict) else arc_data
            except Exception:
                existing = []
        else:
            existing = []
        by_slug = {s["slug"]: s for s in existing if isinstance(s, dict) and s.get("slug")}
        for s in stories:
            by_slug[s["slug"]] = s
        merged = sorted(by_slug.values(), key=lambda x: (x.get("date", ""), x.get("published_at", "")), reverse=True)
        ARCHIVE_FILE.parent.mkdir(parents=True, exist_ok=True)
        ARCHIVE_FILE.write_text(
            json.dumps({"updated_at": now.strftime("%Y-%m-%d %H:%M PKT"), "total_stories": len(merged), "stories": merged}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        print(f"Weekly Magazine Issue {week_key} saved ({len(stories)} features, images={sum(1 for s in stories if s.get('image_url'))}).")
    return stories


if __name__ == "__main__":
    force_flag = (os.environ.get("FORCE_NEW_ISSUE") or "").strip().lower() in ("1", "true", "yes")
    generate_weekly_issue(force=force_flag)
