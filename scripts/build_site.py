import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANUAL_DIR = ROOT / "content" / "manual"
AUTO_LATEST = ROOT / "content" / "auto" / "latest.json"
MARKET_FILE = ROOT / "data" / "market.json"
DIST_DIR = ROOT / "dist"


def load_stories():
    stories = []
    if MANUAL_DIR.exists():
        for p in sorted(MANUAL_DIR.glob("*.json"), reverse=True):
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                data.setdefault("pinned", True)
                stories.append(data)
            except Exception as exc:
                print(f"Skipping manual file {p.name}: {exc}")

    if AUTO_LATEST.exists():
        try:
            payload = json.loads(AUTO_LATEST.read_text(encoding="utf-8"))
            stories.extend(payload.get("stories", []))
        except Exception as exc:
            print(f"Skipping auto latest.json: {exc}")
    return stories


def render_card(s, is_hero=False):
    desk = html.escape(s.get("desk", "WIRE"))
    badge_color = "#2E6F2B" if desk == "MARKETS" else ("#B46A21" if desk == "MAGAZINE" else "#C8102E")
    pinned = '<span class="pin">EXCLUSIVE</span>' if s.get("pinned") else ""
    title_en = html.escape(s.get("title_en", ""))
    title_ur = html.escape(s.get("title_ur", title_en))
    sum_en = html.escape(s.get("summary_en", ""))
    sum_ur = html.escape(s.get("summary_ur", sum_en))
    region = html.escape(s.get("region", "Pakistan & Kashmir"))
    date = html.escape(s.get("date", ""))
    src_name = html.escape(s.get("source_name", "INDUSVALE"))
    src_url = html.escape(s.get("source_url", "#"))
    card_class = "card hero-card" if is_hero else "card"
    return f"""
    <article class="{card_class}" data-desk="{desk}">
      <div class="meta">
        <span class="badge" style="background:{badge_color}">{desk}</span>
        {pinned}
        <span class="meta-text">{region} · {date}</span>
      </div>
      <h2 class="lang-en">{title_en}</h2>
      <h2 class="lang-ur" dir="rtl">{title_ur}</h2>
      <p class="lang-en">{sum_en}</p>
      <p class="lang-ur" dir="rtl">{sum_ur}</p>
      <div class="card-foot">
        <a class="src" href="{src_url}" target="_blank" rel="noopener">{src_name} <span>→</span></a>
      </div>
    </article>
    """


def main():
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    market = json.loads(MARKET_FILE.read_text(encoding="utf-8")) if MARKET_FILE.exists() else {}
    stories = load_stories()

    hero_html = render_card(stories[0], is_hero=True) if stories else ""
    grid_html = "\n".join(render_card(s) for s in stories[1:]) if len(stories) > 1 else ""
    if not stories:
        hero_html = '<article class="card hero-card"><h2>Edition initializing…</h2></article>'

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>INDUSVALE — Pakistan, Kashmir & Markets</title>
  <meta name="description" content="Bilingual digital broadsheet covering Pakistan, Azad Jammu & Kashmir, live FX/market rates, and global diaspora affairs." />
  <meta property="og:title" content="INDUSVALE — Live Digital Edition" />
  <meta property="og:description" content="Updated every 3 hours with live real-time currency rates across Pakistan, Kashmir, and Markets." />
  <meta property="og:type" content="website" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Montserrat:wght@600;800;900&family=Noto+Nastaliq+Urdu:wght@400;700&display=swap" rel="stylesheet" />
  <style>
    :root {{
      --red: #C8102E;
      --ink: #111317;
      --ink-soft: #1C2026;
      --green: #2E6F2B;
      --amber: #B46A21;
      --paper: #F4F5F7;
      --card: #FFFFFF;
      --mist: #E1E4E8;
      --slate: #5B6270;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: var(--paper);
      color: var(--ink);
      font-family: 'Inter', sans-serif;
      line-height: 1.6;
      -webkit-font-smoothing: antialiased;
    }}

    /* Top Live Ticker */
    .ticker-bar {{
      background: var(--ink);
      color: #fff;
      font-size: 12.5px;
      padding: 9px 20px;
      font-variant-numeric: tabular-nums;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      flex-wrap: wrap;
      border-bottom: 2px solid var(--red);
    }}
    .ticker-items {{
      display: flex;
      align-items: center;
      gap: 16px;
      flex-wrap: wrap;
    }}
    .live-pill {{
      background: var(--red);
      padding: 2px 8px;
      border-radius: 3px;
      font-weight: 700;
      font-size: 10.5px;
      letter-spacing: .06em;
      display: inline-flex;
      align-items: center;
      gap: 5px;
    }}
    .live-dot {{
      width: 6px;
      height: 6px;
      background: #fff;
      border-radius: 50%;
      animation: pulse 1.6s infinite;
    }}
    @keyframes pulse {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: .35; }}
    }}
    .rate-val {{ font-weight: 700; color: #fff; }}
    .rate-lbl {{ color: #9AA3B2; margin-right: 4px; }}
    .updated-at {{ color: #9AA3B2; font-size: 11.5px; }}

    /* Masthead */
    header {{
      background: var(--ink-soft);
      color: #fff;
      padding: 22px 24px;
      border-bottom: 1px solid #2A303A;
    }}
    .masthead {{
      max-width: 1220px;
      margin: 0 auto;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 20px;
      flex-wrap: wrap;
    }}
    .brand {{
      display: flex;
      align-items: center;
      gap: 14px;
      text-decoration: none;
      color: inherit;
    }}
    .wordmark {{
      font-family: 'Montserrat', sans-serif;
      font-size: 30px;
      letter-spacing: -0.025em;
      line-height: 1;
    }}
    .wordmark .indus {{ font-weight: 900; color: #fff; }}
    .wordmark .vale {{ font-weight: 600; color: var(--red); }}
    .tagline {{
      font-size: 11.5px;
      letter-spacing: .08em;
      text-transform: uppercase;
      color: #9AA3B2;
      margin-top: 4px;
    }}
    .controls {{
      display: flex;
      align-items: center;
      gap: 10px;
    }}
    .lang-btn {{
      background: var(--red);
      color: #fff;
      border: none;
      padding: 8px 16px;
      border-radius: 4px;
      font-weight: 700;
      font-size: 13px;
      cursor: pointer;
      transition: opacity .15s;
    }}
    .lang-btn:hover {{ opacity: .88; }}

    /* Desk Navigation */
    nav.desks {{
      background: #fff;
      border-bottom: 1px solid var(--mist);
      padding: 0 24px;
      position: sticky;
      top: 0;
      z-index: 20;
    }}
    .desk-inner {{
      max-width: 1220px;
      margin: 0 auto;
      display: flex;
      gap: 6px;
      overflow-x: auto;
    }}
    .desk-btn {{
      background: transparent;
      border: none;
      border-bottom: 3px solid transparent;
      padding: 13px 16px;
      font-size: 12.5px;
      font-weight: 700;
      letter-spacing: .05em;
      color: var(--slate);
      cursor: pointer;
      white-space: nowrap;
    }}
    .desk-btn.active {{
      color: var(--ink);
      border-bottom-color: var(--red);
    }}

    /* Layout */
    main {{
      max-width: 1220px;
      margin: 26px auto 50px;
      padding: 0 20px;
    }}
    .hero-wrap {{ margin-bottom: 24px; }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(330px, 1fr));
      gap: 20px;
    }}

    /* Cards */
    .card {{
      background: var(--card);
      border: 1px solid var(--mist);
      border-radius: 6px;
      padding: 22px;
      display: flex;
      flex-direction: column;
      gap: 12px;
      transition: transform .15s ease, box-shadow .15s ease;
    }}
    .card:hover {{
      transform: translateY(-2px);
      box-shadow: 0 10px 24px rgba(17, 19, 23, .06);
    }}
    .hero-card {{
      background: linear-gradient(135deg, #111317 0%, #1F252E 100%);
      color: #fff;
      border: none;
      border-left: 5px solid var(--red);
      padding: 34px 32px;
    }}
    .hero-card h2 {{ font-size: clamp(22px, 3vw, 32px); margin: 0; line-height: 1.25; }}
    .hero-card p {{ color: #D3D8E0; font-size: 16px; max-width: 780px; margin: 0; }}
    .hero-card .meta-text {{ color: #9AA3B2; }}
    .hero-card .src {{ color: #FF5C72; }}

    .meta {{
      display: flex;
      align-items: center;
      gap: 8px;
      font-size: 11.5px;
      color: var(--slate);
      flex-wrap: wrap;
    }}
    .badge {{
      color: #fff;
      font-size: 10px;
      font-weight: 800;
      padding: 3px 8px;
      border-radius: 2px;
      letter-spacing: .06em;
    }}
    .pin {{
      background: var(--ink);
      color: #fff;
      font-size: 10px;
      font-weight: 800;
      padding: 3px 8px;
      border-radius: 2px;
      letter-spacing: .06em;
    }}
    .hero-card .pin {{ background: var(--green); }}
    h2 {{ margin: 0; font-size: 19px; line-height: 1.35; }}
    p {{ margin: 0; color: #363C47; font-size: 14.5px; }}
    .lang-ur {{ font-family: 'Noto Nastaliq Urdu', serif; line-height: 2.15; display: none; }}
    body.urdu .lang-en {{ display: none; }}
    body.urdu .lang-ur {{ display: block; }}

    .card-foot {{ margin-top: auto; padding-top: 8px; }}
    .src {{
      color: var(--red);
      text-decoration: none;
      font-size: 13px;
      font-weight: 700;
    }}
    .src:hover {{ text-decoration: underline; }}

    /* Footer */
    footer {{
      background: var(--ink);
      color: #9AA3B2;
      text-align: center;
      padding: 28px 16px;
      font-size: 13px;
      border-top: 3px solid var(--green);
    }}
    footer a {{ color: #fff; text-decoration: none; font-weight: 600; }}
    footer a:hover {{ text-decoration: underline; }}
    .hidden {{ display: none !important; }}
  </style>
</head>
<body>
  <div class="ticker-bar">
    <div class="ticker-items">
      <span class="live-pill"><span class="live-dot"></span>LIVE</span>
      <span><span class="rate-lbl">USD/PKR</span><span class="rate-val" id="fx-usd">Rs {html.escape(str(market.get('usd_pkr', '-')))}</span></span>
      <span><span class="rate-lbl">GBP/PKR</span><span class="rate-val" id="fx-gbp">Rs {html.escape(str(market.get('gbp_pkr', '-')))}</span></span>
      <span><span class="rate-lbl">AED/PKR</span><span class="rate-val" id="fx-aed">Rs {html.escape(str(market.get('aed_pkr', '-')))}</span></span>
      <span><span class="rate-lbl">SAR/PKR</span><span class="rate-val" id="fx-sar">Rs {html.escape(str(market.get('sar_pkr', '-')))}</span></span>
      <span><span class="rate-lbl">KSE-100</span><span class="rate-val">{html.escape(str(market.get('kse100', '-')))}</span></span>
      <span><span class="rate-lbl">24K Gold</span><span class="rate-val">Rs {html.escape(str(market.get('gold_pkr_tola', '-')))}</span></span>
      <span><span class="rate-lbl">Petrol</span><span class="rate-val">Rs {html.escape(str(market.get('petrol_pkr', '-')))}</span></span>
    </div>
    <div class="updated-at" id="fx-status">Updated: {html.escape(market.get('updated_at', ''))}</div>
  </div>

  <header>
    <div class="masthead">
      <a class="brand" href="#">
        <svg width="44" height="44" viewBox="0 0 64 64" fill="none" aria-hidden="true">
          <rect width="64" height="64" rx="10" fill="#111317" stroke="#2E6F2B" stroke-width="2"/>
          <path d="M10 44L25 22L35 35L43 26L54 44H10Z" fill="#DCE0E5"/>
          <path d="M10 49C18 44 26 53 34 48C42 43 48 51 54 47V54H10V49Z" fill="#C8102E"/>
          <circle cx="48" cy="17" r="5" fill="#2E6F2B"/>
        </svg>
        <div>
          <div class="wordmark"><span class="indus">INDUS</span><span class="vale">VALE</span></div>
          <div class="tagline">Pakistan · Azad Jammu &amp; Kashmir · Markets · Diaspora</div>
        </div>
      </a>
      <div class="controls">
        <button class="lang-btn" onclick="document.body.classList.toggle('urdu')">EN / اردو</button>
      </div>
    </div>
  </header>

  <nav class="desks" aria-label="Editorial Desks">
    <div class="desk-inner">
      <button class="desk-btn active" data-filter="ALL">ALL</button>
      <button class="desk-btn" data-filter="WIRE">WIRE</button>
      <button class="desk-btn" data-filter="MARKETS">MARKETS</button>
      <button class="desk-btn" data-filter="MAGAZINE">MAGAZINE</button>
    </div>
  </nav>

  <main>
    <section class="hero-wrap">{hero_html}</section>
    <section class="grid" id="story-grid">{grid_html}</section>
  </main>

  <footer>
    <strong>INDUSVALE</strong> — Digital Broadcast &amp; Bilingual Edition · Live FX via open.er-api.com ·
    <a href="https://indusvale.gt.tc" target="_blank" rel="noopener">About INDUSVALE</a>
  </footer>

  <script>
    // Desk filter tabs
    document.querySelectorAll('.desk-btn').forEach(btn => {{
      btn.addEventListener('click', () => {{
        document.querySelectorAll('.desk-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        const filter = btn.dataset.filter;
        document.querySelectorAll('article.card').forEach(card => {{
          if (filter === 'ALL' || card.dataset.desk === filter) {{
            card.classList.remove('hidden');
          }} else {{
            card.classList.add('hidden');
          }}
        }});
      }});
    }});

    // Real-time FX rate updater (every 60s)
    async function refreshLiveFX() {{
      try {{
        const res = await fetch('https://open.er-api.com/v6/latest/USD', {{ cache: 'no-store' }});
        const data = await res.json();
        if (data.result === 'success' && data.rates && data.rates.PKR) {{
          const pkr = data.rates.PKR;
          const set = (id, val) => {{
            const el = document.getElementById(id);
            if (el) el.textContent = 'Rs ' + val.toFixed(2);
          }};
          set('fx-usd', pkr);
          if (data.rates.GBP) set('fx-gbp', pkr / data.rates.GBP);
          if (data.rates.AED) set('fx-aed', pkr / data.rates.AED);
          if (data.rates.SAR) set('fx-sar', pkr / data.rates.SAR);
          const now = new Date();
          document.getElementById('fx-status').textContent =
            'Live FX: ' + now.toLocaleTimeString([], {{ hour: '2-digit', minute: '2-digit' }});
        }}
      }} catch (_) {{}}
    }}
    refreshLiveFX();
    setInterval(refreshLiveFX, 60000);
  </script>
</body>
</html>
"""
    (DIST_DIR / "index.html").write_text(page, encoding="utf-8")
    print(f"Built dist/index.html with {len(stories)} stories.")


if __name__ == "__main__":
    main()
