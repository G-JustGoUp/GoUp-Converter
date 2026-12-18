"""Writes one presentation page per app (public/<slug>/index.html, from APPS) and the forms (FORMS below).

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
         ("Help us with Stuff (optional)", "Share anonymised sessions to improve landing detection, by hand or "
          "automatically at import. You see exactly what is sent."),
     ]},
    {"slug": "justgoup", "name": "JustGoUp", "sport": "Bouldering", "colour": "#e8590c",
     "icon": "/justgoup-icon.svg",
     "tagline": "Every attempt, grade and send with one button. The climb clock auto-stops when you fall or jump off, "
                "your gym is recognised, and each session ends with a summary of how it went.",
     "cta": "store",
     "menu": [("Request a region", "/justgoup/request-region/")],
     "features": [
         ("One button", "Start a try, and the watch does the rest: climb time, landing and result."),
         ("Auto-stop", "The climb clock stops when you fall or jump off, from the watch's motion and air pressure."),
         ("Your gym", "Recognised from your location, with its grades: Font, V scale or its own circuit colours."),
         ("Flashed, Sent, Tried", "Each boulder's outcome, counted per grade."),
         ("Projects", "Mark a boulder as a project and follow its tries across sessions."),
         ("Summary", "Each session ends with how it went: boulders, sends, hardest grade, time on the wall."),
     ]},
    {"slug": "justgohigher", "name": "JustGoHigher", "sport": "Climbing", "colour": "#2f9e44",
     "icon": "/justgohigher-icon.svg",
     "tagline": "Similar to JustGoUp on how it's tracking and its features, but ropes are involved.",
     "cta": "soon",
     "features": [
         ("Routes, not boulders", "Each route with its grade and outcome, lead or top rope."),
         ("The same simple wrist", "One button for each route; the details come afterwards in JustDashboards."),
     ]},
    {"slug": "justgofurther", "name": "JustGoFurther", "sport": "Running", "colour": "#1c7ed6",
     "icon": "/justgofurther-icon.svg",
     "tagline": "Running, built the same way: simplicity on the wrist, detailed afterwards.",
     "cta": "soon",
     "features": [
         ("Simple on the wrist", "Only what you need while running."),
         ("Detailed afterwards", "Your runs in JustDashboards, next to your climbing."),
     ]},
    {"slug": "justpushmore", "name": "JustPushMore", "sport": "Cycling", "colour": "#f59f00",
     "icon": "/justpushmore-icon.svg",
     "tagline": "Cycling, built the same way: simplicity on the wrist, detailed afterwards.",
     "cta": "soon",
     "features": [
         ("Simple on the wrist", "Only what you need while riding."),
         ("Detailed afterwards", "Your rides in JustDashboards, next to everything else you do."),
     ]},
    {"slug": "justpullharder", "name": "JustPullHarder", "sport": "Weight lifting", "colour": "#e03131",
     "icon": "/justpullharder-icon.svg",
     "tagline": "Sets, reps and weights, logged from the wrist without fuss.",
     "cta": "soon",
     "features": [
         ("Simple on the wrist", "Log each set as you go."),
         ("Detailed afterwards", "Your lifts and progress in JustDashboards."),
     ]},
    {"slug": "justpumpmore", "name": "JustPumpMore", "sport": "Cardio", "colour": "#d6336c",
     "icon": "/justpumpmore-icon.svg",
     "tagline": "Cardio sessions, with your heart rate front and centre.",
     "cta": "soon",
     "features": [
         ("Simple on the wrist", "Your effort and heart rate, at a glance."),
         ("Detailed afterwards", "Your sessions in JustDashboards, next to everything else you do."),
     ]},
]

DOWNLOAD = """<div class="dl">
      <a id="dl-main" class="button" href="https://github.com/G-JustGoUp/JustDashboards/releases/latest">Download JustDashboards</a>
      <span id="dl-version" class="muted"></span>
    </div>
    <p id="dl-others" class="others"><span class="muted">Other downloads:</span>
      <a data-asset="mac-arm64" href="https://github.com/G-JustGoUp/JustDashboards/releases/latest/download/JustDashboards-mac-arm64.zip">Mac with Apple silicon</a> ·
      <a data-asset="mac-intel" href="https://github.com/G-JustGoUp/JustDashboards/releases/latest/download/JustDashboards-mac-intel.zip">Mac with Intel</a> ·
      <a data-asset="windows" href="https://github.com/G-JustGoUp/JustDashboards/releases/latest/download/JustDashboards-windows.zip">Windows</a>
    </p>"""

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · JustDoStuff</title>
<link rel="icon" href="/favicon-32.png" sizes="32x32" type="image/png">
<link rel="icon" href="/logo.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<meta name="description" content="{title}: {tagline}">
<!-- Made by web/make_pages.py from its APPS list. -->
<style>
  :root {{ color-scheme: light dark; --fg: #1d1d1f; --muted: #6e6e73; --bg: #fafafa; --card: #fff; --line: #e5e5ea; --c: {colour}; }}
  @media (prefers-color-scheme: dark) {{ :root {{ --fg: #f5f5f7; --muted: #a1a1a6; --bg: #0d0d0f; --card: #1a1a1d; --line: #2c2c2e; }} }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font: 17px/1.55 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; color: var(--fg); background: var(--bg); }}
  main {{ max-width: 960px; margin: 0 auto; padding: 40px 24px 48px; }}
  a {{ color: inherit; }}
  .top {{ display: flex; justify-content: space-between; align-items: center; gap: 12px 16px; flex-wrap: wrap; }}
  .back, .menu a {{ color: var(--muted); text-decoration: none; font-size: 15px; }}
  .back:hover, .menu a:hover {{ color: var(--fg); }}
  .menu {{ display: flex; gap: 10px; flex-wrap: wrap; }}
  .menu a {{ padding: 4px 12px; border: 1px solid var(--line); border-radius: 999px; }}
  .menu a:hover {{ border-color: var(--c); }}
  .menu a[aria-current] {{ color: var(--c); border-color: var(--c); }}
  form {{ display: grid; gap: 18px; max-width: 600px; }}
  select {{ font: inherit; color: inherit; background: var(--bg); border: 1px solid var(--line); border-radius: 10px; padding: 10px 12px; }}
  label {{ display: grid; gap: 6px; font-weight: 600; font-size: 15px; }}
  label .muted {{ font-weight: 400; }}
  input, textarea {{ font: inherit; color: inherit; background: var(--bg); border: 1px solid var(--line); border-radius: 10px; padding: 10px 12px; }}
  input:focus, textarea:focus {{ outline: 2px solid var(--c); outline-offset: -1px; }}
  textarea {{ min-height: 140px; resize: vertical; }}
  button.button {{ border: 0; font: inherit; font-weight: 600; cursor: pointer; justify-self: start; }}
  button.button:disabled {{ opacity: 0.5; cursor: default; }}
  .hp {{ position: absolute; left: -10000px; width: 1px; height: 1px; overflow: hidden; }}
  #msg {{ margin: 0; font-weight: 600; min-height: 1.5em; }}
  #msg.ok {{ color: #2f9e44; }}
  #msg.err {{ color: #e03131; }}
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
  <nav class="top">
    <a class="back" href="{back_href}">{back}</a>
    <span class="menu">{menu}</span>
  </nav>
  <section class="hero">
    {icon}
    <div>
      <div class="sport">{sport}</div>
      <h1>{name}</h1>
      <p class="tagline">{tagline}</p>
    </div>
  </section>

{body}

  <footer>
    <span>© JustDoStuff</span>
    <a href="/">All apps</a>
    <a href="/privacy.html">Privacy policy</a>
    <a href="/idea/">Submit an idea</a>
    <a href="/contact/">Contact</a>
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
               f'<a href="/idea/">Send us an idea</a>.</p>')
    if a.get("menu"):
        label, href = a["menu"][0]
        cta += f'\n    <p class="others">Region missing? <a href="{href}">{e(label)}</a>, and it appears under Region › More regions.</p>'
    body = f'  <section class="features">\n{features}\n  </section>\n\n  <section class="cta">\n{cta}\n  </section>\n'
    return PAGE.format(title=e(a["name"]), name=e(a["name"]), sport=e(a["sport"]), colour=a["colour"],
                       tagline=e(a["tagline"]), icon=icon, body=body, script=script,
                       back="← JustDoStuff", back_href="/", menu=menu(a.get("menu", [])))


# On every page, after the app's own items (JustGoUp: Request a region).
SITE_MENU = [("Submit an idea", "/idea/"), ("Contact", "/contact/")]


def menu(items, current=None):
    return "".join(f'<a href="{h}"' + (' aria-current="page"' if h == current else "") + f'>{html.escape(t)}</a>'
                   for t, h in items + SITE_MENU)


# The forms. Each sends JSON to /api/form (web/public/api/lib.php jds_form: limits, storage, emails).
EMAIL_OPT = ('<label>Email <span class="muted">(optional) {why}</span>\n'
             '        <input name="email" type="email" maxlength="200" autocomplete="email"></label>')
FORMS = [
    {"path": "justgoup/request-region", "kind": "region", "app": "justgoup", "title": "Request a region",
     "tagline": "Your gym isn't in the list on your watch? Tell us the region and its gyms, and we'll add them.",
     "fields": '<label>Region or city\n        <input name="region" maxlength="120" required placeholder="e.g. Lisbon, Portugal" autocomplete="off"></label>\n'
               '      <label>Gyms <span class="muted">One per line: the gym\'s name, and its website if you know it.</span>\n'
               '        <textarea name="gyms" maxlength="1500" required placeholder="Gym name, https://…"></textarea></label>\n      '
               + EMAIL_OPT.format(why="Only to tell you when the region is added."),
     "check": "f.region.value.trim().length < 2 || !f.gyms.value.trim()", "need": "Please fill in the region and at least one gym.",
     "thanks": "Thanks! Your request is in.", "again": "Thanks! Others asked for this region too, so it moves up the list.",
     "note": "Kept until the region is added, and at most 12 months."},
    {"path": "idea", "kind": "idea", "title": "Submit an idea", "colour": "#7048e8",
     "tagline": "A feature you'd like, an activity to track, something that could be simpler: tell us.",
     "fields": '<label>About\n        <select name="app" required>{app_options}</select></label>\n'
               '      <label>Your idea\n        <textarea name="text" maxlength="3000" required></textarea></label>\n      '
               + EMAIL_OPT.format(why="If you'd like an answer."),
     "check": "!f.app.value || f.text.value.trim().length < 5", "need": "Please pick what it's about and write a few words.",
     "thanks": "Thanks! Your idea is in.", "note": "Kept for at most 12 months."},
    {"path": "contact", "kind": "contact", "title": "Contact", "colour": "#7048e8",
     "tagline": "A question, a problem with an app, or your data: write to us and we'll answer by email.",
     "fields": '<label>Message\n        <textarea name="text" maxlength="3000" required></textarea></label>\n'
               '      <label>Your email <span class="muted">So we can answer.</span>\n'
               '        <input name="email" type="email" maxlength="200" required autocomplete="email"></label>',
     "check": "f.text.value.trim().length < 5 || !f.email.value.trim()", "need": "Please write your message and your email.",
     "thanks": "Thanks! We'll answer by email.", "note": "Kept for at most 12 months."},
]

FORM_BODY = """  <section class="cta">
    <form id="f" novalidate>
      {fields}
      <div class="hp" aria-hidden="true"><label>Website <input name="website" tabindex="-1" autocomplete="off"></label></div>
      <button class="button" type="submit">Send</button>
      <p id="msg" role="status"></p>
    </form>
    <p class="others muted">{note} See the
      <a href="/privacy.html#forms">privacy policy</a>.</p>
  </section>"""

FORM_SCRIPT = """
<script>
(function () {{
  var t0 = Date.now(), f = document.getElementById('f'), msg = document.getElementById('msg');
  function say(text, ok) {{ msg.textContent = text; msg.className = ok ? 'ok' : 'err'; }}
  f.addEventListener('submit', function (ev) {{
    ev.preventDefault();
    if ({check}) {{ say({need}); return; }}
    var d = {{ kind: {kind}, ms: Date.now() - t0 }};
    Array.prototype.forEach.call(f.elements, function (el) {{ if (el.name) d[el.name] = el.value; }});
    var b = f.querySelector('button'); b.disabled = true; say('Sending…', true);
    fetch('/api/form', {{ method: 'POST', headers: {{ 'Content-Type': 'application/json' }}, body: JSON.stringify(d) }})
      .then(function (r) {{ return r.json().then(function (j) {{ return [r.ok, j]; }}); }})
      .then(function (x) {{
        if (x[0]) {{ f.reset(); say(x[1].again ? {again} : {thanks}, true); }}
        else {{ say(x[1].error || 'That didn’t work. Please try again later.'); }}
      }})
      .catch(function () {{ say('That didn’t work. Please check your connection and try again.'); }})
      .then(function () {{ b.disabled = false; }});
  }});
}})();
</script>"""


def app_options():
    """The idea form's "About" choices: every app, then the website (JDS_IDEA_ABOUT in api/lib.php: keep in step).
    ?app=<slug> in the link picks one (the apps' Send an idea)."""
    opts = [("", "Choose…")] + [(a["slug"], a["name"]) for a in APPS] + [("site", "The website (justdostuff.eu)")]
    return "".join(f'<option value="{s}"' + (" disabled selected" if not s else "") + f'>{html.escape(n)}</option>'
                   for s, n in opts)


PICK_APP = """
<script>
(function () {
  var m = /[?&]app=([a-z]+)/.exec(location.search), sel = document.querySelector('select[name=app]');
  if (m && sel && sel.querySelector('option[value="' + m[1] + '"]')) sel.value = m[1];
})();
</script>"""


def form_page(fm):
    import json
    e = html.escape
    app = next((a for a in APPS if a["slug"] == fm.get("app")), None)
    href = "/" + fm["path"] + "/"
    if app:
        icon, colour, sport, items = f'<img src="{app["icon"]}" alt="">', app["colour"], app["name"], app.get("menu", [])
        back, back_href = "← " + app["name"], f'/{app["slug"]}/'
    else:
        icon, colour, sport, items = '<img src="/logo.svg" alt="">', fm["colour"], "JustDoStuff", []
        back, back_href = "← JustDoStuff", "/"
    j = json.dumps
    script = FORM_SCRIPT.format(check=fm["check"], need=j(fm["need"]), kind=j(fm["kind"]),
                                thanks=j(fm["thanks"]), again=j(fm.get("again", fm["thanks"])))
    return PAGE.format(title=e(fm["title"] + (f' · {app["name"]}' if app else "")), name=e(fm["title"]),
                       sport=e(sport), colour=colour, tagline=e(fm["tagline"]), icon=icon,
                       body=FORM_BODY.format(fields=fm["fields"].replace("{app_options}", app_options()), note=e(fm["note"])),
                       script=script + (PICK_APP if "{app_options}" in fm["fields"] else ""),
                       back=e(back), back_href=back_href, menu=menu(items, href))


if __name__ == "__main__":
    for a in APPS:
        d = PUBLIC / a["slug"]
        d.mkdir(exist_ok=True)
        (d / "index.html").write_text(page(a), encoding="utf-8")
        print("wrote", d / "index.html")
    for fm in FORMS:
        d = PUBLIC / fm["path"]
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(form_page(fm), encoding="utf-8")
        print("wrote", d / "index.html")
