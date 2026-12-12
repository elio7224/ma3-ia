"""lister_index : lit l'index déjà chargé, sans rien envoyer à la console (outil du serveur MCP)."""
import tools


def _poser_index(monkeypatch):
    monkeypatch.setattr(tools, "INDEX_OBJETS", {
        "macros": {"1": "Go", "2": "Blackout", "4": "Go Rouge"},
        "presets": {"4.1": "Rouge"},
    })


def test_vue_d_ensemble_donne_les_effectifs(monkeypatch):
    _poser_index(monkeypatch)
    texte = tools.lister_index()
    assert "macros (3 objets)" in texte and "presets (1 objets)" in texte
    assert "Blackout" not in texte


def test_section_liste_objets_et_numeros_libres(monkeypatch):
    _poser_index(monkeypatch)
    texte = tools.lister_index("macros")
    assert '2="Blackout"' in texte
    assert "libres : 3, 5, 6" in texte


def test_section_au_singulier_et_filtre(monkeypatch):
    _poser_index(monkeypatch)
    texte = tools.lister_index("macro", "go")
    assert '1="Go"' in texte and '4="Go Rouge"' in texte and "Blackout" not in texte


def test_presets_sans_numeros_libres(monkeypatch):
    _poser_index(monkeypatch)
    texte = tools.lister_index("presets")
    assert '4.1="Rouge"' in texte and "libres" not in texte


def test_section_inconnue_et_index_vide(monkeypatch):
    _poser_index(monkeypatch)
    assert tools.lister_index("zzz").startswith("Erreur")
    monkeypatch.setattr(tools, "INDEX_OBJETS", {})
    monkeypatch.setattr(tools, "charger_contexte_temp", lambda: "")
    assert tools.lister_index("macros").startswith("Erreur")


def test_ne_envoie_rien_a_la_console(monkeypatch):
    _poser_index(monkeypatch)
    envoyes = []
    monkeypatch.setattr(tools.ma3, "send", lambda c: envoyes.append(c))
    tools.lister_index("macros")
    assert envoyes == []
