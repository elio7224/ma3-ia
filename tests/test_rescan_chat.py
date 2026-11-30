"""Après un rescan de l'IA, l'index des demandes suivantes est à jour, mais `system` ne change JAMAIS en cours de demande
(sinon l'API refuse les blocs « thinking » : erreur 400)."""
from types import SimpleNamespace

import tools


def test_rescan_ne_change_pas_system_en_cours_de_demande(tmp_path, monkeypatch):
    monkeypatch.setenv("MA3IA_CONFIG_DIR", str(tmp_path / "cfg"))
    import app
    usage = SimpleNamespace(input_tokens=1, output_tokens=0, cache_read_input_tokens=0, cache_creation_input_tokens=0)
    reponses = [
        SimpleNamespace(stop_reason="tool_use", usage=usage,
                        content=[SimpleNamespace(type="tool_use", id="t1", name="rescan", input={})]),
        SimpleNamespace(stop_reason="end_turn", usage=usage, content=[SimpleNamespace(type="text", text="ok")]),
    ]
    systemes = []

    def creer(**k):
        systemes.append(k["system"])
        return reponses.pop(0)

    def faux_rescan():
        tools.INDEX_TEXTE = "NOUVEL INDEX"
        return "Index à jour : 1 objets."

    monkeypatch.setattr(app, "obtenir_client", lambda: SimpleNamespace(messages=SimpleNamespace(create=creer)))
    monkeypatch.setattr(app, "sauvegarder_memoire_disque", lambda m: None)
    monkeypatch.setitem(app.FUNCS, "rescan", faux_rescan)
    monkeypatch.setattr(app, "INDEX_SHOW", "ANCIEN INDEX")
    app.COUT_SESSION["usd"] = 0.0
    gen = app._executer_chat(app.ChatPayload(messages=[{"role": "user", "content": "go"}], modele="haiku"))
    try:
        while True:
            next(gen)
    except StopIteration as fin:
        assert fin.value["response"] == "ok"
    assert len(systemes) == 2 and systemes[0] == systemes[1]       # prompt identique pendant toute la demande
    assert app.INDEX_SHOW == "NOUVEL INDEX"                         # mais la demande suivante partira avec le nouvel index
