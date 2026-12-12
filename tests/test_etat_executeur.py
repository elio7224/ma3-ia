"""etat_executeur : demande au plugin (simulé) l'état d'un exécuteur et rend un texte court."""
import json

import tools

NOEUD = {"nom": "Exec 201", "no": 201, "classe": "Executor", "nb_enfants": 0, "proprietes": {"OBJECT": "Sequence 'Group 1'"}, "enfants": []}
REPONSE = {"chemin": "Executor 201", "adresse": "Exec.201", "tronque": False, "references": [], "dependances": [], "arbre": NOEUD,
           "page": {**NOEUD, "nom": "Page 1", "classe": "ExecPage", "proprietes": {}}, "adresse_page": "Page.1",
           "cue_selectionnee": {**NOEUD, "nom": "Cue 3", "classe": "Cue", "proprietes": {"Name": "Cue 3"}}, "adresse_cue": "Cue.3"}


SEQ_TOURNE = {"chemin": "Sequences/2", "adresse": "Sequence 2", "tronque": False, "references": [], "dependances": [],
              "arbre": {"nom": "Group 1", "no": 2, "classe": "Sequence", "nb_enfants": 0, "enfants": [],
                        "proprietes": {"CUENO": "1", "CUENAME": "[100/100]", "TRIGGER": "Page 1.Executor 201"}}}
SEQ_ARRETEE = {**SEQ_TOURNE, "arbre": {**SEQ_TOURNE["arbre"], "proprietes": {"CURRENTCUE": "Sequence 2.1000"}}}


class FauxMA3:
    """Répond selon la commande : exécuteur (REPONSE) ou lecture de séquence (sequence)."""
    def __init__(self, contenu, sequence=SEQ_TOURNE):
        self.envoyes, self.contenu, self.sequence = [], contenu, sequence

    def send(self, cmd):
        self.envoyes.append(cmd)
        contenu = self.contenu if "|executeur|" in cmd.replace('"AI_Index" "', '|') or '"executeur|' in cmd else self.sequence
        with open(cmd.rstrip('"').split("|")[-1], "w", encoding="utf-8") as f:
            json.dump(contenu, f)


def _preparer(monkeypatch, tmp_path, contenu, version=4, sequence=SEQ_TOURNE):
    faux = FauxMA3(contenu, sequence)
    monkeypatch.setattr(tools, "INDEX_OBJETS", {"sequences": {"2": "Group 1", "7": "Autre"}})
    monkeypatch.setattr(tools, "ma3", faux)
    monkeypatch.setattr(tools, "_fichier_index", lambda: str(tmp_path / "ai_index.json"))
    monkeypatch.setattr(tools, "VERSION_PLUGIN_CONSOLE", version)
    return faux


def test_sequence_en_cours(monkeypatch, tmp_path):
    faux = _preparer(monkeypatch, tmp_path, REPONSE)
    r = tools.etat_executeur(201)
    assert faux.envoyes[0].startswith('Plugin "AI_Index" "executeur|201|')
    assert faux.envoyes[1].startswith('Plugin "AI_Index" "explorer|Sequences/2|0|')
    assert "OBJECT=Sequence 'Group 1'" in r and "EN COURS (cue 1 [100/100], lancée par Page 1.Executor 201)" in r


def test_sequence_arretee(monkeypatch, tmp_path):
    _preparer(monkeypatch, tmp_path, REPONSE, sequence=SEQ_ARRETEE)
    assert "ARRÊTÉE" in tools.etat_executeur(201)


def test_sequence_inconnue_ou_ambigue(monkeypatch, tmp_path):
    _preparer(monkeypatch, tmp_path, REPONSE)
    monkeypatch.setattr(tools, "INDEX_OBJETS", {"sequences": {"9": "Autre"}})
    assert "introuvable dans l'index" in tools.etat_executeur(201)
    monkeypatch.setattr(tools, "INDEX_OBJETS", {"sequences": {"2": "Group 1", "5": "group 1"}})
    assert "plusieurs séquences" in tools.etat_executeur(201)


def test_executeur_sans_sequence(monkeypatch, tmp_path):
    vide = {**REPONSE, "arbre": {**NOEUD, "proprietes": {"OBJECT": "Macro 'x'"}}}
    _preparer(monkeypatch, tmp_path, vide)
    assert "Pas de séquence assignée" in tools.etat_executeur(201)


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
