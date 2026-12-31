#!/usr/bin/env python3
"""Site-wide regression check for pathofsai.com. Run before EVERY push.

Why this exists (2026-12-13): the Saipatham 1988/89 push spliced the new
book index into the OLD embedded copy inside books/index.html (11 MB ->
22 MB, invalid JS). SaiBooks search and the book shelf were dead on the
served page, while home search (shared asset) stayed fine and the
"served verification" only checked the asset file. Nobody ran a syntax
check on the page itself. This script is that check, for every page.

Checks (working tree):
  1. Every inline <script> in every .html parses (node --check).
  2. Every assets/**/*.js parses (node --check).
  3. Every local <script src>/<link href> target exists on disk
     (a missing asset aborts home search entirely -- 2026-10-31 lesson).
  4. No embedded copy of the book index (var BOOK_INDEX = {...}) --
     books/index.html must load assets/sailib-book-index.js like home.
  5. sailib-book-index.js / sailib-digest-items.js /
     sailib-digest-body-index.js ?v= params agree
     across index.html, home/index.html, home_split/index.html,
     books/index.html (stale ?v = stale search -- 2026-10-15 lesson).
  6. No bare YouTube watch links (watch?v= without &t=) in data JS
     (exact-timestamp rule -- 2026-10-15 lesson).
  7. Any tracked file that grew >50% and >1 MB vs HEAD is flagged
     (the splice doubled books/index.html; growth like that is a bug
     until proven otherwise). Override with --allow-growth.
  8. Digest search-index parity (tools/check_digest_index.py).
  9. Any home-search src= source list names ALL SIX sources
     (videos,digests,books,photos,music,devotees) -- a partial list
     silently unchecks the missing sources on arrival (2026-10-31
     Rigopoulos lesson; devotees dropped again until 2026-12-17).
 10. whats-new.js ?v= agrees across every page that loads it
     (the What's New page served stale entries, 2026-12-17).
 12. Digests split (Phase 2, 2026-12-20): shell < 2 MiB and loads
    digest-meta.js with ?v= matching DIGEST_DATA_VERSION; every meta
    digest has a per-digest JSON (< 25 MiB each) and the search chunks
    exist (< 25 MiB); router regex accepts sr-*/sr-topic-*/
    dtranscript-screen/pt-orig-*/clip-* copy-link suffixes; Screen
    Read copy links + lazy inline-play facade (no eager iframe).
11. Batch B performance guards (2026-12-17): /books/ must not eagerly
     <script src> the 12 MB passage index or book-pages (shelf renders
     from sailib-book-meta.js; index lazy-loads on search); home pages
     must not eagerly load search/digest/known-words/today/devotee/
     related data (lazy on focus/query/idle, only whats-new eager);
     photo thumbs must stay <=200 KB (embedded-ICC regression) and the
     timeline grid atlas <=1.5 MB; every JS reference (script src or
     loadAssetScript) must carry a ?v= so Cloudflare long-cache rules
     stay safe.

With --served: also fetch the key live pages, syntax-check their inline
scripts as served, and assert each page's load-bearing markers exist
(e.g. /books/ must reference sailib-book-index.js and contain the shelf
grid). Run this AFTER the Pages deploy lands and the cache is purged,
before telling Sai anything is live. A page that renders in the repo
but not as served is not done.

Exit 0 = clean, 1 = failures (printed). Warnings do not fail.
Requires node.
"""
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAILURES = []
WARNINGS = []


def fail(msg):
    FAILURES.append(msg)
    print("FAIL:", msg)


def warn(msg):
    WARNINGS.append(msg)
    print("warn:", msg)


def node_check(source, label):
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
        f.write(source)
        path = f.name
    try:
        r = subprocess.run(["node", "--check", path],
                           capture_output=True, text=True)
        if r.returncode != 0:
            first = (r.stderr.strip().splitlines() or ["syntax error"])[-1]
            fail(f"{label}: JS syntax error ({first[:160]})")
            return False
        return True
    finally:
        os.unlink(path)


SCRIPT_RE = re.compile(r"<script(?:\s[^>]*)?>(.*?)</script>", re.S)
SRC_RE = re.compile(r'<(?:script|link)[^>]+(?:src|href)="([^"]+)"')


def html_files():
    out = []
    for root, dirs, files in os.walk(BASE):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for fn in files:
            if fn.endswith(".html"):
                out.append(os.path.join(root, fn))
    return sorted(out)


def check_html(path, html=None):
    rel = os.path.relpath(path, BASE)
    if html is None:
        html = open(path, encoding="utf-8", errors="replace").read()
    for i, script in enumerate(SCRIPT_RE.findall(html)):
        if script.strip():
            node_check(script, f"{rel} inline script #{i}")
    if re.search(r"var BOOK_INDEX\s*=\s*\{", html):
        fail(f"{rel}: embedded BOOK_INDEX copy -- load "
             "assets/sailib-book-index.js instead (2026-12-13 splice)")
    for ref in SRC_RE.findall(html):
        if ref.startswith(("http://", "https://", "//", "data:", "#")):
            continue
        target = ref.split("?")[0].split("#")[0]
        if not target:
            continue
        if target.startswith("/"):
            full = os.path.join(BASE, target.lstrip("/"))
        else:
            full = os.path.normpath(os.path.join(os.path.dirname(path), target))
        if not os.path.exists(full):
            fail(f"{rel}: local reference missing on disk: {ref}")


def check_assets():
    for root, dirs, files in os.walk(os.path.join(BASE, "assets")):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for fn in sorted(files):
            if fn.endswith(".js"):
                p = os.path.join(root, fn)
                src = open(p, encoding="utf-8", errors="replace").read()
                node_check(src, os.path.relpath(p, BASE))
                for m in re.finditer(r"youtube\.com/watch\?v=[\w-]+(?![\w-]*&t=)", src):
                    # bare if the URL has no &t= before the closing quote
                    tail = src[m.end():m.end() + 40]
                    if "&t=" not in tail.split('"')[0].split("'")[0]:
                        warn(f"{os.path.relpath(p, BASE)}: bare YouTube link "
                             f"(no &t=): ...{src[max(0,m.start()-20):m.end()+20]}...")
                        break


def check_version_params():
    pages = ["index.html", "home/index.html", "home_split/index.html",
             "books/index.html"]
    for asset in ("sailib-book-index.js", "sailib-digest-items.js",
                  "sailib-digest-body-index.js",
                  "book-pages.js", "readable-books.js"):
        seen = {}
        for page in pages:
            p = os.path.join(BASE, page)
            if not os.path.exists(p):
                continue
            for v in re.findall(re.escape(asset) + r"\?v=?([\w]+)",
                                open(p, encoding="utf-8", errors="replace").read()):
                seen.setdefault(v, []).append(page)
        if len(seen) > 1:
            fail(f"{asset} ?v= mismatch across pages: {seen}")


HOME_SOURCES = {"videos", "digests", "books", "photos", "music", "devotees"}


def check_src_source_lists():
    for path in html_files():
        html = open(path, encoding="utf-8", errors="replace").read()
        for m in re.finditer(r"[?&]src=([a-z]+(?:,[a-z]+)*)", html):
            named = set(m.group(1).split(","))
            if named & HOME_SOURCES and named != HOME_SOURCES:
                fail(f"{os.path.relpath(path, BASE)}: src= source list "
                     f"{m.group(1)!r} must name all six home-search "
                     f"sources {sorted(HOME_SOURCES)} -- a partial list "
                     "silently unchecks the missing sources")


def check_whats_new_version():
    seen = {}
    for path in html_files():
        html = open(path, encoding="utf-8", errors="replace").read()
        for v in re.findall(r"whats-new\.js\?v=?([\w]+)", html):
            seen.setdefault(v, []).append(os.path.relpath(path, BASE))
    if len(seen) > 1:
        fail(f"whats-new.js ?v= mismatch across pages: {seen}")


def check_growth():
    if "--allow-growth" in sys.argv:
        return
    r = subprocess.run(["git", "-C", BASE, "diff", "--numstat", "HEAD"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return
    for line in r.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        rel = parts[-1]
        full = os.path.join(BASE, rel)
        if not os.path.isfile(full):
            continue
        old = subprocess.run(["git", "-C", BASE, "cat-file", "-s",
                              f"HEAD:{rel}"], capture_output=True, text=True)
        if old.returncode != 0:
            continue
        old_size, new_size = int(old.stdout), os.path.getsize(full)
        if new_size > old_size * 1.5 and new_size - old_size > 1_000_000:
            fail(f"{rel} grew {old_size/1e6:.1f} MB -> {new_size/1e6:.1f} MB "
                 "vs HEAD -- spliced/duplicated data? "
                 "(--allow-growth if intentional)")


def check_digest_topic_jumps():
    """2026-12-17: topic links dead in Original/Telugu panes (id pt-orig-1
    vs resolved pt-1-orig) and duplicate Contents items leaked unstyled.
    Assert the jump contract + collapsible topics + no stray Contents."""
    path = os.path.join(BASE, "digests", "index.html")
    html = open(path, encoding="utf-8", errors="replace").read()
    for needle, why in [
        ('"pt-" + lang + "-" + target.slice(3)', "pt-N must resolve to pt-<lang>-N"),
        ('"clip-" + lang + "-" + target.slice(5)', "clip-N must resolve to clip-<lang>-N"),
        ('<details class="toc" id="dtopics">', "Clips & topics must be collapsible"),
        ("if (!d.topicsNav) {\n      html += '<nav class=\"toc\"", "Contents items must be inside the topicsNav guard"),
    ]:
        if needle not in html:
            fail(f"digests topic-jump contract: missing {needle!r} ({why})")
    # The Clips & topics block in renderReadalong (not the first
    # topicsNav mention in the file -- the split shell has no inline
    # data, so that now lands in quizLangPane).
    topics_block = html.split('<details class="toc" id="dtopics">', 1)
    if len(topics_block) > 1 and 'href="#' in topics_block[1][:2000]:
        fail("digests topic-jump contract: topic links must use data-go, not hash href")


def check_digest_body_index():
    """Home full-text digest search (2026-12-28, "Cadillac" miss): the
    compact body index must cover exactly the digests in the Digests
    page search chunks, or new digests silently miss on home search.
    Regenerate with tools/build_digest_body_index.py + ?v bump."""
    body_path = os.path.join(BASE, "assets", "sailib-digest-body-index.js")
    if not os.path.exists(body_path):
        fail("assets/sailib-digest-body-index.js missing -- home digest "
             "full-text search has no index (tools/build_digest_body_index.py)")
        return
    try:
        raw = open(body_path, encoding="utf-8").read()
        body = json.loads(raw.split("=", 1)[1].strip().rstrip(";"))
        body_hashes = set(body["hashes"])
        if not body.get("words"):
            fail("sailib-digest-body-index.js: empty words index")
    except Exception as e:
        fail(f"sailib-digest-body-index.js unparsable: {e}")
        return
    chunk_hashes = set()
    assets = os.path.join(BASE, "digests", "assets")
    for fn in sorted(os.listdir(assets)):
        if fn.startswith("digest-search-") and fn.endswith(".json"):
            chunk_hashes.update(json.load(open(os.path.join(assets, fn),
                                               encoding="utf-8")))
    # Parity (2026-12-29): the body index must contain only
    # snippet-locatable reader text. Metadata tokens mean the builder
    # regressed to indexing the raw haystacks, and those cards would
    # show a title with no context or passage link.
    words = {e.split(":", 1)[0] for e in body.get("words", "").split(";") if ":" in e}
    junk = sorted(words & {"mcq", "json", "ft", "screenread"})
    if junk:
        fail("sailib-digest-body-index.js contains metadata tokens "
             f"{junk} -- rebuild with tools/build_digest_body_index.py "
             "(reader-visible fields only) and bump its ?v")
    if body_hashes != chunk_hashes:
        fail("sailib-digest-body-index.js hash parity: "
             f"missing={sorted(chunk_hashes - body_hashes)[:5]} "
             f"extra={sorted(body_hashes - chunk_hashes)[:5]} -- rerun "
             "tools/build_digest_body_index.py and bump its ?v")


def check_digest_parity():
    script = os.path.join(BASE, "tools", "check_digest_index.py")
    if not os.path.exists(script):
        return
    r = subprocess.run([sys.executable, script], capture_output=True, text=True)
    if r.returncode != 0:
        tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[-5:])
        fail(f"digest index parity check failed:\n{tail}")


SERVED_PAGES = {
    "/": ["sailib-digest-items.js", "sailib-digest-body-index.js"],
    "/books/": ["sailib-book-meta.js", "sailib-book-index.js", 'id="shelfGrid"'],
    "/books/read/": ["readable-books.js"],
    "/digests/": [],
    "/music/": [],
    "/devotees/": [],
}


def check_served():
    for path, markers in SERVED_PAGES.items():
        url = "https://pathofsai.com" + path
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "check_site"})
            html = urllib.request.urlopen(req, timeout=60).read().decode(
                "utf-8", errors="replace")
        except Exception as e:
            fail(f"served {path}: fetch failed ({e})")
            continue
        print(f"served {path}: {len(html)/1024:.0f} KB")
        for marker in markers:
            if marker not in html:
                fail(f"served {path}: missing marker {marker!r}")
        for i, script in enumerate(SCRIPT_RE.findall(html)):
            if script.strip():
                node_check(script, f"served {path} inline script #{i}")


def check_performance_guards():
    books = open(os.path.join(BASE, "books", "index.html"),
                 encoding="utf-8", errors="replace").read()
    for asset in ("sailib-book-index.js", "book-pages.js"):
        if re.search(r'<script[^>]+src="[^"]*' + re.escape(asset), books):
            fail(f"books/index.html eagerly loads {asset} -- it must "
                 "lazy-load on search focus/query (Batch B)")
    if "sailib-book-meta.js" not in books:
        fail("books/index.html must load sailib-book-meta.js for the shelf")
    lazy_home = ("sailib-search-index.js", "known-words.js",
                 "sailib-digest-items.js", "sailib-digest-body-index.js",
                 "today-history-data.js",
                 "sailib-devotee-items.js", "related-map.js")
    for page in ("index.html", "home/index.html"):
        html = open(os.path.join(BASE, page), encoding="utf-8",
                    errors="replace").read()
        for asset in lazy_home:
            if re.search(r'<script[^>]+src="[^"]*' + re.escape(asset), html):
                fail(f"{page} eagerly loads {asset} -- home search data "
                     "must lazy-load (Batch B)")
            if asset not in html:
                fail(f"{page} lost its lazy reference to {asset}")
    for rel in ("assets/photos", "photos/assets/photos"):
        d = os.path.join(BASE, rel)
        if not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            full = os.path.join(d, fn)
            if fn.endswith(".jpg") and os.path.getsize(full) > 200_000:
                fail(f"{rel}/{fn} is {os.path.getsize(full)//1024} KB "
                     "(>200 KB thumb -- embedded ICC profile? Batch B)")
    atlas = os.path.join(BASE, "photos", "assets", "timeline-atlas.webp")
    if os.path.exists(atlas) and os.path.getsize(atlas) > 1_500_000:
        fail(f"photos timeline grid atlas is "
             f"{os.path.getsize(atlas)//1024} KB (>1.5 MB; full-res "
             "belongs in timeline-atlas-full.webp for the lightbox)")
    for path in html_files():
        html = open(path, encoding="utf-8", errors="replace").read()
        rel = os.path.relpath(path, BASE)
        for ref in re.findall(r'<script[^>]+src="([^"]+\.js[^"]*)"', html):
            if "?v" not in ref and not ref.startswith(("http://", "https://", "//")):
                fail(f"{rel}: unversioned script {ref!r} -- add ?v= so "
                     "Cloudflare long-cache rules stay safe (Batch B)")
        for ref in re.findall(r'loadAssetScript\("([^"]+\.js[^"]*)"\)', html):
            if "?v" not in ref:
                fail(f"{rel}: unversioned lazy script {ref!r} -- add ?v= "
                     "(Batch B)")


def check_img_dimensions():
    # width/height attributes map to CSS width/height hints: if a class
    # sets width in CSS but never height, the height attribute sticks as
    # a fixed pixel height and the image renders elongated (home oval,
    # 2026-12-18, Batch B dimensions). Require height in CSS (auto or
    # explicit) whenever a class-sized img carries dimension attributes.
    for path in html_files():
        html = open(path, encoding="utf-8", errors="replace").read()
        rel = os.path.relpath(path, BASE)
        css = "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", html, re.S))
        class_decls = {}
        for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
            for cls in re.findall(r"\.([A-Za-z0-9_-]+)", selector):
                class_decls.setdefault(cls, []).append(body)
        for tag in re.findall(r"<img[^>]*>", html):
            if not re.search(r'\bwidth="\d+"', tag):
                continue
            if not re.search(r'\bheight="\d+"', tag):
                continue
            style = re.search(r'style="([^"]*)"', tag)
            if style and re.search(r"(?<![-\w])height\s*:", style.group(1)):
                continue
            cls_attr = re.search(r'class="([^"]+)"', tag)
            if not cls_attr:
                continue
            for cls in cls_attr.group(1).split():
                bodies = class_decls.get(cls, [])
                sets_width = any(
                    re.search(r"(?<![-\w])width\s*:", b) for b in bodies)
                sets_height = any(
                    re.search(r"(?<![-\w])height\s*:", b) for b in bodies)
                if sets_width and not sets_height:
                    fail(f"{rel}: img.{cls} has width/height attributes "
                         f"and CSS width but no CSS height -- height "
                         f"attribute will stick and elongate the image; "
                         f"add height:auto (or explicit height) to .{cls}")


DIGEST_EXTRACTOR = r"""
const fs = require('fs');
const src = fs.readFileSync(process.argv[2], 'utf8');
function extract(src, marker, open, close) {
  let i = src.indexOf(marker);
  if (i < 0) throw new Error('marker not found: ' + marker);
  let j = src.indexOf(open, i);
  let depth = 0, inS = null, esc = false;
  for (let k = j; k < src.length; k++) {
    const c = src[k];
    if (inS) { if (esc) esc = false; else if (c === '\\') esc = true; else if (c === inS) inS = null; }
    else {
      if (c === '"' || c === "'" || c === '`') inS = c;
      else if (c === open) depth++;
      else if (c === close) { depth--; if (depth === 0) return src.slice(j, k + 1); }
    }
  }
  throw new Error('unbalanced literal for ' + marker);
}
const readalongs = eval('(' + extract(src, 'DIGESTS.readalongs =', '[', ']') + ')');
console.log(JSON.stringify(readalongs.map(d => ({
  name: d.name, date: d.date || '',
  orig: !!(d.originalSections && d.originalSections.length),
  ft: !!d.fullTranscriptFile, fl: !!d.fullLength
}))));
"""

# Readalongs lacking Original pane + full-transcript file, as of the
# 2026-12-18 Dec 17 conversion. Ratchet: this may only go DOWN as older
# digests are retrofitted (list: your_files/digests-missing-language-panes.md).
NONCONFORMING_READALONGS_BASELINE = 80


def load_readalong_summaries():
    """[{name, date, orig, ft, fl}] for readalongs, from the split
    layout (meta + per-digest JSONs) or the pre-split inline page."""
    meta_path = os.path.join(BASE, "digests", "assets", "digest-meta.js")
    json_dir = os.path.join(BASE, "digests", "assets", "digests")
    if os.path.isfile(meta_path) and os.path.isdir(json_dir):
        meta = json.loads(open(meta_path, encoding="utf-8").read()
                          .split("var DIGEST_META = ", 1)[1]
                          .strip().rstrip(";"))
        out = []
        for m in meta.get("readalongs") or []:
            path = os.path.join(json_dir, m["hash"] + ".json")
            if not os.path.isfile(path):
                fail(f"digest meta entry {m.get('name')!r} has no "
                     f"per-digest JSON {path}")
                continue
            d = json.load(open(path, encoding="utf-8"))
            sr = d.get("screenRead") or {}
            sr_slides = sr.get("slides") or []
            sr_missing = 0
            for sl in sr_slides:
                shot = os.path.join(BASE, "digests", sr.get("dir") or "",
                                    sl.get("img") or "")
                if not sl.get("img") or not os.path.isfile(shot):
                    sr_missing += 1
            out.append({"name": d["name"], "date": d.get("date") or "",
                        "orig": bool(d.get("originalSections")),
                        "ft": bool(d.get("fullTranscriptFile")),
                        "fl": bool(d.get("fullLength")),
                        "sr": len(sr_slides),
                        "sr_present": "screenRead" in d,
                        "sr_status": d.get("screenReadStatus") or "",
                        "sr_missing": sr_missing})
        return out
    path = os.path.join(BASE, "digests", "index.html")
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
        f.write(DIGEST_EXTRACTOR)
        js_path = f.name
    try:
        r = subprocess.run(["node", js_path, path],
                           capture_output=True, text=True, timeout=120)
    finally:
        os.unlink(js_path)
    if r.returncode != 0:
        fail(f"digest extractor failed ({r.stderr.strip()[:160]})")
        return []
    return json.loads(r.stdout)


def check_digest_language_format():
    """2026-12-18: Dec 17 weekly digest shipped with no Original/English/
    Telugu tabs (pipeline used the old single-sections format). Every
    digest dated on/after 2026-12-17 must carry originalSections +
    fullTranscriptFile, and the count of older nonconforming readalongs
    must never grow."""
    digests = load_readalong_summaries()
    cutoff = datetime.date(2026, 12, 17)
    nonconforming = 0
    for d in digests:
        if d["orig"] and d["ft"]:
            continue
        nonconforming += 1
        raw = re.sub(r"\(.*?\)", "", d["date"]).strip()
        parsed = None
        for fmt in ("%b %d, %Y", "%B %d, %Y", "%d %B %Y", "%d %b %Y"):
            try:
                parsed = datetime.datetime.strptime(raw, fmt).date()
                break
            except ValueError:
                pass
        if parsed and parsed >= cutoff:
            fail(f"digest {d['name']!r} dated {d['date']} lacks "
                 f"Original/English/Telugu format "
                 f"(originalSections={d['orig']}, "
                 f"fullTranscriptFile={d['ft']}) -- every digest from "
                 f"2026-12-17 on must carry all three panes + full "
                 f"transcript (2026-12-16/17 standing rule)")
    if nonconforming > NONCONFORMING_READALONGS_BASELINE:
        fail(f"nonconforming readalongs (no Original pane / full "
             f"transcript) grew to {nonconforming}, baseline "
             f"{NONCONFORMING_READALONGS_BASELINE} -- new digests must "
             f"be born compliant; retrofit list in "
             f"your_files/digests-missing-language-panes.md")


# Readalongs with neither Screen Read slides nor a frame-verified
# screenReadStatus="no-on-screen-text" declaration, as of Sai's
# 2026-12-30 rule. Ratchet: may only go DOWN (retrofit older digests);
# a new digest born without either fails the gate.
SCREEN_READ_UNDECLARED_BASELINE = 268


def check_digest_screen_read():
    """2026-12-30 (Sai): every digest where Sri Babuji is speaking and
    there is text on screen carries a Screen Read tab for those
    extracts. Mechanically: a digest must have screenRead.slides
    (screenshots on disk), or an explicit frame-verified
    screenReadStatus="no-on-screen-text" declaration (audio-only
    extract, e.g. Dec 26 2026 evening) -- never a silent omission,
    never an empty Screen Read tab. Older undeclared digests are a
    ratchet baseline that may only shrink."""
    digests = load_readalong_summaries()
    cutoff = datetime.date(2026, 12, 31)
    undeclared = 0
    for d in digests:
        if d["sr_present"] and not d["sr"]:
            fail(f"digest {d['name']!r} has an empty screenRead -- "
                 f"either carry the slides or declare "
                 f"screenReadStatus='no-on-screen-text' (frame-verified)")
        if d["sr_status"] and d["sr_status"] != "no-on-screen-text":
            fail(f"digest {d['name']!r} has unknown screenReadStatus "
                 f"{d['sr_status']!r}")
        if d["sr"] and d["sr_status"] == "no-on-screen-text":
            fail(f"digest {d['name']!r} has Screen Read slides AND "
                 f"declares no-on-screen-text -- contradictory")
        if d["sr_missing"]:
            fail(f"digest {d['name']!r}: {d['sr_missing']} Screen Read "
                 f"screenshot(s) missing on disk")
        if d["sr"] or d["sr_status"] == "no-on-screen-text":
            continue
        undeclared += 1
        parsed = _parse_digest_date(d["date"])
        if parsed and parsed >= cutoff:
            fail(f"digest {d['name']!r} dated {d['date']} has no "
                 f"Screen Read tab and no frame-verified "
                 f"no-on-screen-text declaration -- where Sri Babuji "
                 f"speaks with text on screen, Screen Read is "
                 f"required for those extracts (Sai, 2026-12-30)")
    if undeclared > SCREEN_READ_UNDECLARED_BASELINE:
        fail(f"digests with neither Screen Read slides nor a "
             f"no-on-screen-text declaration grew to {undeclared}, "
             f"baseline {SCREEN_READ_UNDECLARED_BASELINE} -- a new "
             f"digest must be born with Screen Read for every "
             f"text-on-screen Guruji extract, or declare the extract "
             f"audio-only after frame-checking (Sai, 2026-12-30)")


def check_collection_cards():
    """2026-12-18: Satsang Reviews landing cards dumped each digest's
    full summary (lump of text). Collection/landing cards show link +
    date/duration/original language only, never summary/description.
    Mechanical check on the card renderers."""
    path = os.path.join(BASE, "digests", "index.html")
    html = open(path, encoding="utf-8", errors="replace").read()

    def fn_body(name):
        i = html.find("function " + name + "(")
        if i < 0:
            return ""
        j = html.find("\nfunction ", i + 1)
        return html[i:j if j > 0 else len(html)]

    for fn in ("archiveCardHtml", "paginatedArchiveHtml", "filterIndex"):
        body = fn_body(fn)
        if re.search(r"\bsummary\b", body):
            fail(f"digests collection cards: {fn} references summary -- "
                 f"landing/search cards must show link + date/duration/"
                 f"original language only, no summary text "
                 f"(2026-12-17 standing rule)")


def _parse_digest_date(raw):
    raw = re.sub(r"\(.*?\)", "", raw or "").strip()
    for fmt in ("%b %d, %Y", "%B %d, %Y", "%d %B %Y", "%d %b %Y"):
        try:
            return datetime.datetime.strptime(raw, fmt).date()
        except ValueError:
            pass
    return None


def check_collection_ordering():
    """2026-12-18: Satsang Reviews used array reverse() for newest-first
    (array is insertion-grouped, so Nov 17, 2020 sat on top). It must
    sort by actual digest date descending; event collections read
    chronologically. Also guards the Saipatham-event grouping and the
    removal of the featured Aradhana row (Sai, 2026-12-18)."""
    path = os.path.join(BASE, "digests", "index.html")
    html = open(path, encoding="utf-8", errors="replace").read()
    if 'sortDigestsByDate((DIGESTS.readalongs || []).filter' not in html:
        fail("Satsang Reviews ordering: renderer does not sort readalongs "
             "by date (sortDigestsByDate) -- reverse() of the "
             "insertion-grouped array puts the wrong digest on top")
    if 'if (col.event) items = sortDigestsByDate(items, false);' not in html:
        fail("event collection ordering: renderer does not sort event "
             "digests chronologically by date")
    if "Browse by Saipatham event" not in html or "eventCollectionGroups" not in html:
        fail("digests landing: 'Browse by Saipatham event' grouping missing")
    if "Festival of Grace</h2>" in html:
        fail("digests landing: featured Aradhana row is back -- Sai asked "
             "for it removed (2026-12-18); Aradhana 2026 lives under "
             "collections only")
    # data assertion: the three latest-dated Satsang Reviews digests,
    # which the functional test checks against the rendered list
    digests = [d for d in load_readalong_summaries() if not d["fl"]]
    dated = [( _parse_digest_date(d["date"]), d) for d in digests]
    dated = [(dt, d) for dt, d in dated if dt]
    def rank(d):
        n = d["name"].lower()
        return 1 if "evening" in n else (0 if "morning" in n else 0.5)
    dated.sort(key=lambda x: (x[0], rank(x[1])), reverse=True)
    top = [d["name"] for _, d in dated[:3]]
    if not top or "December 26, 2026" not in top[0]:
        fail(f"Satsang Reviews ordering: latest digest should be "
             f"December 26, 2026, computed top three are {top}")


def check_digest_split():
    """Phase 2 split contracts: slim shell, versioned meta, per-digest
    JSONs, search chunks, router suffixes, Screen Read copy links and
    the lazy inline-play facade. A break here strands every digest
    deep link, so these are failures, not warnings."""
    path = os.path.join(BASE, "digests", "index.html")
    html = open(path, encoding="utf-8", errors="replace").read()
    size = os.path.getsize(path)
    if size > 2 * 1024 * 1024:
        fail(f"digests shell is {size} bytes (>2 MiB) -- digest bodies "
             "belong in digests/assets/digests/<hash>.json, not inline")
    if "var DIGESTS = {" in html and "DIGESTS.readalongs = [" in html:
        fail("digests shell carries inline DIGESTS data again -- "
             "the split layout is shell + meta + per-digest JSON")
    m = re.search(r'var DIGEST_DATA_VERSION = "([^"]+)"', html)
    meta_ref = re.search(r'digest-meta\.js\?v=([\w]+)', html)
    if not m or not meta_ref:
        fail("digests shell missing DIGEST_DATA_VERSION or versioned "
             "digest-meta.js reference")
    elif m.group(1) != meta_ref.group(1):
        fail(f"DIGEST_DATA_VERSION {m.group(1)} != digest-meta.js "
             f"?v={meta_ref.group(1)} -- stale meta/JSON after a data "
             "change (bump both together)")
    for needle, why in [
            ("sr-\\d+", "router must accept sr-<seconds> deep links"),
            ("sr-topic-\\d+", "router must accept sr-topic-<n>"),
            ("dtranscript-screen", "router must accept the Screen Read pane"),
            ("dtranscript-orig", "router must accept the Original pane"),
            ("pt-orig-\\d+", "router must accept pt-orig-<n> copy links"),
            ("clip-orig-\\d+", "router must accept clip-orig-<n>"),
            ("shareLinkHtml(canonical, 'sr-' + sl.s, 'Copy link to this screenshot')",
             "every screenshot figcaption needs its Copy link"),
            ("data-sr-read", "caption read-in-translation icon per screenshot"),
            ("SR_YT_ICON", "caption YouTube icon instead of Watch text"),
            ("pt-te-\\d+-p\\d+", "router must accept Telugu paragraph anchors"),
            ("pt-\\d+-p\\d+", "router must accept English paragraph anchors"),
            ("shareLinkHtml(canonical, 'sr-topic-' + (i + 1))",
             "every Screen Read topic head needs its Copy link"),
            ("shareLinkHtml(canonical, 'dtranscript-screen')",
             "Screen Read pane head needs its Copy link"),
            ("data-sr-play", "inline-play facade button per screenshot"),
            ("youtube-nocookie.com", "nocookie inline player"),
            ("seekTo(start", "player must seek to the slide portion"),
            ("sr-hidden", "no black screen: slide stays until playing"),
            ("sr-loading", "corner loading spinner while player loads"),
            ("restoreSrPlayer", "only one inline player at a time / "
             "auto-return to the slide at portion end"),
            ("fetchDigestJson", "per-digest JSON fetch on open"),
            ("ensureDigestSearchText", "lazy search-chunk loading"),
            ("no-on-screen-text", "frame-verified audio-only digests "
             "must label the missing Screen Read tab, not omit it "
             "silently (Sai, 2026-12-30)")]:
        if needle not in html:
            fail(f"digests split contract: missing {needle!r} ({why})")
    sr_start = html.find("function renderScreenReadPane")
    sr_end = html.find("function renderReadalong", sr_start)
    if sr_start >= 0 and "<iframe" in html[sr_start:sr_end]:
        fail("renderScreenReadPane emits an eager <iframe> -- inline "
             "play must stay a lazy facade until the play button is tapped")
    meta_path = os.path.join(BASE, "digests", "assets", "digest-meta.js")
    json_dir = os.path.join(BASE, "digests", "assets", "digests")
    if not os.path.isfile(meta_path):
        fail("digests/assets/digest-meta.js missing")
        return
    node_check(open(meta_path, encoding="utf-8").read(),
               "digests/assets/digest-meta.js")
    meta = json.loads(open(meta_path, encoding="utf-8").read()
                      .split("var DIGEST_META = ", 1)[1].strip().rstrip(";"))
    hashes = []
    for key in ("saints", "clusters", "leelas", "baba", "primers",
                "laughter", "wordplay", "readalongs", "stories"):
        for entry in meta.get(key) or []:
            hashes.append(entry["hash"])
    if len(hashes) != len(set(hashes)):
        fail("digest meta has duplicate hashes")
    for h in hashes:
        p = os.path.join(json_dir, h + ".json")
        if not os.path.isfile(p):
            fail(f"per-digest JSON missing: digests/assets/digests/{h}.json")
        elif os.path.getsize(p) > 25 * 1024 * 1024:
            fail(f"per-digest JSON over 25 MiB: {h}.json")
    if os.path.isdir(json_dir):
        on_disk = {f[:-5] for f in os.listdir(json_dir)
                   if f.endswith(".json")}
        extra = sorted(on_disk - set(hashes))
        if extra:
            fail(f"per-digest JSONs with no meta entry: {extra[:5]}")
    chunks = re.search(r"DIGEST_SEARCH_CHUNKS = \[([^\]]+)\]", html)
    chunk_urls = re.findall(r'"([^"]+)"', chunks.group(1)) if chunks else []
    if not chunk_urls:
        fail("DIGEST_SEARCH_CHUNKS not found in digests shell")
    for rel in chunk_urls:
        p = os.path.join(BASE, "digests", rel)
        if not os.path.isfile(p):
            fail(f"search chunk missing: digests/{rel}")
        elif os.path.getsize(p) > 25 * 1024 * 1024:
            fail(f"search chunk over 25 MiB: digests/{rel}")


def main():
    pages = html_files()
    print(f"checking {len(pages)} html pages + assets ...")
    for p in pages:
        check_html(p)
    check_assets()
    check_version_params()
    check_src_source_lists()
    check_whats_new_version()
    check_growth()
    check_digest_parity()
    check_digest_body_index()
    check_digest_topic_jumps()
    check_performance_guards()
    check_img_dimensions()
    check_digest_language_format()
    check_digest_screen_read()
    check_collection_cards()
    check_collection_ordering()
    check_digest_split()
    if "--served" in sys.argv:
        check_served()
    print(f"\n{len(FAILURES)} failure(s), {len(WARNINGS)} warning(s)")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
