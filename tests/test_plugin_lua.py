"""Plugin Lua AI_Index exécuté dans un vrai interpréteur Lua 5.4 (lupa) avec une fausse console.

Ignoré si `lupa` n'est pas installé (pip install lupa) : ce n'est pas une dépendance de l'app.
"""
import json
import os

import pytest

lupa = pytest.importorskip("lupa.lua54")

PLUGIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plugin", "ai_index.lua")

FAUSSE_CONSOLE = """
local function obj(name, no, classe, props, enfants)
    local o = { name = name, no = no, _classe = classe, _noms = {}, _props = props or {}, _enfants = enfants or {} }
    for k in pairs(o._props) do o._noms[#o._noms + 1] = k end
    table.sort(o._noms)
    function o:Children() return self._enfants end
    function o:Count() return #self._enfants end
    function o:GetClass() return self._classe end
    function o:ToAddr(avec_nom) return "Fausse." .. self.name end
    function o:PropertyCount() return #self._noms end
    function o:PropertyName(i) return self._noms[i] end          -- 1-based ici : le plugin essaie 0..n
    function o:Get(nom) return self._props[nom] end
    return o
end

local seq = obj("Color Group 1 Blue", 116, "Sequence", { Name = "Color Group 1 Blue" })
local g1 = obj("Group 1", 1, "Group", { Name = "Group 1", Lock = false },
    { obj("Fix 101", 101, "SubFixture", { FixtureID = 101 }), obj("Fix 102", 102, "SubFixture", { FixtureID = 102 }) })
local groupes = obj("Groups", 20, "Groups", {}, { g1 })
local sequences = obj("Sequences", 12, "Sequences", {}, { seq })
local pools = { groupes, sequences }
local dp = obj("DataPool", nil, "DataPool", {}, pools)

function DataPool() return dp end
function Root() return obj("Root", nil, "Root", {}, {}) end
function Printf(f, ...) SORTIE[#SORTIE + 1] = string.format(f, ...) end
function ErrPrintf(f, ...) ERREURS[#ERREURS + 1] = string.format(f, ...) end
function GetReferences(o) if o == g1 then return { seq } end return {} end
function GetDependencies(o) return {} end
SORTIE, ERREURS = {}, {}
FAUX_OBJ = obj
"""


@pytest.fixture
def lua():
    rt = lupa.LuaRuntime(unpack_returned_tuples=True)
    rt.execute(FAUSSE_CONSOLE)
    with open(PLUGIN, encoding="utf-8") as f:
        return rt, rt.execute(f.read())


def test_mode_index_inchange(lua, tmp_path):
    rt, plugin = lua
    sortie = tmp_path / "ai_index.json"
    plugin(None, str(sortie))
    d = json.loads(sortie.read_text(encoding="utf-8"))
    assert d["plugin"] >= 3
    assert {"pool": "Groups", "count": 1, "items": [{"no": 1, "name": "Group 1"}]} in d["pools"]


def test_explorer_un_groupe(lua, tmp_path):
    rt, plugin = lua
    sortie = tmp_path / "ai_explorer.json"
    plugin(None, f"explorer|Groups/1|2|{sortie}".replace("\\", "/"))
    d = json.loads(sortie.read_text(encoding="utf-8"))
    assert d["chemin"] == "Groups/1" and d["adresse"] == "Fausse.Group 1" and d["tronque"] is False
    arbre = d["arbre"]
    assert arbre["classe"] == "Group" and arbre["nb_enfants"] == 2 and arbre["proprietes"]["Name"] == "Group 1"
    assert [e["no"] for e in arbre["enfants"]] == [101, 102]
    assert d["references"] == ["Fausse.Color Group 1 Blue"] and d["dependances"] == []


def test_explorer_profondeur_zero_et_introuvable(lua, tmp_path):
    rt, plugin = lua
    sortie = tmp_path / "x.json"
    plugin(None, f"explorer|Groups/1|0|{sortie}".replace("\\", "/"))
    assert json.loads(sortie.read_text(encoding="utf-8"))["arbre"]["enfants"] == []
    plugin(None, f"explorer|Groups/99|2|{sortie}".replace("\\", "/"))
    assert "introuvable" in json.loads(sortie.read_text(encoding="utf-8"))["erreur"]


def test_executeur_assigne(lua, tmp_path):
    rt, plugin = lua
    rt.execute("""
        local obj = FAUX_OBJ
        local ex = obj("Exec 201", 201, "Executor", { Name = "Exec 201", Sequence = "Seq 116" })
        local page = obj("Page 1", 1, "ExecPage", { Name = "Page 1" })
        local cue = obj("Cue 3", 3, "Cue", { Name = "Cue 3" })
        function GetExecutor(n) if n == 201 then return ex, page end return nil end
        function GetCurrentCue() return cue end
    """)
    sortie = tmp_path / "ai_executeur.json"
    plugin(None, f"executeur|201|{sortie}".replace("\\", "/"))
    d = json.loads(sortie.read_text(encoding="utf-8"))
    assert d["chemin"] == "Executor 201" and d["arbre"]["proprietes"]["Sequence"] == "Seq 116"
    assert d["page"]["nom"] == "Page 1" and d["cue_selectionnee"]["nom"] == "Cue 3"
    assert d["adresse_page"] == "Fausse.Page 1"


def test_executeur_vide_ou_sans_cue(lua, tmp_path):
    rt, plugin = lua
    rt.execute("""
        local obj = FAUX_OBJ
        local ex = obj("Exec 5", 5, "Executor", {})
        function GetExecutor(n) if n == 5 then return ex, nil end return nil end
        function GetCurrentCue() error("pas de séquence sélectionnée") end
    """)
    sortie = tmp_path / "x.json"
    plugin(None, f"executeur|99|{sortie}".replace("\\", "/"))
    assert "aucun objet" in json.loads(sortie.read_text(encoding="utf-8"))["erreur"]
    plugin(None, f"executeur|5|{sortie}".replace("\\", "/"))
    d = json.loads(sortie.read_text(encoding="utf-8"))
    assert d["page"] is None and d["cue_selectionnee"] is None
