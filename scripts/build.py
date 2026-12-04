#!/usr/bin/env python3
"""Render the site into dist/ from content/*.json and copy static assets.

    python3 scripts/build.py            # SITE_URL=https://... adds canonical and share tags

Pages: the home page with every tool, one page per tool, an About page and 404.
Every word and every output line is in the HTML, so each page reads fully with
scripting off. The 3D layer is added on top by assets/js/scene.js.
"""
import json
import os
import shutil
from html import escape as e
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
S = json.loads((ROOT / "content/site.json").read_text(encoding="utf-8"))
EV = json.loads((ROOT / "content/evidence.json").read_text(encoding="utf-8"))
GH = f"https://github.com/{S['github']}"
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
       "font-src 'self'; base-uri 'none'; form-action 'none'")
ORDER = [(group["name"], tool) for group in S["groups"] for tool in group["tools"]]
NAMES = [tool for _, tool in ORDER]


def slug(text):
    return "-".join(text.lower().split())


def items(values, cls=""):
    attr = f' class="{cls}"' if cls else ""
    return f"<ul{attr}>" + "".join(f"<li>{e(v)}</li>" for v in values) + "</ul>"


def evidence_blob(names):
    data = {"tools": {t: EV["tools"][t]["data"] for t in names}, "order": list(names)}
    # "<" is escaped so no captured string can close the data block early.
    blob = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    return f'<script type="application/json" id="evidence">{blob}</script>'


def output_class(line):
    head = line.lstrip().split(" ", 1)[0].rstrip(":")
    if head in {"HIGH", "BROKEN", "FAILED", "OUT", "expected-blind"} or "refused" in line:
        return "bad"
    if head in {"MEDIUM", "WEAK", "UNCERTAIN"}:
        return "warn"
    if head in {"IN", "OK", "expected-seen"}:
        return "good"
    return ""


def output_block(name, ev):
    rows = [f'<span class="cmd">$ {e(c)}</span>' for c in ev["command"]]
    rows.append("")
    for line in ev["output"]:
        cls = output_class(line)
        rows.append(f'<span class="{cls}">{e(line)}</span>' if cls else e(line))
    source = f'Commit {ev["commit"]}' if ev["published"] else f'Version {ev["version"]}'
    return (f'<figure class="evidence"><figcaption>{e(ev["note"])} '
            f'<span class="meta">{e(source)}, captured {e(EV["captured"])}.</span></figcaption>'
            f'<pre><code>' + "\n".join(rows) + "</code></pre></figure>")


def head(root, path, title, description, extra=""):
    """root is the way back to the site folder from this page; path is the page's address within it."""
    site = os.environ.get("SITE_URL", "").rstrip("/")
    share = ""
    if site and path is not None:
        address = f"{site}/{'' if path == 'index.html' else path}"
        share = (f'<link rel="canonical" href="{e(address)}">\n<meta property="og:url" content="{e(address)}">\n'
                 f'<meta property="og:image" content="{e(site)}/assets/img/share.jpg">\n'
                 '<meta name="twitter:card" content="summary_large_image">')
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
<meta name="referrer" content="strict-origin-when-cross-origin">
<meta name="color-scheme" content="dark">
<meta name="theme-color" content="#0c0f11">
<meta property="og:type" content="website">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(description)}">
{share}{extra}
<link rel="icon" href="{root}assets/favicon.svg" type="image/svg+xml">
<link rel="preload" href="{root}assets/fonts/newsreader-latin-wght-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="{root}assets/fonts/instrument-sans-latin-wght-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{root}assets/css/main.css">
<script src="{root}assets/js/boot.js"></script>
<script type="module" src="{root}assets/js/app.js"></script>
</head>
"""


def bar(root, current=""):
    links = [("All tools", f"{root}index.html#tools", "tools"), ("About", f"{root}about.html", "about"),
             ("Contact", "#contact", "contact")]
    here = ' aria-current="page"'
    nav = "".join(f'<a href="{href}"{here if key == current else ""}>{label}</a>' for label, href, key in links)
    return f"""<a class="skip" href="#main">Skip to content</a>
<header class="bar">
  <a class="brand" href="{root}index.html">{e(S["name"])}</a>
  <nav aria-label="Main">{nav}</nav>
</header>
"""


def foot():
    contact = S["contact"]
    return f"""<footer id="contact" class="foot" aria-labelledby="h-contact">
  <div class="wrap">
    <h2 id="h-contact">{e(contact["heading"])}</h2>
    <p>{e(contact["text"])}</p>
    <p><a class="mail" href="mailto:{e(S["email"])}">{e(S["email"])}</a></p>
    <p><a class="repo" href="{GH}" rel="noopener">github.com/{e(S["github"])}</a></p>
    <p class="meta legal"><span>© {EV["captured"][:4]} {e(S["full_name"])}, {e(S["location"])}</span> <a href="#main">Back to top</a></p>
  </div>
</footer>
"""


def stage(root, mode, poster, alt, loading="", tool=""):
    """The 3D slot: a still picture that is always there, with the canvas laid over it."""
    waiting = (f'<img class="still waiting" src="{root}assets/img/{loading}.webp" width="960" height="720" alt="">'
               if loading else "")
    data = f' data-tool="{tool}"' if tool else ""
    return f"""<div class="stage" data-mode="{mode}"{data}>
  <div class="screen">
    <img class="still{' ready-still' if loading else ''}" src="{root}assets/img/{poster}.webp" width="960" height="720" alt="{e(alt)}" fetchpriority="high" decoding="async">{waiting}
    <canvas aria-hidden="true"></canvas>
  </div>
  <div class="switches">
    <button type="button" class="pause" hidden aria-pressed="false">Pause motion</button>
    <button type="button" class="view-3d" hidden>3D off</button>
  </div>
</div>"""


def card(number, group, name):
    t = S["tools"][name]
    return f"""<li class="card" data-group="{slug(group)}">
  <a href="tools/{name}.html">
    <img class="shot shot-{name}" src="assets/img/{name}.webp" width="960" height="720" alt="" loading="lazy" decoding="async">
    <span class="body">
      <span class="kicker"><span class="num">{number:02d}</span> {e(t["area"])}</span>
      <span class="name">{e(name)}</span>
      <span class="question">{e(t["question"])}</span>
      <span class="stack">{e(" · ".join(t["built"]))}</span>
    </span>
  </a>
</li>"""


def home():
    h, index = S["hero"], S["index"]
    cards = "".join(card(n, group, name) for n, (group, name) in enumerate(ORDER, 1))
    filters = '<button type="button" data-filter="" aria-pressed="true">All</button>' + "".join(
        f'<button type="button" data-filter="{slug(g["name"])}" aria-pressed="false">{e(g["name"])}</button>'
        for g in S["groups"])
    still = stage("", "home", "cut", "A block cut open like an engineering section view, showing eight small mechanisms in compartments.",
                  loading="sealed")
    return head("", "index.html", S["title"], S["description"]) + f"""<body class="home">
{bar("")}<main id="main">
<section class="hero wrap split" aria-labelledby="h-top">
  <div class="intro">
    <p class="kicker">{e(h["kicker"])}</p>
    <h1 id="h-top">{e(h["heading"])}</h1>
    <p class="lede">{e(h["lede"])}</p>
    <p class="actions"><a class="button primary" href="#tools">{e(h["primary"])}</a><a class="button" href="about.html">{e(h["secondary"])}</a></p>
    <p class="meta hint">{e(h["hint"])}</p>
  </div>
  {still}
</section>
<section class="wrap tools" id="tools" aria-labelledby="h-tools">
  <div class="tools-head">
    <h2 id="h-tools">{e(index["heading"])}</h2>
    <p>{e(index["text"])}</p>
    <div class="filters" role="group" aria-label="Show tools by area" hidden>{filters}</div>
    <p class="count meta" role="status"></p>
  </div>
  <ol class="cards">{cards}</ol>
</section>
</main>
{foot()}{evidence_blob(NAMES)}
</body>
</html>
"""


def tool_page(position):
    group, name = ORDER[position]
    t, ev = S["tools"][name], EV["tools"][name]
    previous, following = NAMES[position - 1], NAMES[(position + 1) % len(NAMES)]
    run = "\n".join(f'<span class="cmd">$ </span>{e(c)}' for c in t["run"])
    note = f'<p class="meta">{e(t["run_note"])}</p>' if t.get("run_note") else ""
    title = f"{name}: {t['question']} · {S['name']}"
    still = stage("../", "tool", name, "Schematic of " + name + ". " + t["view"], tool=name)
    return head("../", f"tools/{name}.html", title, t["does"]) + f"""<body class="tool" data-tool="{name}">
{bar("../")}<main id="main">
<article class="wrap split detail" aria-labelledby="h-top">
  <header class="intro">
    <p class="crumbs meta"><a href="../index.html#tools">All tools</a> <span aria-hidden="true">/</span> {e(group)}</p>
    <p class="kicker"><span class="num">{position + 1:02d}</span> {e(t["area"])}</p>
    <h1 id="h-top">{e(name)}</h1>
    <p class="question">{e(t["question"])}</p>
  </header>
  {still}
  <div class="body">
    <p class="lede">{e(t["why"])}</p>
    <h2>What it does</h2>
    <p>{e(t["does"])}</p>
    <p class="view"><span>In the drawing</span> {e(t["view"])}</p>
    <h2>What it printed</h2>
    {output_block(name, ev)}
    <h2>What it cannot tell you</h2>
    <p class="limit">{e(t["limit"])}</p>
    {items(t["limits"], "limits")}
    <h2>Run it</h2>
    <p>{e(t["needs"])}</p>
    <pre class="run"><code>{run}</code></pre>
    {note}
    {items(t["built"], "chips")}
    <p class="actions"><a class="button primary" href="{GH}/{name}" rel="noopener">Source of {e(name)} on GitHub</a></p>
  </div>
</article>
<nav class="wrap pager" aria-label="More tools">
  <a href="{previous}.html" rel="prev"><span class="meta">Previous</span> <b>{e(previous)}</b></a>
  <a href="../index.html#tools" class="all">All tools</a>
  <a href="{following}.html" rel="next"><span class="meta">Next</span> <b>{e(following)}</b></a>
</nav>
</main>
{foot()}{evidence_blob([name])}
</body>
</html>
"""


def version_row(name, ev):
    """Link a commit only when it exists on GitHub; otherwise name the version."""
    if ev["published"]:
        return (f'<li><a href="{GH}/{name}/commit/{e(ev["commit"])}" rel="noopener">{e(name)} '
                f'<code>{e(ev["commit"])}</code></a></li>')
    return f'<li>{e(name)} <code>{e(ev["version"])}</code></li>'


def about_page():
    about, method = S["about"], S["method"]
    work = "".join(f'<li><h3>{e(w["name"])}</h3><p>{e(w["text"])}</p></li>' for w in about["work"])
    education = "".join(f'<li><b>{e(x["title"])}</b><span>{e(x["detail"])}</span></li>' for x in about["education"])
    certificates = []
    for c in about["certifications"]:
        name = (f'<a href="{e(c["url"])}" rel="noopener">{e(c["name"])}</a>' if c.get("url") else e(c["name"]))
        certificates.append(f'<li><b>{name}</b><span>{e(c["by"])}, {e(c["when"])}</span></li>')
    skills = "".join(f'<div><h3>{e(s["name"])}</h3>{items(s["items"], "chips")}</div>' for s in about["skills"])
    commits = "".join(version_row(t, EV["tools"][t]) for t in NAMES)
    captured_at = "at these commits" if all(EV["tools"][t]["published"] for t in NAMES) else "from these versions"
    description = f"{S['full_name']}: what I work on, education, certifications and skills."
    story = "".join(f"<p>{e(p)}</p>" for p in about["story"])
    return head("", "about.html", f"About · {S['full_name']}", description) + f"""<body class="about">
{bar("", "about")}<main id="main">
<article class="wrap page" aria-labelledby="h-top">
  <h1 id="h-top">{e(about["heading"])}</h1>
  <p class="lede">{e(about["lead"])}</p>
  {story}
  <section aria-labelledby="h-work">
    <h2 id="h-work">{e(about["work_heading"])}</h2>
    <ul class="work">{work}</ul>
    <p class="actions"><a class="button primary" href="index.html#tools">All tools</a></p>
  </section>
  <section aria-labelledby="h-education">
    <h2 id="h-education">Education</h2>
    <ul class="record">{education}</ul>
  </section>
  <section aria-labelledby="h-certificates">
    <h2 id="h-certificates">Certifications</h2>
    <ul class="record">{"".join(certificates)}</ul>
  </section>
  <section aria-labelledby="h-skills">
    <h2 id="h-skills">Skills</h2>
    <div class="skills">{skills}</div>
  </section>
  <section id="method" aria-labelledby="h-method">
    <h2 id="h-method">{e(method["heading"])}</h2>
    <p>{e(method["text"])}</p>
    <pre><code><span class="cmd">$ </span>python scripts/capture.py --tools path/to/clones</code></pre>
    <p>Captured {e(EV["captured"])} {captured_at}:</p>
    <ul class="commits">{commits}</ul>
  </section>
</article>
</main>
{foot()}</body>
</html>
"""


def not_found():
    """GitHub Pages serves 404.html for any missing address, so its links start from the site's folder."""
    root = urlsplit(os.environ.get("SITE_URL", "")).path.rstrip("/") + "/" if os.environ.get("SITE_URL") else ""
    tools = "".join(f'<li><a href="{e(root)}tools/{t}.html"><b>{e(t)}</b> <span>{e(S["tools"][t]["question"])}</span></a></li>'
                    for t in NAMES)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Page not found · {e(S["name"])}</title>
<meta name="robots" content="noindex">
<meta name="color-scheme" content="dark">
<link rel="icon" href="{e(root)}assets/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="{e(root)}assets/css/main.css">
</head>
<body class="missing">
<header class="bar"><a class="brand" href="{e(root)}index.html">{e(S["name"])}</a></header>
<main id="main">
<div class="wrap page">
    <h1>Page not found</h1>
    <p>Nothing is published at this address. The tools are listed below.</p>
    <ol class="toc">{tools}</ol>
    <p class="actions"><a class="button primary" href="{e(root)}index.html">Go to the start</a></p>
</div>
</main>
</body>
</html>
"""


def transitions():
    """Name each drawing once on each page so the browser can carry it from the card to the tool page."""
    rules = [f".shot-{t},body[data-tool=\"{t}\"] .screen{{view-transition-name:shot-{t}}}" for t in NAMES]
    return "\n@media (prefers-reduced-motion:no-preference){\n" + "\n".join(rules) + "\n}\n"


def main():
    missing = [t for t in NAMES if t not in EV["tools"] or t not in S["tools"]]
    if missing:
        raise SystemExit(f"missing content or evidence for: {missing}")
    unpublished = [t for t, ev in EV["tools"].items() if not ev["published"]]
    if unpublished and os.environ.get("RELEASE"):
        raise SystemExit("not releasing: the site describes code that is not on GitHub yet ("
                         + ", ".join(sorted(unpublished)) + "). Push those repositories, then run capture.py again.")
    shutil.rmtree(DIST, ignore_errors=True)  # never publish files left over from an earlier build
    for sub in ("assets/css", "assets/js", "assets/fonts", "assets/img", "assets/licences", "tools"):
        (DIST / sub).mkdir(parents=True, exist_ok=True)
    pages = {"index.html": home(), "about.html": about_page(),
             **{f"tools/{name}.html": tool_page(i) for i, name in enumerate(NAMES)}}
    for path, text in pages.items():
        (DIST / path).write_text(text, encoding="utf-8")
    (DIST / "404.html").write_text(not_found(), encoding="utf-8")
    (DIST / "assets/css/main.css").write_text(
        (ROOT / "src/main.css").read_text(encoding="utf-8") + transitions(), encoding="utf-8")
    shutil.copy(ROOT / "src/boot.js", DIST / "assets/js/boot.js")
    shutil.copy(ROOT / "src/favicon.svg", DIST / "assets/favicon.svg")
    for folder, out in (("src/fonts", "assets/fonts"), ("src/posters", "assets/img"), ("src/licences", "assets/licences")):
        for f in sorted((ROOT / folder).glob("*")):
            shutil.copy(f, DIST / out / f.name)
    site = os.environ.get("SITE_URL", "").rstrip("/")
    if site:
        addresses = "".join(f"<url><loc>{e(site)}/{'' if p == 'index.html' else p}</loc></url>" for p in pages)
        (DIST / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                                          f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{addresses}</urlset>\n',
                                          encoding="utf-8")
    (DIST / ".nojekyll").write_text("")
    print(f"built {len(pages) + 1} pages in {DIST.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
