#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Extraction exhaustive des prospects CHR / Collectivités privées — Cafés Folliet
Couverture : Normandie (14, 27, 50, 61, 76) + Bretagne / Mayenne (22, 35, 53, 56)
Sources : API Recherche d'Entreprises (INSEE/SIRENE), OpenStreetMap (Overpass), BODACC (RJ/LJ)
Exclusion globale : Entrepreneurs individuels (nature_juridique 1xxx), secteur public (4xxx/7xxx),
gîtes/Airbnb/apparthôtels, restauration rapide, bars de nuit/bars à bière.
"""

import json
import math
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from datetime import datetime

USER_AGENT = "ProspectionCafeFolliet/14.1 (contact@cafes-folliet.com)"
DEPTS = ["14", "27", "50", "61", "76", "22", "35", "53", "56"]

# Codes NAF ciblés (55.20Z et 56.10C volontairement exclus)
CODES_NAF = [
    "55.10Z",  # Hôtels et hébergement similaire
    "56.30Z",  # Débits de boissons
    "56.10A",  # Restauration traditionnelle
    "10.71C",  # Boulangerie et boulangerie-pâtisserie
    "10.71D",  # Pâtisserie
    "87.10A",  # Hébergement médicalisé pour personnes âgées (EHPAD privés)
    "87.30A",  # Hébergement social pour personnes âgées
    "92.00Z",  # Casinos / jeux
    "93.21Z",  # Parcs d'attractions et parcs à thèmes
]

GROUPES_CHAINES_CHR = [
    "STARBUCKS", "COLUMBUS CAFE", "COSTA COFFEE",
    "PAUL ", "BRIOCHE DOREE", "BRIOCHE DORÉE", "LA MIE CALINE", "LA MIE CÂLINE",
    "MARIE BLACHERE", "MARIE BLACHÈRE", "ANGE ", "FEUILLETTE", "BOULANGERIE LOUISE",
    "HIPPOPOTAMUS", "BUFFALO GRILL", "COURTEPAILLE", "DEL ARTE", "FLUNCH", "AUTOGRILL",
    "LEON DE BRUXELLES", "LÉON DE BRUXELLES", "AU BUREAU", "BISTRO REGENT", "BISTRO RÉGENT",
    "LA BOUCHERIE", "LA PATATERIE", "MEMPHIS COFFEE", "PIZZA PAI", "PIZZA PAÏ"
]

MOTS_EXCLUSION_PUBLIC = [
    "mairie", "commune de", "ville de", "departement", "region ", "prefecture",
    "ministere", "etablissement public", "centre hospitalier", "chu ", "chru ",
    "crous", "sdis", "gendarmerie", "police nationale", "sodexo", "elior", "compass",
    "lycee public", "college public", "ecole publique", "ccas", "cias", "communaute de communes"
]

MOTS_EXCLUSION_GITES = [
    "gite", "gites", "chambre d hote", "chambres d hote", "chambre d hotes", "chambres d hotes",
    "maison d hote", "maisons d hote", "maison d hotes", "maisons d hotes",
    "table d hote", "tables d hote", "table d hotes", "tables d hotes",
    "bed and breakfast", "bed & breakfast", "airbnb", "abritel",
    "meuble de tourisme", "meubles de tourisme", "location saisonniere", "locations saisonnieres",
    "camping", "caravaning", "mobil home", "mobilhome", "yourte", "roulotte", "tiny house",
    "conciergerie", "lmnp"
]

INDICES_EXCLUSION_PARTICULIERS_HOTELS = [
    "bnb", "meuble ", "location", "locations", "locatif", "saisonnier", "saisonniere",
    "appart", "apparthotel", "appart hotel", "appartcity", "appart city",
    "residence", "pierre & vacances", "pierre et vacances", "odalys", "nemea",
    "village vacances", "maeva", "adagio", "citadines", "sejours & affaires", "zenitude",
    "chalet", "cabane", "insolite", "lodge", "studio", "villa ", "maison de vacances",
    "sci ", "sergic", "twenty campus", "studea", "nexity", "immobilier", "gestion locative",
    "domitys", "senioriales", "les jardins d arcadie"
]

MOTS_EXCLUSION_BARS_NUIT = [
    "discotheque", "boite de nuit", "night club", "nightclub", "club prive",
    "bar a biere", "bar a bieres", "craft beer", "biere artisanale", "v and b", "v&b",
    "cervoiserie", "bar dansant", "karaoke", "chicha", "shisha", "narguile",
    "kebab", "tacos", "burger king", "mcdonald", "kfc", "subway", "domino", "pizza hut",
    "o tacos", "quick ", "five guys", "poke bowl", "sushi shop"
]

VILLES_LITTORAL_GRANDES = {
    "rouen", "le havre", "caen", "cherbourg", "cherbourg en cotentin", "evreux", "dieppe",
    "deauville", "trouville sur mer", "honfleur", "cabourg", "granville", "etretat",
    "fecamp", "ouistreham", "courseulles sur mer", "arromanches", "bayeux", "lisieux",
    "alencon", "vernon", "louviers", "saint lo", "avranches", "coutances", "mont saint michel",
    "rennes", "saint malo", "dinard", "dinan", "saint brieuc", "lannion", "perros guirec",
    "paimpol", "vannes", "lorient", "carnac", "quiberon", "auray", "laval", "mayenne",
    "chateau gontier", "fougeres", "vitre", "redon", "cancale", "erquy", "pleneuf val andre"
}

EFFECTIF_MAP = {
    "NN": 0, "00": 0, "01": 1, "02": 4, "03": 7, "11": 15, "12": 30,
    "21": 75, "22": 150, "31": 225, "32": 350, "41": 750, "42": 1500
}


def norm(txt):
    s = unicodedata.normalize("NFD", str(txt or ""))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = re.sub(r"[-'’]", " ", s)
    return re.sub(r"\s+", " ", s).lower().strip()


def http_get_json(url, timeout=25, retries=3):
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8", errors="replace"))
        except Exception as e:
            if attempt == retries - 1:
                print(f"  [WARN] Erreur HTTP sur {url[:90]}... : {e}")
                return None
            time.sleep(1.5 * (attempt + 1))
    return None


def recuperer_procedures_bodacc():
    """Récupère les procédures collectives (RJ / LJ) récentes sur les 9 départements."""
    print("=== 1/3 BODACC (Procédures collectives RJ / LJ) ===")
    procedures = {}
    for dept in DEPTS:
        where = urllib.parse.quote(f'numerodepartement="{dept}" AND familleavis="collective"')
        url = (
            "https://bodacc-datadila.opendatasoft.com/api/explore/v2.1/catalog/datasets/"
            f"annonces-commerciales/records?where={where}&order_by=dateparution%20DESC&limit=100"
        )
        data = http_get_json(url, timeout=20, retries=2)
        if not data:
            continue
        for rec in data.get("results", []):
            registre = rec.get("registre") or []
            siren = ""
            for r in registre:
                digits = re.sub(r"\D", "", str(r))
                if len(digits) == 9:
                    siren = digits
                    break
            if not siren:
                continue
            jug = str(rec.get("jugement") or "") + " " + str(rec.get("typeavis_lib") or "")
            jug_n = norm(jug)
            proc = ""
            if "liquidation judiciaire" in jug_n:
                proc = "LJ"
            elif "redressement judiciaire" in jug_n:
                proc = "RJ"
            if proc and siren not in procedures:
                procedures[siren] = {
                    "procedure": proc,
                    "date": rec.get("dateparution") or "",
                    "detail": (rec.get("typeavis_lib") or "")[:120],
                }
        time.sleep(0.15)
    print(f"  -> {len(procedures)} SIREN en RJ/LJ détectés.")
    return procedures


def recuperer_osm_enrichissement():
    """Récupère les points OpenStreetMap utiles (tél, site, étoiles, chambres, terrasses, casernes)."""
    print("=== 2/3 OPENSTREETMAP (Enrichissement & Casernes) ===")
    # Bbox couvrant Normandie + Bretagne (22, 35, 56) + Mayenne (53)
    # Sud=47.2, Ouest=-3.8, Nord=50.1, Est=1.8
    grille = [
        (47.2, -3.8, 48.7, -1.0),
        (48.7, -3.8, 50.1, -1.0),
        (47.2, -1.0, 48.7, 1.8),
        (48.7, -1.0, 50.1, 1.8),
    ]
    osm_points = []
    casernes = []

    for idx, (s, w, n, e) in enumerate(grille, 1):
        query = f"""
        [out:json][timeout:45];
        (
          node["amenity"~"cafe|bar|restaurant|fire_station"]({s},{w},{n},{e});
          node["tourism"~"hotel|hostel|theme_park|zoo"]({s},{w},{n},{e});
          node["shop"="bakery"]({s},{w},{n},{e});
          way["amenity"="fire_station"]({s},{w},{n},{e});
          way["tourism"~"hotel|theme_park|zoo"]({s},{w},{n},{e});
        );
        out center tags;
        """
        url = "https://overpass-api.de/api/interpreter?data=" + urllib.parse.quote(query)
        data = http_get_json(url, timeout=50, retries=2)
        if not data:
            print(f"  [Zone {idx}/4] Overpass indisponible, poursuite sans cette zone.")
            continue
        for el in data.get("elements", []):
            tags = el.get("tags") or {}
            lat = el.get("lat") or (el.get("center") or {}).get("lat")
            lon = el.get("lon") or (el.get("center") or {}).get("lon")
            if not lat or not lon:
                continue
            nom = tags.get("name") or ""
            if tags.get("amenity") == "fire_station":
                casernes.append({
                    "id": f"OSM-FIRE-{el.get('id')}",
                    "nom": nom or "Caserne de pompiers",
                    "lat": float(lat),
                    "lon": float(lon),
                    "ville": tags.get("addr:city") or "",
                    "cp": tags.get("addr:postcode") or "",
                    "tel": tags.get("phone") or tags.get("contact:phone") or "",
                })
                continue
            if not nom:
                continue
            stars_raw = str(tags.get("stars") or "")
            m_st = re.search(r"([1-5])", stars_raw)
            rooms_raw = str(tags.get("rooms") or "")
            m_rm = re.search(r"(\d+)", rooms_raw)
            osm_points.append({
                "nom_norm": norm(nom),
                "lat": float(lat),
                "lon": float(lon),
                "tel": tags.get("phone") or tags.get("contact:phone") or "",
                "site": tags.get("website") or tags.get("contact:website") or "",
                "terrasse": tags.get("outdoor_seating") in ("yes", "terrace", "garden"),
                "etoiles": int(m_st.group(1)) if m_st else 0,
                "chambres": int(m_rm.group(1)) if m_rm else 0,
                "tourism": tags.get("tourism") or "",
            })
        time.sleep(1.0)

    print(f"  -> {len(osm_points)} points OSM & {len(casernes)} casernes récupérés.")
    return osm_points, casernes


def indexer_osm(osm_points):
    grid = {}
    for pt in osm_points:
        key = (round(pt["lat"], 2), round(pt["lon"], 2))
        grid.setdefault(key, []).append(pt)
    return grid


def trouver_match_osm(lat, lon, nom_norm, osm_grid):
    cx, cy = round(lat, 2), round(lon, 2)
    best = None
    best_dist = 0.0012  # ~120 m
    for dx in (-0.01, 0, 0.01):
        for dy in (-0.01, 0, 0.01):
            for pt in osm_grid.get((round(cx + dx, 2), round(cy + dy, 2)), []):
                d = math.hypot(lat - pt["lat"], lon - pt["lon"])
                if d < best_dist:
                    if pt["nom_norm"] and (pt["nom_norm"] in nom_norm or nom_norm in pt["nom_norm"] or d < 0.00035):
                        best = pt
                        best_dist = d
    return best


def determiner_categorie(naf, nom_norm):
    if naf == "55.10Z":
        return "Hôtels"
    if naf == "56.30Z":
        if any(k in nom_norm for k in ("brasserie", "bistrot", "bistro", "cafe restaurant", "comptoir")):
            return "Brasserie ou Café-Restaurant"
        return "Bar / Café"
    if naf == "56.10A":
        if any(k in nom_norm for k in ("brasserie", "bistrot", "bistro", "cafe", "salon de the")):
            return "Brasserie ou Café-Restaurant"
        return "Restaurant"
    if naf in ("10.71C", "10.71D"):
        return "Boulangerie"
    if naf in ("87.10A", "87.30A"):
        return "EHPAD / Hôpital / Clinique"
    if naf == "92.00Z":
        return "Casino"
    if naf == "93.21Z":
        return "Parcs, Zoos & Loisirs"
    return "Restaurant"


def estimer_volume_et_scores(cat, eff, chambres, etoiles, nom_norm, ville_norm, flags, proc):
    # Estimation réaliste du volume café (kg/an)
    if cat == "Hôtels":
        ch = chambres or (max(15, eff * 4) if eff else 25)
        kg = int(round(ch * (3.2 if etoiles >= 4 else 2.8)))
        if flags["hotel_resto"]:
            kg += 65
    elif cat == "Bar / Café":
        kg = 140 + eff * 35
    elif cat == "Brasserie ou Café-Restaurant":
        kg = 160 + eff * 30
    elif cat == "Boulangerie":
        kg = 40 + eff * 12
    elif cat == "Restaurant":
        kg = 85 + eff * 12
    elif cat == "EHPAD / Hôpital / Clinique":
        kg = 120 + eff * 3
    elif cat == "Casino":
        kg = 450
    elif cat == "Parcs, Zoos & Loisirs":
        kg = 280
    elif cat == "Caserne de pompiers":
        kg = 90
    else:
        kg = 80

    kg = max(25, min(2500, kg))

    # Score Café / 100
    pts_vol = 65 if kg >= 500 else (48 if kg >= 300 else (32 if kg >= 180 else (18 if kg >= 100 else 8)))
    pts_hotel = (60 if chambres >= 80 else (48 if chambres >= 50 else (38 if chambres > 30 else 0))) if cat == "Hôtels" else 0
    score = max(pts_vol, pts_hotel)

    if ville_norm in VILLES_LITTORAL_GRANDES:
        score += 10
    if flags["terrasse_cc"]:
        score += 8
    if flags["hotel_resto"]:
        score += 8
    if flags["est_chaine"]:
        score -= 10
    if proc in ("RJ", "LJ"):
        score = min(15, score - 50)
    score = max(0, min(100, int(round(score))))

    # Score Fresh & Shake / 100
    est_fs = False
    score_fs = 15
    if cat in ("Parcs, Zoos & Loisirs", "Casino"):
        est_fs = True
        score_fs = 85
    elif any(k in nom_norm for k in ("bowling", "laser", "trampoline", "centre commercial", "galerie", "plage", "glacier", "creperie", "salon de the")):
        est_fs = True
        score_fs = 78
    elif ville_norm in VILLES_LITTORAL_GRANDES and cat in ("Bar / Café", "Brasserie ou Café-Restaurant", "Boulangerie"):
        est_fs = True
        score_fs = 62 + (12 if flags["terrasse_cc"] else 0)

    if proc in ("RJ", "LJ"):
        score_fs = min(15, score_fs - 50)
    flags["fresh_shake"] = est_fs

    return kg, score, max(0, min(100, int(round(score_fs))))


def extraire_insee(osm_grid, procedures):
    print("=== 3/3 API INSEE / SIRENE (9 départements, hors EI) ===")
    prospects = {}
    for dept in DEPTS:
        nb_dept = 0
        for naf in CODES_NAF:
            page = 1
            while True:
                url = (
                    "https://recherche-entreprises.api.gouv.fr/search?"
                    f"activite_principale={naf}&departement={dept}&etat_administratif=A&per_page=25&page={page}"
                )
                data = http_get_json(url, timeout=25, retries=3)
                if not data:
                    break
                results = data.get("results") or []
                if not results:
                    break

                for ent in results:
                    # Exclusion GLOBALE des entrepreneurs individuels / auto-entrepreneurs / micro-entreprises (1xxx)
                    # ainsi que des groupements sans personnalité morale (2xxx) et du secteur public (4xxx, 7xxx)
                    nj = str(ent.get("nature_juridique") or "").strip()
                    if not nj or nj.startswith(("1", "2", "4", "7")):
                        continue

                    nom_jur = (ent.get("nom_complet") or "").strip()
                    siren = str(ent.get("siren") or "")
                    tranche = str(ent.get("tranche_effectif_salarie") or "NN")
                    eff = EFFECTIF_MAP.get(tranche, 0)

                    dirigeant = ""
                    dirs = ent.get("dirigeants") or []
                    if dirs:
                        d0 = dirs[0]
                        dirigeant = f"{d0.get('prenoms', '')} {d0.get('nom', '')}".strip()

                    etabs = ent.get("matching_etablissements") or []
                    if not etabs and ent.get("siege"):
                        etabs = [ent["siege"]]

                    for et in etabs:
                        if et.get("etat_administratif") not in (None, "A"):
                            continue
                        siret = str(et.get("siret") or "")
                        if not siret or siret in prospects:
                            continue
                        cp = str(et.get("code_postal") or "")
                        if not cp.startswith(dept):
                            continue
                        lat = et.get("latitude")
                        lon = et.get("longitude")
                        if not lat or not lon:
                            continue
                        try:
                            lat_f, lon_f = float(lat), float(lon)
                        except ValueError:
                            continue

                        enseignes = et.get("liste_enseignes") or []
                        nom_comm = (enseignes[0] if enseignes else "") or et.get("nom_commercial") or nom_jur
                        nom_comm = nom_comm.strip()
                        txt_full = norm(f"{nom_comm} {nom_jur}")

                        if any(m in txt_full for m in ("auto entrepreneur", "autoentrepreneur", "micro entreprise", "microentreprise", "entreprise individuelle")):
                            continue
                        if any(m in txt_full for m in MOTS_EXCLUSION_PUBLIC):
                            continue
                        if any(m in txt_full for m in MOTS_EXCLUSION_GITES):
                            continue
                        if any(m in txt_full for m in MOTS_EXCLUSION_BARS_NUIT):
                            continue

                        cat = determiner_categorie(naf, txt_full)

                        # Filtre strict Hôtels : exclure SCI, apparthôtels, résidences et structures sans salarié
                        if cat == "Hôtels":
                            if nj.startswith("65"):
                                continue
                            if any(m in txt_full for m in INDICES_EXCLUSION_PARTICULIERS_HOTELS):
                                continue
                            if eff == 0 and "hotel" not in txt_full and "auberge" not in txt_full:
                                continue

                        osm = trouver_match_osm(lat_f, lon_f, norm(nom_comm), osm_grid)
                        chambres = osm["chambres"] if osm else 0
                        etoiles = osm["etoiles"] if osm else 0
                        if not etoiles and cat == "Hôtels":
                            m_st = re.search(r"([1-5])\s*(?:etoile|\*)", txt_full)
                            if m_st:
                                etoiles = int(m_st.group(1))

                        est_chaine = (cat != "Hôtels") and any(g in f"{nom_comm} {nom_jur}".upper() for g in GROUPES_CHAINES_CHR)
                        flags = {
                            "terrasse_cc": bool((osm and osm["terrasse"]) or "terrasse" in txt_full or "centre commercial" in txt_full),
                            "hotel_resto": bool(cat == "Hôtels" and any(k in txt_full for k in ("restaurant", "brasserie", "table", "logis"))),
                            "ouvert_7j": False,
                            "contrat_libre": False,
                            "contrat_bloque": False,
                            "fresh_shake": False,
                            "est_chaine": est_chaine,
                            "maitre_restaurateur": "maitre restaurateur" in txt_full,
                            "routier": "routier" in txt_full or "relais" in txt_full,
                            "michelin": False,
                            "gault_millau": False,
                            "routard": False,
                        }

                        proc_info = procedures.get(siren, {})
                        proc = proc_info.get("procedure", "")
                        ville = (et.get("libelle_commune") or "").strip()
                        kg, score, score_fs = estimer_volume_et_scores(
                            cat, eff, chambres, etoiles, txt_full, norm(ville), flags, proc
                        )

                        prospects[siret] = {
                            "siret": siret,
                            "nom": nom_comm,
                            "nom_juridique": nom_jur if nom_jur.upper() != nom_comm.upper() else "",
                            "categorie": cat,
                            "dept": dept,
                            "cp": cp,
                            "ville": ville,
                            "adresse": (et.get("geo_adresse") or et.get("adresse") or "").strip(),
                            "lat": round(lat_f, 6),
                            "lon": round(lon_f, 6),
                            "kg_estimes": kg,
                            "nb_chambres": chambres,
                            "etoiles": etoiles,
                            "score": score,
                            "score_fs": score_fs,
                            "tel": osm["tel"] if osm else "",
                            "site": osm["site"] if osm else "",
                            "dirigeant": dirigeant,
                            "procedure": proc,
                            "procedure_date": proc_info.get("date", ""),
                            "procedure_detail": proc_info.get("detail", ""),
                            "flags": flags,
                        }
                        nb_dept += 1

                total_pages = int(data.get("total_pages") or 1)
                if page >= total_pages or page >= 400:
                    break
                page += 1
                time.sleep(0.16)  # Respect limite 7 req/s API État
        print(f"  -> Dept {dept} : {nb_dept} prospects retenus.")
    return prospects


def ajouter_casernes(prospects, casernes):
    nb = 0
    for c in casernes:
        cp = str(c.get("cp") or "")
        dept = cp[:2] if len(cp) >= 2 and cp[:2] in DEPTS else ""
        if not dept:
            continue
        ref = c["id"]
        if ref in prospects:
            continue
        prospects[ref] = {
            "siret": ref,
            "nom": c["nom"],
            "nom_juridique": "Amicale / Foyer Sapeurs-Pompiers",
            "categorie": "Caserne de pompiers",
            "dept": dept,
            "cp": cp,
            "ville": c["ville"],
            "adresse": f"{cp} {c['ville']}".strip(),
            "lat": round(c["lat"], 6),
            "lon": round(c["lon"], 6),
            "kg_estimes": 90,
            "nb_chambres": 0,
            "etoiles": 0,
            "score": 45,
            "score_fs": 10,
            "tel": c["tel"],
            "site": "",
            "dirigeant": "",
            "procedure": "",
            "procedure_date": "",
            "procedure_detail": "",
            "flags": {
                "terrasse_cc": False, "hotel_resto": False, "ouvert_7j": True,
                "contrat_libre": True, "contrat_bloque": False, "fresh_shake": False,
                "est_chaine": False, "maitre_restaurateur": False, "routier": False,
                "michelin": False, "gault_millau": False, "routard": False,
            },
        }
        nb += 1
    print(f"  -> {nb} casernes de pompiers ajoutées.")


def main():
    t0 = time.time()
    procedures = recuperer_procedures_bodacc()
    osm_points, casernes = recuperer_osm_enrichissement()
    osm_grid = indexer_osm(osm_points)
    prospects = extraire_insee(osm_grid, procedures)
    ajouter_casernes(prospects, casernes)

    liste = sorted(prospects.values(), key=lambda x: (-x["score"], -x["kg_estimes"]))
    sortie = {
        "updated_at": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "count": len(liste),
        "depts": DEPTS,
        "prospects": liste,
    }
    with open("prospects.json", "w", encoding="utf-8") as f:
        json.dump(sortie, f, ensure_ascii=False, separators=(",", ":"))

    print(f"=== TERMINÉ : {len(liste)} prospects écrits dans prospects.json en {int(time.time() - t0)}s ===")


if __name__ == "__main__":
    main()