#!/usr/bin/env python3
"""Build the Khaparde devotee hub: devotees/dadasaheb-khaparde/index.html

User architecture (2026-12-13): /books/khaparde-diary/ is the pure book;
everything about Khaparde lives here under Devotees — Saipatham intro,
what Guruji said, fellow devotees' accounts, Khaparde and Baba
(rich context + timeline + images), and the diary read/download links.

Sources (goal workspace): intro-about.json, guruji.json, mentions.json,
khaparde-rich-context.md. Existing devotee-page fragments (meta table,
Satcharitra story, Rigopoulos quote) are preserved in
tools/khaparde_hub_fragments.json. Images in
devotees/dadasaheb-khaparde/assets/ (HIGH-confidence plates only).
"""
import html
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
GOAL = pathlib.Path.home() / "workspace/goals/khaparde-diary-telugu-readable-book"
HID = GOAL / "hidden_files"

SECTIONS = [
    ("intro", "పరిచయం — సాయిపథం పత్రిక", "Introduction — Saipatham Magazine"),
    ("guruji", "ఖపర్డే గురించి గురుజీ ఏమి చెప్పారు", "What Guruji said about Khaparde"),
    ("devotees", "తోటి భక్తుల వృత్తాంతాలలో ఖపర్డే", "Khaparde in fellow devotees' accounts"),
    ("context", "ఖపర్డే — బాబా", "Khaparde and Baba"),
    ("diary", "డైరీ చదవండి", "Read the Diary"),
]

CREDIT_EN = ("Plate from <i>Correspondence and Diary of G. S. Khaparde "
             "1897–1934</i>, Vol. VII (Gazetteers Department, Government "
             "of Maharashtra); photo courtesy Kesari-Maratha Trust.")
CREDIT_TE = ("<i>Correspondence and Diary of G. S. Khaparde 1897–1934</i>, "
             "Vol. VII (గెజిటీర్స్ విభాగం, మహారాష్ట్ర ప్రభుత్వం) నుండి; "
             "ఛాయాచిత్రం కృప: కేసరి-మరాఠా ట్రస్ట్.")
# (file, caption_en, caption_te, credit_en, credit_te, insert_after_heading_substr)
IMAGES = [
    ("khaparde-portrait-kesari-maratha-trust-ia.jpg",
     "Ganesh Srikrishna alias Dadasaheb Khaparde (1854–1938), as captioned on the plate.",
     "గణేశ్ శ్రీకృష్ణ అలియాస్ దాదాసాహెబ్ ఖపర్డే (1854–1938) — పటంపై శీర్షిక ప్రకారం.",
     CREDIT_EN, CREDIT_TE, "man who came"),
    ("khaparde-with-tilak-pal-karandikar-kelkar-ia.jpg",
     "“Lokmanya's political colleagues” — standing: Karandikar, Kelkar; seated: Bipin Chandra Pal, Tilak, Dadasaheb Khaparde (right).",
     "“లోకమాన్యుని రాజకీయ సహచరులు” — నిలబడి: కరందీకర్, కేళ్కర్; కూర్చుని: బిపిన్ చంద్ర పాల్, తిలక్, దాదాసాహెబ్ ఖపర్డే (కుడి).",
     CREDIT_EN, CREDIT_TE, "man who came"),
    ("khaparde-with-tilak-1919-ia.jpg",
     "Hon. Khaparde (standing) and Lokmanya Tilak, captioned 1919 on the plate.",
     "గౌరవనీయ ఖపర్డే (నిలబడి), లోకమాన్య తిలక్ — పటంపై 1919 అని ఉంది.",
     CREDIT_EN, CREDIT_TE, "Bringing Tilak"),
    ("khaparde-with-vitthalbhai-patel-england-deputation-ia.jpg",
     "Congress deputation to England: Khaparde (left) and Vitthalbhai Patel; the plate is captioned September 1918 (other sources date the deputation 1919).",
     "ఇంగ్లండుకు కాంగ్రెస్ ప్రతినిధి వర్గం: ఖపర్డే (ఎడమ), విఠల్‌భాయి పటేల్; పటంపై సెప్టెంబరు 1918 అని ఉంది (ఇతర మూలాలు 1919 అంటాయి).",
     CREDIT_EN, CREDIT_TE, "diarist"),
    ("khaparde-statue-amravati-commons.jpg",
     "Modern bust of Dadasaheb Khaparde at Amravati.",
     "అమ్రావతిలో దాదాసాహెబ్ ఖపర్డే ఆధునిక విగ్రహం.",
     "Photo: Wikimedia Commons, CC BY-SA 4.0.",
     "ఛాయాచిత్రం: వికీమీడియా కామన్స్, CC BY-SA 4.0.", "diarist"),
]

# Timeline: (date_en, event_en, date_te, event_te) — from rich-context §2,
# conflicts kept visible in the wording.
TIMELINE = [
    ("27 Aug 1854", "Born Ganesh Srikrishna Khaparde at Ingroli, Berar, on Ganesh Chaturthi.",
     "27 ఆగస్టు 1854", "బేరార్‌లోని ఇంగ్రోలిలో గణేశ్ చతుర్థి నాడు గణేశ్ శ్రీకృష్ణ ఖపర్డే జననం."),
    ("1884", "Law degree (sources give 1883–85); government service in Berar, then practice at Amravati.",
     "1884", "న్యాయశాస్త్ర పట్టా (మూలాలు 1883–85 అంటాయి); బేరార్‌లో ప్రభుత్వ సేవ, తరువాత అమ్రావతిలో న్యాయవాద వృత్తి."),
    ("1894–1938", "Keeps 46 diaries in all (plus an 1879 pocket diary).",
     "1894–1938", "మొత్తం 46 డైరీలు వ్రాశారు (దానితో పాటు 1879 జేబు డైరీ)."),
    ("1897", "Reception Committee president, Indian National Congress, Amravati.",
     "1897", "అమ్రావతిలో భారత జాతీయ కాంగ్రెస్ స్వాగత సంఘ అధ్యక్షుడు."),
    ("8 Sep 1910", "Gajanan Maharaj's samadhi; tradition says he directed Khaparde to Shirdi.",
     "8 సెప్టెంబరు 1910", "గజానన మహరాజ్ సమాధి; ఆయన ఖపర్డేను శిరిడీకి నిర్దేశించారని సంప్రదాయం."),
    ("5–12 Dec 1910", "First Shirdi visit; Baba's assurance; leaves with permission on 12 December.",
     "5–12 డిసెంబరు 1910", "మొదటి శిరిడీ సందర్శనం; బాబా అభయం; 12 డిసెంబరున అనుమతితో బయలుదేరారు."),
    ("Dec 1911 – 15 Mar 1912", "Long stay with family; the Shirdi Diary kept day by day; Panchadashi classes. Mrs Khaparde remains seven months.",
     "డిసెంబరు 1911 – 15 మార్చి 1912", "కుటుంబంతో దీర్ఘ నివాసం; రోజువారీ శిరిడీ డైరీ; పంచదశి తరగతులు. శ్రీమతి ఖపర్డే ఏడు నెలలు ఉన్నారు."),
    ("Jan–Feb 1912", "Son Balwant's plague; Baba shows bubos on his own body; Balwant recovers.",
     "జనవరి–ఫిబ్రవరి 1912", "కుమారుడు బలవంత్‌కు ప్లేగు; బాబా తన శరీరంపై గడ్డలు చూపారు; బలవంత్ కోలుకున్నాడు."),
    ("29–31 Dec 1915", "Third Shirdi visit (per Rigopoulos's study of the diary).",
     "29–31 డిసెంబరు 1915", "మూడవ శిరిడీ సందర్శనం (రిగోపౌలోస్ డైరీ అధ్యయనం ప్రకారం)."),
    ("19 May 1917", "Fourth visit, bringing Lokmanya Tilak for Baba's darshan (Sai tradition).",
     "19 మే 1917", "నాల్గవ సందర్శనం; లోకమాన్య తిలక్‌ను బాబా దర్శనానికి తీసుకువచ్చారు (సాయి సంప్రదాయం)."),
    ("19–20 Mar 1918", "Fifth and last visit recorded in the diary.",
     "19–20 మార్చి 1918", "డైరీలో నమోదైన ఐదవ, చివరి సందర్శనం."),
    ("1918–1936", "Member of the Council of State, Delhi.",
     "1918–1936", "ఢిల్లీలో కౌన్సిల్ ఆఫ్ స్టేట్ సభ్యుడు."),
    ("May 1919 – Jan 1920", "In England with the Home Rule League deputation; newspapers liken his wit to Mark Twain's.",
     "మే 1919 – జనవరి 1920", "హోమ్ రూల్ లీగ్ ప్రతినిధిగా ఇంగ్లండులో; ఆయన హాస్యాన్ని పత్రికలు మార్క్ ట్వైన్‌తో పోల్చాయి."),
    ("1 July 1938", "Dies at Amravati, aged 84.",
     "1 జూలై 1938", "84వ ఏట అమ్రావతిలో మరణం."),
    ("Aug 1985 – Feb 1986", "Shirdi Diary re-serialised in Shri Sai Leela magazine.",
     "ఆగస్టు 1985 – ఫిబ్రవరి 1986", "శిరిడీ డైరీ శ్రీ సాయి లీలా పత్రికలో మళ్ళీ ధారావాహికంగా వచ్చింది."),
    ("Jan–Aug 2001", "Telugu serial in Saipatham Magazine, with Sri Babuji's introduction (10 entries; left unfinished).",
     "జనవరి–ఆగస్టు 2001", "శ్రీ బాబూజీ పరిచయంతో సాయిపథం పత్రికలో తెలుగు ధారావాహిక (10 నమోదులు; అసంపూర్ణం)."),
    ("Nov 2026", "Antonio Rigopoulos's scholarly commentary on the diary published open-access (Edizioni Ca' Foscari).",
     "నవంబరు 2026", "డైరీపై ఆంటోనియో రిగోపౌలోస్ పరిశోధనాత్మక వ్యాఖ్యానం ఉచితంగా ప్రచురితం (Edizioni Ca' Foscari)."),
]


def md_blocks(text):
    """Tiny markdown: #### headings, paragraphs, *italics*, [Sources: ..] lines."""
    out = []
    for chunk in re.split(r"\n\s*\n", text.strip()):
        chunk = chunk.strip()
        if not chunk:
            continue
        # [Sources: ...] may sit on its own line inside a paragraph chunk
        lines = chunk.split("\n")
        src_lines = [l for l in lines if l.strip().startswith("[")]
        if src_lines and not chunk.startswith("["):
            body = "\n".join(l for l in lines if not l.strip().startswith("["))
            out.extend(md_blocks(body))
            urls = re.findall(r"https?://[^\s;\]]+", " ".join(src_lines))
            out.append(("src", urls))
        elif chunk.startswith("#### "):
            out.append(("h", chunk[5:].strip()))
        elif chunk.startswith("[") and ("Sources:" in chunk or "మూలా" in chunk):
            urls = re.findall(r"https?://[^\s;\]]+", chunk)
            out.append(("src", urls))
        else:
            out.append(("p", chunk.replace("\n", " ")))
    return out


def inline(s):
    s = html.escape(s)
    s = re.sub(r"\*([^*]+)\*", r"<i>\1</i>", s)
    return s


def parse_context():
    raw = (HID / "khaparde-rich-context.md").read_text()
    en = raw.split("## 1. Ready-to-publish section — English")[1]
    en = en.split("## 1b.")[0].split("### Khaparde and Baba")[1].split("\n---")[0]
    te = raw.split("## 1b. Ready-to-publish section — Telugu (magazine spellings)")[1]
    te = te.split("---")[0].split("### ఖపర్డే — బాబా")[1]
    # Quote softenings: Narasimhaswami wording not re-confirmed live
    # (yumpu extract only) — paraphrase, no quotation marks.
    en = en.replace('Narasimhaswami\'s judgement still stands: "the diary '
                    'is an extrovert diary" — Khaparde never revealed',
                    "Narasimhaswami called it an extrovert diary — "
                    "Khaparde never revealed")
    en = en.replace('Khaparde wrote that Baba "came very near to his '
                    'idea of God" — the careful words',
                    "Khaparde wrote that Baba came very near to his "
                    "idea of God — the careful words")
    te = te.replace('నరసింహస్వామి అంచనా నేటికీ నిలుస్తుంది: "ఈ డైరీ '
                    'బహిర్ముఖ డైరీ" — ఖపర్డే',
                    "నరసింహస్వామి దీనిని బహిర్ముఖ డైరీ అన్నారు — ఖపర్డే")
    te = te.replace('బాబా "నా దేవుని భావనకు చాలా దగ్గరగా వచ్చారు" అని',
                    "బాబా నా దేవుని భావనకు చాలా దగ్గరగా వచ్చారు అని")
    # Satcharitra exact wording confirmed live 2026-12-13.
    en = en.replace('"the richest and most famous advocate of Amraoti (Berar)"',
                    '"the richest and the most famous advocate of Amraoti (Berar)"')
    return md_blocks(en), md_blocks(te)


def context_html(blocks_en, blocks_te):
    """Render EN/TE block pairs; images inserted after matching headings."""
    assert len(blocks_en) == len(blocks_te), (len(blocks_en), len(blocks_te))
    out = []
    used = set()
    for (kind, en), (_, te) in zip(blocks_en, blocks_te):
        if kind == "h":
            out.append(f'<h3><span data-lang="en">{inline(en)}</span>'
                       f'<span data-lang="te" hidden>{inline(te)}</span></h3>')
            for i, (fn, cen, cte, kren, krte, after) in enumerate(IMAGES):
                if i not in used and after.lower() in en.lower():
                    used.add(i)
                    out.append(
                        f'<figure class="plate"><img loading="lazy" '
                        f'src="/devotees/dadasaheb-khaparde/assets/{fn}" '
                        f'alt="{html.escape(cen)}"><figcaption>'
                        f'<span data-lang="en">{inline(cen)} {kren}</span>'
                        f'<span data-lang="te" hidden>{inline(cte)} {krte}</span>'
                        f'</figcaption></figure>')
        elif kind == "src":
            links = " · ".join(
                f'<a href="{u}" target="_blank" rel="noopener">'
                f'{html.escape(re.sub(r"^https?://", "", u).split("/")[0])}</a>'
                for u in en)
            out.append(f'<p class="src"><span data-lang="en">Sources: {links}</span>'
                       f'<span data-lang="te" hidden>మూలాలు: {links}</span></p>')
        else:
            out.append(f'<p data-lang="en">{inline(en)}</p>'
                       f'<p data-lang="te" hidden>{inline(te)}</p>')
    assert len(used) == len(IMAGES), used
    # Timeline
    rows_en = "".join(f"<tr><th>{html.escape(d)}</th><td>{inline(e)}</td></tr>"
                      for d, e, _, _ in TIMELINE)
    rows_te = "".join(f"<tr><th>{html.escape(d)}</th><td>{inline(e)}</td></tr>"
                      for _, _, d, e in TIMELINE)
    out.append('<h3><span data-lang="en">Timeline</span>'
               '<span data-lang="te" hidden>కాలక్రమం</span></h3>')
    out.append(f'<table class="meta timeline" data-lang="en">{rows_en}</table>')
    out.append(f'<table class="meta timeline" data-lang="te" hidden>{rows_te}</table>')
    return "\n".join(out)


def paras(text):
    return "".join(f"<p>{inline(p.replace(chr(10), ' '))}</p>"
                   for p in re.split(r"\n\s*\n", text.strip()) if p.strip())


def main():
    frag = json.loads((ROOT / "tools/khaparde_hub_fragments.json").read_text())
    about = json.loads((HID / "intro-about.json").read_text())
    guruji = json.loads((HID / "guruji.json").read_text())
    mentions = json.loads((HID / "mentions.json").read_text())
    blocks_en, blocks_te = parse_context()
    old = (ROOT / "devotees/dadasaheb-khaparde/index.html").read_text()
    head = old.split("<body>")[0]
    head = head.replace(
        'content="The story of Dadasaheb Khaparde (G. S. Khaparde), devotee of Sai Baba of Shirdi."',
        'content="Dadasaheb Khaparde (G. S. Khaparde) and Sai Baba — '
        'Sri Babuji\'s Saipatham introduction, what Guruji said, fellow '
        'devotees\' accounts, and his Shirdi Diary in Telugu and English."')
    extra_css = """
/* khaparde-hub */
.langtoggle{display:inline-flex;border:1.5px solid var(--accent);border-radius:999px;overflow:hidden;margin:10px 0}
.langtoggle button{font:inherit;font-weight:700;padding:7px 20px;background:transparent;color:var(--accent-strong);border:0;cursor:pointer}
.langtoggle button[aria-pressed="true"]{background:var(--accent);color:#fff}
.toc{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:14px 20px;margin:16px 0;box-shadow:var(--shadow)}
.toc ol{margin:8px 0 0;padding-left:22px;line-height:2}
section.hub{margin:30px 0}
section.hub>h2{border-bottom:2px solid var(--accent-soft);padding-bottom:6px}
.share{font:inherit;font-weight:600;background:var(--accent-soft);color:var(--accent-strong);border:1.5px solid var(--accent);border-radius:10px;padding:7px 14px;cursor:pointer}
.btn{display:inline-flex;gap:7px;font-weight:700;text-decoration:none;background:var(--accent);color:#fff;border-radius:10px;padding:10px 18px;margin:4px 8px 4px 0}
.btn.alt{background:transparent;color:var(--accent-strong);border:1.5px solid var(--accent)}
blockquote.q{margin:0 0 14px;padding:10px 16px;border-left:3px solid var(--accent);background:var(--surface-soft);border-radius:0 10px 10px 0}
figure.plate{margin:18px auto;text-align:center;max-width:520px}
figure.plate img{max-width:100%;height:auto;border-radius:12px;border:1px solid var(--line);box-shadow:var(--shadow)}
figure.plate figcaption{color:var(--muted);font-size:.88rem;margin-top:7px;line-height:1.5}
.figures{display:flex;gap:18px;flex-wrap:wrap;justify-content:center}
.figures figure{margin:0;text-align:center;max-width:300px}
.figures img{width:100%;height:auto;border-radius:12px;border:1px solid var(--line)}
.figures figcaption{color:var(--muted);font-size:.88rem;margin-top:6px}
table.timeline th{width:190px}
[hidden]{display:none!important}
"""
    head = re.sub(r"\n/\* khaparde-hub \*/.*?(?=</style>)", "", head, flags=re.S)
    head = head.replace("</style>", extra_css + "</style>")

    toc_items = "".join(
        f'<li><a href="#te/{sid}" data-toc="{sid}">'
        f'<span data-lang="en">{html.escape(en)}</span>'
        f'<span data-lang="te" hidden>{html.escape(te)}</span></a></li>'
        for sid, te, en in SECTIONS)

    def share(sid):
        return (f'<p><button type="button" class="share" data-share="{sid}">'
                f'🔗 <span data-lang="en">Copy link</span>'
                f'<span data-lang="te" hidden>లింక్ కాపీ చేయండి</span>'
                f'</button></p>')

    def h2(sid, te, en):
        return (f'<h2><span data-lang="en">{html.escape(en)}</span>'
                f'<span data-lang="te" hidden>{html.escape(te)}</span></h2>')

    sec = {s[0]: s for s in SECTIONS}

    intro = f"""
<section class="hub" id="sec-intro">{h2(*sec['intro'])}
<div class="figures">
<figure><img loading="lazy" src="/photos/assets/devotees/119odoHBpDzZYHemArqYH5Vel57-5Vcg7.jpg" alt="G. S. Khaparde (Dadasaheb Khaparde)"><figcaption>G. S. Khaparde (Dadasaheb Khaparde)</figcaption></figure>
<figure><img loading="lazy" src="/photos/assets/devotees/1uBtTI6kvRpT-LaDbR3lAxYZ9_zXy-d7_.jpg" alt="Dadasaheb Khaparde with Mrs Lakshmi Bai Khaparde"><figcaption><span data-lang="en">Dadasaheb Khaparde with Mrs Lakshmi Bai Khaparde (captioned “MRS. LAKSHMI BAI KHAPARDE” on the photograph)</span><span data-lang="te" hidden>దాదాసాహెబ్ ఖపర్డే, శ్రీమతి లక్ష్మీబాయి ఖపర్డేతో (ఛాయాచిత్రంపై “MRS. LAKSHMI BAI KHAPARDE” అని ఉంది)</span></figcaption></figure>
</div>
<div data-lang="en">{paras(about['about_en'])}</div>
<div data-lang="te" hidden>{paras(about['about_te'])}</div>
<p class="note"><span data-lang="en">Editorial note: the Saipatham introduction above names Khaparde's elder son “Balasaheb” as printed; his name was Balkrishna Ganesh Khaparde, alias Babasaheb. His wife is named Lakshmibai in Sai chronologies and diary tradition; the Satcharitra calls her only Mrs Khaparde.</span><span data-lang="te" hidden>సంపాదకీయ గమనిక: పై సాయిపథం పరిచయంలో ఖపర్డే పెద్ద కుమారుని పేరు ముద్రితమైనట్లు “బాలాసాహెబ్” అని ఉంది; ఆయన పేరు బాలకృష్ణ గణేశ్ ఖపర్డే, అలియాస్ బాబాసాహెబ్. ఆయన భార్య పేరు సాయి కాలక్రమాలలో, డైరీ సంప్రదాయంలో లక్ష్మీబాయి; సచ్చరిత్ర ఆమెను శ్రీమతి ఖపర్డే అని మాత్రమే పిలుస్తుంది.</span></p>
{share('intro')}</section>"""

    guruji_items = "".join(
        f'<h3><span data-lang="en">{inline(g["h_en"])}</span>'
        f'<span data-lang="te" hidden>{inline(g["h_te"])}</span></h3>'
        f'<blockquote class="q"><span data-lang="en">{inline(g["q_en"])}</span>'
        f'<span data-lang="te" hidden>{inline(g["q_te"])}</span>'
        f'<footer class="src">— <a href="{g["url"]}" target="_blank" rel="noopener">'
        f'{inline(g["src"])}</a></footer></blockquote>'
        for g in guruji)
    guruji_sec = f"""
<section class="hub" id="sec-guruji">{h2(*sec['guruji'])}
{guruji_items}
<h3><span data-lang="en">Dr Antonio Rigopoulos, in conversation with Guruji</span><span data-lang="te" hidden>డా. ఆంటోనియో రిగోపౌలోస్, గురుజీతో సంభాషణలో</span></h3>
{frag['rigopoulos']}
{share('guruji')}</section>"""

    mention_items = "".join(
        f'<blockquote class="q"><span data-lang="en">{inline(m["en"])}</span>'
        f'<span data-lang="te" hidden>{inline(m["te"])}</span>'
        f'<footer class="src">— <a href="{m["url"]}" target="_blank" rel="noopener">'
        f'{inline(m["profile"])}, Blessed Ones (saibaba.com)</a></footer></blockquote>'
        for m in mentions)
    devotees_sec = f"""
<section class="hub" id="sec-devotees">{h2(*sec['devotees'])}
<p><span data-lang="en">Khaparde has no profile of his own in Blessed Ones, the devotees section of saibaba.com, but fellow devotees mention him in their accounts:</span><span data-lang="te" hidden>saibaba.com భక్తుల విభాగమైన ‘బ్లెస్డ్ వన్స్’లో ఖపర్డేకు స్వంత పరిచయ పేజీ లేదు; అయితే తోటి భక్తులు తమ వృత్తాంతాలలో ఆయనను ప్రస్తావించారు:</span></p>
{mention_items}
{share('devotees')}</section>"""

    context_sec = f"""
<section class="hub" id="sec-context">{h2(*sec['context'])}
{context_html(blocks_en, blocks_te)}
{frag['story']}
{share('context')}</section>"""

    diary_sec = f"""
<section class="hub" id="sec-diary">{h2(*sec['diary'])}
<p><span data-lang="en">Dadasaheb Khaparde's diary of his stays at Shirdi (1910–1915), 127 dated entries — read the pure book on this site, in Telugu or English. The Telugu version is an AI translation of the English original.</span><span data-lang="te" hidden>శిరిడీలో దాదాసాహెబ్ ఖపర్డే నివాసాల డైరీ (1910–1915), 127 తేదీల నమోదులు — తెలుగులోగానీ ఆంగ్లంలోగానీ ఈ సైట్‌లో చదవండి. తెలుగు రూపం ఆంగ్ల మూలానికి AI అనువాదం.</span></p>
<p><a class="btn" href="/books/khaparde-diary/#te/1910-12-04">📖 <span data-lang="en">Read in Telugu</span><span data-lang="te" hidden>తెలుగులో చదవండి</span></a>
<a class="btn" href="/books/khaparde-diary/#en/1910-12-04">📖 <span data-lang="en">Read in English</span><span data-lang="te" hidden>ఆంగ్లంలో చదవండి</span></a></p>
<p><a class="btn alt" href="https://files.pathofsai.com/books/khaparde-diary-telugu.pdf" download>⬇ <span data-lang="en">Download Telugu PDF</span><span data-lang="te" hidden>తెలుగు PDF డౌన్‌లోడ్</span></a>
<a class="btn alt" href="https://files.pathofsai.com/books/khaparde-diary.pdf" download>⬇ <span data-lang="en">Download English PDF</span><span data-lang="te" hidden>ఆంగ్ల PDF డౌన్‌లోడ్</span></a></p>
{share('diary')}</section>"""

    body = f"""<body>
<nav class="sitenav" aria-label="Site navigation">
<a href="/">Home</a>
<a href="/digests/">Digests</a>
<a href="/books/">Books</a>
<a href="/music/">Music</a>
<a href="/photos/">Photos</a>
<a href="/devotees/" class="active" aria-current="page">Devotees</a>
</nav><nav class="breadcrumb" aria-label="Breadcrumb"><a href="/">Home</a> › <a href="/devotees/">Devotees</a> › <span aria-current="page">Dadasaheb Khaparde (G. S. Khaparde)</span></nav>
<main><section class="hero"><img class="portrait" src="/photos/assets/devotees/119odoHBpDzZYHemArqYH5Vel57-5Vcg7.jpg" alt="Portrait of Dadasaheb Khaparde (G. S. Khaparde)"><div class="hero-text"><h1>Dadasaheb Khaparde (G. S. Khaparde)</h1><p class="dek"><span data-lang="en">Devotee of Sai Baba; kept the Shirdi Diary, 1910–1918.</span><span data-lang="te" hidden>సాయిబాబా భక్తుడు; 1910–1918 శిరిడీ డైరీ వ్రాశారు.</span></p>
<span class="langtoggle" role="group" aria-label="Language"><button id="langTe" aria-pressed="false">తెలుగు</button><button id="langEn" aria-pressed="true">English</button></span>
</div></section>
{frag['meta']}
<nav class="toc" aria-label="Contents"><strong><span data-lang="en">Contents</span><span data-lang="te" hidden>విషయసూచిక</span></strong>
<ol id="mainToc">{toc_items}</ol></nav>
{intro}
{guruji_sec}
{devotees_sec}
{context_sec}
{diary_sec}
<h2><span data-lang="en">Sources</span><span data-lang="te" hidden>మూలాలు</span></h2>
<ul><li>Satcharitra Ch. 4, 6, 7, 27, 42</li><li>Saipatham Magazine, Jan–Aug 2001 (Khaparde Diary serial, introduction by Sri Babuji)</li><li>Blessed Ones, saibaba.com</li><li>Guruji Rigopoulos conversation (MMkJeNKPFFQ) 01:10:24</li><li><i>Correspondence and Diary of G. S. Khaparde 1897–1934</i>, Vol. VII, Government of Maharashtra (plates, courtesy Kesari-Maratha Trust)</li></ul>
<p class="src">Photos: SaiLib devotee photo collection; plates as credited.</p>
<nav class="pager"><a href="/devotees/bapusaheb-jog/">← Bapusaheb Jog</a><a href="/devotees/gopal-rao-buti/">Gopal Rao Buti (Bapusaheb Buti) →</a></nav></main>
<footer><a href="/">Home</a> · <a href="/digests/">Digests</a> · <a href="/books/">Books</a> · <a href="/music/">Music</a> · <a href="/photos/">Photos</a> · <a href="/devotees/">Devotees</a> · <a href="/whats-new/">What&rsquo;s New</a><br>Devotee stories are quoted verbatim from the sources cited on each page.</footer>
<script>
(function(){{
"use strict";
var lang="en";
var IDS={json.dumps([s[0] for s in SECTIONS])};
function apply(){{
  document.documentElement.lang=lang;
  document.querySelectorAll("[data-lang]").forEach(function(el){{
    el.hidden=el.getAttribute("data-lang")!==lang;}});
  document.getElementById("langTe").setAttribute("aria-pressed",lang==="te");
  document.getElementById("langEn").setAttribute("aria-pressed",lang==="en");
  document.querySelectorAll("[data-toc]").forEach(function(a){{
    a.href="#"+lang+"/"+a.getAttribute("data-toc");}});
}}
function fromHash(){{
  var m=/^#(te|en)\\/(intro|guruji|devotees|context|diary)$/.exec(location.hash||"");
  if(m){{lang=m[1];apply();
    setTimeout(function(){{var el=document.getElementById("sec-"+m[2]);
      if(el)el.scrollIntoView();}},50);return true;}}
  var p=/^#(intro|guruji|devotees|context|diary)$/.exec(location.hash||"");
  if(p){{setTimeout(function(){{var el=document.getElementById("sec-"+p[1]);
    if(el)el.scrollIntoView();}},50);return true;}}
  return false;
}}
document.getElementById("langTe").addEventListener("click",function(){{
  lang="te";history.replaceState(null,"","#te/intro");apply();}});
document.getElementById("langEn").addEventListener("click",function(){{
  lang="en";history.replaceState(null,"","#en/intro");apply();}});
document.addEventListener("click",function(e){{
  var btn=e.target.closest("[data-share]");if(!btn)return;
  var url=location.origin+location.pathname+"#"+lang+"/"+btn.getAttribute("data-share");
  function done(){{btn.textContent="✓ "+(lang==="te"?"కాపీ అయింది":"Copied");}}
  if(navigator.clipboard&&navigator.clipboard.writeText)
    navigator.clipboard.writeText(url).then(done,function(){{prompt("Copy link:",url);}});
  else prompt("Copy link:",url);
}});
window.addEventListener("hashchange",fromHash);
if(!fromHash())apply();
}})();
</script>
</body>
</html>
"""
    out = ROOT / "devotees/dadasaheb-khaparde/index.html"
    out.write_text(head + body)
    print(f"hub -> {out.relative_to(ROOT)} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
