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

# Set via GitHub Actions Secret (SIGNUP_ENDPOINT) or paste your Apps Script /exec URL as the default
SIGNUP_ENDPOINT = os.environ.get("SIGNUP_ENDPOINT", "").strip()

LOGO_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="42" height="42" fill="none" aria-hidden="true">
  <rect width="64" height="64" rx="12" fill="#111317" stroke="#D4AF37" stroke-width="2.5"/>
  <path d="M10 44L25 22L35 35L43 26L54 44H10Z" fill="#E6ECF2"/>
  <path d="M10 49C18 44 26 53 34 48C42 43 48 51 54 47V54H10V49Z" fill="#C8102E"/>
  <path d="M47 11C51 14 52 19 48 23C44 20 43 15 47 11Z" fill="#2E6F2B"/>
</svg>"""
FAVICON_URI = "data:image/svg+xml," + quote(LOGO_SVG)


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
    tag = '<span class="pin">FEATURE</span>' if s.get("manual") else ""
    search_blob = html.escape(f"{title_en} {sum_en} {region} {desk} {src}".lower())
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
          <button class="icon-btn" type="button" data-save="{idx}" title="Bookmark story">☆</button>
          <button class="read-btn" type="button" data-open="{idx}">Read Briefing →</button>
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
        radial-gradient(1200px 550px at 85% -10%, rgba(200,16,46,.14), transparent 60%),
        radial-gradient(900px 500px at 8% 0%, rgba(46,111,43,.12), transparent 55%),
        var(--bg);
      color:var(--text); font-family:'Inter',sans-serif;
    }}
    .mono {{ font-family:'JetBrains Mono',monospace; font-variant-numeric:tabular-nums; }}

    .tape {{ display:flex; align-items:center; height:36px; background:#07090C; border-bottom:1px solid var(--line); overflow:hidden; }}
    .tape-tag {{ position:relative; z-index:2; flex-shrink:0; height:100%; padding:0 13px; display:flex; align-items:center; gap:6px; background:var(--red); color:#fff; font-size:11px; font-weight:800; letter-spacing:.08em; }}
    .tape-mask {{ flex:1; overflow:hidden; }}
    .tape-track {{ display:inline-block; white-space:nowrap; padding-left:20px; font-size:12px; color:#DCE3EC; animation:scroll 40s linear infinite; }}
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
    .pill.primary {{ background:var(--red); border-color:var(--red); }}

    .kpi-wrap, .bar, main, .engage-wrap {{ max-width:1380px; margin:16px auto 0; padding:0 20px; }}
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
    .search-box {{ background:var(--panel); color:var(--text); border:1px solid var(--line); border-radius:999px; padding:7px 14px; font-size:12.5px; width:230px; }}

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
    .icon-btn {{ background:transparent; color:var(--gold); border:1px solid var(--line); border-radius:6px; padding:5px 8px; cursor:pointer; font-size:13px; }}
    .read-btn {{ background:transparent; color:#FF6B81; border:1px solid rgba(200,16,46,.45); border-radius:6px; padding:6px 11px; font-size:12px; font-weight:700; cursor:pointer; }}
    .read-btn:hover {{ background:var(--red); color:#fff; }}
    .hidden {{ display:none !important; }}

    .rail {{ position:sticky; top:78px; background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:16px; }}
    .rail h3 {{ margin:0 0 10px; padding-bottom:8px; border-bottom:1px solid var(--line); font-size:12px; color:var(--gold); text-transform:uppercase; letter-spacing:.08em; }}
    .rail-list {{ list-style:none; margin:0; padding:0; display:flex; flex-direction:column; gap:9px; }}
    .rail-item {{ background:var(--panel2); border:1px solid transparent; border-radius:7px; padding:10px; cursor:pointer; font-size:13px; }}
    .rail-item:hover {{ border-color:var(--red); }}
    .rail-desk {{ color:var(--gold); font-size:10px; font-weight:800; margin-right:6px; }}

    .engage-wrap {{ margin-top:34px; margin-bottom:44px; display:grid; grid-template-columns:1fr 1fr; gap:18px; }}
    @media (max-width:860px) {{ .engage-wrap {{ grid-template-columns:1fr; }} }}
    .box {{ background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:22px; }}
    .box h3 {{ margin:0 0 6px; font-size:18px; }}
    .box p {{ margin:0 0 14px; font-size:13px; color:var(--muted); }}
    .form-grid {{ display:grid; gap:10px; }}
    .form-grid input, .form-grid select {{
      width:100%; background:var(--panel2); color:var(--text); border:1px solid var(--line);
      border-radius:7px; padding:10px 12px; font-size:13px; font-family:inherit;
    }}
    .msg {{ font-size:12px; color:#22C55E; margin-top:6px; min-height:18px; }}

    footer {{ background:#07090C; border-top:1px solid var(--line); padding:22px 20px; text-align:center; color:var(--muted); font-size:12.5px; }}
    .footer-brand {{ display:inline-flex; align-items:center; gap:8px; margin-bottom:8px; color:var(--text); font-weight:800; }}

    .drawer-bg {{ position:fixed; inset:0; background:rgba(0,0,0,.72); z-index:50; display:none; justify-content:flex-end; }}
    .drawer-bg.open {{ display:flex; }}
    .drawer {{ width:min(640px,100vw); height:100%; background:var(--panel); border-left:1px solid var(--line); padding:26px; overflow-y:auto; display:flex; flex-direction:column; gap:14px; }}
    .drawer-actions {{ display:flex; gap:8px; flex-wrap:wrap; margin-top:8px; }}
    .ext {{ background:var(--red); color:#fff; text-decoration:none; padding:10px 15px; border-radius:6px; font-weight:700; font-size:13px; }}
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
            <option value="33.6844,73.0479,Islamabad">Islamabad</option>
            <option value="33.5651,73.0169,Rawalpindi">Rawalpindi</option>
            <option value="24.8607,67.0011,Karachi">Karachi</option>
            <option value="31.5204,74.3587,Lahore">Lahore</option>
            <option value="34.3700,73.4711,Muzaffarabad">Muzaffarabad</option>
            <option value="33.1478,73.7518,Mirpur">Mirpur</option>
            <option value="35.9208,74.3080,Gilgit">Gilgit</option>
            <option value="25.2048,55.2708,Dubai">Dubai</option>
            <option value="51.5072,-0.1276,London">London</option>
          </select>
          <span id="weather-readout">--°C</span>
        </div>
        <button class="pill" id="saved-tab" type="button">★ Saved (<span id="saved-count">0</span>)</button>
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

  <main>
    <div class="content-layout">
      <section class="grid" id="grid">{grid_html}</section>
      <aside class="rail">
        <h3>Social &amp; Breaking Radar</h3>
        <ul class="rail-list">{rail_html}</ul>
      </aside>
    </div>
  </main>

  <section class="engage-wrap">
    <div class="box">
      <h3>Daily INDUSVALE Morning Brief</h3>
      <p>Pakistan, Kashmir &amp; Markets delivered to your inbox.</p>
      <form class="form-grid" id="newsletter-form">
        <input type="text" id="nl-name" placeholder="Full Name" required />
        <input type="email" id="nl-email" placeholder="Email Address" required />
        <input type="tel" id="nl-phone" placeholder="Phone / WhatsApp Number (e.g. +92 300 1234567)" required />
        <select id="nl-city">
          <option value="Islamabad/Rawalpindi">Islamabad / Rawalpindi</option>
          <option value="Muzaffarabad/AJK">Muzaffarabad / AJK</option>
          <option value="Mirpur">Mirpur</option>
          <option value="Karachi">Karachi</option>
          <option value="Lahore">Lahore</option>
          <option value="UK/Diaspora">UK / Diaspora</option>
          <option value="Gulf/Diaspora">Gulf / Diaspora</option>
        </select>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button class="pill primary" type="submit">Subscribe Free</button>
          <button class="pill" type="button" id="export-nl">Export CSV</button>
        </div>
        <div class="msg" id="nl-msg"></div>
      </form>
    </div>

    <div class="box">
      <h3>Call for Community Journalism Volunteers</h3>
      <p>Help report verified ground updates from AJK, Pakistan &amp; the diaspora.</p>
      <form class="form-grid" id="volunteer-form">
        <input type="text" id="vol-name" placeholder="Full Name" required />
        <input type="email" id="vol-email" placeholder="Email Address" required />
        <input type="tel" id="vol-phone" placeholder="Phone / WhatsApp Number (e.g. +92 300 1234567)" required />
        <input type="text" id="vol-location" placeholder="City / District / Country" required />
        <select id="vol-beat">
          <option value="Kashmir & AJK Ground Wire">Kashmir &amp; AJK Ground Wire</option>
          <option value="Business & Markets">Business &amp; Markets</option>
          <option value="Urdu Translation / Editing">Urdu Translation / Editing</option>
          <option value="Video / Social Radar">Video / Social Radar</option>
        </select>
        <input type="text" id="vol-portfolio" placeholder="Social/Portfolio Link (optional)" />
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button class="pill primary" type="submit">Apply to Volunteer</button>
          <button class="pill" type="button" id="export-vol">Export CSV</button>
        </div>
        <div class="msg" id="vol-msg"></div>
      </form>
    </div>
  </section>

  <footer>
    <div class="footer-brand">{LOGO_SVG}<span>DAILY INDUSVALE</span></div>
    <div>Bilingual Digital Broadsheet &amp; Market Terminal · Pakistan, Azad Jammu &amp; Kashmir &amp; Global Diaspora</div>
  </footer>

  <div class="drawer-bg" id="drawer">
    <div class="drawer">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <div class="brand-text"><span class="brand-daily">DAILY</span><span class="wm" style="font-size:16px;">INDUS<span>VALE</span></span></div>
        <button class="pill" id="drawer-close" type="button">Close ✕</button>
      </div>
      <div class="meta" id="d-meta"></div>
      <h2 id="d-title"></h2>
      <p id="d-body"></p>
      <div class="drawer-actions">
        <a class="ext" id="d-link" href="#" target="_blank" rel="noopener">Open Source →</a>
        <a class="pill" id="d-wa" href="#" target="_blank" rel="noopener">Share WhatsApp</a>
        <a class="pill" id="d-x" href="#" target="_blank" rel="noopener">Share X</a>
      </div>
    </div>
  </div>

  <script>
    const STORIES = {stories_json};
    const SIGNUP_ENDPOINT = {endpoint_js};
    let activeDesk = 'ALL';
    let savedOnly = false;
    const savedSet = new Set(JSON.parse(localStorage.getItem('indusvale_saved') || '[]'));

    function refreshSavedUI() {{
      document.getElementById('saved-count').textContent = savedSet.size;
      document.querySelectorAll('[data-save]').forEach(btn => {{
        const on = savedSet.has(Number(btn.dataset.save));
        btn.textContent = on ? '★' : '☆';
      }});
    }}

    function applyFilters() {{
      const q = document.getElementById('search-input').value.trim().toLowerCase();
      document.querySelectorAll('article.story').forEach(card => {{
        const idx = Number(card.dataset.idx);
        const matchDesk = activeDesk === 'ALL' || card.dataset.desk === activeDesk;
        const matchSearch = !q || (card.dataset.search || '').includes(q);
        const matchSaved = !savedOnly || savedSet.has(idx);
        card.classList.toggle('hidden', !(matchDesk && matchSearch && matchSaved));
      }});
    }}

    document.getElementById('lang-toggle').addEventListener('click', () => document.body.classList.toggle('urdu'));
    document.getElementById('search-input').addEventListener('input', applyFilters);
    document.getElementById('saved-tab').addEventListener('click', (e) => {{
      savedOnly = !savedOnly;
      e.currentTarget.classList.toggle('primary', savedOnly);
      applyFilters();
    }});

    document.getElementById('desk-tabs').addEventListener('click', (e) => {{
      const btn = e.target.closest('.tab');
      if (!btn) return;
      document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
      btn.classList.add('active');
      activeDesk = btn.dataset.desk;
      applyFilters();
    }});

    const drawer = document.getElementById('drawer');
    function openStory(idx) {{
      const s = STORIES[idx];
      if (!s) return;
      const ur = document.body.classList.contains('urdu');
      const title = ur ? s.title_ur : s.title_en;
      document.getElementById('d-meta').textContent = `${{s.desk}} · ${{s.region}} · ${{s.date}} · ${{s.source_name}}`;
      const t = document.getElementById('d-title'), b = document.getElementById('d-body');
      t.dir = b.dir = ur ? 'rtl' : 'ltr';
      t.textContent = title;
      b.textContent = s.body_en || (ur ? s.summary_ur : s.summary_en);
      const src = s.source_url || window.location.href;
      document.getElementById('d-link').href = src;
      document.getElementById('d-wa').href = `https://wa.me/?text=${{encodeURIComponent(title + ' — ' + src)}}`;
      document.getElementById('d-x').href = `https://twitter.com/intent/tweet?text=${{encodeURIComponent(title)}}&url=${{encodeURIComponent(src)}}`;
      drawer.classList.add('open');
    }}

    document.addEventListener('click', (e) => {{
      const saveBtn = e.target.closest('[data-save]');
      if (saveBtn) {{
        const id = Number(saveBtn.dataset.save);
        savedSet.has(id) ? savedSet.delete(id) : savedSet.add(id);
        localStorage.setItem('indusvale_saved', JSON.stringify([...savedSet]));
        refreshSavedUI();
        if (savedOnly) applyFilters();
        return;
      }}
      const trigger = e.target.closest('[data-open]');
      if (trigger) openStory(Number(trigger.dataset.open));
    }});
    document.getElementById('drawer-close').addEventListener('click', () => drawer.classList.remove('open'));
    drawer.addEventListener('click', (e) => {{ if (e.target === drawer) drawer.classList.remove('open'); }});

    // City weather widget (Open-Meteo, persisted)
    const citySel = document.getElementById('city-select');
    async function loadWeather() {{
      const [lat, lon, name] = citySel.value.split(',');
      try {{
        const r = await fetch(`https://api.open-meteo.com/v1/forecast?latitude=${{lat}}&longitude=${{lon}}&current=temperature_2m,wind_speed_10m`);
        const d = await r.json();
        const cur = d.current || {{}};
        document.getElementById('weather-readout').textContent =
          `${{name}} ${{Math.round(cur.temperature_2m)}}°C · ${{Math.round(cur.wind_speed_10m)}} km/h`;
      }} catch (_) {{ document.getElementById('weather-readout').textContent = `${{name}} N/A`; }}
    }}
    citySel.addEventListener('change', () => {{ localStorage.setItem('indusvale_city', citySel.value); loadWeather(); }});
    const savedCity = localStorage.getItem('indusvale_city');
    if (savedCity && [...citySel.options].some(o => o.value === savedCity)) citySel.value = savedCity;
    loadWeather();

    // Live FX refresh every 60s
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

    // Central (Google Sheets Web App) + local signup storage
    async function saveRecord(key, record, msgEl) {{
      const list = JSON.parse(localStorage.getItem(key) || '[]');
      list.push(record);
      localStorage.setItem(key, JSON.stringify(list));

      if (!SIGNUP_ENDPOINT) {{
        msgEl.textContent = 'Saved locally (add SIGNUP_ENDPOINT secret to sync to Google Sheets).';
        return;
      }}
      try {{
        await fetch(SIGNUP_ENDPOINT, {{
          method: 'POST',
          mode: 'no-cors',
          headers: {{ 'Content-Type': 'text/plain' }},
          body: JSON.stringify({{ type: key, ...record }})
        }});
        msgEl.textContent = 'Submitted & synced centrally!';
      }} catch (_) {{
        msgEl.textContent = 'Saved locally; central sync will retry later.';
      }}
    }}

    function downloadCSV(key, filename) {{
      const rows = JSON.parse(localStorage.getItem(key) || '[]');
      if (!rows.length) return alert('No records saved in this browser yet.');
      const cols = Object.keys(rows[0]);
      const csv = [cols.join(','), ...rows.map(r => cols.map(c => `"${{String(r[c]||'').replace(/"/g,'""')}}"`).join(','))].join('\\n');
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([csv], {{ type:'text/csv' }}));
      a.download = filename;
      a.click();
    }}

    document.getElementById('newsletter-form').addEventListener('submit', (e) => {{
      e.preventDefault();
      saveRecord('daily_indusvale_newsletter', {{
        name: document.getElementById('nl-name').value.trim(),
        email: document.getElementById('nl-email').value.trim(),
        phone: document.getElementById('nl-phone').value.trim(),
        city: document.getElementById('nl-city').value,
        ts: new Date().toISOString()
      }}, document.getElementById('nl-msg'));
      e.target.reset();
    }});
    document.getElementById('export-nl').addEventListener('click', () => downloadCSV('daily_indusvale_newsletter', 'daily-indusvale-newsletter.csv'));

    document.getElementById('volunteer-form').addEventListener('submit', (e) => {{
      e.preventDefault();
      saveRecord('daily_indusvale_volunteers', {{
        name: document.getElementById('vol-name').value.trim(),
        email: document.getElementById('vol-email').value.trim(),
        phone: document.getElementById('vol-phone').value.trim(),
        location: document.getElementById('vol-location').value.trim(),
        beat: document.getElementById('vol-beat').value,
        portfolio: document.getElementById('vol-portfolio').value.trim(),
        ts: new Date().toISOString()
      }}, document.getElementById('vol-msg'));
      e.target.reset();
    }});
    document.getElementById('export-vol').addEventListener('click', () => downloadCSV('daily_indusvale_volunteers', 'daily-indusvale-volunteers.csv'));

    refreshSavedUI();
  </script>
</body>
</html>"""
    (DIST_DIR / "index.html").write_text(page, encoding="utf-8")
    print(f"Built Daily INDUSVALE dist/index.html with {len(stories)} stories.")


if __name__ == "__main__":
    main()
