"""Réponse de l'IA coupée (max_tokens) : l'app redemande plus court au lieu d'abandonner."""
from types import SimpleNamespace


def _lancer(app, reponses, monkeypatch):
    usage = SimpleNamespace(input_tokens=1, output_tokens=0, cache_read_input_tokens=0, cache_creation_input_tokens=0)
    messages_vus = []

    def creer(**k):
        messages_vus.append(list(k["messages"]))
        r = reponses.pop(0)
        r.usage = usage
        return r
    monkeypatch.setattr(app, "obtenir_client", lambda: SimpleNamespace(messages=SimpleNamespace(create=creer)))
    monkeypatch.setattr(app, "sauvegarder_memoire_disque", lambda m: None)
    app.COUT_SESSION["usd"] = 0.0
    gen = app._executer_chat(app.ChatPayload(messages=[{"role": "user", "content": "go"}], modele="haiku"))
    try:
        while True:
            next(gen)
    except StopIteration as fin:
        return fin.value, messages_vus


def _texte(t, stop):
    return SimpleNamespace(stop_reason=stop, content=[SimpleNamespace(type="text", text=t)])


def test_reponse_coupee_puis_reprise(monkeypatch):
    import app
    final, vus = _lancer(app, [_texte("début", "max_tokens"), _texte("fini", "end_turn")], monkeypatch)
    assert final["response"] == "fini" and len(vus) == 2
    assert "COUPÉE" in vus[1][-1]["content"] and vus[1][-1]["role"] == "user"
    assert any("Nouvel essai" in l for l in final["logs"])


def test_abandon_apres_deux_reprises(monkeypatch):
    import app
    final, vus = _lancer(app, [_texte("a", "max_tokens") for _ in range(3)], monkeypatch)
    assert len(vus) == 3 and "trop longue" in final["response"]
