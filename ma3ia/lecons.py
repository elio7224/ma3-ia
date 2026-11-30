"""Leçons apprises : règles courtes que l'IA retient quand l'utilisateur la corrige (outil retenir_lecon).

Stockées dans `lecons.txt` (dossier de config, une leçon par ligne, modifiable dans les Réglages) et ajoutées au prompt
système au début de chaque demande. Une leçon ajoutée en cours de demande ne compte qu'à la demande suivante
(changer le prompt en cours de demande fait refuser les blocs « thinking » par l'API).
"""
import os

from i18n import tr

MAX_LECONS = 40
MAX_CARACTERES = 300


def fichier() -> str:
    from reglages import dossier_config
    return os.path.join(dossier_config(), "lecons.txt")


def lire() -> list:
    try:
        with open(fichier(), encoding="utf-8") as f:
            return [l.strip() for l in f if l.strip()]
    except OSError:
        return []


def ecrire(lecons: list) -> None:
    os.makedirs(os.path.dirname(fichier()), exist_ok=True)
    tmp = fichier() + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lecons) + ("\n" if lecons else ""))
    os.replace(tmp, fichier())


def nettoyer(texte: str) -> list:
    """Une leçon par ligne, espaces réduits, tronquée, sans doublon, MAX_LECONS au plus."""
    vues, res = set(), []
    for ligne in str(texte).splitlines():
        ligne = " ".join(ligne.split())[:MAX_CARACTERES]
        if ligne and ligne.lower() not in vues:
            vues.add(ligne.lower())
            res.append(ligne)
    return res[:MAX_LECONS]


def retenir_lecon(regle: str = "") -> str:
    """Outil de l'IA : ajoute une leçon (règle courte et générale, utile pour la prochaine fois)."""
    regle = " ".join(str(regle).split())
    if not regle:
        return tr("Erreur : la leçon est vide.", "Error: the lesson is empty.")
    if len(regle) > MAX_CARACTERES:
        return tr(f"Erreur : leçon trop longue ({len(regle)} caractères, maximum {MAX_CARACTERES}). Résume-la en une règle courte et générale.",
                  f"Error: lesson too long ({len(regle)} characters, maximum {MAX_CARACTERES}). Shorten it to one general rule.")
    lecons = lire()
    if regle.lower() in (l.lower() for l in lecons):
        return tr("Déjà retenu.", "Already remembered.")
    if len(lecons) >= MAX_LECONS:
        return tr(f"Erreur : {MAX_LECONS} leçons déjà retenues. L'utilisateur doit en supprimer dans ⚙ Réglages.",
                  f"Error: {MAX_LECONS} lessons already stored. The user must delete some in ⚙ Settings.")
    ecrire(lecons + [regle])
    return tr(f"Leçon retenue (visible et modifiable dans ⚙ Réglages) : {regle}", f"Lesson remembered (visible and editable in ⚙ Settings): {regle}")


def texte_prompt() -> str:
    """Bloc ajouté au prompt système ('' s'il n'y a aucune leçon)."""
    lecons = lire()
    if not lecons:
        return ""
    return ("\n\nLEÇONS APPRISES (corrections passées de l'utilisateur : respecte-les, elles priment sur tes habitudes) :\n"
            + "\n".join(f"- {l}" for l in lecons))
