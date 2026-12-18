"""Makes the site's error pages, web/public/errors/<code>.html.

Apache shows them through ErrorDocument in web/public/.htaccess, in place of the
hosting's own pages. They can be served at any address, so every link is absolute.
Run: python3 web/make_errors.py
"""
from pathlib import Path

OUT = Path(__file__).parent / "public" / "errors"

# code: (short title, what happened, what to do)
PAGES = {
    400: ("Bad request", "Your browser sent something this site couldn't read.",
          "Try reloading the page, or go back and try again."),
    401: ("Sign in needed", "This page is only for someone who is signed in.",
          "Open your dashboards from the JustDashboards app (… menu, My dashboards on the web) to sign in again."),
    403: ("Not allowed", "This address exists, but it isn't meant to be opened in a browser.",
          "If a link on this site brought you here, please tell us."),
    404: ("Page not found", "There's nothing at this address. It may have moved, or the link has a typo.",
          "Start from the home page, or pick an app below."),
    500: ("Something broke", "The site hit an error while making this page. It's our fault, not yours.",
          "Try again in a minute. If it keeps happening, please tell us."),
    503: ("Back soon", "The site is busy or being updated right now.",
          "Try again in a few minutes."),
}

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>{title} · JustDoStuff</title>
<link rel="icon" href="/favicon-32.png" sizes="32x32" type="image/png">
<link rel="icon" href="/logo.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<!-- Made by web/make_errors.py. Shown by ErrorDocument in /.htaccess. -->
<style>
  :root {{ color-scheme: light dark; --fg: #1d1d1f; --muted: #6e6e73; --bg: #fafafa; --card: #fff; --line: #e5e5ea; --c: #7048e8;
          --up: #e8590c; --higher: #2f9e44; --further: #1c7ed6; }}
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
  .hero {{ display: flex; gap: 32px; align-items: center; margin: 40px 0 40px; padding-bottom: 40px; border-bottom: 4px solid var(--c); }}
  .hero img {{ width: 120px; height: 120px; flex: none; }}
  .code {{ color: var(--c); font-weight: 600; font-size: 15px; text-transform: uppercase; letter-spacing: 0.06em; }}
  h1 {{ font-size: clamp(36px, 6vw, 56px); line-height: 1.05; margin: 4px 0 12px; letter-spacing: -0.02em; }}
  .tagline {{ font-size: 21px; color: var(--muted); margin: 0; }}
  .tagline code {{ font-size: 0.85em; color: var(--fg); word-break: break-all; }}
  .next {{ margin: 0 0 20px; }}
  .links {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 16px; }}
  .links a {{ display: block; text-decoration: none; background: var(--card); border: 1px solid var(--line); border-top: 4px solid var(--l);
             border-radius: 14px; padding: 16px 20px; transition: transform .18s ease, box-shadow .18s ease; }}
  .links a:hover, .links a:focus-visible {{ transform: scale(1.03); box-shadow: 0 10px 28px rgba(0,0,0,.16); }}
  .links strong {{ display: block; font-size: 18px; }}
  .links span {{ color: var(--muted); font-size: 15px; }}
  footer {{ margin-top: 56px; padding-top: 20px; border-top: 1px solid var(--line); color: var(--muted); font-size: 14px; display: flex; gap: 16px; flex-wrap: wrap; }}
  @media (max-width: 600px) {{ .hero {{ flex-direction: column; align-items: flex-start; gap: 20px; }} .hero img {{ width: 88px; height: 88px; }} }}
</style>
</head>
<body>
<main>
  <nav class="top">
    <a class="back" href="/">← JustDoStuff</a>
    <span class="menu"><a href="/contact/?topic=idea">Submit an idea</a><a href="/contact/">Contact</a></span>
  </nav>
  <section class="hero">
    <img src="/logo.svg" alt="">
    <div>
      <div class="code">Error {code}</div>
      <h1>{title}</h1>
      <p class="tagline" id="what">{what}</p>
    </div>
  </section>

  <p class="next">{todo}</p>
  <nav class="links">
    <a href="/" style="--l: var(--c)"><strong>JustDoStuff</strong><span>Home page, all apps</span></a>
    <a href="/justdashboards/" style="--l: var(--c)"><strong>JustDashboards</strong><span>The free companion app</span></a>
    <a href="/justgoup/" style="--l: var(--up)"><strong>JustGoUp</strong><span>Bouldering</span></a>
    <a href="/d/" style="--l: var(--further)"><strong>My dashboards</strong><span>Your synced sessions</span></a>
  </nav>

  <footer>
    <span>© JustDoStuff</span>
    <a href="/">All apps</a>
    <a href="/privacy.html">Privacy policy</a>
    <a href="/contact/?topic=idea">Submit an idea</a>
    <a href="/contact/">Contact</a>
  </footer>
</main>{script}
</body>
</html>
"""

# On the 404 page, name the address that wasn't found (as text, never as HTML).
SCRIPT_404 = """
<script>
  (function () {
    var p = location.pathname + location.search;
    if (p.length > 1 && p.length < 200) {
      var w = document.getElementById("what"), c = document.createElement("code");
      try { c.textContent = decodeURI(p); } catch (e) { c.textContent = p; }
      w.textContent = "There's nothing at ";
      w.appendChild(c);
      w.appendChild(document.createTextNode(". It may have moved, or the link has a typo."));
    }
  })();
</script>"""


def main():
    OUT.mkdir(exist_ok=True)
    for code, (title, what, todo) in PAGES.items():
        html = PAGE.format(code=code, title=title, what=what, todo=todo,
                           script=SCRIPT_404 if code == 404 else "")
        (OUT / f"{code}.html").write_text(html, encoding="utf-8")
        print("wrote", OUT / f"{code}.html")


if __name__ == "__main__":
    main()
