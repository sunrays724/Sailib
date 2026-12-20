#!/usr/bin/env python3
"""Parity proof for the Phase 2 digests split (2026-12-20).

Compares the pre-split digests/index.html (inline DIGESTS, from git)
against the split layout:

  digests/index.html                  slim shell (renderer + routes)
  digests/assets/digest-meta.js       list/collection metadata, 298 digests
  digests/assets/digests/<hash>.json  one full digest body per hash
  digests/assets/digest-search-*.json precomputed search haystacks

Every digest must be field-for-field identical to the pre-split data,
except the explicitly listed anchor fixes below (missing/duplicate
section `n` values that produced pt-orig-undefined / pt-te-undefined
duplicate ids and dead topic jumps in the Phase 1 baseline audit):

  * Nov 10-13, 2023 Aradhana evenings: originalSections had no `n`;
    added sequentially 1..len in section order.
  * Jan 1, 2022 New Year Morning: teluguSections `n` was clip-local
    [3, 4, None, None, None, 1, 2, 3]; renumbered 1..8 (times/titles
    align 1:1 with the English sections).

23 July 2006 needs no data change: its 58 teluguSections were complete
but the non-quiz renderer never emitted the Telugu pane; the shell
renderer now does (quizLangPane in the non-quiz branch).

Usage: python3 tools/check_digest_split_parity.py [--root DIR] [--ref REF]
--ref defaults to the newest commit whose digests/index.html still
carries the inline DIGESTS data. Exit 0 = parity, 1 = mismatch.
Requires node (pre-split data is JS literals).
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

KINDMAP = [("saint", "saints"), ("analogy", "clusters"), ("leela", "leelas"),
           ("baba", "baba"), ("primer", "primers"), ("laughter", "laughter"),
           ("wordplay", "wordplay"), ("readalong", "readalongs"),
           ("story", "stories")]
META_FIELDS = ["name", "summary", "date", "duration", "originalLanguage",
               "eventCollection", "eventLabel", "eventDesc",
               "aradhana", "aradhanaYear", "fullLength"]
# (digest name, field) pairs whose section `n` values may differ.
ALLOWED_N_FIXES = {
    ("November 10, 2023 — Sri Babuji's Aradhana Day 1, Evening Satsang",
     "originalSections"),
    ("November 11, 2023 — Sri Babuji's Aradhana Day 2, Evening Satsang",
     "originalSections"),
    ("November 12, 2023 — Sri Babuji's Aradhana Day 3, Evening Satsang",
     "originalSections"),
    ("November 13, 2023 — Sri Babuji's Aradhana Day 4, Evening Satsang",
     "originalSections"),
    ("January 1, 2022 — New Year Morning Satsang", "teluguSections"),
}
MAX_FILE = 25 * 1024 * 1024  # Cloudflare Pages per-file limit

EXTRACTOR = r"""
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
const DIGESTS = eval('(' + extract(src, 'var DIGESTS =', '{', '}') + ')');
for (const key of ['primers','laughter','wordplay','readalongs','stories']) {
  DIGESTS[key] = eval('(' + extract(src, 'DIGESTS.' + key + ' =', '[', ']') + ')');
}
const CANON = eval('(' + extract(src, 'var CANONICAL_HASH_BY_NAME =', '{', '}') + ')');
console.log(JSON.stringify({DIGESTS, CANON}));
"""


def slug(s):
    import re
    return re.sub(r"^-+|-+$", "", re.sub(r"[^a-z0-9]+", "-", s.lower()))


def find_presplit_ref(root):
    r = subprocess.run(["git", "-C", root, "rev-list", "HEAD", "--",
                        "digests/index.html"],
                       capture_output=True, text=True)
    for ref in r.stdout.splitlines()[:50]:
        show = subprocess.run(["git", "-C", root, "show",
                               f"{ref}:digests/index.html"],
                              capture_output=True, text=True)
        if "DIGESTS.readalongs = [" in show.stdout and \
                len(show.stdout) > 10_000_000:
            return ref
    return None


def load_old(root, ref):
    show = subprocess.run(["git", "-C", root, "show",
                           f"{ref}:digests/index.html"],
                          capture_output=True, text=True)
    if show.returncode != 0:
        raise RuntimeError(f"git show {ref}:digests/index.html failed")
    with tempfile.NamedTemporaryFile("w", suffix=".html",
                                     delete=False) as f:
        f.write(show.stdout)
        page = f.name
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
        f.write(EXTRACTOR)
        js = f.name
    try:
        proc = subprocess.run(["node", js, page], capture_output=True,
                              text=True, timeout=300)
    finally:
        os.unlink(page)
        os.unlink(js)
    if proc.returncode != 0:
        raise RuntimeError(f"extractor failed: {proc.stderr.strip()[:400]}")
    return json.loads(proc.stdout)


def diff_paths(a, b, path=""):
    """Yield dotted paths where a and b differ (deep compare)."""
    if type(a) is not type(b) and not (isinstance(a, (int, float)) and
                                       isinstance(b, (int, float))):
        yield path or "(root)"
        return
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                yield f"{path}.{k}" if path else k
            else:
                yield from diff_paths(a[k], b[k],
                                      f"{path}.{k}" if path else k)
    elif isinstance(a, list):
        if len(a) != len(b):
            yield f"{path}[len {len(a)}!={len(b)}]"
        for i, (x, y) in enumerate(zip(a, b)):
            yield from diff_paths(x, y, f"{path}[{i}]")
    elif a != b:
        yield path or "(root)"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument("--ref", help="pre-split git ref (default: auto-detect)")
    args = ap.parse_args(argv)
    root = os.path.abspath(args.root)
    ref = args.ref or find_presplit_ref(root)
    if not ref:
        print("ERROR: no pre-split ref found; pass --ref", file=sys.stderr)
        return 2
    old = load_old(root, ref)
    old_digests, canon = old["DIGESTS"], old["CANON"]

    meta_path = os.path.join(root, "digests/assets/digest-meta.js")
    meta_text = open(meta_path, encoding="utf-8").read()
    meta = json.loads(meta_text.split("var DIGEST_META = ", 1)[1]
                      .strip().rstrip(";"))
    json_dir = os.path.join(root, "digests/assets/digests")

    errors = []
    checked = 0
    total_json = 0
    largest = (0, "")
    hashes = set()
    for kind, key in KINDMAP:
        old_list = old_digests.get(key) or []
        meta_list = meta.get(key) or []
        if [d["name"] for d in old_list] != [m["name"] for m in meta_list]:
            errors.append(f"{key}: meta order/names differ from pre-split")
            continue
        for old_d, m in zip(old_list, meta_list):
            h = canon.get(old_d["name"]) or slug(kind + "-" + old_d["name"])
            if m.get("hash") != h:
                errors.append(f"{old_d['name']!r}: meta hash {m.get('hash')} "
                              f"!= computed {h}")
            if h in hashes:
                errors.append(f"duplicate hash {h}")
            hashes.add(h)
            path = os.path.join(json_dir, h + ".json")
            if not os.path.isfile(path):
                errors.append(f"{old_d['name']!r}: missing {path}")
                continue
            size = os.path.getsize(path)
            total_json += size
            largest = max(largest, (size, h))
            if size > MAX_FILE:
                errors.append(f"{h}.json is {size} bytes (>25 MiB)")
            new_d = json.load(open(path, encoding="utf-8"))
            # Allowed n fixes: compare with n stripped, then verify the
            # new ns are exactly sequential.
            for name, field in ALLOWED_N_FIXES:
                if old_d["name"] == name and field in new_d:
                    ns = [s.get("n") for s in new_d[field]]
                    if ns != list(range(1, len(ns) + 1)):
                        errors.append(f"{name!r} {field}: fixed ns {ns} "
                                      "are not sequential")
                    for s in new_d[field]:
                        s.pop("n", None)
                    for s in old_d[field]:
                        s.pop("n", None)
            diffs = list(diff_paths(old_d, new_d))
            if diffs:
                errors.append(f"{old_d['name']!r} (#{h}): {len(diffs)} "
                              f"field diffs, first: {diffs[:5]}")
            # Meta fields must be exact copies of the digest fields.
            for f in META_FIELDS:
                if (f in m) != (f in new_d) or m.get(f) != new_d.get(f):
                    errors.append(f"{old_d['name']!r}: meta field {f} "
                                  "differs from digest JSON")
            if key == "clusters":
                names = [it["name"] for it in new_d["items"]]
                if [it.get("name") for it in m.get("items", [])] != names:
                    errors.append(f"{old_d['name']!r}: meta cluster item "
                                  "names differ")
            checked += 1
    if meta.get("analogiesDeep") != old_digests.get("analogiesDeep"):
        errors.append("analogiesDeep differs from pre-split")
    on_disk = {f[:-5] for f in os.listdir(json_dir) if f.endswith(".json")}
    if on_disk != hashes:
        errors.append(f"per-digest JSON set != digest hash set: "
                      f"extra {sorted(on_disk - hashes)[:5]}, "
                      f"missing {sorted(hashes - on_disk)[:5]}")

    # Search chunks: every canonical hash present exactly once.
    search_keys = []
    chunk_sizes = []
    i = 0
    while True:
        p = os.path.join(root, f"digests/assets/digest-search-{i}.json")
        if not os.path.isfile(p):
            break
        chunk_sizes.append(os.path.getsize(p))
        if os.path.getsize(p) > MAX_FILE:
            errors.append(f"digest-search-{i}.json > 25 MiB")
        search_keys += list(json.load(open(p, encoding="utf-8")).keys())
        i += 1
    if sorted(search_keys) != sorted(hashes):
        errors.append(f"search chunk keys ({len(search_keys)}) != digest "
                      f"hashes ({len(hashes)})")

    shell = os.path.join(root, "digests/index.html")
    shell_size = os.path.getsize(shell)
    if shell_size > MAX_FILE:
        errors.append("shell > 25 MiB")
    print(f"pre-split ref: {ref}")
    print(f"digests checked: {checked}/{sum(len(old_digests.get(k) or []) for _, k in KINDMAP)}")
    print(f"shell: {shell_size} bytes | meta: {os.path.getsize(meta_path)} "
          f"bytes | per-digest JSON total: {total_json} bytes, largest "
          f"{largest[0]} bytes ({largest[1]}) | search chunks: "
          f"{chunk_sizes} bytes")
    for e in errors:
        print("ERROR:", e)
    if errors:
        print(f"FAIL: {len(errors)} parity error(s)")
        return 1
    print("OK: split data is field-identical to pre-split "
          "(except the listed n fixes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
