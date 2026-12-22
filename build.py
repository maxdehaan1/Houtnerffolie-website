#!/usr/bin/env python3
"""
Bouwt houtnerffolie.nl uit src/pages/ naar de map van het project.

Elke bron in src/pages/ begint met een JSON-blok in een HTML-comment (de
paginagegevens), gevolgd door de inhoud. Alles wat op elke pagina hetzelfde is
(de <head>, de kop, de voet, de structured data, de doorverwijzing naar iWrap)
staat alleen hier. Dezelfde opzet als bij iwrap.nl en kozijnwrap.nl.

    python3 build.py

Wat er gebouwd wordt:
  - elke pagina in src/pages/ (artikelen in src/pages/artikelen/)
  - de kleurenpagina, met de stalen uit stalen.json
  - sitemap.xml en feed.xml (rss) met alle artikelen

Bewerk de gebouwde .html-bestanden in de projectmap niet met de hand: bij de
volgende build worden ze overschreven.
"""

import colorsys
import hashlib
import json
import math
import re
import sys
from datetime import date
from email.utils import format_datetime
from datetime import datetime, timezone
from html import escape
from pathlib import Path

ROOT = Path(__file__).parent
SRC = ROOT / "src" / "pages"
SITE = "https://www.houtnerffolie.nl"

NAV = [
    ("renolit", "/renolit-folie", "Renolit folie"),
    ("mogelijkheden", "/mogelijkheden", "Mogelijkheden"),
    ("specificaties", "/specificaties", "Specificaties"),
    ("kleuren", "/kleuren", "Kleuren"),
    ("artikelen", "/artikelen", "Artikelen"),
]

# iWrap voert het werk uit; deze site verwijst door. Alle links krijgen
# utm-codes, zodat in de statistieken van iwrap.nl te zien is waar bezoekers
# vandaan komen (utm_content zegt via welk onderdeel).
IWRAP = {
    "naam": "iWrap",
    "site": "https://iwrap.nl",
    "offerte": "https://iwrap.nl/contact/",
    "reviews_score": "4,9",
    "reviews_aantal": "84",
    "reviews_url": "https://search.google.com/local/reviews?placeid=ChIJyzBbwf-FxkcRIdeuLPGJt9U",
}


def naar_iwrap(onderdeel, pad=None):
    basis = IWRAP["offerte"] if pad is None else IWRAP["site"] + pad
    return f"{basis}?utm_source=houtnerffolie&utm_medium=referral&utm_content={onderdeel}"


# Pictogrammen als echte bestanden in de root, zodat Google ze kan ophalen:
# favicon.svg (browsers), favicon.ico (48/32/16 px) en apple-touch-icon.png (180 px)
ICONEN = ('<link rel="icon" href="/favicon.ico" sizes="48x48">\n'
          '<link rel="icon" type="image/svg+xml" href="/favicon.svg">\n'
          '<link rel="apple-touch-icon" href="/apple-touch-icon.png">')

MAANDEN = ["januari", "februari", "maart", "april", "mei", "juni", "juli",
           "augustus", "september", "oktober", "november", "december"]

PIJL = '<span class="pijl" aria-hidden="true">&rsaquo;</span>'
PIJL_UIT = ('<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M3.5 2.5h6v6M9.5 2.5 2.5 9.5" '
            'fill="none" stroke="currentColor" stroke-width="1.4"/></svg>')

# De kleuren in de 3D-uitleg op de homepage (volgorde = volgorde in de kiezer)
KIEZER = ["ice-cream-b-46835", "dark-green-6125", "white-9152", "anthracite-grey-7016", "black-grey-7021",
          "steel-blue-5150", "golden-oak", "irish-oak", "walnut-v", "mahogony"]
# Kleurwaarde voor het 3D-kozijn. De hex in stalen.json is het gemiddelde van de
# staalfoto; voor de RAL-kleuren ligt de referentiewaarde dichter bij het echte
# kozijn (de foto's zijn vaak donkerder en verzadigder).
KLEUR_3D = {"white-9152": "#f1ede3", "anthracite-grey-7016": "#383e42", "black-grey-7021": "#2b2e31",
            "dark-green-6125": "#2c3a2e", "steel-blue-5150": "#222c3a", "moss-green-6005": "#1f4236",
            "monumentengruen-9925": "#17261f"}
POPULAIR_VOLGORDE = ["9001", "9010", "7016", "7021", "6009", "5011"]
# Onder deze waarde geldt een kleur als neutraal (wit/grijs/zwart). Relatief aan de
# helderheid: RAL 6009 komt op 0,55 uit en hoort dus bij de groenen.
NEUTRAAL_GRENS = 0.28


# ---------- hulpjes ---------------------------------------------------------------

def datum_nl(iso):
    j, m, d = (int(x) for x in iso.split("-"))
    return f"{d} {MAANDEN[m - 1]} {j}"


INLINE_TAG = r"</?(?:a|strong|em|b|i|span|abbr|code|small|sup|sub)\b[^>]*>"


def tekst_van(html):
    # inline-tags (links, nadruk) zonder spatie weghalen, anders komt er "iWrap ." te staan
    html = re.sub(INLINE_TAG, "", html)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def leestijd(html):
    return max(2, math.ceil(len(tekst_van(html).split()) / 220))


def versie(*paden):
    h = hashlib.sha1()
    for p in paden:
        h.update((ROOT / p).read_bytes())
    return h.hexdigest()[:8]


def srcset(beeld, sizes):
    """Naast een groot beeld (naam.webp) mag een kleine versie staan (naam-800.webp, gemaakt met
    tools/maak_klein.py). De browser kiest dan zelf; zonder kleine versie blijft het bij het grote."""
    klein = beeld.replace(".webp", "-800.webp")
    if not (ROOT / klein.lstrip("/")).exists():
        return ""
    return f' srcset="{klein} 800w, {beeld} 1600w" sizes="{sizes}"'


def url_voor(slug):
    if slug == "index":
        return "/"
    if slug.endswith("/index"):
        return "/" + slug[:-len("/index")]
    return "/" + slug


def lees(pad):
    bron = pad.read_text(encoding="utf-8")
    m = re.match(r"\s*<!--\s*(\{.*?\})\s*-->\s*", bron, re.S)
    if not m:
        raise SystemExit(f"{pad}: geen JSON-blok bovenaan")
    meta = json.loads(m.group(1))
    meta.setdefault("slug", str(pad.relative_to(SRC).with_suffix("")))
    return meta, bron[m.end():]


def ld(obj):
    return ('<script type="application/ld+json">'
            + json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
            + "</script>")


ORGANISATIE = {
    "@id": IWRAP["site"] + "/#bedrijf",  # hetzelfde @id als op iwrap.nl zelf
    "@type": "Organization",
    "name": IWRAP["naam"],
    "url": IWRAP["site"],
    "logo": SITE + "/images/iwrap-logo.svg",
    "knowsAbout": ["Renolit folie", "Houtnerffolie", "Kozijnfolie", "Kunststof kozijnen herstellen"],
}

# De fabrikant van de folie waar deze site over gaat
RENOLIT = {
    "@type": "Organization",
    "@id": "https://www.renolit.com/#organisatie",
    "name": "RENOLIT SE",
    "alternateName": ["Renolit", "RENOLIT"],
    "url": "https://www.renolit.com/",
    "foundingDate": "1946",
    "address": {"@type": "PostalAddress", "addressLocality": "Worms", "addressCountry": "DE"},
    "sameAs": ["https://de.wikipedia.org/wiki/Renolit"],
}
RENOLIT_MERK = {"@type": "Brand", "name": "RENOLIT", "url": "https://www.renolit.com/"}

# Het product van de specificatiepagina
EXOFOL_PR = {
    "@context": "https://schema.org",
    "@type": "Product",
    "@id": SITE + "/specificaties#product",
    "name": "RENOLIT EXOFOL PR",
    "alternateName": ["Renolit Exofol PR", "Renolit houtnerffolie", "Renolit reparatiefolie"],
    "description": ("Zelfklevende houtnerffolie voor kunststof kozijnen, ramen en deuren, in dezelfde kwaliteit als "
                    "RENOLIT EXOFOL PX: heldere acryl toplaag met uv-filters, gekleurde pvc-basisfolie zonder weekmakers "
                    "met SolShield, en een zelfklevende acrylaatlijm."),
    "category": "Kozijnfolie",
    "url": SITE + "/specificaties",
    "image": SITE + "/images/artikelen/wat-elke-laag-doet.webp",
    "brand": RENOLIT_MERK,
    "manufacturer": RENOLIT,
    "material": "PMMA (acryl), pvc zonder weekmakers, acrylaatlijm",
    "additionalProperty": [
        {"@type": "PropertyValue", "name": "Toplaag", "value": "Helder acryl (PMMA) met uv-filters"},
        {"@type": "PropertyValue", "name": "Kleurlaag", "value": "Pvc-basisfolie zonder weekmakers, met SolShield; bij houtdecors met een gedrukte houttekening"},
        {"@type": "PropertyValue", "name": "Lijmlaag", "value": "Primer en zelfklevende acrylaatlijm"},
        {"@type": "PropertyValue", "name": "Uv-bescherming", "value": "De acryllaag houdt het grootste deel van het uv-licht tegen"},
        {"@type": "PropertyValue", "name": "Verwerkingstemperatuur", "value": "18 tot 35 °C"},
        {"@type": "PropertyValue", "name": "Garantie", "value": "Tien jaar Renolit-garantie op de folie bij een gecertificeerde verwerker"},
        {"@type": "PropertyValue", "name": "Weertest", "value": "RAL-GZ 716 en DIN EN 513"},
    ],
}


def kruimel_ld(items):
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": naam, "item": SITE + url}
            for i, (naam, url) in enumerate(items)
        ],
    }


# ---------- stalen ----------------------------------------------------------------

def helderheid(hex_kleur):
    r, g, b = (int(hex_kleur[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def sorteersleutel(staal):
    """Neutralen eerst van licht naar donker, daarna de kleuren op tint."""
    if not staal["hex"]:
        return (9, 0, 0)
    r, g, b = (int(staal["hex"][i:i + 2], 16) for i in (1, 3, 5))
    tint, licht, _ = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    if (max(r, g, b) - min(r, g, b)) / max(max(r, g, b), 1) < NEUTRAAL_GRENS:
        return (0, 0, -licht)
    return (1, round(tint * 24), -licht)


def staal_label(staal):
    ral, code = staal.get("ral"), staal.get("code")
    if ral and code and ral != code:
        return f"RAL {ral} · {code}"
    if ral:
        return f"RAL {ral}"
    return code or ("houtdecor" if staal["soort"] == "decor" else "")


def staal_vlak(staal, groot=False):
    """Het vierkantje zelf. Effen kleuren krijgen de nerf als losse laag erover;
    decors en zelf opgebouwde stalen hebben hun eigen nerf al in de foto."""
    if not staal["bestand"]:
        return '<div class="staal-vlak geen-foto">geen staalfoto beschikbaar</div>'
    nerf = ""
    if staal["soort"] == "kleur" and staal["hex"] and not staal.get("eigen_staal"):
        nerf = " nerf-d" if helderheid(staal["hex"]) > 140 else " nerf-l"
    maat = 260
    return (f'<div class="staal-vlak{nerf}" style="--kleur:{staal["hex"]}">'
            f'<img src="/{staal["bestand"]}" alt="Renolit Exofol {escape(staal["naam"])}" '
            f'width="{maat}" height="{maat}" loading="lazy" decoding="async"></div>')


def staal_item(staal, zoek=True, knop=False):
    label = staal_label(staal)
    attrs = ' class="is-populair"' if staal.get("populair") and zoek else ""
    if zoek:
        woorden = " ".join(filter(None, [staal["naam"], staal.get("code"), staal.get("ral"), label,
                                         "populair veelgekozen" if staal.get("populair") else "",
                                         "decor hout" if staal["soort"] == "decor" else "effen"]))
        attrs += f' data-zoek="{escape(woorden.lower())}"'
    vlak = staal_vlak(staal)
    if knop and staal["bestand"]:
        # Zonder staalfoto is de kleur niet bekend; dan geen 3D (dat gaf een grijs kozijn).
        # Op de kleurenpagina opent een klik op het staal de kleur op een kozijn in 3D
        vlak = (f'<button type="button" class="staal-knop" data-slug="{staal["slug"]}" '
                f'aria-label="Bekijk {escape(staal["naam"].split(" / ")[0])} in 3D op een kozijn">{vlak}'
                f'<span class="staal-3d" aria-hidden="true">3D</span></button>')
    return (f'<li{attrs}>{vlak}<b>{escape(staal["naam"])}</b>'
            f'<span>{escape(label)}</span></li>')


def stalenrij(body, stalen):
    """{{stalen:slug1,slug2}} in een tekst wordt een rij stalen uit stalen.json."""
    per_slug = {s["slug"]: s for s in stalen}
    def vervang(m):
        items = [per_slug[x.strip()] for x in m.group(1).split(",")]
        return '<ul class="stalenrij">' + "".join(staal_item(s, zoek=False) for s in items) + "</ul>"
    return re.sub(r"\{\{stalen:([^}]+)\}\}", vervang, body)


def laad_stalen():
    stalen = json.loads((ROOT / "stalen.json").read_text(encoding="utf-8"))
    kleuren = sorted((s for s in stalen if s["soort"] == "kleur"), key=sorteersleutel)
    decors = sorted((s for s in stalen if s["soort"] == "decor"), key=sorteersleutel)
    populair = sorted((s for s in stalen if s.get("populair")), key=lambda s: POPULAIR_VOLGORDE.index(s["ral"]))
    return stalen, kleuren, decors, populair


# De stalen in de kleurentegel op de homepage
TEGEL_STALEN = ["ice-cream-b-46835", "white-9152", "agate-grey-7038", "anthracite-grey-7016", "black-grey-7021", "dark-green-6125",
                "chartwell-green-49246", "steel-blue-5150", "wine-red-3005", "irish-oak", "golden-oak", "mahogony"]


def alle_kleuren_json(stalen):
    """Alle stalen voor de 3D-weergave op de kleurenpagina."""
    data = [{
        "slug": s["slug"], "naam": s["naam"], "ral": s["ral"], "code": s.get("code"),
        "hex": KLEUR_3D.get(s["slug"], s["hex"] or "#888888"),
        "soort": s["soort"], "bestand": "/" + s["bestand"] if s["bestand"] else None,
    } for s in stalen]
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def kiezer_json(stalen):
    per_slug = {s["slug"]: s for s in stalen}
    data = [{
        "slug": k, "naam": per_slug[k]["naam"], "ral": per_slug[k]["ral"],
        "hex": KLEUR_3D.get(k, per_slug[k]["hex"]),
        "soort": per_slug[k]["soort"], "bestand": "/" + per_slug[k]["bestand"],
    } for k in KIEZER]
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


# ---------- vaste onderdelen --------------------------------------------------------

# Het beeldmerk van de site: de houtnerf vormt een H, in goud (de leidende kleur), met een verloop
# als bladgoud. De staanders en de dwarsbalk van de H zijn glad; eromheen loopt de nerf, in een
# dieper goud, alsof hij erin gegraveerd is.
GOUD_VERLOOP = [("0", "#efdcae"), (".38", "#d2b06c"), (".62", "#a98142"), ("1", "#e3c993")]
NERF_KLEUR = "#7a5724"
NERF_ZIJ = [  # langs de zijkanten: twee nerflijnen per kant (de eerste twee horen bij de H)
    "M11.4 -2 C8.8 15 9.6 27 8.6 38 S9.8 56 11.8 66",
    "M52.6 -2 C55.2 11 54.2 24 55.6 35.5 S54 55 52.4 66",
    "M6 -2 C3.6 14 4.4 26 3.4 37 S4.8 55 6.6 66",
    "M58 -2 C60.6 12 59.4 25 60.8 36 S59.2 55 57.6 66",
]
NERF_VAK = [  # de vakken boven en onder de dwarsbalk: drie geneste lijnen, zoals de vlam in eiken
    "M23 -2 V18.5 Q23 25 29.5 25 H34.5 Q41 25 41 18.5 V-2",
    "M27.8 -2 C28 6 27.6 12 28.6 16 C29.4 19.4 30.8 20.6 32.2 20.6 C33.8 20.6 35.2 19 35.8 15.6 C36.4 12 36 6 36.4 -2",
    "M32 -2 C32.2 4 31.6 9 32 14.4",
    "M23 66 V45.5 Q23 39 29.5 39 H34.5 Q41 39 41 45.5 V66",
    "M27.6 66 C27.8 58 27.4 52 28.4 48 C29.2 44.6 30.6 43.4 32 43.4 C33.6 43.4 35 45 35.6 48.4 C36.2 52 35.8 58 36.2 66",
    "M32.2 66 C32 60 32.6 55 32.2 49.6",
]


# Het woordmerk zoals bij kozijnwrap.nl (Max, 19 november 2026): de naam in twee diktes, "houtnerf"
# normaal in goud en "folie" extra vet in donkerblauw, met ".nl" klein erachter. Echte tekst, dus
# voorleessoftware en zoekmachines lezen de naam gewoon. Ook in de deelafbeeldingen (tools/maak_og.py).
WOORDMERK = ('<span class="woordmerk-naam"><span class="w1">houtnerf</span>'
             '<span class="w2">folie<span class="tld">.nl</span></span></span>')


def beeldmerk(id_, klasse="woordmerk-teken", eenvoudig=False, rond=13, extra=' aria-hidden="true"'):
    """Het beeldmerk als svg. eenvoudig: alleen de H, met dikkere lijnen (pictogrammen tot 48 px).
    id_ moet per pagina uniek zijn (het teken staat in de kop en in de voet)."""
    if eenvoudig:
        lijnen, dikte = NERF_ZIJ[:2] + [NERF_VAK[0], NERF_VAK[3]], 4.4
    else:
        lijnen, dikte = NERF_ZIJ + NERF_VAK, 2.3
    paden = "".join(f'<path d="{d}"/>' for d in lijnen)
    stops = "".join(f'<stop offset="{o}" stop-color="{c}"/>' for o, c in GOUD_VERLOOP)
    k = f' class="{klasse}"' if klasse else ""
    return (f'<svg{k} viewBox="0 0 64 64"{extra}>'
            f'<defs><linearGradient id="{id_}-g" x1="0" y1="0" x2="1" y2="1">{stops}</linearGradient>'
            f'<clipPath id="{id_}"><rect width="64" height="64" rx="{rond}"/></clipPath></defs>'
            f'<rect width="64" height="64" rx="{rond}" fill="url(#{id_}-g)"/>'
            f'<g clip-path="url(#{id_})" fill="none" stroke="{NERF_KLEUR}" stroke-width="{dikte}" '
            f'stroke-linecap="round">{paden}</g></svg>')


def schrijf_beeldmerken():
    """images/logo.svg en favicon.svg komen uit dezelfde tekening als het teken in de kop."""
    los = lambda svg: svg.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"', 1) + "\n"
    (ROOT / "images" / "logo.svg").write_text(
        los(beeldmerk("hn", klasse=None, extra=' role="img" aria-label="Houtnerffolie"')), encoding="utf-8")
    (ROOT / "favicon.svg").write_text(los(beeldmerk("hn", klasse=None, eenvoudig=True, extra="")), encoding="utf-8")


def render_kop(actief):
    huidig = ' aria-current="page"'
    links = "".join(
        f'<a href="{url}"{huidig if sleutel == actief else ""}>{naam}</a>'
        for sleutel, url, naam in NAV)
    return f"""<a class="overslaan" href="#inhoud">Naar de inhoud</a>
<header class="kop">
  <div class="wrap kop-in">
    <a class="woordmerk" href="/" aria-label="houtnerffolie.nl, alles over Renolit folie: naar de homepage">{beeldmerk("hn-kop")}<span class="woordmerk-tekst">{WOORDMERK} <small>Alles over Renolit folie</small></span></a>
    <a class="kop-renolit" href="/renolit-folie" aria-label="Wat is Renolit folie?"><img src="/images/renolit-logo.svg" alt="RENOLIT" width="34" height="34"></a>
    <nav class="nav" id="hoofdmenu" aria-label="Hoofdmenu">{links}<a class="knop knop-iwrap menu-iwrap" href="{naar_iwrap('menupaneel')}">Offerte aanvragen bij iWrap</a></nav>
    <a class="knop knop-klein knop-iwrap kop-iwrap" href="{naar_iwrap('menu')}" aria-label="Offerte bij iWrap"><span class="lang">Offerte bij iWrap</span><span class="kort" aria-hidden="true">Offerte</span></a>
    <button type="button" class="nav-toggle" aria-expanded="false" aria-controls="hoofdmenu"><span class="bars" aria-hidden="true"></span><span class="nav-toggle-woord">Menu</span></button>
  </div>
</header>"""


def render_uitvoering(onderdeel="cta"):
    return f"""<section class="uitvoering" aria-labelledby="uitvoering-kop">
  <div class="wrap">
    <div>
      <img class="uitvoering-logo" src="/images/iwrap-logo.svg" width="150" height="31" alt="iWrap" loading="lazy">
      <p class="kicker">Laten uitvoeren</p>
      <h2 id="uitvoering-kop">Deze folie op <em>jouw kozijnen?</em></h2>
      <p>Deze site legt uit hoe de folie werkt. Het werk zelf doet iWrap, het bedrijf achter deze site en gecertificeerd verwerker van Renolit folie: herstel van kunststof kozijnen, draairamen, schuifpuien en deuren, door heel Nederland. Tien jaar Renolit-garantie op de folie, vijf jaar garantie op de uitvoering.</p>
    </div>
    <div>
      <p>Stuur een paar foto's, dan krijg je een vaste prijs.</p>
      <a class="knop knop-iwrap" href="{naar_iwrap(onderdeel)}">Offerte aanvragen bij iWrap {PIJL_UIT}</a><br>
      <a class="reviews" href="{IWRAP['reviews_url']}" target="_blank" rel="noopener"><span class="sterren" aria-hidden="true">★★★★★</span> <b data-rv="score">{IWRAP['reviews_score']}</b> uit <span data-rv="aantal">{IWRAP['reviews_aantal']}</span> Google-reviews &middot; sinds 2014 duizenden kozijnen hersteld</a>
    </div>
  </div>
</section>"""


def render_familie():
    """De familieregel onderaan alle drie de sites: welke sites er zijn en wat elke site doet. Deze site
    linkt alleen naar iwrap.nl, niet naar kozijnwrap.nl (Max, 19 november 2026: de zustersites sturen
    door naar iWrap, niet naar elkaar)."""
    return f"""    <div class="familie">
      <p class="familie-kop">De sites van iWrap</p>
      <ul class="familie-lijst">
        <li><a class="familie-site" href="{naar_iwrap('familie', '/')}"><span class="fam-merk"><img src="/images/iwrap-logo.svg" width="96" height="20" alt="iWrap" loading="lazy"></span><span class="fam-rol">Kozijnen laten herstellen en een offerte aanvragen</span></a></li>
        <li><span class="familie-site"><span class="fam-merk fam-kw"><span class="f1">kozijn</span><span class="f2">wrap</span><span class="f3">.nl</span></span><span class="fam-rol">Uitzoeken wat je kozijn nodig heeft</span></span></li>
        <li><span class="familie-site is-hier" aria-current="page"><span class="fam-merk fam-hn"><span class="f1">houtnerf</span><span class="f2">folie</span><span class="f3">.nl</span></span><span class="fam-rol">Alles over Renolit folie en de kleuren</span><span class="fam-hier">Je bent hier</span></span></li>
      </ul>
    </div>"""


def render_voet():
    jaar = date.today().year
    return f"""<footer class="voet">
  <div class="wrap voet-in">
    <div>
      <a class="woordmerk" href="/">{beeldmerk("hn-voet")}<span class="woordmerk-tekst">{WOORDMERK}</span></a>
      <p>Alles over Renolit folie en houtnerffolie op kunststof kozijnen: hoe de folie is opgebouwd, welke kleuren er zijn, de specificaties en het onderhoud. Deze site verkoopt niets; wie het werk wil laten doen, verwijzen we door naar iWrap.</p>
    </div>
    <div>
      <h2>Onderwerpen</h2>
      <ul>
        <li><a href="/renolit-folie">Wat is Renolit folie?</a></li>
        <li><a href="/#opbouw">De opbouw van de folie</a></li>
        <li><a href="/mogelijkheden">Mogelijkheden</a></li>
        <li><a href="/specificaties">Specificaties</a></li>
        <li><a href="/kleuren">Alle kleuren</a></li>
        <li><a href="/artikelen">Artikelen</a></li>
        <li><a href="/#vragen">Veelgestelde vragen</a></li>
      </ul>
    </div>
    <div>
      <h2>Uitvoering</h2>
      <ul>
        <li><a href="{naar_iwrap('footer', '/')}">iWrap</a></li>
        <li><a href="{naar_iwrap('footer')}">Offerte aanvragen</a></li>
        <li><a href="https://www.renolit.com/" rel="noopener">RENOLIT</a></li>
        <li><a href="/feed.xml">Rss-feed</a></li>
      </ul>
    </div>
    <div class="voet-renolit">
      <a href="https://www.renolit.com/" rel="noopener"><img src="/images/renolit-logo.svg" alt="RENOLIT" width="56" height="56" loading="lazy"></a>
      <p>Deze site gaat over de kozijnfolie van <a href="https://www.renolit.com/" rel="noopener">RENOLIT</a>, de Duitse fabrikant van de EXOFOL-folies. RENOLIT en EXOFOL zijn merken van RENOLIT SE. Houtnerffolie.nl is een kennisbank van iWrap, gecertificeerd verwerker van Renolit-folie, en geen website van RENOLIT zelf.</p>
    </div>
{render_familie()}
    <p class="voet-klein"><span>&copy; {jaar} houtnerffolie.nl &middot; onderdeel van iWrap</span><span>Geen cookies; bezoek wordt alleen anoniem geteld &middot; <a href="/privacy">privacy</a></span></p>
  </div>
</footer>"""


ANALYTICS = '<script defer src="/_vercel/insights/script.js"></script>'

def render_head(meta, ver, jsonld):
    url = SITE + url_voor(meta["slug"])
    # Een foutpagina heeft geen eigen adres, dus ook geen canonical.
    canonical = "" if meta["slug"] == "404" else f'<link rel="canonical" href="{url}">\n'
    beeld = meta.get("ogImage", "/images/og-image.jpg")
    # De inhoud als versie achter het adres: maakt tools/maak_og.py een nieuwe deelafbeelding, dan
    # halen WhatsApp, LinkedIn en Facebook hem opnieuw op in plaats van hun oude kopie te tonen.
    beeld += "?v=" + versie(beeld.lstrip("/"))
    og_type = meta.get("ogType", "website")
    artikel = ""
    if og_type == "article":
        artikel = (f'\n<meta property="article:published_time" content="{meta["datum"]}">'
                   f'\n<meta property="article:modified_time" content="{meta.get("bijgewerkt", meta["datum"])}">'
                   f'\n<meta property="article:section" content="{escape(meta.get("categorie", ""))}">')
    robots = "noindex" if meta.get("noindex") else "index, follow, max-image-preview:large"
    return f"""<!doctype html>
<html lang="nl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(meta["title"])}</title>
<meta name="description" content="{escape(meta["description"])}">
{canonical}<meta name="robots" content="{robots}">
<meta name="theme-color" content="#ffffff">
<meta property="og:type" content="{og_type}">
<meta property="og:locale" content="nl_NL">
<meta property="og:site_name" content="Houtnerffolie">
<meta property="og:title" content="{escape(meta.get("ogTitle", meta["title"]))}">
<meta property="og:description" content="{escape(meta.get("ogDescription", meta["description"]))}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE}{beeld}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">{artikel}
{ICONEN}
<link rel="alternate" type="application/rss+xml" title="Houtnerffolie: artikelen" href="/feed.xml">
<link rel="preload" href="/fonts/montserrat-latin-83a31c81.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/css/site.css?v={ver}">
<script>document.documentElement.classList.add('js')</script>
{"".join(ld(x) for x in jsonld)}
</head>"""


def pagina(meta, ver, jsonld, inhoud, actief="", scripts="", cta=True):
    delen = [render_head(meta, ver, jsonld), f'<body class="{meta.get("bodyClass", "")}">',
             render_kop(actief), inhoud]
    if cta:
        delen.append(render_uitvoering(meta.get("ctaOnderdeel", "cta")))
    delen.append(render_voet())
    if cta:
        delen.append(f'<script defer src="/js/reviews.js?v={ver}"></script>')
    delen.append(f'<script defer src="/js/menu.js?v={ver}"></script>')
    if scripts:
        delen.append(scripts)
    delen.append(ANALYTICS)
    delen.append("</body>\n</html>\n")
    return "\n".join(delen)


# ---------- artikelen ---------------------------------------------------------------

def artikel_kaart_lijst(a, nr=None):
    nummer = f'<span class="nr">{nr:02d}</span>' if nr is not None else '<span class="nr"></span>'
    return (f'<li><a href="{url_voor(a["slug"])}">{nummer}<h3>{a["kop_tekst"]}</h3>'
            f'<p class="meta"><span>{escape(a["categorie"])}</span><span>{a["leestijd"]} min lezen</span></p></a></li>')


def render_artikelen_home(artikelen):
    uit = next((a for a in artikelen if a.get("uitgelicht")), artikelen[0])
    rest = [a for a in artikelen if a is not uit][:5]
    lijst = "".join(artikel_kaart_lijst(a, i + 1) for i, a in enumerate(rest))
    return f"""<div class="artikelen">
  <article class="uitgelicht">
    <a href="{url_voor(uit["slug"])}">
      <figure><img src="{uit["beeld"]}"{srcset(uit["beeld"], "(max-width: 860px) 92vw, 640px")} alt="{escape(uit["beeldAlt"])}" width="1600" height="1000" loading="lazy" decoding="async"></figure>
      <p class="kicker"><span>{escape(uit["categorie"])}</span><span>{uit["leestijd"]} min lezen</span></p>
      <h3>{uit["kop_tekst"]}</h3>
      <p>{escape(uit["intro"])}</p>
    </a>
  </article>
  <ol class="lijst" aria-label="Meer artikelen">{lijst}</ol>
</div>"""


def render_archief(artikelen):
    items = []
    for a in artikelen:
        items.append(f"""<li><a href="{url_voor(a["slug"])}">
  <figure><img src="{a["beeld"]}"{srcset(a["beeld"], "(max-width: 760px) 92vw, 270px")} alt="" width="1600" height="1000" loading="lazy" decoding="async"></figure>
  <div><h2>{a["kop_tekst"]}</h2><p>{escape(a["intro"])}</p></div>
  <p class="meta"><span>{escape(a["categorie"])}</span><span>{a["leestijd"]} min</span></p>
</a></li>""")
    return '<ol class="archief">' + "".join(items) + "</ol>"


def render_artikel(meta, body, artikelen, ver):
    url = url_voor(meta["slug"])
    bronnen = ""
    if meta.get("bronnen"):
        bronnen = ('<aside class="bronnen"><h2>Bronnen</h2><ol>'
                   + "".join(f"<li>{b}</li>" for b in meta["bronnen"]) + "</ol></aside>")
    per_naam = {a["slug"].split("/")[-1]: a for a in artikelen}
    verder_lijst = [per_naam[naam] for naam in meta.get("verder", [])]   # onbekende naam: fout bij het bouwen
    verder_lijst += [a for a in artikelen if a["slug"] != meta["slug"] and a not in verder_lijst]
    verder = "".join(artikel_kaart_lijst(a) for a in verder_lijst[:3])
    inhoud = f"""<main id="inhoud">
<article>
  <header class="artikel-kop">
    <div class="wrap">
      <nav class="kruimel" aria-label="Kruimelpad"><ol><li><a href="/">Home</a></li><li><a href="/artikelen">Artikelen</a></li><li aria-current="page">{escape(meta["categorie"])}</li></ol></nav>
      <p class="kicker"><span>{escape(meta["categorie"])}</span></p>
      <h1>{meta["kop"]}</h1>
      <p class="standfirst">{escape(meta["intro"])}</p>
      <p class="byline meta"><span>Door <a href="{naar_iwrap('artikel-auteur', '/')}">iWrap</a></span><span><time datetime="{meta["datum"]}">{datum_nl(meta["datum"])}</time></span><span>{meta["leestijd"]} min lezen</span></p>
    </div>
  </header>
  <figure class="artikel-beeld">
    <img src="{meta["beeld"]}"{srcset(meta["beeld"], "(max-width: 1200px) 92vw, 1120px")} alt="{escape(meta["beeldAlt"])}" width="1600" height="1000" fetchpriority="high" decoding="async">
    {f'<figcaption>{meta["bijschrift"]}</figcaption>' if meta.get("bijschrift") else ""}
  </figure>
  <div class="tekst">
{body.strip()}
{bronnen}
  </div>
</article>
<section class="sectie" aria-labelledby="verder-kop">
  <div class="wrap verder">
    <h2 id="verder-kop">Verder lezen</h2>
    <ul class="lijst">{verder}</ul>
  </div>
</section>
</main>"""
    jsonld = [
        {
            "@context": "https://schema.org",
            "@type": "BlogPosting",
            "headline": tekst_van(meta["kop"])[:110],
            "description": meta["description"],
            "image": [SITE + meta["beeld"], SITE + meta["ogImage"]],
            "datePublished": meta["datum"],
            "dateModified": meta.get("bijgewerkt", meta["datum"]),
            "inLanguage": "nl-NL",
            "articleSection": meta["categorie"],
            "wordCount": len(tekst_van(body).split()),
            "mainEntityOfPage": SITE + url,
            "author": {"@type": "Organization", "name": IWRAP["naam"], "url": IWRAP["site"]},
            "publisher": ORGANISATIE,
            "isPartOf": {"@id": SITE + "/#website"},
        },
        kruimel_ld([("Home", "/"), ("Artikelen", "/artikelen"), (tekst_van(meta["kop"]), url)]),
    ]
    meta.setdefault("ctaOnderdeel", "artikel")
    return pagina(meta, ver, jsonld, inhoud, actief="artikelen")


# ---------- vragen (FAQ) ------------------------------------------------------------

def vragen_ld(body):
    paren = re.findall(r'<details class="vraag"[^>]*>\s*<summary>(.*?)</summary>\s*<div class="vraag-antwoord">(.*?)</div>\s*</details>', body, re.S)
    if not paren:
        return None
    return {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {"@type": "Question", "name": tekst_van(v),
             "acceptedAnswer": {"@type": "Answer", "text": tekst_van(a)}}
            for v, a in paren
        ],
    }


# ---------- sitemap en feed ---------------------------------------------------------

def schrijf_sitemap(paginas):
    regels = ['<?xml version="1.0" encoding="UTF-8"?>',
              '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for meta in paginas:
        if meta.get("noindex"):
            continue
        regels.append(f"  <url><loc>{SITE}{url_voor(meta['slug'])}</loc>"
                      f"<lastmod>{meta.get('bijgewerkt') or meta['datum']}</lastmod></url>")
    regels.append("</urlset>")
    (ROOT / "sitemap.xml").write_text("\n".join(regels) + "\n", encoding="utf-8")


def schrijf_llms(paginas, aantal_kleuren):
    """llms.txt: een korte samenvatting van de site voor AI-zoekmachines en assistenten."""
    def regel(m):
        return f"- [{tekst_van(m.get('kop', m['title'])) if m.get('type') == 'artikel' else m['title']}]({SITE}{url_voor(m['slug'])}): {m['description']}"
    volgorde = ["index", "renolit-folie", "specificaties", "kleuren", "mogelijkheden", "artikelen/index"]
    vast = sorted((m for m in paginas if m.get("type") != "artikel" and not m.get("noindex")),
                  key=lambda m: volgorde.index(m["slug"]) if m["slug"] in volgorde else 99)
    art = [m for m in paginas if m.get("type") == "artikel"]
    tekst = f"""# Houtnerffolie.nl

> Nederlandse kennisbank over Renolit folie (RENOLIT EXOFOL) en houtnerffolie voor kunststof kozijnen, ramen en deuren. Gemaakt door iWrap, gecertificeerd verwerker van Renolit-folie. Geen website van RENOLIT zelf.

Belangrijkste feiten:
- Renolit folie is kunststof folie van de Duitse fabrikant RENOLIT SE (Worms, sinds 1946). De folies voor kozijnen heten RENOLIT EXOFOL.
- Houtnerffolie is folie met een voelbare houtnerf, in effen kleuren (zoals crèmewit RAL 9001 en dennengroen RAL 6009) en in houtdecors.
- De folie bestaat uit drie lagen: een heldere toplaag van acryl (PMMA) met uv-filters, een kleurlaag van pvc (zonder weekmakers, met SolShield, bij houtdecors met een gedrukte houttekening) en een lijmlaag (primer en zelfklevende acrylaatlijm).
- Voor herstel van bestaande kozijnen gebruikt iWrap RENOLIT EXOFOL PR, de zelfklevende uitvoering in de kwaliteit van RENOLIT EXOFOL PX. Alleen gecertificeerde verwerkers kunnen deze folie bestellen.
- Levensduur: folie van een oudere generatie ging vijftien tot vijfentwintig jaar mee. De folie van nu is veel sterker en gaat naar verwachting veel langer mee; een precies aantal jaren is nog niet bekend. Het kunststof profiel gaat 50 tot 75 jaar mee. Tien jaar Renolit-garantie op de folie en vijf jaar op de uitvoering, bij een gecertificeerde verwerker; die garantie is iets anders dan de levensduur.
- Aanbrengen gebeurt tussen ongeveer 18 en 35 °C, daarom van maart tot november.
- Op {SITE}/kleuren staan alle {aantal_kleuren} houtnerfkleuren van Renolit, met RAL-codes; de kleuren zijn daar in 3D op een kozijn te bekijken.

## Pagina's
{chr(10).join(regel(m) for m in vast)}

## Artikelen
{chr(10).join(regel(m) for m in art)}

## Uitvoering
- Herstel of een nieuwe kleur laten aanbrengen: https://iwrap.nl
- De fabrikant: https://www.renolit.com
"""
    (ROOT / "llms.txt").write_text(tekst, encoding="utf-8")


def schrijf_feed(artikelen):
    def rfc822(iso):
        j, m, d = (int(x) for x in iso.split("-"))
        return format_datetime(datetime(j, m, d, 8, 0, tzinfo=timezone.utc))
    items = []
    for a in artikelen:
        url = SITE + url_voor(a["slug"])
        items.append(f"""  <item>
    <title>{escape(tekst_van(a["kop"]))}</title>
    <link>{url}</link>
    <guid isPermaLink="true">{url}</guid>
    <pubDate>{rfc822(a["datum"])}</pubDate>
    <category>{escape(a["categorie"])}</category>
    <description>{escape(a["intro"])}</description>
  </item>""")
    feed = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
<channel>
  <title>Houtnerffolie: artikelen</title>
  <link>{SITE}/artikelen</link>
  <atom:link href="{SITE}/feed.xml" rel="self" type="application/rss+xml"/>
  <description>Artikelen over Renolit houtnerffolie op kunststof kozijnen: opbouw, kleuren, decors en onderhoud.</description>
  <language>nl-nl</language>
{chr(10).join(items)}
</channel>
</rss>
"""
    (ROOT / "feed.xml").write_text(feed, encoding="utf-8")


# ---------- bouwen ------------------------------------------------------------------

def controleer_bundel():
    """De site laadt js/folie3d.min.js. Is js/folie3d.js daarna gewijzigd, dan eerst opnieuw bundelen."""
    bron = hashlib.sha1((ROOT / "js/folie3d.js").read_bytes()).hexdigest()
    if bron not in (ROOT / "js/folie3d.min.js").read_text(encoding="utf-8")[:200]:
        sys.exit("js/folie3d.js is gewijzigd: draai eerst  sh tools/bundel3d.sh")


def bouw():
    controleer_bundel()
    schrijf_beeldmerken()
    ver = versie("css/site.css", "js/folie3d.min.js", "js/site.js", "js/menu.js", "js/reviews.js")
    stalen, kleuren, decors, populair = laad_stalen()
    per_slug = {s["slug"]: s for s in stalen}

    bronnen = sorted(SRC.rglob("*.html"))
    paginas = [(lees(p)) for p in bronnen]

    # Artikelen eerst verzamelen: de homepage en het overzicht tonen ze.
    artikelen = []
    paginas = [(meta, stalenrij(body, stalen)) for meta, body in paginas]
    for meta, body in paginas:
        if meta.get("type") == "artikel":
            meta["leestijd"] = leestijd(body)
            meta["kop_tekst"] = meta["kop"]
            artikelen.append(meta)
    artikelen.sort(key=lambda a: (a.get("volgorde", 99), a["slug"]))

    gebouwd = []
    for meta, body in paginas:
        soort = meta.get("type", "pagina")
        slug = meta["slug"]
        if soort == "artikel":
            html = render_artikel(meta, body, artikelen, ver)
        else:
            vervang = {
                "{{artikelen}}": render_artikelen_home(artikelen) if artikelen else "",
                "{{archief}}": render_archief(artikelen),
                "{{kleurstrook}}": '<ul class="kleurstrook">' + "".join(staal_item(s, zoek=False) for s in populair) + "</ul>",
                "{{folie-kleuren}}": kiezer_json(stalen),
                "{{stalen-populair}}": "".join(staal_item(s, zoek=False, knop=True) for s in populair),
                "{{stalen-kleuren}}": "".join(staal_item(s, knop=True) for s in kleuren),
                "{{stalen-decors}}": "".join(staal_item(s, knop=True) for s in decors),
                "{{folie-kleuren-alle}}": alle_kleuren_json(stalen),
                "{{tegel-stalen}}": "".join(staal_vlak(per_slug[k]) for k in TEGEL_STALEN),
                "{{aantal-totaal}}": str(len(stalen)),
                "{{aantal-kleuren}}": str(len(kleuren)),
                "{{aantal-decors}}": str(len(decors)),
                "{{aantal-zonder}}": str(sum(1 for s in stalen if not s["bestand"])),
                "{{aantal-artikelen}}": str(len(artikelen)),
                "{{offerte}}": naar_iwrap("tekst"),
                "{{offerte-intro}}": naar_iwrap("intro"),
                "{{offerte-kleur}}": naar_iwrap("kleur"),
                "{{iwrap-werkwijze}}": naar_iwrap("uitleg", "/werkwijze/"),
            }
            for k, v in vervang.items():
                body = body.replace(k, v)
            jsonld = []
            scripts = ""
            actief = meta.get("actief", "")
            if slug == "index":
                jsonld.append({"@context": "https://schema.org", "@type": "WebSite", "@id": SITE + "/#website",
                               "name": "Houtnerffolie", "alternateName": "Houtnerffolie.nl, alles over Renolit folie",
                               "url": SITE + "/", "inLanguage": "nl-NL",
                               "description": meta["description"], "publisher": ORGANISATIE,
                               "about": [{"@type": "Thing", "name": "Renolit folie"},
                                         {"@type": "Thing", "name": "Houtnerffolie"}, RENOLIT]})
                scripts = f'<script type="module" src="/js/folie3d.min.js?v={ver}" fetchpriority="low"></script>'
            if slug == "specificaties":
                jsonld.append(EXOFOL_PR)
            if slug == "renolit-folie":
                jsonld.append({"@context": "https://schema.org", "@type": "Article", "@id": SITE + "/renolit-folie#artikel",
                               "headline": tekst_van(meta.get("kop", meta["title"])), "description": meta["description"],
                               "inLanguage": "nl-NL", "url": SITE + "/renolit-folie",
                               "image": SITE + meta.get("ogImage", "/images/og/home.jpg"),
                               "author": ORGANISATIE, "publisher": ORGANISATIE,
                               "datePublished": meta["datum"], "dateModified": meta.get("bijgewerkt", meta["datum"]),
                               "about": [RENOLIT, {"@id": SITE + "/specificaties#product"}, {"@type": "Thing", "name": "Houtnerffolie"}]})
            faq = vragen_ld(body)
            if faq:
                jsonld.append(faq)
            if meta.get("kruimel"):
                jsonld.append(kruimel_ld([("Home", "/")] + [tuple(x) for x in meta["kruimel"]]))
            if meta.get("siteScript"):
                scripts += f'\n<script defer src="/js/site.js?v={ver}"></script>'
            html = pagina(meta, ver, jsonld, f'<main id="inhoud">\n{body.strip()}\n</main>',
                          actief=actief, scripts=scripts, cta=meta.get("cta", True))
        doel = ROOT / (slug + ".html")
        doel.parent.mkdir(parents=True, exist_ok=True)
        doel.write_text(html, encoding="utf-8")
        gebouwd.append(meta)

    schrijf_sitemap(sorted(gebouwd, key=lambda m: (m["slug"] != "index", m["slug"])))
    schrijf_llms(gebouwd, len(stalen))
    schrijf_feed(artikelen)
    print(f"{len(gebouwd)} pagina's gebouwd, waarvan {len(artikelen)} artikelen; "
          f"kleurenpagina met {len(kleuren)} kleuren en {len(decors)} decors")


if __name__ == "__main__":
    bouw()
