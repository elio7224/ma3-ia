import os
import re
import json
import ast
import time
import shutil
import operator
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape, unescape
from itertools import product
from ma3 import MA3
import ma3 as osc
from i18n import tr
import exports_fichiers
from reglages import BIBLIOTHEQUE_DEFAUT, dossiers_temp as _dossiers_temp

ma3 = MA3()

# Dossiers Temp où la console exporte les objets (gma3_library par défaut de la plateforme ; remplacés par les réglages).
DOSSIERS_TEMP_MA3 = _dossiers_temp(BIBLIOTHEQUE_DEFAUT)


def appliquer_reglages(hote: str, port: int, bibliotheque: str) -> None:
    """Reconfigure le client OSC et les dossiers de la bibliothèque (appelé par l'app depuis les réglages)."""
    global ma3
    from reglages import dossiers_temp
    ma3 = MA3(hote, int(port))
    DOSSIERS_TEMP_MA3[:] = dossiers_temp(bibliotheque)

# ======================================================================
#  INDEX VIA PLUGIN LUA  +  EXPORT XML À LA DEMANDE
# ======================================================================

PLUGIN_NOM = "AI_Index"      
DELAI_MAX_PLUGIN = 15        
DELAI_MAX_EXPORT = 10        

MOTS_CLES_MA3 = {
    "groups": "Group", 
    "layouts": "Layout", 
    "macros": "Macro", 
    "sequences": "Sequence",
    "presets": "Preset", 
    "shapes": "Shape", 
    "matricks": "MAtricks",
    "appearances": "Appearance"  # 📌 Mappé pour autoriser l'export des apparences
}

INDEX_OBJETS = {}
VERSION_PLUGIN_CONSOLE = None   # version du plugin qui a produit l'index (1 = ancien, sans le champ)
AUTRES_POOLS = []            


def _nom_section(dossier: str) -> str:
    return os.path.basename(os.path.dirname(dossier)).lower()


def _dossier_section(section: str):
    for d in DOSSIERS_TEMP_MA3:
        if _nom_section(d) == section:
            return d
    return None


def _fichier_index() -> str:
    bibliotheque = os.path.dirname(os.path.dirname(os.path.dirname(DOSSIERS_TEMP_MA3[0])))
    return os.path.join(bibliotheque, "ai_index.json")


def _section_pour_pool(nom_pool: str):
    n = nom_pool.lower().replace(" ", "")
    for cle, section in (
        ("preset", "presets"), 
        ("matrick", "matricks"), 
        ("macro", "macros"),
        ("group", "groups"), 
        ("sequence", "sequences"), 
        ("layout", "layouts"),
        ("shape", "shapes"),
        ("appearance", "appearances")  # 📌 Reconnaissance du pool d'apparences
    ):
        if cle in n:
            return section
    return None


def _lancer_plugin_index():
    fichier = _fichier_index()
    try:
        if os.path.exists(fichier):
            os.remove(fichier)
    except OSError as e:
        return tr(f"Impossible de supprimer l'ancien index ({e}).", f"Cannot delete the old index ({e}).")

    chemin_lua = fichier.replace("\\", "/")
    ma3.send(f'Plugin "{PLUGIN_NOM}" "{chemin_lua}"')

    debut = time.time()
    while time.time() - debut < DELAI_MAX_PLUGIN:
        if os.path.exists(fichier):
            try:
                with open(fichier, "r", encoding="utf-8-sig", errors="replace") as f:
                    json.load(f)
                return None
            except (ValueError, OSError):
                pass            
        time.sleep(0.25)
    return tr(f"Le plugin '{PLUGIN_NOM}' n'a pas produit {fichier} en {DELAI_MAX_PLUGIN} s. OSC ne confirme rien : vérifie que la console est allumée "
              "avec le show ouvert, que le plugin AI_Index est importé, et l'adresse / le port OSC dans ⚙ Réglages.",
              f"The '{PLUGIN_NOM}' plugin did not produce {fichier} within {DELAI_MAX_PLUGIN} s. OSC confirms nothing: check that the console is on "
              "with the show open, that the AI_Index plugin is imported, and the OSC address / port in ⚙ Settings.")


def preparer_et_exporter_show() -> str:
    for dossier in DOSSIERS_TEMP_MA3:
        if os.path.exists(dossier):
            for element in os.listdir(dossier):
                chemin = os.path.join(dossier, element)
                try:
                    if os.path.isfile(chemin) or os.path.islink(chemin):
                        os.unlink(chemin)
                    elif os.path.isdir(chemin):
                        shutil.rmtree(chemin)
                except Exception as e:
                    print(f"Impossible de supprimer {chemin}: {e}")
        else:
            try:
                os.makedirs(dossier, exist_ok=True)
            except Exception:
                pass

    print(f"🔌 Lancement du plugin '{PLUGIN_NOM}' dans la console...")
    erreur = _lancer_plugin_index()
    if erreur:
        print("⚠️ " + erreur)
        return erreur
    return tr("Index régénéré par le plugin, cache Temp vidé.", "Index rebuilt by the plugin, Temp cache cleared.")


INDEX_TEXTE = ""   # dernier texte d'index produit par rescan() (app.py le remet dans le prompt)


def rescan() -> str:
    """Relit le show dans la console : régénère l'index (plugin) et vide le cache Temp, comme le bouton Rescan."""
    global INDEX_TEXTE
    msg = preparer_et_exporter_show()
    INDEX_TEXTE = charger_contexte_temp()
    nb = sum(len(o) for o in INDEX_OBJETS.values())
    if not nb:
        return tr(f"Erreur : rescan sans résultat. {msg}", f"Error: rescan returned nothing. {msg}")
    return tr(f"{msg} Index à jour : {nb} objets. Les objets créés ou modifiés sont maintenant lisibles avec lire_xml_temp.",
              f"{msg} Index up to date: {nb} objects. Created or modified objects can now be read with lire_xml_temp.")


FICHIER_EXPLORATEUR = "ai_explorer.json"
VERSION_PLUGIN_EXPLORATEUR = 3      # le mode « explorer » du plugin date de la version 3
TAILLE_MAX_EXPLORATEUR = 15000
_CHEMIN_EXPLORATEUR = re.compile(r"^[\w .\-]+(/[\w .\-]+)*$")


def _texte_explorateur(d: dict) -> str:
    if "erreur" in d:
        return tr(f"Erreur : {d['erreur']} (chemin : pool puis numéros, ex. Groups/1).", f"Error: {d['erreur']} (path: pool then numbers, e.g. Groups/1).")
    lignes = [tr(f"Objet {d['chemin']} (adresse console : {d['adresse']})", f"Object {d['chemin']} (console address: {d['adresse']})")]

    def noeud(n, niveau):
        pre = "  " * niveau
        enfants = tr(f", {n['nb_enfants']} enfant(s)", f", {n['nb_enfants']} child(ren)") if n["nb_enfants"] else ""
        lignes.append(f"{pre}- {n['nom']} [n°{n['no'] if n['no'] is not None else '?'}] {n['classe']}{enfants}")
        if niveau <= 1:     # propriétés détaillées seulement pour l'objet et ses enfants directs (sinon trop long)
            props = ", ".join(f"{k}={v}" for k, v in n["proprietes"].items() if v not in ("", "nil"))
            if props:
                lignes.append(f"{pre}    {tr('propriétés', 'properties')} : {props}")
        for e in n["enfants"]:
            noeud(e, niveau + 1)
    noeud(d["arbre"], 0)
    for cle, titre in (("references", tr("Référencé par / référence", "References")), ("dependances", tr("Dépend de", "Depends on"))):
        if d.get(cle):
            lignes.append(f"{titre} : " + " ; ".join(d[cle]))
    if d.get("tronque"):
        lignes.append(tr("(arbre tronqué : réduis la profondeur ou vise un sous-objet)", "(tree truncated: lower the depth or target a sub-object)"))
    texte = "\n".join(lignes)
    return texte[:TAILLE_MAX_EXPLORATEUR] + (tr("\n… [coupé]", "\n… [cut]") if len(texte) > TAILLE_MAX_EXPLORATEUR else "")


def _demander_au_plugin(argument: str, nom_fichier: str, version_requise: int, ce_qui_manque: str):
    """Envoie `Plugin "AI_Index" "<argument>|<fichier>"` et attend le JSON écrit par la console.
    Renvoie (dict, None) ou (None, message d'erreur). Lecture seule : part même en mode validation."""
    if VERSION_PLUGIN_CONSOLE is not None and VERSION_PLUGIN_CONSOLE < version_requise:
        return None, tr(f"Erreur : le plugin AI_Index de la console est trop ancien (version {VERSION_PLUGIN_CONSOLE}, il faut la {version_requise}). "
                        "L'utilisateur doit le mettre à jour dans ⚙ Réglages.",
                        f"Error: the console's AI_Index plugin is too old (version {VERSION_PLUGIN_CONSOLE}, version {version_requise} needed). "
                        "The user must update it in ⚙ Settings.")
    sortie = os.path.join(os.path.dirname(_fichier_index()), nom_fichier)
    try:
        if os.path.exists(sortie):
            os.remove(sortie)
    except OSError as e:
        return None, tr(f"Erreur : ancien fichier non supprimé ({e}).", f"Error: old file not deleted ({e}).")
    with osc.sans_capture():
        ma3.send(f'Plugin "{PLUGIN_NOM}" "{argument}|{sortie.replace(os.sep, "/")}"')
    debut = time.time()
    while time.time() - debut < DELAI_MAX_PLUGIN:
        if os.path.exists(sortie):
            try:
                with open(sortie, encoding="utf-8-sig", errors="replace") as f:
                    return json.load(f), None
            except (ValueError, OSError):
                pass            # fichier en cours d'écriture : on réessaie
        time.sleep(0.25)
    return None, tr(f"Erreur : pas de réponse du plugin en {DELAI_MAX_PLUGIN} s. Vérifie que la console est allumée, que le plugin AI_Index est "
                    f"installé en version {version_requise} (⚙ Réglages) et que {ce_qui_manque}.",
                    f"Error: no answer from the plugin within {DELAI_MAX_PLUGIN} s. Check that the console is on, that the AI_Index plugin is "
                    f"installed in version {version_requise} (⚙ Settings) and that {ce_qui_manque}.")


def explorer_objet(chemin: str = "", profondeur: int = 2) -> str:
    """Demande au plugin AI_Index (version 3+) de décrire un objet du show : propriétés, enfants, références. Lecture seule."""
    chemin = (chemin or "").strip().strip("/")
    if not _CHEMIN_EXPLORATEUR.match(chemin):
        return tr("Erreur : chemin invalide. Format : nom du pool puis numéros, ex. Groups/1, Sequences/116, PresetPools/4/12.",
                  "Error: invalid path. Format: pool name then numbers, e.g. Groups/1, Sequences/116, PresetPools/4/12.")
    try:
        prof = min(max(int(profondeur if profondeur is not None else 2), 0), 4)
    except (TypeError, ValueError):
        prof = 2
    d, erreur = _demander_au_plugin(f"explorer|{chemin}|{prof}", FICHIER_EXPLORATEUR, VERSION_PLUGIN_EXPLORATEUR, tr("le chemin existe", "the path exists"))
    return erreur or _texte_explorateur(d)


VERSION_PLUGIN_EXECUTEUR = 4        # le mode « executeur » du plugin date de la version 4
FICHIER_EXECUTEUR = "ai_executeur.json"


def etat_executeur(numero: int = 0) -> str:
    """État d'un exécuteur de la page sélectionnée (GetExecutor) + dernière cue activée de la séquence sélectionnée
    (GetCurrentCue). Lecture seule, par le plugin AI_Index 4+ : c'est un retour réel de la console (pas de l'OSC)."""
    try:
        n = int(numero)
        if n < 1 or n > 9999:
            raise ValueError
    except (TypeError, ValueError):
        return tr("Erreur : numero d'exécuteur invalide (entier de 1 à 9999, ex. 201).", "Error: invalid executor number (integer 1 to 9999, e.g. 201).")
    d, erreur = _demander_au_plugin(f"executeur|{n}", FICHIER_EXECUTEUR, VERSION_PLUGIN_EXECUTEUR, tr("l'exécuteur est assigné", "the executor is assigned"))
    if erreur:
        return erreur
    if "erreur" in d:
        return tr(f"Erreur : {d['erreur']}.", f"Error: {d['erreur']}.")
    texte = _texte_explorateur(d)
    return texte + "\n\n" + _etat_sequence_de(d.get("arbre", {}).get("proprietes", {}).get("OBJECT", ""))


_OBJET_SEQUENCE = re.compile(r"^Sequence\s+'(.+)'$")


def _etat_sequence_de(objet: str) -> str:
    """Lit la séquence assignée à l'exécuteur (propriété OBJECT, ex. « Sequence 'Group 1' ») et dit si elle tourne.
    Observé sur la console (2.5) : CUENO / CUENAME sont présents quand la séquence tourne et disparaissent après un Off ;
    TRIGGER dit ce qui l'a lancée. CURRENTCUE reste présent à l'arrêt : ce n'est pas un indicateur d'état."""
    m = _OBJET_SEQUENCE.match(str(objet or "").strip())
    if not m:
        return tr(f"Pas de séquence assignée (OBJECT = « {objet or 'vide'} ») : état de lecture non applicable.",
                  f"No sequence assigned (OBJECT = \"{objet or 'empty'}\"): playback state not applicable.")
    nom = m.group(1)
    if not INDEX_OBJETS:
        charger_contexte_temp()
    candidats = [n for n, nm in INDEX_OBJETS.get("sequences", {}).items() if nm.lower() == nom.lower()]
    if len(candidats) != 1:
        return tr(f"Séquence « {nom} » : " + ("introuvable dans l'index (rescan ?)" if not candidats else f"plusieurs séquences portent ce nom ({', '.join(candidats)}) : "
                  "lis-les avec explorer_objet(Sequences/<n°>)"), f"Sequence \"{nom}\": " + ("not found in the index (rescan?)" if not candidats else
                  f"several sequences share this name ({', '.join(candidats)}): read them with explorer_objet(Sequences/<no>)"))
    no = candidats[0]
    d, erreur = _demander_au_plugin(f"explorer|Sequences/{no}|0", FICHIER_EXPLORATEUR, VERSION_PLUGIN_EXPLORATEUR, tr("la séquence existe", "the sequence exists"))
    if erreur:
        return erreur
    props = (d.get("arbre") or {}).get("proprietes", {})
    entete = tr(f"Séquence « {nom} » (n°{no}) : ", f"Sequence \"{nom}\" (no. {no}): ")
    if props.get("CUENO"):
        lancee = f", {tr('lancée par', 'started by')} {props['TRIGGER']}" if props.get("TRIGGER") else ""
        return entete + tr(f"EN COURS (cue {props['CUENO']} {props.get('CUENAME', '')}{lancee})", f"RUNNING (cue {props['CUENO']} {props.get('CUENAME', '')}{lancee})")
    return entete + tr("ARRÊTÉE (pas de CUENO). Déduit de l'observation : CUENO n'existe que pendant l'exécution.",
                       "STOPPED (no CUENO). Inferred from observation: CUENO only exists while running.")


def _cle_tri(numero: str):
    try:
        return tuple(int(x) for x in numero.split("."))
    except ValueError:
        return (10 ** 9, numero)


def charger_contexte_temp() -> str:
    global INDEX_OBJETS, AUTRES_POOLS, VERSION_PLUGIN_CONSOLE
    INDEX_OBJETS, AUTRES_POOLS = {}, []
    VERSION_PLUGIN_CONSOLE = None

    fichier = _fichier_index()
    if not os.path.exists(fichier):
        return "INDEX INDISPONIBLE : le plugin de la console n'a pas produit de fichier d'index."
    try:
        with open(fichier, "r", encoding="utf-8-sig", errors="replace") as f:
            data = json.load(f)
    except (ValueError, OSError) as e:
        return f"INDEX ILLISIBLE ({e})."
    VERSION_PLUGIN_CONSOLE = data.get("plugin", 1)

    sans_numero = 0
    for pool in data.get("pools", []):
        nom_pool = str(pool.get("pool", ""))
        items = pool.get("items", [])
        section = _section_pour_pool(nom_pool)
        if section is None:
            if items:
                AUTRES_POOLS.append((nom_pool, len(items)))
            continue
        dest = INDEX_OBJETS.setdefault(section, {})
        for it in items:
            no = it.get("no")
            if no is None:
                sans_numero += 1
                continue
            dest[str(no)] = str(it.get("name", ""))

    texte = ("INDEX DES ÉLÉMENTS DU SHOWFILE (lu directement dans la console).\n"
             "Format : numéro=\"nom\". Les NUMÉROS sont les vrais numéros des pools de la console.\n"
             "Un numéro absent de la liste est un emplacement libre.\n")
    for section in sorted(MOTS_CLES_MA3):
        objets = INDEX_OBJETS.get(section, {})
        if objets:
            paires = [f'{n}="{objets[n]}"' for n in sorted(objets, key=_cle_tri)]
            texte += f"\n- SECTION {section.upper()} ({len(objets)} objets) :\n  " + " | ".join(paires) + "\n"
        else:
            texte += f"\n- SECTION {section.upper()} : aucun objet.\n"
    if AUTRES_POOLS:
        texte += "\nAutres pools détectés (non gérés) : " + ", ".join(f"{n} ({c})" for n, c in AUTRES_POOLS) + "\n"
    if sans_numero:
        texte += f"\n⚠️ {sans_numero} objet(s) sans numéro lisible ont été ignorés.\n"
    resume = ", ".join(f"{sec}={len(INDEX_OBJETS.get(sec, {}))}" for sec in sorted(MOTS_CLES_MA3))
    print(f"📚 Index chargé depuis {fichier} : {resume}")
    return texte


MAX_LIGNES_INDEX = 200


def lister_index(section: str = "", filtre: str = "") -> str:
    """Lit l'index du show déjà chargé (aucune commande envoyée à la console) : numéros, noms, premiers numéros libres.
    Sert au serveur MCP, où l'index n'est pas injecté dans le prompt comme dans l'app."""
    if not INDEX_OBJETS:
        charger_contexte_temp()
    if not INDEX_OBJETS:
        return tr("Erreur : index indisponible. Appelle rescan (console allumée, plugin AI_Index installé).",
                  "Error: index unavailable. Call rescan (console on, AI_Index plugin installed).")
    section = (section or "").strip().lower()
    if section:
        trouvee = _section_depuis(section, list(MOTS_CLES_MA3))
        if not trouvee:
            return tr(f"Erreur : section '{section}' inconnue (choix : {', '.join(MOTS_CLES_MA3)}).",
                      f"Error: unknown section '{section}' (choose: {', '.join(MOTS_CLES_MA3)}).")
        sections = [trouvee]
    else:
        sections = list(MOTS_CLES_MA3)
    filtre = (filtre or "").strip().lower()
    sortie = []
    for s in sections:
        objets = INDEX_OBJETS.get(s, {})
        numeros = [n for n in sorted(objets, key=_cle_tri) if filtre in objets[n].lower() or filtre == n]
        titre = f"{s} ({len(objets)} " + tr("objets", "objects") + (f", {len(numeros)} " + tr("correspondent", "match") if filtre else "") + ")"
        if not section:                  # vue d'ensemble : seulement les effectifs, pour rester court
            sortie.append(titre)
            continue
        lignes = [f'{n}="{objets[n]}"' for n in numeros[:MAX_LIGNES_INDEX]]
        if len(numeros) > MAX_LIGNES_INDEX:
            lignes.append(tr(f"… +{len(numeros) - MAX_LIGNES_INDEX} autres : précise 'filtre'", f"… +{len(numeros) - MAX_LIGNES_INDEX} more: narrow 'filtre'"))
        libres, n = [], 1
        while s != "presets" and len(libres) < 10 and n < 100000:     # presets = type.numéro : pas de « libre » simple
            if str(n) not in objets:
                libres.append(str(n))
            n += 1
        sortie.append(titre + " :\n" + (" | ".join(lignes) if lignes else tr("(aucun)", "(none)"))
                      + (("\n" + tr("Premiers numéros entiers libres : ", "First free whole numbers: ") + ", ".join(libres)) if libres else ""))
    if not section:
        sortie.append(tr("Donne 'section' (et 'filtre') pour lister les objets.", "Give 'section' (and 'filtre') to list the objects."))
    return "\n".join(sortie)


def _section_depuis(txt: str, sections):
    t = txt.strip().lower()
    for s in sections:
        if t == s or t == s.rstrip("s"):
            return s
    return None


def _exporter_objet(section: str, numero: str):
    dossier = _dossier_section(section)
    if dossier is None:
        return None
    os.makedirs(dossier, exist_ok=True)
    chemin = os.path.join(dossier, f"{numero}.xml")
    if os.path.exists(chemin):
        try:
            os.remove(chemin)
        except OSError:
            pass
    ma3.send(f'Export {MOTS_CLES_MA3[section]} {numero} "{numero}" /Path "Temp"')

    debut, taille_prec = time.time(), -1
    while time.time() - debut < DELAI_MAX_EXPORT:
        if os.path.exists(chemin):
            taille = os.path.getsize(chemin)
            if taille > 0 and taille == taille_prec:      
                return chemin
            taille_prec = taille
        time.sleep(0.15)
    return None


# ----------------------------------------------------------------------
#  Compaction du XML exporté (le XML brut de grandMA3 est très bavard)
# ----------------------------------------------------------------------

TAILLE_PARTIE = 60000   # caractères envoyés au modèle par appel (~15-20k tokens)

# Attributs techniques sans intérêt pour le modèle.
ATTRIBUTS_IGNORES = {
    "Guid", "Cooked", "Size", "GridPosMatr", "AlignRangeX", "AlignRangeY", "AlignRangeZ",
    "PreserveGridPositions", "MAgic", "RelAddr", "RelAddrNum", "AddressNum", "IDType", "Selective",
}
# Valeurs par défaut répétées partout : omises.
VALEURS_PAR_DEFAUT = {"Action": "Pool Default", "Mode": "0"}
# Attributs qui changent d'un projecteur à l'autre : ignorés pour regrouper les Phaser identiques.
ATTRIBUTS_PAR_PROJECTEUR = {"ID", "GridPos"}


def _citer(v: str) -> str:
    """Entoure une valeur contenant des espaces, sans échapper ses guillemets internes."""
    if not re.search(r"[\s=]", v):
        return v
    for g1, g2 in (('"', '"'), ("'", "'"), ("«", "»")):
        if g1 not in v:
            return f"{g1}{v}{g2}"
    return f"«{v}»"


def _attributs(e, sauf=()) -> str:
    return " ".join(f"{k}={_citer(v.strip())}" for k, v in e.attrib.items()
                    if k not in ATTRIBUTS_IGNORES and k not in sauf and v.strip() != ""
                    and VALEURS_PAR_DEFAUT.get(k) != v.strip())


def _ligne(e, sauf=()) -> str:
    return f"{e.tag} {_attributs(e, sauf)}".rstrip()


def _plages(ids) -> str:
    """['401','402','403','410'] -> '401-403, 410' ; ['301.1.1','301.1.2'] -> '301.1.1-2'."""
    res, groupe = [], None          # groupe = [préfixe, début, fin]
    for i in ids:
        prefixe, _, dernier = i.rpartition(".")
        if dernier.isdigit():
            n = int(dernier)
            if groupe and groupe[0] == prefixe and n == groupe[2] + 1:
                groupe[2] = n
                continue
            if groupe:
                res.append(groupe)
            groupe = [prefixe, n, n]
        else:
            if groupe:
                res.append(groupe); groupe = None
            res.append(i)
    if groupe:
        res.append(groupe)
    textes = []
    for g in res:
        if isinstance(g, str):
            textes.append(g)
        else:
            base = f"{g[0]}." if g[0] else ""
            textes.append(f"{base}{g[1]}" if g[1] == g[2] else f"{base}{g[1]}-{g[2]}")
    return ", ".join(textes)


def _signature_phaser(p) -> str:
    """Texte d'un Phaser sans ce qui varie par projecteur (pour regrouper les identiques)."""
    etapes = " ; ".join(_ligne(s) for s in p)
    return f"{_ligne(p, ATTRIBUTS_PAR_PROJECTEUR)} -> {etapes}" if etapes else _ligne(p, ATTRIBUTS_PAR_PROJECTEUR)


def _compacter(e, niveau: int, lignes: list):
    retrait = "  " * niveau
    if e.tag == "DependencyExport":
        cibles = [d.get("Address", "?").replace("ShowData.DataPools.Default.", "") for d in e]
        lignes.append(f"{retrait}Dépendances (non détaillées, lisibles à part) : " + ", ".join(cibles))
        return
    lignes.append(retrait + _ligne(e))
    # Les Phaser identiques (même valeur sur plusieurs projecteurs) sont regroupés sur une ligne,
    # à la place du premier d'entre eux ; l'ordre des autres enfants est conservé.
    groupes, ordre = {}, []
    for enf in e:
        if enf.tag == "Phaser":
            sig = _signature_phaser(enf)
            if sig not in groupes:
                groupes[sig] = []
                ordre.append(("phaser", sig))
            groupes[sig].append(enf.get("ID", "?"))
        else:
            ordre.append(("noeud", enf))
    for genre, val in ordre:
        if genre == "phaser":
            lignes.append(f"{retrait}  [ID {_plages(groupes[val])}] {val}")
        else:
            _compacter(val, niveau + 1, lignes)


def compacter_xml(chemin: str) -> str:
    """Convertit un export XML grandMA3 en texte indenté compact. Renvoie le XML brut s'il est illisible."""
    try:
        racine = ET.parse(chemin).getroot()
    except (ET.ParseError, OSError):
        with open(chemin, "r", encoding="utf-8-sig", errors="ignore") as f:
            return f.read()
    lignes = []
    for enf in racine:          # saute la balise <GMA3>
        _compacter(enf, 0, lignes)
    return "\n".join(lignes)


def _decouper(texte: str, taille: int = TAILLE_PARTIE) -> list:
    """Découpe en parties d'environ `taille` caractères, sans couper une ligne en deux (sauf ligne géante)."""
    parties, courant, n = [], [], 0
    for ligne in texte.split("\n"):
        while len(ligne) > taille:
            if courant:
                parties.append("\n".join(courant)); courant, n = [], 0
            parties.append(ligne[:taille]); ligne = ligne[taille:]
        if n + len(ligne) + 1 > taille and courant:
            parties.append("\n".join(courant)); courant, n = [], 0
        courant.append(ligne); n += len(ligne) + 1
    if courant:
        parties.append("\n".join(courant))
    return parties or [""]


def _lignes_contenant(xml: str, mot: str, contexte: int = 0, maxi: int = 60) -> str:
    """Lignes du XML brut contenant `mot` (toutes leurs attributs gardés), avec `contexte` lignes autour."""
    lignes = xml.splitlines()
    try:
        contexte = max(0, min(int(contexte), 5))
    except (TypeError, ValueError):
        contexte = 0
    trouvees = [i for i, l in enumerate(lignes) if mot.lower() in l.lower()]
    if not trouvees:
        return tr(f"Aucune ligne ne contient « {mot} ».", f"No line contains \"{mot}\".")
    sortie, vues = [], set()
    for i in trouvees[:maxi]:
        for k in range(max(0, i - contexte), min(len(lignes), i + contexte + 1)):
            if k not in vues:
                vues.add(k)
                sortie.append(lignes[k].strip())
    if len(trouvees) > maxi:
        sortie.append(tr(f"[… {len(trouvees) - maxi} autre(s) ligne(s) : précise le mot cherché]", f"[… {len(trouvees) - maxi} more line(s): narrow the search]"))
    return "\n".join(sortie)


def lire_xml_temp(nom_objet: str = "", partie: int = 1, brut: bool = False, chercher: str = "", contexte: int = 0) -> str:
    if not nom_objet or not nom_objet.strip():
        return tr("Aucun objet spécifié pour la lecture.", "No object given to read.")
    if not INDEX_OBJETS:
        charger_contexte_temp()
    if not INDEX_OBJETS:
        return tr("Index indisponible.", "Index unavailable.")

    sections_connues = list(MOTS_CLES_MA3)
    requete = nom_objet.strip().lower()
    section_txt = None

    if "/" in requete:
        section_txt, requete = [p.strip() for p in requete.split("/", 1)]
    else:
        m = re.match(r"^([a-z]+)\s+(\d+(?:\.\d+)?)$", requete)
        if m and _section_depuis(m.group(1), sections_connues):
            section_txt, requete = m.group(1), m.group(2)

    section = None
    if section_txt:
        section = _section_depuis(section_txt, sections_connues)
        if not section:
            return tr(f"Section '{section_txt}' inconnue.", f"Unknown section '{section_txt}'.")
    sections = [section] if section else sections_connues

    trouves = []   
    if re.match(r"^\d+(?:\.\d+)?$", requete):
        for s in sections:
            if requete in INDEX_OBJETS.get(s, {}):
                trouves.append((s, requete, INDEX_OBJETS[s][requete]))
    else:
        exacts, partiels = [], []
        for s in sections:
            for numero, nom in INDEX_OBJETS.get(s, {}).items():
                if nom.lower() == requete:
                    exacts.append((s, numero, nom))
                elif requete in nom.lower():
                    partiels.append((s, numero, nom))
        trouves = exacts or partiels

    if not trouves:
        return tr(f"Aucun objet '{nom_objet}' trouvé.", f"No object '{nom_objet}' found.")
    if len(trouves) > 1:
        liste = "\n".join(f'- {s}/{n} ("{nom}")' for s, n, nom in trouves[:30])
        return tr("Plusieurs objets correspondent :", "Several objects match:") + f"\n{liste}"

    s, numero, nom = trouves[0]
    chemin = _exporter_objet(s, numero)
    if chemin is None:
        return tr(f"L'export de {s}/{numero} n'a pas produit de fichier.", f"Exporting {s}/{numero} produced no file.")
    try:
        brut = brut or bool(chercher)
        if brut:
            with open(chemin, encoding="utf-8-sig") as f:
                contenu = f.read()
            if chercher:
                contenu = _lignes_contenant(contenu, chercher, contexte)
        else:
            contenu = compacter_xml(chemin)
    except Exception as e:
        return tr(f"Erreur de lecture : {e}", f"Read error: {e}")
    parties = _decouper(contenu, TAILLE_PARTIE)
    try:
        partie = int(partie)
    except (TypeError, ValueError):
        partie = 1
    if not 1 <= partie <= len(parties):
        return tr(f"Partie {partie} inexistante : {s}/{numero} a {len(parties)} partie(s).", f"Part {partie} does not exist: {s}/{numero} has {len(parties)} part(s).")
    entete = f'--- {s}/{numero} « {nom} » (format ' + ('lignes du XML brut' if chercher else 'XML brut' if brut else 'compact')
    if len(parties) > 1:
        entete += f", partie {partie}/{len(parties)}"
    entete += ") ---"
    texte = f"{entete}\n{parties[partie - 1]}"
    if partie < len(parties):
        texte += "\n... " + tr(f"[Suite : partie {partie + 1}/{len(parties)}. Si la réponse en dépend, rappelle "
                                f"lire_xml_temp avec partie={partie + 1} toi-même, sans demander à l'utilisateur]",
                                f"[Continued: part {partie + 1}/{len(parties)}. If the answer depends on it, call "
                                f"lire_xml_temp with partie={partie + 1} yourself, without asking the user]")
    return texte


def create_macro(number: int = 1, name: str = "Macro Sans Nom", lines: list[str] = None) -> str:
    if lines is None:
        lines = []
    try:
        commandes = _commandes_macro(number, name, lines)
    except OSError as e:
        return tr(f"Erreur : fichier XML de la macro non écrit ({e}).", f"Error: macro XML file not written ({e}).")
    for c in commandes:
        ma3.send(c)
    return tr(f"Macro {number} créée avec succès ({len(lines)} lignes).", f"Macro {number} created ({len(lines)} lines).")


def _appliquer_remplacements(xml: str, remplacements: list):
    """(xml, bilan, None) après remplacements exacts, ou (None, None, message d'erreur) : rien n'est envoyé dans ce cas."""
    bilan = []
    for r in remplacements:
        ancien, nouveau = str(r.get("ancien", "")), str(r.get("nouveau", ""))
        n = xml.count(ancien) if ancien else 0
        if n == 0:
            return None, None, tr(f"Erreur : « {ancien} » introuvable dans le XML (rien n'a été envoyé). Relis-le avec lire_xml_temp(chercher=…).",
                                  f"Error: \"{ancien}\" not found in the XML (nothing sent). Read it with lire_xml_temp(chercher=…).")
        if n > 1 and not r.get("tout"):
            return None, None, tr(f"Erreur : « {ancien} » apparaît {n} fois ; précise le texte ou mets tout=true (rien n'a été envoyé).",
                                  f"Error: \"{ancien}\" appears {n} times; be more specific or set tout=true (nothing sent).")
        xml = xml.replace(ancien, nouveau)
        bilan.append(f"- {n}x « {ancien} » -> « {nouveau} »")
    try:
        ET.fromstring(xml.encode("utf-8"))
    except ET.ParseError as e:
        return None, None, tr(f"Erreur : le XML obtenu est invalide ({e}), rien n'a été envoyé.", f"Error: resulting XML is invalid ({e}), nothing sent.")
    return xml, bilan, None


def _rafraichir_index():
    """Rescan avant de décider qu'un numéro est libre (l'index peut dater : l'utilisateur a pu créer des objets depuis).
    Renvoie un message d'erreur, ou None si l'index est à jour. C'est une lecture : elle part même en mode validation."""
    with osc.sans_capture():
        msg = rescan()
    return msg if msg.startswith(("Erreur", "Error")) else None


MAX_COPIES_GENEREES = 200   # copies développées par des boucles (l'IA ne les écrit pas une à une : pas de limite de tokens)
DELAI_IMPORT_S = 0.2   # OSC = UDP sans retour : on laisse la console avaler chaque import avant le suivant
MAX_COPIES_PAR_APPEL = 25   # copies écrites une à une par l'IA : ~150 tokens par copie : au-delà la réponse dépasse MAX_TOKENS et est coupée
_GUID = re.compile(r'\s+Guid="[^"]*"')


def _copies_depuis_boucles(boucles, numero_depart, pas, remplacements):
    """(copies, None) ou (None, message d'erreur) : développe les boucles comme generate_macros_from_template.
    Variables des modèles : celles des boucles, {numero} (numero_depart + idx * pas) et {idx}."""
    if numero_depart is None or not remplacements:
        return None, tr("Erreur : avec 'boucles', donne aussi 'numero_depart' et 'remplacements'.",
                        "Error: with 'boucles', also give 'numero_depart' and 'remplacements'.")
    noms = [b.get("var") for b in boucles]
    if any(not n for n in noms) or len(set(noms)) != len(noms) or any(n in ("numero", "idx") for n in noms):
        return None, tr("Erreur : chaque boucle doit avoir un 'var' unique (« numero » et « idx » sont réservés).",
                        "Error: each loop needs a unique 'var' (\"numero\" and \"idx\" are reserved).")
    try:
        refus = tr(f"Refusé : trop de copies demandées, maximum {MAX_COPIES_GENEREES} par appel.",
                   f"Refused: too many copies requested, maximum {MAX_COPIES_GENEREES} per call.")
        if any(int(b.get("count", 1)) > MAX_COPIES_GENEREES for b in boucles if b.get("values") is None):
            return None, refus          # avant de construire la liste (count=10**9 remplirait la mémoire)
        listes = [_valeurs_boucle(b) for b in boucles]
        combinaisons = list(product(*listes)) if listes else [()]
        if len(combinaisons) > MAX_COPIES_GENEREES:
            return None, refus
        copies = []
        for idx, combi in enumerate(combinaisons):
            variables = dict(zip(noms, combi))
            variables["numero"] = int(numero_depart) + idx * int(pas)
            variables["idx"] = idx
            copies.append({"numero": str(variables["numero"]), "remplacements": [
                {"ancien": _rendre(str(r.get("ancien", "")), variables), "nouveau": _rendre(str(r.get("nouveau", "")), variables),
                 "tout": r.get("tout")} for r in remplacements]})
    except (ValueError, TypeError, SyntaxError) as e:
        return None, tr(f"Erreur dans les boucles ou les modèles : {e}", f"Error in the loops or templates: {e}")
    return copies, None


def creer_depuis_modele(section: str = "", modele: str = "", copies: list = None, dry_run: bool = False, ecraser: bool = False,
                        boucles: list = None, numero_depart: int = None, pas: int = 1, remplacements: list = None) -> str:
    """Crée des objets neufs à partir d'un XML modèle (fichier du dossier d'exports, ou objet du show « section/numéro »)
    en y appliquant des remplacements ; chaque copie est écrite en XML puis importée à son numéro (sans Guid).
    Soit `copies` écrites une à une, soit `boucles` + `numero_depart` + `remplacements` (modèles « {var} » développés ici)."""
    section = (section or "").strip().lower()
    if section not in MOTS_CLES_MA3 or section == "appearances":
        return tr(f"Erreur : section '{section}' non gérée (choix : layouts, groups, macros, sequences, presets, shapes, matricks).",
                  f"Error: section '{section}' not supported (choose: layouts, groups, macros, sequences, presets, shapes, matricks).")
    if (copies is None) == (boucles is None):
        return tr("Erreur : donne soit 'copies', soit 'boucles' (avec numero_depart et remplacements), pas les deux.",
                  "Error: give either 'copies' or 'boucles' (with numero_depart and remplacements), not both.")
    signature = json.dumps([section, modele, copies, boucles, numero_depart, pas, remplacements], sort_keys=True, default=str)
    if boucles is not None:
        copies, erreur = _copies_depuis_boucles(boucles, numero_depart, pas, remplacements)
        if erreur:
            return erreur
    elif not copies or len(copies) > MAX_COPIES_PAR_APPEL:
        return tr(f"Erreur : 'copies' doit contenir de 1 à {MAX_COPIES_PAR_APPEL} éléments (au-delà, utilise 'boucles').",
                  f"Error: 'copies' must hold 1 to {MAX_COPIES_PAR_APPEL} items (beyond that, use 'boucles').")
    numeros = [str(c.get("numero", "")).strip() for c in copies]
    if any(not re.match(r"^\d+(?:\.\d+)?$", n) for n in numeros) or len(set(numeros)) != len(numeros):
        return tr("Erreur : chaque copie doit avoir un 'numero' valide et différent des autres.", "Error: each copy needs a valid 'numero', all different.")
    if not dry_run and not ecraser:
        erreur = _rafraichir_index()
        if erreur:
            return erreur
    index = INDEX_OBJETS.get(section, {})
    occupes = [(n, index[n]) for n in numeros if n in index]
    if occupes and not ecraser:
        return tr(f"Erreur : numéros déjà utilisés dans le show : {_liste_occupees(occupes)}. Rien n'a été envoyé. "
                  "Choisis des numéros libres (index), ou ecraser=true seulement si l'utilisateur a demandé d'écraser.",
                  f"Error: numbers already used in the show: {_liste_occupees(occupes)}. Nothing sent. "
                  "Pick free numbers (see the index), or ecraser=true only if the user asked to overwrite.")
    m = re.match(r"^(\w+)/(\d+(?:\.\d+)?)$", (modele or "").strip())
    if m and m.group(1).lower() in MOTS_CLES_MA3:      # objet du show : on l'exporte d'abord (lecture)
        with osc.sans_capture():
            chemin = _exporter_objet(m.group(1).lower(), m.group(2))
        if chemin is None:
            return tr(f"Erreur : l'export de {modele} n'a produit aucun fichier.", f"Error: exporting {modele} produced no file.")
        with open(chemin, encoding="utf-8-sig") as f:
            base_xml = f.read()
    else:                                               # fichier du dossier d'exports (clé USB…)
        base_xml, err = exports_fichiers.lire_texte(modele)
        if err:
            return err
    base_xml = _GUID.sub("", base_xml)                  # sans Guid : la console en crée de nouveaux (sinon doublons)
    fichiers, resume = [], []
    for c, n in zip(copies, numeros):
        xml, bilan, erreur = _appliquer_remplacements(base_xml, c.get("remplacements") or [])
        if erreur:
            return f"[{n}] {erreur}"
        fichiers.append((n, xml))
        resume.append(f"{n} : " + (" ; ".join(b.lstrip("- ") for b in bilan) or tr("copie identique", "identical copy")))
    apercu = "\n".join(resume[:10]) + (f"\n… (+{len(resume) - 10})" if len(resume) > 10 else "")
    if dry_run:
        _APERCUS_FAITS[signature] = time.time()
        return tr(f"Aperçu (rien envoyé) : {len(fichiers)} {section} seraient créés.", f"Preview (nothing sent): {len(fichiers)} {section} would be created.") + "\n" + apercu
    if len(fichiers) > SEUIL_APERCU_OBLIGATOIRE and time.time() - _APERCUS_FAITS.get(signature, 0) > VALIDITE_APERCU_S:
        return tr(f"Refusé : {len(fichiers)} objets (plus de {SEUIL_APERCU_OBLIGATOIRE}). Fais d'abord le même appel avec dry_run=true, "
                  "montre l'aperçu à l'utilisateur, puis rappelle l'outil sans dry_run une fois qu'il a confirmé.",
                  f"Refused: {len(fichiers)} objects (more than {SEUIL_APERCU_OBLIGATOIRE}). First make the same call with dry_run=true, "
                  "show the preview to the user, then call the tool again without dry_run once they confirm.")
    dossier = os.path.dirname(_dossier_section(section) or "")
    if not dossier or not os.path.isdir(dossier):
        return tr("Erreur : dossier du pool introuvable (réglage gma3_library).", "Error: pool folder not found (gma3_library setting).")
    note = sauvegarder_avant_masse() if ecraser or len(fichiers) > 5 else ""
    try:
        _nettoyer_xml_anciens(dossier)
        for n, xml in fichiers:
            base = f"{PREFIXE_XML_MACRO}{section}_{n}_{int(time.time() * 1000)}"
            with open(os.path.join(dossier, base + ".xml"), "w", encoding="utf-8", newline="\n") as f:
                f.write(xml)
            ma3.send(f'Import {MOTS_CLES_MA3[section]} {n} "{base}" /Overwrite')
            time.sleep(DELAI_IMPORT_S)
    except OSError as e:
        return tr(f"Erreur : fichier XML non écrit ({e}).", f"Error: XML file not written ({e}).")
    return tr(f"{len(fichiers)} {section} créé(s) depuis le modèle et envoyé(s) à la console (non vérifié : fais un rescan puis relis).",
              f"{len(fichiers)} {section} created from the template and sent to the console (unverified: rescan, then read back).") + f"\n{apercu}\n{note}"


def modifier_xml(section: str = "", numero: str = "", remplacements: list = None, dry_run: bool = False) -> str:
    """Exporte l'objet, applique des remplacements de texte sur son XML brut, sauvegarde l'original, puis le réimporte."""
    section = (section or "").strip().lower()
    numero = str(numero).strip()
    if section not in MOTS_CLES_MA3 or section == "appearances":
        return tr(f"Erreur : section '{section}' non modifiable (choix : layouts, groups, macros, sequences, presets, shapes, matricks).",
                  f"Error: section '{section}' cannot be modified (choose: layouts, groups, macros, sequences, presets, shapes, matricks).")
    if not re.match(r"^\d+(?:\.\d+)?$", numero):
        return tr("Erreur : numero invalide.", "Error: invalid numero.")
    if not remplacements:
        return tr("Erreur : remplacements est vide.", "Error: remplacements is empty.")
    with osc.sans_capture():       # l'export est une lecture : il part même en mode validation
        chemin = _exporter_objet(section, numero)
    if chemin is None:
        return tr(f"Erreur : l'export de {section}/{numero} n'a produit aucun fichier.", f"Error: exporting {section}/{numero} produced no file.")
    with open(chemin, encoding="utf-8-sig") as f:
        original = f.read()
    xml, bilan, erreur = _appliquer_remplacements(original, remplacements)
    if erreur:
        return erreur
    if dry_run:
        return tr("Aperçu (rien envoyé) :", "Preview (nothing sent):") + "\n" + "\n".join(bilan)
    dossier = os.path.dirname(_dossier_section(section))
    base = f"{PREFIXE_XML_MACRO}{section}_{numero}_{int(time.time() * 1000)}"
    sauv = os.path.join(dossier, f"ma3ia_sauvegarde_{numero}_{int(time.time())}.xml")
    try:
        _nettoyer_xml_anciens(dossier)
        with open(sauv, "w", encoding="utf-8", newline="\n") as f:
            f.write(original)
        with open(os.path.join(dossier, base + ".xml"), "w", encoding="utf-8", newline="\n") as f:
            f.write(xml)
    except OSError as e:
        return tr(f"Erreur : fichier XML non écrit ({e}).", f"Error: XML file not written ({e}).")
    note = sauvegarder_avant_masse()
    ma3.send(f'Import {MOTS_CLES_MA3[section]} {numero} "{base}" /Overwrite')
    return (tr(f"{section}/{numero} modifié et réimporté (original gardé : {os.path.basename(sauv)}).",
               f"{section}/{numero} modified and re-imported (original kept: {os.path.basename(sauv)}).")
            + "\n" + "\n".join(bilan) + f"\n{note}")


def configure_matricks(number: int = 1, name: str = "MAtricks", xgroup: int = None, xblock: int = None, xwings: int = None, interleave: int = None) -> str:
    cmds = [f"Store MAtricks {number}"]
    if name:
        cmds.append(f'Label MAtricks {number} "{name}"')
    if xgroup is not None:
        cmds.append(f'Set MAtricks {number} Property "XGroup" "{xgroup}"')
    if xblock is not None:
        cmds.append(f'Set MAtricks {number} Property "XBlock" "{xblock}"')
    if xwings is not None:
        cmds.append(f'Set MAtricks {number} Property "XWings" "{xwings}"')
    if interleave is not None:
        cmds.append(f'Set MAtricks {number} Property "Interleave" "{interleave}"')
        
    for c in cmds:
        ma3.send(c)
    return tr(f"MAtricks {number} ('{name}') configuré avec succès.", f"MAtricks {number} ('{name}') configured.")


# ----------------------------------------------------------------------
#  Sauvegarde automatique du show avant les actions de masse
#  (manuel 2.5 : à chaque SaveShow, grandMA3 garde une copie datée dans « Backup Shows », 10 max par show)
# ----------------------------------------------------------------------

SAUVEGARDE_INTERVALLE_S = 120          # pas plus d'une sauvegarde toutes les 2 min (préserve les 10 copies de la console)
_derniere_sauvegarde = [0.0]
_MOTIF_MASSE = re.compile(
    r"^\s*(delete|store|copy|move)\b.*\bthru\b"      # plage : Delete Macro 1 Thru 50
    r"|^\s*delete\b.*(\+|\*)"                        # liste ou joker : Delete Macro 1 + 5 + 9, Delete Sequence *
    r"|^\s*store\b.*/overwrite\b",                   # écrasement : Store Group 5 /Overwrite
    re.IGNORECASE)


def est_commande_de_masse(cmd: str) -> bool:
    """Commande destructrice sur plusieurs objets ou en écrasement : plage (Thru), liste (+), joker (*), /Overwrite."""
    return bool(_MOTIF_MASSE.search(cmd or ""))


def sauvegarder_avant_masse() -> str:
    """Envoie SaveShow avant une action de masse. Renvoie une ligne à ajouter au résultat de l'outil."""
    try:
        from reglages import charger
        actif = charger().get("sauvegarde_auto", True)
    except Exception:
        actif = True
    if not actif:
        return tr("(Sauvegarde automatique désactivée dans les Réglages : aucune copie faite.)", "(Automatic backup turned off in Settings: no copy made.)")
    if time.time() - _derniere_sauvegarde[0] < SAUVEGARDE_INTERVALLE_S:
        return tr("(Show déjà sauvegardé il y a moins de 2 minutes : pas de nouvelle copie.)", "(Show already saved less than 2 minutes ago: no new copy.)")
    if osc.en_capture():
        # Mode validation : SaveShow part en premier quand l'utilisateur valide (horodaté à l'envoi réel).
        ma3.send("SaveShow")
        return tr("💾 SaveShow sera envoyé en premier, avant l'action, quand l'utilisateur validera.",
                  "💾 SaveShow will be sent first, before the action, once the user approves.")
    ma3.send("SaveShow")
    _derniere_sauvegarde[0] = time.time()
    time.sleep(1.0)                    # laisse la console écrire le fichier avant la suite
    return tr("💾 Show sauvegardé (SaveShow) avant l'action : grandMA3 garde une copie datée dans Backup Shows "
              "(Menu > Backup > Load > Backup Shows pour revenir en arrière).",
              "💾 Show saved (SaveShow) before the action: grandMA3 keeps a dated copy in Backup Shows "
              "(Menu > Backup > Load > Backup Shows to go back).")


def run_command(cmd: str = "") -> str:
    if not cmd:
        return tr("Aucune commande fournie.", "No command given.")
    if est_commande_de_masse(cmd):
        note = sauvegarder_avant_masse()
        return f"{note}\n{ma3.send(cmd)}"
    return ma3.send(cmd)


MAX_MACROS_PAR_APPEL = 1000

_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}


def _eval_expr(expr: str, variables: dict):
    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.Name) and n.id in variables:
            return variables[n.id]
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            g, d = ev(n.left), ev(n.right)
            if not (isinstance(g, (int, float)) and isinstance(d, (int, float))):
                raise ValueError(f"Calcul impossible sur du texte dans {{{expr}}}")
            return _OPS[type(n.op)](g, d)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -ev(n.operand)
        raise ValueError(f"Expression non autorisée : {{{expr}}}")
    return ev(ast.parse(expr.strip(), mode="eval"))


def _rendre(modele: str, variables: dict) -> str:
    return re.sub(r"\{([^{}]+)\}", lambda m: str(_eval_expr(m.group(1), variables)), modele)


def _valeurs_boucle(boucle: dict) -> list:
    if "values" in boucle and boucle["values"] is not None:
        return list(boucle["values"])
    debut = int(boucle.get("start", 1))
    nombre = int(boucle.get("count", 1))
    pas = int(boucle.get("step", 1))
    return [debut + k * pas for k in range(nombre)]


PREFIXE_XML_MACRO = "ma3ia_tmp_"     # fichiers XML temporaires d'import de macros
DUREE_VIE_XML_S = 3600               # nettoyés au prochain appel (pas tout de suite : le mode validation envoie plus tard)


def _attr_xml(valeur) -> str:
    """Valeur d'attribut XML entre guillemets doubles (les " deviennent &quot;, les ' &apos;), comme l'export de la console."""
    return '"' + escape(str(valeur), {'"': "&quot;", "'": "&apos;"}) + '"'


def _xml_macro(name, lines) -> str:
    """XML d'une macro (format d'export grandMA3 2.5, sans Guid : la console les crée à l'import)."""
    corps = "".join(f"        <MacroLine Command={_attr_xml(l)}/>\n" for l in lines)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<GMA3 DataVersion="2.5.1.0">\n'
            f"    <Macro Name={_attr_xml(name)}>\n{corps}    </Macro>\n</GMA3>\n")


def _dossier_macros() -> str:
    """Dossier datapools/macros de la bibliothèque (le parent du dossier Temp des macros)."""
    temp = _dossier_section("macros")
    if not temp:
        raise OSError(tr("dossier des macros introuvable (réglage de la bibliothèque gma3_library)",
                         "macros folder not found (gma3_library setting)"))
    return os.path.dirname(temp)


def _nettoyer_xml_anciens(dossier: str) -> None:
    limite = time.time() - DUREE_VIE_XML_S
    for f in os.listdir(dossier):
        if f.startswith(PREFIXE_XML_MACRO) and f.endswith(".xml"):
            try:
                if os.path.getmtime(os.path.join(dossier, f)) < limite:
                    os.remove(os.path.join(dossier, f))
            except OSError:
                pass


def _commandes_macro(number, name, lines):
    """Écrit le XML de la macro dans le dossier d'import et renvoie la commande qui l'importe (guillemets sans collision)."""
    dossier = _dossier_macros()
    _nettoyer_xml_anciens(dossier)
    base = f"{PREFIXE_XML_MACRO}{number}_{int(time.time() * 1000)}"
    with open(os.path.join(dossier, base + ".xml"), "w", encoding="utf-8", newline="\n") as f:
        f.write(_xml_macro(name, lines))
    return [f'Import Macro {number} "{base}" /Overwrite']


SEUIL_APERCU_OBLIGATOIRE = 50     # au-delà : un dry_run identique doit avoir été fait avant l'envoi
VALIDITE_APERCU_S = 1800          # l'aperçu reste valable 30 min
_APERCUS_FAITS = {}               # signature de la demande -> heure du dry_run


def _signature_demande(start_macro, name_template, line_templates, loops, macro_step) -> str:
    return json.dumps([start_macro, name_template, line_templates, loops, macro_step], sort_keys=True, default=str)


def _macros_occupees(numeros) -> list:
    """(numéro, nom) des macros de cette liste déjà présentes dans l'index du show."""
    index = INDEX_OBJETS.get("macros", {})
    return [(n, index[str(n)]) for n in numeros if str(n) in index]


def _liste_occupees(occupees, max_affiches: int = 10) -> str:
    texte = ", ".join(f"{n} « {nom} »" for n, nom in occupees[:max_affiches])
    if len(occupees) > max_affiches:
        texte += f" … (+{len(occupees) - max_affiches})"
    return texte


def generate_macros_from_template(start_macro: int = 1, name_template: str = "Macro {macro}",
                                  line_templates: list = None, loops: list = None,
                                  macro_step: int = 1, dry_run: bool = False,
                                  delai_ms: int = 10, ecraser: bool = False) -> str:
    if not line_templates:
        return tr("Erreur : line_templates est vide.", "Error: line_templates is empty.")
    loops = loops or []

    noms = [b.get("var") for b in loops]
    if any(not n for n in noms) or len(set(noms)) != len(noms):
        return tr("Erreur : chaque boucle doit avoir un 'var' unique.", "Error: each loop needs a unique 'var'.")
    if any(n in ("macro", "idx") for n in noms):
        return tr("Erreur : 'macro' et 'idx' sont réservés.", "Error: 'macro' and 'idx' are reserved.")
    try:
        listes = [_valeurs_boucle(b) for b in loops]
    except Exception as e:
        return tr(f"Erreur dans les boucles : {e}", f"Error in the loops: {e}")
    combinaisons = list(product(*listes)) if listes else [()]

    total = len(combinaisons)
    if total > MAX_MACROS_PAR_APPEL:
        return tr(f"Refusé : {total} macros demandées, maximum {MAX_MACROS_PAR_APPEL}.", f"Refused: {total} macros requested, maximum {MAX_MACROS_PAR_APPEL}.")

    macros = []
    try:
        for idx, combi in enumerate(combinaisons):
            variables = dict(zip(noms, combi))
            variables["macro"] = start_macro + idx * macro_step
            variables["idx"] = idx
            nom = _rendre(name_template, variables)
            lignes = [_rendre(t, variables) for t in line_templates]
            macros.append((variables["macro"], nom, lignes))
    except Exception as e:
        return tr(f"Erreur de modèle : {e}", f"Template error: {e}")

    premier, dernier = macros[0][0], macros[-1][0]
    signature = _signature_demande(start_macro, name_template, line_templates, loops, macro_step)
    occupees = _macros_occupees([m[0] for m in macros])
    if dry_run:
        _APERCUS_FAITS[signature] = time.time()
        apercu = []
        for num, nom, lignes in macros[:3] + (macros[-1:] if total > 3 else []):
            apercu.append(f"Macro {num} « {nom} » :\n" + "\n".join(f"    {i}. {l}" for i, l in enumerate(lignes, 1)))
        texte = tr(f"APERÇU : {total} macros, numéros {premier} à {dernier}.", f"PREVIEW: {total} macros, numbers {premier} to {dernier}.")
        if occupees:
            texte += "\n" + tr(f"⚠️ {len(occupees)} numéro(s) déjà utilisé(s) dans le show, ils seraient ÉCRASÉS : {_liste_occupees(occupees)}. "
                               "Pour les écraser quand même, rappelle l'outil avec ecraser=true.",
                               f"⚠️ {len(occupees)} number(s) already used in the show, they would be OVERWRITTEN: {_liste_occupees(occupees)}. "
                               "To overwrite them anyway, call the tool again with ecraser=true.")
        return texte + "\n\n" + "\n\n".join(apercu)

    if total > SEUIL_APERCU_OBLIGATOIRE and time.time() - _APERCUS_FAITS.get(signature, 0) > VALIDITE_APERCU_S:
        return tr(f"Refusé : {total} macros (plus de {SEUIL_APERCU_OBLIGATOIRE}). Fais d'abord le même appel avec dry_run=true, "
                  "montre l'aperçu à l'utilisateur, puis rappelle l'outil sans dry_run une fois qu'il a confirmé.",
                  f"Refused: {total} macros (more than {SEUIL_APERCU_OBLIGATOIRE}). First make the same call with dry_run=true, "
                  "show the preview to the user, then call the tool again without dry_run once they confirm.")
    if not ecraser:
        erreur = _rafraichir_index()
        if erreur:
            return erreur
        occupees = _macros_occupees([m[0] for m in macros])
    if occupees and not ecraser:
        return tr(f"Refusé : {len(occupees)} numéro(s) de macro déjà utilisé(s) dans le show, ils seraient écrasés : {_liste_occupees(occupees)}. "
                  "Rien n'a été envoyé. Demande à l'utilisateur s'il veut les écraser (alors ecraser=true) ou choisis une plage libre.",
                  f"Refused: {len(occupees)} macro number(s) already used in the show would be overwritten: {_liste_occupees(occupees)}. "
                  "Nothing was sent. Ask the user whether to overwrite them (then ecraser=true) or pick a free range.")

    note = sauvegarder_avant_masse()
    delai = max(0, delai_ms) / 1000.0
    for num, nom, lignes in macros:
        try:
            commandes = _commandes_macro(num, nom, lignes)
        except OSError as e:
            return tr(f"Erreur : fichier XML de la macro {num} non écrit ({e}). Les macros précédentes ont déjà été envoyées.",
                      f"Error: XML file of macro {num} not written ({e}). The previous macros were already sent.")
        for c in commandes:
            ma3.send(c)
            if delai and not osc.en_capture():
                time.sleep(delai)
    return f"{note}\n" + tr(f"Succès : {total} macros envoyées, numéros {premier} à {dernier}.", f"Done: {total} macros sent, numbers {premier} to {dernier}.")
