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


def render_card(s):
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
    return f"""
    <article class="card">
      <div class="meta">
        <span class="badge" style="background:{badge_color}">{desk}</span>
        {pinned}
        <span>{region} · {date}</span>
      </div>
      <h2 class="lang-en">{title_en}</h2>
      <h2 class="lang-ur" dir="rtl">{title_ur}</h2>
      <p class="lang-en">{sum_en}</p>
      <p class="lang-ur" dir="rtl">{sum_ur}</p>
      <a class="src" href="{src_url}" target="_blank" rel="noopener">{src_name} →</a>
    </article>
    """


def main():
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    market = json.loads(MARKET_FILE.read_text(encoding="utf-8")) if MARKET_FILE.exists() else {}
    stories = load_stories()
    cards_html = "\n".join(render_card(s) for s in stories) or "<p>Edition initializing…</p>"

    ticker = (
        f"USD/PKR Rs {market.get('usd_pkr', '-')}  •  "
        f"GBP/PKR Rs {market.get('gbp_pkr', '-')}  •  "
        f"AED/PKR Rs {market.get('aed_pkr', '-')}  •  "
        f"SAR/PKR Rs {market.get('sar_pkr', '-')}  •  "
        f"KSE-100 {market.get('kse100', '-')}  •  "
        f"24K Gold Rs {market.get('gold_pkr_tola', '-')}  •  "
        f"Petrol Rs {market.get('petrol_pkr', '-')}"
    )

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>INDUSVALE — Pakistan, Kashmir & Markets</title>
  <meta name="description" content="Bilingual digital broadsheet covering Pakistan, Azad Jammu & Kashmir, markets, and global diaspora affairs." />
  <meta property="og:title" content="INDUSVALE — Live Digital Edition" />
  <meta property="og:description" content="Updated every 3 hours across Pakistan, Kashmir, Business, and Global Diaspora desks." />
  <meta property="og:type" content="website" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600&family=Montserrat:wght@500;800&family=Noto+Nastaliq+Urdu:wght@400;700&display=swap" rel="stylesheet" />
  <style>
    :root {{
      --red: #C8102E; --ink: #111317; --green: #2E6F2B;
      --paper: #F7F7F8; --mist: #DCE0E5; --slate: #5B6270;
    }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; background: var(--paper); color: var(--ink); font-family: 'Inter', sans-serif; line-height: 1.65; }}
    .ticker {{ background: var(--ink); color: #fff; font-size: 13px; padding: 8px 16px; font-variant-numeric: tabular-nums; display: flex; justify-content: space-between; gap: 16px; flex-wrap: wrap; }}
    .live-pill {{ background: var(--red); padding: 2px 8px; border-radius: 3px; font-weight: 700; font-size: 11px; letter-spacing: .04em; }}
    header {{ background: #fff; border-bottom: 1px solid var(--mist); padding: 18px 24px; display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 12px; }}
    .wordmark {{ font-family: 'Montserrat', sans-serif; font-size: 26px; letter-spacing: -0.02em; }}
    .wordmark .indus {{ font-weight: 800; color: var(--ink); }}
    .wordmark .vale {{ font-weight: 500; color: var(--red); }}
    .controls button {{ border: 1px solid var(--mist); background: #fff; color: var(--ink); padding: 6px 12px; cursor: pointer; font-weight: 600; border-radius: 4px; }}
    main {{ max-width: 1180px; margin: 28px auto; padding: 0 20px; display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 20px; }}
    .card {{ background: #fff; border: 1px solid var(--mist); padding: 20px; display: flex; flex-direction: column; gap: 10px; }}
    .meta {{ display: flex; align-items: center; gap: 8px; font-size: 12px; color: var(--slate); flex-wrap: wrap; }}
    .badge {{ color: #fff; font-size: 10px; font-weight: 700; padding: 2px 7px; letter-spacing: .05em; }}
    .pin {{ background: var(--ink); color: #fff; font-size: 10px; font-weight: 700; padding: 2px 7px; }}
    h2 {{ margin: 0; font-size: 19px; line-height: 1.35; }}
    .lang-ur {{ font-family: 'Noto Nastaliq Urdu', serif; line-height: 2.1; display: none; }}
    body.urdu .lang-en {{ display: none; }}
    body.urdu .lang-ur {{ display: block; }}
    .src {{ margin-top: auto; color: var(--red); text-decoration: none; font-size: 13px; font-weight: 600; }}
    footer {{ text-align: center; padding: 28px 16px; color: var(--slate); font-size: 13px; border-top: 1px solid var(--mist); margin-top: 40px; }}
  </style>
</head>
<body>
  <div class="ticker">
    <span><span class="live-pill">LIVE</span> &nbsp;{html.escape(ticker)}</span>
    <span>Updated: {html.escape(market.get('updated_at', ''))}</span>
  </div>
  <header>
    <div class="wordmark"><span class="indus">INDUS</span><span class="vale">VALE</span></div>
    <div class="controls">
      <button onclick="document.body.classList.toggle('urdu')">EN / اردو</button>
    </div>
  </header>
  <main>
    {cards_html}
  </main>
  <footer>
    INDUSVALE — Digital Broadcast & Bilingual Edition · FX rates via open.er-api.com · <a href="https://indusvale.gt.tc" style="color:inherit;">About</a>
  </footer>
</body>
</html>
"""
    (DIST_DIR / "index.html").write_text(page, encoding="utf-8")
    print(f"Built dist/index.html with {len(stories)} stories.")


if __name__ == "__main__":
    main()
