from concurrent.futures import ThreadPoolExecutor
import datetime
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib.parse import quote
import feedparser
import requests
from google import genai
from google.genai import types

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
import generate_edition
import generate_magazine

ROOT = SCRIPT_DIR.parent
ARCHIVE_FILE = ROOT / "content" / "archive" / "stories.json"
MAGAZINE_DIR = ROOT / "content" / "magazine"
MANUAL_DIR = ROOT / "content" / "manual"
MEDIA_DIR = ROOT / "content" / "media"
MARKET_FILE = ROOT / "data" / "market.json"
AUDIT_LOG_FILE = ROOT / "content" / "archive" / "editor_audit_log.json"

MAX_AUDIT_PASSES = 3
LOOP_INTERVAL_SECONDS = 3
MAX_AI_GEN_IMAGES_PER_AUDIT = 12
MAX_WEB_HYDRATE_PER_RUN = 35
MAX_STORIES_TO_EXPAND_PER_RUN = 36
EXPAND_BATCH_SIZE = 4

TEXT_MODELS = ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash-lite")

VALID_CITIES = list(generate_edition.CITY_KEYWORDS.keys())

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
}

RED_LINE_RE = re.compile(
    r"\b("
    r"porn|porno|xxx|nsfw|onlyfans|nude|nudes|naked|hentai|sex\s*tape|escort|prostitut\w*|"
    r"fuck\w*|shit\w*|bitch\w*|bastard|asshole|cunt|whore|slut|motherfuck\w*|"
    r"beheading|graphic\s*gore|snuff|suicide\s*how\s*to|bomb\s*making|child\s*exploitation"
    r")\b",
    re.IGNORECASE,
)

# STANDALONE purge of every single canned/boilerplate sentence from all previous builds
CANNED_SLOP_RE = re.compile(
    r"(?:"
    r"Strategists point out that shifts in global energy costs[^.\n]*\.?|"
    r"Looking ahead,\s*investors are watching[^.\n]*\.?|"
    r"Institutional desks and retail investors are closely reassessing[^.\n]*\.?|"
    r"Across South Asian and global trading sessions,\s*pricing benchmarks[^.\n]*\.?|"
    r"Strategists watching [^\n.]* note that sustained shifts[^.\n]*\.?|"
    r"Rapid engagement across [^\n.]* has propelled this topic[^.\n]*\.?|"
    r"Digital verification editors reviewing public threads[^.\n]*\.?|"
    r"The [^\n.]* radar continues tracking verified eyewitness[^.\n]*\.?|"
    r"Officials,\s*municipal agencies,\s*and local observers in [^\n.]* are responding[^.\n]*\.?|"
    r"Because regional incidents,\s*weather disruptions,\s*and policy decisions frequently ripple[^.\n]*\.?|"
    r"Daily INDUSVALE'?s [^\n.]* desk will archive subsequent official statements[^.\n]*\.?|"
    r"Documented as part of Daily INDUSVALE'?s permanent long-form archive[^.\n]*\.?|"
    r"Readers can explore this edition alongside previous weekly dossiers[^.\n]*\.?|"
    r"Correspondents continue tracking local updates,\s*official advisories[^.\n]*\.?|"
    r"Daily INDUSVALE bureaus continue tracking primary statements[^.\n]*\.?|"
    r"Our regional desks continue monitoring official updates[^.\n]*\.?|"
    r"Correspondents across Pakistan,\s*Kashmir,\s*and global bureaus[^.\n]*\.?|"
    r"Editorial teams across Islamabad,\s*Karachi,\s*Kashmir[^.\n]*\.?|"
    r"Reporting teams across Islamabad,\s*Karachi,\s*Lahore[^.\n]*\.?|"
    r"Bureaus across Pakistan,\s*Kashmir,\s*and international financial centers[^.\n]*\.?|"
    r"Reported across [^\n.]* with verified local desk monitoring\.?|"
    r"Verified newsroom briefing from [^\n.]*\.?|"
    r"Full reporting and verified desk context from [^\n.]*\.?|"
    r"Key developments out of [^\n.]* and regional desks track[^.\n]*\.?"
    r")",
    re.IGNORECASE,
)

COPYRIGHT_BOILERPLATE_RE = re.compile(
    r"(all rights reserved|copyright\s*©?\s*\d{4}[^.]*\.?|published in [a-z\s]+ on [a-z0-9,\s]+\.?|"
    r"reuters\s*[-—]\s*|associated press\s*[-—]\s*|afp\s*[-—]\s*|click here to read more[^.]*\.?|"
    r"subscribe to continue reading[^.]*\.?|follow us on [a-z\s,]+)",
    re.IGNORECASE,
)

FORBIDDEN_TERMS_RE = re.compile(r"\b(ajk|azad jammu\s*&?\s*kashmir|ladakh|leh)\b", re.IGNORECASE)
TAG_RE = re.compile(r"<[^>]+>")
URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
URDU_RE = re.compile(r"[\u0600-\u06FF]{3,}")
INLINE_WS_RE = re.compile(r"[ \t\r\f\v]+")

CITY_PHOTO_QUERIES = {
    "Karachi": "Karachi skyline Pakistan",
    "Lahore": "Lahore Badshahi Mosque skyline Pakistan",
    "Islamabad": "Islamabad Faisal Mosque Margalla Hills",
    "Quetta": "Quetta Balochistan mountains Pakistan",
    "Peshawar": "Peshawar Khyber Pakhtunkhwa architecture",
    "Muzaffarabad": "Muzaffarabad Neelum Valley Kashmir mountains",
    "Mirpur": "Mangla Dam Mirpur Kashmir lake",
    "Skardu": "Skardu Karakoram mountains valley",
    "Gilgit": "Gilgit Hunza mountains valley",
    "Srinagar": "Srinagar Dal Lake Kashmir mountains",
    "Singapore": "Singapore Marina Bay skyline",
    "Dubai": "Dubai skyline Burj Khalifa",
    "Kuala Lumpur": "Kuala Lumpur skyline Petronas Towers",
    "Sydney": "Sydney Opera House Harbour skyline",
    "Auckland": "Auckland skyline New Zealand",
    "Tokyo": "Tokyo skyline Shibuya Japan",
    "Berlin": "Berlin skyline Brandenburg Gate Germany",
    "Paris": "Paris skyline Eiffel Tower France",
    "London": "London skyline Canary Wharf Thames",
    "Oslo": "Oslo Norway fjord skyline",
    "Barcelona": "Barcelona Spain aerial skyline",
    "New York": "New York City Manhattan skyline",
    "Houston": "Houston Texas skyline",
    "Las Vegas": "Las Vegas Strip skyline dusk",
    "Rio de Janeiro": "Rio de Janeiro Sugarloaf skyline",
    "Cairo": "Cairo Egypt Nile skyline",
    "Moscow": "Moscow skyline Russia",
    "Tel Aviv": "Tel Aviv skyline Mediterranean coast",
}


def pkt_now_str():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5))).strftime("%Y-%m-%d %H:%M:%S PKT")


def clean_single_line(val, max_len=300):
    t = str(val or "")
    t = TAG_RE.sub(" ", t)
    t = URL_RE.sub(" ", t)
    t = CANNED_SLOP_RE.sub(" ", t)
    t = COPYRIGHT_BOILERPLATE_RE.sub(" ", t)
    t = FORBIDDEN_TERMS_RE.sub("Kashmir", t)
    t = re.sub(r"\s+", " ", t).strip(" -–—:;\"'<>|&•·")
    if max_len and len(t) > max_len:
        t = t[:max_len].rsplit(" ", 1)[0].rstrip(",;:")
    return t


def clean_paragraphs(val, max_len=2400):
    if isinstance(val, list):
        raw_parts = [str(p) for p in val if str(p).strip()]
    else:
        raw_parts = re.split(r"\n\s*\n+", str(val or ""))
    out = []
    for part in raw_parts:
        p = TAG_RE.sub(" ", part)
        p = URL_RE.sub(" ", p)
        p = CANNED_SLOP_RE.sub(" ", p)
        p = COPYRIGHT_BOILERPLATE_RE.sub(" ", p)
        p = FORBIDDEN_TERMS_RE.sub("Kashmir", p)
        p = INLINE_WS_RE.sub(" ", p).replace("\n", " ").strip(" -–—:;\"'<>|&•·")
        if len(p) >= 24:
            out.append(p)
    joined = "\n\n".join(out)
    if max_len and len(joined) > max_len:
        joined = joined[:max_len].rsplit(".", 1)[0].strip() + "."
    return joined


def count_real_paragraphs(body_en):
    return len([p for p in (body_en or "").split("\n\n") if len(p.strip()) >= 45])


def is_safe_story(s):
    blob = f"{s.get('title_en','')} {s.get('summary_en','')} {s.get('body_en','')}"
    return not bool(RED_LINE_RE.search(blob))


def deterministic_desk_and_city_fix(s):
    """Fix misclassified MARKETS/Karachi stories deterministically across the entire archive."""
    changed = False
    title = s.get("title_en") or ""
    summary = s.get("summary_en") or ""
    old_desk = str(s.get("desk") or "WIRE").upper()
    if old_desk in {"WIRE", "MARKETS"}:
        true_desk = generate_edition.classify_desk(old_desk, title, summary, platform=s.get("platform", ""))
        if true_desk != old_desk:
            s["desk"] = true_desk
            changed = True

    # Re-infer primary city from actual headline + summary if previously forced to Karachi/Islamabad wrongly
    inferred = generate_edition.infer_cities(title, summary, "")
    if inferred and s.get("region") not in inferred:
        # Only override when the story text explicitly names another city/country (e.g. Trump/Cuba -> New York, Afghanistan -> Islamabad)
        blob = f" {title} {summary} ".lower()
        explicit_hit = [c for c, keys in generate_edition.CITY_KEYWORDS.items() if any(k in blob for k in keys)]
        if explicit_hit and s.get("region") not in explicit_hit:
            s["region"] = explicit_hit[0]
            s["cities"] = explicit_hit[:5]
            changed = True
    return changed


def enforce_copyright_and_scrub(s):
    changed = False
    new_title = clean_single_line(s.get("title_en", ""), 138)
    new_sum = clean_single_line(s.get("summary_en", ""), 300)
    new_body = clean_paragraphs(s.get("body_en", ""), 2400)

    if new_title != (s.get("title_en") or ""):
        s["title_en"] = new_title
        changed = True
    if new_sum != (s.get("summary_en") or ""):
        s["summary_en"] = new_sum
        changed = True
    if new_body != (s.get("body_en") or ""):
        s["body_en"] = new_body
        changed = True

    if deterministic_desk_and_city_fix(s):
        changed = True

    # Reset expanded flag if body is still short (< 2 real paragraphs) so it gets hydrated/expanded
    if count_real_paragraphs(s.get("body_en", "")) < 2:
        if s.get("editorial_expanded"):
            s["editorial_expanded"] = False
            changed = True
    return changed


def hydrate_short_stories_from_web(stories):
    """
    Zero-API-quota fallback: for short stories missing multi-paragraph text,
    fetch real paragraphs from source_url OR locate the publisher URL via Bing News RSS by headline.
    """
    short_queue = [s for s in stories if count_real_paragraphs(s.get("body_en", "")) < 2 and not s.get("web_hydrated")][:MAX_WEB_HYDRATE_PER_RUN]
    if not short_queue:
        return 0

    def _hydrate_one(s):
        s["web_hydrated"] = True
        url = (s.get("source_url") or "").strip()
        if not url or "news.google.com" in url:
            try:
                q_title = " ".join((s.get("title_en") or "").split()[:9])
                rss_url = f"https://www.bing.com/news/search?q={quote(q_title)}&format=rss"
                r = requests.get(rss_url, headers=HEADERS, timeout=6)
                if r.status_code == 200:
                    parsed = feedparser.parse(r.content)
                    for entry in parsed.entries[:3]:
                        cand_url = generate_edition.unwrap_real_url(entry.get("link") or "")
                        if cand_url and "news.google.com" not in cand_url:
                            paras, _ = generate_edition.extract_article_paragraphs_and_image(cand_url, max_paras=4)
                            if len(paras) >= 2:
                                s["source_url"] = cand_url
                                s["body_en"] = clean_paragraphs(paras, 2200)
                                return 1
            except Exception:
                return 0
        else:
            paras, _ = generate_edition.extract_article_paragraphs_and_image(url, max_paras=4)
            if len(paras) >= 2:
                s["body_en"] = clean_paragraphs(paras, 2200)
                return 1
        return 0

    with ThreadPoolExecutor(max_workers=8) as pool:
        hydrated = sum(pool.map(_hydrate_one, short_queue))
    print(f"Web article hydrator extracted real multi-paragraph text for {hydrated}/{len(short_queue)} stories.")
    return hydrated


def sanitize_market_json():
    if not MARKET_FILE.exists():
        return
    try:
        m = json.loads(MARKET_FILE.read_text(encoding="utf-8"))
    except Exception:
        return
    kse = m.get("kse100")
    if isinstance(kse, (int, float)) and (kse > 280000 or kse < 50000):
        fixed = None
        try:
            r = requests.get("https://dps.psx.com.pk/timeseries/eod/KSE100", timeout=8)
            if r.status_code == 200:
                pts = (r.json() or {}).get("data") or []
                vals = [float(p[1]) for p in pts[:6] if isinstance(p, list) and len(p) >= 2 and 50000 < float(p[1]) < 280000]
                if len(vals) >= 2:
                    curr, prev = vals[0], vals[1]
                    for v in vals[1:]:
                        if abs(v - curr) > 1e-6:
                            prev = v
                            break
                    m["kse100"] = round(curr, 2)
                    m.setdefault("prev", {})["kse100"] = round(prev, 2)
                    m.setdefault("changes", {})["kse100"] = round(((curr - prev) / prev) * 100.0, 2)
                    fixed = curr
        except Exception as exc:
            print(f"PSX KSE-100 repair warning: {exc}")
        if fixed is None:
            prev_k = (m.get("prev") or {}).get("kse100")
            if isinstance(prev_k, (int, float)) and 50000 < prev_k < 280000:
                m["kse100"] = round(float(prev_k), 2)
                m.setdefault("changes", {})["kse100"] = 0.0
                fixed = prev_k
        if fixed is not None:
            MARKET_FILE.write_text(json.dumps(m, indent=2), encoding="utf-8")
            print(f"Market guard repaired KSE-100 ({kse}) -> {fixed}")


def call_gemini_batch(api_key, prompt):
    client = genai.Client(api_key=api_key)
    try:
        for model_id in TEXT_MODELS:
            for attempt in range(2):
                try:
                    resp = client.models.generate_content(
                        model=model_id,
                        contents=prompt,
                        config=types.GenerateContentConfig(
                            temperature=0.25,
                            max_output_tokens=4096,
                            response_mime_type="application/json",
                        ),
                    )
                    text = (resp.text or "").strip()
                    if text.startswith("```"):
                        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
                    data = json.loads(text)
                    if isinstance(data, list):
                        return data
                except Exception as exc:
                    err = str(exc)
                    print(f"AI Editor {model_id} (try {attempt + 1}): {err[:180]}")
                    if "429" in err or "RESOURCE_EXHAUSTED" in err:
                        time.sleep(3)
                        break
                    break
    finally:
        client.close()
    return None


def ai_expand_and_audit_stories(api_key, stories):
    """Gemini Chief News Editor writes 3 unique story-specific paragraphs + Urdu + At a Glance highlights."""
    if not api_key or not stories:
        print("AI Editor: GEMINI_API_KEY missing; relying on web article hydrator.")
        return set(), 0

    queue = [s for s in stories if not s.get("editorial_expanded")][:MAX_STORIES_TO_EXPAND_PER_RUN]
    if not queue:
        return set(), 0

    blocked = set()
    expanded_count = 0
    consecutive_failures = 0
    cities_csv = ", ".join(VALID_CITIES)

    for start in range(0, len(queue), EXPAND_BATCH_SIZE):
        if consecutive_failures >= 2:
            print("AI Editor: stopping Gemini batches early due to API quota/error; web-hydrated paragraphs preserved.")
            break
        chunk = queue[start:start + EXPAND_BATCH_SIZE]
        batch_input = [
            {
                "slug": s["slug"],
                "desk": s.get("desk", "WIRE"),
                "region": s.get("region", ""),
                "date": s.get("date", ""),
                "title_en": s.get("title_en", ""),
                "summary_en": s.get("summary_en", ""),
                "facts": (s.get("body_en") or "")[:900],
            }
            for s in chunk
        ]

        prompt = (
            "You are Chief News Editor at Daily INDUSVALE (Reuters/BBC/Al Jazeera standards). "
            "Rewrite each input story into a unique, factual, 3-paragraph bilingual dispatch.\n"
            "STRICT RULES:\n"
            "1. Set `safe=false` ONLY for 18+/NSFW, hate speech, slurs, graphic gore exploitation, or piracy.\n"
            "2. ZERO generic boilerplate and ZERO copying `summary_en` into `paragraphs_en`. Every paragraph must specifically cover THAT story's actual people, places, and events.\n"
            "3. Never fabricate quotes or numbers not supported by the input.\n"
            "4. Output fields per object:\n"
            "   - `slug`: exact input slug\n"
            "   - `safe`: boolean\n"
            "   - `desk`: keep 'SOCIAL' if input desk is 'SOCIAL'; else 'MARKETS' (finance/oil/gold/FX/stocks/economy) or 'WIRE' (diplomacy/politics/security/weather/local)\n"
            f"   - `region`: single most accurate city from [{cities_csv}]\n"
            "   - `title_en`: crisp factual headline (<= 112 chars)\n"
            "   - `summary_en`: 1 tight standfirst sentence (18-30 words)\n"
            "   - `paragraphs_en`: array of 3 distinct paragraphs (each 35-60 words, distinct from `summary_en`)\n"
            "   - `highlights_en`: array of 3 concise story-specific key takeaways (<= 16 words each)\n"
            "   - `title_ur`, `summary_ur`, `paragraphs_ur` (array of 3 Urdu paragraphs in Urdu script)\n"
            "5. Never use AJK, Azad Jammu & Kashmir, Ladakh, or Leh; write Kashmir (کشمیر).\n"
            "Return ONLY a valid JSON array.\n\n"
            f"{json.dumps(batch_input, ensure_ascii=False)}"
        )

        result = call_gemini_batch(api_key, prompt)
        if not result:
            consecutive_failures += 1
            continue
        consecutive_failures = 0

        by_slug = {x.get("slug"): x for x in result if isinstance(x, dict) and x.get("slug")}
        for s in chunk:
            rev = by_slug.get(s["slug"])
            if not rev:
                continue
            if rev.get("safe") is False:
                blocked.add(s["slug"])
                continue

            paras_en = rev.get("paragraphs_en")
            if not isinstance(paras_en, list) or len(paras_en) < 2:
                continue

            cleaned_body_en = clean_paragraphs(paras_en, 2400)
            if count_real_paragraphs(cleaned_body_en) < 2:
                continue

            if rev.get("title_en") and len(str(rev["title_en"]).strip()) >= 14:
                s["title_en"] = clean_single_line(rev["title_en"], 138)
            if rev.get("summary_en") and len(str(rev["summary_en"]).strip()) >= 28:
                s["summary_en"] = clean_single_line(rev["summary_en"], 300)
            s["body_en"] = cleaned_body_en

            hl = rev.get("highlights_en")
            if isinstance(hl, list):
                clean_hl = [clean_single_line(h, 150) for h in hl if len(clean_single_line(h, 150)) >= 14][:3]
                if len(clean_hl) >= 2:
                    s["highlights_en"] = clean_hl

            new_desk = str(rev.get("desk") or "").upper()
            if s.get("desk") != "SOCIAL" and new_desk in {"WIRE", "MARKETS"}:
                s["desk"] = new_desk
            new_region = str(rev.get("region") or "").strip()
            if new_region in VALID_CITIES:
                s["region"] = new_region
                cities = s.get("cities") if isinstance(s.get("cities"), list) else []
                if new_region not in cities:
                    s["cities"] = [new_region] + [c for c in cities if c in VALID_CITIES][:4]

            t_ur = clean_single_line(rev.get("title_ur", ""), 180)
            sum_ur = clean_single_line(rev.get("summary_ur", ""), 460)
            body_ur = clean_paragraphs(rev.get("paragraphs_ur", []), 2800)
            if URDU_RE.search(t_ur):
                s["title_ur"] = t_ur
            if URDU_RE.search(sum_ur):
                s["summary_ur"] = sum_ur
            if URDU_RE.search(body_ur):
                s["body_ur"] = body_ur

            s["editorial_expanded"] = True
            s["ai_editor_reviewed"] = True
            expanded_count += 1

    print(f"Gemini Chief Editor expanded {expanded_count}/{len(queue)} unique multi-paragraph dispatches.")
    return blocked, expanded_count


def repair_missing_images_parallel(api_key, stories):
    repaired = 0
    remote_tasks = [s for s in stories if (s.get("image_url") or "").startswith("http")]
    if remote_tasks:
        def _dl(s):
            local = generate_magazine.download_and_compress_image(s["image_url"], s["slug"])
            if local:
                s["image_url"] = local
                return 1
            s["image_url"] = ""
            return 0
        with ThreadPoolExecutor(max_workers=10) as pool:
            repaired += sum(pool.map(_dl, remote_tasks))

    missing = [s for s in stories if not generate_magazine.media_file_exists(s.get("image_url", ""))]
    if not missing:
        return repaired

    ai_targets = missing[:MAX_AI_GEN_IMAGES_PER_AUDIT]
    wiki_targets = missing[MAX_AI_GEN_IMAGES_PER_AUDIT:]

    for s in ai_targets:
        region = s.get("region") or "Islamabad"
        wiki_q = s.get("wiki_query") or CITY_PHOTO_QUERIES.get(region, f"{region} city landscape")
        hint = s.get("image_prompt") or f"{s['title_en']}, {region}, editorial photography"
        img, is_ai, note = generate_magazine.generate_guaranteed_image(api_key, s["slug"], hint, wiki_query=wiki_q, allow_ai=True)
        if img:
            s["image_url"] = img
            s["image_is_ai"] = is_ai
            s["image_note"] = note
            repaired += 1

    if wiki_targets:
        def _wiki_fill(s):
            region = s.get("region") or "Islamabad"
            wiki_q = CITY_PHOTO_QUERIES.get(region, f"{region} city skyline")
            img, is_ai, note = generate_magazine.generate_guaranteed_image(api_key, s["slug"], s["title_en"], wiki_query=wiki_q, allow_ai=False)
            if img:
                s["image_url"] = img
                s["image_is_ai"] = is_ai
                s["image_note"] = note
                return 1
            return 0
        with ThreadPoolExecutor(max_workers=10) as pool:
            repaired += sum(pool.map(_wiki_fill, wiki_targets))
    return repaired


def repair_missing_urdu_parallel(stories):
    needs = [
        s for s in stories
        if not URDU_RE.search(s.get("title_ur") or "")
        or not URDU_RE.search(s.get("summary_ur") or "")
        or not URDU_RE.search(s.get("body_ur") or "")
    ]
    if not needs:
        return 0

    def _tr(s):
        changed = 0
        if not URDU_RE.search(s.get("title_ur") or ""):
            t = generate_magazine.translate_en_to_ur_fallback(s["title_en"])
            if t:
                s["title_ur"] = t
                changed = 1
        if not URDU_RE.search(s.get("summary_ur") or ""):
            sm = generate_magazine.translate_en_to_ur_fallback(s["summary_en"])
            if sm:
                s["summary_ur"] = sm
                changed = 1
        if not URDU_RE.search(s.get("body_ur") or ""):
            paras = [p.strip() for p in (s.get("body_en") or "").split("\n\n") if p.strip()][:3]
            tr_paras = []
            for p in paras:
                tp = generate_magazine.translate_en_to_ur_fallback(p[:650])
                if tp:
                    tr_paras.append(tp)
            if tr_paras:
                s["body_ur"] = "\n\n".join(tr_paras)
                changed = 1
            elif URDU_RE.search(s.get("summary_ur") or ""):
                s["body_ur"] = s["summary_ur"]
        return changed

    with ThreadPoolExecutor(max_workers=10) as pool:
        return sum(pool.map(_tr, needs))


def audit_manual_and_magazine(api_key):
    generate_magazine.repair_all_magazine_issues(api_key)
    if MANUAL_DIR.exists():
        for p in sorted(MANUAL_DIR.glob("*.json")):
            try:
                s = json.loads(p.read_text(encoding="utf-8"))
                changed = enforce_copyright_and_scrub(s)
                if not generate_magazine.media_file_exists(s.get("image_url", "")):
                    slug = s.get("slug") or generate_magazine.make_slug(s.get("title_en", p.stem), s.get("date", "2026-12-24"))
                    s["slug"] = slug
                    img, is_ai, note = generate_magazine.generate_guaranteed_image(
                        api_key, slug, s.get("title_en", "Kashmir mountain highway to sea"),
                        wiki_query="Karakoram Highway Pakistan mountains Kashmir", allow_ai=True
                    )
                    if img:
                        s["image_url"] = img
                        s["image_is_ai"] = is_ai
                        s["image_note"] = note
                        changed = True
                if not URDU_RE.search(s.get("title_ur") or ""):
                    s["title_ur"] = generate_magazine.translate_en_to_ur_fallback(s.get("title_en", ""))
                    changed = True
                if not URDU_RE.search(s.get("summary_ur") or ""):
                    s["summary_ur"] = generate_magazine.translate_en_to_ur_fallback(s.get("summary_en", ""))
                    changed = True
                if changed:
                    p.write_text(json.dumps(s, indent=2, ensure_ascii=False), encoding="utf-8")
            except Exception as exc:
                print(f"Manual feature audit warning ({p.name}): {exc}")


def run_audit():
    api_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    sanitize_market_json()

    if not ARCHIVE_FILE.exists():
        print("AI Editor: No archive file found yet.")
        return

    payload = json.loads(ARCHIVE_FILE.read_text(encoding="utf-8"))
    stories = payload.get("stories", []) if isinstance(payload, dict) else payload
    audit_report = {"timestamp": pkt_now_str(), "passes": []}

    for pass_num in range(1, MAX_AUDIT_PASSES + 1):
        safe_stories = []
        blocked_count = 0
        for s in stories:
            if is_safe_story(s):
                safe_stories.append(s)
            else:
                blocked_count += 1
        stories = safe_stories

        prose_fixes = sum(1 for s in stories if enforce_copyright_and_scrub(s))

        web_hydrated = 0
        ai_expanded = 0
        if pass_num == 1:
            web_hydrated = hydrate_short_stories_from_web(stories)
            ai_blocked, ai_expanded = ai_expand_and_audit_stories(api_key, stories)
            if ai_blocked:
                stories = [s for s in stories if s["slug"] not in ai_blocked]
                blocked_count += len(ai_blocked)

        img_fixes = repair_missing_images_parallel(api_key, stories)
        audit_manual_and_magazine(api_key)
        ur_fixes = repair_missing_urdu_parallel(stories)

        still_no_img = sum(1 for s in stories if not generate_magazine.media_file_exists(s.get("image_url", "")))
        still_no_ur = sum(1 for s in stories if not URDU_RE.search(s.get("title_ur") or ""))

        pass_summary = {
            "pass": pass_num,
            "total_stories": len(stories),
            "blocked_red_line": blocked_count,
            "prose_and_desk_fixes": prose_fixes,
            "web_hydrated_articles": web_hydrated,
            "gemini_expanded_articles": ai_expanded,
            "images_repaired": img_fixes,
            "urdu_repaired": ur_fixes,
            "remaining_missing_images": still_no_img,
            "remaining_missing_urdu": still_no_ur,
        }
        audit_report["passes"].append(pass_summary)
        print(f"AI Editor Pass {pass_num}: {pass_summary}")

        if still_no_img == 0 and still_no_ur == 0:
            break
        if pass_num < MAX_AUDIT_PASSES:
            time.sleep(LOOP_INTERVAL_SECONDS)

    ARCHIVE_FILE.write_text(
        json.dumps({"updated_at": pkt_now_str(), "total_stories": len(stories), "stories": stories}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    AUDIT_LOG_FILE.write_text(json.dumps(audit_report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"AI Editor Gatekeeper PASSED: {len(stories)} verified stories ready for build.")


if __name__ == "__main__":
    run_audit()
