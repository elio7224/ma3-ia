"""explorer_objet : demande au plugin (simulé) de décrire un objet, rend un texte court."""
import json
import os

import tools

ARBRE = {"chemin": "Groups/1", "adresse": "Group 1", "tronque": False, "references": ["Sequence 116"], "dependances": [],
         "arbre": {"nom": "Group 1", "no": 1, "classe": "Group", "nb_enfants": 2, "proprietes": {"Name": "Group 1", "Lock": "false"},
                   "enfants": [{"nom": "Fix 101", "no": 101, "classe": "SubFixture", "nb_enfants": 0, "proprietes": {"FixtureID": "101"}, "enfants": []},
                               {"nom": "Fix 102", "no": 102, "classe": "SubFixture", "nb_enfants": 0, "proprietes": {}, "enfants": []}]}}


class FauxMA3:
    def __init__(self, contenu):
        self.envoyes, self.contenu = [], contenu

    def send(self, cmd):
        self.envoyes.append(cmd)
        sortie = cmd.split("|")[3].rstrip('"')
        with open(sortie, "w", encoding="utf-8") as f:
            json.dump(self.contenu, f)


def _preparer(monkeypatch, tmp_path, contenu):
    faux = FauxMA3(contenu)
    monkeypatch.setattr(tools, "ma3", faux)
    monkeypatch.setattr(tools, "_fichier_index", lambda: str(tmp_path / "ai_index.json"))
    monkeypatch.setattr(tools, "VERSION_PLUGIN_CONSOLE", 3)
    return faux


def test_decrit_un_groupe(monkeypatch, tmp_path):
    faux = _preparer(monkeypatch, tmp_path, ARBRE)
    r = tools.explorer_objet("Groups/1", 2)
    assert faux.envoyes[0].startswith('Plugin "AI_Index" "explorer|Groups/1|2|')
    assert "Fix 101 [n°101] SubFixture" in r and "Lock=false" in r and "Sequence 116" in r


def test_erreurs(monkeypatch, tmp_path):
    faux = _preparer(monkeypatch, tmp_path, {"erreur": "introuvable : 99"})
    assert "introuvable : 99" in tools.explorer_objet("Groups/99")
    assert tools.explorer_objet('Groups/1" /Delete').startswith("Erreur : chemin invalide")
    assert tools.explorer_objet("").startswith("Erreur : chemin invalide")
    monkeypatch.setattr(tools, "VERSION_PLUGIN_CONSOLE", 2)
    faux.envoyes.clear()
    assert "trop ancien" in tools.explorer_objet("Groups/1") and faux.envoyes == []


def test_sans_reponse_du_plugin(monkeypatch, tmp_path):
    monkeypatch.setattr(tools, "ma3", type("M", (), {"send": lambda self, c: None})())
    monkeypatch.setattr(tools, "_fichier_index", lambda: str(tmp_path / "ai_index.json"))
    monkeypatch.setattr(tools, "DELAI_MAX_PLUGIN", 0)
    assert tools.explorer_objet("Groups/1").startswith("Erreur : pas de réponse")
