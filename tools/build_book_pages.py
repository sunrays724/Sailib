#!/usr/bin/env python3
"""Regenerate assets/book-pages.js: exact PDF page per book-search passage.

Ground-truth rule (2026-12-13): a page number is emitted ONLY when the
passage's own text is verified on that page of the source PDF (or, for
SBSR, in a page-marked transcription whose printed folios are verified
against the PDF). Anything unverifiable stays null and is listed in the
report. Never carry a page map across an index rebuild that shifts
passage indices: rerun this script and audit the report instead.

Page numbers are PDF pages (1-based), i.e. what `#page=N` opens and what
a PDF viewer's page box shows. For devotees-experiences (3 part PDFs)
the page is within its part; the UI prefixes "Part N" from the ref.

Usage: python3 tools/build_book_pages.py [--dry-run]
Writes assets/book-pages.js and tools/book-pages-report.md.
"""
import bisect
import json
import re
import subprocess
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOME = Path.home()
INDEX_JS = ROOT / "assets" / "sailib-book-index.js"
PAGES_JS = ROOT / "assets" / "book-pages.js"
REPORT = ROOT / "tools" / "book-pages-report.md"

# book id -> list of source PDFs in passage order. Local copies verified
# byte-size-identical to the downloads.saibaba.com read_urls (2026-12-13).
PDF_SOURCES = {
    "bound-to-love": [HOME / "workspace/saipatham-books/publications/Bound_to_love.pdf"],
    "smriti-sumalu": [HOME / "workspace/saipatham-books/publications/SMRITI_SUMALU.pdf"],
    "gp-booklet-en": [HOME / "workspace/saipatham-books/2020/GuruPurnima_Booklet_English.pdf"],
    "gp-booklet-te": [HOME / "workspace/saipatham-books/2020/GuruPurnima_Booklet_Telugu.pdf"],
    "guru-booklet-en": [HOME / "workspace/saipatham-books/2020/Guru_Booklet_English.pdf"],
    "vigraha-en": [HOME / "workspace/saipatham-books/2020/Vigrahapratistas_English.pdf"],
    "satcharitra": [HOME / "workspace/sailib/Sai-Satcharitra.pdf"],
    "babuji-book": [HOME / "workspace/sailib/Babuji.pdf"],
    "devotees-experiences": [
        HOME / f"workspace/sailib/narasimhaswami/devotees-experiences-part{i}.pdf"
        for i in (1, 2, 3)
    ],
    # Downloaded 2026-12-13 from the book's own read_url (Drive uc link);
    # kept with the other book sources so this script stays reproducible.
    "arati-saibaba": [HOME / "workspace/saipatham-books/Arati_Sai_Baba.pdf"],
    # Downloaded 2026-12-13 from the Drive Books folder (link-public).
    # ram-brown: the folder holds 3 variants; the indexed text is
    # "Ram-Browns-Poondi-ExperienceV2.pdf" (5pp, character-identical to
    # the passages), NOT the 8pp Telugu scan first downloaded.
    "naa-nundi-nannu": [HOME / "workspace/saipatham-books/drive-books/naa-nundi-nannu.pdf"],
    "ram-brown-poondi": [HOME / "workspace/saipatham-books/drive-books/ram-brown-poondi.pdf"],
    "small-hand-yours": [HOME / "workspace/saipatham-books/drive-books/small-hand-yours.pdf"],
    # New books integrated 2026-12-13 from the Drive Books folder haul;
    # PDFs also on R2 (files.pathofsai.com/books/<id>.pdf) as read_urls.
    "khaparde-diary": [HOME / "workspace/saipatham-books/drive-books-root/khapardedairy.pdf"],
    "sbsr-en": [HOME / "workspace/saipatham-books/drive-books-root/Saipatham Publications/SBSR_English_Draft.pdf"],
    "saipatham-mag-2002-aug": [HOME / "workspace/drive-books-locked/English/2002-Aug.pdf"],
    "saipatham-mag-2002-sept": [HOME / "workspace/drive-books-locked/English/2002-Sept.pdf"],
    "saipatham-mag-2002-oct": [HOME / "workspace/drive-books-locked/English/2002-Oct.pdf"],
    "saipatham-mag-2002-nov": [HOME / "workspace/drive-books-locked/English/2002-Nov.pdf"],
    "satcharitra-oviovi": [HOME / "workspace/saipatham-books/drive-books-root/SaiLib/SaiSatcharitra_OviOvi.pdf"],
}

# Legacy-PUA-font Telugu books: the PDF text layer is glyph codes
# (U+F0xx), passages are clean Unicode vision transcriptions. A word
# dictionary (Unicode word -> glyph word) was learned 2026-12-13 by
# neighbour-context bootstrapping from seed pairs, cross-book agreement
# filtering, and local-alignment expansion; stored in
# tools/legacy-telugu-dict.json. Each passage opening (80 + 200 words)
# is translated through the dictionary and alignment-scored against
# every page window; a page is emitted only when the best window beats
# every non-adjacent page by >=1.8x at ratio >=0.15, and the start
# page is refined from the first matching block. Sampled claimed pages
# were screen-read verified (ramana p.3/92/101, paripoorna
# p.3/182/212/273). Passage order is NOT book order for
# paripoornatvaaniki (blocks 273-353, 3-212, 184-271), so no
# monotonic constraint is applied.
LEGACY_PUA_SOURCES = {
    "bhagavan-ramana-maharshi": HOME / "workspace/saipatham-books/drive-books/bhagavan-ramana-maharshi.pdf",
    "paripoornatvaaniki-prathiroopam": HOME / "workspace/saipatham-books/drive-books/paripoornatvaaniki-prathiroopam.pdf",
}
LEGACY_DICT = ROOT / "tools" / "legacy-telugu-dict.json"

# SBSR: the PDF text layer is legacy-font PUA gibberish, so passages are
# located in the clean page-marked transcription instead. Printed folio
# N sits on PDF page N+8 (verified: PDF pp.9-21 carry folios 1-13).
SBSR_TXT = HOME / "workspace/saibooks/tools/sbsr-telugu.txt"
SBSR_PDF_OFFSET = 8

# Rose Petals monthly issues (kind rose-petals, id rp-YYYY-mmm) are
# collected in yearly volumes: Vol 1 = 2011 (ROSEPETALS_2011.pdf),
# Vol 2 = 2012, Vol 3 = 2013, Vol 4 = 2014, Vol 5 = 2015. Local copies
# verified byte-size-identical to the downloads.saibaba.com PDFs
# (2026-12-13), which the UI deep-links with #page=N; the issue HTML
# stays as secondary link. Page stored in book-pages.js is the PDF page
# within that year's volume; UI derives the volume from the book id.
ROSE_PETALS_VOLUMES = {
    2011: HOME / "workspace/saipatham-books/drive-books-root/SaiLib/ROSEPETALS_2011.pdf",
    2012: HOME / "workspace/sailib/Rose_Petals_vol_2.pdf",
    2013: HOME / "workspace/sailib/Rose_Petals_vol_3.pdf",
    2014: HOME / "workspace/sailib/Rose_Petals_vol_4.pdf",
    2015: HOME / "workspace/sailib/Rose_Petals_vol_5.pdf",
}

# Books whose page comes from the index itself / existing verified map.
# satcharitra-te: screen-read map. The 2026-12-13 Drive-haul books were
# prepared externally with start-of-passage probes on the claimed page;
# the sequential matcher is NOT authoritative for them (OviOvi chapters
# are in scrambled order in the PDF, so sequential search loses 819
# pages; Khaparde/SBSR-EN heading passages shift by one). Keep their
# verified map; do not re-derive here.
KEEP_EXISTING = {
    "satcharitra-te", "satcharitra-oviovi", "khaparde-diary", "sbsr-en",
    "saipatham-mag-2002-aug", "saipatham-mag-2002-sept",
    "saipatham-mag-2002-oct", "saipatham-mag-2002-nov",
    # Saipatham 1988/1989 vols: English translation passages, exact start
    # page recorded at screen-read time; matcher cannot re-derive (Telugu
    # legacy-font source). khaparde-diary-te: reader passages, no PDF page.
    "saipatham-1988-vol1", "saipatham-1989-vol2", "khaparde-diary-te",
}


def norm(s):
    s = unicodedata.normalize("NFC", s).lower()
    s = re.sub(r"[^\w\s]", " ", s, flags=re.UNICODE)
    return " ".join(s.split())


def pdf_pages(pdf):
    out = subprocess.run(
        ["pdftotext", "-enc", "UTF-8", str(pdf), "-"],
        capture_output=True, text=True, check=True,
    ).stdout
    pages = [norm(p) for p in out.split("\f")]
    while pages and not pages[-1]:
        pages.pop()
    return pages


def match_passages(passages, page_texts, part_starts=None):
    """Sequential probe matching. Returns list of (page, method) or (None, reason).

    Passages are in book order. A probe is 10 consecutive normalized
    tokens; we search the concatenated page text at/after the previous
    passage's start, estimate the passage start position from the probe
    offset, and take the page containing it. The match is then verified
    by token overlap of the passage opening against that page + next.
    """
    concat = ""
    page_offsets = []
    for t in page_texts:
        page_offsets.append(len(concat))
        concat += t + " \n "
    page_token_sets = [set(t.split()) for t in page_texts]
    results = []
    search_from = 0
    for p in passages:
        toks = norm(p["t"]).split()
        found = None
        for start in (0, 2, 4, 6, 10, 15, 20, 30, 45, 60, 90):
            if start + 10 > len(toks):
                break
            probe = " ".join(toks[start:start + 10])
            if len(probe) < 25:
                continue
            pos = concat.find(probe, search_from)
            if pos < 0:
                continue
            est_start = pos - (len(" ".join(toks[:start])) + 1 if start else 0)
            page_idx = bisect.bisect_right(page_offsets, max(est_start, 0)) - 1
            # Verify: opening tokens must substantially appear on this
            # page or the next (passage may start near a page bottom).
            opening = toks[:60]
            near = page_token_sets[page_idx] | (
                page_token_sets[page_idx + 1] if page_idx + 1 < len(page_texts) else set()
            )
            overlap = sum(1 for w in opening if w in near) / max(len(opening), 1)
            if overlap >= 0.55:
                found = (page_idx, f"probe@{start} overlap={overlap:.2f}", max(est_start, 0))
                break
        if found is None:
            # Fuzzy fallback: best token-overlap page at/after previous.
            opening = set(toks[:80])
            best, best_score = None, 0.0
            start_page = bisect.bisect_right(page_offsets, search_from) - 1
            for i in range(max(start_page, 0), len(page_texts)):
                score = len(opening & page_token_sets[i]) / max(len(opening), 1)
                if score > best_score:
                    best, best_score = i, score
            if best is not None and best_score >= 0.75:
                found = (best, f"fuzzy overlap={best_score:.2f}", page_offsets[best])
        if found is None:
            results.append((None, "no verified match"))
            continue
        page_idx, method, est_start = found
        search_from = max(search_from, est_start)
        if part_starts:
            # Page within its part PDF.
            part = bisect.bisect_right(part_starts, page_idx) - 1
            results.append((page_idx - part_starts[part] + 1, method + f" part{part+1}"))
        else:
            results.append((page_idx + 1, method))
    return results


def sbsr_pages(passages):
    """Locate passages in the page-marked transcription.

    Markers: a standalone folio number at a page's end, and '(book page
    N)' annotations at a page's start. Segments between markers carry a
    known printed page; a passage starting inside a segment gets that
    page (+offset = PDF page). Passages in unmarked gaps stay null.
    """
    raw = SBSR_TXT.read_text(encoding="utf-8", errors="replace")
    lines = raw.splitlines()
    # Build (char_offset, printed_page_of_following_text) boundaries.
    boundaries = []  # text after offset is on printed page value
    offset = 0
    roman = {"v": 5, "vi": 6, "vii": 7, "viii": 8}
    for line in lines:
        stripped = line.strip()
        m = re.fullmatch(r"\(book page ([0-9]+|[ivx]+)\)", stripped)
        if m:
            val = m.group(1)
            # Roman front matter: printed 1 = PDF 9, so roman n = PDF n
            # is not assumed; only arabic pages are emitted.
            boundaries.append((offset, int(val) if val.isdigit() else None))
        elif re.fullmatch(r"\d{1,3}", stripped):
            # Folio at end of printed page N: following text is page N+1,
            # unless a '(book page ...)' annotation overrides right after.
            boundaries.append((offset, int(stripped) + 1))
        offset += len(line) + 1
    boundaries.sort()
    # Normalized text with a map back to raw offsets is overkill: search
    # probes in normalized text and boundaries in normalized coordinates
    # by normalizing line by line and tracking cumulative length.
    norm_lines = [norm(l) for l in lines]
    norm_text = ""
    line_offsets = []
    for nl in norm_lines:
        line_offsets.append(len(norm_text))
        norm_text += nl + " "
    # Recompute boundaries in normalized coordinates.
    nb = []
    for i, line in enumerate(lines):
        stripped = line.strip()
        m = re.fullmatch(r"\(book page ([0-9]+|[ivx]+)\)", stripped)
        if m:
            val = m.group(1)
            nb.append((line_offsets[i], int(val) if val.isdigit() else None))
        elif re.fullmatch(r"\d{1,3}", stripped):
            nb.append((line_offsets[i], int(stripped) + 1))
    nb.sort()
    # A '(book page N)' right after folio N-1 restates the same boundary;
    # collapse same-page neighbours, keep order for gap detection.
    results = []
    search_from = 0
    for p in passages:
        toks = norm(p["t"]).split()
        pos = -1
        for start in (0, 3, 6, 10, 20, 40):
            probe = " ".join(toks[start:start + 10])
            pos = norm_text.find(probe, search_from)
            if pos >= 0:
                pos = max(pos - (len(" ".join(toks[:start])) + 1 if start else 0), 0)
                break
        if pos < 0:
            results.append((None, "not found in transcription"))
            continue
        search_from = pos
        # Printed page = last boundary at/before pos, provided the next
        # boundary is exactly one page later (no unmarked gap) or pos is
        # before the next boundary of a consecutive run.
        idx = bisect.bisect_right([b[0] for b in nb], pos) - 1
        if idx < 0 or nb[idx][1] is None:
            results.append((None, "front matter / unmarked"))
            continue
        printed = nb[idx][1]
        nxt = nb[idx + 1][1] if idx + 1 < len(nb) else None
        if nxt is not None and nxt > printed + 1:
            # Gap: some pages between have no marker; only trust the
            # segment if the passage starts in its first portion is not
            # verifiable -> null.
            results.append((None, f"unmarked gap after printed p.{printed}"))
            continue
        results.append((printed + SBSR_PDF_OFFSET,
                        f"transcription marker printed p.{printed} +{SBSR_PDF_OFFSET}"))
    return results


def legacy_pua_pages(bid, passages, pdf):
    """Align dictionary-translated passage openings to PUA page windows."""
    import difflib
    dictionary = json.loads(LEGACY_DICT.read_text(encoding="utf-8"))[bid]
    punct_g = set("\uf02b\uf02e\uf02c\uf021\uf028\uf029\uf027\uf02a")

    def strip_g(w):
        while w and w[-1] in punct_g:
            w = w[:-1]
        while w and w[0] in punct_g:
            w = w[1:]
        return w

    out = subprocess.run(["pdftotext", "-enc", "UTF-8", str(pdf), "-"],
                         capture_output=True, text=True, check=True).stdout
    words, word_page = [], []
    for pi, pg in enumerate(out.split("\f")):
        for w in re.split(r"[\s\uf020]+", pg):
            w = strip_g(w)
            if w:
                words.append(w)
                word_page.append(pi + 1)
    page_start = {}
    for i, pg in enumerate(word_page):
        page_start.setdefault(pg, i)
    max_page = max(word_page)

    def probe(words_p, n):
        trans = [dictionary.get(w, "?" + w) for w in words_p[:n]]
        scores = []
        for page in range(1, max_page + 1):
            lo = page_start.get(page, 0)
            r = difflib.SequenceMatcher(
                a=trans, b=words[lo:lo + max(280, n + 80)],
                autojunk=False).ratio()
            scores.append((r, page))
        scores.sort(reverse=True)
        top_r, top_p = scores[0]
        nonadj = max(r for r, pg in scores if abs(pg - top_p) > 2)
        return trans, top_r, top_p, nonadj

    results = []
    for p in passages:
        words_p = [w.strip("'\".,!?;:()") for w in p["t"].split()
                   if w.strip("'\".,!?;:()")]
        trans80, r80, p80, na80 = probe(words_p, 80)
        _, r200, p200, na200 = probe(words_p, 200)
        ok = (r80 >= 0.15 and r80 >= 1.8 * na80) or \
             (r200 >= 0.15 and r200 >= 1.8 * na200)
        if not ok:
            results.append((None, f"legacy-PUA alignment weak "
                            f"r80={r80:.2f}/{na80:.2f} r200={r200:.2f}/{na200:.2f}"))
            continue
        # Refine start page from first matching block of the 80-word probe.
        lo = page_start.get(max(p80 - 1, 1), 0)
        hi = page_start.get(min(p80 + 3, max_page), len(words))
        sm = difflib.SequenceMatcher(a=trans80, b=words[lo:hi], autojunk=False)
        blocks = [bl for bl in sm.get_matching_blocks() if bl.size >= 2]
        start = lo + blocks[0].b - blocks[0].a if blocks else page_start.get(p80, 0)
        page = word_page[max(0, min(start, len(words) - 1))]
        results.append((page, f"legacy-PUA align r80={r80:.2f} r200={r200:.2f}"))
    return results


def rose_petals_pages(bid, passages):
    """Exact volume page per Rose Petals issue passage.

    Primary: sequential probe matching (match_passages). Fallback for
    passages the book edition reworded or moved (footnotes): token
    alignment of the opening 80 words against every volume page,
    emitted only at ratio >=0.20 beating every non-adjacent page by
    >=1.5x. Anything weaker stays null (issue HTML link fallback).
    """
    import difflib
    year = int(bid[3:7])
    pdf = ROSE_PETALS_VOLUMES.get(year)
    if pdf is None or not pdf.exists():
        return None
    page_texts = pdf_pages(pdf)
    res = match_passages(passages, page_texts)
    page_toks = [t.split() for t in page_texts]
    out = []
    for p, (page, method) in zip(passages, res):
        if page:
            out.append((page, f"vol{year-2010} " + method))
            continue
        toks = norm(p["t"]).split()[:80]
        scores = sorted(
            ((difflib.SequenceMatcher(a=toks, b=pt, autojunk=False).ratio(), i + 1)
             for i, pt in enumerate(page_toks)), reverse=True)
        top_r, top_p = scores[0]
        nonadj = max(r for r, pg in scores if abs(pg - top_p) > 1)
        if top_r >= 0.20 and top_r >= 1.5 * nonadj:
            out.append((top_p, f"vol{year-2010} align ratio={top_r:.2f} vs {nonadj:.2f}"))
        else:
            out.append((None, f"no verified match in vol{year-2010} "
                              f"(align {top_r:.2f} vs {nonadj:.2f})"))
    return out


def main():
    dry = "--dry-run" in sys.argv
    s = INDEX_JS.read_text(encoding="utf-8")
    data = json.loads(s[s.index("{"):].rstrip().rstrip(";"))
    books = {b["id"]: b for b in data["books"]}
    passages = data["passages"]
    old = PAGES_JS.read_text(encoding="utf-8")
    old_pages = json.loads(old[old.index("["):].rstrip().rstrip(";"))
    assert len(old_pages) == len(passages), (len(old_pages), len(passages))

    by_book = defaultdict(list)
    for i, p in enumerate(passages):
        by_book[p["b"]].append(i)

    new_pages = [None] * len(passages)
    detail = {}  # index -> (page, method)
    reasons = {}  # book id -> why no derivation attempted

    for bid, idxs in sorted(by_book.items()):
        ps = [passages[i] for i in idxs]
        if bid in KEEP_EXISTING:
            for i in idxs:
                new_pages[i] = old_pages[i]
                if "page" in passages[i]:
                    agree = passages[i].get("page") == old_pages[i]
                    detail[i] = (old_pages[i], f"kept verified map; index page field {'agrees' if agree else 'DISAGREES'}")
                else:
                    detail[i] = (old_pages[i], "kept externally verified map")
            continue
        if bid == "sbsr":
            res = sbsr_pages(ps)
        elif bid in LEGACY_PUA_SOURCES:
            pdf = LEGACY_PUA_SOURCES[bid]
            if not pdf.exists():
                reasons[bid] = f"source PDF missing: {pdf}"
                continue
            res = legacy_pua_pages(bid, ps, pdf)
        elif bid in PDF_SOURCES:
            missing = [str(p) for p in PDF_SOURCES[bid] if not p.exists()]
            if missing:
                reasons[bid] = f"source PDF missing: {missing}"
                continue
            page_texts, part_starts = [], []
            for pdf in PDF_SOURCES[bid]:
                part_starts.append(len(page_texts))
                page_texts += pdf_pages(pdf)
            res = match_passages(ps, page_texts,
                                 part_starts if len(PDF_SOURCES[bid]) > 1 else None)
        elif books[bid].get("kind") == "rose-petals":
            res = rose_petals_pages(bid, ps)
            if res is None:
                reasons[bid] = "Rose Petals volume PDF missing for this year"
                continue
        elif bid == "shirdi-guide":
            reasons[bid] = ("per-passage pNN.html links from index (u field); local PDF is a "
                            "different pagination, so the 10 passages without u stay pageless")
            continue
        else:
            reasons[bid] = "no local source PDF"
            continue
        for i, (page, method) in zip(idxs, res):
            new_pages[i] = page
            detail[i] = (page, method)

    # Report
    lines = ["# Book passage page map — build report", "",
             f"Passages: {len(passages)} · with verified page: "
             f"{sum(1 for p in new_pages if p)} · null: {sum(1 for p in new_pages if not p)}",
             "", "| Book | Passages | Verified page | Null | Note |",
             "|---|---:|---:|---:|---|"]
    for bid, idxs in sorted(by_book.items(), key=lambda kv: -len(kv[1])):
        got = sum(1 for i in idxs if new_pages[i])
        note = reasons.get(bid, "")
        if bid == "shirdi-guide":
            got_u = sum(1 for i in idxs if passages[i].get("u"))
            note += f" ({got_u} with u link)"
        lines.append(f"| {bid} | {len(idxs)} | {got} | {len(idxs)-got} | {note} |")
    lines += ["", "## Null passages in derived books (unverified — shown without a page)", ""]
    for bid, idxs in sorted(by_book.items()):
        if bid in reasons:
            continue
        for i in idxs:
            if not new_pages[i]:
                lines.append(f"- {bid} #{i} [{detail.get(i, (None,'?'))[1]}] {passages[i]['t'][:90]}…")
    lines += ["", "## Fuzzy matches (verify these by eye)", ""]
    for bid, idxs in sorted(by_book.items()):
        for i in idxs:
            page, method = detail.get(i, (None, ""))
            if page and method.startswith("fuzzy"):
                lines.append(f"- {bid} #{i} p.{page} [{method}] {passages[i]['t'][:90]}…")
    lines += ["", "## Method counts", ""]
    mc = Counter(re.sub(r"@\d+|overlap=[0-9.]+|printed p\.\d+|part\d+", "", m).strip()
                 for _, m in detail.values() if _)
    for k, v in mc.most_common():
        lines.append(f"- {k}: {v}")
    lines += ["", "## Hosting (R2, files.pathofsai.com)", "",
              "Deep-link PDFs hosted in Cloudflare R2 bucket",
              "patthofsai-files under books/<book-id>.pdf. Live since",
              "2026-12-13: arati-saibaba, satcharitra, babuji-book,",
              "devotees-experiences-part1/2/3. Added 2026-12-13 (staged",
              "link swap): naa-nundi-nannu (3pp), ram-brown-poondi",
              "(5pp V2 English), small-hand-yours (8pp),",
              "bhagavan-ramana-maharshi (190pp),",
              "paripoornatvaaniki-prathiroopam (355pp).",
              "Original Drive URLs kept in git history as fallback.",
              "",
              "Rose Petals volumes (2026-12-13): 827/829 issue passages",
              "paged in their yearly volume (Vol 1 = 2011",
              "ROSEPETALS_2011.pdf, Vol 2-5 = 2012-2015), deep-linked",
              "at downloads.saibaba.com/publications/pdfs/ (local copies",
              "byte-size-identical to served PDFs; no R2 upload needed).",
              "2 passages reworded in the book edition stay null with",
              "issue-HTML fallback. Sarathchandrikalu Telugu volumes",
              "(2011/Vol2/Vol3, 144/195/200pp) are legacy-font glyph",
              "text: word dictionary decodes only ~43% of tokens,",
              "char map ambiguous (conjunct glyphs) — NOT verbatim,",
              "not indexed; screen-read queue."]
    report = "\n".join(lines) + "\n"
    print(report)
    if dry:
        print("(dry run — nothing written)")
        return
    PAGES_JS.write_text(
        "var BOOK_PAGE_NUMBERS=" + json.dumps(new_pages) + ";\n", encoding="utf-8")
    REPORT.write_text(report, encoding="utf-8")
    print(f"wrote {PAGES_JS} and {REPORT}")


if __name__ == "__main__":
    main()
