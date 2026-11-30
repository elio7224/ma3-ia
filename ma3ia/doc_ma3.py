"""Consultation du manuel officiel grandMA3 (pages des mots-clés) pour l'outil doc_grandma3.

Les pages sont téléchargées à la demande depuis help.malighting.com, converties en texte,
puis gardées en cache dans le dossier de config (doc_ma3/) (le manuel n'est pas fourni avec le code).
"""
import html
import json
import os
import re
import urllib.request
from html.parser import HTMLParser

from i18n import tr

VERSION_MANUEL = "2.5"
BASE = f"https://help.malighting.com/grandMA3/{VERSION_MANUEL}/HTML/"
SITE = f"https://help.malighting.com/grandMA3/{VERSION_MANUEL}/"
INDEX_RECHERCHE = "_webHelpScripts/Search/chsearch_metadata_docs.js"   # titre + début de texte des ~1500 pages du manuel
PAGE_INDEX = "csk_general_keywords.html"
TAILLE_MAX = 12000

# Pages générales utiles en plus des mots-clés.
PAGES_SPECIALES = {
    "syntaxe": "csk_syntax_rules", "options": "option_keywords",
    "parent": "csk_parent_child", "next": "csk_next_previous_concept",
}
# Mots-clés dont le nom de page ne se devine pas.
ALIAS = {"go+": "goplus", "go": "goplus", "go-": "gominus", "+": "plus", "-": "minus", "*": "asterisk",
         ".": "dot", "/": "slash", "$": "dollarsign", ";": "semicolon", "%": "percent", "=": "equal"}


def dossier_cache() -> str:
    from reglages import dossier_config
    d = os.path.join(dossier_config(), "doc_ma3")
    os.makedirs(d, exist_ok=True)
    return d


def _telecharger(page: str) -> str:
    req = urllib.request.Request(BASE + page + ".html", headers={"User-Agent": "MA3-IA"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read().decode("utf-8", "replace")


def _telecharger_site(chemin: str) -> str:
    req = urllib.request.Request(SITE + chemin, headers={"User-Agent": "MA3-IA"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8-sig", "replace")


def _pages_manuel() -> dict:
    """{nom_de_page: (titre, début du texte)} pour tout le manuel (téléchargé une fois, puis en cache)."""
    chemin = os.path.join(dossier_cache(), "_pages_manuel.json")
    if os.path.exists(chemin):
        with open(chemin, encoding="utf-8") as f:
            return json.load(f)
    brut = _telecharger_site(INDEX_RECHERCHE)
    infos = json.loads(brut[brut.index("docInfo=") + len("docInfo="):].strip().rstrip(";"))
    pages = {}
    for v in infos.values():
        u = v.get("u", "")
        if u.startswith("HTML/") and u.endswith(".html"):
            texte = re.sub(r"^grandMA3 User Manual ».*?Version [\d.]+\s*", "", v.get("s", ""))
            pages[u[len("HTML/"):-len(".html")]] = (v.get("t", ""), texte)
    with open(chemin, "w", encoding="utf-8") as f:
        json.dump(pages, f, ensure_ascii=False)
    return pages


class _VersTexte(HTMLParser):
    BLOCS = {"p", "div", "br", "tr", "h1", "h2", "h3", "h4", "li", "pre", "table"}

    def __init__(self):
        super().__init__()
        self.morceaux, self.ignore = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.ignore += 1
        if tag in self.BLOCS:
            self.morceaux.append("\n")
        if tag in ("h1", "h2", "h3", "h4"):
            self.morceaux.append("#" * int(tag[1]) + " ")
        elif tag == "li":
            self.morceaux.append("- ")
        elif tag in ("td", "th"):
            self.morceaux.append(" | ")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.ignore -= 1
        if tag in self.BLOCS:
            self.morceaux.append("\n")

    def handle_data(self, data):
        if not self.ignore:
            self.morceaux.append(data)


def html_vers_texte(page_html: str) -> str:
    """Garde seulement le contenu de l'article du manuel, en texte façon Markdown."""
    debut = page_html.find('<div id="offline-content">')
    if debut < 0:
        debut = max(page_html.find("<article"), 0)
    fin = page_html.find("</article>", debut)
    titre = re.search(r"<title>(.*?)</title>", page_html, re.S)
    p = _VersTexte()
    p.feed(page_html[debut:fin if fin > 0 else None])
    txt = html.unescape("".join(p.morceaux)).replace("\xa0", " ")
    txt = re.sub(r"[ \t]+", " ", txt)
    txt = re.sub(r" *\n *", "\n", txt)
    txt = re.sub(r"\n{3,}", "\n\n", txt).strip()
    entete = html.unescape(titre.group(1)).strip() if titre else ""
    return f"# {entete}\n\n{txt}\n"


def _page(nom: str) -> str:
    """Texte d'une page (cache, sinon téléchargement puis mise en cache)."""
    chemin = os.path.join(dossier_cache(), nom + ".md")
    if os.path.exists(chemin):
        with open(chemin, encoding="utf-8") as f:
            return f.read()
    texte = html_vers_texte(_telecharger(nom))
    with open(chemin, "w", encoding="utf-8") as f:
        f.write(texte)
    return texte


def _mots_cles() -> list:
    """Noms des pages mots-clés (ex 'keyword_store'), lus dans la page d'index du manuel."""
    chemin = os.path.join(dossier_cache(), "_liste_mots_cles.txt")
    if os.path.exists(chemin):
        with open(chemin, encoding="utf-8") as f:
            return f.read().split()
    noms = sorted(set(re.findall(r'href="(keyword_[a-z0-9_]+)\.html"', _telecharger(PAGE_INDEX[:-5]))))
    with open(chemin, "w", encoding="utf-8") as f:
        f.write("\n".join(noms))
    return noms


def _simplifier(txt: str) -> str:
    return re.sub(r"[^a-z0-9]", "", txt.lower())


def trouver_page(mot_cle: str, noms: list):
    """Nom de page correspondant à un mot-clé, ou (None, suggestions)."""
    brut = mot_cle.strip().lower()
    if brut in PAGES_SPECIALES:
        return PAGES_SPECIALES[brut], []
    if brut in ALIAS:
        return "keyword_" + ALIAS[brut], []
    cible = _simplifier(brut)
    for n in noms:
        if _simplifier(n[len("keyword_"):]) == cible:
            return n, []
    proches = [n[len("keyword_"):] for n in noms if cible and cible in _simplifier(n)]
    return None, proches[:15]


def _nettoyer(texte: str) -> str:
    """Retire le bruit de mise en page du manuel (cellules vides, fil d'Ariane, boutons)."""
    garde = []
    for ligne in texte.split("\n"):
        l = ligne.strip()
        if l in ("|", "Paste to Command Line", "####") or l.startswith("grandMA3 User Manual »") or l.startswith("Version "):
            continue
        garde.append(ligne.replace("User name[Fixture]>", "> ").replace(">  ", "> "))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(garde)).strip()


def chercher_doc(requete: str = "") -> str:
    """Cherche dans les titres et les débuts de page de TOUT le manuel (concepts, fenêtres, recettes, plugins…)."""
    mots = [m for m in re.findall(r"[a-z0-9+\-]{2,}", (requete or "").lower())]
    if not mots:
        return tr("Indique ce que tu cherches (ex : « recipe cue », « import sequence », « phaser »).", "Say what you are looking for (e.g. \"recipe cue\", \"import sequence\", \"phaser\").")
    try:
        pages = _pages_manuel()
    except (OSError, ValueError) as e:
        return tr(f"Erreur : manuel grandMA3 inaccessible (pas d'internet ?) : {e}", f"Error: grandMA3 manual unreachable (no Internet?): {e}")
    notes = []
    for nom, (titre, texte) in pages.items():
        t, x = titre.lower(), texte.lower()
        note = sum(5 * (m in t) + (m in x) + 3 * (m in nom.lower()) for m in mots)
        if note and all(m in t or m in x or m in nom.lower() for m in mots):
            notes.append((note, nom, titre, texte))
    if not notes:
        return tr(f"Aucune page du manuel pour « {requete} ». Essaie un mot plus simple ou en anglais.", f"No manual page for \"{requete}\". Try a simpler word, in English.")
    notes.sort(key=lambda n: (-n[0], n[1]))
    lignes = [f"- {nom} — {titre} : {' '.join(texte.split())[:160]}…" for _n, nom, titre, texte in notes[:8]]
    return (tr("Pages du manuel (lis-en une avec doc_grandma3(mot_cle=\"<nom de page>\")) :\n", "Manual pages (read one with doc_grandma3(mot_cle=\"<page name>\")):\n")
            + "\n".join(lignes))


def doc_grandma3(mot_cle: str = "", partie: int = 1) -> str:
    if not mot_cle or not mot_cle.strip():
        return tr("Indique un mot-clé grandMA3 (ex : Store, Assign, Go+, MAtricks), 'syntaxe' / 'options', ou un nom de page (voir chercher_doc).", "Give a grandMA3 keyword (e.g. Store, Assign, Go+, MAtricks), 'syntaxe' / 'options', or a page name (see chercher_doc).")
    try:
        page, proches = trouver_page(mot_cle, _mots_cles())
        if page is None:                     # pas un mot-clé : nom de page du manuel (ex. « recipes »), sinon suggestions
            brut = mot_cle.strip().lower().removesuffix(".html").removeprefix("html/")
            if brut in _pages_manuel():
                page = brut
        if page is None:
            aide = tr(" Mots-clés proches : ", " Close keywords: ") + ", ".join(proches) + "." if proches else ""
            return tr(f"Aucune page du manuel pour '{mot_cle}'. Essaie chercher_doc.", f"No manual page for '{mot_cle}'. Try chercher_doc.") + aide
        texte = _nettoyer(_page(page))
    except (OSError, ValueError) as e:
        return tr(f"Erreur : manuel grandMA3 inaccessible (pas d'internet ?) : {e}", f"Error: grandMA3 manual unreachable (no Internet?): {e}")
    total = max(1, -(-len(texte) // TAILLE_MAX))
    partie = min(max(int(partie or 1), 1), total)
    texte = texte[(partie - 1) * TAILLE_MAX: partie * TAILLE_MAX]
    suite = tr(f"\n... [partie {partie}/{total} : lis la suite avec partie={partie + 1}]", f"\n... [part {partie}/{total}: read the rest with partie={partie + 1}]") if partie < total else ""
    return tr("(Manuel officiel grandMA3 ", "(Official grandMA3 manual ") + f"{VERSION_MANUEL}, {page})\n{texte}{suite}"
