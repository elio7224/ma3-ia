"""Lecture seule des fichiers exportés (clé USB, dossier du PC) pour les outils lister_exports / lire_export.

L'accès est limité au dossier choisi dans les réglages (`dossier_exports`) : rien en dehors.
"""
import os

import reglages
from i18n import tr

EXTENSIONS = {".xml", ".json", ".lua", ".txt", ".csv", ".md"}
TAILLE_PARTIE = 20000   # caractères par partie lue
MAX_LISTE = 200
MAX_OCTETS = 5_000_000   # au-delà : refusé (un gros fichier bloquerait l'app et le contexte de l'IA)


def _racine():
    """Dossier d'exports résolu, ou (None, message d'erreur)."""
    d = reglages.charger()["dossier_exports"]
    if not d:
        return None, tr("Erreur : aucun dossier d'exports défini (Réglages › Dossier d'exports).",
                        "Error: no exports folder set (Settings › Exports folder).")
    if not os.path.isdir(d):
        return None, tr(f"Erreur : dossier d'exports introuvable : {d} (clé USB branchée ?).",
                        f"Error: exports folder not found: {d} (USB stick plugged in?).")
    return os.path.realpath(d), None


def _dans(racine: str, chemin: str):
    """Chemin absolu résolu si `chemin` (relatif à la racine) reste dans la racine, sinon None."""
    p = os.path.realpath(os.path.join(racine, chemin or ""))
    try:   # commonpath et non startswith : une racine de lecteur (E:\) finit déjà par un séparateur
        return p if os.path.commonpath([racine, p]) == racine else None
    except ValueError:   # autre lecteur
        return None


def lister_exports(sous_dossier: str = "") -> str:
    racine, err = _racine()
    if err:
        return err
    base = _dans(racine, sous_dossier)
    if not base or not os.path.isdir(base):
        return tr(f"Erreur : sous-dossier introuvable ou hors du dossier d'exports : {sous_dossier!r}.",
                  f"Error: sub-folder not found or outside the exports folder: {sous_dossier!r}.")
    lignes = []
    for dossier, sous, fichiers in os.walk(base):
        sous.sort()
        for f in sorted(fichiers):
            if os.path.splitext(f)[1].lower() in EXTENSIONS:
                p = os.path.join(dossier, f)
                lignes.append(f"{os.path.relpath(p, racine).replace(os.sep, '/')}  ({os.path.getsize(p) // 1024 + 1} Ko)")
    if not lignes:
        return tr("Aucun fichier lisible (xml, json, lua, txt, csv, md) dans ce dossier.",
                  "No readable file (xml, json, lua, txt, csv, md) in this folder.")
    suite = tr(f"\n… {len(lignes) - MAX_LISTE} autres : précise un sous-dossier.",
               f"\n… {len(lignes) - MAX_LISTE} more: give a sub-folder.") if len(lignes) > MAX_LISTE else ""
    return "\n".join(lignes[:MAX_LISTE]) + suite


def lire_texte(chemin: str):
    """(texte, None) du fichier du dossier d'exports, ou (None, message d'erreur)."""
    racine, err = _racine()
    if err:
        return None, err
    p = _dans(racine, chemin)
    if not p or not os.path.isfile(p) or os.path.splitext(p)[1].lower() not in EXTENSIONS:
        return None, tr(f"Erreur : fichier introuvable, non lisible ou hors du dossier d'exports : {chemin!r}.",
                        f"Error: file not found, unreadable or outside the exports folder: {chemin!r}.")
    try:
        if os.path.getsize(p) > MAX_OCTETS:
            return None, tr(f"Erreur : fichier trop gros ({os.path.getsize(p) // 1024} Ko, maximum {MAX_OCTETS // 1024} Ko).",
                            f"Error: file too large ({os.path.getsize(p) // 1024} KB, maximum {MAX_OCTETS // 1024} KB).")
        with open(p, encoding="utf-8-sig", errors="replace") as f:
            return f.read(), None
    except OSError as e:
        return None, tr(f"Erreur : lecture impossible ({e}).", f"Error: cannot read ({e}).")


def lire_export(chemin: str, partie: int = 1) -> str:
    texte, err = lire_texte(chemin)
    if err:
        return err
    total = max(1, -(-len(texte) // TAILLE_PARTIE))
    partie = min(max(int(partie or 1), 1), total)
    morceau = texte[(partie - 1) * TAILLE_PARTIE: partie * TAILLE_PARTIE]
    entete = tr(f"[{chemin} — partie {partie}/{total}]", f"[{chemin} — part {partie}/{total}]")
    return f"{entete}\n{morceau}"
