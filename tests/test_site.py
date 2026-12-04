#!/usr/bin/env python3
"""Release gates for the built site, run in headless Chromium.

    npm run build && python3 tests/test_site.py
    npm run build && python3 tests/test_site.py --static   # content and link checks only, no browser

The full run needs Playwright with Chromium. Set AXE=/path/to/axe.min.js to include the accessibility pass. Prints every check;
exits non-zero if any fails. Frame rate is not measured: headless Chromium draws in
software, so it says nothing about a real device.
"""
import functools
import html
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from urllib.parse import urljoin, urlsplit

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
EV = json.loads((ROOT / "content/evidence.json").read_text(encoding="utf-8"))
S = json.loads((ROOT / "content/site.json").read_text(encoding="utf-8"))
TOOLS = [t for g in S["groups"] for t in g["tools"]]
PAGES = ["index.html", "about.html"] + [f"tools/{t}.html" for t in TOOLS]
GL = ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
SIZES = [(320, 568), (390, 844), (768, 1024), (834, 1194), (1024, 768), (1280, 800), (1440, 900), (1920, 1080), (844, 390)]
failures, passes, notes = [], [], {}


def check(name, ok, detail=""):
    (passes if ok else failures).append(name)
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def release_checks():
    """A commit may be linked, or the site released, only when that commit is on GitHub."""
    about = (DIST / "about.html").read_text(encoding="utf-8")
    wrong = [t for t, ev in EV["tools"].items() if (f"/{t}/commit/{ev['commit']}" in about) != ev["published"]]
    check("release: commits are linked only when published", not wrong, str(wrong))
    waiting = [t for t, ev in EV["tools"].items() if not ev["published"]]
    with tempfile.TemporaryDirectory() as td:
        copy = Path(td) / "site"
        shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns("node_modules", "dist", ".git"))
        evidence = json.loads((copy / "content/evidence.json").read_text(encoding="utf-8"))
        for published, expect in ((False, False), (True, True)):
            for entry in evidence["tools"].values():
                entry["published"] = published
            (copy / "content/evidence.json").write_text(json.dumps(evidence), encoding="utf-8")
            run = subprocess.run([sys.executable, "scripts/build.py"], cwd=copy, capture_output=True, text=True,
                                 env=dict(os.environ, RELEASE="1"))
            check(f"release: build with published={published} {'passes' if expect else 'is refused'}",
                  (run.returncode == 0) == expect, run.stderr.strip()[-160:])
    if waiting:
        print("NOTE not ready to publish, tool code is not on GitHub yet:", ", ".join(waiting))


def link_checks():
    """With a public address set, links and share tags must start from the published folder."""
    under = subprocess.run([sys.executable, "-c",
        "import sys; sys.path.insert(0, 'scripts'); import build; print(build.not_found()); print(build.about_page()); print(build.tool_page(0))"],
        cwd=ROOT, capture_output=True, text=True, env=dict(os.environ, SITE_URL="https://example.test/portfolio", PYTHONDONTWRITEBYTECODE="1"))
    check("404: links start from the published folder", 'href="/portfolio/assets/css/main.css"' in under.stdout
          and 'href="/portfolio/tools/ramnesia.html"' in under.stdout, under.stderr[-200:])
    check("share tags: each page names its own address",
          'rel="canonical" href="https://example.test/portfolio/about.html"' in under.stdout
          and 'rel="canonical" href="https://example.test/portfolio/tools/mcp-lantern.html"' in under.stdout, under.stderr[-200:])


def report():
    print(f"\n{len(passes)} passed, {len(failures)} failed")
    for name in failures:
        print("  FAILED:", name)
    sys.exit(1 if failures else 0)


def serve():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(DIST)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}/"


def watch(page, base):
    seen = {"errors": [], "failed": [], "external": [], "requests": [], "csp": []}
    page.on("console", lambda m: m.type == "error" and seen["errors"].append(m.text[:160]))
    page.on("pageerror", lambda e: seen["errors"].append(str(e)[:160]))
    page.on("requestfailed", lambda r: "ERR_ABORTED" not in (r.failure or "") and seen["failed"].append(r.url))
    page.on("response", lambda r: r.status >= 400 and seen["failed"].append(f"{r.status} {r.url}"))

    def request(r):
        seen["requests"].append(r.url)
        if not r.url.startswith((base, "data:")):
            seen["external"].append(r.url)
    page.on("request", request)
    page.expose_function("__violation", lambda text: seen["csp"].append(text))
    page.add_init_script("addEventListener('securitypolicyviolation',e=>window.__violation(e.violatedDirective+' '+e.blockedURI))")
    return seen


# State the 3D choice, so these checks do not depend on how the test machine draws.
CHOSE_3D = "try{if(localStorage.getItem('maak-3d')===null)localStorage.setItem('maak-3d','on')}catch(e){}"
PRESSED = "document.querySelector('.pause').getAttribute('aria-pressed') === 'true'"
OVERFLOW = "document.documentElement.scrollWidth - innerWidth"


def clean(label, page, seen):
    check(f"{label}: no console errors", not seen["errors"], "; ".join(seen["errors"][:3]))
    check(f"{label}: no failed requests", not seen["failed"], "; ".join(seen["failed"][:3]))
    check(f"{label}: no third-party requests", not seen["external"], "; ".join(seen["external"][:3]))
    check(f"{label}: no policy violations", not seen["csp"], "; ".join(seen["csp"][:3]))


def ready(page):
    page.wait_for_selector("html.scene-ready", timeout=60000)


def visible_text(source):
    return html.unescape(re.sub(r"<script.*?</script>|<[^>]+>", " ", source, flags=re.S))


def note_checks():
    """The sentence beside the tracecheck output must describe the machine that output came from."""
    t = EV["tools"]["tracecheck"]
    out = "\n".join(t["output"])
    claims_daemon = "with an audit daemon" in t["note"]
    check("tracecheck note matches its output about the audit daemon", not ("daemon pid: 0" in out and claims_daemon), t["note"][:90])


def static_checks():
    sources = {p: (DIST / p).read_text(encoding="utf-8") for p in PAGES + ["404.html"]}
    for tool, ev in EV["tools"].items():
        text = visible_text(sources[f"tools/{tool}.html"])
        missing = [line for line in ev["output"] if line.strip() and line.strip() not in text]
        check(f"content: {tool} output is on its page unchanged", not missing, str(missing[:2]))
    everything = "".join(p.read_text(encoding="utf-8", errors="ignore") for p in DIST.rglob("*")
                         if p.suffix in {".html", ".css", ".js", ".svg", ".txt", ".xml"})
    bad = re.findall(r"Your Name|you@domain|your-handle|lorem ipsum|TODO|FIXME|Ak00017|m44k777|m11k\.08k7(?!3@)", everything, re.I)
    check("content: no placeholders or retired handles", not bad, str(bad[:4]))
    # Facts that were once published wrongly must stay out.
    words = " ".join(visible_text(s) for s in sources.values())
    wrong = re.findall(r"Saudi|Thermo|Mechanical|KFUPM|B\.E\.|M\.Sc", words)
    check("content: no retired education or location facts", not wrong, str(wrong[:4]))
    about = visible_text(sources["about.html"])
    check("content: About states the degree and the plan",
          all(s in about for s in ("B.Tech", "Cyber Security", "SRM Institute", "Planned", "India")))
    # Captured tool output may name AI providers (the tools analyse them); the site itself must not.
    own = re.sub(r'<script type="application/json".*?</script>|<pre>.*?</pre>', "", everything, flags=re.S)
    marks = re.findall(r"claude|anthropic|chatgpt|generated (?:by|with)|made with", own, re.I)
    check("content: no generator or assistant branding outside captured output", not marks, str(marks[:4]))
    broken = []
    # A build with a public address starts the 404 page's links at the published folder.
    folder = re.search(r'href="([^"]*)assets/css/main\.css"', sources["404.html"]).group(1)
    for path, source in sources.items():
        for link in re.findall(r'(?:href|src)="([^"]+)"', source):
            if re.match(r"[a-z]+:", link):
                continue
            if path == "404.html" and folder and link.startswith(folder):
                link = link[len(folder):]
            parts = urlsplit(urljoin(f"http://site/{path}", link))
            target = parts.path.lstrip("/") or "index.html"
            if not (DIST / target).is_file():
                broken.append(f"{path} -> {link}")
            elif parts.fragment and f'id="{parts.fragment}"' not in (DIST / target).read_text(encoding="utf-8"):
                broken.append(f"{path} -> {link} (no such anchor)")
    check("content: every local link and asset exists", not broken, str(broken[:4]))
    titles = [re.search(r"<title>(.*?)</title>", s).group(1) for s in sources.values()]
    check("content: every page has its own title", len(set(titles)) == len(titles))
    headings = {p: len(re.findall(r"<h1[ >]", s)) for p, s in sources.items()}
    check("content: one main heading per page", set(headings.values()) == {1}, str(headings))
    notes["dist_bytes"] = sum(p.stat().st_size for p in DIST.rglob("*") if p.is_file())


FOCUS = """(()=>{const a=document.activeElement; if(!a||a===document.body) return null;
  const r=a.getClientRects()[0]||a.getBoundingClientRect(),
        y=Math.min(innerHeight-1,Math.max(1,r.top+Math.min(r.height/2,40))), hit=document.elementFromPoint(r.left+r.width/2, y);
  return {k:(a.getAttribute('href')||'')+' '+a.textContent.trim().slice(0,30), ring:getComputedStyle(a).outlineStyle!=='none',
          on:!!hit&&(a===hit||a.contains(hit))}})()"""


def tab_through(page, key):
    """Walk the focus order; allow up to 3 s for smooth scrolling to bring each stop into view."""
    order, problems = [], []
    for _ in range(60):
        info = page.evaluate(FOCUS)
        if info is None:
            break
        for _ in range(30):
            if info["on"]:
                break
            page.wait_for_timeout(100)
            info = page.evaluate(FOCUS)
        order.append(info["k"])
        if not (info["ring"] and info["on"]):
            problems.append(info["k"])
        page.keyboard.press(key)
        page.wait_for_timeout(60)
    return order, problems


def main():
    note_checks()
    static_checks()
    release_checks()
    if "--static" in sys.argv:
        link_checks()
        report()
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    from playwright.sync_api import sync_playwright
    server, base = serve()
    axe = Path(os.environ["AXE"]).read_text(encoding="utf-8") if os.environ.get("AXE") else None
    with sync_playwright() as p:
        browser = p.chromium.launch(args=GL)

        # 1. Every size: home and one tool page with 3D, then every page for layout.
        for w, h in SIZES:
            label = f"{w}x{h}"
            beside = w >= 1100 or (w >= 760 and w > h)
            for path in ("index.html", "tools/ruleglass.html"):
                tag = f"{label} {'home' if path == 'index.html' else 'tool'}"
                ctx = browser.new_context(viewport={"width": w, "height": h})
                ctx.add_init_script(CHOSE_3D)
                page = ctx.new_page()
                seen = watch(page, base)
                page.add_init_script("""window.__cls=0;window.__lcp=0;
                  new PerformanceObserver(l=>{for(const e of l.getEntries()) if(!e.hadRecentInput) __cls+=e.value}).observe({type:'layout-shift',buffered:true});
                  new PerformanceObserver(l=>{for(const e of l.getEntries()) __lcp=e.startTime}).observe({type:'largest-contentful-paint',buffered:true});""")
                page.goto(base + path)
                ready(page)
                page.wait_for_timeout(1500)
                lcp = page.evaluate("__lcp")
                first = page.evaluate("performance.getEntriesByType('resource').reduce((n,r)=>n+r.encodedBodySize,0)+performance.getEntriesByType('navigation')[0].encodedBodySize")
                inview = page.evaluate("""s => { const r = document.querySelector(s).getBoundingClientRect();
                    return r.top >= 0 && r.bottom <= innerHeight }""", "h1")
                check(f"{tag}: headline in first view", inview)
                if path == "index.html" and (w, h) != (320, 568):
                    check(f"{tag}: main button in first view", page.evaluate(
                        "(()=>{const r=document.querySelector('.button.primary').getBoundingClientRect();return r.top>=0&&r.bottom<=innerHeight})()"))
                screen, intro = page.evaluate("""['.screen', '.intro'].map(s => { const r = document.querySelector(s).getBoundingClientRect();
                    return [r.left, r.top, r.width, r.height] })""")
                if beside:
                    check(f"{tag}: drawing beside the text", screen[0] >= intro[0] + intro[2] - 1, f"drawing at x={screen[0]:.0f}")
                else:
                    check(f"{tag}: drawing below the heading", screen[1] >= intro[1] + intro[3] - 1, f"drawing at y={screen[1]:.0f}")
                check(f"{tag}: drawing has a usable size", screen[2] >= 270 and screen[3] >= 200, f"{screen[2]:.0f}x{screen[3]:.0f}")
                page.evaluate("document.querySelector('.screen').scrollIntoView({block:'center', behavior:'instant'})")
                page.wait_for_timeout(1500)
                canvas = page.evaluate("(()=>{const c=document.querySelector('canvas'),r=c.getBoundingClientRect(),s=document.querySelector('.screen').getBoundingClientRect();return [r.width-s.width,r.height-s.height,+c.dataset.calls||0,getComputedStyle(c).opacity]})()")
                check(f"{tag}: canvas fills the drawing", abs(canvas[0]) < 1 and abs(canvas[1]) < 1 and canvas[3] == "1", str(canvas))
                check(f"{tag}: under 100 draw calls", 0 < canvas[2] < 100, f"{canvas[2]}")
                if path != "index.html" and beside:
                    page.evaluate("scrollTo({top: 700, behavior: 'instant'})")
                    page.wait_for_timeout(300)
                    top = page.evaluate("document.querySelector('.screen').getBoundingClientRect().top")
                    check(f"{tag}: drawing stays beside the text while reading", 0 <= top < 150, f"{top:.0f}px")
                cls = page.evaluate("__cls")
                check(f"{tag}: layout shift under 0.05", cls < 0.05, f"{cls:.4f}")
                check(f"{tag}: first view under 3 MB", first < 3_000_000, f"{first/1024:.0f} KB uncompressed on local server")
                notes[tag] = {"lcp_ms": round(lcp), "cls": round(cls, 4), "first_view_kb": round(first / 1024)}
                clean(tag, page, seen)
                ctx.close()
            ctx = browser.new_context(viewport={"width": w, "height": h}, reduced_motion="reduce")
            page = ctx.new_page()
            seen = watch(page, base)
            wide, hidden = [], []
            for path in PAGES + ["404.html"]:
                page.goto(base + path)
                if page.evaluate(OVERFLOW) > 0:
                    wide.append(f"{path} {page.evaluate(OVERFLOW)}px")
                if not page.evaluate("(()=>{const r=document.querySelector('h1').getBoundingClientRect();return r.top>=0&&r.bottom<=innerHeight})()"):
                    hidden.append(path)
            check(f"{label}: no sideways scroll on any page", not wide, str(wide[:3]))
            check(f"{label}: every page shows its heading first", not hidden, str(hidden[:3]))
            clean(f"{label} all pages", page, seen)
            ctx.close()

        # Every tool page starts its drawing without errors.
        ctx = browser.new_context(viewport={"width": 1280, "height": 800})
        ctx.add_init_script(CHOSE_3D)
        page = ctx.new_page()
        seen = watch(page, base)
        for tool in TOOLS:
            page.goto(base + f"tools/{tool}.html")
            ready(page)
            page.wait_for_timeout(700)
            calls = int(page.evaluate("document.querySelector('canvas').dataset.calls || 0"))
            check(f"{tool}: drawing runs, under 100 draw calls", 0 < calls < 100, f"{calls}")
        clean("every drawing", page, seen)
        ctx.close()

        # 2. Scripting off.
        for w, h in [(390, 844), (1440, 900)]:
            ctx = browser.new_context(viewport={"width": w, "height": h}, java_script_enabled=False)
            page = ctx.new_page()
            seen = watch(page, base)
            page.goto(base + "index.html")
            check(f"no-JS {w}: all eight tools listed", page.locator(".card a").count() == 8 and all(page.is_visible(f".card a[href='tools/{t}.html']") for t in TOOLS))
            check(f"no-JS {w}: headline and email visible", page.is_visible("h1") and page.is_visible(".mail"))
            check(f"no-JS {w}: still picture shown, canvas hidden", page.is_visible(".screen .ready-still") and not page.is_visible("canvas"))
            check(f"no-JS {w}: no dead buttons", page.locator("button:visible").count() == 0)
            check(f"no-JS {w}: navigation visible", page.locator(".bar nav a:visible").count() == 3)
            page.click(".card a[href='tools/ruleglass.html']")
            body = page.inner_text("body")
            check(f"no-JS {w}: a card opens its page with the output", "UNCERTAIN" in body and "pip install" in body)
            check(f"no-JS {w}: no sideways scroll", page.evaluate(OVERFLOW) <= 0)
            ctx.close()

        # 3. Reduced motion: calm by default, 3D only on request.
        ctx = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
        page = ctx.new_page()
        seen = watch(page, base)
        page.goto(base + "index.html")
        page.wait_for_timeout(1200)
        check("reduced motion: 3D bundle not downloaded", not any(u.endswith("scene.js") for u in seen["requests"]))
        check("reduced motion: still picture shown", page.is_visible(".screen .ready-still") and not page.is_visible("canvas"))
        check("reduced motion: nothing animating", page.evaluate("document.getAnimations().length") == 0)
        for y in range(0, 6000, 400):
            page.evaluate("y => scrollTo({top: y, behavior: 'instant'})", y)
            page.wait_for_timeout(80)
        page.wait_for_timeout(600)
        check("reduced motion: every picture loads", page.evaluate("[...document.images].filter(i => i.offsetParent).every(i => i.complete && i.naturalWidth > 0)"))
        page.evaluate("scrollTo({top: 0, behavior: 'instant'})")
        page.click(".view-3d")
        ready(page)
        check("reduced motion: visitor can turn 3D on", page.is_visible("canvas"))
        page.reload()
        ready(page)
        check("reduced motion: choice remembered", page.evaluate("document.documentElement.classList.contains('has-3d')"))
        page.add_init_script("addEventListener('pagereveal', e => { window.__carried = !!e.viewTransition })")
        page.click(".card a[href='tools/lockdiff.html']")
        page.wait_for_url("**/tools/lockdiff.html")
        page.wait_for_timeout(500)
        check("reduced motion: pages change without animation", page.evaluate("window.__carried === false"))
        clean("reduced motion", page, seen)
        ctx.close()

        # 4. Filters, moving between pages and picking from the block.
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        ctx.add_init_script(CHOSE_3D)
        page = ctx.new_page()
        seen = watch(page, base)
        page.goto(base + "index.html")
        ready(page)
        for group in S["groups"]:
            page.click(f".filters button:has-text('{group['name']}')")
            shown = page.evaluate("[...document.querySelectorAll('.card:not([hidden]) .name')].map(n => n.textContent)")
            check(f"filter {group['name']}: shows its tools only", shown == group["tools"], str(shown))
            check(f"filter {group['name']}: state and count announced",
                  page.get_attribute(f".filters button:has-text('{group['name']}')", "aria-pressed") == "true"
                  and page.locator(".filters button[aria-pressed='true']").count() == 1
                  and page.inner_text(".count") == f"Showing {len(group['tools'])} of 8 tools")
        page.click(".filters button[data-filter='']")
        check("filter All: shows eight again", page.locator(".card:visible").count() == 8 and page.inner_text(".count") == "")
        page.evaluate("scrollTo({top: 0, behavior: 'instant'})")
        page.wait_for_timeout(5000)  # the block finishes opening
        box = page.locator("canvas").bounding_box()
        found = {}
        for iy in range(2, 19):
            for ix in range(1, 24):
                x, y = box["x"] + box["width"] * ix / 24, box["y"] + box["height"] * iy / 20
                if y > 890:
                    continue
                page.mouse.move(x, y)
                if page.evaluate("document.querySelector('.screen').classList.contains('pickable')"):
                    found.setdefault((ix, iy), (x, y))
        check("block: compartments respond to the pointer", len(found) >= 8, f"{len(found)} sample points")
        reached = set()
        points = list(found.values())
        for x, y in points[:: max(1, len(points) // 40)]:
            page.goto(base + "index.html")
            ready(page)
            page.wait_for_timeout(3600)
            page.mouse.move(x, y)
            page.wait_for_timeout(60)
            page.mouse.click(x, y)
            try:
                page.wait_for_url(re.compile(r"/tools/"), timeout=6000)
                reached.add(re.search(r"tools/([a-z-]+)\.html", page.url).group(1))
            except PlaywrightTimeout:
                pass    # that point stopped being over a compartment as the view swayed
            if len(reached) == 8:
                break
        check("block: every compartment opens its own tool", reached == set(TOOLS), f"reached {sorted(reached)}")
        page.add_init_script("addEventListener('pagereveal', e => { window.__carried = !!e.viewTransition })")
        page.goto(base + "index.html")
        page.wait_for_timeout(600)
        page.click(".card a[href='tools/mcp-lantern.html']")
        page.wait_for_url("**/tools/mcp-lantern.html")
        check("pages: a card opens its tool", page.inner_text("h1") == "mcp-lantern")
        page.wait_for_timeout(300)
        check("pages: the change of page is animated where the browser can", page.evaluate("window.__carried === true"))
        walked = [page.inner_text("h1")]
        for _ in range(len(TOOLS)):
            page.click(".pager [rel='next']")
            page.wait_for_load_state()
            page.wait_for_timeout(150)
            walked.append(page.inner_text("h1"))
        check("pages: Next walks through all tools and returns", walked == TOOLS + [TOOLS[0]], str(walked))
        page.click(".pager [rel='prev']")
        page.wait_for_url(f"**/tools/{TOOLS[-1]}.html")
        check("pages: Previous wraps to the last tool", page.inner_text("h1") == TOOLS[-1])
        page.click(".bar nav a:has-text('About')")
        page.wait_for_url("**/about.html")
        check("pages: About is marked in the navigation", page.get_attribute(".bar nav a:has-text('About')", "aria-current") == "page")
        page.click(".bar nav a:has-text('All tools')")
        page.wait_for_url("**/index.html#tools")
        page.wait_for_timeout(700)
        top = page.evaluate("document.getElementById('h-tools').getBoundingClientRect().top")
        check("pages: All tools lands on the list, clear of the header", 60 <= top < 200, f"{top:.0f}px")
        page.go_back()
        page.wait_for_url("**/about.html")
        check("pages: Back returns to About", page.inner_text("h1") == "About")
        clean("moving between pages", page, seen)
        ctx.close()

        # 5. Keyboard, motion, pause, off screen, context loss.
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        ctx.add_init_script(CHOSE_3D)
        page = ctx.new_page()
        seen = watch(page, base)
        for path in ("index.html", "tools/ramnesia.html", "about.html"):
            page.goto(base + path)
            page.wait_for_timeout(900)
            page.keyboard.press("Tab")
            check(f"keyboard {path}: first stop is the skip link", page.evaluate("document.activeElement.className") == "skip")
            order, problems = tab_through(page, "Tab")
            check(f"keyboard {path}: every stop is visible, unobscured and ringed", not problems, f"{len(order)} stops; problems {problems[:5]}")
            check(f"keyboard {path}: reaches the contact email", any(k.startswith("mailto:") for k in order))
        small = browser.new_context(viewport={"width": 390, "height": 844})
        small.add_init_script(CHOSE_3D)
        phone = small.new_page()
        phone.goto(base + "index.html")
        ready(phone)
        phone.keyboard.press("Tab")
        forward, problems = tab_through(phone, "Tab")
        check("keyboard 390: forward stops are not hidden by the header", not problems, f"{len(forward)} stops; problems {problems[:5]}")
        phone.focus(".mail")
        back, problems = tab_through(phone, "Shift+Tab")
        check("keyboard 390: backward stops are not hidden by the header", not problems, f"{len(back)} stops; problems {problems[:5]}")
        small.close()

        page.goto(base + "tools/ruleglass.html")
        ready(page)
        stage = page.locator(".screen")
        if page.evaluate(PRESSED):      # paused by the slow-device guard: resume, which it respects
            page.click(".pause")
        a = stage.screenshot()
        page.wait_for_timeout(1300)
        check("motion: the drawing moves when running", stage.screenshot() != a)
        page.focus(".pause")
        page.keyboard.press("Enter")
        page.wait_for_timeout(900)
        a = stage.screenshot()
        page.wait_for_timeout(1300)
        check("motion: pause stops the drawing", stage.screenshot() == a)
        check("motion: pause state announced", page.get_attribute(".pause", "aria-pressed") == "true")
        page.click(".pause")
        page.wait_for_timeout(500)
        frames = "+document.querySelector('canvas').dataset.frames"
        page.evaluate("scrollTo({top: 0, behavior: 'instant'})")
        page.goto(base + "index.html")
        ready(page)
        if page.evaluate(PRESSED):
            page.click(".pause")
        page.evaluate("scrollTo({top: document.body.scrollHeight, behavior: 'instant'})")
        page.wait_for_timeout(700)
        before = page.evaluate(frames)
        page.wait_for_timeout(1500)
        check("motion: nothing is drawn once the picture is off screen", page.evaluate(frames) == before)
        page.evaluate("scrollTo({top: 0, behavior: 'instant'})")
        page.wait_for_timeout(1500)
        check("motion: drawing resumes when it returns", page.evaluate(frames) > before)
        page.click(".view-3d")
        page.wait_for_timeout(500)
        check("3D off: still picture replaces the canvas", not page.is_visible("canvas") and page.is_visible(".screen .ready-still"))
        page.click(".view-3d")
        ready(page)
        check("3D on again: canvas returns", page.is_visible("canvas"))
        page.evaluate("document.querySelector('canvas').getContext('webgl2').getExtension('WEBGL_lose_context').loseContext()")
        page.wait_for_timeout(800)
        check("lost graphics context: falls back to the still", page.is_visible(".screen .ready-still") and not page.is_visible("canvas")
              and not page.is_visible(".view-3d"))
        seen["errors"] = [e for e in seen["errors"] if "Context Lost" not in e]
        clean("controls", page, seen)
        ctx.close()

        # Without a graphics card, and on a device that cannot keep up.
        bare = p.chromium.launch(args=["--disable-gpu", "--enable-unsafe-swiftshader"])
        ctx = bare.new_context(viewport={"width": 1440, "height": 900})
        page = ctx.new_page()
        seen = watch(page, base)
        page.goto(base + "index.html")
        page.wait_for_timeout(1200)
        check("test browser reports slow 3D (needed for the next checks)", page.evaluate(
            "!document.createElement('canvas').getContext('webgl2', {failIfMajorPerformanceCaveat: true})"))
        check("no graphics card: still picture by default", page.is_visible(".screen .ready-still") and not page.is_visible("canvas"))
        check("no graphics card: 3D bundle not downloaded", not any(u.endswith("scene.js") for u in seen["requests"]))
        check("no graphics card: 3D is still offered", page.is_visible(".view-3d") and page.inner_text(".view-3d") == "3D on")
        page.click(".view-3d")
        ready(page)
        check("no graphics card: visitor can turn 3D on", page.is_visible("canvas"))
        clean("no graphics card", page, seen)
        ctx.close()
        bare.close()

        ctx = browser.new_context(viewport={"width": 390, "height": 844})
        ctx.add_init_script(CHOSE_3D)
        ctx.add_init_script("const r=window.requestAnimationFrame.bind(window);window.requestAnimationFrame=f=>setTimeout(()=>r(f),110)")
        page = ctx.new_page()
        seen = watch(page, base)
        page.goto(base + "tools/tabletop.html")
        ready(page)
        page.evaluate("document.querySelector('.screen').scrollIntoView({block:'center', behavior:'instant'})")
        check("slow device: motion starts running", not page.evaluate(PRESSED))
        for _ in range(60):             # polled from outside: the page policy forbids eval
            if page.evaluate(PRESSED):
                break
            page.wait_for_timeout(500)
        check("slow device: idle motion pauses by itself", page.evaluate(PRESSED))
        page.click(".pause")
        page.wait_for_timeout(12000)
        check("slow device: resumed motion is left alone", not page.evaluate(PRESSED))
        clean("slow device", page, seen)
        ctx.close()

        # 6. No WebGL at all, and a 3D bundle that fails to arrive.
        ctx = browser.new_context(viewport={"width": 390, "height": 844})
        page = ctx.new_page()
        seen = watch(page, base)
        page.add_init_script("const g=HTMLCanvasElement.prototype.getContext;HTMLCanvasElement.prototype.getContext=function(t,...a){return /webgl/.test(t)?null:g.call(this,t,...a)}")
        page.goto(base + "index.html")
        page.wait_for_timeout(1000)
        check("no WebGL: still picture shown, no 3D buttons", page.is_visible(".screen .ready-still") and not page.is_visible(".view-3d") and not page.is_visible(".pause"))
        check("no WebGL: 3D bundle not downloaded", not any(u.endswith("scene.js") for u in seen["requests"]))
        clean("no WebGL", page, seen)
        ctx.close()

        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        ctx.add_init_script(CHOSE_3D)
        page = ctx.new_page()
        page.route("**/scene.js", lambda r: r.abort())
        page.goto(base + "index.html")
        page.wait_for_timeout(1500)
        check("blocked 3D bundle: still picture shown", page.is_visible(".screen .ready-still") and not page.is_visible("canvas"))
        page.click(".filters button:has-text('Defence')")
        check("blocked 3D bundle: the list still filters", page.locator(".card:visible").count() == 2)
        ctx.close()

        # 7. While the 3D scene starts: a still stays in place and the controls are safe to use.
        ctx = browser.new_context(viewport={"width": 390, "height": 844})
        ctx.add_init_script(CHOSE_3D)
        page = ctx.new_page()
        seen = watch(page, base)
        # Look at the stills when the page has been parsed, before the 3D bundle can have run.
        page.add_init_script("""document.addEventListener('readystatechange', () => { if (window.__during || document.readyState !== 'interactive') return;
          const seen = s => getComputedStyle(document.querySelector(s)).visibility + ' ' + getComputedStyle(document.querySelector(s)).display;
          window.__during = [seen('.screen .waiting'), seen('.screen .ready-still')]; });""")
        slow = ctx.new_cdp_session(page)
        slow.send("Emulation.setCPUThrottlingRate", {"rate": 6})
        with page.expect_response("**/scene.js"):
            page.goto(base + "index.html")
        during = page.evaluate("window.__during")
        check("start-up: still of the sealed block while loading", during == ["visible block", "hidden block"], str(during))
        page.click(".view-3d")
        early = page.evaluate("!document.documentElement.classList.contains('scene-ready')")
        check("start-up: 3D can be turned off before it is ready", early and not page.is_visible("canvas"))
        page.click(".view-3d")
        ready(page)
        check("start-up: and on again", page.is_visible("canvas"))
        check("start-up: stills removed once ready", not page.is_visible(".screen .waiting") and not page.is_visible(".screen .ready-still"))
        clean("start-up", page, seen)
        ctx.close()

        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        ctx.add_init_script(CHOSE_3D)
        page = ctx.new_page()
        seen = watch(page, base)
        page.add_init_script("""for (const name of ['drawElements', 'drawArrays', 'drawElementsInstanced']) {
          const draw = WebGL2RenderingContext.prototype[name];
          WebGL2RenderingContext.prototype[name] = function (...a) {
            if (!window.__lost) { window.__lost = true; this.getExtension('WEBGL_lose_context').loseContext(); }
            return draw.apply(this, a); }; }""")
        page.goto(base + "index.html")
        page.wait_for_timeout(6000)
        check("context lost during start-up: falls back to the still", page.evaluate("window.__lost === true")
              and page.is_visible(".screen .ready-still") and not page.is_visible("canvas"))
        crashed = [e for e in seen["errors"] if "Context Lost" not in e]
        check("context lost during start-up: no errors", not crashed, "; ".join(crashed[:3]))
        ctx.close()

        # 8. Accessibility rules and target sizes.
        if axe:
            run = "axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']}}).then(r=>r.violations.map(v=>v.id+' x'+v.nodes.length+' '+v.nodes[0].target))"
            for w, h in [(1440, 900), (390, 844)]:
                for mode in ("no-preference", "reduce"):
                    ctx = browser.new_context(viewport={"width": w, "height": h}, reduced_motion=mode, bypass_csp=True)
                    page = ctx.new_page()
                    found, small = [], []
                    for path in PAGES + ["404.html"]:
                        page.goto(base + path)
                        page.wait_for_timeout(1500 if mode == "no-preference" else 300)
                        page.evaluate(axe)
                        found += [f"{path}: {v}" for v in page.evaluate(run)]
                        small += [f"{path}: {v}" for v in page.evaluate("""[...document.querySelectorAll('a,button')]
                          .filter(e=>e.offsetParent&&!e.classList.contains('skip'))
                          .filter(e=>{const r=e.getBoundingClientRect(),inline=getComputedStyle(e).display==='inline'&&e.closest('p,li')&&e.closest('p,li').textContent.trim()!==e.textContent.trim();
                                      return !inline&&(r.width<24||r.height<24)}).map(e=>e.textContent.trim().slice(0,24))""")]
                    label = f"axe {w} {'motion' if mode == 'no-preference' else 'reduced motion'}"
                    check(label + ": no violations on any page", not found, "; ".join(found)[:400])
                    check(label + ": targets at least 24px", not small, str(small[:6]))
                    ctx.close()
        else:
            print("SKIP accessibility rules (set AXE=path/to/axe.min.js)")

        # 9. Missing address: a page of our own, usable on a phone.
        for w, h in [(390, 844), (1440, 900)]:
            ctx = browser.new_context(viewport={"width": w, "height": h})
            page = ctx.new_page()
            seen = watch(page, base)
            page.goto(base + "404.html")
            check(f"404 {w}: heading and eight tool links", page.is_visible("h1") and page.locator(".toc a").count() == 8)
            check(f"404 {w}: styled", page.evaluate("getComputedStyle(document.documentElement).backgroundColor") == "rgb(12, 15, 17)")
            clean(f"404 {w}", page, seen)
            page.click(".button.primary")
            check(f"404 {w}: way back works", page.locator("#tools").count() == 1)
            ctx.close()
        # 10. Enlarged text.
        ctx = browser.new_context(viewport={"width": 640, "height": 400})
        page = ctx.new_page()
        wide = []
        for path in PAGES:
            page.goto(base + path)
            if page.evaluate(OVERFLOW) > 0:
                wide.append(path)
        check("200% zoom equivalent: no sideways scroll on any page", not wide, str(wide))
        ctx.close()
        browser.close()
    server.shutdown()
    link_checks()
    print(json.dumps(notes))
    report()


if __name__ == "__main__":
    main()
