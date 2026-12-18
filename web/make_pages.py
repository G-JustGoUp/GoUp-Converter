"""Writes the site's pages from the lists below:

    python3 web/make_pages.py

- public/index.html          the homepage: Latest news (NEWS), one card per app (APPS), JustDashboards download
- public/<slug>/index.html   one features page per app (APPS)
- public/contact/index.html  "Get in touch": one form with a topic picker (question, idea, region request)
- public/idea/, public/justgoup/request-region/   the old form addresses, now forwarding to Get in touch
                                                  (.htaccess redirects them too; these pages are the fallback)

The look is in public/site.css, the light/dark switch and the news carousel in public/site.js.
To add an app: add it to APPS, run this, commit. To change the news: edit NEWS (at most 3), run this, commit.
The pages are plain HTML, so a small fix can also be made in them directly, but it is overwritten the next
time this runs unless it is made here too.
"""
import html
import json
from pathlib import Path

PUBLIC = Path(__file__).resolve().parent / "public"
STORE = "https://apps.garmin.com/apps/4454087d-31ac-4e06-a0f4-7c2521fb9a45"
LATEST = "https://github.com/G-JustGoUp/JustDashboards/releases/latest"
e = html.escape

# Latest news under the homepage title: at most 3, newest first, one paragraph each. The text may hold links.
NEWS = [
    {"date": "2026-12-18", "title": "Compare two sessions on the web",
     "text": 'Your <a href="/d/">web dashboards</a> can now put two of your sessions side by side, and show each '
             'project with all its tries. Next in JustDashboards 0.4.0: a rope climbing tab for JustGoHigher and a new '
             'dashboard layout.'},
    {"date": "2026-12-17", "title": "Request your gym's region",
     "text": 'Your gym isn\'t in the list on your watch? <a href="/contact/?topic=region">Tell us the region and its gyms</a>, '
             'and once it\'s added it appears in JustGoUp under Region › More regions.'},
    {"date": "2026-12-16", "title": "Your dashboards on the web",
     "text": 'JustDashboards 0.3.7 adds Sync2Stuff: back up your sessions and open the same dashboards in any browser, '
             'with no account and no password. A recovery code brings everything back on a new computer.'},
]

# ring = the icon's ring colour; tl / td = a shade of it that reads well as text on light / dark.
# cta: download (JustDashboards), store (Connect IQ), soon. shot: a picture for the page's top (else the icon).
# Each feature: (icon from ICONS, title, text).
APPS = [
    {"slug": "justdashboards", "name": "JustDashboards", "sport": "Mac & Windows",
     "ring": "#8B5CF6", "tl": "#6D3FD8", "td": "#B197FC", "chip": "Free",
     "card": "Turns your sessions into activities and shows your progress in dashboards.",
     "tagline": "The free companion for your JustDoStuff apps: every session becomes an activity with its "
                "routes on your watch app, and your progress shows in dashboards.",
     "cta": "download", "shot": ("/img/justdashboards-web.webp", "JustDashboards dashboard: send rate, level and trends"),
     "features": [
         ("route", "Activities with routes", "Imports your sessions from the watch by USB and adds each one to your watch app "
          "as an activity, with every boulder as its own lap."),
         ("chart", "Dashboards", "Send rate, your level, trends, the grade pyramid, climbing days, time on the wall, heart "
          "rate, records and projects. Drag the time slider to look at any stretch, and every sport gets its own tab."),
         ("bars", "Flashed, Sent, Tried", "Every boulder in one of three colours: green for a first-try send, orange for a "
          "send after falls, grey for not yet."),
         ("pencil", "Correct a session", "Change a grade, mark a try Sent or Tried, merge or split boulders. The activity is "
          "rebuilt to match."),
         ("cloud", "Sync2Stuff (optional)", "Backs up every session to JustDoStuff.eu. Off until you turn it on, with its own "
          "switch for heart rate, Body Battery, stress, location, weather and skin temperature: switch one off and "
          "it's deleted online at once."),
         ("globe", "Your dashboards on the web", "With Sync2Stuff on, open the same dashboards in any browser with one click "
          "from the app. No account, no password."),
         ("key", "Recovery code", "New computer, or reinstalled? Type your recovery code, and your backup and every session "
          "come back."),
         ("download", "Export", "Every try as CSV or JSON, for your own spreadsheets."),
         ("heart", "Help us with Stuff (optional)", "Share anonymised sessions to improve landing detection, by hand or "
          "automatically at import. You see exactly what is sent."),
     ]},
    {"slug": "justgoup", "name": "JustGoUp", "sport": "Bouldering",
     "ring": "#FFAB55", "tl": "#C2410C", "td": "#FFAB55", "chip": "Available",
     "card": "Every attempt, grade and send, with one button.",
     "tagline": "Every attempt, grade and send with one button. The climb clock stops when you fall or jump off, "
                "and each session ends with a summary.",
     "cta": "store", "shot": ("/img/justgoup-watch.webp", "JustGoUp on a watch: grade picker and a sent climb"),
     "menu": [("Request a region", "/contact/?topic=region")],
     "features": [
         ("target", "One button", "Start a try, and the watch does the rest: climb time, landing and result."),
         ("clock", "Auto-stop", "The climb clock stops when you fall or jump off, from the watch's motion and air pressure."),
         ("pin", "Your gym", "Recognised from your location, with its grades: Font, V scale or its own circuit colours."),
         ("bars", "Flashed, Sent, Tried", "Each boulder's outcome, counted per grade."),
         ("flag", "Projects", "Mark a boulder as a project and follow its tries across sessions."),
         ("list", "Summary", "Each session ends with how it went: boulders, sends, hardest grade, time on the wall."),
     ]},
    {"slug": "justgohigher", "name": "JustGoHigher", "sport": "Climbing",
     "ring": "#51CE66", "tl": "#2F7D3A", "td": "#69DB7C", "chip": "Coming soon",
     "card": "Everything JustGoUp does, with ropes.",
     "tagline": "Similar to JustGoUp on how it's tracking and its features, but ropes are involved.",
     "cta": "soon",
     "features": [
         ("rope", "Routes, not boulders", "Each route with its grade and outcome, lead or top rope."),
         ("target", "The same simple wrist", "One button for each route; the details come afterwards in JustDashboards."),
     ]},
    {"slug": "justgofurther", "name": "JustGoFurther", "sport": "Running",
     "ring": "#4EABF8", "tl": "#1964A8", "td": "#74C0FC", "chip": "Coming soon",
     "card": "Simple on the wrist, detailed afterwards.",
     "tagline": "Running, built the same way: simplicity on the wrist, detailed afterwards.",
     "cta": "soon",
     "features": [
         ("watch", "Simple on the wrist", "Only what you need while running."),
         ("chart", "Detailed afterwards", "Your runs in JustDashboards, next to your climbing."),
     ]},
    {"slug": "justpushmore", "name": "JustPushMore", "sport": "Cycling",
     "ring": "#FCC419", "tl": "#8F5300", "td": "#FFD43B", "chip": "Coming soon",
     "card": "Your rides, tracked the same simple way.",
     "tagline": "Cycling, built the same way: simplicity on the wrist, detailed afterwards.",
     "cta": "soon",
     "features": [
         ("watch", "Simple on the wrist", "Only what you need while riding."),
         ("chart", "Detailed afterwards", "Your rides in JustDashboards, next to everything else you do."),
     ]},
    {"slug": "justpullharder", "name": "JustPullHarder", "sport": "Weight lifting",
     "ring": "#FE6B6B", "tl": "#B42323", "td": "#FF8787", "chip": "Coming soon",
     "card": "Sets, reps and weights, logged from the wrist.",
     "tagline": "Sets, reps and weights, logged from the wrist without fuss.",
     "cta": "soon",
     "features": [
         ("watch", "Simple on the wrist", "Log each set as you go."),
         ("chart", "Detailed afterwards", "Your lifts and progress in JustDashboards."),
     ]},
    {"slug": "justpumpmore", "name": "JustPumpMore", "sport": "Cardio",
     "ring": "#F16596", "tl": "#B01F55", "td": "#F783AC", "chip": "Coming soon",
     "card": "Cardio sessions with heart rate front and centre.",
     "tagline": "Cardio sessions, with your heart rate front and centre.",
     "cta": "soon",
     "features": [
         ("heart", "Simple on the wrist", "Your effort and heart rate, at a glance."),
         ("chart", "Detailed afterwards", "Your sessions in JustDashboards, next to everything else you do."),
     ]},
]

# Feature icons: the inside of a 24x24 stroke SVG.
ICONS = {
    "target": '<circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="2.5"/>',
    "clock": '<circle cx="12" cy="13" r="7"/><path d="M12 10v3l2 2M10 3h4"/>',
    "pin": '<path d="M12 21s-6.5-5.6-6.5-10.5a6.5 6.5 0 0 1 13 0C18.5 15.4 12 21 12 21z"/><circle cx="12" cy="10.5" r="2.3"/>',
    "bars": '<path d="M5 19h14M8 15v-3M12 15V8M16 15V5"/>',
    "flag": '<path d="M6 21V4M6 4h11l-2.5 4L17 12H6"/>',
    "list": '<rect x="6" y="4" width="12" height="16" rx="2"/><path d="M9.5 9h5M9.5 12.5h5M9.5 16h3"/>',
    "route": '<circle cx="6" cy="18" r="2"/><circle cx="18" cy="6" r="2"/><path d="M8 18h7a3 3 0 0 0 0-6H9a3 3 0 0 1 0-6h7"/>',
    "chart": '<path d="M4 20V4M4 20h16"/><path d="M7 15l4-4 3 3 5-6"/>',
    "pencil": '<path d="M4 20h4L19 9l-4-4L4 16v4z"/><path d="M13.5 6.5l4 4"/>',
    "cloud": '<path d="M7 18a4 4 0 0 1-.6-7.95A6 6 0 0 1 18 9a4.5 4.5 0 0 1-.5 9H7z"/>',
    "globe": '<circle cx="12" cy="12" r="8"/><path d="M4 12h16M12 4c2.5 2.4 2.5 13.6 0 16M12 4c-2.5 2.4-2.5 13.6 0 16"/>',
    "key": '<circle cx="8" cy="15" r="4"/><path d="M11 12l8-8M16 7l2 2M14 9l2 2"/>',
    "download": '<path d="M12 4v11M7.5 10.5L12 15l4.5-4.5M5 20h14"/>',
    "heart": '<path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/>',
    "rope": '<path d="M8 3c0 4 8 4 8 8s-8 4-8 8"/><path d="M16 3c0 4-8 4-8 8s8 4 8 8"/>',
    "watch": '<rect x="7" y="7" width="10" height="10" rx="3"/><path d="M9 7l1-4h4l1 4M9 17l1 4h4l1-4M12 10v2l1.5 1"/>',
}


def icon(name, size=22):
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
            f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICONS[name]}</svg>')


def ring_style(a):
    return f'--ring: {a["ring"]}; --tl: {a["tl"]}; --td: {a["td"]}'


def nice_date(iso):
    y, m, d = iso.split("-")
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    return f"{int(d)} {months[int(m) - 1]} {y}"


# ---- the frame every page shares ----

HEAD = """<!DOCTYPE html>
<html lang="en" class="no-js" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{description}">
<link rel="icon" href="/favicon-32.png" sizes="32x32" type="image/png">
<link rel="icon" href="/logo.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="preload" href="/fonts/inter-latin-wght-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/site.css">
<script>(function(){{var d=document.documentElement,t;try{{t=localStorage.getItem("jds-theme")}}catch(e){{}}
if(t!=="dark"&&t!=="light")t=window.matchMedia&&matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light";d.setAttribute("data-theme",t)}})();</script>
<!-- Made by web/make_pages.py: change it there. -->
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
"""

SWITCH = ('<button class="sw" type="button" role="switch" aria-checked="false" aria-label="Dark mode">'
          '<span class="track"><span class="knob"><svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">'
          '<mask id="sw-cut"><rect width="24" height="24" fill="#FFFFFF"/><circle class="sw-cut" cx="30" cy="2" r="7" fill="#000000"/></mask>'
          '<circle class="sw-core" cx="12" cy="12" r="5" fill="currentColor" mask="url(#sw-cut)"/>'
          '<g class="sw-rays" stroke="currentColor" stroke-width="2.2" stroke-linecap="round">'
          '<path d="M12 1.5v2.2M12 20.3v2.2M1.5 12h2.2M20.3 12h2.2M4.6 4.6l1.5 1.5M17.9 17.9l1.5 1.5M4.6 19.4l1.5-1.5M17.9 6.1l1.5-1.5"/>'
          '</g></svg></span></span></button>')

SITE_MENU = [("Apps", "/#apps"), ("Submit an idea", "/contact/?topic=idea"), ("Contact", "/contact/")]


def header(extra=(), current=None):
    links = "\n".join(f'<a href="{h}"' + (' aria-current="page"' if h == current else "") + f'>{e(t)}</a>'
                      for t, h in [SITE_MENU[0], *extra, *SITE_MENU[1:]])
    return f"""<header class="wrap site-head">
<a class="brand" href="/"><img src="/logo.svg" alt="" width="40" height="40"><span>Just<b>Do</b>Stuff</span></a>
<nav class="nav" aria-label="Site">
{links}
{SWITCH}
</nav>
</header>
"""


FOOT = """<footer class="foot">
<div class="wrap">
<span>© JustDoStuff</span>
<nav aria-label="More"><a href="/">All apps</a><a href="/contact/?topic=idea">Submit an idea</a><a href="/contact/">Contact</a><a href="/privacy.html">Privacy policy</a></nav>
</div>
</footer>
"""


def end(scripts=""):
    return f'<script src="/site.js"></script>{scripts}\n</body>\n</html>\n'


DOWNLOAD = f"""<div class="dl">
<div class="dl-row"><a id="dl-main" class="btn" href="{LATEST}">Download JustDashboards</a><span id="dl-version" class="muted-ink"></span></div>
<p id="dl-others" class="others" style="margin:0">Other downloads:
<a data-asset="mac-arm64" href="{LATEST}/download/JustDashboards-mac-arm64.zip">Mac with Apple silicon</a> ·
<a data-asset="mac-intel" href="{LATEST}/download/JustDashboards-mac-intel.zip">Mac with Intel</a> ·
<a data-asset="windows" href="{LATEST}/download/JustDashboards-windows.zip">Windows</a></p>
</div>"""


# ---- homepage ----

def home():
    assert 1 <= len(NEWS) <= 3, "Latest news holds 1 to 3 items"
    slides = "\n".join(f"""<article class="slide">
<time datetime="{n["date"]}">{nice_date(n["date"])}</time>
<h3>{e(n["title"])}</h3>
<p>{n["text"]}</p>
</article>""" for n in NEWS)
    dots = "".join(f'<button class="dot" type="button" aria-label="Show news item {k + 1}"><span></span></button>'
                   for k in range(len(NEWS)))
    cards = "\n".join(f"""<a class="card" href="/{a["slug"]}/" style="{ring_style(a)}">
<div class="card-top"><img src="/{a["slug"]}-icon.svg" alt="" width="72" height="72"><span class="chip">{e(a["chip"])}</span></div>
<div><p class="lbl">{e(a["sport"])}</p><h3>{e(a["name"])}</h3></div>
<p class="txt">{e(a["card"])}</p>
<span class="go">See features →</span>
</a>""" for a in APPS)
    more = """<a class="card more" href="/contact/?topic=idea" style="--ring: #F35E23; --tl: #B83C0C; --td: #FF8A5C">
<div class="plus"><svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg></div>
<div><p class="lbl">More stuff soon</p><h3>Your activity?</h3></div>
<p class="txt">Tell us what you'd like to track next.</p>
<span class="go">Submit an idea →</span>
</a>"""
    names = ", ".join(f'{a["name"]} for {a["sport"].lower()}' for a in APPS[1:4])
    return (HEAD.format(title="JustDoStuff · apps that track your activities",
                        description=f"JustDoStuff is a suite of apps that track your activities: {names}, and more.")
            + '<div class="top">\n' + header() + f"""<section class="wrap hero">
<div class="intro">
<h1>Apps that simply track what you do, so you can just go and do...&nbsp;<span>stuff.</span></h1>
<p class="lead">Simple on the wrist, detailed afterwards. Activity apps with free dashboards.</p>
</div>
<section class="news" aria-roledescription="carousel" aria-label="Latest news" data-seconds="6">
<div class="news-head">
<h2>Latest news</h2>
<div class="arrows">
<button class="arrow prev" type="button" aria-label="Previous news item">{'<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 6l-6 6 6 6"/></svg>'}</button>
<button class="arrow next" type="button" aria-label="Next news item">{'<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>'}</button>
</div>
</div>
<div class="viewport" aria-live="polite">
<div class="slides">
{slides}
</div>
</div>
<div class="dots">{dots}</div>
</section>
</section>
</div>
<div class="lower" id="main">
<section class="wrap section" id="apps">
<div class="section-head">
<h2>Pick your stuff</h2>
<p>One app per activity. Each one does one thing well.</p>
</div>
<div class="cards">
{cards}
{more}
</div>
</section>
<section class="wrap band-wrap">
<div class="band">
<div class="band-text">
<img src="/justdashboards-icon.svg" alt="" width="88" height="88">
<div><h2>Get JustDashboards, free</h2><p>See all your sessions in one place, on your computer.</p></div>
</div>
{DOWNLOAD}
</div>
</section>
{FOOT}</div>
""" + end('\n<script src="/download.js"></script>'))


# ---- one page per app ----

def app_page(a):
    shot = (f'<div class="shot"><img src="{a["shot"][0]}" alt="{e(a["shot"][1])}"></div>' if a.get("shot")
            else f'<div class="shot icon" aria-hidden="true"><img src="/{a["slug"]}-icon.svg" alt=""></div>')
    idea = f'/contact/?topic=idea&amp;app={a["slug"]}'
    scripts = ""
    if a["cta"] == "download":
        actions = f'<a class="btn" href="#get">Download, free</a><a class="btn-ghost" href="#features">See features</a>'
        band = (f'<div><h2>Get {e(a["name"])}</h2><p>Free, for Mac and Windows.</p></div>\n{DOWNLOAD}')
        scripts = '\n<script src="/download.js"></script>'
    elif a["cta"] == "store":
        actions = (f'<a class="btn" href="{STORE}" target="_blank" rel="noopener">Get it on Connect IQ</a>'
                   f'<a class="btn-ghost" href="#features">See features</a>')
        band = (f'<div><h2>Get {e(a["name"])}</h2><p>Free on the Connect IQ Store, for your watch.<br>'
                f'Then use <a href="/justdashboards/">JustDashboards</a> on your computer for the details.</p>'
                + ('<p style="margin-top:12px">Region missing? <a href="/contact/?topic=region">Request a region</a>, '
                   'and it appears under Region › More regions.</p>' if a.get("menu") else "")
                + f'</div>\n<a class="btn" href="{STORE}" target="_blank" rel="noopener">Get it on Connect IQ</a>')
    else:
        actions = f'<a class="btn" href="{idea}">Send an idea for it</a><a class="btn-ghost" href="#features">See features</a>'
        band = (f'<div><h2>Coming soon</h2><p>{e(a["name"])} is in the works. Want it sooner, or have an idea for it? '
                f'Tell us.</p></div>\n<a class="btn" href="{idea}">Send us an idea</a>')
    feats = "\n".join(f'<div class="feat"><div class="ico">{icon(i)}</div><h3>{e(t)}</h3><p>{e(d)}</p></div>'
                      for i, t, d in a["features"])
    return (HEAD.format(title=f'{e(a["name"])} · JustDoStuff', description=f'{e(a["name"])}: {e(a["tagline"])}')
            + f'<div class="top" style="{ring_style(a)}">\n' + header(a.get("menu", [])) + f"""<section class="wrap app-hero">
<div class="text">
<div class="app-id">
<img src="/{a["slug"]}-icon.svg" alt="{e(a["name"])} icon" width="112" height="112">
<div class="meta"><span class="sport">{e(a["sport"])}</span><span class="chip">{e(a["chip"] if a["cta"] == "soon" else ("Available now" if a["cta"] == "store" else "Free download"))}</span></div>
</div>
<h1>{e(a["name"])}</h1>
<p class="tagline">{e(a["tagline"])}</p>
<div class="actions">{actions}</div>
</div>
{shot}
</section>
</div>
<div class="lower" id="main" style="{ring_style(a)}">
<section class="wrap section" id="features">
<div class="section-head"><h2>What it does</h2></div>
<div class="feats">
{feats}
</div>
</section>
<section class="wrap band-wrap" id="get">
<div class="band ringed">
{band}
</div>
</section>
{FOOT}</div>
""" + end(scripts))


# ---- Get in touch: one form, three topics. Each sends JSON to /api/form (web/public/api/lib.php jds_form:
#      limits, storage, emails) with kind contact / idea / region, as the three separate forms did. ----

TOPICS = [
    {"id": "question", "kind": "contact", "title": "Ask a question", "sub": "A problem, or your data", "ring": "#F35E23",
     "keep": "Kept for at most 12 months.", "thanks": "Thanks, it's on its way.", "after": "We'll answer by email.",
     "need": "Please write your message and your email."},
    {"id": "idea", "kind": "idea", "title": "Suggest an idea", "sub": "A feature or an activity", "ring": "#F35E23",
     "keep": "Kept for at most 12 months.", "thanks": "Thanks for the idea.",
     "after": "We read every one. If you left your email, we'll get back to you.",
     "need": "Please pick what it's about and write a few words."},
    {"id": "region", "kind": "region", "title": "Request a region", "sub": "For JustGoUp", "ring": "#FFAB55",
     "keep": "Kept until the region is added, and at most 12 months.", "thanks": "Thanks, request received.",
     "after": "Once it's added, the region appears under Region › More regions on your watch.",
     "again": "Others asked for this region too, so it moves up the list.",
     "need": "Please fill in the region and at least one gym."},
]

BADGE = ('<svg viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="20" r="19.5" fill="#0E1013"/>'
         '<circle cx="20" cy="20" r="16.5" fill="none" stroke="#F35E23" stroke-width="2.2" stroke-dasharray="4.6 3.04" stroke-linecap="round"/>'
         '{inner}</svg>')
TOPIC_ICON = {
    "question": BADGE.format(inner='<text x="20" y="24.3" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" font-weight="700" fill="#FFFFFF">JDS</text>'),
    "idea": BADGE.format(inner='<g fill="none" stroke="#FFFFFF" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
                               '<path d="M16.5 25h7M17.5 28h5M20 11a6 6 0 0 0-3.5 10.9V23h7v-1.1A6 6 0 0 0 20 11z"/></g>'),
    "region": '<img src="/justgoup-icon.svg" alt="">',
}
CHEVRON = ('<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
           'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>')


def app_options():
    """The idea topic's "About" choices: every app, then the website (JDS_IDEA_ABOUT in api/lib.php: keep in step).
    ?app=<slug> in the link picks one."""
    opts = [("", "Choose…")] + [(a["slug"], a["name"]) for a in APPS] + [("site", "The website (justdostuff.eu)")]
    return "".join(f'<option value="{s}"' + (" disabled selected" if not s else "") + f'>{e(n)}</option>' for s, n in opts)


def contact():
    opts = "\n".join(f"""<label class="opt" style="--ring: {t["ring"]}">
<input type="radio" name="topic" value="{t["id"]}"{" checked" if t["id"] == "question" else ""}>
{TOPIC_ICON[t["id"]]}
<span class="t"><b>{e(t["title"])}</b><small>{e(t["sub"])}</small></span>
</label>""" for t in TOPICS)
    opt_word = ' <span class="opt-word">(optional)</span>'
    form_text = {t["id"]: {k: t.get(k, t["thanks"] if k == "again" else "") for k in
                           ("kind", "ring", "keep", "thanks", "after", "again", "need")} for t in TOPICS}
    script = """
<script>
(function () {
  var T = %s;
  var t0 = Date.now(), f = document.getElementById("f"), card = document.getElementById("card"), msg = document.getElementById("msg");
  var done = document.getElementById("done"), btn = f.querySelector("button[type=submit]");
  function topic() { return f.querySelector("input[name=topic]:checked").value; }
  function pick(id) {
    if (!T[id]) id = "question";
    f.querySelector("input[name=topic][value=" + id + "]").checked = true;
    f.querySelectorAll("fieldset[data-topic]").forEach(function (fs) { fs.disabled = fs.getAttribute("data-topic") !== id; });
    card.style.setProperty("--ring", T[id].ring);
    document.getElementById("keep").textContent = T[id].keep;
    say("");
  }
  function say(text) { msg.textContent = text; msg.className = text ? "err" : ""; }
  f.addEventListener("change", function (ev) { if (ev.target.name === "topic") pick(ev.target.value); });
  // ?topic=idea|region (the old form addresses forward here with it), #idea also works; ?app=<slug> picks the idea's app
  var q = /[?&]topic=([a-z]+)/.exec(location.search), h = location.hash.replace("#", "");
  pick(q ? q[1] : (T[h] ? h : "question"));
  var app = /[?&]app=([a-z]+)/.exec(location.search), sel = f.querySelector("select[name=app]");
  if (app && sel.querySelector('option[value="' + app[1] + '"]')) sel.value = app[1];

  f.addEventListener("submit", function (ev) {
    ev.preventDefault();
    var id = topic(), fs = f.querySelector('fieldset[data-topic="' + id + '"]'), d = { kind: T[id].kind, ms: Date.now() - t0 };
    fs.querySelectorAll("[name]").forEach(function (el) { d[el.name] = el.value.trim(); });
    d.website = f.elements.website.value;
    var bad = id === "region" ? (d.region.length < 2 || !d.gyms)
            : id === "idea" ? (!d.app || d.text.length < 5)
            : (d.text.length < 5 || !d.email);
    if (bad) { say(T[id].need); return; }
    btn.disabled = true; btn.textContent = "Sending…"; say("");
    fetch("/api/form", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(d) })
      .then(function (r) { return r.json().then(function (j) { return [r.ok, j]; }); })
      .then(function (x) {
        if (!x[0]) { say(x[1].error || "That didn’t work. Please try again later."); return; }
        fs.querySelectorAll("[name]").forEach(function (el) { if (el.tagName !== "SELECT") el.value = ""; });
        document.getElementById("done-h").textContent = T[id].thanks;
        document.getElementById("done-p").textContent = x[1].again ? T[id].again : T[id].after;
        f.hidden = true; done.hidden = false; document.getElementById("done-h").focus();
      })
      .catch(function () { say("That didn’t work. Please check your connection and try again."); })
      .then(function () { btn.disabled = false; btn.textContent = "Send"; });
  });
  document.getElementById("again").addEventListener("click", function () {
    done.hidden = true; f.hidden = false; t0 = Date.now(); f.querySelector("input[name=topic]:checked").focus();
  });
})();
</script>""" % json.dumps(form_text, ensure_ascii=False)
    return (HEAD.format(title="Get in touch · JustDoStuff",
                        description="Ask a question, suggest an idea, or request a gym region for JustGoUp.")
            + '<div class="top">\n' + header(current="/contact/") + """<section class="wrap page-hero">
<img src="/logo.svg" alt="" width="112" height="112">
<div class="text">
<span class="kicker">JustDoStuff</span>
<h1>Get in touch</h1>
<p>A question, an idea, a missing gym: pick one and tell us.</p>
</div>
</section>
</div>
<div class="lower" id="main">
<section class="wrap touch">
<div class="form-card" id="card">
<form id="f" novalidate>
<fieldset class="topics">
<legend>What's it about?</legend>
<div class="opts">
""" + opts + f"""
</div>
</fieldset>

<fieldset class="fields" data-topic="question">
<div class="fld"><label for="c-text">Message</label><textarea id="c-text" class="in" name="text" rows="7" maxlength="3000" required></textarea></div>
<div class="fld"><label for="c-email">Your email</label><p class="hint" id="c-email-hint">So we can answer.</p>
<input id="c-email" class="in" name="email" type="email" maxlength="200" required aria-describedby="c-email-hint" autocomplete="email"></div>
</fieldset>

<fieldset class="fields" data-topic="idea" disabled>
<div class="fld"><label for="i-app">About</label><div class="sel"><select id="i-app" class="in" name="app" required>{app_options()}</select>{CHEVRON}</div></div>
<div class="fld"><label for="i-text">Your idea</label><textarea id="i-text" class="in" name="text" rows="7" maxlength="3000" required></textarea></div>
<div class="fld"><label for="i-email">Email{opt_word}</label><p class="hint" id="i-email-hint">If you'd like an answer.</p>
<input id="i-email" class="in" name="email" type="email" maxlength="200" aria-describedby="i-email-hint" autocomplete="email"></div>
</fieldset>

<fieldset class="fields" data-topic="region" disabled>
<div class="fld"><label for="r-region">Region or city</label><input id="r-region" class="in" name="region" maxlength="120" required placeholder="e.g. Lisbon, Portugal" autocomplete="off"></div>
<div class="fld"><label for="r-gyms">Gyms</label><p class="hint" id="r-gyms-hint">One per line: the gym's name, and its website if you know it.</p>
<textarea id="r-gyms" class="in" name="gyms" rows="6" maxlength="1500" required aria-describedby="r-gyms-hint" placeholder="Gym name, https://…"></textarea></div>
<div class="fld"><label for="r-email">Email{opt_word}</label><p class="hint" id="r-email-hint">Only to tell you when the region is added.</p>
<input id="r-email" class="in" name="email" type="email" maxlength="200" aria-describedby="r-email-hint" autocomplete="email"></div>
</fieldset>

<div class="hp" aria-hidden="true"><label>Website <input name="website" tabindex="-1" autocomplete="off"></label></div>
<p id="msg" role="alert"></p>
<div class="send-row">
<button class="btn" type="submit">Send</button>
<p><span id="keep">Kept for at most 12 months.</span> See the <a href="/privacy.html#forms">privacy policy</a>.</p>
</div>
</form>
<div class="done" id="done" role="status" hidden>
<h2 id="done-h" tabindex="-1"></h2>
<p id="done-p"></p>
<button class="btn-line" type="button" id="again">Send something else</button>
</div>
</div>
<aside class="aside">
<div><h2>We answer by email</h2><p>Leave your email if you'd like to hear back. For questions it's needed so we can reply.</p></div>
<div><h2>Missing gym?</h2><p>Pick "Request a region". Once added, it appears on your watch under Region › More regions.</p></div>
</aside>
</section>
{FOOT}</div>
""" + end(script))


# ---- the old form addresses: .htaccess sends them on; this page is the fallback if it doesn't ----

def forward(to):
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="robots" content="noindex">
<title>Get in touch · JustDoStuff</title>
<meta http-equiv="refresh" content="0; url={to}">
<link rel="canonical" href="{to}">
<script>location.replace("{to}" + location.search.replace(/^\\?/, "&").replace(/^&$/, ""));</script>
</head>
<body><p>This form moved to <a href="{to}">Get in touch</a>.</p></body>
</html>
"""


def write(rel, text):
    p = PUBLIC / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    print("wrote", p)


if __name__ == "__main__":
    write("index.html", home())
    for a in APPS:
        write(f'{a["slug"]}/index.html', app_page(a))
    write("contact/index.html", contact())
    write("idea/index.html", forward("/contact/?topic=idea"))
    write("justgoup/request-region/index.html", forward("/contact/?topic=region"))
