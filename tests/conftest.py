"""Tests en français quelle que soit la langue de Windows (les tests de traduction forcent eux-mêmes l'anglais)."""
import os
import sys

import pytest

# Le code est dans ma3ia/ et s'importe par nom de module (import tools, import reglages…).
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ma3ia"))


@pytest.fixture(autouse=True)
def langue_francaise(monkeypatch):
    monkeypatch.setenv("MA3IA_LANGUE", "fr")


@pytest.fixture(autouse=True)
def config_isolee(tmp_path, monkeypatch):
    """Réglages, leçons, journal : jamais dans le vrai dossier de config pendant les tests."""
    monkeypatch.setenv("MA3IA_CONFIG_DIR", str(tmp_path / "config_auto"))


@pytest.fixture(autouse=True)
def sans_internet_pour_le_manuel(monkeypatch):
    """Les tests ne téléchargent jamais le vrai manuel (les tests du manuel remplacent ces fonctions)."""
    import doc_ma3

    def interdit(*a, **k):
        raise OSError("réseau coupé en test")
    monkeypatch.setattr(doc_ma3, "_telecharger", interdit)
    monkeypatch.setattr(doc_ma3, "_telecharger_site", interdit)


@pytest.fixture(autouse=True)
def sans_rescan(monkeypatch):
    """Pas de console en test : l'index reste celui que le test a posé."""
    import tools
    monkeypatch.setattr(tools, "_rafraichir_index", lambda: None)


@pytest.fixture(autouse=True)
def bibliotheque_factice(tmp_path, monkeypatch):
    """Les XML de macros sont écrits dans un dossier temporaire, jamais dans la vraie gma3_library."""
    import tools
    from reglages import dossiers_temp
    monkeypatch.setattr(tools, "DOSSIERS_TEMP_MA3", dossiers_temp(str(tmp_path / "bibliotheque_factice")))
    for d in tools.DOSSIERS_TEMP_MA3:
        os.makedirs(d, exist_ok=True)
