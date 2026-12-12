-- VERSION_PLUGIN : à augmenter à chaque changement de ce fichier (l'app propose alors la mise à jour).
local VERSION_PLUGIN = 4

return function(display_handle, chemin)
    local FICHIER_PAR_DEFAUT = "C:/ProgramData/MALightingTechnology/gma3_library/ai_index.json"
    if chemin == nil or chemin == "" then
        chemin = FICHIER_PAR_DEFAUT
    end
    local MAX_PAR_POOL = 20000

    local function lire(objet, cle)
        local ok, valeur = pcall(function() return objet[cle] end)
        if ok then
            return valeur
        end
        return nil
    end

    local function enfants_de(objet)
        local ok, liste = pcall(function() return objet:Children() end)
        if ok and liste ~= nil then
            return liste
        end
        return {}
    end

    local function nom_de(objet)
        return tostring(lire(objet, "name") or "?")
    end

    local function numero(objet)
        for _, cle in ipairs({ "no", "No", "NO", "number" }) do
            local v = tonumber(lire(objet, cle))
            if v ~= nil then
                if math.type(v) == "float" and v == math.floor(v) then
                    v = math.tointeger(v)
                end
                return v
            end
        end
        return nil
    end

    local function echapper(texte)
        texte = tostring(texte or "")
        texte = texte:gsub("\\", "\\\\")
        texte = texte:gsub('"', '\\"')
        texte = texte:gsub("\n", "\\n")
        texte = texte:gsub("\r", "\\r")
        texte = texte:gsub("\t", "\\t")
        texte = texte:gsub("%c", " ")
        return texte
    end

    local function noms_de(liste)
        local noms = {}
        for _, o in ipairs(liste) do
            noms[#noms + 1] = nom_de(o)
        end
        return table.concat(noms, ", ")
    end

    local function est_apparence(objet)
        return string.find(string.lower(nom_de(objet)), "appearance", 1, true) ~= nil
    end

    -- Les apparences sont au niveau du show, pas dans le DataPool : on cherche depuis la racine
    local function chercher_apparences()
        local trouves = {}
        local ok, racine = pcall(Root)
        if not ok or racine == nil then
            return trouves, nil
        end
        local show = lire(racine, "ShowData")

        if show ~= nil then
            local direct = lire(show, "Appearances")
            if direct ~= nil then
                trouves[#trouves + 1] = direct
            end
        end

        if #trouves == 0 then
            for _, n1 in ipairs(enfants_de(racine)) do
                if est_apparence(n1) then
                    trouves[#trouves + 1] = n1
                end
                for _, n2 in ipairs(enfants_de(n1)) do
                    if est_apparence(n2) then
                        trouves[#trouves + 1] = n2
                    end
                end
            end
        end
        return trouves, show
    end

    -- ===== Mode explorateur : arg = "explorer|<chemin>|<profondeur>|<fichier>"
    -- ex. "explorer|Groups/1|2|C:/ProgramData/MALightingTechnology/gma3_library/ai_explorer.json"
    -- <chemin> part du DataPool : nom de pool puis numéros (Groups/1, Sequences/116, PresetPools/4/12).
    -- Écrit l'arbre de l'objet (propriétés, enfants), ses références et ses dépendances dans <fichier>.
    local MAX_NOEUDS = 400
    local MAX_PROPRIETES = 80
    local MAX_REFERENCES = 100
    local TAILLE_VALEUR = 120
    local compte = { noeuds = 0, tronque = false }

    local function adresse_de(objet)
        local ok, adresse = pcall(function() return objet:ToAddr(true) end)
        if ok and adresse ~= nil then
            return tostring(adresse)
        end
        return nil
    end

    local function valeur_texte(v)
        local t = type(v)
        if t == "string" or t == "number" or t == "boolean" then
            return tostring(v)
        end
        return adresse_de(v) or tostring(v)
    end

    local function proprietes_de(objet)
        local res, vus = {}, {}
        local ok, n = pcall(function() return objet:PropertyCount() end)
        n = (ok and tonumber(n)) or 0
        for i = 0, n do
            local ok1, nom = pcall(function() return objet:PropertyName(i) end)
            if ok1 and nom ~= nil and nom ~= "" and not vus[nom] then
                vus[nom] = true
                local ok2, v = pcall(function() return objet:Get(nom) end)
                local texte = "?"
                if ok2 then
                    texte = valeur_texte(v)
                end
                res[#res + 1] = { nom, texte }
                if #res >= MAX_PROPRIETES then
                    break
                end
            end
        end
        return res
    end

    local function json_noeud(objet, profondeur, prof_max)
        compte.noeuds = compte.noeuds + 1
        local props = {}
        for _, p in ipairs(proprietes_de(objet)) do
            props[#props + 1] = '"' .. echapper(p[1]) .. '":"' .. echapper(string.sub(p[2], 1, TAILLE_VALEUR)) .. '"'
        end
        local classe = ""
        pcall(function() classe = tostring(objet:GetClass()) end)
        local nb = 0
        pcall(function() nb = tonumber(objet:Count()) or 0 end)
        local enfants = {}
        if profondeur < prof_max then
            for _, e in ipairs(enfants_de(objet)) do
                if compte.noeuds >= MAX_NOEUDS then
                    compte.tronque = true
                    break
                end
                enfants[#enfants + 1] = json_noeud(e, profondeur + 1, prof_max)
            end
        end
        local no = numero(objet)
        return '{"nom":"' .. echapper(nom_de(objet)) .. '","no":' .. (no ~= nil and tostring(no) or "null")
            .. ',"classe":"' .. echapper(classe) .. '","nb_enfants":' .. tostring(nb)
            .. ',"proprietes":{' .. table.concat(props, ",") .. '},"enfants":[' .. table.concat(enfants, ",") .. ']}'
    end

    local function json_adresses(fonction, objet)
        local res = {}
        local ok, liste = pcall(fonction, objet)
        if ok and type(liste) == "table" then
            for i, h in ipairs(liste) do
                if i > MAX_REFERENCES then
                    break
                end
                res[#res + 1] = '"' .. echapper(adresse_de(h) or "?") .. '"'
            end
        end
        return "[" .. table.concat(res, ",") .. "]"
    end

    local function trouver_cible(racine, chemin_objet)
        local courant = racine
        for segment in string.gmatch(chemin_objet, "[^/]+") do
            local trouve = nil
            local cherche_no = tonumber(segment)
            for _, e in ipairs(enfants_de(courant)) do
                if cherche_no ~= nil then
                    if numero(e) == cherche_no then
                        trouve = e
                        break
                    end
                elseif string.lower(nom_de(e)) == string.lower(segment) then
                    trouve = e
                    break
                end
            end
            if trouve == nil then
                return nil, segment
            end
            courant = trouve
        end
        return courant, nil
    end

    local function ecrire_fichier(sortie, contenu)
        local ok_io, fichier, erreur = pcall(io.open, sortie, "w")
        if not ok_io or not fichier then
            ErrPrintf("%s", "AI_Index : impossible d'ecrire " .. tostring(sortie) .. " : " .. tostring(fichier or erreur))
            return false
        end
        fichier:write(contenu)
        fichier:close()
        return true
    end

    local function explorer(racine, parametres)
        local chemin_objet, prof, sortie = string.match(parametres, "^([^|]*)|([^|]*)|(.*)$")
        if chemin_objet == nil or sortie == nil or sortie == "" then
            ErrPrintf("%s", "AI_Index : explorer|<chemin>|<profondeur>|<fichier> attendu")
            return
        end
        prof = math.min(math.max(tonumber(prof) or 2, 0), 4)
        local cible, manquant = trouver_cible(racine, chemin_objet)
        local contenu
        if cible == nil then
            contenu = '{"erreur":"introuvable : ' .. echapper(manquant or "?") .. '"}'
            ErrPrintf("%s", "AI_Index : explorer : segment introuvable : " .. tostring(manquant))
        else
            compte.noeuds = 0
            compte.tronque = false
            local arbre = json_noeud(cible, 0, prof)
            contenu = '{"chemin":"' .. echapper(chemin_objet) .. '","adresse":"' .. echapper(adresse_de(cible) or "")
                .. '","tronque":' .. tostring(compte.tronque)
                .. ',"references":' .. json_adresses(function(o) return GetReferences(o) end, cible)
                .. ',"dependances":' .. json_adresses(function(o) return GetDependencies(o) end, cible)
                .. ',"arbre":' .. arbre .. '}'
        end
        if ecrire_fichier(sortie, contenu) then
            Printf("%s", "AI_Index : explorer " .. chemin_objet .. " -> " .. sortie .. " (" .. compte.noeuds .. " noeuds)")
        end
    end

    -- ===== Mode exécuteur (plugin 4) : arg = "executeur|<numéro>|<fichier>"
    -- Décrit l'exécuteur <numéro> de la page sélectionnée (GetExecutor) : ses propriétés, la page, et la dernière cue
    -- activée de la séquence sélectionnée (GetCurrentCue). Les propriétés sont listées telles que la console les donne
    -- (le manuel ne nomme pas celle qui indique « séquence assignée » ou « en cours ») : c'est à lire, pas à supposer.
    local function etat_executeur(parametres)
        local num, sortie = string.match(parametres, "^([^|]*)|(.*)$")
        local n = tonumber(num)
        if n == nil or sortie == nil or sortie == "" then
            ErrPrintf("%s", "AI_Index : executeur|<numero>|<fichier> attendu")
            return
        end
        n = math.tointeger(n) or n
        local ok, ex, page = pcall(GetExecutor, n)
        local contenu
        if not ok or ex == nil then
            contenu = '{"erreur":"aucun objet sur l\'executeur ' .. echapper(tostring(n)) .. ' de la page selectionnee"}'
        else
            compte.noeuds = 0
            compte.tronque = false
            local arbre = json_noeud(ex, 0, 0)
            local json_page, adr_page = "null", ""
            if page ~= nil then
                json_page = json_noeud(page, 0, 0)
                adr_page = adresse_de(page) or ""
            end
            local json_cue, adr_cue = "null", ""
            local ok_c, cue = pcall(GetCurrentCue)
            if ok_c and cue ~= nil then
                json_cue = json_noeud(cue, 0, 0)
                adr_cue = adresse_de(cue) or ""
            end
            contenu = '{"chemin":"Executor ' .. echapper(tostring(n)) .. '","adresse":"' .. echapper(adresse_de(ex) or "")
                .. '","tronque":false,"references":[],"dependances":[],"arbre":' .. arbre
                .. ',"page":' .. json_page .. ',"adresse_page":"' .. echapper(adr_page)
                .. '","cue_selectionnee":' .. json_cue .. ',"adresse_cue":"' .. echapper(adr_cue) .. '"}'
        end
        if ecrire_fichier(sortie, contenu) then
            Printf("%s", "AI_Index : executeur " .. tostring(n) .. " -> " .. sortie)
        end
    end
    -- ===== fin du mode explorateur

    if type(chemin) == "string" and string.sub(chemin, 1, 10) == "executeur|" then
        etat_executeur(string.sub(chemin, 11))
        return
    end

    local ok_dp, dp = pcall(DataPool)
    if not ok_dp or dp == nil then
        ErrPrintf("%s", "AI_Index : DataPool() indisponible")
        return
    end

    if type(chemin) == "string" and string.sub(chemin, 1, 9) == "explorer|" then
        explorer(dp, string.sub(chemin, 10))
        return
    end

    local pools_racine = enfants_de(dp)
    Printf("%s", "AI_Index : pools du DataPool : " .. noms_de(pools_racine))

    local a_traiter = {}
    local deja = {}
    for _, p in ipairs(pools_racine) do
        a_traiter[#a_traiter + 1] = p
        deja[string.lower(nom_de(p))] = true
    end

    local apparences, show = chercher_apparences()
    local apparences_ajoutees = 0
    for _, p in ipairs(apparences) do
        if not deja[string.lower(nom_de(p))] then
            a_traiter[#a_traiter + 1] = p
            deja[string.lower(nom_de(p))] = true
            apparences_ajoutees = apparences_ajoutees + 1
        end
    end

    if apparences_ajoutees > 0 then
        Printf("%s", "AI_Index : pool d'apparences trouve hors du DataPool")
    elseif not deja["appearances"] then
        local vus = ""
        if show ~= nil then
            vus = noms_de(enfants_de(show))
        end
        ErrPrintf("%s", "AI_Index : aucun pool Appearances trouve. Enfants de ShowData : " .. vus)
    end

    local morceaux = {}
    local resume = {}
    local sans_numero = 0
    local premier_sans_numero = nil

    for _, pool in ipairs(a_traiter) do
        local nom_pool = nom_de(pool)
        local lignes = {}
        local nombre = 0
        local est_preset = string.find(string.lower(nom_pool), "preset", 1, true) ~= nil

        for i, enfant in ipairs(enfants_de(pool)) do
            if i > MAX_PAR_POOL then
                break
            end
            if est_preset then
                local no_type = numero(enfant)
                for _, pr in ipairs(enfants_de(enfant)) do
                    local n = numero(pr)
                    local no_texte = tostring(no_type or "?") .. "." .. tostring(n or "?")
                    lignes[#lignes + 1] = '{"no":"' .. no_texte .. '","name":"' .. echapper(nom_de(pr)) .. '"}'
                    nombre = nombre + 1
                end
            else
                local n = numero(enfant)
                local no_json = "null"
                if n ~= nil then
                    no_json = tostring(n)
                else
                    sans_numero = sans_numero + 1
                    if premier_sans_numero == nil then
                        premier_sans_numero = enfant
                    end
                end
                lignes[#lignes + 1] = '{"no":' .. no_json .. ',"name":"' .. echapper(nom_de(enfant)) .. '"}'
                nombre = nombre + 1
            end
        end

        morceaux[#morceaux + 1] = '{"pool":"' .. echapper(nom_pool) .. '","count":' .. nombre
            .. ',"items":[' .. table.concat(lignes, ",") .. ']}'
        resume[#resume + 1] = nom_pool .. "=" .. nombre
    end

    local ok_io, fichier, erreur = pcall(io.open, chemin, "w")
    if not ok_io or not fichier then
        ErrPrintf("%s", "AI_Index : impossible d'ecrire " .. tostring(chemin) .. " : " .. tostring(fichier or erreur))
        return
    end
    fichier:write('{"version":1,"plugin":' .. VERSION_PLUGIN .. ',"pools":[' .. table.concat(morceaux, ",") .. ']}')
    fichier:close()

    Printf("%s", "AI_Index : " .. table.concat(resume, " | "))
    Printf("%s", "AI_Index : fichier ecrit -> " .. tostring(chemin))

    if sans_numero > 0 then
        ErrPrintf("%s", "AI_Index : " .. sans_numero .. " objet(s) sans numero lisible. Proprietes du premier :")
        pcall(function() premier_sans_numero:Dump() end)
    end
end
