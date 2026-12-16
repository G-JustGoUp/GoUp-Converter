"""Writes one presentation page per app: public/<slug>/index.html, from APPS below.

    python3 web/make_pages.py

To add an app: add an entry to APPS (and its card on public/index.html, with <a href="/<slug>/">),
run this, commit. The pages are plain HTML, so a small text fix can also be made in them directly
(it is overwritten the next time this runs, unless it is made here too).
"""
import html
from pathlib import Path

PUBLIC = Path(__file__).resolve().parent / "public"
STORE = "https://apps.garmin.com/apps/4454087d-31ac-4e06-a0f4-7c2521fb9a45"

APPS = [
    {"slug": "justdashboards", "name": "JustDashboards", "sport": "Mac & Windows", "colour": "#7048e8",
     "icon": "/justdashboards-icon.svg",
     "tagline": "The free companion for your JustDoStuff apps: every session becomes an activity with its "
                "routes on your watch app, and your progress shows in dashboards.",
     "cta": "download",
     "features": [
         ("Activities with routes", "Imports your sessions from the watch by USB and adds each one to your watch app "
          "as an activity, with every boulder as its own lap."),
         ("Dashboards", "Send rate, your level, trends, the grade pyramid, climbing days, time on the wall, heart "
          "rate, records and projects. Drag the time slider to look at any stretch, and every sport gets its own tab."),
         ("Flashed, Sent, Tried", "Every boulder in one of three colours: green for a first-try send, orange for a "
          "send after falls, grey for not yet."),
         ("Correct a session", "Change a grade, mark a try Sent or Tried, merge or split boulders. The activity is "
          "rebuilt to match."),
         ("Sync2Stuff (optional)", "Backs up every session to JustDoStuff.eu. Off until you turn it on, with its own "
          "switch for heart rate, Body Battery, stress, location, weather and skin temperature: switch one off and "
          "it's deleted online at once."),
         ("Your dashboards on the web", "With Sync2Stuff on, open the same dashboards in any browser with one click "
          "from the app. No account, no password."),
         ("Recovery code", "New computer, or reinstalled? Type your recovery code, and your backup and every session "
          "come back."),
         ("Export", "Every try as CSV or JSON, for your own spreadsheets."),
         ("Help make it better (optional)", "Share anonymised sessions to improve landing detection. You see exactly "
          "what is sent first."),
     ]},
    {"slug": "justgoup", "name": "JustGoUp", "sport": "Bouldering", "colour": "#e8590c",
     "icon": "/justgoup-icon.svg",
     "tagline": "Every attempt, grade and send with one button. The climb clock auto-stops when you fall or jump off, "
                "your gym is recognised, and each session ends with a summary of how it went.",
     "cta": "store",
     "features": [
         ("One button", "Start a try, and the watch does the rest: climb time, landing and result."),
         ("Auto-stop", "The climb clock stops when you fall or jump off, from the watch's motion and air pressure."),
         ("Your gym", "Recognised from your location, with its grades: Font, V scale or its own circuit colours."),
         ("Flashed, Sent, Tried", "Each boulder's outcome, counted per grade."),
         ("Projects", "Mark a boulder as a project and follow its tries across sessions."),
         ("Summary", "Each session ends with how it went: boulders, sends, hardest grade, time on the wall."),
     ]},
    {"slug": "justgohigher", "name": "JustGoHigher", "sport": "Climbing", "colour": "#2f9e44",
     "tagline": "Similar to JustGoUp on how it's tracking and its features, but ropes are involved.",
     "cta": "soon",
     "features": [
         ("Routes, not boulders", "Each route with its grade and outcome, lead or top rope."),
         ("The same simple wrist", "One button for each route; the details come afterwards in JustDashboards."),
     ]},
    {"slug": "justgofurther", "name": "JustGoFurther", "sport": "Running", "colour": "#1c7ed6",
     "tagline": "Running, built the same way: simplicity on the wrist, detailed afterwards.",
     "cta": "soon",
     "features": [
         ("Simple on the wrist", "Only what you need while running."),
         ("Detailed afterwards", "Your runs in JustDashboards, next to your climbing."),
     ]},
]

DOWNLOAD = """<div class="dl">
      <a id="dl-main" class="button" href="https://github.com/G-JustGoUp/GoUp-Converter/releases/latest">Download JustDashboards</a>
      <span id="dl-version" class="muted"></span>
    </div>
    <p id="dl-others" class="others"><span class="muted">Other downloads:</span>
      <a data-asset="mac-arm64" href="https://github.com/G-JustGoUp/GoUp-Converter/releases/latest/download/JustDashboards-mac-arm64.zip">Mac with Apple silicon</a> ·
      <a data-asset="mac-intel" href="https://github.com/G-JustGoUp/GoUp-Converter/releases/latest/download/JustDashboards-mac-intel.zip">Mac with Intel</a> ·
      <a data-asset="windows" href="https://github.com/G-JustGoUp/GoUp-Converter/releases/latest/download/JustDashboards-windows.zip">Windows</a>
    </p>"""

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{name} · JustDoStuff</title>
<link rel="icon" href="/favicon-32.png" sizes="32x32" type="image/png">
<link rel="icon" href="/logo.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<meta name="description" content="{name}: {tagline}">
<!-- Made by web/make_pages.py from its APPS list. -->
<style>
  :root {{ color-scheme: light dark; --fg: #1d1d1f; --muted: #6e6e73; --bg: #fafafa; --card: #fff; --line: #e5e5ea; --c: {colour}; }}
  @media (prefers-color-scheme: dark) {{ :root {{ --fg: #f5f5f7; --muted: #a1a1a6; --bg: #0d0d0f; --card: #1a1a1d; --line: #2c2c2e; }} }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font: 17px/1.55 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; color: var(--fg); background: var(--bg); }}
  main {{ max-width: 960px; margin: 0 auto; padding: 40px 24px 48px; }}
  a {{ color: inherit; }}
  .back {{ color: var(--muted); text-decoration: none; font-size: 15px; }}
  .back:hover {{ color: var(--fg); }}
  .hero {{ display: flex; gap: 32px; align-items: center; margin: 40px 0 48px; padding-bottom: 40px; border-bottom: 4px solid var(--c); }}
  .hero img {{ width: 120px; height: 120px; flex: none; }}
  .hero .mark {{ width: 120px; height: 120px; flex: none; border-radius: 28px; background: color-mix(in srgb, var(--c) 18%, transparent);
                 color: var(--c); display: flex; align-items: center; justify-content: center; font-size: 48px; font-weight: 700; }}
  .sport {{ color: var(--c); font-weight: 600; font-size: 15px; text-transform: uppercase; letter-spacing: 0.06em; }}
  h1 {{ font-size: clamp(36px, 6vw, 56px); line-height: 1.05; margin: 4px 0 12px; letter-spacing: -0.02em; }}
  .tagline {{ font-size: 21px; color: var(--muted); margin: 0; }}
  .features {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 20px; }}
  .feature {{ background: var(--card); border: 1px solid var(--line); border-radius: 16px; padding: 24px; }}
  .feature h2 {{ font-size: 19px; margin: 0 0 6px; }}
  .feature p {{ margin: 0; color: var(--muted); }}
  .cta {{ margin-top: 40px; padding: 28px; border-radius: 16px; border: 1px solid var(--line); background: var(--card); }}
  .cta h2 {{ margin: 0 0 8px; font-size: 22px; }}
  .cta p {{ margin: 0; color: var(--muted); }}
  .button {{ display: inline-block; padding: 11px 20px; border-radius: 10px; background: var(--fg); color: var(--bg); font-weight: 600; text-decoration: none; }}
  .button:hover {{ opacity: 0.85; }}
  .dl {{ margin-top: 20px; display: flex; align-items: center; gap: 14px; flex-wrap: wrap; }}
  .muted {{ color: var(--muted); font-size: 15px; }}
  .others {{ margin-top: 14px !important; font-size: 15px; }}
  .status {{ display: inline-block; margin-top: 16px; font-size: 14px; font-weight: 600; padding: 3px 10px; border-radius: 999px;
             background: color-mix(in srgb, var(--c) 14%, transparent); color: var(--c); }}
  footer {{ margin-top: 56px; padding-top: 20px; border-top: 1px solid var(--line); color: var(--muted); font-size: 14px; display: flex; gap: 16px; flex-wrap: wrap; }}
  @media (max-width: 600px) {{ .hero {{ flex-direction: column; align-items: flex-start; gap: 20px; }} .hero img, .hero .mark {{ width: 88px; height: 88px; }} }}
</style>
</head>
<body>
<main>
  <a class="back" href="/">← JustDoStuff</a>
  <section class="hero">
    {icon}
    <div>
      <div class="sport">{sport}</div>
      <h1>{name}</h1>
      <p class="tagline">{tagline}</p>
    </div>
  </section>

  <section class="features">
{features}
  </section>

  <section class="cta">
{cta}
  </section>

  <footer>
    <span>© JustDoStuff</span>
    <a href="/">All apps</a>
    <a href="/privacy.html">Privacy policy</a>
    <a href="mailto:ideas@justdostuff.eu">Send an idea</a>
    <a href="mailto:admin@justdostuff.eu">Contact</a>
  </footer>
</main>{script}
</body>
</html>
"""


def page(a):
    e = html.escape
    icon = (f'<img src="{a["icon"]}" alt="">' if a.get("icon")
            else f'<div class="mark" aria-hidden="true">{e(a["name"][6:7] or a["name"][0])}</div>')
    features = "\n".join(f'    <div class="feature"><h2>{e(t)}</h2><p>{e(d)}</p></div>' for t, d in a["features"])
    script = ""
    if a["cta"] == "download":
        cta = f'    <h2>Get {e(a["name"])}</h2>\n    <p>Free, for Mac and Windows.</p>\n    {DOWNLOAD}'
        script = '\n<script src="/download.js"></script>'
    elif a["cta"] == "store":
        cta = (f'    <h2>Get {e(a["name"])}</h2>\n    <p>Free on the Connect IQ Store, for your watch. '
               f'Then use <a href="/justdashboards/">JustDashboards</a> on your computer for the details.</p>\n'
               f'    <div class="dl"><a class="button" href="{STORE}" target="_blank" rel="noopener">Open in Connect IQ ↗</a></div>')
    else:
        cta = (f'    <h2>Coming soon</h2>\n    <p>{e(a["name"])} is in the works. Want it sooner, or have an idea for it? '
               f'Write to <a href="mailto:ideas@justdostuff.eu?subject={e(a["name"])}">ideas@justdostuff.eu</a>.</p>')
    return PAGE.format(name=e(a["name"]), sport=e(a["sport"]), colour=a["colour"], tagline=e(a["tagline"]),
                       icon=icon, features=features, cta=cta, script=script)


if __name__ == "__main__":
    for a in APPS:
        d = PUBLIC / a["slug"]
        d.mkdir(exist_ok=True)
        (d / "index.html").write_text(page(a), encoding="utf-8")
        print("wrote", d / "index.html")
