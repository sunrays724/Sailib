#!/usr/bin/env python3
"""Build the SaiBooks "Read Books" system.

Generates, from data (never hand-edited entry HTML):
  assets/readable-books.js        registry: per-book versions
                                   [{lang, kind: reader|pdf|web, url, label, download?}]
  books/read/index.html           Read Books catalog (reads the registry)
  books/<slug>/index.html         on-site reader for each READERS config entry
  <goal>/files/<slug>-telugu.pdf  printable Telugu PDF (via WeasyPrint if importable)

Adding a future readable book:
  1. Add its versions to OVERRIDES below (or give it a read_url in the book
     index — pdf/web versions are seeded automatically).
  2. For an on-site reader, add a READERS entry pointing at entry data
     (English entries.json + Telugu batch JSONs in the diary format) and re-run.

Usage: python3 tools/build_book_reader.py [--pdf]
Run from the upload_pages repo root. Does not push or upload anything.
"""
import argparse
import html
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
GOAL = pathlib.Path.home() / "workspace/goals/khaparde-diary-telugu-readable-book"

DISCLAIMER_EN = ("This is an AI translation of the English original, "
                 "Shirdi Diary of G. S. Khaparde. It is not an official "
                 "translation; where there is any doubt, the English "
                 "original is the authority.")
DISCLAIMER_TE = ("ఇది ఆంగ్ల మూల గ్రంథమైన Shirdi Diary of G. S. Khaparde కు AI చేసిన "
                 "తెలుగు అనువాదం. ఇది అధికారిక అనువాదం కాదు; ఏదైనా సందేహం వస్తే "
                 "ఆంగ్ల మూలాన్నే ప్రమాణంగా తీసుకోవాలి.")

# Books whose versions are not simply their index read_url.
OVERRIDES = {
    "khaparde-diary": [
        {"lang": "te", "kind": "reader", "url": "/books/khaparde-diary/#te/1910-12-04",
         "label": "Read in Telugu"},
        {"lang": "en", "kind": "reader", "url": "/books/khaparde-diary/#en/1910-12-04",
         "label": "Read in English"},
        {"lang": "te", "kind": "pdf",
         "url": "https://files.pathofsai.com/books/khaparde-diary-telugu.pdf",
         "label": "Download Telugu PDF", "download": True},
        {"lang": "en", "kind": "pdf",
         "url": "https://files.pathofsai.com/books/khaparde-diary.pdf",
         "label": "Download English PDF", "download": True},
    ],
    # Same book as indexed for Telugu search; hidden from the catalog so
    # Khaparde appears once there, but shelf/search buttons resolve by id.
    "khaparde-diary-te": {
        "catalog": False,
        "versions": [
            {"lang": "te", "kind": "reader",
             "url": "/books/khaparde-diary/#te/1910-12-04", "label": "Read in Telugu"},
            {"lang": "te", "kind": "pdf",
             "url": "https://files.pathofsai.com/books/khaparde-diary-telugu.pdf",
             "label": "Download Telugu PDF", "download": True},
            {"lang": "en", "kind": "reader",
             "url": "/books/khaparde-diary/#en/1910-12-04", "label": "Read in English"},
        ],
    },
    "devotees-experiences": [
        {"lang": "en", "kind": "pdf",
         "url": f"https://files.pathofsai.com/books/devotees-experiences-part{i}.pdf",
         "label": f"Read PDF · Part {i}"} for i in (1, 2, 3)
    ],
}

READERS = [
    {
        "slug": "khaparde-diary",
        "title_en": "Shirdi Diary of G. S. Khaparde",
        "title_te": "ఖపర్డే డైరీ",
        "subtitle_en": "The diary of Dadasaheb Khaparde's stays at Shirdi, 1910–1915 — 127 dated entries.",
        "subtitle_te": "శిరిడీలో దాదాసాహెబ్ ఖపర్డే నివాసాల డైరీ, 1910–1915 — 127 తేదీల నమోదులు.",
        "en_entries": GOAL / "hidden_files/source/entries.json",
        "te_batches": [GOAL / f"hidden_files/te/batch-{i}.json" for i in range(1, 8)],
        "disclaimer_en": DISCLAIMER_EN,
        "disclaimer_te": DISCLAIMER_TE,
        "downloads": [
            {"label": "⬇ Download Telugu PDF",
             "url": "https://files.pathofsai.com/books/khaparde-diary-telugu.pdf"},
            {"label": "⬇ Download English PDF",
             "url": "https://files.pathofsai.com/books/khaparde-diary.pdf"},
        ],
        "pdf_out": GOAL / "files/khaparde-diary-telugu.pdf",
        "portrait": "/photos/assets/devotees/119odoHBpDzZYHemArqYH5Vel57-5Vcg7.jpg",
        "portrait_caption": "G. S. Khaparde (Dadasaheb Khaparde)",
        "about_images": [
            ("/photos/assets/devotees/119odoHBpDzZYHemArqYH5Vel57-5Vcg7.jpg",
             "G. S. Khaparde (Dadasaheb Khaparde)"),
            ("/photos/assets/devotees/1uBtTI6kvRpT-LaDbR3lAxYZ9_zXy-d7_.jpg",
             "Mrs Khaparde"),
        ],
        "about_en": "",
        "about_te": "",
        "about_file": GOAL / "hidden_files/intro-about.json",
        "mentions_file": GOAL / "hidden_files/mentions.json",
        "guruji_file": GOAL / "hidden_files/guruji.json",
    },
]

COVERS = {
    "khaparde-diary": "/photos/assets/devotees/119odoHBpDzZYHemArqYH5Vel57-5Vcg7.jpg",
    "khaparde-diary-te": "/photos/assets/devotees/119odoHBpDzZYHemArqYH5Vel57-5Vcg7.jpg",
    "devotees-experiences": "/books/assets/covers/devotees-experiences.gif",
    "shirdi-guide": "/books/assets/covers/shirdi-guide.gif",
    "arati-saibaba": "/books/assets/covers/arati-saibaba.gif",
    "sbsr": "/books/assets/covers/sbsr.gif",
    "babuji-book": "/books/assets/covers/babuji-book.png",
    "bound-to-love": "/books/assets/covers/bound-to-love.png",
    "satcharitra": "/books/assets/covers/satcharitra.png",
    "smriti-sumalu": "/books/assets/covers/smriti-sumalu.png",
    "guru-booklet-en": "/books/assets/covers/guru-booklet-en.png",
    "gp-booklet-en": "/books/assets/covers/gp-booklet-en.png",
    "gp-booklet-te": "/books/assets/covers/gp-booklet-te.png",
    "vigraha-en": "/books/assets/covers/vigraha-en.png",
}
GK_MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN",
             "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
SIG_TE = re.compile(r"^జి\.?\s*ఎస్\.?\s*ఖపర్డే\.?$")
SIG_EN = re.compile(r"^G\.?\s*S\.?\s*Khaparde\.?$", re.I)


def load_book_index():
    t = (ROOT / "assets/sailib-book-index.js").read_text()
    return json.loads(re.search(r"=\s*(\{.*\})\s*;?\s*$", t, re.S).group(1))


def build_registry(index):
    books = []
    for b in index["books"]:
        versions = []
        url = b.get("read_url") or ""
        if url:
            if re.search(r"\.pdf($|\?)", url, re.I):
                versions.append({"lang": b["lang"], "kind": "pdf", "url": url,
                                 "label": "Read PDF"})
            else:
                versions.append({"lang": b["lang"], "kind": "web", "url": url,
                                 "label": "Read"})
        elif b["kind"] == "gurukrupa":
            m = re.match(r"gurukrupa-(\d{4})-(\d{2})", b["id"])
            if m:
                versions.append({
                    "lang": b["lang"], "kind": "pdf",
                    "url": f"/gurukrupa/{m.group(1)}/{m.group(1)} "
                           f"{GK_MONTHS[int(m.group(2)) - 1]}.pdf",
                    "label": "Read PDF"})
        entry = {"id": b["id"], "title": b["title"], "lang": b["lang"],
                 "kind": b["kind"], "versions": versions}
        if b["id"] in COVERS:
            entry["cover"] = COVERS[b["id"]]
        books.append(entry)
    by_id = {b["id"]: b for b in books}
    for bid, ov in OVERRIDES.items():
        if isinstance(ov, dict):
            versions, catalog = ov["versions"], ov.get("catalog", True)
        else:
            versions, catalog = ov, True
        if bid in by_id:
            by_id[bid]["versions"] = versions
            if not catalog:
                by_id[bid]["catalog"] = False
        else:
            books.append({"id": bid, "title": "ఖపర్డే డైరీ (Khaparde Diary — Telugu)",
                          "lang": "te", "kind": "book", "versions": versions,
                          "catalog": catalog})
    return [b for b in books if b["versions"]]


def clean_en_entry(e):
    """English diary text -> (place, [paragraphs]) without pagination."""
    text = e["text"].replace("\f", "\n")
    paras = []
    for block in re.split(r"\n\s*\n", text):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        lines = [ln for ln in lines
                 if not re.fullmatch(r"\d{1,3}", ln)
                 and ln != "G. S. Khaparde Diary"]
        if not lines:
            continue
        joined = " ".join(lines)
        joined = re.sub(r"\s+", " ", joined).strip()
        if SIG_EN.match(joined):
            continue
        paras.append(joined)
    place = ""
    if paras and len(paras[0]) <= 40 and paras[0].endswith("."):
        place = paras.pop(0).rstrip(".")
    return place, paras


def reader_data(cfg):
    en = json.loads(pathlib.Path(cfg["en_entries"]).read_text())
    te = []
    for p in cfg["te_batches"]:
        te += json.loads(pathlib.Path(p).read_text())
    assert [e["id"] for e in en] == [e["id"] for e in te], "EN/TE entry ids differ"
    entries = []
    for e, t in zip(en, te):
        place_en, paras_en = clean_en_entry(e)
        paras_te = [p for p in t["paragraphs_te"] if not SIG_TE.match(p.strip())]
        entries.append({
            "id": e["id"],
            "title_en": f"{e['date_en']}, {e['weekday']}",
            "title_te": t["title_te"],
            "place_en": place_en, "place_te": t.get("place_te", ""),
            "en": paras_en, "te": paras_te,
        })
    return entries


CSS = """
:root{color-scheme:light dark;--bg:#11162f;--card:rgba(20,19,34,.88);--ink:#fff8e8;
--muted:#d8ccb9;--line:rgba(244,216,163,.26);--accent:#e0b45c;--accent-deep:#f2ce82;
--accent-soft:rgba(224,180,92,.15);--book:#73cdb9;--book-bg:rgba(115,205,185,.14);
--badge-en:#efad72;--badge-te:#73cdb9}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;font-family:Georgia,'Noto Serif Telugu','Times New Roman',serif;color:var(--ink);
background:linear-gradient(180deg,#0d1228 0%,#171b38 40%,#342e40 75%,#57463e 100%);min-height:100vh}
.wrap{max-width:880px;margin:0 auto;padding:18px 18px 60px}
.sitenav{display:flex;justify-content:center;gap:10px;flex-wrap:wrap;margin:0 0 16px;padding:12px 0}
.sitenav a{color:var(--accent);font-size:.92rem;font-weight:600;text-decoration:none;
border:1.5px solid var(--accent);border-radius:999px;padding:8px 20px}
.sitenav a:hover{background:var(--accent-soft)}
.sitenav a.active{background:var(--accent);color:#211a14}
.breadcrumb{margin:0 0 14px;font-size:.84rem}
.breadcrumb a{color:var(--accent);text-decoration:none}
.breadcrumb a:hover{text-decoration:underline}
.breadcrumb .sep{color:var(--muted);margin:0 7px}
.breadcrumb .cur{font-weight:600}
.subnav{display:flex;gap:10px;justify-content:center;margin:0 0 22px;flex-wrap:wrap}
.subnav a{color:var(--ink);text-decoration:none;font-weight:600;font-size:.95rem;
border:1.5px solid var(--line);border-radius:999px;padding:8px 22px;background:rgba(255,255,255,.03)}
.subnav a.active{background:var(--accent);color:#211a14;border-color:var(--accent)}
h1{font-size:2rem;line-height:1.25;margin:6px 0 8px;text-align:center}
.sub{color:var(--muted);text-align:center;margin:0 auto 18px;max-width:640px;line-height:1.55}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;
padding:20px 22px;margin:14px 0;box-shadow:0 12px 34px rgba(4,5,18,.24)}
.btn{display:inline-flex;align-items:center;gap:7px;color:var(--book);font-size:.92rem;
font-weight:600;text-decoration:none;background:var(--book-bg);
border:1.5px solid var(--book);border-radius:10px;padding:8px 14px;cursor:pointer;
font-family:inherit}
.btn:hover{text-decoration:underline}
.btn.gold{color:var(--accent-deep);background:var(--accent-soft);border-color:var(--accent)}
.actions{display:flex;gap:10px;flex-wrap:wrap;margin-top:12px}
.badge{display:inline-block;font-size:.72rem;font-weight:700;letter-spacing:.04em;
border-radius:999px;padding:2px 9px;border:1px solid currentColor;vertical-align:middle}
.badge.en{color:var(--badge-en)} .badge.te{color:var(--badge-te)}
.chips{display:flex;gap:8px;flex-wrap:wrap;justify-content:center;margin:0 0 18px}
.chip{font-family:inherit;font-size:.9rem;font-weight:600;color:var(--ink);cursor:pointer;
background:rgba(255,255,255,.04);border:1.5px solid var(--line);border-radius:999px;padding:7px 16px}
.chip[aria-selected="true"]{background:var(--accent);color:#211a14;border-color:var(--accent)}
footer.site{margin-top:36px;text-align:center;color:var(--muted);font-size:.88rem}
footer.site a{color:var(--accent)}
"""

NAV = """<nav class="sitenav" aria-label="Site navigation">
<a href="/">Home</a><a href="/digests/">Digests</a>
<a href="/books/" class="active">Books</a><a href="/music/">Music</a>
<a href="/photos/">Photos</a><a href="/devotees/">Devotees</a></nav>"""


def subnav(active):
    s = ' class="active" aria-current="page"' if active == "search" else ""
    r = ' class="active" aria-current="page"' if active == "read" else ""
    return (f'<nav class="subnav" aria-label="SaiBooks sections">'
            f'<a href="/books/"{s}>🔍 Search Books</a>'
            f'<a href="/books/read/"{r}>📖 Read Books</a></nav>')


def page(title, desc, body, extra_css=""):
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(desc)}">
<style>{CSS}{extra_css}</style></head>
<body><main class="wrap">
{body}
<footer class="site"><a href="/books/">SaiBooks</a> · <a href="/books/read/">Read Books</a> ·
<a href="/whats-new/">What's New</a></footer>
</main></body></html>
"""


def build_catalog(registry):
    body = f"""{NAV}
<nav class="breadcrumb" aria-label="Breadcrumb"><a href="/">Home</a><span class="sep">›</span><a href="/books/">Books</a><span class="sep">›</span><span class="cur" aria-current="page">Read Books</span></nav>
{subnav("read")}
<h1>📖 Read Books</h1>
<p class="sub">Books you can read on this site or download as PDF — in English and Telugu.
Search within any book from <a href="/books/" style="color:var(--accent)">Search Books</a>.</p>
<div class="chips" role="tablist" aria-label="Filter books" id="filters">
<button class="chip" data-f="all" aria-selected="true">All</button>
<button class="chip" data-f="en" aria-selected="false">English</button>
<button class="chip" data-f="te" aria-selected="false">Telugu</button>
<button class="chip" data-f="reader" aria-selected="false">Read on site</button>
<button class="chip" data-f="pdf" aria-selected="false">PDF</button>
</div>
<p class="sub" id="count" aria-live="polite"></p>
<section id="grid" aria-label="Readable books"></section>
<script src="/assets/readable-books.js"></script>
<script>
(function(){{
"use strict";
var books=(window.READABLE_BOOKS||[]).filter(function(b){{return b.catalog!==false;}});
var params=new URLSearchParams(location.search);
var collection=params.get("collection")||"";
function hasKind(b,k){{return b.versions.some(function(v){{return v.kind===k;}});}}
function hasLang(b,l){{return b.versions.some(function(v){{return v.lang===l||v.lang==="te-en";}});}}
books.sort(function(a,b){{
  var ra=hasKind(a,"reader")?0:1, rb=hasKind(b,"reader")?0:1;
  return ra-rb || a.title.localeCompare(b.title);
}});
function esc(s){{return String(s==null?"":s).replace(/&/g,"&amp;").replace(/</g,"&lt;")
  .replace(/>/g,"&gt;").replace(/"/g,"&quot;");}}
function badge(lang){{
  if(lang==="te")return '<span class="badge te">తెలుగు</span>';
  if(lang==="te-en")return '<span class="badge te">తెలుగు</span> <span class="badge en">English</span>';
  return '<span class="badge en">English</span>';
}}
function versionBtn(v){{
  var icon=v.kind==="reader"?"📖 ":(v.download?"⬇ ":"📄 ");
  var dl=v.download?' download':"";
  var ext=v.url.indexOf("http")===0?' target="_blank" rel="noopener"':"";
  return '<a class="btn" href="'+esc(v.url)+'"'+ext+dl+'>'+icon+esc(v.label)+'</a>';
}}
function render(filter){{
  var list=books.filter(function(b){{
    if(collection && b.kind!==collection) return false;
    if(filter==="en") return hasLang(b,"en");
    if(filter==="te") return hasLang(b,"te");
    if(filter==="reader") return hasKind(b,"reader");
    if(filter==="pdf") return hasKind(b,"pdf");
    return true;
  }});
  document.getElementById("count").textContent=list.length+" book"+(list.length===1?"":"s")+
    (collection?" in this collection":"")+" to read or download";
  document.getElementById("grid").innerHTML=list.map(function(b){{
    var cover=b.cover?'<img src="'+esc(b.cover)+'" alt="" loading="lazy" style="width:52px;height:auto;border-radius:4px;float:left;margin:0 14px 8px 0">':"";
    return '<article class="card">'+cover+'<h3 style="margin:0 0 6px;font-size:1.08rem;line-height:1.35">'
      +esc(b.title)+' '+badge(b.lang)+'</h3>'
      +'<div class="actions" style="clear:both">'
      +b.versions.map(versionBtn).join("")
      +'<a class="btn gold" href="/books/#/book='+encodeURIComponent(b.id)+'">🔍 Search within</a>'
      +'</div></article>';
  }}).join("") || '<p class="sub">No books match this filter yet.</p>';
}}
var chips=document.querySelectorAll("#filters .chip");
chips.forEach(function(c){{c.addEventListener("click",function(){{
  chips.forEach(function(x){{x.setAttribute("aria-selected","false");}});
  c.setAttribute("aria-selected","true"); render(c.getAttribute("data-f"));
}});}});
render("all");
}})();
</script>"""
    out = ROOT / "books/read/index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page("Read Books · SaiBooks",
                        "Read books on pathofsai.com or download PDFs — English and Telugu.",
                        body))
    return out


def build_reader(cfg):
    entries = reader_data(cfg)
    if cfg.get("about_file") and pathlib.Path(cfg["about_file"]).exists():
        about = json.loads(pathlib.Path(cfg["about_file"]).read_text())
        cfg = {**cfg, "about_te": about["about_te"], "about_en": about["about_en"]}
    mentions = []
    if cfg.get("mentions_file") and pathlib.Path(cfg["mentions_file"]).exists():
        mentions = json.loads(pathlib.Path(cfg["mentions_file"]).read_text())
    guruji = []
    if cfg.get("guruji_file") and pathlib.Path(cfg["guruji_file"]).exists():
        guruji = json.loads(pathlib.Path(cfg["guruji_file"]).read_text())
    data = {"slug": cfg["slug"], "title_en": cfg["title_en"],
            "title_te": cfg["title_te"], "entries": entries}
    downloads = "".join(
        f'<a class="btn" href="{html.escape(d["url"])}" download>{html.escape(d["label"])}</a>'
        for d in cfg["downloads"])
    extra = """
.controls{display:flex;gap:10px;flex-wrap:wrap;justify-content:center;align-items:center;margin:0 0 14px}
.langtoggle{display:inline-flex;border:1.5px solid var(--accent);border-radius:999px;overflow:hidden}
.langtoggle button{font-family:inherit;font-weight:700;font-size:.95rem;padding:8px 20px;
background:transparent;color:var(--accent);border:0;cursor:pointer}
.langtoggle button[aria-pressed="true"]{background:var(--accent);color:#211a14}
.disclaimer{border:1px solid var(--accent);background:var(--accent-soft);border-radius:12px;
padding:12px 16px;line-height:1.6;font-size:.95rem;margin:14px 0}
.entry h2{margin:0 0 4px;font-size:1.45rem;line-height:1.35}
.place{color:var(--muted);font-style:italic;margin:0 0 16px}
.entry p{line-height:1.85;margin:0 0 14px}
.prevnext{display:flex;justify-content:space-between;gap:10px;margin:16px 0;flex-wrap:wrap}
details.toc{margin:14px 0}
details.toc summary{cursor:pointer;font-weight:700;color:var(--accent);font-size:1.05rem;padding:8px 0}
.toc-year{margin:10px 0}
.toc-year h3{margin:12px 0 6px;color:var(--accent-deep)}
.toc a{color:var(--ink);text-decoration:none;display:inline-block;margin:3px 10px 3px 0;font-size:.94rem}
.toc a:hover{text-decoration:underline;color:var(--accent-deep)}
.toc a.cur{color:var(--accent);font-weight:700}
.fontctl button{font-family:inherit;font-weight:700;background:rgba(255,255,255,.04);
color:var(--ink);border:1.5px solid var(--line);border-radius:8px;padding:6px 12px;cursor:pointer}
"""
    body = f"""{NAV}
<nav class="breadcrumb" aria-label="Breadcrumb"><a href="/">Home</a><span class="sep">›</span><a href="/books/">Books</a><span class="sep">›</span><a href="/books/read/">Read Books</a><span class="sep">›</span><span class="cur" aria-current="page">Khaparde Diary</span></nav>
{subnav("read")}
<figure style="text-align:center;margin:10px 0 4px">
<img src="{cfg.get('portrait','')}" alt="{cfg.get('portrait_caption','')}" style="width:170px;max-width:55vw;height:auto;border-radius:14px;border:1.5px solid var(--line)">
<figcaption style="color:var(--muted);font-size:.88rem;margin-top:6px">{cfg.get('portrait_caption','')}</figcaption></figure>
<h1 id="bookTitle">{html.escape(cfg['title_te'])}</h1>
<p class="sub" id="bookSub">{html.escape(cfg['subtitle_te'])}</p>
<div class="controls">
<span class="langtoggle" role="group" aria-label="Language">
<button id="langTe" aria-pressed="true">తెలుగు</button><button id="langEn" aria-pressed="false">English</button>
</span>
<span class="fontctl" role="group" aria-label="Text size">
<button id="fontDown" aria-label="Smaller text">A−</button>
<button id="fontUp" aria-label="Larger text">A+</button></span>
{downloads}
</div>
<nav class="card" aria-label="Contents" style="padding:14px 20px">
<strong id="tocTitle">విషయసూచిక</strong>
<ol id="mainToc" style="margin:8px 0 0;padding-left:22px;line-height:2"></ol></nav>
<div class="disclaimer" id="disclaimer"></div>
<section class="card" id="sec-intro" aria-label="Introduction">
<h2 style="margin:0 0 12px;font-size:1.2rem" id="aboutTitle">డైరీ రచయిత గురించి</h2>
<div style="display:flex;gap:16px;flex-wrap:wrap;justify-content:center;margin-bottom:12px">
{''.join(f'<figure style="margin:0;text-align:center"><img src="{src}" alt="{cap}" loading="lazy" style="width:140px;height:auto;border-radius:12px;border:1.5px solid var(--line)"><figcaption style="color:var(--muted);font-size:.85rem;margin-top:5px">{cap}</figcaption></figure>' for src,cap in cfg.get('about_images',[]))}
</div><div id="aboutText" style="line-height:1.8"></div>
<p><button type="button" class="btn gold" data-share="intro">🔗 <span data-share-label>Copy link</span></button></p></section>
<section class="card" id="sec-guruji" aria-label="What Guruji said about Khaparde">
<h2 style="margin:0 0 12px;font-size:1.2rem" id="gurujiTitle"></h2>
<div id="gurujiBody" style="line-height:1.8"></div>
<p><button type="button" class="btn gold" data-share="guruji">🔗 <span data-share-label>Copy link</span></button></p></section>
<section class="card" id="sec-devotees" aria-label="Khaparde in fellow devotees accounts">
<div id="mentions"></div>
<p><button type="button" class="btn gold" data-share="devotees">🔗 <span data-share-label>Copy link</span></button></p></section>
<section id="sec-diary"><h2 id="diaryTitle" style="font-size:1.3rem"></h2>
<details class="toc" id="toc"><summary id="tocSummary">విషయసూచిక · Contents</summary><div id="tocBody"></div></details>
<div class="prevnext" id="prevNextTop"></div>
<article class="card entry" id="entry" aria-live="polite"></article>
<div class="prevnext" id="prevNextBottom"></div></section>
<script>
var BOOK={json.dumps(data, ensure_ascii=False)};
var DISC={{en:{json.dumps(cfg['disclaimer_en'], ensure_ascii=False)},
te:{json.dumps(cfg['disclaimer_te'], ensure_ascii=False)}}};
var MENTIONS={json.dumps(mentions, ensure_ascii=False)};
var GURUJI={json.dumps(guruji, ensure_ascii=False)};
var ABOUT={{en:{json.dumps(cfg.get("about_en",""), ensure_ascii=False)},te:{json.dumps(cfg.get("about_te",""), ensure_ascii=False)}}};
var SUB={{en:{json.dumps(cfg['subtitle_en'], ensure_ascii=False)},
te:{json.dumps(cfg['subtitle_te'], ensure_ascii=False)}}};
(function(){{
"use strict";
var entries=BOOK.entries, byId={{}};
entries.forEach(function(e,i){{e._i=i;byId[e.id]=e;}});
var lang="te", cur=entries[0];
var fontPx=parseInt(localStorage.getItem("reader-font")||"19",10);
function esc(s){{return String(s==null?"":s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");}}
function save(){{try{{localStorage.setItem("reader-"+BOOK.slug,JSON.stringify({{lang:lang,id:cur.id}}));}}catch(e){{}}}}
function render(){{
  document.documentElement.lang=lang;
  document.getElementById("bookTitle").textContent=lang==="te"?BOOK.title_te:BOOK.title_en;
  document.getElementById("bookSub").textContent=SUB[lang];
  document.getElementById("disclaimer").textContent=DISC[lang];
  document.getElementById("aboutText").innerHTML=ABOUT[lang].split(/\\n\\s*\\n/).map(function(p){{return "<p style='margin:0 0 12px'>"+esc(p)+"</p>";}}).join("");
  document.getElementById("aboutTitle").textContent=lang==="te"?"డైరీ రచయిత గురించి":"About the diarist";
  var mIntro=lang==="te"?"‘బ్లెస్డ్ వన్స్’లో ఖపర్డేకు స్వంత పరిచయ పేజీ లేదు; అయితే తోటి భక్తులు తమ వృత్తాంతాలలో ఆయనను ప్రస్తావించారు:"
    :"Khaparde has no profile of his own in Blessed Ones, but fellow devotees mention him in their accounts:";
  document.getElementById("mentions").innerHTML=MENTIONS.length?
    '<h3 style="margin:18px 0 8px">'+(lang==="te"?"తోటి భక్తుల వృత్తాంతాలలో ఖపర్డే":"Khaparde in fellow devotees\' accounts")+"</h3>"
    +'<p style="line-height:1.8;margin:0 0 12px">'+esc(mIntro)+"</p>"
    +MENTIONS.map(function(m){{return '<blockquote style="margin:0 0 14px;padding:10px 14px;border-left:3px solid var(--accent);line-height:1.8">'
      +esc(lang==="te"?m.te:m.en)
      +'<footer style="margin-top:6px;font-size:.9rem">— <a href="'+m.url+'" target="_blank" rel="noopener" style="color:var(--accent)">'
      +esc(m.profile)+", Blessed Ones (saibaba.com)</a></footer></blockquote>";}}).join(""):"";
  document.getElementById("langTe").setAttribute("aria-pressed",lang==="te");
  document.getElementById("langEn").setAttribute("aria-pressed",lang==="en");
  var title=lang==="te"?cur.title_te:cur.title_en;
  var place=lang==="te"?cur.place_te:cur.place_en;
  var paras=lang==="te"?cur.te:cur.en;
  document.getElementById("entry").innerHTML="<h2>"+esc(title)
    +' <button type="button" class="btn gold" data-share="'+cur.id+'" style="font-size:.82rem;padding:4px 10px">🔗 '
    +(lang==="te"?"లింక్ కాపీ చేయండి":"Copy link")+"</button></h2>"
    +(place?'<p class="place">'+esc(place)+"</p>":"")
    +paras.map(function(p){{return "<p>"+esc(p)+"</p>";}}).join("");
  document.getElementById("entry").style.fontSize=fontPx+"px";
  document.title=title+" · "+(lang==="te"?BOOK.title_te:BOOK.title_en);
  var prev=entries[cur._i-1], next=entries[cur._i+1];
  var pn="";
  pn+=prev?'<a class="btn gold" href="#'+lang+"/"+prev.id+'">← '+esc(lang==="te"?prev.title_te:prev.title_en)+"</a>":"<span></span>";
  pn+=next?'<a class="btn gold" href="#'+lang+"/"+next.id+'">'+esc(lang==="te"?next.title_te:next.title_en)+" →</a>":"<span></span>";
  document.getElementById("prevNextTop").innerHTML=pn;
  document.getElementById("prevNextBottom").innerHTML=pn;
  renderToc(); renderSections(); save();
}}
var SECTIONS=[["intro","పరిచయం","Introduction"],["guruji","ఖపర్డే గురించి గురుజీ ఏమి చెప్పారు","What Guruji said about Khaparde"],["devotees","తోటి భక్తుల వృత్తాంతాలలో ఖపర్డే","Khaparde in fellow devotees' accounts"],["diary","డైరీ","The Diary"]];
function renderSections(){{
  document.getElementById("tocTitle").textContent=lang==="te"?"విషయసూచిక":"Contents";
  document.getElementById("mainToc").innerHTML=SECTIONS.map(function(s){{
    return '<li><a href="#'+lang+"/"+s[0]+'" style="color:var(--accent)">'+esc(lang==="te"?s[1]:s[2])+"</a></li>";
  }}).join("");
  document.getElementById("gurujiTitle").textContent=lang==="te"?SECTIONS[1][1]:SECTIONS[1][2];
  document.getElementById("gurujiBody").innerHTML=GURUJI.map(function(g){{
    return '<h3 style="margin:16px 0 6px;font-size:1.02rem">'+esc(lang==="te"?g.h_te:g.h_en)+"</h3>"
      +'<blockquote style="margin:0 0 6px;padding:10px 14px;border-left:3px solid var(--accent)">'
      +esc(lang==="te"?g.q_te:g.q_en)
      +'<footer style="margin-top:6px;font-size:.9rem">— <a href="'+g.url+'" target="_blank" rel="noopener" style="color:var(--accent)">'
      +esc(g.src)+"</a></footer></blockquote>";}}).join("");
  document.getElementById("diaryTitle").textContent=lang==="te"?"డైరీ":"The Diary";
  document.querySelectorAll("[data-share-label]").forEach(function(el){{
    el.textContent=lang==="te"?"లింక్ కాపీ చేయండి":"Copy link";}});
}}
function renderToc(){{
  var years={{}}, order=[];
  entries.forEach(function(e){{var y=e.id.slice(0,4);
    if(!years[y]){{years[y]=[];order.push(y);}} years[y].push(e);}});
  document.getElementById("tocBody").innerHTML=order.map(function(y){{
    return '<div class="toc-year"><h3>'+y+'</h3>'+years[y].map(function(e){{
      return '<a href="#'+lang+"/"+e.id+'"'+(e.id===cur.id?' class="cur"':"")+">"
        +esc(lang==="te"?e.title_te:e.title_en)+"</a>";
    }}).join("")+"</div>";
  }}).join("");
}}
function fromHash(){{
  var m=/^#(te|en)\/(\d{{4}}-\d{{2}}-\d{{2}}|intro|guruji|devotees|diary)$/.exec(location.hash||"");
  if(m){{
    lang=m[1];
    if(byId[m[2]]){{cur=byId[m[2]];}}
    else{{setTimeout(function(){{var el=document.getElementById("sec-"+m[2]);
      if(el)el.scrollIntoView();}},50);}}
    return true;
  }}
  return false;
}}
document.addEventListener("click",function(e){{
  var btn=e.target.closest("[data-share]"); if(!btn)return;
  var url=location.origin+location.pathname+"#"+lang+"/"+btn.getAttribute("data-share");
  function done(){{btn.textContent="✓ "+(lang==="te"?"కాపీ అయింది":"Copied");}}
  if(navigator.clipboard&&navigator.clipboard.writeText)
    navigator.clipboard.writeText(url).then(done,function(){{prompt("Copy link:",url);}});
  else prompt("Copy link:",url);
}});
if(!fromHash()){{
  try{{var saved=JSON.parse(localStorage.getItem("reader-"+BOOK.slug)||"null");
    if(saved&&byId[saved.id]){{lang=saved.lang==="en"?"en":"te";cur=byId[saved.id];}}}}catch(e){{}}
  history.replaceState(null,"","#"+lang+"/"+cur.id);
}}
window.addEventListener("hashchange",function(){{if(fromHash()){{render();}}}});
document.getElementById("langTe").addEventListener("click",function(){{location.hash="te/"+cur.id;}});
document.getElementById("langEn").addEventListener("click",function(){{location.hash="en/"+cur.id;}});
document.getElementById("fontUp").addEventListener("click",function(){{
  fontPx=Math.min(26,fontPx+1);localStorage.setItem("reader-font",fontPx);render();}});
document.getElementById("fontDown").addEventListener("click",function(){{
  fontPx=Math.max(15,fontPx-1);localStorage.setItem("reader-font",fontPx);render();}});
render();
}})();
</script>"""
    out = ROOT / "books" / cfg["slug"] / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page(f"{cfg['title_te']} · {cfg['title_en']}",
                        cfg["subtitle_en"] + " Read in Telugu or English.",
                        body, extra))
    return out, entries


def build_pdf(cfg, entries):
    years = {}
    for e in entries:
        years.setdefault(e["id"][:4], []).append(e)
    toc = "".join(
        f"<h3>{y}</h3><ul>" + "".join(
            f"<li>{html.escape(e['title_te'])}"
            + (f" — {html.escape(e['place_te'])}" if e["place_te"] else "")
            + "</li>" for e in years[y]) + "</ul>"
        for y in sorted(years))
    body = "".join(
        f"<section class='entry'><h2>{html.escape(e['title_te'])}</h2>"
        + (f"<p class='place'>{html.escape(e['place_te'])}</p>" if e["place_te"] else "")
        + "".join(f"<p>{html.escape(p)}</p>" for p in e["te"]) + "</section>"
        for e in entries)
    doc = f"""<!DOCTYPE html><html lang="te"><head><meta charset="utf-8">
<style>
@page {{ size: A5; margin: 18mm 16mm 20mm;
  @bottom-center {{ content: counter(page); font-family:'Noto Sans Telugu'; font-size:9pt; color:#666; }} }}
body {{ font-family:'Noto Serif Telugu',serif; font-size:11.5pt; line-height:1.85; color:#1a1a1a; }}
.titlepage {{ text-align:center; padding-top:22mm; page-break-after:always; }}
.titlepage h1 {{ font-size:28pt; margin:0 0 6mm; }}
.titlepage .en {{ font-size:13pt; color:#444; }}
.disclaimer {{ border:1pt solid #999; padding:4mm 5mm; margin:8mm 4mm; font-size:10pt; page-break-inside:avoid;
  line-height:1.7; text-align:left; }}
h2 {{ font-size:15pt; margin:0 0 1mm; page-break-after:avoid; }}
.place {{ color:#555; font-style:italic; margin:0 0 4mm; }}
.entry {{ margin-bottom:8mm; }}
.entry p {{ margin:0 0 3.5mm; text-align:justify; }}
.toc {{ page-break-after:always; }}
.toc {{ font-size:10pt; line-height:1.55; }} .toc li {{ margin:0; }} .toc h3 {{ margin:4mm 0 1mm; }}
</style></head><body>
<div class="titlepage">
<h1>{html.escape(cfg['title_te'])}</h1>
<p class="en">Shirdi Diary of G. S. Khaparde — Telugu translation</p>
<p>{html.escape(cfg['subtitle_te'])}</p>
<div class="disclaimer"><p>{html.escape(cfg['disclaimer_te'])}</p>
<p>{html.escape(cfg['disclaimer_en'])}</p></div>
<p>pathofsai.com/books/khaparde-diary/</p>
</div>
<div class="toc"><h2>విషయసూచిక</h2>{toc}</div>
{body}
</body></html>"""
    print_html = pathlib.Path(cfg["pdf_out"]).with_suffix(".print.html")
    print_html.parent.mkdir(parents=True, exist_ok=True)
    print_html.write_text(doc)
    try:
        from weasyprint import HTML
    except ImportError:
        print(f"WARNING: weasyprint not importable; print HTML at {print_html}",
              file=sys.stderr)
        return None
    HTML(string=doc).write_pdf(str(cfg["pdf_out"]))
    return cfg["pdf_out"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", action="store_true", help="also build Telugu PDFs")
    args = ap.parse_args()
    index = load_book_index()
    registry = build_registry(index)
    reg_path = ROOT / "assets/readable-books.js"
    reg_path.write_text(
        "/* Read Books registry — generated by tools/build_book_reader.py.\n"
        "   Per-book versions [{lang, kind: reader|pdf|web, url, label, download?}].\n"
        "   Add a future readable book in that script's OVERRIDES and re-run. */\n"
        "window.READABLE_BOOKS = "
        + json.dumps(registry, ensure_ascii=False, indent=1) + ";\n")
    print(f"registry: {len(registry)} books -> {reg_path.relative_to(ROOT)}")
    print(f"catalog -> {build_catalog(registry).relative_to(ROOT)}")
    for cfg in READERS:
        out, entries = build_reader(cfg)
        print(f"reader: {len(entries)} entries -> {out.relative_to(ROOT)}")
        if args.pdf:
            pdf = build_pdf(cfg, entries)
            print(f"pdf -> {pdf}")


if __name__ == "__main__":
    main()
