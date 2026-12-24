import html
import json
import os
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
MANUAL_DIR = ROOT / "content" / "manual"
AUTO_LATEST = ROOT / "content" / "auto" / "latest.json"
MARKET_FILE = ROOT / "data" / "market.json"
DIST_DIR = ROOT / "dist"

SIGNUP_ENDPOINT = os.environ.get("SIGNUP_ENDPOINT", "").strip()

# Daily INDUSVALE Brand Book v3.0 Emblem (Himalayan peaks, Indus wave, green Chinar leaf, obsidian/red/gold)
LOGO_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="42" height="42" fill="none" aria-hidden="true" style="flex-shrink:0;display:block;">
  <rect width="64" height="64" rx="12" fill="#111317" stroke="#D4AF37" stroke-width="2.5"/>
  <path d="M10 44L25 22L35 35L43 26L54 44H10Z" fill="#E6ECF2"/>
  <path d="M10 49C18 44 26 53 34 48C42 43 48 51 54 47V54H10V49Z" fill="#C8102E"/>
  <path d="M47 11C51 14 52 19 48 23C44 20 43 15 47 11Z" fill="#2E6F2B"/>
</svg>"""
FAVICON_URI = "data:image/svg+xml," + quote(LOGO_SVG)

CITIES = [
    ("ALL", "", "", "All Cities", ["all"]),
    ("Islamabad", "33.6844", "73.0479", "Islamabad", ["islamabad", "twin cities", "capital", "isb", "pakistan"]),
    ("Rawalpindi", "33.5651", "73.0169", "Rawalpindi", ["rawalpindi", "pindi", "twin cities", "rwp"]),
    ("Muzaffarabad", "34.3700", "73.4711", "Muzaffarabad", ["muzaffarabad", "ajk", "kashmir", "azad"]),
    ("Mirpur", "33.1478", "73.7518", "Mirpur", ["mirpur", "ajk", "kashmir"]),
    ("Kotli", "33.5184", "73.9022", "Kotli", ["kotli", "ajk", "kashmir"]),
    ("Bagh", "33.9811", "73.7761", "Bagh", ["bagh", "ajk", "kashmir"]),
    ("Rawalakot", "33.8578", "73.7604", "Rawalakot", ["rawalakot", "poonch", "ajk", "kashmir"]),
    ("Karachi", "24.8607", "67.0011", "Karachi", ["karachi", "psx", "kse", "sindh"]),
    ("Lahore", "31.5204", "74.3587", "Lahore", ["lahore", "punjab"]),
    ("Peshawar", "34.0151", "71.5249", "Peshawar", ["peshawar", "khyber", "kp"]),
    ("Quetta", "30.1798", "66.9750", "Quetta", ["quetta", "balochistan"]),
    ("Faisalabad", "31.4504", "73.1350", "Faisalabad", ["faisalabad", "punjab"]),
    ("Multan", "30.1575", "71.5249", "Multan", ["multan", "punjab"]),
    ("Sialkot", "32.4945", "74.5229", "Sialkot", ["sialkot", "punjab"]),
    ("Gujranwala", "32.1877", "74.1945", "Gujranwala", ["gujranwala", "punjab"]),
    ("Gilgit", "35.9208", "74.3080", "Gilgit", ["gilgit", "gb", "northern"]),
    ("Skardu", "35.2971", "75.6333", "Skardu", ["skardu", "baltistan", "gb"]),
    ("Dubai", "25.2048", "55.2708", "Dubai", ["dubai", "uae", "gulf", "diaspora"]),
    ("Abu Dhabi", "24.4539", "54.3773", "Abu Dhabi", ["abu dhabi", "uae", "gulf", "diaspora"]),
    ("Riyadh", "24.7136", "46.6753", "Riyadh", ["riyadh", "saudi", "gulf", "diaspora"]),
    ("Jeddah", "21.4858", "39.1925", "Jeddah", ["jeddah", "saudi", "gulf", "diaspora"]),
    ("Doha", "25.2854", "51.5310", "Doha", ["doha", "qatar", "gulf", "diaspora"]),
    ("London", "51.5072", "-0.1276", "London", ["london", "uk", "britain", "diaspora"]),
    ("Birmingham", "52.4862", "-1.8904", "Birmingham", ["birmingham", "uk", "britain", "diaspora", "mirpur"]),
    ("Bradford", "53.7960", "-1.7594", "Bradford", ["bradford", "uk", "britain", "diaspora", "kashmir"]),
    ("Manchester", "53.4808", "-2.2426", "Manchester", ["manchester", "uk", "britain", "diaspora"]),
    ("Toronto", "43.6532", "-79.3832", "Toronto", ["toronto", "canada", "diaspora"]),
    ("New York", "40.7128", "-74.0060", "New York", ["new york", "usa", "us", "diaspora"]),
]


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


def render_story(s, idx):
    desk = html.escape((s.get("desk") or "WIRE").upper())
    title_en = html.escape(s.get("title_en", ""))
    title_ur = html.escape(s.get("title_ur", title_en))
    sum_en = html.escape(s.get("summary_en", ""))
    sum_ur = html.escape(s.get("summary_ur", sum_en))
    region = html.escape(s.get("region", "Pakistan & AJK"))
    date = html.escape(s.get("date", ""))
    src = html.escape(s.get("source_name", "Daily INDUSVALE"))
    tags = " ".join(str(t) for t in s.get("tags", []))
    tag = '<span class="pin">FEATURE</span>' if s.get("manual") else ""
    search_blob = html.escape(f"{title_en} {sum_en} {region} {desk} {src} {tags}".lower())
    return f"""
    <article class="story" data-desk="{desk}" data-idx="{idx}" data-search="{search_blob}">
      <div class="meta">
        <span class="badge desk-{desk.lower()}">{desk}</span>
        {tag}
        <span>{region} · {date}</span>
      </div>
      <h2 class="en">{title_en}</h2>
      <h2 class="ur" dir="rtl">{title_ur}</h2>
      <p class="en">{sum_en}</p>
      <p class="ur" dir="rtl">{sum_ur}</p>
      <div class="foot">
        <span class="src-label">{src}</span>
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
            "region": "Islamabad & AJK",
            "date": "",
            "title_en": "Edition warming up",
            "title_ur": "ایڈیشن تیار ہو رہا ہے",
            "summary_en": "Run INDUSVALE 3-Hourly Edition in GitHub Actions to populate live wire, markets, and social radar stories.",
            "summary_ur": "لائیو خبروں کے لیے ورک فلو چلائیں۔",
            "source_name": "Daily INDUSVALE",
            "source_url": "#",
        }]

    social_cards = [(i, s) for i, s in enumerate(stories) if (s.get("desk") or "").upper() == "SOCIAL"]
    rail_source = social_cards[:6] if social_cards else list(enumerate(stories[:6]))
    rail_html = "".join(
        f'<li class="rail-item" data-open="{i}"><span class="rail-desk">{html.escape((s.get("desk") or "SOCIAL").upper())}</span>'
        f'<span class="en">{html.escape(s.get("title_en",""))}</span>'
        f'<span class="ur" dir="rtl">{html.escape(s.get("title_ur", s.get("title_en","")))}</span></li>'
        for i, s in rail_source
    )
    grid_html = "\n".join(render_story(s, i) for i, s in enumerate(stories))

    city_options_html = "\n".join(
        f'<option value="{html.escape(val)}">{html.escape(label)}</option>'
        for val, _, _, label, _ in CITIES
    )
    city_meta_js = json.dumps({
        val: {"lat": lat, "lon": lon, "label": label, "keywords": kw}
        for val, lat, lon, label, kw in CITIES
    })

    ticker_text = " • ".join([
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
            "region": s.get("region", "Pakistan & AJK"),
            "date": s.get("date", ""),
            "title_en": s.get("title_en", ""),
            "title_ur": s.get("title_ur", s.get("title_en", "")),
            "summary_en": s.get("summary_en", ""),
            "summary_ur": s.get("summary_ur", s.get("summary_en", "")),
            "body_en": s.get("body_en", s.get("summary_en", "")),
            "source_name": s.get("source_name", "Daily INDUSVALE"),
            "source_url": s.get("source_url", "#"),
        }
        for s in stories
    ], ensure_ascii=False).replace("</", "<\\/")

    endpoint_js = json.dumps(SIGNUP_ENDPOINT)

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Daily INDUSVALE — Pakistan, Kashmir &amp; Markets Terminal</title>
  <meta name="description" content="Bilingual digital broadsheet & market terminal covering Pakistan, Azad Jammu & Kashmir, live FX/bullion/crude, and diaspora affairs." />
  <link rel="icon" type="image/svg+xml" href="{FAVICON_URI}" />
  <link rel="apple-touch-icon" href="{FAVICON_URI}" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;700&family=Montserrat:wght@700;900&family=Noto+Nastaliq+Urdu:wght@400;700&display=swap" rel="stylesheet" />
  <style>
    :root {{
      --bg:#0B0D10; --panel:#12161C; --panel2:#181D25; --line:#262E3A;
      --text:#F2F5F8; --muted:#93A0B2; --red:#C8102E; --green:#2E6F2B; --gold:#D4AF37;
    }}
    * {{ box-sizing:border-box; }}
    body {{
      margin:0;
      background:
        radial-gradient(1200px 550px at 85% -10%, rgba(200,16,46,.16), transparent 60%),
        radial-gradient(900px 500px at 8% 0%, rgba(46,111,43,.14), transparent 55%),
        var(--bg);
      color:var(--text); font-family:'Inter',sans-serif;
    }}
    .mono {{ font-family:'JetBrains Mono',monospace; font-variant-numeric:tabular-nums; }}

    .tape {{ display:flex; align-items:center; height:36px; background:#07090C; border-bottom:1px solid var(--line); overflow:hidden; }}
    .tape-tag {{ position:relative; z-index:2; flex-shrink:0; height:100%; padding:0 13px; display:flex; align-items:center; background:var(--red); color:#fff; font-size:11px; font-weight:800; letter-spacing:.08em; }}
    .tape-mask {{ flex:1; overflow:hidden; }}
    .tape-track {{ display:inline-block; white-space:nowrap; padding-left:20px; font-size:12px; color:#DCE3EC; animation:scroll 42s linear infinite; }}
    .tape:hover .tape-track {{ animation-play-state:paused; }}
    @keyframes scroll {{ from {{ transform:translateX(0); }} to {{ transform:translateX(-50%); }} }}

    header {{ position:sticky; top:0; z-index:30; backdrop-filter:blur(12px); background:rgba(11,13,16,.92); border-bottom:1px solid var(--line); }}
    .head-inner {{ max-width:1380px; margin:0 auto; padding:12px 20px; display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap; }}
    .brand {{ display:flex; align-items:center; gap:11px; text-decoration:none; color:inherit; }}
    .brand-text {{ display:flex; flex-direction:column; line-height:1; }}
    .brand-daily {{ font-size:10px; font-weight:800; letter-spacing:.22em; color:var(--gold); text-transform:uppercase; margin-bottom:2px; }}
    .wm {{ font-family:'Montserrat',sans-serif; font-size:22px; font-weight:900; }}
    .wm span {{ color:var(--red); }}

    .controls {{ display:flex; align-items:center; gap:8px; flex-wrap:wrap; }}
    .weather-box {{ display:flex; align-items:center; gap:8px; background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:5px 10px; font-size:12px; }}
    .weather-box select {{ background:var(--panel2); color:var(--text); border:1px solid var(--line); border-radius:5px; padding:4px 8px; font-size:12px; }}
    .pill {{ background:var(--panel2); color:var(--text); border:1px solid var(--line); border-radius:7px; padding:8px 13px; font-size:12px; font-weight:700; cursor:pointer; }}
    .pill.primary {{ background:var(--red); border-color:var(--red); color:#fff; }}

    .kpi-wrap, .bar, .city-banner-wrap, main {{ max-width:1380px; margin:16px auto 0; padding:0 20px; }}
    .kpi-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(148px,1fr)); gap:10px; }}
    .kpi {{ background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:10px 12px; }}
    .kpi-lbl {{ font-size:10px; color:var(--muted); text-transform:uppercase; letter-spacing:.06em; }}
    .kpi-val {{ font-size:14px; font-weight:700; margin-top:4px; }}
    .delta {{ font-size:10px; margin-left:6px; }}
    .delta.up {{ color:#22C55E; }} .delta.down {{ color:#EF4444; }} .delta.flat {{ color:var(--muted); }}

    .bar {{ display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; }}
    .tabs {{ display:flex; gap:8px; flex-wrap:wrap; }}
    .tab {{ background:transparent; color:var(--muted); border:1px solid var(--line); border-radius:999px; padding:7px 14px; font-size:12px; font-weight:700; cursor:pointer; }}
    .tab.active {{ background:var(--text); color:var(--bg); border-color:var(--text); }}
    .search-box {{ background:var(--panel); color:var(--text); border:1px solid var(--line); border-radius:999px; padding:7px 14px; font-size:12.5px; width:220px; }}

    .city-banner {{
      display:flex; align-items:center; justify-content:space-between; gap:10px; flex-wrap:wrap;
      background:linear-gradient(90deg, rgba(46,111,43,.22), rgba(200,16,46,.18));
      border:1px solid var(--line); border-radius:10px; padding:10px 14px; font-size:13px;
    }}
    .empty-state {{
      grid-column:1/-1; background:var(--panel); border:1px dashed var(--line); border-radius:10px;
      padding:28px; text-align:center; color:var(--muted);
    }}

    main {{ margin-bottom:54px; }}
    .content-layout {{ display:grid; grid-template-columns:2.25fr 1fr; gap:18px; align-items:start; }}
    @media (max-width:980px) {{ .content-layout {{ grid-template-columns:1fr; }} }}
    .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(285px,1fr)); gap:16px; }}
    .story {{ background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:20px; display:flex; flex-direction:column; gap:10px; transition:border-color .15s, transform .15s; }}
    .story:hover {{ border-color:#3D4A5D; transform:translateY(-2px); }}
    .story:first-child {{ border-left:4px solid var(--red); }}
    .meta {{ display:flex; gap:8px; flex-wrap:wrap; font-size:11.5px; color:var(--muted); align-items:center; }}
    .badge {{ padding:2px 8px; border-radius:4px; font-size:10px; font-weight:800; color:#fff; background:var(--red); }}
    .badge.desk-markets {{ background:var(--green); }} .badge.desk-social {{ background:#1D4ED8; }} .badge.desk-magazine {{ background:#9A5B13; }}
    .pin {{ background:var(--gold); color:#0B0D10; padding:2px 7px; border-radius:4px; font-size:10px; font-weight:800; }}
    h2 {{ margin:0; font-size:17.5px; line-height:1.35; }}
    p {{ margin:0; color:#C5D0DE; font-size:13.8px; line-height:1.55; }}
    .ur {{ font-family:'Noto Nastaliq Urdu',serif; line-height:2.15; display:none; }}
    body.urdu .en {{ display:none; }} body.urdu .ur {{ display:block; }}
    .foot {{ margin-top:auto; padding-top:8px; display:flex; justify-content:space-between; align-items:center; gap:8px; }}
    .foot-actions {{ display:flex; align-items:center; gap:6px; }}
    .src-label {{ font-size:11px; color:var(--muted); }}
    .read-btn {{ background:transparent; color:var(--text); border:1px solid var(--line); border-radius:6px; padding:6px 11px; font-size:12px; font-weight:700; cursor:pointer; }}
    .share-btn {{ background:var(--red); color:#fff; border:none; border-radius:6px; padding:6px 12px; font-size:12px; font-weight:700; cursor:pointer; }}
    .hidden {{ display:none !important; }}

    .rail {{ position:sticky; top:78px; background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:16px; }}
    .rail h3 {{ margin:0 0 10px; padding-bottom:8px; border-bottom:1px solid var(--line); font-size:12px; color:var(--gold); text-transform:uppercase; letter-spacing:.08em; }}
    .rail-list {{ list-style:none; margin:0; padding:0; display:flex; flex-direction:column; gap:9px; }}
    .rail-item {{ background:var(--panel2); border:1px solid transparent; border-radius:7px; padding:10px; cursor:pointer; font-size:13px; }}
    .rail-item:hover {{ border-color:var(--red); }}
    .rail-desk {{ color:var(--gold); font-size:10px; font-weight:800; margin-right:6px; }}

    /* Brand Book Footer + Action Buttons (No inline forms) */
    footer {{
      background:linear-gradient(180deg, #0E1117 0%, #07090C 100%);
      border-top:2px solid var(--gold);
      padding:28px 20px;
      color:var(--muted);
      font-size:12.5px;
    }}
    .footer-inner {{
      max-width:1380px; margin:0 auto;
      display:flex; align-items:center; justify-content:space-between; gap:18px; flex-wrap:wrap;
    }}
    .footer-brand {{ display:flex; align-items:center; gap:12px; color:var(--text); }}
    .footer-actions {{ display:flex; align-items:center; gap:10px; flex-wrap:wrap; }}
    .brand-btn {{
      display:inline-flex; align-items:center; gap:9px;
      padding:11px 18px; border-radius:10px; font-size:12.5px; font-weight:800;
      letter-spacing:.04em; cursor:pointer; border:1px solid var(--gold);
      transition:transform .12s, box-shadow .12s;
    }}
    .brand-btn:hover {{ transform:translateY(-1px); box-shadow:0 8px 22px rgba(0,0,0,.45); }}
    .brand-btn.nl {{ background:var(--red); border-color:var(--red); color:#fff; }}
    .brand-btn.vol {{ background:var(--green); border-color:var(--gold); color:#fff; }}

    /* Drawers & Modals */
    .drawer-bg, .modal-bg {{ position:fixed; inset:0; background:rgba(0,0,0,.76); z-index:50; display:none; }}
    .drawer-bg.open {{ display:flex; justify-content:flex-end; }}
    .drawer {{ width:min(640px,100vw); height:100%; background:var(--panel); border-left:1px solid var(--line); padding:26px; overflow-y:auto; display:flex; flex-direction:column; gap:14px; }}

    .modal-bg.open {{ display:flex; align-items:center; justify-content:center; padding:16px; }}
    .modal-card {{
      width:min(440px,100%);
      background:linear-gradient(160deg, #151A23 0%, #0D1016 100%);
      border:1.5px solid var(--gold); border-radius:16px; padding:24px;
      display:flex; flex-direction:column; gap:12px; box-shadow:0 24px 60px rgba(0,0,0,.6);
    }}
    .modal-head {{ display:flex; align-items:center; justify-content:space-between; gap:10px; }}
    .form-grid {{ display:grid; gap:10px; }}
    .form-grid input, .form-grid select {{
      width:100%; background:var(--panel2); color:var(--text); border:1px solid var(--line);
      border-radius:10px; padding:11px 13px; font-size:13.5px; font-family:inherit; outline:none;
    }}
    .form-grid input:focus, .form-grid select:focus {{ border-color:var(--gold); }}
    .submit-btn {{
      border:none; border-radius:10px; padding:12px 16px; font-size:13.5px; font-weight:800; cursor:pointer;
    }}
    .submit-btn.nl {{ background:var(--red); color:#fff; }}
    .submit-btn.vol {{ background:var(--green); color:#fff; border:1px solid var(--gold); }}

    .share-links {{ display:grid; grid-template-columns:1fr 1fr; gap:8px; }}
    .share-links a, .share-links button {{
      text-align:center; text-decoration:none; background:var(--panel2); color:var(--text);
      border:1px solid var(--line); border-radius:8px; padding:10px; font-size:12.5px; font-weight:700; cursor:pointer;
    }}

    /* Post-submit Pop-Up Toast */
    .receipt-toast {{
      position:fixed; bottom:24px; left:50%; transform:translateX(-50%) translateY(20px);
      z-index:80; opacity:0; pointer-events:none;
      display:flex; align-items:center; gap:12px;
      background:#111317; color:var(--text); border:1.5px solid var(--gold);
      border-left:5px solid var(--green); border-radius:12px; padding:14px 18px;
      box-shadow:0 18px 40px rgba(0,0,0,.6); transition:opacity .2s, transform .2s;
      max-width:min(92vw,520px); font-size:13px; font-weight:600;
    }}
    .receipt-toast.show {{ opacity:1; transform:translateX(-50%) translateY(0); }}
    .receipt-toast.warn {{ border-left-color:var(--red); }}
  </style>
</head>
<body>
  <div class="tape">
    <div class="tape-tag mono">● LIVE WIRE</div>
    <div class="tape-mask"><div class="tape-track mono">{html.escape(ticker_text)} &nbsp;&nbsp; • &nbsp;&nbsp; {html.escape(ticker_text)}</div></div>
  </div>

  <header>
    <div class="head-inner">
      <a class="brand" href="#">
        {LOGO_SVG}
        <div class="brand-text">
          <span class="brand-daily">DAILY</span>
          <span class="wm">INDUS<span>VALE</span></span>
        </div>
      </a>
      <div class="controls">
        <div class="weather-box mono">
          <select id="city-select" aria-label="Select City">
            {city_options_html}
          </select>
          <span id="weather-readout">All Regions</span>
        </div>
        <button class="pill primary" id="lang-toggle" type="button">EN / اردو</button>
      </div>
    </div>
  </header>

  <section class="kpi-wrap">
    <div class="kpi-grid mono">
      <div class="kpi"><div class="kpi-lbl">USD / PKR</div><div class="kpi-val" id="k-usd">Rs {html.escape(str(market.get('usd_pkr','-')))} {delta_badge(market.get('usd_pkr'), prev.get('usd_pkr'))}</div></div>
      <div class="kpi"><div class="kpi-lbl">GBP / PKR</div><div class="kpi-val" id="k-gbp">Rs {html.escape(str(market.get('gbp_pkr','-')))} {delta_badge(market.get('gbp_pkr'), prev.get('gbp_pkr'))}</div></div>
      <div class="kpi"><div class="kpi-lbl">AED / PKR</div><div class="kpi-val" id="k-aed">Rs {html.escape(str(market.get('aed_pkr','-')))} {delta_badge(market.get('aed_pkr'), prev.get('aed_pkr'))}</div></div>
      <div class="kpi"><div class="kpi-lbl">SAR / PKR</div><div class="kpi-val" id="k-sar">Rs {html.escape(str(market.get('sar_pkr','-')))} {delta_badge(market.get('sar_pkr'), prev.get('sar_pkr'))}</div></div>
      <div class="kpi"><div class="kpi-lbl">24K Gold / Tola</div><div class="kpi-val">Rs {html.escape(str(market.get('gold_pkr_tola','-')))} {delta_badge(market.get('gold_pkr_tola'), prev.get('gold_pkr_tola'))}</div></div>
      <div class="kpi"><div class="kpi-lbl">WTI Crude</div><div class="kpi-val">${html.escape(str(market.get('wti_usd','-')))} {delta_badge(market.get('wti_usd'), prev.get('wti_usd'))}</div></div>
      <div class="kpi"><div class="kpi-lbl">KSE-100</div><div class="kpi-val">{html.escape(str(market.get('kse100','-')))} {delta_badge(market.get('kse100'), prev.get('kse100'))}</div></div>
    </div>
  </section>

  <div class="bar">
    <div class="tabs" id="desk-tabs">
      <button class="tab active" type="button" data-desk="ALL">ALL DESKS</button>
      <button class="tab" type="button" data-desk="WIRE">WIRE</button>
      <button class="tab" type="button" data-desk="MARKETS">MARKETS</button>
      <button class="tab" type="button" data-desk="SOCIAL">SOCIAL RADAR</button>
      <button class="tab" type="button" data-desk="MAGAZINE">MAGAZINE</button>
    </div>
    <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;">
      <input class="search-box" type="search" id="search-input" placeholder="Search headlines, AJK, FX..." />
      <div class="meta mono" id="fx-stamp">Updated: {html.escape(str(market.get('updated_at','')))}</div>
    </div>
  </div>

  <div class="city-banner-wrap hidden" id="city-banner-wrap">
    <div class="city-banner">
      <span id="city-banner-text">Showing stories</span>
      <button class="pill" type="button" id="reset-city-btn">Show All Cities</button>
    </div>
  </div>

  <main>
    <div class="content-layout">
      <section class="grid" id="grid">
        {grid_html}
        <div class="empty-state hidden" id="empty-state">
          No stories match this city/filter yet. <button class="pill" type="button" id="empty-reset">Show All Stories</button>
        </div>
      </section>
      <aside class="rail">
        <h3>Social &amp; Breaking Radar</h3>
        <ul class="rail-list">{rail_html}</ul>
      </aside>
    </div>
  </main>

  <footer>
    <div class="footer-inner">
      <div class="footer-brand">
        {LOGO_SVG}
        <div class="brand-text">
          <span class="brand-daily">DAILY</span>
          <span class="wm" style="font-size:18px;">INDUS<span>VALE</span></span>
        </div>
        <span>· Pakistan, Azad Jammu &amp; Kashmir &amp; Global Diaspora</span>
      </div>
      <div class="footer-actions">
        <button class="brand-btn nl" type="button" id="open-nl-modal">Newsletter Signup</button>
        <button class="brand-btn vol" type="button" id="open-vol-modal">Community Journalism Volunteers</button>
      </div>
    </div>
  </footer>

  <!-- Newsletter Pop-Up Modal -->
  <div class="modal-bg" id="nl-modal">
    <div class="modal-card">
      <div class="modal-head">
        <div class="brand-brand" style="display:flex;align-items:center;gap:10px;">
          {LOGO_SVG}
          <div>
            <div class="brand-daily">DAILY INDUSVALE</div>
            <strong style="font-size:16px;">Newsletter Signup</strong>
          </div>
        </div>
        <button class="pill" type="button" data-close="nl-modal">Close</button>
      </div>
      <form class="form-grid" id="newsletter-form">
        <input type="text" id="nl-name" placeholder="Full Name" required />
        <input type="email" id="nl-email" placeholder="Email Address" required />
        <input type="tel" id="nl-phone" placeholder="WhatsApp / Phone (e.g. +92 300 1234567)" required />
        <select id="nl-city" required>
          <option value="Islamabad / Rawalpindi">Islamabad / Rawalpindi</option>
          <option value="Muzaffarabad / AJK">Muzaffarabad / AJK</option>
          <option value="Mirpur / Kotli">Mirpur / Kotli</option>
          <option value="Karachi">Karachi</option>
          <option value="Lahore">Lahore</option>
          <option value="Gilgit-Baltistan">Gilgit-Baltistan</option>
          <option value="UK / Europe">UK / Europe</option>
          <option value="Gulf / Middle East">Gulf / Middle East</option>
          <option value="North America">North America</option>
        </select>
        <button class="submit-btn nl" type="submit">Subscribe</button>
      </form>
    </div>
  </div>

  <!-- Volunteer Pop-Up Modal -->
  <div class="modal-bg" id="vol-modal">
    <div class="modal-card">
      <div class="modal-head">
        <div style="display:flex;align-items:center;gap:10px;">
          {LOGO_SVG}
          <div>
            <div class="brand-daily">DAILY INDUSVALE</div>
            <strong style="font-size:16px;">Community Journalism Volunteers</strong>
          </div>
        </div>
        <button class="pill" type="button" data-close="vol-modal">Close</button>
      </div>
      <form class="form-grid" id="volunteer-form">
        <input type="text" id="vol-name" placeholder="Full Name" required />
        <input type="email" id="vol-email" placeholder="Email Address" required />
        <input type="tel" id="vol-phone" placeholder="WhatsApp / Phone (e.g. +92 300 1234567)" required />
        <input type="text" id="vol-location" placeholder="City / District / Country" required />
        <select id="vol-beat" required>
          <option value="Kashmir & AJK Ground Wire">Kashmir &amp; AJK Ground Wire</option>
          <option value="Business & Markets">Business &amp; Markets</option>
          <option value="Urdu Translation / Editing">Urdu Translation / Editing</option>
          <option value="Video / Social Radar">Video / Social Radar</option>
        </select>
        <input type="text" id="vol-portfolio" placeholder="Social or Portfolio Link (optional)" />
        <button class="submit-btn vol" type="submit">Apply</button>
      </form>
    </div>
  </div>

  <!-- Reader Drawer -->
  <div class="drawer-bg" id="drawer">
    <div class="drawer">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <div class="brand-text"><span class="brand-daily">DAILY</span><span class="wm" style="font-size:16px;">INDUS<span>VALE</span></span></div>
        <button class="pill" id="drawer-close" type="button">Close</button>
      </div>
      <div class="meta" id="d-meta"></div>
      <h2 id="d-title"></h2>
      <p id="d-body"></p>
      <div style="margin-top:8px;">
        <button class="share-btn" id="drawer-share-btn" type="button" style="padding:10px 18px;font-size:13px;">Share</button>
      </div>
    </div>
  </div>

  <!-- Share Modal -->
  <div class="modal-bg" id="share-modal">
    <div class="modal-card" style="width:min(380px,100%);">
      <div class="modal-head">
        <strong>Share Story</strong>
        <button class="pill" type="button" data-close="share-modal">Close</button>
      </div>
      <div id="share-title" style="font-size:13px;color:var(--muted);"></div>
      <div class="share-links">
        <a id="sh-wa" href="#" target="_blank" rel="noopener">WhatsApp</a>
        <a id="sh-x" href="#" target="_blank" rel="noopener">X / Twitter</a>
        <a id="sh-li" href="#" target="_blank" rel="noopener">LinkedIn</a>
        <button type="button" id="sh-copy">Copy Link</button>
      </div>
    </div>
  </div>

  <!-- Post-Submit Pop-Up Confirmation -->
  <div class="receipt-toast" id="receipt-toast" role="status" aria-live="polite">
    {LOGO_SVG}
    <span id="receipt-text"></span>
  </div>

  <script>
    const STORIES = {stories_json};
    const CITIES = {city_meta_js};
    const SIGNUP_ENDPOINT = {endpoint_js};
    let activeDesk = 'ALL';
    let activeCity = 'ALL';
    let currentDrawerIdx = 0;

    function showToast(text, warn = false) {{
      const toast = document.getElementById('receipt-toast');
      document.getElementById('receipt-text').textContent = text;
      toast.classList.toggle('warn', warn);
      toast.classList.add('show');
      clearTimeout(window.__toastTimer);
      window.__toastTimer = setTimeout(() => toast.classList.remove('show'), 4200);
    }}

    function applyFilters() {{
      const q = document.getElementById('search-input').value.trim().toLowerCase();
      const cityInfo = CITIES[activeCity] || CITIES['ALL'];
      const cityKeywords = activeCity === 'ALL' ? [] : (cityInfo.keywords || []);
      let visible = 0;

      document.querySelectorAll('article.story').forEach(card => {{
        const blob = card.dataset.search || '';
        const matchDesk = activeDesk === 'ALL' || card.dataset.desk === activeDesk;
        const matchSearch = !q || blob.includes(q);
        const matchCity = !cityKeywords.length || cityKeywords.some(k => blob.includes(k));
        const show = matchDesk && matchSearch && matchCity;
        card.classList.toggle('hidden', !show);
        if (show) visible++;
      }});

      const bannerWrap = document.getElementById('city-banner-wrap');
      if (activeCity === 'ALL') {{
        bannerWrap.classList.add('hidden');
      }} else {{
        bannerWrap.classList.remove('hidden');
        document.getElementById('city-banner-text').textContent =
          `Showing ${{visible}} ${{visible === 1 ? 'story' : 'stories'}} related to ${{cityInfo.label}}`;
      }}
      document.getElementById('empty-state').classList.toggle('hidden', visible > 0);
    }}

    function resetAllFilters() {{
      activeCity = 'ALL';
      activeDesk = 'ALL';
      document.getElementById('city-select').value = 'ALL';
      document.getElementById('search-input').value = '';
      document.getElementById('weather-readout').textContent = 'All Regions';
      document.querySelectorAll('.tab').forEach(t => t.classList.toggle('active', t.dataset.desk === 'ALL'));
      applyFilters();
    }}

    document.getElementById('lang-toggle').addEventListener('click', () => document.body.classList.toggle('urdu'));
    document.getElementById('search-input').addEventListener('input', applyFilters);
    document.getElementById('reset-city-btn').addEventListener('click', resetAllFilters);
    document.getElementById('empty-reset').addEventListener('click', resetAllFilters);

    document.getElementById('desk-tabs').addEventListener('click', (e) => {{
      const btn = e.target.closest('.tab');
      if (!btn) return;
      document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
      btn.classList.add('active');
      activeDesk = btn.dataset.desk;
      applyFilters();
    }});

    const nlModal = document.getElementById('nl-modal');
    const volModal = document.getElementById('vol-modal');
    const shareModal = document.getElementById('share-modal');
    const drawer = document.getElementById('drawer');

    document.getElementById('open-nl-modal').addEventListener('click', () => nlModal.classList.add('open'));
    document.getElementById('open-vol-modal').addEventListener('click', () => volModal.classList.add('open'));

    document.querySelectorAll('[data-close]').forEach(btn => {{
      btn.addEventListener('click', () => document.getElementById(btn.dataset.close).classList.remove('open'));
    }});
    [nlModal, volModal, shareModal].forEach(m => {{
      m.addEventListener('click', (e) => {{ if (e.target === m) m.classList.remove('open'); }});
    }});

    function openStory(idx) {{
      const s = STORIES[idx];
      if (!s) return;
      currentDrawerIdx = idx;
      const ur = document.body.classList.contains('urdu');
      const title = ur ? s.title_ur : s.title_en;
      document.getElementById('d-meta').textContent = `${{s.desk}} · ${{s.region}} · ${{s.date}} · ${{s.source_name}}`;
      const t = document.getElementById('d-title'), b = document.getElementById('d-body');
      t.dir = b.dir = ur ? 'rtl' : 'ltr';
      t.textContent = title;
      b.textContent = s.body_en || (ur ? s.summary_ur : s.summary_en);
      drawer.classList.add('open');
    }}

    async function shareStory(idx) {{
      const s = STORIES[idx];
      if (!s) return;
      const ur = document.body.classList.contains('urdu');
      const title = ur ? s.title_ur : s.title_en;
      const url = (s.source_url && s.source_url !== '#') ? s.source_url : window.location.href;
      if (navigator.share) {{
        try {{
          await navigator.share({{ title: 'Daily INDUSVALE — ' + title, text: title, url }});
          return;
        }} catch (_) {{}}
      }}
      document.getElementById('share-title').textContent = title;
      document.getElementById('sh-wa').href = `https://wa.me/?text=${{encodeURIComponent(title + ' — ' + url)}}`;
      document.getElementById('sh-x').href = `https://twitter.com/intent/tweet?text=${{encodeURIComponent(title)}}&url=${{encodeURIComponent(url)}}`;
      document.getElementById('sh-li').href = `https://www.linkedin.com/sharing/share-offsite/?url=${{encodeURIComponent(url)}}`;
      document.getElementById('sh-copy').onclick = () => {{
        navigator.clipboard.writeText(url).then(() => {{
          document.getElementById('sh-copy').textContent = 'Copied!';
          setTimeout(() => document.getElementById('sh-copy').textContent = 'Copy Link', 1500);
        }});
      }};
      shareModal.classList.add('open');
    }}

    document.addEventListener('click', (e) => {{
      const shBtn = e.target.closest('[data-share]');
      if (shBtn) {{ shareStory(Number(shBtn.dataset.share)); return; }}
      const trigger = e.target.closest('[data-open]');
      if (trigger) openStory(Number(trigger.dataset.open));
    }});
    document.getElementById('drawer-share-btn').addEventListener('click', () => shareStory(currentDrawerIdx));
    document.getElementById('drawer-close').addEventListener('click', () => drawer.classList.remove('open'));
    drawer.addEventListener('click', (e) => {{ if (e.target === drawer) drawer.classList.remove('open'); }});

    const citySel = document.getElementById('city-select');
    async function loadWeather(cityKey) {{
      const info = CITIES[cityKey];
      if (!info || cityKey === 'ALL') {{
        document.getElementById('weather-readout').textContent = 'All Regions';
        return;
      }}
      try {{
        const r = await fetch(`https://api.open-meteo.com/v1/forecast?latitude=${{info.lat}}&longitude=${{info.lon}}&current=temperature_2m,wind_speed_10m`);
        const d = await r.json();
        const cur = d.current || {{}};
        document.getElementById('weather-readout').textContent =
          `${{Math.round(cur.temperature_2m)}}°C · ${{Math.round(cur.wind_speed_10m)}} km/h`;
      }} catch (_) {{
        document.getElementById('weather-readout').textContent = 'Weather N/A';
      }}
    }}
    citySel.addEventListener('change', () => {{
      activeCity = citySel.value;
      loadWeather(activeCity);
      applyFilters();
    }});

    async function syncFX() {{
      try {{
        const r = await fetch('https://open.er-api.com/v6/latest/USD', {{ cache: 'no-store' }});
        const d = await r.json();
        if (d.result === 'success' && d.rates && d.rates.PKR) {{
          const pkr = d.rates.PKR;
          const setVal = (id, v) => {{
            const el = document.getElementById(id);
            if (!el) return;
            const badge = el.querySelector('.delta');
            el.textContent = 'Rs ' + v.toFixed(2) + ' ';
            if (badge) el.appendChild(badge);
          }};
          setVal('k-usd', pkr);
          if (d.rates.GBP) setVal('k-gbp', pkr / d.rates.GBP);
          if (d.rates.AED) setVal('k-aed', pkr / d.rates.AED);
          if (d.rates.SAR) setVal('k-sar', pkr / d.rates.SAR);
          document.getElementById('fx-stamp').textContent = 'Live FX: ' + new Date().toLocaleTimeString([], {{ hour:'2-digit', minute:'2-digit' }});
        }}
      }} catch (_) {{}}
    }}
    syncFX();
    setInterval(syncFX, 60000);

    async function submitSignup(payload, modalEl, formEl, successText) {{
      if (!SIGNUP_ENDPOINT || !SIGNUP_ENDPOINT.startsWith('https://script.google.com/')) {{
        modalEl.classList.remove('open');
        showToast('Signup endpoint not baked yet—verify SIGNUP_ENDPOINT secret and re-run workflow.', true);
        return;
      }}
      try {{
        await fetch(SIGNUP_ENDPOINT, {{
          method: 'POST',
          mode: 'no-cors',
          headers: {{ 'Content-Type': 'text/plain' }},
          body: JSON.stringify(payload)
        }});
        formEl.reset();
        modalEl.classList.remove('open');
        showToast(successText, false);
      }} catch (_) {{
        modalEl.classList.remove('open');
        showToast('Submission failed—check Google Apps Script access (Anyone).', true);
      }}
    }}

    document.getElementById('newsletter-form').addEventListener('submit', (e) => {{
      e.preventDefault();
      submitSignup({{
        type: 'daily_indusvale_newsletter',
        name: document.getElementById('nl-name').value.trim(),
        email: document.getElementById('nl-email').value.trim(),
        phone: document.getElementById('nl-phone').value.trim(),
        city: document.getElementById('nl-city').value,
        ts: new Date().toISOString()
      }}, nlModal, e.target, 'Subscribed to Daily INDUSVALE.');
    }});

    document.getElementById('volunteer-form').addEventListener('submit', (e) => {{
      e.preventDefault();
      submitSignup({{
        type: 'daily_indusvale_volunteers',
        name: document.getElementById('vol-name').value.trim(),
        email: document.getElementById('vol-email').value.trim(),
        phone: document.getElementById('vol-phone').value.trim(),
        location: document.getElementById('vol-location').value.trim(),
        beat: document.getElementById('vol-beat').value,
        portfolio: document.getElementById('vol-portfolio').value.trim(),
        ts: new Date().toISOString()
      }}, volModal, e.target, 'Volunteer application sent to the newsroom.');
    }});
  </script>
</body>
</html>"""
    (DIST_DIR / "index.html").write_text(page, encoding="utf-8")
    print(f"Built Daily INDUSVALE dist/index.html with {len(stories)} stories and {len(CITIES)-1} cities.")


if __name__ == "__main__":
    main()
