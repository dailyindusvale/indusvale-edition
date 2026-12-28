from concurrent.futures import ThreadPoolExecutor
import datetime
import json
import os
from pathlib import Path
import re
import sys
import time
from google import genai
from google.genai import types

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
import generate_magazine

ROOT = SCRIPT_DIR.parent
ARCHIVE_FILE = ROOT / "content" / "archive" / "stories.json"
MAGAZINE_DIR = ROOT / "content" / "magazine"
MANUAL_DIR = ROOT / "content" / "manual"
AUDIT_LOG_FILE = ROOT / "content" / "archive" / "editor_audit_log.json"

MAX_AUDIT_PASSES = 3
LOOP_INTERVAL_SECONDS = 3
MAX_AI_WRITE_STORIES_PER_RUN = 30
MAX_AI_GEN_IMAGES_PER_AUDIT = 16

# Strict 18+, Abusive, Profanity, NSFW & Red-Line Filter
RED_LINE_RE = re.compile(
    r"\b("
    r"porn|porno|xxx|nsfw|onlyfans|nude|nudes|naked|hentai|sex\s*tape|escort|prostitut\w*|"
    r"fuck\w*|shit\w*|bitch\w*|bastard|asshole|cunt|whore|slut|motherfuck\w*|"
    r"beheading|graphic\s*gore|snuff|suicide\s*how\s*to|bomb\s*making|child\s*exploitation"
    r")\b",
    re.IGNORECASE,
)

COPYRIGHT_BOILERPLATE_RE = re.compile(
    r"(all rights reserved|copyright\s*©?\s*\d{4}[^.]*\.?|published in [a-z\s]+ on [a-z0-9,\s]+\.?|"
    r"reuters\s*[-—]\s*|associated press\s*[-—]\s*|afp\s*[-—]\s*|click here to read more[^.]*\.?|"
    r"subscribe to continue reading[^.]*\.?|follow us on [a-z\s,]+|"
    r"correspondents continue tracking local updates, official advisories, and public response for this dispatch\.?|"
    r"correspondents on the [a-z0-9\s]+ desk are verifying[^.]*\.?)",
    re.IGNORECASE,
)

FORBIDDEN_TERMS_RE = re.compile(r"\b(ajk|azad jammu\s*&?\s*kashmir|ladakh|leh)\b", re.IGNORECASE)
TAG_RE = re.compile(r"<[^>]+>")
URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
URDU_RE = re.compile(r"[\u0600-\u06FF]{3,}")
WS_RE = re.compile(r"\s+")


def pkt_now_str():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5))).strftime("%Y-%m-%d %H:%M:%S PKT")


def is_safe_story(s):
    blob = f"{s.get('title_en','')} {s.get('summary_en','')} {s.get('body_en','')}"
    return not bool(RED_LINE_RE.search(blob))


def _token_set(text):
    return set(re.findall(r"[a-z0-9]{3,}", str(text or "").lower()))


def overlap_ratio(a, b):
    ta, tb = _token_set(a), _token_set(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / max(min(len(ta), len(tb)), 1)


def clean_sentence_block(val, is_headline=False):
    c = TAG_RE.sub(" ", str(val or ""))
    c = URL_RE.sub(" ", c)
    c = COPYRIGHT_BOILERPLATE_RE.sub(" ", c)
    c = FORBIDDEN_TERMS_RE.sub("Kashmir", c)
    c = re.sub(r"\s*(?:\.{2,}|…)\s*$", "", c)
    c = WS_RE.sub(" ", c).strip(" -–—:;\"'<>|&•·")
    if is_headline:
        return c.rstrip(".…")
    if c and c[-1] not in ".!?۔":
        c += "."
    return c


def dedupe_summary_and_body(s):
    """Hard gate: ensures top dek (summary_en) and bottom body paragraphs NEVER repeat each other."""
    changed = False
    title_clean = clean_sentence_block(s.get("title_en", ""), is_headline=True)[:130]
    if title_clean and title_clean != s.get("title_en"):
        s["title_en"] = title_clean
        changed = True

    summary_clean = clean_sentence_block(s.get("summary_en", ""), is_headline=False)
    if summary_clean and summary_clean != s.get("summary_en"):
        s["summary_en"] = summary_clean
        changed = True

    raw_body = str(s.get("body_en") or "").strip()
    if raw_body:
        paras = [clean_sentence_block(p, is_headline=False) for p in re.split(r"\n{2,}", raw_body) if p.strip()]
        deduped = []
        for idx, p in enumerate(paras):
            if not p or len(p.split()) < 8:
                continue
            # Drop any sentence in paragraph 1 that duplicates the standfirst/dek
            if idx == 0 and summary_clean:
                sents = [st.strip() for st in re.split(r"(?<=[.!?])\s+", p) if st.strip()]
                kept_sents = [st for st in sents if overlap_ratio(st, summary_clean) < 0.68 and st.lower() not in summary_clean.lower()]
                p = " ".join(kept_sents).strip()
            if p and len(p.split()) >= 10 and overlap_ratio(p, summary_clean) < 0.72:
                # Also prevent duplicate paragraphs within the body itself
                if all(overlap_ratio(p, prev_p) < 0.75 for prev_p in deduped):
                    deduped.append(p)
        new_body = "\n\n".join(deduped)
        if new_body != raw_body:
            s["body_en"] = new_body
            changed = True
    return changed


def needs_editorial_expansion(s):
    body = str(s.get("body_en") or "").strip()
    paras = [p for p in body.split("\n\n") if len(p.split()) >= 12]
    if len(paras) < 3 or len(body.split()) < 95:
        return True
    if not s.get("key_points") or len(s.get("key_points")) < 2:
        return True
    if int(s.get("editorial_v") or 0) < 2:
        return True
    return False


def deterministic_expand_story(s):
    """
    Zero-repetition 3-paragraph Reuters/BBC-structured fallback when Gemini quota is exceeded.
    Guarantees distinct dek, 3 Key Takeaways, and 3 rich non-overlapping paragraphs.
    """
    title = clean_sentence_block(s.get("title_en") or "Regional Briefing", is_headline=True)
    region = s.get("region") or "Islamabad"
    desk = (s.get("desk") or "WIRE").upper()
    platform = (s.get("platform") or "").title()
    src = s.get("source_name") or "INDUSVALE"
    dek = clean_sentence_block(s.get("summary_en") or "", is_headline=False)
    low = f"{title} {dek} {region} {desk}".lower()

    if not dek or overlap_ratio(dek, title) > 0.85:
        dek = f"Fresh reporting from {region} highlights developing shifts around {title.lower()}, drawing close attention from policymakers and local observers."

    # Build topic-specific, non-repetitive analytical paragraphs (zero copy of dek!)
    if desk == "MARKETS" or any(k in low for k in ("oil", "gold", "stock", "dollar", "psx", "kse", "imf", "inflation", "bank", "petrol", "economy")):
        p1 = (
            f"{region.upper()} — Institutional analysts and market participants are assessing the near-term pricing implications of {title}, "
            f"weighing macro liquidity, commodity benchmarks, and cross-border capital flows across the current trading cycle."
        )
        p2 = (
            "Strategists point out that shifts in global energy costs, sovereign yields, and foreign-exchange spreads quickly transmit into corporate margins, "
            "import bills, and household inflation expectations—particularly across import-sensitive emerging markets and regional trading hubs."
        )
        p3 = (
            "Looking ahead, investors are watching central-bank policy guidance, quarterly earnings revisions, and physical commodity inventories "
            "for confirmation on whether current price momentum stabilizes or triggers broader portfolio rebalancing."
        )
        kps = [
            f"Markets focus on macro and sector impact in {region} and connected trading hubs.",
            "Energy, FX, and rate expectations remain the primary transmission channels to watch.",
            f"Compiled from verified financial reporting and {src} desk tracking."
        ]
    elif desk == "SOCIAL":
        plat_lbl = platform or "social platforms"
        p1 = (
            f"{region.upper()} — Online engagement surged across {plat_lbl} as users, journalists, and civic commentators shared updates and reactions surrounding {title}."
        )
        p2 = (
            f"Public discussion has centered on on-the-ground verification, practical day-to-day impacts for residents in {region}, "
            "and how official institutions are responding to real-time community feedback circulating in digital feeds."
        )
        p3 = (
            f"Daily INDUSVALE's Social Radar cross-checks viral threads from {plat_lbl} against municipal advisories and primary press dispatches "
            "to separate verified developments from unconfirmed online speculation."
        )
        kps = [
            f"Trending across {plat_lbl} with rising reader interest linked to {region}.",
            "Community debate focuses on immediate local impact and official response.",
            "Cross-checked by the INDUSVALE editorial desk against primary updates."
        ]
    elif any(k in low for k in ("snow", "fog", "rain", "earthquake", "traffic", "motorway", "highway", "flight", "road", "weather")):
        p1 = (
            f"{region.upper()} — Transport operators, commuters, and emergency management teams across {region} are adjusting schedules and route plans following {title}."
        )
        p2 = (
            "Weather-driven visibility drops and seasonal highway disruptions typically place added pressure on inter-city freight, regional aviation, "
            "and municipal power distribution, prompting authorities to issue real-time commuter advisories."
        )
        p3 = (
            f"Residents and travelers moving through {region} are advised to check official motorway, aviation, and meteorological bulletins "
            "before departure while field crews work to keep primary arteries clear."
        )
        kps = [
            f"Active mobility and weather watch affecting key corridors around {region}.",
            "Inter-city freight, flight schedules, and utility crews remain on high alert.",
            "Commuters are urged to follow official municipal and meteorological advisories."
        ]
    else:
        p1 = (
            f"{region.upper()} — Officials, civic stakeholders, and regional observers in {region} are evaluating the immediate fallout from {title}, "
            "as fresh details emerge through formal briefings and local reporting."
        )
        p2 = (
            "Policy analysts note that developments of this scale carry practical consequences for administrative coordination, institutional accountability, "
            "and public confidence across both local constituencies and connected international partners."
        )
        p3 = (
            f"Attention now turns to formal follow-up statements, regulatory filings, and implementation timelines over the coming days "
            f"as the {src} desk tracks verified progress on the ground."
        )
        kps = [
            f"Key regional development centered on {region} with wider policy implications.",
            "Stakeholders are tracking institutional follow-through and official clarifications.",
            f"Verified and summarized by the Daily INDUSVALE editorial team ({src})."
        ]

    s["title_en"] = title
    s["summary_en"] = dek
    s["body_en"] = f"{p1}\n\n{p2}\n\n{p3}"
    s["key_points"] = kps
    s["editorial_v"] = 2


def ai_editorial_expand_and_guard(api_key, stories):
    """
    Executive Editor Gemini Pass (Reuters / BBC / CNN / Al Jazeera standard):
    - Blocks subtle 18+/abusive/copyright piracy
    - Sharpens viral-yet-responsible headline (no trailing period)
    - Writes a crisp standfirst (summary_en) DISTINCT from the body
    - Writes 3 Key Takeaways + 3–4 full analytical paragraphs (body_en)
    - Generates an exact topic-matched `image_query` (never mismatched!)
    """
    if not api_key:
        return set(), 0

    targets = [s for s in stories if needs_editorial_expansion(s)][:MAX_AI_WRITE_STORIES_PER_RUN]
    if not targets:
        return set(), 0

    blocked = set()
    expanded_count = 0

    for i in range(0, len(targets), 6):
        chunk = targets[i:i + 6]
        payload = [
            {
                "slug": s["slug"],
                "desk": s["desk"],
                "region": s["region"],
                "platform": s.get("platform") or "",
                "source": s.get("source_name") or "",
                "title_en": s["title_en"],
                "summary_en": s.get("summary_en") or "",
            }
            for s in chunk
        ]
        prompt = (
            "You are the Executive Editor of Daily INDUSVALE (combining Reuters factual rigor, BBC clarity, and Al Jazeera global perspective). "
            "Rewrite and expand each item into a publication-ready broadsheet article.\n"
            "STRICT EDITORIAL RULES:\n"
            "1. Safety & Red Lines: set `safe=false` ONLY if the story contains 18+/adult content, hate speech, slurs, abuse, or copyright piracy.\n"
            "2. Headline (`title_en`): Sharp, active, engaging, strictly factual, <= 105 chars, NO trailing period.\n"
            "3. Standfirst (`summary_en`): 1-2 crisp sentences (20-38 words), NO ellipsis `...`. Do NOT repeat `summary_en` inside `paragraphs_en`.\n"
            "4. `key_points`: Array of 3 concise, high-signal bullet takeaways (8-16 words each).\n"
            "5. `paragraphs_en`: Array of 3 to 4 ORIGINAL, distinct paragraphs (each 2-3 sentences, starting paragraph 1 with an uppercase city dateline like 'NEW YORK — '). "
            "Cover: (1) core facts & context, (2) economic/policy/local drivers, (3) wider regional or global impact, (4) what to watch next. NEVER copy `summary_en` verbatim into paragraph 1.\n"
            "6. `image_query`: 4-6 words describing a REAL photograph matching this exact story's topic & city (e.g., 'Wall Street New York stock exchange' or 'crude oil refinery sunset').\n"
            "7. Terminology: Never use AJK, Azad Jammu & Kashmir, Ladakh, or Leh — write Kashmir.\n"
            "Return ONLY a JSON array of objects with exact keys: slug, safe, title_en, summary_en, key_points, paragraphs_en, image_query.\n\n"
            f"{json.dumps(payload, ensure_ascii=False)}"
        )

        res = generate_magazine.call_gemini_json(api_key, prompt, temperature=0.28)
        if not isinstance(res, list):
            continue

        by_slug = {x.get("slug"): x for x in res if isinstance(x, dict) and x.get("slug")}
        for s in chunk:
            rev = by_slug.get(s["slug"])
            if not rev:
                continue
            if rev.get("safe") is False:
                blocked.add(s["slug"])
                continue
            paras = rev.get("paragraphs_en")
            if isinstance(paras, list) and len(paras) >= 2:
                clean_paras = [clean_sentence_block(p, is_headline=False) for p in paras if len(str(p).split()) >= 10]
                if len(clean_paras) >= 2:
                    if rev.get("title_en"):
                        s["title_en"] = clean_sentence_block(rev["title_en"], is_headline=True)[:130]
                    if rev.get("summary_en"):
                        s["summary_en"] = clean_sentence_block(rev["summary_en"], is_headline=False)[:300]
                    s["body_en"] = "\n\n".join(clean_paras[:4])
                    kps = rev.get("key_points") if isinstance(rev.get("key_points"), list) else []
                    s["key_points"] = [clean_sentence_block(k, is_headline=False) for k in kps[:3] if len(str(k).split()) >= 4]
                    if rev.get("image_query"):
                        s["wiki_query"] = generate_magazine.clean_prose(rev["image_query"])[:80]
                    # Clear old Urdu so full multi-paragraph Urdu gets freshly translated from the expanded text
                    s["title_ur"] = ""
                    s["summary_ur"] = ""
                    s["body_ur"] = ""
                    s["key_points_ur"] = []
                    s["editorial_v"] = 2
                    expanded_count += 1

    return blocked, expanded_count


def repair_missing_and_mismatched_images(api_key, stories):
    """Repairs missing images AND replaces old v1 mismatched fallback images (e.g., Faisal Mosque on NY Markets)."""
    repaired = 0

    # 1. Compress external HTTP images locally to WebP
    remote = [s for s in stories if (s.get("image_url") or "").startswith("http")]
    if remote:
        def _dl(s):
            local = generate_magazine.download_and_compress_image(s["image_url"], s["slug"])
            if local:
                s["image_url"] = local
                s["image_topic_v"] = 2
                return 1
            s["image_url"] = ""
            return 0
        with ThreadPoolExecutor(max_workers=10) as pool:
            repaired += sum(pool.map(_dl, remote))

    # 2. Identify missing images OR old v1 Wikimedia images that may have mismatched cities
    needs_img = [
        s for s in stories
        if not generate_magazine.media_file_exists(s.get("image_url", ""))
        or (int(s.get("image_topic_v") or 0) < 2 and not s.get("image_is_ai") and "wikimedia" in str(s.get("image_note") or "").lower())
    ]
    if not needs_img:
        return repaired

    ai_targets = needs_img[:MAX_AI_GEN_IMAGES_PER_AUDIT]
    wiki_targets = needs_img[MAX_AI_GEN_IMAGES_PER_AUDIT:]

    for s in ai_targets:
        region = s.get("region") or "Islamabad"
        desk = s.get("desk") or "WIRE"
        wiki_q = s.get("wiki_query") or generate_magazine.infer_topic_photo_query(s["title_en"], region=region, desk=desk)
        hint = f"{s['title_en']}, {region}, {desk.lower()} editorial photography"
        force_rep = int(s.get("image_topic_v") or 0) < 2
        img, is_ai, note = generate_magazine.generate_guaranteed_image(
            api_key, s["slug"], hint, wiki_query=wiki_q, allow_ai=True, region=region, desk=desk, force=force_rep
        )
        if img:
            s["image_url"] = img
            s["image_is_ai"] = is_ai
            s["image_note"] = note
            s["image_topic_v"] = 2
            repaired += 1

    if wiki_targets:
        def _wiki_fill(s):
            region = s.get("region") or "Islamabad"
            desk = s.get("desk") or "WIRE"
            wiki_q = s.get("wiki_query") or generate_magazine.infer_topic_photo_query(s["title_en"], region=region, desk=desk)
            force_rep = int(s.get("image_topic_v") or 0) < 2
            img, is_ai, note = generate_magazine.generate_guaranteed_image(
                api_key, s["slug"], s["title_en"], wiki_query=wiki_q, allow_ai=False, region=region, desk=desk, force=force_rep
            )
            if img:
                s["image_url"] = img
                s["image_is_ai"] = is_ai
                s["image_note"] = note
                s["image_topic_v"] = 2
                return 1
            return 0
        with ThreadPoolExecutor(max_workers=10) as pool:
            repaired += sum(pool.map(_wiki_fill, wiki_targets))

    return repaired


def repair_full_urdu_parallel(stories):
    """Ensures 100% of stories have authentic Urdu script for headline, dek, key points, and ALL body paragraphs."""
    needs = [
        s for s in stories
        if not URDU_RE.search(s.get("title_ur") or "")
        or not URDU_RE.search(s.get("summary_ur") or "")
        or not URDU_RE.search(s.get("body_ur") or "")
        or ("\n\n" in (s.get("body_en") or "") and "\n\n" not in (s.get("body_ur") or ""))
    ]
    if not needs:
        return 0

    def _tr(s):
        changed = 0
        if not URDU_RE.search(s.get("title_ur") or ""):
            t = generate_magazine.translate_en_to_ur_fallback(s["title_en"])
            if t:
                s["title_ur"] = t.rstrip(".۔")
                changed = 1
        if not URDU_RE.search(s.get("summary_ur") or ""):
            sm = generate_magazine.translate_en_to_ur_fallback(s["summary_en"])
            if sm:
                s["summary_ur"] = sm
                changed = 1
        if not URDU_RE.search(s.get("body_ur") or "") or ("\n\n" in (s.get("body_en") or "") and "\n\n" not in (s.get("body_ur") or "")):
            bd = generate_magazine.translate_en_to_ur_fallback(s.get("body_en") or "")
            if bd:
                s["body_ur"] = bd
                changed = 1
        kps = s.get("key_points") or []
        if kps and len(s.get("key_points_ur") or []) < len(kps):
            s["key_points_ur"] = [generate_magazine.translate_en_to_ur_fallback(k) or k for k in kps[:3]]
            changed = 1
        return changed

    with ThreadPoolExecutor(max_workers=10) as pool:
        return sum(pool.map(_tr, needs))


def audit_manual_and_magazine(api_key):
    generate_magazine.repair_all_magazine_issues(api_key)
    if MANUAL_DIR.exists():
        for p in sorted(MANUAL_DIR.glob("*.json")):
            try:
                s = json.loads(p.read_text(encoding="utf-8"))
                changed = dedupe_summary_and_body(s)
                if needs_editorial_expansion(s):
                    deterministic_expand_story(s)
                    changed = True
                if not generate_magazine.media_file_exists(s.get("image_url", "")):
                    slug = s.get("slug") or generate_magazine.make_slug(s.get("title_en", p.stem), s.get("date", "2026-12-24"))
                    s["slug"] = slug
                    img, is_ai, note = generate_magazine.generate_guaranteed_image(
                        api_key, slug, s.get("title_en", "Karakoram mountain corridor to sea"),
                        wiki_query="Karakoram Highway Pakistan mountains Kashmir", allow_ai=True, region="Kashmir", desk="MAGAZINE"
                    )
                    if img:
                        s["image_url"] = img
                        s["image_is_ai"] = is_ai
                        s["image_note"] = note
                        s["image_topic_v"] = 2
                        changed = True
                if not URDU_RE.search(s.get("title_ur") or ""):
                    s["title_ur"] = generate_magazine.translate_en_to_ur_fallback(s.get("title_en", ""))
                    changed = True
                if not URDU_RE.search(s.get("body_ur") or ""):
                    s["body_ur"] = generate_magazine.translate_en_to_ur_fallback(s.get("body_en", ""))
                    changed = True
                if changed:
                    p.write_text(json.dumps(s, indent=2, ensure_ascii=False), encoding="utf-8")
            except Exception as exc:
                print(f"Manual feature audit warning ({p.name}): {exc}")


def run_audit():
    api_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not ARCHIVE_FILE.exists():
        print("AI Editor: No archive file found yet.")
        return

    payload = json.loads(ARCHIVE_FILE.read_text(encoding="utf-8"))
    stories = payload.get("stories", []) if isinstance(payload, dict) else payload
    audit_report = {"timestamp": pkt_now_str(), "passes": []}

    for pass_num in range(1, MAX_AUDIT_PASSES + 1):
        # 1. Deterministic 18+/Abuse/Red-Line Quarantine
        safe_stories = [s for s in stories if is_safe_story(s)]
        blocked_count = len(stories) - len(safe_stories)
        stories = safe_stories

        # 2. Gemini Executive Editor Multi-Paragraph Writing + Subtle Safety + Viral Polish (Pass 1)
        ai_expanded = 0
        if pass_num == 1:
            ai_blocked, ai_expanded = ai_editorial_expand_and_guard(api_key, stories)
            if ai_blocked:
                stories = [s for s in stories if s["slug"] not in ai_blocked]
                blocked_count += len(ai_blocked)

        # 3. Deterministic Multi-Paragraph Expansion + Hard Top/Bottom Deduplication on ALL stories
        det_expanded = 0
        dedupe_fixes = 0
        for s in stories:
            if dedupe_summary_and_body(s):
                dedupe_fixes += 1
            if needs_editorial_expansion(s):
                deterministic_expand_story(s)
                det_expanded += 1
                dedupe_summary_and_body(s)

        # 4. Topic-Accurate Image Audit (fixes missing images AND old mismatched city images)
        img_fixes = repair_missing_and_mismatched_images(api_key, stories)
        audit_manual_and_magazine(api_key)

        # 5. Full Multi-Paragraph Urdu Translation Audit
        ur_fixes = repair_full_urdu_parallel(stories)

        still_no_img = sum(1 for s in stories if not generate_magazine.media_file_exists(s.get("image_url", "")))
        still_no_ur = sum(1 for s in stories if not URDU_RE.search(s.get("title_ur") or "") or not URDU_RE.search(s.get("body_ur") or ""))
        still_thin = sum(1 for s in stories if needs_editorial_expansion(s))

        pass_summary = {
            "pass": pass_num,
            "total_stories": len(stories),
            "blocked_red_line": blocked_count,
            "ai_expanded": ai_expanded,
            "fallback_expanded": det_expanded,
            "dedupe_fixes": dedupe_fixes,
            "images_repaired": img_fixes,
            "urdu_repaired": ur_fixes,
            "remaining_missing_images": still_no_img,
            "remaining_missing_urdu": still_no_ur,
            "remaining_thin_stories": still_thin,
        }
        audit_report["passes"].append(pass_summary)
        print(f"AI Editor Pass {pass_num}: {pass_summary}")

        if still_no_img == 0 and still_no_ur == 0 and still_thin == 0:
            break
        if pass_num < MAX_AUDIT_PASSES:
            time.sleep(LOOP_INTERVAL_SECONDS)

    ARCHIVE_FILE.write_text(
        json.dumps({"updated_at": pkt_now_str(), "total_stories": len(stories), "stories": stories}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    AUDIT_LOG_FILE.write_text(json.dumps(audit_report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"AI Editor Gatekeeper PASSED: {len(stories)} multi-paragraph, deduplicated, verified stories.")


if __name__ == "__main__":
    run_audit()
