#!/usr/bin/env python3
"""Link audit for pathofsai.com, built for the digests split.

Phase 2 (2026-12-20): split layout -- shell + digest-meta.js +
per-digest JSONs + search chunks; Screen Read copy links and inline
play facade audited; router must accept every generated copy-link
suffix (sr-*, sr-topic-*, dtranscript-screen, pt-orig-*, clip-*).

Phase 1 (2026-12-20): inventory + verify every link that the digests
split (Cloudflare Pages migration, digests/index.html > 25 MiB) could
break, BEFORE any split edit, so Phase 2 can prove the same set still
resolves afterwards. Read-only: never edits site content.

What it checks (counts + every failure listed):
  1. digest_routes        every digest hash route (canonical via
                          CANONICAL_HASH_BY_NAME / slug(kind-name), the
                          legacy alias buildRegistry also registers,
                          collection-* and archive routes); duplicates
                          and collisions.
  2. search_index_items   every assets/sailib-digest-items.js item hash
                          resolves to a digest route and equals that
                          digest's canonical hash; orphan digest names.
  3. html_digest_links    literal /digests/#... (and ?digest=) links in
                          every site HTML page resolve, incl. the
                          /<anchor> suffix against the target digest's
                          rendered anchors.
  4. per_digest_links     data-driven generated links: copy-link hashes
                          (shareLinkHtml per section/clip/story),
                          prev/next chain (ORDER + event/Aradhana/
                          Full-Length sublists), relatedReading hrefs,
                          fullSatsang/eventParts/previousClips hashes,
                          breadcrumb collection links, and hrefs embedded
                          in digest data fields.
  5. topic_jump_anchors   pt-/pt-orig-/pt-te-/pt-hi-/pt-bn-/clip-*/
                          story-* anchors per section/pane, mirroring
                          the renderers + resolveJumpAnchor contract
                          (same contract tools/check_site.py guards);
                          duplicate anchor ids; panes whose data exists
                          but the renderer never emits.
  6. screen_read          Screen Read inventory as it exists now:
                          sr-<seconds> figure ids (count, uniqueness
                          per digest), sr-topic-<n> heads,
                          dtranscript-screen pane id, and whether the
                          deep-link router regex accepts sr-\\d+,
                          sr-topic-\\d+, dtranscript-screen, pt-orig-\\d+
                          (gaps are baseline FINDINGS, not failures --
                          the Screen Read copy-link feature lands in
                          Phase 2 and must prove its additions).
  7. digest_assets        fullTranscriptFile refs exist under
                          digests/assets/full-transcripts/; Screen Read
                          screenshot refs exist on disk.
  8. local_file_refs      every local href/src (plus loadAssetScript)
                          across site HTML pages exists on disk
                          (relative + root-absolute, ?v/# stripped;
                          data:/mailto:/tel:/javascript: ignored).
  9. external_inventory   external link counts by domain only.
                          Nothing is fetched.

Failures vs findings: a FAILURE is a link/anchor/file that does not
resolve today. A FINDING (warning) is a known baseline gap that does
not by itself break an existing link -- e.g. the router regex not yet
accepting a generated copy-link suffix class, bare YouTube links.
Exit 0 = no failures, 1 = failures, 2 = audit could not run.

Reusable after the split: --root points at any checkout; digest data
is read from digests/index.html inline literals, or, if the split
moves them out, from digests/assets/*.js / digests/*.js /
assets/*digest*.js files carrying the same DIGESTS / CANONICAL
markers. --hashes-out writes the full route set (canonical, legacy,
collection, archive) for a before/after set comparison.

Usage:
  python3 tools/audit_links.py [--root DIR] [--expect-digests N]
      [--json-out PATH] [--report-out PATH] [--hashes-out PATH]
Requires node (digest data is JS literals, same as check_digest_index.py).
"""
import argparse
import collections
import json
import os
import re
import subprocess
import sys
import tempfile
from urllib.parse import unquote, urlparse

KINDMAP = [("readalong", "readalongs"), ("story", "stories"),
           ("primer", "primers"), ("wordplay", "wordplay"),
           ("laughter", "laughter"), ("saint", "saints"),
           ("leela", "leelas"), ("baba", "baba"), ("analogy", "clusters")]
# buildRegistry ORDER: readalongs reversed, then the rest in this order.
ORDER_KINDS = ["readalong", "story", "primer", "wordplay", "laughter",
               "saint", "leela", "baba", "analogy"]

EXTRACTOR = r"""
const fs = require('fs');
let src = '';
for (const p of process.argv.slice(2)) src += fs.readFileSync(p, 'utf8') + '\n';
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
const DIGESTS = eval('(' + extract(src, 'var DIGESTS =', '{', '}') + ')');
for (const key of ['primers','laughter','wordplay','readalongs','stories']) {
  try { DIGESTS[key] = eval('(' + extract(src, 'DIGESTS.' + key + ' =', '[', ']') + ')'); }
  catch (e) { if (!DIGESTS[key]) DIGESTS[key] = []; }
}
const CANON = eval('(' + extract(src, 'var CANONICAL_HASH_BY_NAME =', '{', '}') + ')');
// COLLECTIONS entries carry only:function(d){...}; stub the predicates.
function isAradhana(d){ return false; }
function isAradhana2025(d){ return false; }
let collections = [];
try { collections = eval('(' + extract(src, 'var COLLECTIONS =', '[', ']') + ')')
        .map(c => ({slug: c.slug, name: c.name})); } catch (e) {}
function slug(s){return s.toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-+|-+$/g,"")}
const KINDMAP = {readalong:'readalongs', story:'stories', primer:'primers',
  wordplay:'wordplay', laughter:'laughter', saint:'saints', leela:'leelas',
  baba:'baba', analogy:'clusters'};
function clipTransitions(sections){
  let prev = '', n = 0;
  for (const s of sections || []) {
    const k = s && s.clipTitle ? s.clipTitle : '';
    if (k && k !== prev) { n++; prev = k; }
  }
  return n;
}
function langMeta(sections){
  if (!sections) return null;
  return {count: sections.length,
          ns: sections.map(s => (s && s.n !== undefined) ? s.n : null),
          clips: clipTransitions(sections)};
}
const HREF_RE = /href\s*=\s*["']([^"']+)["']/g;
const BARE_DIGEST_RE = /(?:https?:\/\/pathofsai\.com)?\/digests\/#[A-Za-z0-9_\-\/]+/g;
function collectLinks(d){
  const out = [], seen = new Set();
  function add(field, href){
    const key = field + '\n' + href;
    if (!seen.has(key)) { seen.add(key); out.push({field, href}); }
  }
  function walk(v, field, key){
    if (typeof v === 'string') {
      if ((key === 'video' || key === 'url' || key === 'href') &&
          /^https?:\/\//.test(v)) add(field + '.' + key, v);
      let m; HREF_RE.lastIndex = 0;
      while ((m = HREF_RE.exec(v))) add(field, m[1]);
      BARE_DIGEST_RE.lastIndex = 0;
      while ((m = BARE_DIGEST_RE.exec(v))) add(field, m[0]);
    } else if (Array.isArray(v)) {
      for (const x of v) walk(x, field, key);
    } else if (v && typeof v === 'object') {
      for (const [k, x] of Object.entries(v)) walk(x, field, k);
    }
  }
  for (const [k, v] of Object.entries(d)) walk(v, k, k);
  return out;
}
const out = [];
for (const [kind, key] of Object.entries(KINDMAP)) {
  for (const d of (DIGESTS[key] || [])) {
    const hash = CANON[d.name] || slug(kind + '-' + d.name);
    out.push({
      kind, name: d.name, hash, legacy: slug(kind + '-' + d.name),
      date: d.date || '', video: d.video || '',
      videoPrivate: !!d.videoPrivate,
      quiz: !!d.quiz, topicsNav: !!d.topicsNav,
      summaryInView: !!d.summaryInView, fullLength: d.fullLength === true,
      aradhana: d.aradhana === true, aradhanaYear: d.aradhanaYear || null,
      eventCollection: d.eventCollection || '',
      sections: d.sections ? d.sections.length : 0,
      enClips: clipTransitions(d.sections),
      points: d.points ? d.points.length : 0,
      items: d.items ? d.items.length : 0,
      orig: langMeta(d.originalSections),
      teSec: langMeta(d.teluguSections),
      hiSec: langMeta(d.hindiSections),
      bnSec: langMeta(d.bengaliSections),
      teObj: d.telugu && d.telugu.sections ? d.telugu.sections.length : 0,
      hiObj: d.hindi && d.hindi.sections ? d.hindi.sections.length : 0,
      bnObj: d.bengali && d.bengali.sections ? d.bengali.sections.length : 0,
      summaryTe: !!d.summaryTe, summaryHi: !!d.summaryHi, summaryBn: !!d.summaryBn,
      kpTe: !!d.keyPointGroupsTe, kpHi: !!d.keyPointGroupsHi, kpBn: !!d.keyPointGroupsBn,
      categories: (d.categories || []).map(c => ({id: c.id, stories: (c.stories || []).length})),
      noCaption: (d.noCaptionVideos || []).length,
      fullTranscriptFile: d.fullTranscriptFile || '',
      screenRead: d.screenRead ? {dir: d.screenRead.dir,
        slides: (d.screenRead.slides || []).map(s => ({sec: s.sec, s: s.s, img: s.img,
          p: s.p ?? null, pEn: s.pEn ?? null, pTe: s.pTe ?? null}))} : null,
      clipOriginals: (d.sections || []).map(s => s.clipOriginal || null),
      hasTe: !!(d.teluguSections || d.telugu),
      relatedReading: (d.relatedReading || []).map(x => ({href: x.href, section: x.section})),
      fullSatsangHash: d.fullSatsang ? (d.fullSatsang.hash || '') : '',
      eventParts: (d.eventParts || []).map(x => x.hash || ''),
      previousClips: (d.previousClips || []).flatMap(c => (c.links || []).map(l => l.href)),
      links: collectLinks(d),
    });
  }
}
console.log(JSON.stringify({digests: out, canon: CANON, collections}));
"""


class Audit:
    def __init__(self, root):
        self.root = root
        self.counts = collections.OrderedDict()
        self.failures = []
        self.findings = []
        self.external = collections.Counter()
        self.external_by_source = collections.defaultdict(collections.Counter)

    def count(self, category, key, n=1):
        self.counts.setdefault(category, collections.Counter())[key] += n

    def fail(self, category, source, link, reason):
        self.failures.append({"category": category, "source": source,
                              "link": link, "reason": reason})

    def finding(self, category, source, link, reason):
        self.findings.append({"category": category, "source": source,
                              "link": link, "reason": reason})

    def add_external(self, url, source_kind):
        host = urlparse(url).netloc.lower()
        if host:
            self.external[host] += 1
            self.external_by_source[source_kind][host] += 1


KIND_KEYS = ["saints", "clusters", "leelas", "baba", "primers",
             "laughter", "wordplay", "readalongs", "stories"]


def split_layout(root):
    """Phase 2 layout: meta + per-digest JSONs. Returns (meta, json_dir)
    or None for the pre-split inline layout."""
    meta_path = os.path.join(root, "digests", "assets", "digest-meta.js")
    json_dir = os.path.join(root, "digests", "assets", "digests")
    if not (os.path.isfile(meta_path) and os.path.isdir(json_dir)):
        return None
    meta = json.loads(open(meta_path, encoding="utf-8").read()
                      .split("var DIGEST_META = ", 1)[1].strip().rstrip(";"))
    return meta, json_dir


def digest_data_files(root):
    """Inline today; split layout tomorrow. First file must carry the
    DIGESTS literal, the rest may carry assignments / CANONICAL."""
    candidates = [os.path.join(root, "digests", "index.html")]
    for pattern_dir, pred in [
            (os.path.join(root, "digests", "assets"),
             lambda f: f.endswith(".js")),
            (os.path.join(root, "digests"), lambda f: f.endswith(".js")),
            (os.path.join(root, "assets"),
             lambda f: f.endswith(".js") and "digest" in f)]:
        if os.path.isdir(pattern_dir):
            for fn in sorted(os.listdir(pattern_dir)):
                if pred(fn):
                    candidates.append(os.path.join(pattern_dir, fn))
    files, seen = [], set()
    for p in candidates:
        if p in seen or not os.path.isfile(p):
            continue
        seen.add(p)
        with open(p, encoding="utf-8", errors="replace") as f:
            text = f.read()
        if "var DIGESTS =" in text or "DIGESTS." in text and "= [" in text \
                or "CANONICAL_HASH_BY_NAME" in text:
            files.append((p, text))
    return files


def load_digests(root):
    shell_path = os.path.join(root, "digests", "index.html")
    shell_text = open(shell_path, encoding="utf-8", errors="replace").read()
    split = split_layout(root)
    temp_data = None
    if split:
        # Assemble DIGESTS from meta order + per-digest JSON bodies and
        # feed it to the same extractor, with the shell for CANONICAL /
        # COLLECTIONS / router regex.
        meta, json_dir = split
        assembled = {}
        for key in KIND_KEYS:
            assembled[key] = []
            for m in meta.get(key) or []:
                with open(os.path.join(json_dir, m["hash"] + ".json"),
                          encoding="utf-8") as f:
                    assembled[key].append(json.load(f))
        assembled["analogiesDeep"] = meta.get("analogiesDeep") or []
        fd, temp_data = tempfile.mkstemp(suffix=".js")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write("var DIGESTS = " +
                    json.dumps(assembled, ensure_ascii=False) + ";\n")
        files = [(temp_data, ""), (shell_path, shell_text)]
        data_files = ["digests/index.html",
                      "digests/assets/digest-meta.js",
                      "digests/assets/digests/*.json (per-digest)"]
    else:
        files = digest_data_files(root)
        if not files or not any("var DIGESTS =" in t for _, t in files):
            raise RuntimeError("no file under --root carries 'var DIGESTS ='")
        data_files = [os.path.relpath(p, root) for p, _ in files]
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
        f.write(EXTRACTOR)
        js_path = f.name
    try:
        proc = subprocess.run(["node", js_path] + [p for p, _ in files],
                              capture_output=True, text=True, timeout=300)
    finally:
        os.unlink(js_path)
        if temp_data:
            os.unlink(temp_data)
    if proc.returncode != 0:
        raise RuntimeError(f"digest extractor failed: {proc.stderr.strip()[:400]}")
    data = json.loads(proc.stdout)
    # Router section-suffix regex, read from the page so the audit stays
    # in sync with route() instead of hardcoding yesterday's pattern.
    route_re = None
    for _, text in files:
        m = re.search(r"registry\[base\] && /(\^\(.*?)\)\$/", text)
        if m:
            route_re = "^(" + m.group(1)[2:] + ")$"
            break
    data["route_suffix_re"] = route_re
    data["data_files"] = data_files
    data["shell_text"] = shell_text
    data["split"] = bool(split)
    return data


def html_files(root):
    out = []
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "tools")]
        for fn in files:
            if fn.endswith(".html"):
                out.append(os.path.join(dirpath, fn))
    return sorted(out)


def is_aradhana(d):
    return (not d["aradhanaYear"] == 2025 and not d["eventCollection"]
            and not d["aradhanaYear"]
            and (d["aradhana"] or "Aradhana Day" in d["name"]))


def lang_anchors(prefix, meta):
    """quizLangPane: id pt-<lang>-<section.n>; a missing n renders the
    literal JS string 'undefined'."""
    return [f"pt-{prefix}-{n if n is not None else 'undefined'}"
            for n in meta["ns"]]


def sr_read_anchors(d):
    """Mirror srReadLinkHtml: per screenshot, the paragraph anchor its
    తె/EN caption icon links to (English slide -> pt-te-<sec>-p<pTe>,
    Telugu slide -> pt-<sec>-p<pEn>; p=0 title -> section anchor).
    Slide language per section from clipOriginal, carried forward."""
    en, te, cur = [], [], "en"
    sec_lang = []
    for orig in d.get("clipOriginals") or []:
        if orig:
            cur = "te" if orig.startswith("Telugu") else "en"
        sec_lang.append(cur)
    for sl in d["screenRead"]["slides"]:
        lang = sec_lang[sl["sec"] - 1] if 1 <= sl["sec"] <= len(sec_lang) else "en"
        if lang != "te":
            if not d.get("hasTe"):
                continue
            para = sl["pTe"] if sl.get("pTe") is not None else sl.get("p")
            a = f"pt-te-{sl['sec']}" + (f"-p{para}" if para else "")
            if a not in te:
                te.append(a)
        else:
            para = sl["pEn"] if sl.get("pEn") is not None else sl.get("p")
            a = f"pt-{sl['sec']}" + (f"-p{para}" if para else "")
            if a not in en:
                en.append(a)
    return en, te


def rendered(d):
    """Mirror the renderers: (anchors_by_pane, copy_link_suffixes,
    toc_checks) where toc_checks are (target, pane) data-go jumps that
    resolveJumpAnchor must resolve inside that pane."""
    panes = collections.OrderedDict()
    copy_links, toc = [], []

    def pane(name):
        return panes.setdefault(name, [])

    if d["kind"] == "readalong":
        en = pane("en")
        en += [f"pt-{i}" for i in range(1, d["sections"] + 1)]
        copy_links += [f"pt-{i}" for i in range(1, d["sections"] + 1)]
        en += ["dtranscript", "dkeypoints"]
        if d["quiz"] or d["summaryInView"]:
            en.append("dsummary")
        if d["topicsNav"]:
            en.append("dtopics")
        if d["quiz"]:
            en.append("dquiz")
            en += [f"clip-{i}" for i in range(1, d["enClips"] + 1)]
            copy_links += [f"clip-{i}" for i in range(1, d["enClips"] + 1)]
            en += [f"related-en-{i}" for i in range(1, len(d["relatedReading"]) + 1)]
            for lang, meta, summary, kp in [
                    ("orig", d["orig"], False, False),
                    ("te", d["teSec"], d["summaryTe"], d["kpTe"]),
                    ("hi", d["hiSec"], d["summaryHi"], d["kpHi"]),
                    ("bn", d["bnSec"], d["summaryBn"], d["kpBn"])]:
                if lang == "orig" and not meta:
                    continue
                if lang != "orig" and not summary and not meta:
                    continue
                p = pane(lang)
                if meta:
                    anchors = lang_anchors(lang, meta)
                    p += anchors
                    copy_links += anchors
                    p += [f"clip-{lang}-{i}" for i in range(1, meta["clips"] + 1)]
                    copy_links += [f"clip-{lang}-{i}"
                                   for i in range(1, meta["clips"] + 1)]
                    p.append(f"dtranscript-{lang}")
                    if not d["topicsNav"]:
                        toc += [(a, lang) for a in anchors]
                        toc += [(f"clip-{lang}-{i}", lang)
                                for i in range(1, meta["clips"] + 1)]
                p += [f"related-{lang}-{i}"
                      for i in range(1, len(d["relatedReading"]) + 1)]
                if summary:
                    p.append(f"dsummary-{lang}")
                if kp:
                    p.append(f"dkeypoints-{lang}")
            if d["screenRead"]:
                p = pane("screen")
                p.append("dtranscript-screen")
                secs = sorted({s["sec"] for s in d["screenRead"]["slides"]})
                p += [f"sr-topic-{n}" for n in secs]
                p += [f"sr-{s['s']}" for s in d["screenRead"]["slides"]]
                # Screen Read copy links (Sai, 2026-12-20): pane head,
                # each topic head, each screenshot figcaption.
                copy_links.append("dtranscript-screen")
                copy_links += [f"sr-topic-{n}" for n in secs]
                copy_links += [f"sr-{s['s']}"
                               for s in d["screenRead"]["slides"]]
                _en_a, _te_a = sr_read_anchors(d)
                pane("en").extend(a for a in _en_a if a not in pane("en"))
                if _te_a:
                    pane("te").extend(a for a in _te_a
                                      if a not in pane("te"))
        else:
            # Non-quiz branch (Phase 2 fix): *Sections panes render via
            # quizLangPane exactly like the quiz branch (23 July 2006
            # Telugu); telugu/hindi/bengali OBJECT panes keep their
            # index-numbered anchors.
            for lang, meta, summary, kp in [
                    ("orig", d["orig"], False, False),
                    ("te", d["teSec"], d["summaryTe"], d["kpTe"]),
                    ("hi", d["hiSec"], d["summaryHi"], d["kpHi"]),
                    ("bn", d["bnSec"], d["summaryBn"], d["kpBn"])]:
                if not meta:
                    continue
                p = pane(lang)
                anchors = lang_anchors(lang, meta)
                p += anchors
                copy_links += anchors
                p += [f"clip-{lang}-{i}" for i in range(1, meta["clips"] + 1)]
                copy_links += [f"clip-{lang}-{i}"
                               for i in range(1, meta["clips"] + 1)]
                p.append(f"dtranscript-{lang}")
                if summary:
                    p.append(f"dsummary-{lang}")
                if kp:
                    p.append(f"dkeypoints-{lang}")
            for lang, n in [("te", d["teObj"]), ("hi", d["hiObj"]),
                            ("bn", d["bnObj"])]:
                if n and lang not in panes:
                    p = pane(lang)
                    p += [f"pt-{lang}-{i}" for i in range(1, n + 1)]
                    copy_links += [f"pt-{lang}-{i}" for i in range(1, n + 1)]
                    p += [f"dsummary-{lang}", f"dkeypoints-{lang}",
                          f"dtranscript-{lang}"]
                    toc += [(f"pt-{lang}-{i}", lang) for i in range(1, n + 1)]
            if d["screenRead"]:
                p = pane("screen")
                p.append("dtranscript-screen")
                secs = sorted({s["sec"] for s in d["screenRead"]["slides"]})
                p += [f"sr-topic-{n}" for n in secs]
                p += [f"sr-{s['s']}" for s in d["screenRead"]["slides"]]
                copy_links.append("dtranscript-screen")
                copy_links += [f"sr-topic-{n}" for n in secs]
                copy_links += [f"sr-{s['s']}"
                               for s in d["screenRead"]["slides"]]
                _en_a, _te_a = sr_read_anchors(d)
                pane("en").extend(a for a in _en_a if a not in pane("en"))
                if _te_a:
                    pane("te").extend(a for a in _te_a
                                      if a not in pane("te"))
        if d["topicsNav"]:
            # Clips & topics sits outside the panes; resolveJumpAnchor
            # rewrites pt-N -> pt-<pane>-N, clip-N -> clip-<pane>-N.
            for pane_name in panes:
                if pane_name == "screen":
                    continue
                toc += [(f"pt-{i}", pane_name)
                        for i in range(1, d["sections"] + 1)]
                toc += [(f"clip-{i}", pane_name)
                        for i in range(1, d["enClips"] + 1)]
        elif d["quiz"]:
            toc += [(f"pt-{i}", "en") for i in range(1, d["sections"] + 1)]
            toc += [(f"clip-{i}", "en") for i in range(1, d["enClips"] + 1)]
        else:
            toc += [(f"pt-{i}", "en") for i in range(1, d["sections"] + 1)]
    elif d["kind"] in ("primer", "wordplay", "laughter"):
        en = pane("en")
        en += [f"pt-{i}" for i in range(1, d["sections"] + 1)]
        copy_links += [f"pt-{i}" for i in range(1, d["sections"] + 1)]
        if d["quiz"]:
            en += ["dquiz", "dteachings", "dsummary", "dkeypoints"]
        toc += [(f"pt-{i}", "en") for i in range(1, d["sections"] + 1)]
    elif d["kind"] in ("saint", "leela", "baba"):
        en = pane("en")
        en += [f"pt-{i}" for i in range(1, d["points"] + 1)]
        copy_links += [f"pt-{i}" for i in range(1, d["points"] + 1)]
        toc += [(f"pt-{i}", "en") for i in range(1, d["points"] + 1)]
    elif d["kind"] == "analogy":
        en = pane("en")
        en += [f"pt-{i}" for i in range(1, d["items"] + 1)]
        copy_links += [f"pt-{i}" for i in range(1, d["items"] + 1)]
        toc += [(f"pt-{i}", "en") for i in range(1, d["items"] + 1)]
    elif d["kind"] == "story":
        en = pane("en")
        for cat in d["categories"]:
            en.append(f"storycat-{cat['id']}")
            for i in range(1, cat["stories"] + 1):
                en.append(f"story-{cat['id']}-{i}")
                copy_links.append(f"story-{cat['id']}-{i}")
            toc.append((f"storycat-{cat['id']}", "en"))
        en.append("storycat-pending")
        for j in range(1, d["noCaption"] + 1):
            en.append(f"story-pending-{j}")
            copy_links.append(f"story-pending-{j}")
        toc.append(("storycat-pending", "en"))
    return panes, copy_links, toc


def resolve_jump(target, pane_name, pane_anchors, all_anchors):
    """Mirror resolveJumpAnchor(target) with <pane_name> the .on pane."""
    if pane_name and pane_name != "en":
        candidates = [f"{target}-{pane_name}"]
        m = re.match(r"clip-(\d+)$", target)
        if m:
            candidates.append(f"clip-{pane_name}-{m.group(1)}")
        m = re.match(r"pt-(\d+)$", target)
        if m:
            candidates.append(f"pt-{pane_name}-{m.group(1)}")
        if re.match(r"(dtranscript|dsummary|dkeypoints)$", target):
            candidates.append(f"{target}-{pane_name}")
        for c in candidates:
            if c in pane_anchors:
                return c
    if target in pane_anchors:
        return target
    # Outside-pane ids (dtopics/dquiz) resolve from any pane.
    if target in all_anchors and target in ("dtopics", "dquiz"):
        return target
    return None


def classify_href(href):
    if href.startswith(("data:", "mailto:", "tel:", "javascript:")):
        return "ignored"
    if href.startswith(("http://", "https://", "//")):
        host = urlparse(href if not href.startswith("//")
                        else "https:" + href).netloc.lower()
        if host in ("pathofsai.com", "www.pathofsai.com"):
            return "site_absolute"
        return "external"
    if href.startswith("#"):
        return "fragment"
    return "local"


def digest_hash_of_link(href):
    """Return (hash, suffix) if href points into /digests/, else None."""
    m = re.search(r"(?:^|/)digests/(?:\?[^#]*)?#/?([^/\s\"'<>]+)"
                  r"(?:/([^\s\"'<>]+))?", href)
    if m:
        return m.group(1), m.group(2) or ""
    m = re.search(r"[?&]digest=([^&#\s\"'<>]+)", href)
    if m and "digests" in href:
        return unquote(m.group(1)), ""
    return None


def local_target_exists(root, page_path, href):
    path = unquote(href.split("#")[0].split("?")[0])
    if not path:
        return True
    if path.startswith("/"):
        full = os.path.join(root, path.lstrip("/"))
    else:
        full = os.path.normpath(os.path.join(os.path.dirname(page_path), path))
    if os.path.isdir(full):
        return os.path.isfile(os.path.join(full, "index.html"))
    return os.path.exists(full)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument("--expect-digests", type=int, default=298,
                    help="expected digest count (0 = do not check)")
    ap.add_argument("--json-out")
    ap.add_argument("--report-out")
    ap.add_argument("--hashes-out")
    args = ap.parse_args(argv)
    root = os.path.abspath(args.root)
    audit = Audit(root)
    try:
        data = load_digests(root)
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    digests = data["digests"]
    canon = data["canon"]
    route_re = (re.compile(data["route_suffix_re"])
                if data["route_suffix_re"] else None)
    if route_re is None:
        audit.fail("digest_routes", "digests page", "route()",
                   "section-suffix regex not found in digest data files")

    # ---- 1. digest routes -------------------------------------------
    cat = "digest_routes"
    by_hash, by_name = {}, {}
    legacy_of = {}
    for d in digests:
        audit.count(cat, f"digests:{d['kind']}")
        if d["name"] in by_name:
            audit.fail(cat, d["name"], d["hash"],
                       "duplicate digest name (CANONICAL_HASH_BY_NAME and "
                       "search index key on name)")
        by_name.setdefault(d["name"], d)
        if d["hash"] in by_hash:
            audit.fail(cat, d["name"], f"#{d['hash']}",
                       f"canonical hash collides with "
                       f"{by_hash[d['hash']]['name']!r}")
        by_hash.setdefault(d["hash"], d)
        if d["legacy"] != d["hash"]:
            legacy_of[d["legacy"]] = d
    audit.count(cat, "digests_total", len(digests))
    audit.count(cat, "canonical_routes", len(by_hash))
    audit.count(cat, "legacy_alias_routes", len(legacy_of))
    if args.expect_digests and len(digests) != args.expect_digests:
        audit.fail(cat, "digests page", str(len(digests)),
                   f"expected {args.expect_digests} digests")
    for legacy, d in sorted(legacy_of.items()):
        if legacy in by_hash and by_hash[legacy] is not d:
            audit.fail(cat, d["name"], f"#{legacy}",
                       f"legacy alias shadows canonical route of "
                       f"{by_hash[legacy]['name']!r}")
    audit.count(cat, "canonical_map_entries", len(canon))
    for name, h in sorted(canon.items()):
        if name not in by_name:
            audit.fail(cat, "CANONICAL_HASH_BY_NAME", f"{name!r} -> {h}",
                       "canonical entry for a digest that does not exist")
        elif by_name[name]["hash"] != h:
            audit.fail(cat, "CANONICAL_HASH_BY_NAME", f"{name!r} -> {h}",
                       "canonical entry disagrees with computed hash "
                       f"{by_name[name]['hash']}")
    collection_slugs = [c["slug"] for c in data["collections"]]
    derived = sorted({d["eventCollection"] for d in digests
                      if d["eventCollection"]})
    for slug in derived:
        if slug not in collection_slugs:
            collection_slugs.append(slug)
    collection_routes = {f"collection-{s}" for s in collection_slugs}
    archive_routes = {"satsang-archive", "saints-archive"}
    audit.count(cat, "collection_routes", len(collection_routes))
    audit.count(cat, "archive_routes", len(archive_routes))
    registry = set(by_hash) | set(legacy_of) | collection_routes | archive_routes
    audit.count(cat, "registry_routes_total", len(registry))
    for route in sorted(collection_routes | archive_routes):
        if route in by_hash or route in legacy_of:
            audit.fail(cat, "buildRegistry", f"#{route}",
                       "collection/archive route collides with a digest route")

    # Rendered anchors per digest (shared by several categories).
    anchors_of, panes_of, copy_of = {}, {}, {}
    for d in digests:
        panes, copy_links, toc = rendered(d)
        panes_of[d["hash"]] = panes
        anchors_of[d["hash"]] = {a for p in panes.values() for a in p}
        copy_of[d["hash"]] = copy_links
        d["_toc"] = toc

    def check_digest_link(category, source, href, hash_, suffix):
        audit.count(category, "checked")
        if hash_ not in registry:
            audit.fail(category, source, href,
                       f"hash #{hash_} is not a digest/collection/archive route")
            return
        if hash_ in legacy_of and hash_ not in by_hash:
            audit.count(category, "via_legacy_alias")
        if suffix:
            target = by_hash.get(hash_) or legacy_of.get(hash_)
            if target is None:
                audit.fail(category, source, href,
                           "section suffix on a non-digest route")
            elif suffix not in anchors_of[target["hash"]]:
                audit.fail(category, source, href,
                           f"anchor {suffix!r} not rendered by "
                           f"{target['name']!r}")
            elif route_re and not route_re.match(suffix):
                audit.finding(category, source, href,
                              f"anchor exists but router regex does not "
                              f"accept suffix {suffix!r} on a fresh load")

    # ---- 2. search index items --------------------------------------
    cat = "search_index_items"
    index_path = os.path.join(root, "assets", "sailib-digest-items.js")
    if not os.path.isfile(index_path):
        audit.fail(cat, "assets/sailib-digest-items.js", "", "file missing")
        items = []
    else:
        text = open(index_path, encoding="utf-8").read()
        items = json.loads(text.split("=", 1)[1].strip().rstrip(";"))
    audit.count(cat, "items", len(items))
    audit.count(cat, "distinct_hashes", len({i.get("h") for i in items}))
    audit.count(cat, "distinct_digests", len({i.get("d") for i in items}))
    for i in items:
        audit.count(cat, "checked")
        d = by_name.get(i.get("d"))
        if d is None:
            audit.fail(cat, "assets/sailib-digest-items.js",
                       f"{i.get('d')!r} h={i.get('h')}",
                       "index item for a digest that does not exist")
        elif i.get("h") != d["hash"]:
            audit.fail(cat, "assets/sailib-digest-items.js",
                       f"{i.get('d')!r} h={i.get('h')}",
                       f"index hash != canonical hash {d['hash']}")
        elif i.get("h") not in registry:
            audit.fail(cat, "assets/sailib-digest-items.js",
                       f"h={i.get('h')}", "index hash not in registry")
    indexed = {i.get("d") for i in items}
    for d in digests:
        if d["name"] not in indexed:
            audit.fail(cat, d["name"], f"#{d['hash']}",
                       "digest has no search-index items (invisible to "
                       "home search)")

    # ---- 8+3+9. HTML pages: local refs, digest links, external ------
    pages = html_files(root)
    audit.count("local_file_refs", "html_pages", len(pages))
    attr_re = re.compile(r'\b(?:href|src)\s*=\s*"([^"]*)"')
    lazy_re = re.compile(r'loadAssetScript\("([^"]+)"\)')
    for page in pages:
        rel = os.path.relpath(page, root)
        html = open(page, encoding="utf-8", errors="replace").read()
        refs = [(m, "href/src") for m in attr_re.findall(html)]
        refs += [(m, "loadAssetScript") for m in lazy_re.findall(html)]
        for href, how in refs:
            if not href or href == "#" or "'" in href or "+" in href \
                    or "${" in href or " " in href or href.endswith("-") \
                    or href.endswith("/#") or href.endswith("#"):
                continue  # JS template fragment, not a literal link
            kind = classify_href(href)
            if kind == "ignored":
                audit.count("local_file_refs", "ignored_scheme")
                continue
            if kind == "external":
                audit.add_external(href, "html")
                continue
            if kind == "fragment":
                audit.count("local_file_refs", "fragment_only")
                # A bare #hash on the digests page itself is a route.
                if rel == os.path.join("digests", "index.html"):
                    h = href[1:].lstrip("/")
                    if h and "/" not in h:
                        check_digest_link("html_digest_links", rel, href, h, "")
                continue
            path = href
            if kind == "site_absolute":
                path = urlparse(href).path
                if urlparse(href).query:
                    path += "?" + urlparse(href).query
                if urlparse(href).fragment:
                    path += "#" + urlparse(href).fragment
            dl = digest_hash_of_link(path)
            if dl and rel != os.path.join("digests", "index.html"):
                audit.count("html_digest_links", "links")
                check_digest_link("html_digest_links", rel, href, dl[0], dl[1])
            audit.count("local_file_refs", "checked")
            if not local_target_exists(root, page, path):
                audit.fail("local_file_refs", rel, href,
                           f"local {how} target missing on disk")

    # ---- 4. per-digest generated + embedded links -------------------
    cat = "per_digest_links"
    order = []
    for kind in ORDER_KINDS:
        group = [d for d in digests if d["kind"] == kind]
        if kind == "readalong":
            group = group[::-1]
        order += group
    audit.count(cat, "prev_next_order_entries", len(order))
    seen_order = set()
    for d in order:
        if d["hash"] in seen_order:
            audit.fail(cat, d["name"], f"#{d['hash']}",
                       "digest appears twice in prev/next ORDER")
        seen_order.add(d["hash"])
    # prev/next links actually rendered: sublist members step within
    # their sublist, everyone else within ORDER.
    def sublist(d):
        if d["eventCollection"]:
            return [x for x in order
                    if x["eventCollection"] == d["eventCollection"]]
        if is_aradhana(d):
            return [x for x in order if is_aradhana(x)]
        if d["aradhanaYear"] == 2025:
            return [x for x in order if x["aradhanaYear"] == 2025]
        if d["fullLength"]:
            return [x for x in order if x["fullLength"]]
        return order
    for d in order:
        lst = sublist(d)
        idx = next(i for i, x in enumerate(lst) if x is d)
        for j, label in [(idx - 1, "prev"), (idx + 1, "next")]:
            if 0 <= j < len(lst):
                audit.count(cat, f"prev_next_{label}_links")
                if lst[j]["hash"] not in registry:
                    audit.fail(cat, d["name"], f"#{lst[j]['hash']}",
                               f"{label} digest route does not resolve")
    for d in digests:
        src = f"digest {d['name']!r} (#{d['hash']})"
        # copy links
        for suffix in copy_of[d["hash"]]:
            audit.count(cat, "copy_links")
            if suffix not in anchors_of[d["hash"]]:
                audit.fail(cat, src,
                           f"https://pathofsai.com/digests/#{d['hash']}/{suffix}",
                           "copy-link anchor not rendered")
            elif route_re and not route_re.match(suffix):
                suffix_class = re.sub(r"\d+", "N", suffix)
                audit.count(cat, f"copy_links_router_rejected:{suffix_class}")
                audit.finding(
                    cat, src,
                    f"https://pathofsai.com/digests/#{d['hash']}/{suffix}",
                    "copy-link suffix not accepted by router regex on a "
                    "fresh load")
        # breadcrumb / back-link collection route
        crumb = None
        if d["eventCollection"]:
            crumb = f"collection-{d['eventCollection']}"
        elif d["aradhanaYear"] == 2025:
            crumb = "collection-aradhana-2025"
        elif is_aradhana(d):
            crumb = "collection-aradhana-2026"
        elif d["fullLength"]:
            crumb = "collection-full-length-satsangs"
        if crumb:
            audit.count(cat, "breadcrumb_collection_links")
            if crumb not in registry:
                audit.fail(cat, src, f"#{crumb}",
                           "breadcrumb collection route does not resolve")
        # relatedReading
        for x in d["relatedReading"]:
            audit.count(cat, "related_reading_links")
            href = x["href"] or ""
            dl = digest_hash_of_link(href)
            if dl:
                check_digest_link(cat, src + " relatedReading", href,
                                  dl[0], dl[1])
            elif classify_href(href) == "external":
                audit.add_external(href, "digest_data")
            elif classify_href(href) == "fragment":
                h = href[1:].lstrip("/")
                check_digest_link(cat, src + " relatedReading", href,
                                  h.split("/")[0],
                                  h.split("/", 1)[1] if "/" in h else "")
            elif not local_target_exists(
                    root, os.path.join(root, "digests", "index.html"), href):
                audit.fail(cat, src + " relatedReading", href,
                           "related-reading local target missing on disk")
            if x["section"] is not None:
                audit.count(cat, "related_reading_asterisks")
                if not (1 <= x["section"] <= d["sections"]):
                    audit.fail(cat, src + " relatedReading", href,
                               f"asterisk section {x['section']} outside "
                               f"1..{d['sections']}")
        # cross-digest hash fields
        for field, hashes in [("fullSatsang.hash", [d["fullSatsangHash"]]),
                              ("eventParts[].hash", d["eventParts"])]:
            for h in hashes:
                if not h:
                    continue
                audit.count(cat, f"{field}_links")
                check_digest_link(cat, f"{src} {field}", f"#{h}",
                                  h.split("/")[0],
                                  h.split("/", 1)[1] if "/" in h else "")
        for href in d["previousClips"]:
            audit.count(cat, "previous_clips_links")
            dl = digest_hash_of_link(href)
            if dl:
                check_digest_link(cat, src + " previousClips", href,
                                  dl[0], dl[1])
            elif classify_href(href) == "external":
                audit.add_external(href, "digest_data")
            elif classify_href(href) == "fragment":
                h = href[1:].lstrip("/")
                check_digest_link(cat, src + " previousClips", href,
                                  h.split("/")[0],
                                  h.split("/", 1)[1] if "/" in h else "")
            elif not local_target_exists(
                    root, os.path.join(root, "digests", "index.html"), href):
                audit.fail(cat, src + " previousClips", href,
                           "previous-clips local target missing on disk")
        # hrefs embedded in digest data fields (html bodies, lead, ...)
        for link in d["links"]:
            href = link["href"]
            if "'" in href or "+" in href or " " in href:
                continue
            kind = classify_href(href)
            if kind == "external":
                audit.add_external(href, "digest_data")
                # .video/.url fields are bare by design (renderers append
                # &t=); only hrefs embedded in html bodies can violate
                # the exact-timestamp rule as rendered.
                if not link["field"].endswith((".video", ".url", ".href")) \
                        and re.search(r"youtube\.com/watch\?v=[\w-]+$", href):
                    audit.finding(cat, f"{src} field {link['field']}", href,
                                  "bare YouTube link (no &t=) embedded in "
                                  "digest html")
                continue
            if kind == "ignored":
                continue
            dl = digest_hash_of_link(href)
            if dl:
                audit.count(cat, "embedded_digest_links")
                check_digest_link(cat, f"{src} field {link['field']}",
                                  href, dl[0], dl[1])
            elif kind == "fragment":
                h = href[1:].lstrip("/")
                if h and re.fullmatch(r"[a-z0-9][a-z0-9\-]*(/[a-z0-9\-]+)?", h):
                    audit.count(cat, "embedded_fragment_links")
                    check_digest_link(cat, f"{src} field {link['field']}",
                                      href, h.split("/")[0],
                                      h.split("/", 1)[1] if "/" in h else "")
            else:
                path = urlparse(href).path if kind == "site_absolute" else href
                audit.count(cat, "embedded_local_links")
                if not local_target_exists(
                        root, os.path.join(root, "digests", "index.html"), path):
                    audit.fail(cat, f"{src} field {link['field']}", href,
                               "embedded local target missing on disk")

    # ---- 5. topic-jump anchors --------------------------------------
    cat = "topic_jump_anchors"
    for d in digests:
        src = f"digest {d['name']!r} (#{d['hash']})"
        panes = panes_of[d["hash"]]
        for pane_name, anchors in panes.items():
            audit.count(cat, f"anchors:{pane_name}", len(anchors))
            for anchor, n in collections.Counter(anchors).items():
                if n > 1:
                    audit.fail(cat, src, f"#{d['hash']}/{anchor}",
                               f"anchor id rendered {n} times in pane "
                               f"{pane_name!r} (duplicate id)")
        for target, pane_name in d["_toc"]:
            audit.count(cat, "toc_jump_checks")
            if resolve_jump(target, pane_name, set(panes[pane_name]),
                            anchors_of[d["hash"]]) is None:
                audit.fail(cat, src, f"data-go={target!r} pane={pane_name}",
                           "topic-jump target does not resolve in this "
                           "pane (resolveJumpAnchor contract)")
        if d["kind"] == "readalong" and not d["quiz"]:
            for field, meta, pane_name in [
                    ("originalSections", d["orig"], "orig"),
                    ("teluguSections", d["teSec"], "te"),
                    ("hindiSections", d["hiSec"], "hi"),
                    ("bengaliSections", d["bnSec"], "bn")]:
                if meta and pane_name not in panes:
                    audit.fail(cat, src, field,
                               f"{meta['count']} sections of data but the "
                               "non-quiz renderer never emits this pane")
            for field, present, anchor in [
                    ("summaryTe", d["summaryTe"], "dsummary-te"),
                    ("summaryHi", d["summaryHi"], "dsummary-hi"),
                    ("summaryBn", d["summaryBn"], "dsummary-bn")]:
                if present and anchor not in anchors_of[d["hash"]]:
                    audit.fail(cat, src, f"#{d['hash']}/{anchor}",
                               f"top link to {field} summary, anchor not "
                               "rendered")

    # ---- 6. Screen Read inventory -----------------------------------
    cat = "screen_read"
    sr_digests = [d for d in digests if d["screenRead"]]
    audit.count(cat, "digests_with_screen_read", len(sr_digests))
    screen_read_by_digest = [{
        "name": d["name"], "hash": d["hash"],
        "sr_figure_ids": len(d["screenRead"]["slides"]),
        "sr_unique_ids": len({s["s"] for s in d["screenRead"]["slides"]}),
        "sr_topic_heads": len({s["sec"] for s in d["screenRead"]["slides"]}),
        "dtranscript_screen": 1,
    } for d in sr_digests]
    for d in sr_digests:
        src = f"digest {d['name']!r} (#{d['hash']})"
        slides = d["screenRead"]["slides"]
        audit.count(cat, "sr_figure_ids", len(slides))
        secs = sorted({s["sec"] for s in slides})
        audit.count(cat, "sr_topic_heads", len(secs))
        audit.count(cat, "dtranscript_screen_pane_ids", 1)
        for sec in secs:
            if not (1 <= sec <= d["sections"]):
                audit.fail(cat, src, f"sr-topic-{sec}",
                           f"slide section outside 1..{d['sections']}")
        for s_id, n in collections.Counter(
                f"sr-{s['s']}" for s in slides).items():
            if n > 1:
                audit.fail(cat, src, f"#{d['hash']}/{s_id}",
                           f"Screen Read figure id rendered {n} times "
                           "(duplicate id)")
    router_accepts = {}
    for probe in ["sr-2216", "sr-topic-1", "dtranscript-screen",
                  "pt-orig-1", "pt-1", "pt-te-1", "clip-1", "clip-orig-1",
                  "dtranscript-orig", "dsummary-te", "story-pending-1",
                  "pt-1-p1", "pt-te-1-p1"]:
        router_accepts[probe] = bool(route_re and route_re.match(probe))
        audit.count(cat, f"router_accepts:{probe}",
                    1 if router_accepts[probe] else 0)
    for probe in ["sr-2216", "sr-topic-1", "dtranscript-screen", "pt-orig-1",
                  "pt-1-p1", "pt-te-1-p1"]:
        if not router_accepts[probe]:
            audit.fail(cat, "digests page route()", f"#<digest>/{probe}",
                       "router regex does not accept this suffix on a "
                       "fresh load")
    # Renderer contract: copy links beside every screenshot/topic/pane
    # head, lazy inline-play facade, no eager iframe in Screen Read.
    shell = data.get("shell_text", "")
    for needle, why in [
            ("shareLinkHtml(canonical, 'sr-' + sl.s, 'Copy link to this screenshot')",
             "per-screenshot Copy link"),
            ("data-sr-read", "caption read-in-translation icon"),
            ("SR_YT_ICON", "caption YouTube icon"),
            ("shareLinkHtml(canonical, 'sr-topic-' + (i + 1))",
             "per-topic Copy link"),
            ("shareLinkHtml(canonical, 'dtranscript-screen')",
             "Screen Read pane-head Copy link"),
            ("data-sr-play", "inline-play facade button"),
            ("youtube-nocookie.com", "nocookie inline player"), ("controls: 0", "no YouTube chrome"), ("sr-hidden", "no black screen"),
            ("restoreSrPlayer", "single-player restore")]:
        audit.count(cat, f"contract:{needle[:28]}", 1 if needle in shell else 0)
        if needle not in shell:
            audit.fail(cat, "digests/index.html renderScreenReadPane",
                       needle, f"missing Screen Read contract: {why}")
    sr_start = shell.find("function renderScreenReadPane")
    sr_end = shell.find("function renderReadalong", sr_start)
    if sr_start >= 0 and "<iframe" in shell[sr_start:sr_end]:
        audit.fail(cat, "digests/index.html renderScreenReadPane",
                   "<iframe", "eager iframe in Screen Read render -- "
                   "inline play must stay a lazy facade until tapped")
    for d in sr_digests:
        vid = None
        m = re.search(r"[?&]v=([A-Za-z0-9_-]{6,})", d.get("video") or "") or \
            re.search(r"youtube(?:-nocookie)?\.com/(?:live|shorts|embed)/"
                      r"([A-Za-z0-9_-]{6,})", d.get("video") or "") or \
            re.search(r"youtu\.be/([A-Za-z0-9_-]{6,})", d.get("video") or "")
        if m and not d.get("videoPrivate"):
            vid = m.group(1)
        n = len(d["screenRead"]["slides"])
        audit.count(cat, "sr_copy_links", n + len(
            {s["sec"] for s in d["screenRead"]["slides"]}) + 1)
        audit.count(cat, "sr_play_facades", n if vid else 0)
        if not vid:
            audit.finding(cat, f"digest {d['name']!r}", d.get("video", ""),
                          "no embeddable video id -- inline play "
                          "unavailable, Watch link only")

    # ---- 7. digest assets -------------------------------------------
    cat = "digest_assets"
    ft_dir = os.path.join(root, "digests", "assets", "full-transcripts")
    referenced_ft = set()
    for d in digests:
        if d["fullTranscriptFile"]:
            audit.count(cat, "full_transcript_refs")
            referenced_ft.add(d["fullTranscriptFile"])
            if not os.path.isfile(os.path.join(ft_dir,
                                               d["fullTranscriptFile"])):
                audit.fail(cat, f"digest {d['name']!r}",
                           f"digests/assets/full-transcripts/"
                           f"{d['fullTranscriptFile']}",
                           "fullTranscript asset missing on disk")
        if d["screenRead"]:
            for s in d["screenRead"]["slides"]:
                audit.count(cat, "screen_read_screenshot_refs")
                rel = os.path.join("digests", d["screenRead"]["dir"], s["img"])
                if not os.path.isfile(os.path.join(root, rel)):
                    audit.fail(cat, f"digest {d['name']!r}", rel,
                               "Screen Read screenshot missing on disk")
    if os.path.isdir(ft_dir):
        on_disk = {f for f in os.listdir(ft_dir) if f.endswith(".json")}
        audit.count(cat, "full_transcript_files_on_disk", len(on_disk))
        for orphan in sorted(on_disk - referenced_ft):
            audit.finding(cat, "digests/assets/full-transcripts/", orphan,
                          "full-transcript file not referenced by any digest")
    if data.get("split"):
        max_file = 25 * 1024 * 1024
        json_dir = os.path.join(root, "digests", "assets", "digests")
        total = 0
        largest = 0
        for d in digests:
            p = os.path.join(json_dir, d["hash"] + ".json")
            audit.count(cat, "per_digest_json_refs")
            if not os.path.isfile(p):
                audit.fail(cat, f"digest {d['name']!r}",
                           f"digests/assets/digests/{d['hash']}.json",
                           "per-digest JSON missing on disk")
            else:
                size = os.path.getsize(p)
                total += size
                largest = max(largest, size)
                if size > max_file:
                    audit.fail(cat, f"digest {d['name']!r}", p,
                               "per-digest JSON over 25 MiB")
        audit.count(cat, "per_digest_json_total_bytes", total)
        audit.count(cat, "per_digest_json_largest_bytes", largest)
        shell_size = os.path.getsize(os.path.join(
            root, "digests", "index.html"))
        audit.count(cat, "shell_bytes", shell_size)
        if shell_size > max_file:
            audit.fail(cat, "digests/index.html", str(shell_size),
                       "shell over 25 MiB")
        for rel in ["digests/assets/digest-meta.js"]:
            p = os.path.join(root, rel)
            audit.count(cat, "meta_bytes",
                        os.path.getsize(p) if os.path.isfile(p) else 0)
            if not os.path.isfile(p) or os.path.getsize(p) > max_file:
                audit.fail(cat, rel, "", "digest meta missing or >25 MiB")
        shell = data.get("shell_text", "")
        m = re.search(r"DIGEST_SEARCH_CHUNKS = \[([^\]]+)\]", shell)
        chunks = re.findall(r'"([^"]+)"', m.group(1)) if m else []
        if not chunks:
            audit.fail(cat, "digests/index.html", "DIGEST_SEARCH_CHUNKS",
                       "search chunk list not found in shell")
        for rel in chunks:
            p = os.path.join(root, "digests", rel)
            audit.count(cat, "search_chunk_refs")
            if not os.path.isfile(p):
                audit.fail(cat, "digests/index.html", rel,
                           "search chunk missing on disk")
            elif os.path.getsize(p) > max_file:
                audit.fail(cat, "digests/index.html", rel,
                           "search chunk over 25 MiB")

    # Bare YouTube links in data JS (known check_site warning class).
    assets_dir = os.path.join(root, "assets")
    if os.path.isdir(assets_dir):
        for fn in sorted(os.listdir(assets_dir)):
            if fn.endswith(".js"):
                text = open(os.path.join(assets_dir, fn),
                            encoding="utf-8", errors="replace").read()
                for m in re.finditer(r"youtube\.com/watch\?v=([\w-]+)", text):
                    tail = text[m.end():m.end() + 40].split('"')[0].split("'")[0]
                    if "&t=" not in tail:
                        audit.finding("external_inventory", f"assets/{fn}",
                                      f"https://www.youtube.com/watch?v={m.group(1)}",
                                      "bare YouTube link (no &t=) in data JS")

    result = {
        "root": root,
        "data_files": data["data_files"],
        "route_suffix_re": data["route_suffix_re"],
        "router_accepts": router_accepts,
        "screen_read_by_digest": screen_read_by_digest,
        "counts": {k: dict(sorted(v.items()))
                   for k, v in audit.counts.items()},
        "external_by_domain": dict(audit.external.most_common()),
        "external_by_source": {k: dict(v.most_common())
                               for k, v in audit.external_by_source.items()},
        "canonical_hashes": sorted(by_hash),
        "legacy_hashes": sorted(legacy_of),
        "collection_routes": sorted(collection_routes),
        "archive_routes": sorted(archive_routes),
        "failures": audit.failures,
        "findings": audit.findings,
    }

    if args.hashes_out:
        os.makedirs(os.path.dirname(os.path.abspath(args.hashes_out)),
                    exist_ok=True)
        with open(args.hashes_out, "w", encoding="utf-8") as f:
            for label, hashes in [("canonical", sorted(by_hash)),
                                  ("legacy", sorted(legacy_of)),
                                  ("collection", sorted(collection_routes)),
                                  ("archive", sorted(archive_routes))]:
                for h in hashes:
                    f.write(f"{label}\t{h}\n")
    if args.json_out:
        os.makedirs(os.path.dirname(os.path.abspath(args.json_out)),
                    exist_ok=True)
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=1)
    report = build_report(result)
    if args.report_out:
        os.makedirs(os.path.dirname(os.path.abspath(args.report_out)),
                    exist_ok=True)
        with open(args.report_out, "w", encoding="utf-8") as f:
            f.write(report)
    print(report)
    return 1 if audit.failures else 0


def _grouped(entries, limit=12):
    """Group by (category, reason-class) for the human report; the JSON
    carries every entry verbatim."""
    groups = collections.OrderedDict()
    for e in entries:
        key = (e["category"], re.sub(r"\d+", "N", e["reason"]))
        groups.setdefault(key, []).append(e)
    lines = []
    for (category, _), group in groups.items():
        reasons = {e["reason"] for e in group}
        label = group[0]["reason"] if len(reasons) == 1 else \
            re.sub(r"\d+", "N", group[0]["reason"])
        lines.append(f"### {category} — {len(group)} × {label}")
        for e in group[:limit]:
            lines.append(f"- `{e['source']}` → `{e['link']}`")
        if len(group) > limit:
            lines.append(f"- … and {len(group) - limit} more "
                         "(full list in audit.json)")
        lines.append("")
    return lines


def build_report(result):
    counts = result["counts"]
    lines = ["# Link baseline audit — pathofsai.com digests split", ""]
    lines.append(f"- Root: `{result['root']}`")
    lines.append(f"- Digest data files: "
                 f"{', '.join('`' + p + '`' for p in result['data_files'])}")
    lines.append(f"- Router section-suffix regex: "
                 f"`{result['route_suffix_re']}`")
    verdict = ("RED — failures below" if result["failures"]
               else "GREEN — no failures")
    lines.append(f"- Verdict: **{verdict}** "
                 f"({len(result['failures'])} failures, "
                 f"{len(result['findings'])} baseline findings)")
    lines.append("")
    lines.append("## Counts")
    lines.append("")
    for category in ["digest_routes", "search_index_items",
                     "html_digest_links", "per_digest_links",
                     "topic_jump_anchors", "screen_read", "digest_assets",
                     "local_file_refs"]:
        if category not in counts:
            continue
        lines.append(f"### {category}")
        for k, v in counts[category].items():
            lines.append(f"- {k}: {v}")
        lines.append("")
    lines.append("### external_inventory (by domain, not fetched)")
    for host, n in result["external_by_domain"].items():
        lines.append(f"- {host}: {n}")
    lines.append("")
    lines.append("### screen_read_by_digest")
    for row in result.get("screen_read_by_digest", []):
        lines.append(f"- {row['name']} (`#{row['hash']}`): "
                     f"{row['sr_figure_ids']} sr-<seconds> figures "
                     f"({row['sr_unique_ids']} unique), "
                     f"{row['sr_topic_heads']} sr-topic-<n> heads, "
                     f"{row['dtranscript_screen']} dtranscript-screen")
    lines.append("")
    lines.append("## Router acceptance (fresh-load deep links)")
    lines.append("")
    for probe, ok in result["router_accepts"].items():
        lines.append(f"- `#<digest>/{probe}`: "
                     f"{'accepted' if ok else 'NOT accepted'}")
    lines.append("")
    lines.append(f"## Failures ({len(result['failures'])})")
    lines.append("")
    if result["failures"]:
        lines += _grouped(result["failures"])
    else:
        lines += ["None.", ""]
    lines.append(f"## Baseline findings ({len(result['findings'])})")
    lines.append("")
    lines.append("Known gaps that do not break an existing resolving "
                 "link; Phase 2 must not regress these and the Screen "
                 "Read copy-link work should close the sr-*/pt-orig-* "
                 "router gaps.")
    lines.append("")
    if result["findings"]:
        lines += _grouped(result["findings"])
    else:
        lines += ["None.", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())
