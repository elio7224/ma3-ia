"""Chaque outil déclaré à l'IA a sa fonction, et l'ancien outil generate_fx_grid a bien disparu."""
import outils


def test_chaque_outil_a_sa_fonction():
    assert {t["name"] for t in outils.TOOLS} == set(outils.FUNCS)


def test_generate_fx_grid_supprime():
    assert "generate_fx_grid" not in outils.FUNCS


def test_rescan_met_a_jour_l_index(monkeypatch):
    import tools

    def faux_index():
        tools.INDEX_OBJETS = {"macros": {"1": "A", "2": "B"}}
        return "INDEX"
    monkeypatch.setattr(tools, "preparer_et_exporter_show", lambda: "Index régénéré.")
    monkeypatch.setattr(tools, "charger_contexte_temp", faux_index)
    assert "2 objets" in tools.rescan() and tools.INDEX_TEXTE == "INDEX"
    monkeypatch.setattr(tools, "charger_contexte_temp", lambda: setattr(tools, "INDEX_OBJETS", {}) or "")
    assert tools.rescan().startswith("Erreur")
