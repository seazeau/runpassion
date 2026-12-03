from email.utils import parsedate_to_datetime
import html
import json
import os
import re

TEMPLATE_FILE = "index.html"
DATA_FILE = "articles_data.js"
OUT_DIR = "pages"
SITE_URL = "https://runpassion.fr"


def normalize_iso_date(raw_date: str) -> str:
    s = (raw_date or "").strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}", s):
        return s[:10]
    try:
        return parsedate_to_datetime(s).date().isoformat()
    except Exception:
        return "2026-11-14"


def clean_slug(slug: str) -> str:
    return re.sub(r"^test-", "", (slug or "").strip().strip("/"))


def strip_html(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text or "")).strip()


def full_img_url(img: str) -> str:
    if not img:
        return f"{SITE_URL}/RUN.png"
    if img.startswith("http"):
        return img
    return f"{SITE_URL}/{img.lstrip('/')}"


def main():
    with open(TEMPLATE_FILE, "r", encoding="utf-8") as f:
        template = f.read()

    with open(DATA_FILE, "r", encoding="utf-8") as f:
        raw = f.read()

    articles = json.loads(raw[raw.find("[") : raw.rfind("]") + 1])

    os.makedirs(OUT_DIR, exist_ok=True)

    de_articles = []
    if os.path.exists("articles_data_de.json"):
        with open("articles_data_de.json", "r", encoding="utf-8") as f:
            de_articles = json.load(f)
    de_slugs = {clean_slug(a.get("slug", "")) for a in de_articles if a.get("slug")}

    generated = 0
    seen = set()

    for art in articles:
        slug = clean_slug(art.get("slug", ""))
        if not slug or slug in seen:
            continue
        seen.add(slug)

        title = strip_html(art.get("title", "RunPassion"))
        category = strip_html(art.get("category") or "Articles")
        full_title = f"{title} | RunPassion"
        if category == "Matériel" and re.match(r"^Test(?:\s*:\s*|\s+)", title) and "avis" not in title.lower():
            model_part = re.sub(r"^Test(?:\s*:\s*|\s+)", "", title).strip()
            candidate = f"Test & Avis {model_part} | RunPassion"
            if len(candidate) <= 68:
                full_title = candidate

        raw_desc = strip_html(art.get("excerpt") or art.get("content", ""))
        if len(raw_desc) > 158:
            cut_desc = raw_desc[:156]
            if " " in cut_desc:
                cut_desc = cut_desc.rsplit(" ", 1)[0].rstrip(" ,;:-")
            desc = cut_desc + "…"
        else:
            desc = raw_desc.strip()
        url = f"{SITE_URL}/{slug}"
        img_url = full_img_url(art.get("image", ""))
        date_pub = normalize_iso_date(art.get("date", ""))
        author = art.get("author") or "Vincent Buisson"
        word_count = len(strip_html(art.get("content", "")).split())

        e_title = html.escape(full_title, quote=True)
        e_desc = html.escape(desc, quote=True)
        e_url = html.escape(url, quote=True)
        e_img = html.escape(img_url, quote=True)

        graph_nodes = [
            {
                "@type": "BlogPosting",
                "headline": title,
                "description": desc,
                "image": img_url,
                "datePublished": date_pub,
                "articleSection": category,
                "wordCount": word_count,
                "author": {"@type": "Person", "name": author},
                "publisher": {
                    "@type": "Organization",
                    "name": "RunPassion",
                    "url": f"{SITE_URL}/",
                },
                "mainEntityOfPage": {
                    "@type": "WebPage",
                    "@id": url,
                },
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {
                        "@type": "ListItem",
                        "position": 1,
                        "name": "Accueil",
                        "item": f"{SITE_URL}/",
                    },
                    {
                        "@type": "ListItem",
                        "position": 2,
                        "name": category,
                        "item": f"{SITE_URL}/#articles",
                    },
                    {
                        "@type": "ListItem",
                        "position": 3,
                        "name": title,
                        "item": url,
                    },
                ],
            },
        ]

        if category == "Matériel":
            product_name = re.sub(r"^Test(?:\s*&\s*Avis)?(?:\s*:\s*|\s+)", "", title).split(":")[0].strip() or title
            notes = art.get("notes") or {}
            note_vals = [float(v) for v in notes.values() if isinstance(v, (int, float))] if isinstance(notes, dict) else []
            avg_note = f"{sum(note_vals) / len(note_vals):.1f}" if note_vals else "8.8"
            product_node = {
                "@type": "Product",
                "name": product_name,
                "image": img_url,
                "description": desc,
                "review": {
                    "@type": "Review",
                    "author": {"@type": "Person", "name": author},
                    "reviewRating": {
                        "@type": "Rating",
                        "ratingValue": avg_note,
                        "bestRating": "10",
                        "worstRating": "1",
                    },
                },
            }
            raw_prix = str((art.get("specs") or {}).get("prix", ""))
            price_match = re.search(r"(\d+(?:[.,]\d{1,2})?)", raw_prix)
            if price_match:
                product_node["offers"] = {
                    "@type": "Offer",
                    "price": price_match.group(1).replace(",", "."),
                    "priceCurrency": "EUR",
                    "availability": "https://schema.org/InStock",
                    "url": art.get("affiliateLink") or url,
                }
            graph_nodes.append(product_node)

        ld_json = json.dumps(
            {
                "@context": "https://schema.org",
                "@graph": graph_nodes,
            },
            ensure_ascii=False,
        ).replace("</", "<\\/")

        hreflang_block = ""
        if slug in de_slugs:
            de_url = html.escape(f"{SITE_URL}/de/{slug}", quote=True)
            hreflang_block = (
                f'\n    <link rel="alternate" hreflang="fr" href="{e_url}">'
                f'\n    <link rel="alternate" hreflang="de" href="{de_url}">'
                f'\n    <link rel="alternate" hreflang="x-default" href="{e_url}">'
            )

        seo_block = f"""<title id="meta-title">{e_title}</title>
    <meta name="description" id="meta-desc" content="{e_desc}">
    <link rel="canonical" id="canonical-url" href="{e_url}">{hreflang_block}

    <!-- OPEN GRAPH & TWITTER -->
    <meta property="og:type" content="article">
    <meta property="og:url" content="{e_url}">
    <meta property="og:title" content="{e_title}">
    <meta property="og:description" content="{e_desc}">
    <meta property="og:image" content="{e_img}">
    <meta name="twitter:card" content="summary_large_image">
    <meta name="twitter:title" content="{e_title}">
    <meta name="twitter:description" content="{e_desc}">
    <meta name="twitter:image" content="{e_img}">
    <script type="application/ld+json" id="json-ld-schema">{ld_json}</script>"""

        # Replace the <title>...<meta og:image/twitter:*> block in template (lambda prevents \n unescaping)
        page_html = re.sub(
            r'<title id="meta-title">.*?</title>.*?<meta property="og:image"[^>]*>(?:\s*<meta name="twitter:[^>]*>)*',
            lambda _: seo_block,
            template,
            count=1,
            flags=re.DOTALL,
        )

        # Inject noscript SEO content right before </body> for crawlers that don't run JS
        noscript_seo = (
            f'<noscript><article style="max-width:800px;margin:2rem auto;padding:1rem;color:#fff;">'
            f'<h1>{html.escape(title)}</h1>'
            f'<p>{html.escape(desc)}</p>'
            f'{art.get("content", "")}'
            f'</article></noscript>\n</body>'
        )
        page_html = page_html.replace("</body>", noscript_seo, 1)

        out_path = os.path.join(OUT_DIR, f"{slug}.html")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(page_html)
        generated += 1

    print(f"Generated {generated} SEO HTML pages in {OUT_DIR}/")
    if de_articles:
        generate_de_site(de_articles)


def generate_de_site(de_articles):
    os.makedirs("de", exist_ok=True)
    de_pages_dir = os.path.join(OUT_DIR, "de")
    os.makedirs(de_pages_dir, exist_ok=True)

    shared_head_styles = """    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <base href="/">
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&display=swap" rel="stylesheet">
    <style>
        :root { --bg: #0a0a0c; --card: #141519; --border: rgba(255,255,255,0.09); --yellow: #fcb900; --text: #e5e7eb; --muted: #9ca3af; }
        * { box-sizing: border-box; }
        body { margin: 0; font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif; background: var(--bg); color: var(--text); line-height: 1.75; }
        a { color: var(--yellow); text-decoration: none; }
        a:hover { text-decoration: underline; }
        header { position: sticky; top: 0; z-index: 50; background: rgba(10,10,12,0.92); backdrop-filter: blur(12px); border-bottom: 1px solid var(--border); }
        .nav-inner { max-width: 1160px; margin: 0 auto; padding: 0 24px; height: 74px; display: flex; align-items: center; justify-content: space-between; gap: 16px; }
        .logo { font-size: 1.35rem; font-weight: 900; font-style: italic; letter-spacing: -0.04em; color: #fff; text-decoration: none !important; }
        .logo span { color: var(--yellow); }
        .nav-links { display: flex; align-items: center; gap: 18px; font-size: 0.78rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.08em; }
        .nav-links a { color: #d1d5db; }
        .nav-links a:hover { color: var(--yellow); text-decoration: none; }
        .lang-pill { border: 1px solid rgba(255,255,255,0.18); padding: 5px 10px; border-radius: 8px; color: #fff !important; font-weight: 800; }
        .lang-pill:hover { background: var(--yellow); color: #000 !important; border-color: var(--yellow); }
        .wrap { max-width: 1160px; margin: 0 auto; padding: 48px 24px 80px; }
        .article-wrap { max-width: 860px; margin: 0 auto; padding: 40px 24px 80px; }
        .eyebrow { display: inline-block; padding: 4px 12px; border-radius: 999px; background: rgba(252,185,0,0.14); color: var(--yellow); font-size: 0.72rem; font-weight: 800; text-transform: uppercase; letter-spacing: 0.14em; margin-bottom: 14px; }
        h1 { font-size: clamp(1.85rem, 4vw, 2.75rem); font-weight: 900; line-height: 1.15; letter-spacing: -0.025em; color: #fff; margin: 0 0 16px; }
        .meta { color: var(--muted); font-size: 0.85rem; margin-bottom: 28px; display: flex; flex-wrap: wrap; gap: 14px; align-items: center; }
        .hero-img { width: 100%; border-radius: 20px; display: block; margin: 0 0 32px; border: 1px solid var(--border); max-height: 540px; object-fit: cover; }
        .article-content p, .article-content li { text-align: justify; color: #d1d5db; font-size: 1.03rem; }
        .article-content h2 { color: #fff; font-size: 1.45rem; font-weight: 800; margin: 2.2rem 0 0.9rem; letter-spacing: -0.015em; }
        .article-content ul { padding-left: 1.25rem; margin: 1rem 0 1.4rem; }
        .article-content li { margin-bottom: 0.55rem; }
        .article-content blockquote { margin: 1.6rem 0; padding: 1.1rem 1.4rem; border-left: 4px solid var(--yellow); background: rgba(255,255,255,0.03); border-radius: 0 12px 12px 0; }
        .article-content table { width: 100%; border-collapse: collapse; margin: 1.5rem 0; font-size: 0.92rem; background: var(--card); border-radius: 12px; overflow: hidden; border: 1px solid var(--border); }
        .article-content th, .article-content td { padding: 11px 14px; text-align: left; border-bottom: 1px solid var(--border); }
        .article-content th { background: rgba(252,185,0,0.1); color: var(--yellow); font-weight: 800; text-transform: uppercase; font-size: 0.76rem; letter-spacing: 0.08em; }
        .custom-auto-gallery { display: grid; gap: 14px; margin: 1.8rem 0; }
        .custom-auto-gallery[data-cols="2"] { grid-template-columns: repeat(2, 1fr); }
        .custom-auto-gallery[data-cols="3"] { grid-template-columns: repeat(3, 1fr); }
        .custom-auto-gallery img { width: 100%; height: 100%; object-fit: cover; border-radius: 14px; border: 1px solid var(--border); display: block; }
        @media (max-width: 680px) { .custom-auto-gallery[data-cols="2"], .custom-auto-gallery[data-cols="3"] { grid-template-columns: 1fr; } }
        .specs-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin: 24px 0 30px; }
        .spec-box { background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 14px; }
        .spec-label { font-size: 0.7rem; text-transform: uppercase; letter-spacing: 0.1em; color: var(--muted); font-weight: 700; }
        .spec-val { font-size: 0.98rem; font-weight: 800; color: #fff; margin-top: 4px; }
        .pros-cons { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin: 28px 0; }
        @media (max-width: 680px) { .pros-cons { grid-template-columns: 1fr; } }
        .pc-card { background: var(--card); border: 1px solid var(--border); border-radius: 16px; padding: 20px; }
        .pc-card h3 { margin: 0 0 12px; font-size: 0.95rem; text-transform: uppercase; letter-spacing: 0.08em; }
        .pc-card.pros h3 { color: #34d399; }
        .pc-card.cons h3 { color: #f87171; }
        .pc-card ul { margin: 0; padding-left: 1.1rem; font-size: 0.92rem; }
        .cta-box { margin: 36px 0; padding: 26px; border-radius: 20px; background: linear-gradient(135deg, #161820, #0d1322); border: 1px solid rgba(252,185,0,0.3); display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 16px; }
        .btn-yellow { display: inline-flex; align-items: center; gap: 8px; background: var(--yellow); color: #000 !important; font-weight: 900; font-size: 0.82rem; text-transform: uppercase; letter-spacing: 0.08em; padding: 12px 20px; border-radius: 12px; text-decoration: none !important; }
        .btn-yellow:hover { background: #fff; }
        .cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(310px, 1fr)); gap: 24px; margin-top: 32px; }
        .card { background: var(--card); border: 1px solid var(--border); border-radius: 20px; overflow: hidden; display: flex; flex-direction: column; transition: transform 0.2s, border-color 0.2s; color: inherit; text-decoration: none !important; }
        .card:hover { transform: translateY(-3px); border-color: rgba(252,185,0,0.45); }
        .card img { width: 100%; height: 210px; object-fit: cover; display: block; }
        .card-body { padding: 20px; display: flex; flex-direction: column; flex: 1; }
        .card-cat { font-size: 0.7rem; font-weight: 800; text-transform: uppercase; letter-spacing: 0.12em; color: var(--yellow); margin-bottom: 8px; }
        .card-title { font-size: 1.08rem; font-weight: 800; color: #fff; line-height: 1.35; margin: 0 0 10px; }
        .card-desc { font-size: 0.88rem; color: var(--muted); line-height: 1.55; margin: 0 0 14px; flex: 1; }
        .card-date { font-size: 0.76rem; color: #6b7280; font-weight: 600; }
        footer { border-top: 1px solid var(--border); padding: 32px 24px; text-align: center; color: var(--muted); font-size: 0.82rem; }
    </style>"""

    # 1. Generate German Home Page: de/index.html
    cards_html = []
    for art in de_articles:
        s = clean_slug(art["slug"])
        c_title = html.escape(art["title"])
        c_cat = html.escape(art.get("category", "News"))
        c_desc = html.escape(art.get("excerpt", ""))
        c_img = html.escape(art.get("image", ""), quote=True)
        c_date = html.escape(art.get("date", ""))
        cards_html.append(f"""        <a href="/de/{s}" class="card">
            <img src="{c_img}" alt="{c_title}" loading="lazy">
            <div class="card-body">
                <div class="card-cat">{c_cat}</div>
                <h2 class="card-title">{c_title}</h2>
                <p class="card-desc">{c_desc}</p>
                <div class="card-date">{c_date} • Von Vincent</div>
            </div>
        </a>""")

    de_home_html = f"""<!DOCTYPE html>
<html lang="de">
<head>
{shared_head_styles}
    <title>RunPassion Deutschland — Laufschuh-Tests, Carbon-Vergleiche &amp; Marathon-News</title>
    <meta name="description" content="Unabhängige Laufschuh-Tests, Vergleiche von Carbon-Wettkampfschuhen und aktuelle Marathon-News auf Deutsch von RunPassion.">
    <link rel="canonical" href="{SITE_URL}/de">
    <link rel="alternate" hreflang="fr" href="{SITE_URL}/">
    <link rel="alternate" hreflang="de" href="{SITE_URL}/de">
    <link rel="alternate" hreflang="x-default" href="{SITE_URL}/">
    <meta property="og:type" content="website">
    <meta property="og:url" content="{SITE_URL}/de">
    <meta property="og:title" content="RunPassion Deutschland — Laufschuh-Tests &amp; Running-News">
    <meta property="og:description" content="Unabhängige Laufschuh-Tests, Carbon-Vergleiche und aktuelle Marathon-News auf Deutsch.">
</head>
<body>
    <header>
        <div class="nav-inner">
            <a href="/de" class="logo">RUN<span>PASSION</span></a>
            <nav class="nav-links">
                <a href="/de">Startseite</a>
                <a href="https://top4running.de/?a_box=sc3esau3" target="_blank" rel="noopener noreferrer">Top4Running -5%</a>
                <a href="/" class="lang-pill" title="Version française">FR</a>
            </nav>
        </div>
    </header>
    <main class="wrap">
        <span class="eyebrow">RunPassion • Deutsche Ausgabe</span>
        <h1>Laufschuh-Tests, Neuheiten &amp; Marathon-News</h1>
        <p style="color:#9ca3af;max-width:720px;font-size:1.02rem;margin:0 0 28px;">Ausgewählte Praxistests, exklusive Produktneuheiten (Adidas, Nike, Salomon, Kiprun, Mount to Coast) und internationale Marathon-Analysen auf Deutsch.</p>

        <div class="cta-box">
            <div>
                <div style="color:#fcb900;font-size:0.75rem;font-weight:800;text-transform:uppercase;letter-spacing:0.12em;">Leser-Vorteil Top4Running</div>
                <div style="color:#fff;font-size:1.05rem;font-weight:800;margin-top:4px;">-5 % Extra-Rabatt auf Laufschuhe mit dem Code <span style="color:#fcb900;font-family:monospace;">RUNPASSION</span></div>
            </div>
            <a href="https://top4running.de/?a_box=sc3esau3" target="_blank" rel="noopener noreferrer" class="btn-yellow">Zu Top4Running →</a>
        </div>

        <div class="cards">
{"".join(cards_html)}
        </div>
    </main>
    <footer>
        © 2026 RunPassion.fr — Unabhängiges Running-Magazin • <a href="/">Version française</a>
    </footer>
</body>
</html>"""

    with open(os.path.join("de", "index.html"), "w", encoding="utf-8") as f:
        f.write(de_home_html)

    # 2. Generate individual German SEO pages: pages/de/<slug>.html
    for art in de_articles:
        slug = clean_slug(art["slug"])
        title = art["title"]
        category = art.get("category", "News")
        author = art.get("author", "Vincent")
        date = art.get("date", "2026-12-03")
        raw_desc = strip_html(art.get("excerpt", "") or title)
        desc = raw_desc if len(raw_desc) <= 158 else raw_desc[:155].rsplit(" ", 1)[0] + "..."
        url = f"{SITE_URL}/de/{slug}"
        fr_url = f"{SITE_URL}/{slug}"
        img_rel = art.get("image", "")
        img_url = img_rel if img_rel.startswith("http") else f"{SITE_URL}/{img_rel.lstrip('/')}"
        aff_link = art.get("affiliateLink") or "https://top4running.de/?a_box=sc3esau3"

        graph = [
            {
                "@type": "BlogPosting",
                "inLanguage": "de-DE",
                "headline": title,
                "description": desc,
                "image": img_url,
                "datePublished": date,
                "dateModified": date,
                "author": {"@type": "Person", "name": author},
                "publisher": {"@type": "Organization", "name": "RunPassion", "url": SITE_URL},
                "mainEntityOfPage": {"@type": "WebPage", "@id": url},
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "RunPassion DE", "item": f"{SITE_URL}/de"},
                    {"@type": "ListItem", "position": 2, "name": title, "item": url},
                ],
            },
        ]
        if category == "Test" and art.get("notes"):
            vals = [float(v) for v in art["notes"].values() if isinstance(v, (int, float))]
            avg = f"{sum(vals)/len(vals):.1f}" if vals else "8.8"
            prod_node = {
                "@type": "Product",
                "name": title.split(":")[0].replace(" im Test", "").strip(),
                "image": img_url,
                "description": desc,
                "review": {
                    "@type": "Review",
                    "author": {"@type": "Person", "name": author},
                    "reviewRating": {"@type": "Rating", "ratingValue": avg, "bestRating": "10", "worstRating": "1"},
                },
            }
            raw_p = str((art.get("specs") or {}).get("prix", ""))
            m_p = re.search(r"(\d+(?:[.,]\d{1,2})?)", raw_p)
            if m_p:
                prod_node["offers"] = {
                    "@type": "Offer",
                    "price": m_p.group(1).replace(",", "."),
                    "priceCurrency": "EUR",
                    "availability": "https://schema.org/InStock",
                    "url": aff_link,
                }
            graph.append(prod_node)

        ld_json = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False).replace("</", "<\\/")

        specs_html = ""
        if art.get("specs"):
            s = art["specs"]
            items = [
                ("Gewicht", s.get("poids")),
                ("Sprengung", s.get("drop")),
                ("Sohlenhöhe", s.get("stack")),
                ("UVP", s.get("prix")),
            ]
            boxes = "".join(
                f'<div class="spec-box"><div class="spec-label">{lbl}</div><div class="spec-val">{html.escape(str(val))}</div></div>'
                for lbl, val in items if val
            )
            specs_html = f'<div class="specs-grid">{boxes}</div>'

        pc_html = ""
        if art.get("pointsForts") or art.get("pointsFaibles"):
            pros_li = "".join(f"<li>{html.escape(x)}</li>" for x in art.get("pointsForts", []))
            cons_li = "".join(f"<li>{html.escape(x)}</li>" for x in art.get("pointsFaibles", []))
            pc_html = f"""<div class="pros-cons">
                <div class="pc-card pros"><h3>Stärken</h3><ul>{pros_li}</ul></div>
                <div class="pc-card cons"><h3>Schwächen</h3><ul>{cons_li}</ul></div>
            </div>"""

        e_title = html.escape(f"{title} | RunPassion")
        e_desc = html.escape(desc, quote=True)
        e_url = html.escape(url, quote=True)
        e_fr = html.escape(fr_url, quote=True)
        e_img = html.escape(img_url, quote=True)

        page_html = f"""<!DOCTYPE html>
<html lang="de">
<head>
{shared_head_styles}
    <title>{e_title}</title>
    <meta name="description" content="{e_desc}">
    <link rel="canonical" href="{e_url}">
    <link rel="alternate" hreflang="fr" href="{e_fr}">
    <link rel="alternate" hreflang="de" href="{e_url}">
    <link rel="alternate" hreflang="x-default" href="{e_fr}">
    <meta property="og:type" content="article">
    <meta property="og:url" content="{e_url}">
    <meta property="og:title" content="{e_title}">
    <meta property="og:description" content="{e_desc}">
    <meta property="og:image" content="{e_img}">
    <meta name="twitter:card" content="summary_large_image">
    <script type="application/ld+json">{ld_json}</script>
</head>
<body>
    <header>
        <div class="nav-inner">
            <a href="/de" class="logo">RUN<span>PASSION</span></a>
            <nav class="nav-links">
                <a href="/de">← Alle Artikel (DE)</a>
                <a href="{e_fr}" class="lang-pill" title="Lire en français">FR</a>
            </nav>
        </div>
    </header>
    <main class="article-wrap">
        <span class="eyebrow">{html.escape(category)}</span>
        <h1>{html.escape(title)}</h1>
        <div class="meta">
            <span>Von <strong>{html.escape(author)}</strong></span>
            <span>•</span>
            <span>{html.escape(date)}</span>
        </div>
        <img src="{html.escape(img_rel, quote=True)}" alt="{html.escape(title, quote=True)}" class="hero-img">
        {specs_html}
        <article class="article-content">
            {art.get("content", "")}
        </article>
        {pc_html}
        <div class="cta-box">
            <div>
                <div style="color:#fcb900;font-size:0.75rem;font-weight:800;text-transform:uppercase;letter-spacing:0.12em;">Partner-Angebot Top4Running</div>
                <div style="color:#fff;font-size:1rem;font-weight:800;margin-top:4px;">-5 % Extra-Rabatt mit dem Code <span style="color:#fcb900;font-family:monospace;">RUNPASSION</span></div>
            </div>
            <a href="{html.escape(aff_link, quote=True)}" target="_blank" rel="noopener noreferrer" class="btn-yellow">Angebot ansehen →</a>
        </div>
    </main>
    <footer>
        © 2026 RunPassion.fr — <a href="/de">Startseite DE</a> • <a href="{e_fr}">Version française</a>
    </footer>
</body>
</html>"""

        with open(os.path.join(de_pages_dir, f"{slug}.html"), "w", encoding="utf-8") as f:
            f.write(page_html)

    print(f"Generated German home (de/index.html) and {len(de_articles)} German SEO pages in {de_pages_dir}/")


if __name__ == "__main__":
    main()
