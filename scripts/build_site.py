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
                item = json.loads(p.read_text(encoding="utf-8"))
                item.setdefault("pinned", True)
                item.setdefault("desk", "MAGAZINE")
                stories.append(item)
            except Exception as exc:
                print(f"Skip manual {p.name}: {exc}")

    if AUTO_LATEST.exists():
        try:
            payload = json.loads(AUTO_LATEST.read_text(encoding="utf-8"))
            stories.extend(payload.get("stories", []))
        except Exception as exc:
            print(f"Skip auto latest.json: {exc}")
    return stories


def delta_badge(curr, prev, suffix=""):
    try:
        c = float(curr)
        p = float(prev)
        if p == 0:
            return ""
        diff = c - p
        pct = (diff / p) * 100
        if abs(pct) < 0.01:
            return '<span class="delta flat">0.00%</span>'
        cls = "up" if diff > 0 else "down"
        arrow = "▲" if diff > 0 else "▼"
        return f'<span class="delta {cls}">{arrow} {abs(pct):.2f}%{suffix}</span>'
    except Exception:
        return ""


def story_payload_json(stories):
    safe = []
    for i, s in enumerate(stories):
        safe.append({
            "idx": i,
            "desk": s.get("desk", "WIRE"),
            "region": s.get("region", "Pakistan & AJK"),
            "date": s.get("date", ""),
            "pinned": bool(s.get("pinned")),
            "title_en": s.get("title_en", ""),
            "title_ur": s.get("title_ur", s.get("title_en", "")),
            "summary_en": s.get("summary_en", ""),
            "summary_ur": s.get("summary_ur", s.get("summary_en", "")),
            "body_en": s.get("body_en", s.get("summary_en", "")),
            "source_name": s.get("source_name", "INDUSVALE"),
            "source_url": s.get("source_url", "#"),
        })
    return json.dumps(safe, ensure_ascii=False).replace("</", "<\\/")


def render_card(s, idx, hero=False):
    desk = html.escape(s.get("desk", "WIRE"))
    badge_cls = f"badge desk-{desk.lower()}"
    pin_html = '<span class="pin">EXCLUSIVE</span>' if s.get("pinned") else ""
    title_en = html.escape(s.get("title_en", ""))
    title_ur = html.escape(s.get("title_ur", title_en))
    sum_en = html.escape(s.get("summary_en", ""))
    sum_ur = html.escape(s.get("summary_ur", sum_en))
    region = html.escape(s.get("region", "Pakistan & AJK"))
    date = html.escape(s.get("date", ""))
    src = html.escape(s.get("source_name", "INDUSVALE"))
    cls = "story hero-story" if hero else "story"
    return f"""
    <article class="{cls}" data-desk="{desk}" data-idx="{idx}">
      <div class="meta">
        <span class="{badge_cls}">{desk}</span>
        {pin_html}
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

    hero_html = render_card(stories[0], 0, hero=True) if stories else ""
    rail_items = "".join(
        f'<li class="rail-item" data-open="{i}"><span class="rail-desk">{html.escape(s.get("desk","WIRE"))}</span><span class="en">{html.escape(s.get("title_en",""))}</span><span class="ur" dir="rtl">{html.escape(s.get("title_ur", s.get("title_en","")))}</span></li>'
        for i, s in enumerate(stories[1:6], start=1)
    )
    grid_html = "\n".join(render_card(s, i) for i, s in enumerate(stories[1:], start=1))

    ticker_marquee = " • ".join([
        f"USD/PKR {market.get('usd_pkr', '-')}",
        f"GBP/PKR {market.get('gbp_pkr', '-')}",
        f"AED/PKR {market.get('aed_pkr', '-')}",
        f"SAR/PKR {market.get('sar_pkr', '-')}",
        f"24K GOLD/TOLA PKR {market.get('gold_pkr_tola', '-')}",
        f"WTI ${market.get('wti_usd', '-')}",
        f"BRENT ${market.get('brent_usd', '-')}",
        f"KSE-100 {market.get('kse100', '-')}",
        f"PETROL PKR {market.get('petrol_pkr', '-')}",
    ])

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>INDUSVALE TERMINAL — Pakistan, Kashmir & Global Markets</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;700&family=Montserrat:wght@700;900&family=Noto+Nastaliq+Urdu:wght@400;700&display=swap" rel="stylesheet" />
  <style>
    :root {{
      --bg: #0B0D10;
      --panel: #12161C;
      --panel-2: #181D25;
      --line: #262E3A;
      --text: #F2F5F8;
      --muted: #93A0B2;
      --red: #C8102E;
      --green: #2E6F2B;
      --bull: #16A34A;
      --bear: #EF4444;
      --gold: #D4AF37;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: radial-gradient(1200px 600px at 80% -10%, rgba(200,16,46,.16), transparent 60%),
                  radial-gradient(900px 500px at 10% 0%, rgba(46,111,43,.14), transparent 55%),
                  var(--bg);
      color: var(--text);
      font-family: 'Inter', sans-serif;
    }}
    .mono {{ font-family: 'JetBrains Mono', monospace; font-variant-numeric: tabular-nums; }}

    /* Marquee Tape */
    .tape {{
      display: flex;
      align-items: center;
      background: #07090C;
      border-bottom: 1px solid var(--line);
      overflow: hidden;
      height: 36px;
    }}
    .tape-tag {{
      background: var(--red);
      color: #fff;
      font-weight: 800;
      font-size: 11px;
      letter-spacing: .08em;
      padding: 0 12px;
      height: 100%;
      display: flex;
      align-items: center;
      gap: 6px;
      flex-shrink: 0;
    }}
    .tape-track {{
      display: flex;
      white-space: nowrap;
      animation: marquee 34s linear infinite;
      font-size: 12px;
      color: #D8E0EA;
      padding-left: 24px;
    }}
    .tape:hover .tape-track {{ animation-play-state: paused; }}
    @keyframes marquee {{ from {{ transform: translateX(0); }} to {{ transform: translateX(-50%); }} }}

    /* Header */
    header {{
      position: sticky; top: 0; z-index: 30;
      backdrop-filter: blur(14px);
      background: rgba(11,13,16,.88);
      border-bottom: 1px solid var(--line);
    }}
    .head-inner {{
      max-width: 1360px; margin: 0 auto; padding: 14px 22px;
      display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap;
    }}
    .brand {{ display: flex; align-items: center; gap: 12px; text-decoration: none; color: inherit; }}
    .wm {{ font-family: 'Montserrat', sans-serif; font-size: 24px; font-weight: 900; letter-spacing: -.02em; }}
    .wm span {{ color: var(--red); }}
    .sub {{ font-size: 11px; color: var(--muted); letter-spacing: .08em; text-transform: uppercase; }}
    .actions {{ display: flex; align-items: center; gap: 10px; }}
    .pill {{
      background: var(--panel-2); color: var(--text); border: 1px solid var(--line);
      border-radius: 6px; padding: 8px 13px; font-size: 12px; font-weight: 700; cursor: pointer;
    }}
    .pill.primary {{ background: var(--red); border-color: var(--red); }}

    /* KPI Strip */
    .kpi-wrap {{ max-width: 1360px; margin: 16px auto 0; padding: 0 22px; }}
    .kpi-grid {{
      display: grid; grid-template-columns: repeat(auto-fit, minmax(145px, 1fr)); gap: 10px;
    }}
    .kpi {{
      background: var(--panel); border: 1px solid var(--line); border-radius: 8px; padding: 11px 13px;
    }}
    .kpi-lbl {{ font-size: 10.5px; color: var(--muted); text-transform: uppercase; letter-spacing: .06em; }}
    .kpi-val {{ font-size: 15px; font-weight: 700; margin-top: 4px; }}
    .delta {{ font-size: 10.5px; margin-left: 6px; }}
    .delta.up {{ color: var(--bull); }}
    .delta.down {{ color: var(--bear); }}
    .delta.flat {{ color: var(--muted); }}

    /* Desk Filter Bar */
    .filter-bar {{
      max-width: 1360px; margin: 18px auto 0; padding: 0 22px;
      display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap;
    }}
    .tabs {{ display: flex; gap: 8px; flex-wrap: wrap; }}
    .tab {{
      background: transparent; color: var(--muted); border: 1px solid var(--line);
      padding: 7px 14px; border-radius: 999px; font-size: 12px; font-weight: 700; cursor: pointer;
    }}
    .tab.active {{ background: var(--text); color: var(--bg); border-color: var(--text); }}
    .stamp {{ font-size: 11.5px; color: var(--muted); }}

    /* Bento Grid */
    main {{ max-width: 1360px; margin: 16px auto 56px; padding: 0 22px; }}
    .bento {{ display: grid; grid-template-columns: 1.85fr 1fr; gap: 18px; margin-bottom: 20px; }}
    @media (max-width: 980px) {{ .bento {{ grid-template-columns: 1fr; }} }}

    .rail {{
      background: var(--panel); border: 1px solid var(--line); border-radius: 10px; padding: 16px;
    }}
    .rail-title {{
      font-size: 12px; font-weight: 800; letter-spacing: .08em; text-transform: uppercase;
      color: var(--gold); border-bottom: 1px solid var(--line); padding-bottom: 10px; margin: 0 0 10px;
    }}
    .rail-list {{ list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 10px; }}
    .rail-item {{
      padding: 10px; border-radius: 7px; background: var(--panel-2); border: 1px solid transparent; cursor: pointer;
      font-size: 13.5px; line-height: 1.4;
    }}
    .rail-item:hover {{ border-color: var(--red); }}
    .rail-desk {{
      display: inline-block; font-size: 10px; font-weight: 800; color: var(--gold);
      margin-right: 7px; letter-spacing: .06em;
    }}

    .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(310px, 1fr)); gap: 16px; }}
    .story {{
      background: var(--panel); border: 1px solid var(--line); border-radius: 10px; padding: 20px;
      display: flex; flex-direction: column; gap: 11px; transition: border-color .15s, transform .15s;
    }}
    .story:hover {{ border-color: #3D4A5D; transform: translateY(-2px); }}
    .hero-story {{
      background: linear-gradient(145deg, #171C24 0%, #101318 100%);
      border-left: 4px solid var(--red); padding: 28px;
    }}
    .hero-story h2 {{ font-size: clamp(24px, 3vw, 34px); line-height: 1.2; }}
    .meta {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 11.5px; color: var(--muted); }}
    .badge {{ padding: 3px 8px; border-radius: 4px; font-size: 10px; font-weight: 800; color: #fff; background: var(--red); }}
    .badge.desk-markets {{ background: var(--green); }}
    .badge.desk-social {{ background: #1D4ED8; }}
    .badge.desk-magazine {{ background: #9A5B13; }}
    .pin {{ background: var(--gold); color: #0B0D10; padding: 3px 7px; border-radius: 4px; font-size: 10px; font-weight: 800; }}
    h2 {{ margin: 0; font-size: 18px; line-height: 1.35; }}
    p {{ margin: 0; color: #C5D0DE; font-size: 14px; line-height: 1.6; }}
    .ur {{ font-family: 'Noto Nastaliq Urdu', serif; line-height: 2.15; display: none; }}
    body.urdu .en {{ display: none; }}
    body.urdu .ur {{ display: block; }}
    .foot {{ margin-top: auto; padding-top: 8px; display: flex; justify-content: space-between; align-items: center; gap: 10px; }}
    .src-label {{ font-size: 11.5px; color: var(--muted); }}
    .read-btn {{
      background: transparent; color: #FF6B81; border: 1px solid rgba(200,16,46,.45);
      padding: 6px 11px; border-radius: 6px; font-size: 12px; font-weight: 700; cursor: pointer;
    }}
    .read-btn:hover {{ background: var(--red); color: #fff; }}
    .hidden {{ display: none !important; }}

    /* Slide-over Reader Drawer */
    .drawer-backdrop {{
      position: fixed; inset: 0; background: rgba(0,0,0,.68); z-index: 50; display: none; justify-content: flex-end;
    }}
    .drawer-backdrop.open {{ display: flex; }}
    .drawer {{
      width: min(640px, 100vw); height: 100%; background: var(--panel); border-left: 1px solid var(--line);
      padding: 28px; overflow-y: auto; display: flex; flex-direction: column; gap: 14px;
    }}
    .drawer-close {{ align-self: flex-end; }}
    .ext-link {{
      display: inline-block; margin-top: 10px; background: var(--red); color: #fff;
      text-decoration: none; padding: 10px 16px; border-radius: 6px; font-weight: 700; font-size: 13px; width: fit-content;
    }}
  </style>
</head>
<body>
  <div class="tape">
    <div class="tape-tag"><span class="mono">● LIVE</span> WIRE</div>
    <div class="tape-track mono">{html.escape(ticker_marquee)} &nbsp;&nbsp;&nbsp; • &nbsp;&nbsp;&nbsp; {html.escape(ticker_marquee)}</div>
  </div>

  <header>
    <div class="head-inner">
      <a class="brand" href="#">
        <svg width="40" height="40" viewBox="0 0 64 64" fill="none">
          <rect width="64" height="64" rx="12" fill="#12161C" stroke="#D4AF37" stroke-width="2"/>
          <path d="M10 44L25 22L35 35L43 26L54 44H10Z" fill="#E6ECF2"/>
          <path d="M10 49C18 44 26 53 34 48C42 43 48 51 54 47V54H10V49Z" fill="#C8102E"/>
          <circle cx="48" cy="17" r="5" fill="#2E6F2B"/>
        </svg>
        <div>
          <div class="wm">INDUS<span>VALE</span></div>
          <div class="sub">Terminal &amp; Bilingual Broadsheet · PK · AJK · Global</div>
        </div>
      </a>
      <div class="actions">
        <button class="pill primary" type="button" onclick="document.body.classList.toggle('urdu')">EN / اردو</button>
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
      <div class="kpi"><div class="kpi-lbl">Brent Crude</div><div class="kpi-val">${html.escape(str(market.get('brent_usd','-')))} {delta_badge(market.get('brent_usd'), prev.get('brent_usd'))}</div></div>
      <div class="kpi"><div class="kpi-lbl">KSE-100</div><div class="kpi-val">{html.escape(str(market.get('kse100','-')))} {delta_badge(market.get('kse100'), prev.get('kse100'))}</div></div>
    </div>
  </section>

  <div class="filter-bar">
    <div class="tabs">
      <button class="tab active" data-desk="ALL">ALL DESKS</button>
      <button class="tab" data-desk="WIRE">WIRE</button>
      <button class="tab" data-desk="MARKETS">MARKETS</button>
      <button class="tab" data-desk="SOCIAL">SOCIAL RADAR</button>
      <button class="tab" data-desk="MAGAZINE">MAGAZINE</button>
    </div>
    <div class="stamp mono" id="fx-stamp">Edition: {html.escape(str(market.get('updated_at','')))}</div>
  </div>

  <main>
    <div class="bento">
      <section>{hero_html}</section>
      <aside class="rail">
        <h3 class="rail-title">Developing &amp; Social Radar</h3>
        <ul class="rail-list">{rail_items}</ul>
      </aside>
    </div>
    <section class="grid" id="grid">{grid_html}</section>
  </main>

  <div class="drawer-backdrop" id="drawer">
    <div class="drawer">
      <button class="pill drawer-close" type="button" id="close-drawer">Close ✕</button>
      <div class="meta" id="d-meta"></div>
      <h2 id="d-title"></h2>
      <p id="d-body"></p>
      <a class="ext-link" id="d-link" href="#" target="_blank" rel="noopener">Open Original Source →</a>
    </div>
  </div>

  <script>
    const STORIES = {story_payload_json(stories)};

    // Desk filtering
    document.querySelectorAll('.tab').forEach(btn => {{
      btn.addEventListener('click', () => {{
        document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
        btn.classList.add('active');
        const desk = btn.dataset.desk;
        document.querySelectorAll('article.story').forEach(card => {{
          card.classList.toggle('hidden', desk !== 'ALL' && card.dataset.desk !== desk);
        }});
      }});
    }});

    // Reader drawer
    const drawer = document.getElementById('drawer');
    function openStory(idx) {{
      const s = STORIES[idx];
      if (!s) return;
      const isUr = document.body.classList.contains('urdu');
      document.getElementById('d-meta').textContent = `${{s.desk}} · ${{s.region}} · ${{s.date}} · ${{s.source_name}}`;
      const titleEl = document.getElementById('d-title');
      const bodyEl = document.getElementById('d-body');
      titleEl.dir = isUr ? 'rtl' : 'ltr';
      bodyEl.dir = isUr ? 'rtl' : 'ltr';
      titleEl.textContent = isUr ? s.title_ur : s.title_en;
      bodyEl.textContent = s.body_en || (isUr ? s.summary_ur : s.summary_en);
      document.getElementById('d-link').href = s.source_url || '#';
      drawer.classList.add('open');
    }}
    document.querySelectorAll('[data-open]').forEach(el => {{
      el.addEventListener('click', () => openStory(Number(el.dataset.open)));
    }});
    document.getElementById('close-drawer').addEventListener('click', () => drawer.classList.remove('open'));
    drawer.addEventListener('click', e => {{ if (e.target === drawer) drawer.classList.remove('open'); }});

    // Live FX refresh every 60s (preserves delta badges from snapshot)
    async function syncFX() {{
      try {{
        const res = await fetch('https://open.er-api.com/v6/latest/USD', {{ cache: 'no-store' }});
        const data = await res.json();
        if (data.result === 'success' && data.rates && data.rates.PKR) {{
          const pkr = data.rates.PKR;
          const setVal = (id, v) => {{
            const el = document.getElementById(id);
            if (!el) return;
            const badge = el.querySelector('.delta');
            el.textContent = 'Rs ' + v.toFixed(2) + ' ';
            if (badge) el.appendChild(badge);
          }};
          setVal('k-usd', pkr);
          if (data.rates.GBP) setVal('k-gbp', pkr / data.rates.GBP);
          if (data.rates.AED) setVal('k-aed', pkr / data.rates.AED);
          if (data.rates.SAR) setVal('k-sar', pkr / data.rates.SAR);
          document.getElementById('fx-stamp').textContent =
            'Live FX tick: ' + new Date().toLocaleTimeString([], {{ hour: '2-digit', minute: '2-digit', second: '2-digit' }});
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
    print(f"Built terminal dist/index.html ({len(stories)} stories).")


if __name__ == "__main__":
    main()
