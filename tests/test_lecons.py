"""Leçons apprises : l'IA retient une règle, elle revient dans le prompt de la demande suivante."""
import config
import lecons


def test_retenir_et_relire():
    assert "retenue" in lecons.retenir_lecon("Toujours faire un dry_run avant modifier_xml")
    assert lecons.lire() == ["Toujours faire un dry_run avant modifier_xml"]
    assert lecons.retenir_lecon("toujours faire un DRY_RUN avant modifier_xml") == "Déjà retenu."
    assert lecons.retenir_lecon("").startswith("Erreur") and lecons.retenir_lecon("x" * 301).startswith("Erreur")


def test_limite_de_lecons():
    for i in range(lecons.MAX_LECONS):
        lecons.retenir_lecon(f"règle {i}")
    assert lecons.retenir_lecon("une de trop").startswith("Erreur")
    assert len(lecons.lire()) == lecons.MAX_LECONS


def test_lecons_dans_le_prompt():
    assert "LEÇONS APPRISES (corrections" not in config.texte_fixe()
    lecons.retenir_lecon("Nomme les séquences Color Group N Couleur")
    assert "LEÇONS APPRISES (corrections" in config.texte_fixe() and "Color Group N Couleur" in config.bloc_systeme("idx")[0]["text"]


def test_nettoyer_texte_des_reglages():
    assert lecons.nettoyer("  a  b \n\nA B\n" + "c" * 400) == ["a b", "c" * lecons.MAX_CARACTERES]


def test_api_lecons():
    from fastapi.testclient import TestClient
    import app
    c = TestClient(app.app)
    assert c.post("/api/lecons", json={"texte": "règle 1\nrègle 2"}).json()["ok"]
    assert c.get("/api/lecons").json()["texte"] == "règle 1\nrègle 2"
