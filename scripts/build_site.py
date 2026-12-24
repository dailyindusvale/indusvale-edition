import html
import json
import os
from pathlib import Path
import re
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
MANUAL_DIR = ROOT / "content" / "manual"
AUTO_LATEST = ROOT / "content" / "auto" / "latest.json"
MARKET_FILE = ROOT / "data" / "market.json"
DIST_DIR = ROOT / "dist"


def resolve_signup_endpoint():
    for candidate in (
        os.environ.get("SIGNUP_ENDPOINT", ""),
        os.environ.get("APPS_SCRIPT_URL", ""),
    ):
        val = candidate.strip()
        if val:
            return val
    endpoint_file = ROOT / ".signup_endpoint"
    if endpoint_file.exists():
        return endpoint_file.read_text(encoding="utf-8").strip()
    return ""


SIGNUP_ENDPOINT = resolve_signup_endpoint()

# Original Brand Book v3.0 Emblem (Himalayan peaks, Indus wave, Chinar leaf, Obsidian/Red/Gold)
LOGO_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="40" height="40" fill="none" aria-hidden="true" style="flex-shrink:0;display:block;">
  <rect width="64" height="64" rx="11" fill="#111317" stroke="#D4AF37" stroke-width="2.5"/>
  <path d="M10 44L25 22L35 35L43 26L54 44H10Z" fill="#E6ECF2"/>
  <path d="M10 49C18 44 26 53 34 48C42 43 48 51 54 47V54H10V49Z" fill="#C8102E"/>
  <path d="M47 11C51 14 52 19 48 23C44 20 43 15 47 11Z" fill="#2E6F2B"/>
</svg>"""
FAVICON_URI = "data:image/svg+xml," + quote(LOGO_SVG)

# Strict city-only dropdown labels (provincial & Kashmir matching handled silently under the hood)
CITIES = [
    ("ALL", "", "", "All Cities", ["all"]),
    ("Karachi", "24.8607", "67.0011", "Karachi", ["karachi", "sindh", "hyderabad", "psx", "kse"]),
    ("Lahore", "31.5204", "74.3587", "Lahore", ["lahore", "punjab", "multan", "faisalabad", "sialkot"]),
    ("Islamabad", "33.6844", "73.0479", "Islamabad", ["islamabad", "rawalpindi", "federal", "capital"]),
    ("Quetta", "30.1798", "66.9750", "Quetta", ["quetta", "balochistan", "gwadar"]),
    ("Peshawar", "34.0151", "71.5249", "Peshawar", ["peshawar", "khyber", "kp", "kpk", "swat"]),
    ("Muzaffarabad", "34.3700", "73.4711", "Muzaffarabad", ["muzaffarabad", "kashmir", "poonch", "bagh", "rawalakot"]),
    ("Mirpur", "33.1478", "73.7518", "Mirpur", ["mirpur", "kashmir", "kotli", "bhimber"]),
    ("Skardu", "35.2971", "75.6333", "Skardu", ["skardu", "kashmir", "baltistan"]),
    ("Gilgit", "35.9208", "74.3080", "Gilgit", ["gilgit", "kashmir"]),
    ("Srinagar", "34.0837", "74.7973", "Srinagar", ["srinagar", "kashmir", "jammu", "valley"]),
    ("Singapore", "1.3521", "103.8198", "Singapore", ["singapore"]),
    ("Dubai", "25.2048", "55.2708", "Dubai", ["dubai", "uae", "gulf"]),
    ("Kuala Lumpur", "3.1390", "101.6869", "Kuala Lumpur", ["kuala lumpur", "malaysia"]),
    ("Sydney", "-33.8688", "151.2093", "Sydney", ["sydney", "australia"]),
    ("Auckland", "-36.8485", "174.7633", "Auckland", ["auckland", "new zealand"]),
    ("Tokyo", "35.6762", "139.6503", "Tokyo", ["tokyo", "japan"]),
    ("Berlin", "52.5200", "13.4050", "Berlin", ["berlin", "germany"]),
    ("Paris", "48.8566", "2.3522", "Paris", ["paris", "france"]),
    ("London", "51.5072", "-0.1276", "London", ["london", "uk", "britain"]),
    ("Oslo", "59.9139", "10.7522", "Oslo", ["oslo", "norway"]),
    ("Barcelona", "41.3874", "2.1686", "Barcelona", ["barcelona", "spain"]),
    ("New York", "40.7128", "-74.0060", "New York", ["new york", "nyc", "usa", "wall street"]),
    ("Houston", "29.7604", "-95.3698", "Houston", ["houston", "texas", "crude"]),
    ("Las Vegas", "36.1699", "-115.1398", "Las Vegas", ["las vegas", "vegas"]),
    ("Rio de Janeiro", "-22.9068", "-43.1729", "Rio de Janeiro", ["rio de janeiro", "rio", "brazil"]),
    ("Cairo", "30.0444", "31.2357", "Cairo", ["cairo", "egypt"]),
    ("Moscow", "55.7558", "37.6173", "Moscow", ["moscow", "russia"]),
    ("Tel Aviv", "32.0853", "34.7818", "Tel Aviv", ["tel aviv", "israel"]),
]

PULSE_CITIES = ["Islamabad", "Karachi", "Lahore", "Muzaffarabad", "Srinagar", "Skardu", "Dubai", "London", "Singapore", "New York"]

TAG_RE = re.compile(r"<[^>]+>")
ENCODED_TAG_RE = re.compile(r"&lt;[^&]*&gt;", re.IGNORECASE)
FRAGMENT_TAG_RE = re.compile(r"</?\s*(?:a|p|div|span|br|font|href|target)[^>]*>", re.IGNORECASE)
URL_RE = re.compile(r"https?://\S+|www\.\S+|href\s*=\s*['\"]?[^'\">\s]+|target\s*=\s*['\"]?[^'\">\s]+", re.IGNORECASE)
WS_RE = re.compile(r"\s+")
FORBIDDEN_TERMS_RE = re.compile(r"\b(ajk|azad jammu\s*&?\s*kashmir|ladakh|leh)\b", re.IGNORECASE)


def clean_text(raw, max_len=1100):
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
    text = WS_RE.sub(" ", text).strip(" -–—:;\"'<>")
    if max_len and len(text) > max_len:
        text = text[:max_len].rsplit(" ", 1)[0].rstrip(".,;:") + "."
    return text


def load_stories():
    auto_stories, manual_stories = [], []
    if AUTO_LATEST.exists():
        try:
            payload = json.loads(AUTO_LATEST.read_text(encoding="utf-8"))
            for s in payload.get("stories", []):
                s.setdefault("desk", "WIRE")
                auto_stories.append(s)
        except Exception as exc:
            print(f"Skip auto latest.json: {exc}")
    if MANUAL_DIR.exists():
        for p in sorted(MANUAL_DIR.glob("*.json"), reverse=True):
            try:
                item = json.loads(p.read_text(encoding="utf-8"))
                item.setdefault("desk", "MAGAZINE")
                item["manual"] = True
                manual_stories.append(item)
            except Exception as exc:
                print(f"Skip manual {p.name}: {exc}")
    return auto_stories + manual_stories


def delta_badge(curr, prev):
    try:
        c, p = float(curr), float(prev)
        if p == 0:
            return ""
        pct = ((c - p) / p) * 100
        if abs(pct) < 0.01:
            return '<span class="delta flat">0.00%</span>'
        return f'<span class="delta {"up" if pct > 0 else "down"}">{"▲" if pct > 0 else "▼"} {abs(pct):.2f}%</span>'
    except Exception:
        return ""


def render_story(s, idx, is_lead=False):
    desk = html.escape((s.get("desk") or "WIRE").upper())
    title_en = clean_text(s.get("title_en", ""), 140)
    title_ur = clean_text(s.get("title_ur", title_en), 160) or title_en
    summary_en = clean_text(s.get("summary_en") or s.get("body_en") or "", 420 if is_lead else 260)
    summary_ur = clean_text(s.get("summary_ur") or s.get("summary_en") or "", 420 if is_lead else 280) or summary_en
    body_en = clean_text(s.get("body_en") or s.get("summary_en") or "", 1100)
    region = clean_text(s.get("region", "Kashmir"), 40)
    date = clean_text(s.get("date", ""), 20)
    src = clean_text(s.get("source_name", "INDUSVALE"), 35)
    word_count = max(len(body_en.split()), 45)
    read_min = max(1, round(word_count / 180))
    pin = '<span class="pin">LEAD DISPATCH</span>' if is_lead else ('<span class="pin">FEATURE</span>' if s.get("manual") else "")
    search_blob = f"{title_en} {body_en} {region} {desk} {src}".lower()
    lead_cls = " lead" if is_lead else ""
    return f"""
    <article class="story{lead_cls}" data-desk="{desk}" data-idx="{idx}" data-search="{html.escape(search_blob)}">
      <div class="meta">
        <span class="badge desk-{desk.lower()}">{desk}</span>
        {pin}
        <span class="meta-region">{html.escape(region)}</span>
        <span class="mono meta-date">{html.escape(date)}</span>
        <span class="mono meta-read">{read_min} min read</span>
      </div>
      <h2 class="en" data-open="{idx}">{html.escape(title_en)}</h2>
      <h2 class="ur" dir="rtl" data-open="{idx}">{html.escape(title_ur)}</h2>
      <p class="en story-copy">{html.escape(summary_en)}</p>
      <p class="ur story-copy" dir="rtl">{html.escape(summary_ur)}</p>
      <div class="foot">
        <span class="src-label">{html.escape(src)}</span>
        <div class="foot-actions">
          <button class="read-btn" type="button" data-open="{idx}">Read</button>
          <button class="share-btn" type="button" data-share="{idx}">Share</button>
        </div>
      </div>
    </article>"""


def main():
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    market = json.loads(MARKET_FILE.read_text(encoding="utf-8")) if MARKET_FILE.exists() else {}
    prev = market.get("prev") or {}
    stories = load_stories()

    if not stories:
        stories = [{
            "desk": "WIRE",
            "region": "Islamabad",
            "date": "",
            "title_en": "Edition warming up",
            "title_ur": "ایڈیشن تیار ہو رہا ہے",
            "summary_en": "Live dispatches populate automatically on each 3-hour edition cycle.",
            "summary_ur": "اگلے ایڈیشن میں تفصیلات شامل ہوں گی۔",
            "body_en": "Live dispatches populate automatically on each 3-hour edition cycle across markets, desks, and cities.",
            "source_name": "INDUSVALE",
        }]

    # Split stories cleanly: top 7 in the Hero+Sidebar zone (1 lead + 6 cards = 3 balanced rows),
    # remaining stories in the full-width 3-column lower broadsheet (zero empty right space!)
    top_stories = stories[:7]
    lower_stories = stories[7:]

    top_grid_html = "\n".join(render_story(s, i, is_lead=(i == 0)) for i, s in enumerate(top_stories))
    lower_grid_html = "\n".join(render_story(s, i + len(top_stories), is_lead=False) for i, s in enumerate(lower_stories))

    social_cards = [(i, s) for i, s in enumerate(stories) if (s.get("desk") or "").upper() == "SOCIAL"]
    rail_source = social_cards[:6] if len(social_cards) >= 4 else list(enumerate(stories[:6]))
    rail_html = "".join(
        f'<li class="rail-item" data-open="{i}"><span class="rail-desk">{html.escape((s.get("desk") or "WIRE").upper())}</span>'
        f'<span class="en">{html.escape(clean_text(s.get("title_en",""), 110))}</span>'
        f'<span class="ur" dir="rtl">{html.escape(clean_text(s.get("title_ur", s.get("title_en","")), 130))}</span></li>'
        for i, s in rail_source
    )

    pulse_chips_html = "".join(
        f'<button class="pulse-chip" type="button" data-jump-city="{html.escape(c)}">{html.escape(c)}</button>'
        for c in PULSE_CITIES
    )

    city_options_html = "\n".join(
        f'<option value="{html.escape(val)}">{html.escape(label)}</option>'
        for val, _, _, label, _ in CITIES
    )
    city_meta_js = json.dumps({
        val: {"lat": lat, "lon": lon, "label": label, "keywords": kw}
        for val, lat, lon, label, kw in CITIES
    })

    ticker_text = "  •  ".join([
        f"USD/PKR {market.get('usd_pkr', '-')}",
        f"GBP/PKR {market.get('gbp_pkr', '-')}",
        f"AED/PKR {market.get('aed_pkr', '-')}",
        f"SAR/PKR {market.get('sar_pkr', '-')}",
        f"GOLD/TOLA PKR {market.get('gold_pkr_tola', '-')}",
        f"WTI ${market.get('wti_usd', '-')}",
        f"BRENT ${market.get('brent_usd', '-')}",
        f"KSE-100 {market.get('kse100', '-')}",
        f"PETROL PKR {market.get('petrol_pkr', '-')}",
    ])

    stories_json = json.dumps([
        {
            "desk": (s.get("desk") or "WIRE").upper(),
            "region": clean_text(s.get("region", "Kashmir"), 40),
            "date": clean_text(s.get("date", ""), 20),
            "title_en": clean_text(s.get("title_en", ""), 140),
            "title_ur": clean_text(s.get("title_ur", s.get("title_en", "")), 160),
            "body_en": clean_text(s.get("body_en") or s.get("summary_en") or "", 1400),
            "summary_ur": clean_text(s.get("summary_ur") or s.get("summary_en") or "", 1000),
            "source_name": clean_text(s.get("source_name", "INDUSVALE"), 35),
        }
        for s in stories
    ], ensure_ascii=False).replace("</", "<\\/")

    endpoint_js = json.dumps(SIGNUP_ENDPOINT)
    print(f"build_site: stories={len(stories)} endpoint_baked={bool(SIGNUP_ENDPOINT)}")

    lower_section_html = ""
    if lower_stories:
        lower_section_html = f"""
    <section class="lower-band" id="lower-band">
      <div class="band-head">
        <div class="band-title-wrap">
          <span class="band-kicker mono">GLOBAL &amp; MARKETS EDITION</span>
          <h3 class="band-title">Across the Wire</h3>
        </div>
        <span class="band-rule"></span>
      </div>
      <div class="full-grid" id="lower-grid">
        {lower_grid_html}
      </div>
    </section>"""

    page = f"""<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Daily INDUSVALE — Global Broadsheet &amp; Markets Terminal</title>
  <meta name="description" content="Bilingual digital broadsheet and live markets terminal covering Pakistan, Kashmir, and global financial capitals." />
  <link rel="icon" type="image/svg+xml" href="{FAVICON_URI}" />
  <link rel="apple-touch-icon" href="{FAVICON_URI}" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;700&family=Montserrat:wght@700;800;900&family=Noto+Nastaliq+Urdu:wght@400;700&display=swap" rel="stylesheet" />
  <style>
    :root {{
      --bg:#0B0D11; --surface:#12161D; --surface2:#181E28; --rule:#262E3B;
      --ink:#F4F6FA; --ink2:#9CA8BA; --red:#C8102E; --green:#2E6F2B; --gold:#D4AF37;
      --tape:#06080B; --hdr:rgba(11,13,17,.94); --shadow:0 12px 32px rgba(0,0,0,.34);
    }}
    html[data-theme="light"] {{
      --bg:#F6F4EE; --surface:#FFFFFF; --surface2:#EFECE4; --rule:#DBD5C8;
      --ink:#111317; --ink2:#505B6A; --red:#C8102E; --green:#2E6F2B; --gold:#9C7814;
      --tape:#111317; --hdr:rgba(246,244,238,.95); --shadow:0 10px 24px rgba(17,19,23,.07);
    }}
    * {{ box-sizing:border-box; min-width:0; }}
    html, body {{ margin:0; padding:0; overflow-x:hidden; background:var(--bg); color:var(--ink); font-family:'Inter',sans-serif; -webkit-font-smoothing:antialiased; }}
    body {{
      background:
        radial-gradient(1200px 460px at 90% -8%, rgba(200,16,46,.11), transparent 60%),
        radial-gradient(900px 420px at 8% -4%, rgba(46,111,43,.10), transparent 55%),
        var(--bg);
    }}
    .mono {{ font-family:'JetBrains Mono',monospace; font-variant-numeric:tabular-nums; }}
    .hidden {{ display:none !important; }}

    /* Live Tape */
    .tape {{ display:flex; align-items:center; height:32px; background:var(--tape); border-bottom:1px solid var(--rule); overflow:hidden; }}
    .tape-tag {{ flex-shrink:0; height:100%; padding:0 14px; display:flex; align-items:center; gap:6px; background:var(--red); color:#fff; font-size:10.5px; font-weight:800; letter-spacing:.12em; }}
    .tape-dot {{ width:6px; height:6px; border-radius:50%; background:#fff; animation:pulse 1.6s infinite; }}
    @keyframes pulse {{ 0%,100% {{ opacity:1; }} 50% {{ opacity:.3; }} }}
    .tape-mask {{ flex:1; overflow:hidden; }}
    .tape-track {{ display:inline-block; white-space:nowrap; padding-left:18px; font-size:11.5px; color:#E6ECF2; animation:ticker 50s linear infinite; }}
    .tape:hover .tape-track {{ animation-play-state:paused; }}
    @keyframes ticker {{ from {{ transform:translateX(0); }} to {{ transform:translateX(-50%); }} }}

    /* Masthead */
    header {{ position:sticky; top:0; z-index:40; backdrop-filter:blur(14px); background:var(--hdr); border-bottom:1px solid var(--rule); }}
    .hdr-inner {{ max-width:1560px; margin:0 auto; padding:11px 24px; display:flex; align-items:center; justify-content:space-between; gap:14px; flex-wrap:wrap; }}
    .brand {{ display:flex; align-items:center; gap:12px; text-decoration:none; color:inherit; }}
    .brand-stack {{ display:flex; flex-direction:column; line-height:1.05; }}
    .brand-kicker {{ font-size:9.5px; font-weight:800; letter-spacing:.26em; color:var(--gold); }}
    .brand-name {{ font-family:'Montserrat',sans-serif; font-size:21px; font-weight:900; letter-spacing:-.02em; }}
    .brand-name span {{ color:var(--red); }}

    .hdr-controls {{ display:flex; align-items:center; gap:8px; flex-wrap:wrap; }}
    .city-pill {{ display:flex; align-items:center; gap:8px; background:var(--surface); border:1px solid var(--rule); border-radius:8px; padding:4px 10px; font-size:12px; }}
    .city-pill select {{ background:var(--surface2); color:var(--ink); border:1px solid var(--rule); border-radius:6px; padding:5px 8px; font-size:12px; font-weight:600; }}
    .btn {{ background:var(--surface2); color:var(--ink); border:1px solid var(--rule); border-radius:8px; padding:8px 13px; font-size:12px; font-weight:700; cursor:pointer; white-space:nowrap; transition:border-color .15s, transform .1s; }}
    .btn:hover {{ border-color:var(--gold); }}
    .btn.accent {{ background:var(--red); border-color:var(--red); color:#fff; }}

    /* Container & Markets Strip */
    .container {{ max-width:1560px; margin:0 auto; padding:0 24px; }}
    .markets-strip {{ display:grid; grid-template-columns:repeat(7, minmax(0, 1fr)); gap:10px; margin-top:16px; }}
    @media (max-width:1180px) {{ .markets-strip {{ grid-template-columns:repeat(auto-fit, minmax(150px, 1fr)); }} }}
    .m-card {{ background:var(--surface); border:1px solid var(--rule); border-radius:10px; padding:11px 13px; box-shadow:var(--shadow); }}
    .m-lbl {{ font-size:10px; font-weight:700; letter-spacing:.08em; color:var(--ink2); text-transform:uppercase; }}
    .m-val {{ font-size:14px; font-weight:700; margin-top:4px; display:flex; align-items:center; justify-content:space-between; gap:4px; }}
    .delta {{ font-size:10px; font-weight:700; }}
    .delta.up {{ color:#16A34A; }} .delta.down {{ color:#DC2626; }} .delta.flat {{ color:var(--ink2); }}

    /* Navigation & Search Toolbar */
    .toolbar {{ display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; margin:16px 0 18px; padding-bottom:12px; border-bottom:1px solid var(--rule); }}
    .desks {{ display:flex; gap:6px; flex-wrap:wrap; }}
    .desk-tab {{ background:transparent; color:var(--ink2); border:1px solid var(--rule); border-radius:7px; padding:7px 14px; font-size:11.5px; font-weight:800; letter-spacing:.06em; cursor:pointer; transition:all .15s; }}
    .desk-tab.active {{ background:var(--ink); color:var(--bg); border-color:var(--ink); }}
    .search {{ background:var(--surface); color:var(--ink); border:1px solid var(--rule); border-radius:8px; padding:8px 14px; font-size:12.5px; width:250px; max-width:100%; }}

    .filter-bar {{ display:flex; align-items:center; justify-content:space-between; gap:12px; background:var(--surface); border:1px solid var(--gold); border-left:4px solid var(--green); border-radius:10px; padding:10px 16px; margin-bottom:18px; font-size:13px; font-weight:600; }}

    /* Zone 1: Top Broadsheet + 4-Module Sticky Intelligence Sidebar */
    .broadsheet {{ display:grid; grid-template-columns:minmax(0, 2.3fr) minmax(330px, 1fr); gap:24px; align-items:start; }}
    @media (max-width:1080px) {{ .broadsheet {{ grid-template-columns:1fr; }} }}
    .top-grid {{ display:grid; grid-template-columns:repeat(2, minmax(0, 1fr)); gap:18px; }}
    @media (max-width:720px) {{ .top-grid {{ grid-template-columns:1fr; }} }}

    .story {{ background:var(--surface); border:1px solid var(--rule); border-radius:12px; padding:22px; display:flex; flex-direction:column; gap:11px; box-shadow:var(--shadow); transition:border-color .16s, transform .16s; }}
    .story:hover {{ border-color:var(--gold); transform:translateY(-2px); }}
    .story.lead {{ grid-column:1 / -1; border-top:3px solid var(--gold); border-left:4px solid var(--red); padding:26px 28px; background:linear-gradient(155deg, var(--surface) 0%, var(--surface2) 100%); }}
    .meta {{ display:flex; align-items:center; gap:8px; flex-wrap:wrap; font-size:11px; color:var(--ink2); }}
    .badge {{ padding:2px 8px; border-radius:4px; font-size:10px; font-weight:800; letter-spacing:.07em; color:#fff; background:var(--red); }}
    .badge.desk-markets {{ background:var(--green); }} .badge.desk-social {{ background:#1D4ED8; }} .badge.desk-magazine {{ background:#9A5B13; }}
    .pin {{ background:var(--gold); color:#111317; padding:2px 8px; border-radius:4px; font-size:10px; font-weight:800; letter-spacing:.05em; }}
    .meta-read {{ margin-left:auto; opacity:.8; }}
    h2 {{ margin:0; font-size:18px; line-height:1.34; letter-spacing:-.015em; cursor:pointer; }}
    h2:hover {{ color:var(--gold); }}
    .story.lead h2 {{ font-size:26px; line-height:1.25; }}
    .story-copy {{ margin:0; color:var(--ink2); font-size:14px; line-height:1.65; display:-webkit-box; -webkit-line-clamp:4; -webkit-box-orient:vertical; overflow:hidden; }}
    .story.lead .story-copy {{ font-size:15px; -webkit-line-clamp:5; }}
    .ur {{ font-family:'Noto Nastaliq Urdu',serif; line-height:2.15; display:none; }}
    body.urdu .en {{ display:none; }} body.urdu .ur {{ display:block; }}
    .foot {{ margin-top:auto; padding-top:12px; border-top:1px solid var(--rule); display:flex; justify-content:space-between; align-items:center; gap:10px; }}
    .src-label {{ font-size:11px; font-weight:700; color:var(--ink2); letter-spacing:.03em; text-transform:uppercase; }}
    .foot-actions {{ display:flex; gap:6px; }}
    .read-btn {{ background:transparent; color:var(--ink); border:1px solid var(--rule); border-radius:7px; padding:6px 13px; font-size:12px; font-weight:700; cursor:pointer; }}
    .read-btn:hover {{ border-color:var(--gold); }}
    .share-btn {{ background:var(--red); color:#fff; border:none; border-radius:7px; padding:6px 13px; font-size:12px; font-weight:700; cursor:pointer; }}

    /* Right Intelligence Sidebar (4 purposeful modules) */
    .sidebar {{ position:sticky; top:74px; display:flex; flex-direction:column; gap:16px; }}
    .rail-card {{ background:var(--surface); border:1px solid var(--rule); border-radius:12px; padding:18px; box-shadow:var(--shadow); }}
    .rail-head {{ display:flex; align-items:center; justify-content:space-between; margin:0 0 12px; padding-bottom:9px; border-bottom:1px solid var(--rule); }}
    .rail-head h3 {{ margin:0; font-size:11px; font-weight:800; letter-spacing:.12em; color:var(--gold); text-transform:uppercase; }}
    .rail-tag {{ font-size:10px; color:var(--ink2); }}
    .rail-list {{ list-style:none; margin:0; padding:0; display:flex; flex-direction:column; gap:9px; }}
    .rail-item {{ background:var(--surface2); border:1px solid transparent; border-radius:8px; padding:10px 12px; font-size:12.8px; line-height:1.45; cursor:pointer; transition:border-color .15s; }}
    .rail-item:hover {{ border-color:var(--gold); }}
    .rail-desk {{ color:var(--gold); font-size:10px; font-weight:800; margin-right:6px; }}

    .watch-list {{ display:grid; gap:8px; font-size:12.5px; }}
    .watch-row {{ display:flex; justify-content:space-between; align-items:center; padding:7px 10px; background:var(--surface2); border-radius:7px; }}
    .watch-row strong {{ font-size:12.5px; }}

    .pulse-grid {{ display:flex; flex-wrap:wrap; gap:7px; }}
    .pulse-chip {{ background:var(--surface2); color:var(--ink); border:1px solid var(--rule); border-radius:999px; padding:6px 11px; font-size:11.5px; font-weight:700; cursor:pointer; transition:all .15s; }}
    .pulse-chip:hover {{ border-color:var(--gold); color:var(--gold); }}

    .rail-dispatch {{
      background:linear-gradient(145deg, #161A22 0%, #111317 100%);
      border:1.5px solid var(--gold); border-radius:12px; padding:18px; color:#F4F6FA;
      display:flex; flex-direction:column; gap:10px;
    }}
    .rail-dispatch p {{ margin:0; font-size:12.5px; line-height:1.55; color:#B9C4D4; }}
    .rail-cta-row {{ display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-top:2px; }}

    /* Zone 2: Full-Width Lower Broadsheet (Zero empty space!) */
    .lower-band {{ margin-top:34px; }}
    .band-head {{ display:flex; align-items:center; gap:16px; margin-bottom:18px; }}
    .band-title-wrap {{ flex-shrink:0; }}
    .band-kicker {{ display:block; font-size:10px; font-weight:800; letter-spacing:.16em; color:var(--gold); }}
    .band-title {{ margin:2px 0 0; font-family:'Montserrat',sans-serif; font-size:20px; font-weight:800; }}
    .band-rule {{ flex:1; height:1px; background:linear-gradient(90deg, var(--gold), var(--rule)); }}
    .full-grid {{ display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:18px; }}
    @media (max-width:1100px) {{ .full-grid {{ grid-template-columns:repeat(2, minmax(0, 1fr)); }} }}
    @media (max-width:680px) {{ .full-grid {{ grid-template-columns:1fr; }} }}

    /* Zone 3: Pre-Footer Brand Book Engagement Strip */
    .pre-footer {{
      margin:42px 0 38px;
      background:
        radial-gradient(600px 260px at 85% 20%, rgba(200,16,46,.22), transparent 65%),
        radial-gradient(500px 240px at 12% 85%, rgba(46,111,43,.22), transparent 65%),
        linear-gradient(135deg, #141820 0%, #0D1015 100%);
      border:1.5px solid var(--gold); border-radius:16px; padding:32px 34px;
      display:flex; align-items:center; justify-content:space-between; gap:24px; flex-wrap:wrap;
      color:#F4F6FA; box-shadow:var(--shadow);
    }}
    .pf-left {{ display:flex; align-items:center; gap:18px; max-width:700px; }}
    .pf-copy h3 {{ margin:4px 0 6px; font-family:'Montserrat',sans-serif; font-size:22px; font-weight:900; }}
    .pf-copy p {{ margin:0; font-size:13.5px; line-height:1.6; color:#C2CDDD; }}
    .pf-actions {{ display:flex; align-items:center; gap:12px; flex-wrap:wrap; }}

    .cta-nl {{ background:var(--red); color:#fff; border:1px solid var(--gold); border-radius:9px; padding:12px 20px; font-size:13px; font-weight:800; letter-spacing:.03em; cursor:pointer; transition:transform .12s, opacity .12s; }}
    .cta-vol {{ background:var(--green); color:#fff; border:1px solid var(--gold); border-radius:9px; padding:12px 20px; font-size:13px; font-weight:800; letter-spacing:.03em; cursor:pointer; transition:transform .12s, opacity .12s; }}
    .cta-nl:hover, .cta-vol:hover {{ transform:translateY(-1px); opacity:.94; }}
    .cta-sm {{ padding:9px 12px; font-size:11.5px; }}

    /* Zone 4: Enterprise Footer */
    footer {{ background:var(--surface); border-top:2px solid var(--gold); padding:40px 24px 26px; color:var(--ink2); font-size:12.5px; }}
    .ftr-grid {{ max-width:1560px; margin:0 auto; display:grid; grid-template-columns:1.6fr 1fr 1fr 1fr auto; gap:28px; align-items:start; }}
    @media (max-width:1020px) {{ .ftr-grid {{ grid-template-columns:1fr 1fr; }} }}
    @media (max-width:580px) {{ .ftr-grid {{ grid-template-columns:1fr; }} }}
    .ftr-col h4 {{ margin:0 0 11px; font-size:10.5px; letter-spacing:.14em; text-transform:uppercase; color:var(--gold); }}
    .ftr-col ul {{ list-style:none; margin:0; padding:0; display:grid; gap:7px; }}
    .ftr-col button {{ background:none; border:none; padding:0; color:var(--ink); font-size:12.5px; cursor:pointer; text-align:left; }}
    .ftr-col button:hover {{ color:var(--gold); }}
    .ftr-cta {{ display:flex; flex-direction:column; gap:10px; }}
    .ftr-base {{ max-width:1560px; margin:26px auto 0; padding-top:16px; border-top:1px solid var(--rule); display:flex; justify-content:space-between; flex-wrap:wrap; gap:10px; font-size:11.5px; }}

    /* Drawers, Modals & Unmistakable Success Pop-Up */
    .drawer-bg, .modal-bg {{ position:fixed; inset:0; background:rgba(0,0,0,.76); z-index:70; display:none; backdrop-filter:blur(4px); }}
    .drawer-bg.open {{ display:flex; justify-content:flex-end; }}
    .drawer {{ width:min(680px,100vw); height:100%; background:var(--surface); border-left:2px solid var(--gold); padding:30px; overflow-y:auto; display:flex; flex-direction:column; gap:16px; }}
    .modal-bg.open {{ display:flex; align-items:center; justify-content:center; padding:16px; }}
    .modal-card {{ width:min(450px,100%); background:var(--surface); border:1.5px solid var(--gold); border-radius:16px; padding:26px; display:flex; flex-direction:column; gap:14px; box-shadow:0 24px 64px rgba(0,0,0,.55); }}
    .modal-head {{ display:flex; align-items:center; justify-content:space-between; gap:10px; }}
    .form-grid {{ display:grid; gap:11px; }}
    .form-grid input, .form-grid select {{ width:100%; background:var(--surface2); color:var(--ink); border:1px solid var(--rule); border-radius:9px; padding:12px 14px; font-size:13.5px; font-family:inherit; outline:none; }}
    .form-grid input:focus, .form-grid select:focus {{ border-color:var(--gold); }}
    .share-grid {{ display:grid; grid-template-columns:1fr 1fr; gap:8px; }}
    .share-grid a, .share-grid button {{ text-align:center; text-decoration:none; background:var(--surface2); color:var(--ink); border:1px solid var(--rule); border-radius:8px; padding:10px; font-size:12.5px; font-weight:700; cursor:pointer; }}

    .confirm-card {{ text-align:center; align-items:center; padding:32px 26px; }}
    .confirm-badge {{ width:54px; height:54px; border-radius:50%; background:rgba(46,111,43,.2); border:2px solid #22C55E; display:flex; align-items:center; justify-content:center; }}
    .confirm-badge.warn {{ background:rgba(200,16,46,.2); border-color:var(--red); }}

    .toast {{ position:fixed; bottom:24px; right:24px; z-index:95; opacity:0; pointer-events:none; transform:translateY(16px); display:flex; align-items:center; gap:12px; background:#111317; color:#F4F6FA; border:1.5px solid var(--gold); border-left:5px solid #22C55E; border-radius:12px; padding:14px 18px; transition:opacity .22s, transform .22s; max-width:min(92vw,440px); font-size:13px; font-weight:600; box-shadow:0 18px 40px rgba(0,0,0,.55); }}
    .toast.show {{ opacity:1; transform:translateY(0); pointer-events:auto; }}
    .toast.warn {{ border-left-color:var(--red); }}
  </style>
</head>
<body>
  <div class="tape">
    <div class="tape-tag mono"><span class="tape-dot"></span>LIVE</div>
    <div class="tape-mask"><div class="tape-track mono">{html.escape(ticker_text)} &nbsp;&nbsp; • &nbsp;&nbsp; {html.escape(ticker_text)}</div></div>
  </div>

  <header>
    <div class="hdr-inner">
      <a class="brand" href="#">
        {LOGO_SVG}
        <div class="brand-stack"><span class="brand-kicker">DAILY</span><span class="brand-name">INDUS<span>VALE</span></span></div>
      </a>
      <div class="hdr-controls">
        <div class="city-pill mono">
          <select id="city-select" aria-label="Select City">{city_options_html}</select>
          <span id="weather-readout">Global</span>
        </div>
        <button class="btn" id="theme-toggle" type="button">Light</button>
        <button class="btn accent" id="lang-toggle" type="button">EN / اردو</button>
      </div>
    </div>
  </header>

  <div class="container">
    <section class="markets-strip mono">
      <div class="m-card"><div class="m-lbl">USD / PKR</div><div class="m-val" id="k-usd"><span>Rs {html.escape(str(market.get('usd_pkr','-')))}</span>{delta_badge(market.get('usd_pkr'), prev.get('usd_pkr'))}</div></div>
      <div class="m-card"><div class="m-lbl">GBP / PKR</div><div class="m-val" id="k-gbp"><span>Rs {html.escape(str(market.get('gbp_pkr','-')))}</span>{delta_badge(market.get('gbp_pkr'), prev.get('gbp_pkr'))}</div></div>
      <div class="m-card"><div class="m-lbl">AED / PKR</div><div class="m-val" id="k-aed"><span>Rs {html.escape(str(market.get('aed_pkr','-')))}</span>{delta_badge(market.get('aed_pkr'), prev.get('aed_pkr'))}</div></div>
      <div class="m-card"><div class="m-lbl">SAR / PKR</div><div class="m-val" id="k-sar"><span>Rs {html.escape(str(market.get('sar_pkr','-')))}</span>{delta_badge(market.get('sar_pkr'), prev.get('sar_pkr'))}</div></div>
      <div class="m-card"><div class="m-lbl">24K Gold / Tola</div><div class="m-val"><span>Rs {html.escape(str(market.get('gold_pkr_tola','-')))}</span>{delta_badge(market.get('gold_pkr_tola'), prev.get('gold_pkr_tola'))}</div></div>
      <div class="m-card"><div class="m-lbl">WTI Crude</div><div class="m-val"><span>${html.escape(str(market.get('wti_usd','-')))}</span>{delta_badge(market.get('wti_usd'), prev.get('wti_usd'))}</div></div>
      <div class="m-card"><div class="m-lbl">KSE-100</div><div class="m-val"><span>{html.escape(str(market.get('kse100','-')))}</span>{delta_badge(market.get('kse100'), prev.get('kse100'))}</div></div>
    </section>

    <div class="toolbar">
      <div class="desks" id="desk-tabs">
        <button class="desk-tab active" type="button" data-desk="ALL">ALL</button>
        <button class="desk-tab" type="button" data-desk="WIRE">WIRE</button>
        <button class="desk-tab" type="button" data-desk="MARKETS">MARKETS</button>
        <button class="desk-tab" type="button" data-desk="SOCIAL">SOCIAL</button>
        <button class="desk-tab" type="button" data-desk="MAGAZINE">MAGAZINE</button>
      </div>
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;">
        <input class="search" type="search" id="search-input" placeholder="Search headlines, cities, FX..." />
        <span class="meta mono" id="fx-stamp">{html.escape(str(market.get('updated_at','')))}</span>
      </div>
    </div>

    <div class="filter-bar hidden" id="filter-bar">
      <span id="filter-label">Filtered</span>
      <button class="btn" type="button" id="reset-filters">Show All</button>
    </div>

    <main class="broadsheet">
      <section class="top-grid" id="grid">
        {top_grid_html}
        <div class="story hidden" id="empty-state" style="grid-column:1/-1;text-align:center;">
          <p class="story-copy" style="-webkit-line-clamp:unset;">No dispatches matched this filter yet.</p>
          <div><button class="btn" type="button" id="empty-reset">Show All Stories</button></div>
        </div>
      </section>

      <aside class="sidebar">
        <div class="rail-card">
          <div class="rail-head">
            <h3>Breaking Radar</h3>
            <span class="rail-tag mono">LIVE</span>
          </div>
          <ul class="rail-list">{rail_html}</ul>
        </div>

        <div class="rail-card">
          <div class="rail-head">
            <h3>Market Benchmarks</h3>
            <span class="rail-tag mono">PKT</span>
          </div>
          <div class="watch-list mono">
            <div class="watch-row"><span>Brent Crude</span><strong>${html.escape(str(market.get('brent_usd','-')))}</strong></div>
            <div class="watch-row"><span>Petrol / Litre</span><strong>Rs {html.escape(str(market.get('petrol_pkr','-')))}</strong></div>
            <div class="watch-row"><span>INR / PKR</span><strong>Rs {html.escape(str(market.get('inr_pkr','-')))}</strong></div>
            <div class="watch-row"><span>KSE-100 Index</span><strong>{html.escape(str(market.get('kse100','-')))}</strong></div>
          </div>
        </div>

        <div class="rail-card">
          <div class="rail-head">
            <h3>City Desk Pulse</h3>
            <span class="rail-tag mono">FILTER</span>
          </div>
          <div class="pulse-grid">{pulse_chips_html}</div>
        </div>

        <div class="rail-dispatch">
          <div style="display:flex;align-items:center;gap:10px;">
            {LOGO_SVG}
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

    {lower_section_html}

    <section class="pre-footer">
      <div class="pf-left">
        {LOGO_SVG}
        <div class="pf-copy">
          <span class="brand-kicker">DAILY INDUSVALE · EDITORIAL NETWORK</span>
          <h3>Independent reporting from mountain to sea.</h3>
          <p>Get concise bilingual briefings on Pakistan, Kashmir, and global markets—or contribute on-the-ground journalism directly to our newsroom.</p>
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
        <div style="display:flex;align-items:center;gap:11px;margin-bottom:10px;">
          {LOGO_SVG}
          <div class="brand-stack"><span class="brand-kicker">DAILY</span><span class="brand-name" style="font-size:18px;color:var(--ink);">INDUS<span>VALE</span></span></div>
        </div>
        <p style="margin:0;line-height:1.6;">Bilingual global broadsheet and live markets terminal built for speed, clarity, and verified journalism.</p>
      </div>
      <div class="ftr-col">
        <h4>Desks</h4>
        <ul>
          <li><button type="button" data-jump-desk="WIRE">Wire</button></li>
          <li><button type="button" data-jump-desk="MARKETS">Markets</button></li>
          <li><button type="button" data-jump-desk="SOCIAL">Social</button></li>
          <li><button type="button" data-jump-desk="MAGAZINE">Magazine</button></li>
        </ul>
      </div>
      <div class="ftr-col">
        <h4>Pakistan &amp; Kashmir</h4>
        <ul>
          <li><button type="button" data-jump-city="Islamabad">Islamabad</button></li>
          <li><button type="button" data-jump-city="Karachi">Karachi</button></li>
          <li><button type="button" data-jump-city="Lahore">Lahore</button></li>
          <li><button type="button" data-jump-city="Muzaffarabad">Muzaffarabad</button></li>
          <li><button type="button" data-jump-city="Srinagar">Srinagar</button></li>
        </ul>
      </div>
      <div class="ftr-col">
        <h4>Global Capitals</h4>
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
      </div>
    </div>
    <div class="ftr-base">
      <span>Daily INDUSVALE · Brand Book v3.0</span>
      <span>Privacy-first submissions · Direct editorial sync</span>
    </div>
  </footer>

  <!-- Join Readers (Newsletter) Modal -->
  <div class="modal-bg" id="nl-modal">
    <div class="modal-card">
      <div class="modal-head">
        <div style="display:flex;align-items:center;gap:10px;">
          {LOGO_SVG}
          <div><div class="brand-kicker">DAILY INDUSVALE</div><strong style="font-size:16px;">Join Readers</strong></div>
        </div>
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

  <!-- Become Correspondent (Volunteer) Modal -->
  <div class="modal-bg" id="vol-modal">
    <div class="modal-card">
      <div class="modal-head">
        <div style="display:flex;align-items:center;gap:10px;">
          {LOGO_SVG}
          <div><div class="brand-kicker">DAILY INDUSVALE</div><strong style="font-size:16px;">Become Correspondent</strong></div>
        </div>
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

  <!-- Unmistakable Success / Status Confirmation Modal -->
  <div class="modal-bg" id="confirm-modal">
    <div class="modal-card confirm-card">
      <div class="confirm-badge" id="confirm-badge">
        <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#22C55E" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg>
      </div>
      <div style="display:flex;align-items:center;gap:8px;">{LOGO_SVG}<strong style="font-size:17px;" id="confirm-title">Submission Received</strong></div>
      <p id="confirm-body" style="margin:0;color:var(--ink2);font-size:14px;line-height:1.6;"></p>
      <button class="cta-nl" type="button" data-close="confirm-modal" style="width:100%;">Done</button>
    </div>
  </div>

  <!-- Full-Article Reader Drawer -->
  <div class="drawer-bg" id="drawer">
    <div class="drawer">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <div style="display:flex;align-items:center;gap:10px;">
          {LOGO_SVG}
          <div class="brand-stack"><span class="brand-kicker">DAILY</span><span class="brand-name" style="font-size:16px;">INDUS<span>VALE</span></span></div>
        </div>
        <button class="btn" id="drawer-close" type="button">Close</button>
      </div>
      <div class="meta" id="d-meta"></div>
      <h2 id="d-title" style="font-size:24px;cursor:default;"></h2>
      <p id="d-body" style="margin:0;line-height:1.8;font-size:15px;color:var(--ink2);"></p>
      <div style="margin-top:8px;"><button class="share-btn" id="drawer-share" type="button" style="padding:10px 20px;font-size:13px;">Share</button></div>
    </div>
  </div>

  <!-- Share Modal -->
  <div class="modal-bg" id="share-modal">
    <div class="modal-card" style="width:min(380px,100%);">
      <div class="modal-head"><strong>Share Dispatch</strong><button class="btn" type="button" data-close="share-modal">Close</button></div>
      <div id="share-title" style="font-size:13px;color:var(--ink2);"></div>
      <div class="share-grid">
        <a id="sh-wa" href="#" target="_blank" rel="noopener">WhatsApp</a>
        <a id="sh-x" href="#" target="_blank" rel="noopener">X</a>
        <a id="sh-li" href="#" target="_blank" rel="noopener">LinkedIn</a>
        <button type="button" id="sh-copy">Copy Link</button>
      </div>
    </div>
  </div>

  <div class="toast" id="toast" role="status" aria-live="polite">{LOGO_SVG}<span id="toast-text"></span></div>

  <script>
    const STORIES = {stories_json};
    const CITIES = {city_meta_js};
    const SIGNUP_ENDPOINT = {endpoint_js};
    let activeDesk = 'ALL', activeCity = 'ALL', currentIdx = 0;

    // Light / Dark Theme
    const themeBtn = document.getElementById('theme-toggle');
    function setTheme(t) {{
      document.documentElement.dataset.theme = t;
      themeBtn.textContent = t === 'light' ? 'Dark' : 'Light';
      try {{ localStorage.setItem('indusvale_theme', t); }} catch (_) {{}}
    }}
    try {{ const saved = localStorage.getItem('indusvale_theme'); if (saved === 'light' || saved === 'dark') setTheme(saved); }} catch (_) {{}}
    themeBtn.addEventListener('click', () => setTheme(document.documentElement.dataset.theme === 'light' ? 'dark' : 'light'));

    // Notifications (Toast + Centered Confirmation Modal)
    function toast(msg, warn = false) {{
      const el = document.getElementById('toast');
      document.getElementById('toast-text').textContent = msg;
      el.classList.toggle('warn', warn);
      el.classList.add('show');
      clearTimeout(window.__tt);
      window.__tt = setTimeout(() => el.classList.remove('show'), 5000);
    }}

    function showConfirm(title, body, warn = false) {{
      const badge = document.getElementById('confirm-badge');
      badge.classList.toggle('warn', warn);
      badge.innerHTML = warn
        ? '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#C8102E" stroke-width="3" stroke-linecap="round"><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line></svg>'
        : '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#22C55E" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg>';
      document.getElementById('confirm-title').textContent = title;
      document.getElementById('confirm-body').textContent = body;
      document.getElementById('confirm-modal').classList.add('open');
      toast(title, warn);
    }}

    // Story Filtering Across Top & Lower Broadsheet
    function filterStories() {{
      const q = document.getElementById('search-input').value.trim().toLowerCase();
      const ci = CITIES[activeCity] || CITIES['ALL'];
      const kw = activeCity === 'ALL' ? [] : (ci.keywords || []);
      let totalVisible = 0, lowerVisible = 0;

      document.querySelectorAll('article.story[data-idx]').forEach(card => {{
        const blob = card.dataset.search || '';
        const ok = (activeDesk === 'ALL' || card.dataset.desk === activeDesk)
          && (!q || blob.includes(q))
          && (!kw.length || kw.some(k => blob.includes(k)));
        card.classList.toggle('hidden', !ok);
        if (ok) {{
          totalVisible++;
          if (card.closest('#lower-grid')) lowerVisible++;
        }}
      }});

      const lowerBand = document.getElementById('lower-band');
      if (lowerBand) lowerBand.classList.toggle('hidden', lowerVisible === 0);

      const bar = document.getElementById('filter-bar');
      if (activeCity === 'ALL') {{
        bar.classList.add('hidden');
      }} else {{
        bar.classList.remove('hidden');
        document.getElementById('filter-label').textContent = `${{ci.label}} · ${{totalVisible}} ${{totalVisible === 1 ? 'dispatch' : 'dispatches'}}`;
      }}
      document.getElementById('empty-state').classList.toggle('hidden', totalVisible > 0);
    }}

    function resetAll() {{
      activeCity = 'ALL'; activeDesk = 'ALL';
      document.getElementById('city-select').value = 'ALL';
      document.getElementById('search-input').value = '';
      document.getElementById('weather-readout').textContent = 'Global';
      document.querySelectorAll('.desk-tab').forEach(t => t.classList.toggle('active', t.dataset.desk === 'ALL'));
      filterStories();
    }}

    document.getElementById('lang-toggle').addEventListener('click', () => document.body.classList.toggle('urdu'));
    document.getElementById('search-input').addEventListener('input', filterStories);
    document.getElementById('reset-filters').addEventListener('click', resetAll);
    document.getElementById('empty-reset').addEventListener('click', resetAll);
    document.getElementById('desk-tabs').addEventListener('click', e => {{
      const b = e.target.closest('.desk-tab');
      if (!b) return;
      document.querySelectorAll('.desk-tab').forEach(t => t.classList.remove('active'));
      b.classList.add('active');
      activeDesk = b.dataset.desk;
      filterStories();
    }});

    document.querySelectorAll('[data-jump-desk]').forEach(b => b.addEventListener('click', () => {{
      activeDesk = b.dataset.jumpDesk;
      document.querySelectorAll('.desk-tab').forEach(t => t.classList.toggle('active', t.dataset.desk === activeDesk));
      filterStories();
      document.getElementById('grid').scrollIntoView({{ behavior: 'smooth' }});
    }}));
    document.querySelectorAll('[data-jump-city]').forEach(b => b.addEventListener('click', () => {{
      activeCity = b.dataset.jumpCity;
      document.getElementById('city-select').value = activeCity;
      loadWeather(activeCity);
      filterStories();
      document.getElementById('grid').scrollIntoView({{ behavior: 'smooth' }});
    }}));

    // Modals & Reader Drawer
    const nlModal = document.getElementById('nl-modal');
    const volModal = document.getElementById('vol-modal');
    const shareModal = document.getElementById('share-modal');
    const confirmModal = document.getElementById('confirm-modal');
    const drawer = document.getElementById('drawer');

    document.querySelectorAll('[data-open-modal]').forEach(btn => {{
      btn.addEventListener('click', () => {{
        const target = document.getElementById(btn.dataset.openModal);
        if (target) target.classList.add('open');
      }});
    }});
    document.querySelectorAll('[data-close]').forEach(b => {{
      b.addEventListener('click', () => document.getElementById(b.dataset.close).classList.remove('open'));
    }});
    [nlModal, volModal, shareModal, confirmModal].forEach(m => {{
      m.addEventListener('click', e => {{ if (e.target === m) m.classList.remove('open'); }});
    }});

    function openDrawer(idx) {{
      const s = STORIES[idx];
      if (!s) return;
      currentIdx = idx;
      const ur = document.body.classList.contains('urdu');
      document.getElementById('d-meta').textContent = `${{s.desk}} · ${{s.region}} · ${{s.date}} · ${{s.source_name}}`;
      const t = document.getElementById('d-title'), b = document.getElementById('d-body');
      t.dir = b.dir = ur ? 'rtl' : 'ltr';
      t.textContent = ur ? s.title_ur : s.title_en;
      b.textContent = ur ? s.summary_ur : s.body_en;
      drawer.classList.add('open');
    }}

    async function shareIdx(idx) {{
      const s = STORIES[idx];
      if (!s) return;
      const ur = document.body.classList.contains('urdu');
      const title = ur ? s.title_ur : s.title_en;
      const url = window.location.href;
      if (navigator.share) {{
        try {{ await navigator.share({{ title: 'Daily INDUSVALE — ' + title, text: title, url }}); return; }} catch (_) {{}}
      }}
      document.getElementById('share-title').textContent = title;
      document.getElementById('sh-wa').href = `https://wa.me/?text=${{encodeURIComponent(title + ' ' + url)}}`;
      document.getElementById('sh-x').href = `https://twitter.com/intent/tweet?text=${{encodeURIComponent(title)}}&url=${{encodeURIComponent(url)}}`;
      document.getElementById('sh-li').href = `https://www.linkedin.com/sharing/share-offsite/?url=${{encodeURIComponent(url)}}`;
      document.getElementById('sh-copy').onclick = () => navigator.clipboard.writeText(url).then(() => {{
        document.getElementById('sh-copy').textContent = 'Copied';
        setTimeout(() => document.getElementById('sh-copy').textContent = 'Copy Link', 1400);
      }});
      shareModal.classList.add('open');
    }}

    document.addEventListener('click', e => {{
      const sh = e.target.closest('[data-share]');
      if (sh) {{ shareIdx(Number(sh.dataset.share)); return; }}
      const op = e.target.closest('[data-open]');
      if (op) openDrawer(Number(op.dataset.open));
    }});
    document.getElementById('drawer-share').addEventListener('click', () => shareIdx(currentIdx));
    document.getElementById('drawer-close').addEventListener('click', () => drawer.classList.remove('open'));
    drawer.addEventListener('click', e => {{ if (e.target === drawer) drawer.classList.remove('open'); }});

    // Live Weather & City Filtering
    const citySel = document.getElementById('city-select');
    async function loadWeather(k) {{
      const info = CITIES[k];
      if (!info || k === 'ALL') {{ document.getElementById('weather-readout').textContent = 'Global'; return; }}
      try {{
        const d = await (await fetch(`https://api.open-meteo.com/v1/forecast?latitude=${{info.lat}}&longitude=${{info.lon}}&current=temperature_2m,wind_speed_10m`)).json();
        const c = d.current || {{}};
        document.getElementById('weather-readout').textContent = `${{Math.round(c.temperature_2m)}}°C`;
      }} catch (_) {{ document.getElementById('weather-readout').textContent = 'N/A'; }}
    }}
    citySel.addEventListener('change', () => {{ activeCity = citySel.value; loadWeather(activeCity); filterStories(); }});

    // Live FX Refresh (60s)
    async function syncFX() {{
      try {{
        const d = await (await fetch('https://open.er-api.com/v6/latest/USD', {{ cache: 'no-store' }})).json();
        if (d.result === 'success' && d.rates && d.rates.PKR) {{
          const pkr = d.rates.PKR;
          const setV = (id, v) => {{
            const el = document.getElementById(id);
            if (!el) return;
            const span = el.querySelector('span');
            if (span) span.textContent = 'Rs ' + v.toFixed(2);
          }};
          setV('k-usd', pkr);
          if (d.rates.GBP) setV('k-gbp', pkr / d.rates.GBP);
          if (d.rates.AED) setV('k-aed', pkr / d.rates.AED);
          if (d.rates.SAR) setV('k-sar', pkr / d.rates.SAR);
          document.getElementById('fx-stamp').textContent = 'Live FX ' + new Date().toLocaleTimeString([], {{ hour:'2-digit', minute:'2-digit' }});
        }}
      }} catch (_) {{}}
    }}
    syncFX();
    setInterval(syncFX, 60000);

    // Fixed Privacy-First Signup Dispatcher + Unmistakable Confirmation Modal
    async function postSignup(payload, modalEl, formEl, submitBtn, defaultLabel, okTitle, okBody) {{
      if (!SIGNUP_ENDPOINT || !SIGNUP_ENDPOINT.startsWith('https://script.google.com/')) {{
        modalEl.classList.remove('open');
        showConfirm('Endpoint Pending', 'Signup endpoint is not baked into this build yet. Re-run the GitHub Action after verifying SIGNUP_ENDPOINT.', true);
        return;
      }}
      submitBtn.disabled = true;
      submitBtn.textContent = 'Submitting...';
      try {{
        await fetch(SIGNUP_ENDPOINT, {{
          method: 'POST',
          mode: 'no-cors',
          headers: {{ 'Content-Type': 'text/plain' }},
          body: JSON.stringify(payload)
        }});
        formEl.reset();
        modalEl.classList.remove('open');
        showConfirm(okTitle, okBody, false);
      }} catch (_) {{
        modalEl.classList.remove('open');
        showConfirm('Submission Failed', 'Could not reach the newsroom sheet. Please check your connection and try again.', true);
      }} finally {{
        submitBtn.disabled = false;
        submitBtn.textContent = defaultLabel;
      }}
    }}

    document.getElementById('newsletter-form').addEventListener('submit', e => {{
      e.preventDefault();
      const name = document.getElementById('nl-name').value.trim();
      const email = document.getElementById('nl-email').value.trim();
      const phone = document.getElementById('nl-phone').value.trim();
      const city = document.getElementById('nl-city').value;
      postSignup(
        {{ type: 'daily_indusvale_newsletter', name, email, phone, city, ts: new Date().toISOString() }},
        nlModal,
        e.target,
        document.getElementById('nl-submit-btn'),
        'Join Readers',
        'Welcome to Daily INDUSVALE',
        `Thank you, ${{name}}. You are now subscribed to our bilingual reader briefings.`
      );
    }});

    document.getElementById('volunteer-form').addEventListener('submit', e => {{
      e.preventDefault();
      const name = document.getElementById('vol-name').value.trim();
      const email = document.getElementById('vol-email').value.trim();
      const phone = document.getElementById('vol-phone').value.trim();
      const location = document.getElementById('vol-location').value.trim();
      const beat = document.getElementById('vol-beat').value;
      const portfolio = document.getElementById('vol-portfolio').value.trim();
      postSignup(
        {{ type: 'daily_indusvale_volunteers', name, email, phone, location, beat, portfolio, ts: new Date().toISOString() }},
        volModal,
        e.target,
        document.getElementById('vol-submit-btn'),
        'Become Correspondent',
        'Application Received',
        `Thank you, ${{name}}. Your correspondent details for ${{location}} (${{beat}}) have been sent directly to our editorial desk.`
      );
    }});
  </script>
</body>
</html>"""
    (DIST_DIR / "index.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    main()
