import exports_fichiers as ex
import reglages


def _regler(monkeypatch, dossier):
    monkeypatch.setattr(reglages, "charger", lambda: {"dossier_exports": str(dossier)})


def test_sans_dossier(monkeypatch):
    _regler(monkeypatch, "")
    assert ex.lister_exports().startswith("Erreur")
    assert ex.lire_export("a.xml").startswith("Erreur")


def test_lister_et_lire(tmp_path, monkeypatch):
    (tmp_path / "macros").mkdir()
    (tmp_path / "macros" / "m1.xml").write_text("<a/>", encoding="utf-8")
    (tmp_path / "image.png").write_bytes(b"x")
    _regler(monkeypatch, tmp_path)
    liste = ex.lister_exports()
    assert "macros/m1.xml" in liste and "png" not in liste
    assert "<a/>" in ex.lire_export("macros/m1.xml")


def test_sortie_du_dossier_refusee(tmp_path, monkeypatch):
    (tmp_path / "usb").mkdir()
    (tmp_path / "secret.txt").write_text("secret", encoding="utf-8")
    _regler(monkeypatch, tmp_path / "usb")
    assert ex.lire_export("../secret.txt").startswith("Erreur")
    assert ex.lister_exports("..").startswith("Erreur")


def test_parties(tmp_path, monkeypatch):
    (tmp_path / "g.xml").write_text("x" * (ex.TAILLE_PARTIE + 5), encoding="utf-8")
    _regler(monkeypatch, tmp_path)
    assert "partie 2/2" in ex.lire_export("g.xml", 2)


def test_racine_de_lecteur():
    racine = ex.os.path.realpath(ex.os.sep)   # ex. « E:\ » : finit par un séparateur
    assert ex._dans(racine, "dossier/sous") is not None
    assert ex._dans(racine, "..") == racine


def test_fichier_trop_gros(tmp_path, monkeypatch):
    (tmp_path / "gros.txt").write_text("x" * 50, encoding="utf-8")
    _regler(monkeypatch, tmp_path)
    monkeypatch.setattr(ex, "MAX_OCTETS", 10)
    assert ex.lire_export("gros.txt").startswith("Erreur : fichier trop gros")
