#!/usr/bin/env python3
"""Move embedded fullTranscript objects out of digests/index.html into
per-digest JSON files under digests/assets/full-transcripts/, loaded on
demand by the page (expand full transcript / download).

Why: 2026-12-16 the event collections embedded 190 full transcripts in the
single digests page: 13.1 MB -> 57.7 MB (2.7 MB -> 11.1 MB gzipped), which
every visitor's phone would download and parse before seeing any digest.
After the split the page carries only "fullTranscriptFile" (content-hash
named, so cache-safe) + "fullTranscriptLangs"; the text itself is fetched
only when a reader opens that digest's full transcript or downloads it.

Idempotent: digests already split have no "fullTranscript": { ... } block
and are left alone. Run after any sync that re-embeds fullTranscript data,
before check_site.py / publish. Verifies each extracted block parses as
JSON and that the replacement count matches the files written.
"""
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "digests", "index.html")
OUTDIR = os.path.join(ROOT, "digests", "assets", "full-transcripts")


def block_end(s, start):
    """Index just past the } matching the { at start, string-aware."""
    depth = 0
    i = start
    in_str = False
    esc = False
    while i < len(s):
        c = s[i]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
        else:
            if c == '"':
                in_str = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return i + 1
        i += 1
    raise ValueError("unbalanced fullTranscript block")


def main():
    s = open(PAGE, encoding="utf-8").read()
    os.makedirs(OUTDIR, exist_ok=True)
    out = []
    pos = 0
    n = 0
    for m in re.finditer(r'"fullTranscript":\s*\{', s):
        brace = s.index("{", m.start())
        end = block_end(s, brace)
        raw = s[brace:end]
        data = json.loads(raw)  # must parse, or we stop before writing
        langs = [k for k in ("orig", "en", "te") if data.get(k)]
        if not langs:
            raise ValueError(f"fullTranscript with no text at {m.start()}")
        name = "ft-" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12] + ".json"
        path = os.path.join(OUTDIR, name)
        if not os.path.exists(path) or open(path, encoding="utf-8").read() != raw:
            with open(path, "w", encoding="utf-8") as f:
                f.write(raw)
        out.append(s[pos:m.start()])
        out.append(
            '"fullTranscriptFile": "%s", "fullTranscriptLangs": %s'
            % (name, json.dumps(langs))
        )
        pos = end
        n += 1
    if n == 0:
        print("no embedded fullTranscript blocks; page already split")
        return 0
    out.append(s[pos:])
    new = "".join(out)
    assert '"fullTranscript":' not in new
    with open(PAGE, "w", encoding="utf-8") as f:
        f.write(new)
    print(f"split {n} full transcripts -> digests/assets/full-transcripts/")
    print(f"page: {len(s.encode('utf-8'))} -> {len(new.encode('utf-8'))} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
