import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANUAL_DIR = ROOT / "content" / "manual"
AUTO_LATEST = ROOT / "content" / "auto" / "latest.json"
MARKET_FILE = ROOT / "data" / "market.json"
DIST_DIR = ROOT / "dist"


def load_stories():
    auto_stories = []
    manual_stories = []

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

    # Dynamic lead: newest auto wire/market/social stories first, manual features after
    return auto_stories + manual_stories


def delta_badge(curr, prev):
    try:
        c, p = float(curr), float(prev)
        if p == 0:
            return ""
        pct = ((c - p) / p) * 100
        if abs(pct) < 0.01:
            return '<span class="delta flat">0.00%</span>'
        cls = "up" if pct > 0 else "down"
        arrow = "▲" if pct > 0 else "▼"
        return f'<span class="delta {cls}">{arrow} {abs(pct):.2f}%</span>'
    except Exception:
        return ""


def render_story(s, idx, hero=False):
    desk = html.escape((s.get("desk") or "WIRE").upper())
    title_en = html.escape(s.get("title_en", ""))
    title_ur = html.escape(s.get("title_ur", title_en))
    sum_en = html.escape(s.get("summary_en", ""))
    sum_ur = html.escape(s.get("summary_ur", sum_en))
    region = html.escape(s.get("region", "Pakistan & AJK"))
    date = html.escape(s.get("date", ""))
    src = html.escape(s.get("source_name", "INDUSVALE"))
    tag = '<span class="pin">FEATURE</span>' if s.get("manual") else ""
    cls = "story hero-story" if hero else "story"
    return f"""
    <article class="{cls}" data-desk="{desk}" data-idx="{idx}">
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
        <button class="read-btn" type="button" data-open="{idx}">Read Briefing →</button>
      </div>
    </article>
    """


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
            "title_en": "Awaiting next 3-hourly wire cycle",
            "title_ur": "اگلی بریفنگ کا انتظار",
            "summary_en": "Run edition-3h.yml in GitHub Actions to populate live news and social pickups.",
            "summary_ur": "لائیو خبروں کے لیے ورک فلو چلائیں۔",
            "source_name": "INDUSVALE",
            "source_url": "#",
        }]

    hero_html = render_story(stories[0], 0, hero=True)
    social_cards = [
        (i, s) for i, s in enumerate(stories)
        if (s.get("desk") or "").upper() == "SOCIAL" or "social" in (s.get("source_name") or "").lower()
    ]
    rail_source = social_cards[:6] if social_cards else [(i, s) for i, s in enumerate(stories[1:7], start=1)]
    rail_html = "".join(
        f'<li class="rail-item" data-open="{i}"><span class="rail-desk">{html.escape((s.get("desk") or "SOCIAL").upper())}</span>'
        f'<span class="en">{html.escape(s.get("title_en", ""))}</span>'
        f'<span class="ur" dir="rtl">{html.escape(s.get("title_ur", s.get("title_en", "")))}</span></li>'
        for i, s in rail_source
    )
    grid_html = "\n".join(render_story(s, i) for i, s in enumerate(stories[1:], start=1))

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
            "source_name": s.get("source_name", "INDUSVALE"),
            "source_url": s.get("source_url", "#"),
        }
        for s in stories
    ], ensure_ascii=False).replace("</", "<\\/")

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>INDUSVALE — Live Wire, Weather & Markets</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;700&family=Montserrat:wght@700;900&family=Noto+Nastaliq+Urdu:wght@400;700&display=swap" rel="stylesheet" />
  <style>
    :root {{
      --bg:#0B0D10; --panel:#12161C; --panel2:#181D25; --line:#262E3A;
      --text:#F2F5F8; --muted:#93A0B2; --red:#C8102E; --green:#2E6F2B; --gold:#D4AF37;
    }}
    * {{ box-sizing:border-box; }}
    body {{ margin:0; background:var(--bg); color:var(--text); font-family:'Inter',sans-serif; }}
    .mono {{ font-family:'JetBrains Mono',monospace; font-variant-numeric:tabular-nums; }}

    /* Fixed marquee (no overlap) */
    .tape {{ display:flex; align-items:center; height:36px; background:#07090C; border-bottom:1px solid var(--line); overflow:hidden; }}
    .tape-tag {{ position:relative; z-index:2; flex-shrink:0; height:100%; padding:0 12px; display:flex; align-items:center; background:var(--red); color:#fff; font-size:11px; font-weight:800; letter-spacing:.08em; }}
    .tape-mask {{ flex:1; overflow:hidden; }}
    .tape-track {{ display:inline-block; white-space:nowrap; padding-left:18px; font-size:12px; color:#DCE3EC; animation:scroll 36s linear infinite; }}
    .tape:hover .tape-track {{ animation-play-state:paused; }}
    @keyframes scroll {{ from {{ transform:translateX(0); }} to {{ transform:translateX(-50%); }} }}

    header {{ position:sticky; top:0; z-index:30; backdrop-filter:blur(12px); background:rgba(11,13,16,.9); border-bottom:1px solid var(--line); }}
    .head-inner {{ max-width:1360px; margin:0 auto; padding:12px 20px; display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap; }}
    .wm {{ font-family:'Montserrat',sans-serif; font-size:23px; font-weight:900; }}
    .wm span {{ color:var(--red); }}
    .controls {{ display:flex; align-items:center; gap:8px; flex-wrap:wrap; }}
    .weather-box {{ display:flex; align-items:center; gap:8px; background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:5px 10px; font-size:12px; }}
    .weather-box select {{ background:var(--panel2); color:var(--text); border:1px solid var(--line); border-radius:5px; padding:4px 8px; font-size:12px; }}
    .pill {{ background:var(--panel2); color:var(--text); border:1px solid var(--line); border-radius:7px; padding:8px 13px; font-size:12px; font-weight:700; cursor:pointer; }}
    .pill.primary {{ background:var(--red); border-color:var(--red); }}

    .kpi-wrap, .bar, main {{ max-width:1360px; margin:14px auto 0; padding:0 20px; }}
    .kpi-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(145px,1fr)); gap:10px; }}
    .kpi {{ background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:10px 12px; }}
    .kpi-lbl {{ font-size:10px; color:var(--muted); text-transform:uppercase; letter-spacing:.06em; }}
    .kpi-val {{ font-size:14px; font-weight:700; margin-top:4px; }}
    .delta {{ font-size:10px; margin-left:6px; }}
    .delta.up {{ color:#22C55E; }} .delta.down {{ color:#EF4444; }} .delta.flat {{ color:var(--muted); }}

    .bar {{ display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; }}
    .tabs {{ display:flex; gap:8px; flex-wrap:wrap; }}
    .tab {{ background:transparent; color:var(--muted); border:1px solid var(--line); border-radius:999px; padding:7px 14px; font-size:12px; font-weight:700; cursor:pointer; }}
    .tab.active {{ background:var(--text); color:var(--bg); border-color:var(--text); }}

    main {{ margin-bottom:56px; }}
    .bento {{ display:grid; grid-template-columns:1.8fr 1fr; gap:18px; margin-bottom:18px; }}
    @media (max-width:980px) {{ .bento {{ grid-template-columns:1fr; }} }}
    .rail {{ background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:16px; }}
    .rail h3 {{ margin:0 0 10px; padding-bottom:8px; border-bottom:1px solid var(--line); font-size:12px; color:var(--gold); text-transform:uppercase; letter-spacing:.08em; }}
    .rail-list {{ list-style:none; margin:0; padding:0; display:flex; flex-direction:column; gap:9px; }}
    .rail-item {{ background:var(--panel2); border:1px solid transparent; border-radius:7px; padding:10px; cursor:pointer; font-size:13px; }}
    .rail-item:hover {{ border-color:var(--red); }}
    .rail-desk {{ color:var(--gold); font-size:10px; font-weight:800; margin-right:6px; }}

    .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(310px,1fr)); gap:16px; }}
    .story {{ background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:20px; display:flex; flex-direction:column; gap:10px; }}
    .hero-story {{ background:linear-gradient(145deg,#171C24,#101318); border-left:4px solid var(--red); padding:28px; }}
    .hero-story h2 {{ font-size:clamp(23px,3vw,33px); line-height:1.2; }}
    .meta {{ display:flex; gap:8px; flex-wrap:wrap; font-size:11.5px; color:var(--muted); align-items:center; }}
    .badge {{ padding:2px 8px; border-radius:4px; font-size:10px; font-weight:800; color:#fff; background:var(--red); }}
    .badge.desk-markets {{ background:var(--green); }} .badge.desk-social {{ background:#1D4ED8; }} .badge.desk-magazine {{ background:#9A5B13; }}
    .pin {{ background:var(--gold); color:#0B0D10; padding:2px 7px; border-radius:4px; font-size:10px; font-weight:800; }}
    h2 {{ margin:0; font-size:18px; line-height:1.35; }}
    p {{ margin:0; color:#C5D0DE; font-size:14px; }}
    .ur {{ font-family:'Noto Nastaliq Urdu',serif; line-height:2.15; display:none; }}
    body.urdu .en {{ display:none; }} body.urdu .ur {{ display:block; }}
    .foot {{ margin-top:auto; padding-top:8px; display:flex; justify-content:space-between; align-items:center; }}
    .src-label {{ font-size:11.5px; color:var(--muted); }}
    .read-btn {{ background:transparent; color:#FF6B81; border:1px solid rgba(200,16,46,.45); border-radius:6px; padding:6px 11px; font-size:12px; font-weight:700; cursor:pointer; }}
    .read-btn:hover {{ background:var(--red); color:#fff; }}
    .hidden {{ display:none !important; }}

    .drawer-bg {{ position:fixed; inset:0; background:rgba(0,0,0,.7); z-index:50; display:none; justify-content:flex-end; }}
    .drawer-bg.open {{ display:flex; }}
    .drawer {{ width:min(640px,100vw); height:100%; background:var(--panel); border-left:1px solid var(--line); padding:26px; overflow-y:auto; display:flex; flex-direction:column; gap:14px; }}
    .ext {{ width:fit-content; background:var(--red); color:#fff; text-decoration:none; padding:10px 15px; border-radius:6px; font-weight:700; font-size:13px; }}
  </style>
</head>
<body>
  <div class="tape">
    <div class="tape-tag mono">● LIVE WIRE</div>
    <div class="tape-mask"><div class="tape-track mono">{html.escape(ticker_text)} &nbsp;&nbsp; • &nbsp;&nbsp; {html.escape(ticker_text)}</div></div>
  </div>

  <header>
    <div class="head-inner">
      <div class="wm">INDUS<span>VALE</span></div>
      <div class="controls">
        <div class="weather-box mono">
          <select id="city-select" aria-label="Select City">
            <option value="33.6844,73.0479,Islamabad">Islamabad</option>
            <option value="33.5651,73.0169,Rawalpindi">Rawalpindi</option>
            <option value="24.8607,67.0011,Karachi">Karachi</option>
            <option value="31.5204,74.3587,Lahore">Lahore</option>
            <option value="34.3700,73.4711,Muzaffarabad">Muzaffarabad</option>
            <option value="35.9208,74.3080,Gilgit">Gilgit</option>
            <option value="25.2048,55.2708,Dubai">Dubai</option>
            <option value="51.5072,-0.1276,London">London</option>
          </select>
          <span id="weather-readout">--°C</span>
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
    <div class="meta mono" id="fx-stamp">Updated: {html.escape(str(market.get('updated_at','')))}</div>
  </div>

  <main>
    <div class="bento">
      <section>{hero_html}</section>
      <aside class="rail">
        <h3>Social &amp; Breaking Radar</h3>
        <ul class="rail-list">{rail_html}</ul>
      </aside>
    </div>
    <section class="grid" id="grid">{grid_html}</section>
  </main>

  <div class="drawer-bg" id="drawer">
    <div class="drawer">
      <button class="pill" id="drawer-close" type="button" style="align-self:flex-end;">Close ✕</button>
      <div class="meta" id="d-meta"></div>
      <h2 id="d-title"></h2>
      <p id="d-body"></p>
      <a class="ext" id="d-link" href="#" target="_blank" rel="noopener">Open Original Source →</a>
    </div>
  </div>

  <script>
    const STORIES = {stories_json};

    // Language toggle
    document.getElementById('lang-toggle').addEventListener('click', () => {{
      document.body.classList.toggle('urdu');
    }});

    // Desk filtering
    document.getElementById('desk-tabs').addEventListener('click', (e) => {{
      const btn = e.target.closest('.tab');
      if (!btn) return;
      document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
      btn.classList.add('active');
      const desk = btn.dataset.desk;
      document.querySelectorAll('article.story').forEach(card => {{
        card.classList.toggle('hidden', desk !== 'ALL' && card.dataset.desk !== desk);
      }});
    }});

    // Drawer delegation
    const drawer = document.getElementById('drawer');
    function openStory(idx) {{
      const s = STORIES[idx];
      if (!s) return;
      const ur = document.body.classList.contains('urdu');
      document.getElementById('d-meta').textContent = `${{s.desk}} · ${{s.region}} · ${{s.date}} · ${{s.source_name}}`;
      const t = document.getElementById('d-title');
      const b = document.getElementById('d-body');
      t.dir = b.dir = ur ? 'rtl' : 'ltr';
      t.textContent = ur ? s.title_ur : s.title_en;
      b.textContent = s.body_en || (ur ? s.summary_ur : s.summary_en);
      document.getElementById('d-link').href = s.source_url || '#';
      drawer.classList.add('open');
    }}
    document.addEventListener('click', (e) => {{
      const trigger = e.target.closest('[data-open]');
      if (trigger) openStory(Number(trigger.dataset.open));
    }});
    document.getElementById('drawer-close').addEventListener('click', () => drawer.classList.remove('open'));
    drawer.addEventListener('click', (e) => {{ if (e.target === drawer) drawer.classList.remove('open'); }});

    // City weather widget via Open-Meteo (free, no key)
    const citySel = document.getElementById('city-select');
    async function loadWeather() {{
      const [lat, lon, name] = citySel.value.split(',');
      try {{
        const r = await fetch(`https://api.open-meteo.com/v1/forecast?latitude=${{lat}}&longitude=${{lon}}&current=temperature_2m,wind_speed_10m`);
        const d = await r.json();
        const cur = d.current || {{}};
        document.getElementById('weather-readout').textContent =
          `${{name}} ${{Math.round(cur.temperature_2m)}}°C · ${{Math.round(cur.wind_speed_10m)}} km/h`;
      }} catch (_) {{
        document.getElementById('weather-readout').textContent = `${{name}} N/A`;
      }}
    }}
    citySel.addEventListener('change', () => {{
      localStorage.setItem('indusvale_city', citySel.value);
      loadWeather();
    }});
    const savedCity = localStorage.getItem('indusvale_city');
    if (savedCity && [...citySel.options].some(o => o.value === savedCity)) citySel.value = savedCity;
    loadWeather();

    // Live FX refresh every 60s without wiping delta badges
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
          document.getElementById('fx-stamp').textContent =
            'Live FX: ' + new Date().toLocaleTimeString([], {{ hour:'2-digit', minute:'2-digit' }});
        }}
      }} catch (_) {{}}
    }}
    syncFX();
    setInterval(syncFX, 60000);
  </script>
</body>
</html>
"""
    (DIST_DIR / "index.html").write_text(page, encoding="utf-8")
    print(f"Built dist/index.html with {len(stories)} stories.")


if __name__ == "__main__":
    main()
