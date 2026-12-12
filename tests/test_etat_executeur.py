"""etat_executeur : demande au plugin (simulé) l'état d'un exécuteur et rend un texte court."""
import json

import tools

NOEUD = {"nom": "Exec 201", "no": 201, "classe": "Executor", "nb_enfants": 0, "proprietes": {"Sequence": "Seq 116"}, "enfants": []}
REPONSE = {"chemin": "Executor 201", "adresse": "Exec.201", "tronque": False, "references": [], "dependances": [], "arbre": NOEUD,
           "page": {**NOEUD, "nom": "Page 1", "classe": "ExecPage", "proprietes": {}}, "adresse_page": "Page.1",
           "cue_selectionnee": {**NOEUD, "nom": "Cue 3", "classe": "Cue", "proprietes": {"Name": "Cue 3"}}, "adresse_cue": "Cue.3"}


class FauxMA3:
    def __init__(self, contenu):
        self.envoyes, self.contenu = [], contenu

    def send(self, cmd):
        self.envoyes.append(cmd)
        with open(cmd.split("|")[2].rstrip('"'), "w", encoding="utf-8") as f:
            json.dump(self.contenu, f)


def _preparer(monkeypatch, tmp_path, contenu, version=4):
    faux = FauxMA3(contenu)
    monkeypatch.setattr(tools, "ma3", faux)
    monkeypatch.setattr(tools, "_fichier_index", lambda: str(tmp_path / "ai_index.json"))
    monkeypatch.setattr(tools, "VERSION_PLUGIN_CONSOLE", version)
    return faux


def test_decrit_un_executeur(monkeypatch, tmp_path):
    faux = _preparer(monkeypatch, tmp_path, REPONSE)
    r = tools.etat_executeur(201)
    assert faux.envoyes[0].startswith('Plugin "AI_Index" "executeur|201|')
    assert "Sequence=Seq 116" in r and "Page 1" in r and "Cue 3" in r and "SÉLECTIONNÉE" in r


def test_executeur_vide(monkeypatch, tmp_path):
    _preparer(monkeypatch, tmp_path, {"erreur": "aucun objet sur l'executeur 7 de la page selectionnee"})
    assert tools.etat_executeur(7).startswith("Erreur : aucun objet")


def test_numero_invalide_et_plugin_trop_ancien(monkeypatch, tmp_path):
    faux = _preparer(monkeypatch, tmp_path, REPONSE, version=3)
    assert tools.etat_executeur("abc").startswith("Erreur : numero")
    assert tools.etat_executeur(0).startswith("Erreur : numero")
    assert "trop ancien" in tools.etat_executeur(201) and faux.envoyes == []


def test_pas_de_reponse(monkeypatch, tmp_path):
    monkeypatch.setattr(tools, "DELAI_MAX_PLUGIN", 0.3)
    monkeypatch.setattr(tools, "time", type("T", (), {"time": staticmethod(__import__("time").time), "sleep": staticmethod(lambda s: None)}))
    faux = _preparer(monkeypatch, tmp_path, REPONSE)
    faux.send = lambda cmd: faux.envoyes.append(cmd)
    assert tools.etat_executeur(201).startswith("Erreur : pas de réponse")
