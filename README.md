# Maak: security tools, opened up

The source of my portfolio. The home page opens on a sealed block that is cut like an
engineering section view. Inside are my eight public security tools, and each one has its own
page with a 3D drawing, real output from a run, and a list of what it cannot tell you.

| Page | What is on it |
|---|---|
| Home | A short introduction and all eight tools, with a filter by area |
| `tools/<name>.html` | The problem, what the tool does, its output, its limits and how to run it |
| About | What I work on, education, certifications, skills and how to check the output |

There is no framework and nothing is loaded from another server. All text and captured output
is in the HTML, so every page reads fully without JavaScript, without WebGL and with reduced
motion. Visitors whose browser draws without a graphics card get still pictures, with a button
to turn 3D on. On a device that cannot keep up, the idle motion pauses once and can be resumed.

## Build

Needs Node 22 and Python 3.

```bash
npm ci --ignore-scripts
npm run build     # writes dist/
npm run serve     # http://127.0.0.1:8200
```

## Edit

| To change | Edit |
|---|---|
| Any wording, certifications or skills | `content/site.json` |
| Colours, type, layout | `src/main.css` |
| 3D drawings | `src/scene.js` |
| Page structure | `scripts/build.py` |

Set `SITE_URL` to the public address when building. It adds canonical links, share tags and a
sitemap, and makes the links on `404.html` start from the right folder.

## Refresh the captured output

`scripts/capture.py` runs the code in each tool clone, so point it only at repositories you
trust. It needs one folder holding a clone of all eight tools, each tool's Python
dependencies installed, and Go for `tracecheck` (or `TRACECHECK_BIN` set to a built binary).

```bash
python3 scripts/capture.py --tools path/to/clones
npm run build
python3 scripts/posters.py   # the still pictures; needs Playwright and Pillow
npm run build
```

The capture notes whether each tool's commit is on its default branch. Until it is, the About
page names the version instead of linking a commit, and the publishing workflow (which sets
`RELEASE=1`) refuses to build, so the site cannot describe code that visitors cannot read.

Output from `tracecheck` depends on the machine it runs on. Read the new text, including the
note beside it, before publishing.

## Check before publishing

```bash
pip install playwright && playwright install chromium
npm run build
AXE=path/to/axe.min.js python3 tests/test_site.py
```

The checks cover every page at nine screen sizes, scripting off, reduced motion, no WebGL, a
lost graphics context, keyboard use, accessibility rules, local links and the content security
policy. They run in headless Chromium with software graphics. They do not measure frame rate,
and they do not replace a look on a real phone, Safari or Firefox. The publishing workflow runs
the content and link checks only (`--static`).

## Publish on GitHub Pages

1. In the repository settings, set Pages to deploy from **GitHub Actions**.
2. Add a repository variable `SITE_URL` with the public address.
3. Push to `master`. `.github/workflows/pages.yml` builds and publishes `dist/` only.

While Pages is turned off, the workflow still builds and checks the site on every push and
skips the publishing job.

The pages set their content security policy in a `meta` tag. GitHub Pages cannot send custom
headers, so framing protection (`frame-ancestors`) is not available there.

## Licences

The fonts and three.js keep their own licences; see `THIRD-PARTY.md`.
