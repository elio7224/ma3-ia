"""creer_depuis_modele : copies d'un XML modèle (sans Guid), numéros libres, import (sans console grandMA3)."""
import os

import reglages
import tools

XML = '<GMA3><Sequence Guid="AA BB" Name="Blue"><Cue Name="[Blue]"/></Sequence></GMA3>\n'


class FauxMA3:
    def __init__(self):
        self.envoyes = []

    def send(self, cmd):
        self.envoyes.append(cmd)


def _preparer(monkeypatch, tmp_path):
    faux = FauxMA3()
    monkeypatch.setattr(tools, "ma3", faux)
    monkeypatch.setattr(tools, "DELAI_IMPORT_S", 0)
    monkeypatch.setattr(tools, "sauvegarder_avant_masse", lambda: "")
    monkeypatch.setattr(tools, "INDEX_OBJETS", {"sequences": {"101": "Existante"}})
    (tmp_path / "modele.xml").write_text(XML, encoding="utf-8")
    monkeypatch.setattr(reglages, "charger", lambda: {"dossier_exports": str(tmp_path)})
    return faux


def _copie(n, nom):
    return {"numero": n, "remplacements": [{"ancien": 'Name="Blue"', "nouveau": f'Name="{nom}"'}]}


def test_cree_sans_guid_et_importe(monkeypatch, tmp_path):
    faux = _preparer(monkeypatch, tmp_path)
    r = tools.creer_depuis_modele("sequences", "modele.xml", [_copie("102", "Rouge"), _copie("103", "Vert")])
    assert "2 sequences créé" in r and len(faux.envoyes) == 2
    assert faux.envoyes[0].startswith('Import Sequence 102 "ma3ia_tmp_sequences_102_')
    dossier = os.path.dirname(tools._dossier_section("sequences"))
    xml = open(os.path.join(dossier, faux.envoyes[0].split('"')[1] + ".xml"), encoding="utf-8").read()
    assert 'Name="Rouge"' in xml and "Guid" not in xml


def test_numero_occupe_refuse(monkeypatch, tmp_path):
    faux = _preparer(monkeypatch, tmp_path)
    assert tools.creer_depuis_modele("sequences", "modele.xml", [_copie("101", "X")]).startswith("Erreur")
    assert faux.envoyes == []


def test_dry_run_et_erreurs(monkeypatch, tmp_path):
    faux = _preparer(monkeypatch, tmp_path)
    assert "Aperçu" in tools.creer_depuis_modele("sequences", "modele.xml", [_copie("102", "Rouge")], dry_run=True)
    assert tools.creer_depuis_modele("sequences", "modele.xml", [{"numero": "102", "remplacements": [{"ancien": "absent", "nouveau": "x"}]}]).startswith("[102] Erreur")
    assert tools.creer_depuis_modele("sequences", "../hors.xml", [_copie("102", "X")]).startswith("Erreur")
    assert faux.envoyes == []


def test_rescan_avant_de_verifier_les_numeros(monkeypatch, tmp_path):
    """Un objet créé à la main depuis le dernier rescan ne doit pas être écrasé."""
    faux = _preparer(monkeypatch, tmp_path)

    def rescan_qui_voit_105():
        tools.INDEX_OBJETS = {"sequences": {"101": "Existante", "105": "Faite a la main"}}
    monkeypatch.setattr(tools, "_rafraichir_index", lambda: rescan_qui_voit_105())
    assert tools.creer_depuis_modele("sequences", "modele.xml", [_copie("105", "X")]).startswith("Erreur")
    assert faux.envoyes == []
    monkeypatch.setattr(tools, "_rafraichir_index", lambda: "Erreur : plugin muet")
    assert tools.creer_depuis_modele("sequences", "modele.xml", [_copie("106", "X")]) == "Erreur : plugin muet"
