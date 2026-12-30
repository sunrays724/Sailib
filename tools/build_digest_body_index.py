#!/usr/bin/env python3
"""Build the compact home-search digest body index.

Home search matches digests on section titles/aliases
(assets/sailib-digest-items.js). Words that live only in a digest's body
text (e.g. "Cadillac", 2026-12-28) never surfaced there. This builds a
compact inverted index word -> digests from the reader-visible text of
each digest JSON plus its full transcript, so home search can find any
word in any digest without downloading the ~34 MB of raw search chunks.

Parity rule (2026-12-29 audit): every indexed word must be locatable by
the home snippet finder (findDigestPassage in index.html /
home_split/assets/home-js-3.js), or the result card shows a title with
no context and no passage link -- the exact complaint that prompted
snippets. So this builder indexes ONLY the fields that finder searches:
section titles/clip titles/bodies in every language pane, points/items,
summary/intro/inBrief/lead and their Telugu/Hindi/Bengali counterparts,
key points, quiz question/options/why, and the full transcript
(en/orig/te). Editorial notes about the digest, video URLs/IDs, file
names, categories and other metadata are excluded: they are not
Guruji's words and they flooded results (youtube/mcq/json/ft...).
Full-transcript-only words were previously invisible on home search
(89,792 word-digest pairs); they are included now.

Output: assets/sailib-digest-body-index.js
  window.SAILIB_DIGEST_BODY = {hashes: [...], words: "word:d,d;..."}
Postings are delta-encoded base36 indices into hashes, each followed by
"+<bucket>" when the word occurs more than once in that digest
(bucket 1=2, 2=3-5, 3=6-10, 4=11-25, 5=26+; home ranks body hits by it).

Regenerate whenever a digest or full transcript changes (new/changed
digest), and bump the ?v on sailib-digest-body-index.js in index.html,
home_split/index.html (then tools/sync_home.py) in the same commit.
tools/check_site.py verifies hash parity with the digest-search chunks
and that no metadata tokens leak back in.
"""
import json
import pathlib
import re
import sys
import unicodedata

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Same stopwords home search drops from queries (index.html STOPWORDS):
# a word the query side discards never needs a posting.
STOPWORDS = set(
    (
        "about the a an and or of in on at to for with is are was were be been "
        "by from as it its this that these those he she they we you i my his her "
        "their our what when where which who how why do does did has have had "
        "will would can could should not no yes so if then than too very just "
        "me him us them there here say said says saying tell tells telling told "
        "talk talks talked talking speak speaks speaking spoke spoken discuss "
        "discusses discussed discussing mention mentions mentioned mentioning "
        "explain explains explained explaining describe describes described mean "
        "means meant meaning"
    ).split()
)


def word_split(text):
    """Mirror home wordSplit: lowercase runs of letters/marks/numbers."""
    words, cur = [], []
    for ch in text.lower():
        if unicodedata.category(ch)[0] in "LMN":
            cur.append(ch)
        elif cur:
            words.append("".join(cur))
            cur = []
    if cur:
        words.append("".join(cur))
    return words


def b36(n):
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    out = ""
    while True:
        out = digits[n % 36] + out
        n //= 36
        if not n:
            return out


SECTION_LISTS = ("sections", "originalSections", "teluguSections",
                 "hindiSections", "bengaliSections")
SUMMARY_FIELDS = ("summary", "intro", "inBrief", "lead",
                  "summaryTe", "summaryHi", "summaryBn")
KEYPOINT_FIELDS = ("keyPointGroups", "keyPointGroupsTe",
                   "keyPointGroupsHi", "keyPointGroupsBn")


def plain(value):
    """Strip tags and decode entities, mirroring digestPlainText."""
    import html as htmlmod
    text = re.sub(r"<[^>]+>", " ", str(value or ""))
    return htmlmod.unescape(text)


def keypoint_text(groups):
    parts = []
    for group in groups or []:
        if isinstance(group, dict):
            parts.append(group.get("title") or "")
            parts.extend(group.get("points") or [])
    return " ".join(parts)


def digest_text(data):
    """Reader-visible, snippet-locatable text only -- see module docstring.
    Keep this field list in lockstep with findDigestPassage."""
    parts = []
    for key in SECTION_LISTS:
        for section in data.get(key) or []:
            if isinstance(section, dict):
                parts += [section.get("title") or "",
                          section.get("clipTitle") or "",
                          plain(section.get("html") or section.get("body")
                                or section.get("text") or "")]
    for point in data.get("points") or []:
        if isinstance(point, dict):
            parts += [point.get("title") or "", plain(point.get("html") or "")]
    for item in data.get("items") or []:
        if isinstance(item, dict):
            parts += [item.get("name") or "", item.get("teaching") or "",
                      item.get("analogy") or "", item.get("point") or ""]
    for key in SUMMARY_FIELDS:
        if data.get(key):
            parts.append(plain(data[key]))
    for key in KEYPOINT_FIELDS:
        parts.append(keypoint_text(data.get(key)))
    for q in data.get("quiz") or []:
        if isinstance(q, dict):
            parts += [q.get("q") or "", " ".join(q.get("options") or []),
                      q.get("why") or ""]
    telugu = data.get("telugu")
    if isinstance(telugu, dict):
        parts.append(plain(telugu.get("inBrief") or ""))
        parts.append(keypoint_text(telugu.get("keyPointGroups")))
        for section in telugu.get("sections") or []:
            if isinstance(section, dict):
                parts += [section.get("title") or "",
                          plain(section.get("html") or "")]
    ft_file = data.get("fullTranscriptFile")
    if ft_file:
        ft_path = ROOT / "digests/assets/full-transcripts" / ft_file
        if ft_path.exists():
            ft = json.loads(ft_path.read_text(encoding="utf-8"))
            parts += [ft.get(k) or "" for k in ("en", "orig", "te")]
    return " ".join(parts)


def main():
    hashes = set()
    for chunk in sorted((ROOT / "digests/assets").glob("digest-search-*.json")):
        hashes.update(json.loads(chunk.read_text(encoding="utf-8")))
    if not hashes:
        print("no digest-search chunks found", file=sys.stderr)
        return 1
    texts = {}
    for h in sorted(hashes):
        path = ROOT / "digests/assets/digests" / (h + ".json")
        if not path.exists():
            print(f"digest JSON missing for {h}", file=sys.stderr)
            return 1
        texts[h] = digest_text(json.loads(path.read_text(encoding="utf-8")))
    hashes = sorted(texts)
    index_of = {h: i for i, h in enumerate(hashes)}
    postings = {}
    for h in hashes:
        counts = {}
        for w in word_split(texts[h]):
            if len(w) < 2 or w in STOPWORDS:
                continue
            counts[w] = min(counts.get(w, 0) + 1, 99)
        for w, c in counts.items():
            postings.setdefault(w, []).append((index_of[h], c))
    parts = []
    for w in sorted(postings):
        entries = postings[w]
        encoded = []
        prev = 0
        for i, (idx, c) in enumerate(entries):
            delta = idx if i == 0 else idx - prev
            prev = idx
            bucket = 0 if c < 2 else 1 if c == 2 else 2 if c <= 5 else 3 if c <= 10 else 4 if c <= 25 else 5
            encoded.append(b36(delta) + ("+" + str(bucket) if bucket else ""))
        parts.append(w + ":" + ",".join(encoded))
    payload = {"hashes": hashes, "words": ";".join(parts)}
    out = ROOT / "assets/sailib-digest-body-index.js"
    out.write_text(
        "window.SAILIB_DIGEST_BODY = "
        + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        + ";\n",
        encoding="utf-8",
    )
    total = sum(len(v) for v in postings.values())
    print(
        f"digests: {len(hashes)} | words: {len(postings)} | postings: {total} "
        f"| {out.name}: {out.stat().st_size} bytes"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
