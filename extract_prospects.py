#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Extraction exhaustive des prospects CHR / Collectivités privées — Cafés Folliet
Couverture (27 départements) :
  - Normandie : 14, 27, 50, 61, 76
  - Bretagne / Mayenne : 22, 35, 53, 56
  - Hauts-de-France : 02, 59, 60, 62, 80
  - Île-de-France : 75, 77, 78, 91, 92, 93, 94, 95
  - Grand Est : 54, 55, 57, 67, 68

Sources : API Recherche d'Entreprises (INSEE/SIRENE + Finances CA), OpenStreetMap (Overpass), BODACC (RJ/LJ)
Sortie : 1 fichier JSON par département dans data/<dept>.json + data/index.json
Exclusion globale : Entrepreneurs individuels / auto-entrepreneurs / micro-entreprises (1xxx, 2xxx),
secteur public (4xxx/7xxx), gîtes/Airbnb/apparthôtels, restauration rapide, bars de nuit/bars à bière.
"""

import json
import math
import os
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from datetime import datetime

USER_AGENT = "ProspectionCafeFolliet/15.0 (contact@cafes-folliet.com)"

DEPTS = [
    # Normandie
    "14", "27", "50", "61", "76",
    # Bretagne / Mayenne
    "22", "35", "53", "56",
    # Hauts-de-France
    "02", "59", "60", "62", "80",
    # Île-de-France
    "75", "77", "78", "91", "92", "93", "94", "95",
    # Grand Est (Est)
    "54", "55", "57", "67", "68",
]

# Centres approximatifs des 27 départements (fallback si adresse ZAC/CC non géocodée)
CENTRES_DEPTS = {
    "14": (49.1829, -0.3707), "27": (49.0270, 1.1508), "50": (49.1167, -1.0833),
    "61": (48.4329, 0.0913),  "76": (49.4432, 1.0999), "22": (48.5141, -2.7658),
    "35": (48.1173, -1.6778), "53": (48.0706, -0.7734), "56": (47.6582, -2.7608),
    "02": (49.5641, 3.6244),  "59": (50.6292, 3.0573), "60": (49.4295, 2.0807),
    "62": (50.2910, 2.7775),  "80": (49.8941, 2.2958), "75": (48.8566, 2.3522),
    "77": (48.5396, 2.6526),  "78": (48.8049, 2.1204), "91": (48.6298, 2.4418),
    "92": (48.8924, 2.2069),  "93": (48.9066, 2.4488), "94": (48.7904, 2.4556),
    "95": (49.0389, 2.0781),  "54": (48.6921, 6.1844), "55": (48.7735, 5.1603),
    "57": (49.1193, 6.1757),  "67": (48.5734, 7.7521), "68": (47.7508, 7.3359),
}

# Codes NAF ciblés (strictement CHR / points de restauration / collectivités privées)
# Ajout de 56.10B (Cafétérias / brasseries de galerie) et 47.24Z (Boulangeries-pâtisseries de détail / galerie)
CODES_NAF = [
    "55.10Z",  # Hôtels et hébergement similaire
    "56.30Z",  # Débits de boissons
    "56.10A",  # Restauration traditionnelle
    "56.10B",  # Cafétérias et autres libres-services (centres commerciaux)
    "10.71C",  # Boulangerie et boulangerie-pâtisserie
    "10.71D",  # Pâtisserie
    "47.24Z",  # Commerce de détail de pain, pâtisserie et confiserie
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
    "o tacos", "quick ", "five guys", "poke bowl", "sushi shop", "confiserie", "chocolatier",
    "leonidas", "jeff de bruges", "de neuville"
]

VILLES_LITTORAL_GRANDES = {
    # Normandie / Bretagne / Mayenne
    "rouen", "le havre", "caen", "cherbourg", "cherbourg en cotentin", "evreux", "dieppe",
    "deauville", "trouville sur mer", "honfleur", "cabourg", "granville", "etretat",
    "fecamp", "ouistreham", "courseulles sur mer", "arromanches", "bayeux", "lisieux",
    "alencon", "vernon", "louviers", "saint lo", "avranches", "coutances", "mont saint michel",
    "tourville la riviere", "barentin", "mondeville", "herouville saint clair",
    "rennes", "saint malo", "dinard", "dinan", "saint brieuc", "lannion", "perros guirec",
    "paimpol", "vannes", "lorient", "carnac", "quiberon", "auray", "laval", "mayenne",
    "chateau gontier", "fougeres", "vitre", "redon", "cancale", "erquy", "pleneuf val andre",
    # Hauts-de-France
    "lille", "roubaix", "tourcoing", "dunkerque", "valenciennes", "douai", "cambrai", "maubeuge",
    "amiens", "abbeville", "arras", "calais", "boulogne sur mer", "le touquet paris plage", "lens", "bethune",
    "beauvais", "compiegne", "creil", "senlis", "chantilly", "saint quentin", "laon", "soissons",
    # Île-de-France
    "paris", "boulogne billancourt", "neuilly sur seine", "levallois perret", "issy les moulineaux",
    "courbevoie", "nanterre", "versailles", "saint germain en laye", "velizy villacoublay",
    "saint denis", "montreuil", "creteil", "vincennes", "meaux", "fontainebleau", "melun",
    "evry courcouronnes", "massy", "cergy", "argenteuil", "enghien les bains", "roissy en france",
    # Grand Est
    "strasbourg", "colmar", "mulhouse", "haguenau", "selestat", "obernai",
    "metz", "thionville", "forbach", "sarreguemines", "nancy", "luneville", "toul", "verdun", "bar le duc"
}

EFFECTIF_MAP = {
    "NN": 0, "00": 0, "01": 1, "02": 4, "03": 7, "11": 15, "12": 30,
    "21": 75, "22": 150, "31": 225, "32": 350, "41": 750, "42": 1500
}

# Ratios calibrables kg de café / an par tranche de 1 000 € de CA public
RATIOS_KG_PAR_KEUR_CA = {
    "Bar / Café": 0.85,
    "Brasserie ou Café-Restaurant": 0.62,
    "Restaurant": 0.28,
    "Hôtels": 0.34,
    "Boulangerie": 0.16,
    "EHPAD / Hôpital / Clinique": 0.12,
    "Casino": 0.18,
    "Parcs, Zoos & Loisirs": 0.22,
}

_GEO_CACHE = {}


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


def geocoder_adresse_fallback(adresse, cp, ville, dept):
    """Repêche les établissements (ex. ZAC / centres commerciaux) sans GPS dans SIRENE."""
    cle = f"{cp}|{norm(ville)}|{norm(adresse)[:40]}"
    if cle in _GEO_CACHE:
        return _GEO_CACHE[cle]
    q = " ".join(x for x in (adresse, cp, ville) if x).strip()
    if q and len(_GEO_CACHE) < 1200:
        url = f"https://api-adresse.data.gouv.fr/search/?q={urllib.parse.quote(q)}&limit=1"
        if cp and len(cp) == 5:
            url += f"&postcode={urllib.parse.quote(cp)}"
        data = http_get_json(url, timeout=10, retries=1)
        if data and data.get("features"):
            coords = data["features"][0].get("geometry", {}).get("coordinates")
            if coords and len(coords) == 2:
                res = (float(coords[1]), float(coords[0]))
                _GEO_CACHE[cle] = res
                return res
    res = CENTRES_DEPTS.get(dept)
    _GEO_CACHE[cle] = res
    return res


def extraire_ca_public(ent):
    """Extrait le chiffre d'affaires public le plus récent depuis le champ finances de l'API INSEE."""
    fin = ent.get("finances")
    if not isinstance(fin, dict) or not fin:
        return 0
    for annee in sorted(fin.keys(), reverse=True):
        bloc = fin.get(annee)
        if isinstance(bloc, dict):
            ca = bloc.get("ca")
            if isinstance(ca, (int, float)) and ca > 0:
                return int(ca)
    return 0


def recuperer_procedures_bodacc():
    """Récupère les procédures collectives (RJ / LJ) récentes sur les 27 départements."""
    print(f"=== 1/3 BODACC (Procédures collectives RJ / LJ sur {len(DEPTS)} depts) ===")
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
        time.sleep(0.12)
    print(f"  -> {len(procedures)} SIREN en RJ/LJ détectés.")
    return procedures


def recuperer_osm_enrichissement():
    """
    Récupère les points OpenStreetMap strictement CHR (cafés, bars, restaurants, hôtels, boulangeries)
    et casernes sur nos 5 grandes zones (Normandie, Bretagne/Mayenne, HDF, IDF, Grand Est).
    Sert à la fois à enrichir l'INSEE et à repêcher les enseignes de centres commerciaux absentes de l'INSEE.
    """
    print("=== 2/3 OPENSTREETMAP (Enrichissement CHR, Centres Commerciaux & Casernes) ===")
    grille = [
        # Bretagne / Mayenne / Basse-Normandie
        (47.2, -3.8, 48.7, -1.0),
        (48.7, -3.8, 50.1, -1.0),
        # Haute-Normandie / Orne / Eure
        (48.1, -1.0, 50.1, 1.8),
        # Île-de-France
        (48.1, 1.4, 49.3, 3.6),
        # Hauts-de-France
        (49.1, 1.5, 51.1, 4.3),
        # Lorraine / Alsace (54, 55, 57, 67, 68)
        (47.4, 4.9, 49.6, 8.3),
    ]
    osm_points = []
    casernes = []
    vus_osm = set()

    for idx, (s, w, n, e) in enumerate(grille, 1):
        query = f"""
        [out:json][timeout:50];
        (
          node["amenity"~"cafe|bar|restaurant|fire_station"]({s},{w},{n},{e});
          node["tourism"~"hotel|theme_park|zoo"]({s},{w},{n},{e});
          node["shop"="bakery"]({s},{w},{n},{e});
          way["amenity"~"cafe|bar|restaurant|fire_station"]({s},{w},{n},{e});
          way["tourism"~"hotel|theme_park|zoo"]({s},{w},{n},{e});
        );
        out center tags;
        """
        url = "https://overpass-api.de/api/interpreter?data=" + urllib.parse.quote(query)
        data = http_get_json(url, timeout=55, retries=2)
        if not data:
            print(f"  [Zone {idx}/{len(grille)}] Overpass indisponible, poursuite sans cette zone.")
            continue
        for el in data.get("elements", []):
            oid = f"{el.get('type','n')}-{el.get('id')}"
            if oid in vus_osm:
                continue
            vus_osm.add(oid)
            tags = el.get("tags") or {}
            lat = el.get("lat") or (el.get("center") or {}).get("lat")
            lon = el.get("lon") or (el.get("center") or {}).get("lon")
            if not lat or not lon:
                continue
            nom = (tags.get("name") or "").strip()
            cp = (tags.get("addr:postcode") or "").strip()
            ville = (tags.get("addr:city") or "").strip()
            rue = " ".join(x for x in (tags.get("addr:housenumber"), tags.get("addr:street")) if x).strip()

            if tags.get("amenity") == "fire_station":
                casernes.append({
                    "id": f"OSM-FIRE-{el.get('id')}",
                    "nom": nom or "Caserne de pompiers",
                    "lat": float(lat),
                    "lon": float(lon),
                    "ville": ville,
                    "cp": cp,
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
                "id": f"OSM-{el.get('id')}",
                "nom": nom,
                "nom_norm": norm(nom),
                "lat": float(lat),
                "lon": float(lon),
                "cp": cp,
                "ville": ville,
                "adresse": " ".join(x for x in (rue, cp, ville) if x).strip(),
                "amenity": tags.get("amenity") or "",
                "shop": tags.get("shop") or "",
                "tourism": tags.get("tourism") or "",
                "tel": tags.get("phone") or tags.get("contact:phone") or "",
                "site": tags.get("website") or tags.get("contact:website") or "",
                "terrasse": tags.get("outdoor_seating") in ("yes", "terrace", "garden"),
                "etoiles": int(m_st.group(1)) if m_st else 0,
                "chambres": int(m_rm.group(1)) if m_rm else 0,
                "matched": False,
            })
        time.sleep(1.2)

    print(f"  -> {len(osm_points)} points OSM CHR & {len(casernes)} casernes récupérés.")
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
                    if pt["nom_norm"] and (pt["nom_norm"] in nom_norm or nom_norm in pt["nom_norm"] or d < 0.0004):
                        best = pt
                        best_dist = d
    if best:
        best["matched"] = True
    return best


def determiner_categorie(naf, nom_norm):
    if naf == "55.10Z":
        return "Hôtels"
    if naf == "56.30Z":
        if any(k in nom_norm for k in ("brasserie", "bistrot", "bistro", "cafe restaurant", "comptoir")):
            return "Brasserie ou Café-Restaurant"
        return "Bar / Café"
    if naf in ("56.10A", "56.10B"):
        if any(k in nom_norm for k in ("brasserie", "bistrot", "bistro", "cafe", "cafeteria", "salon de the")):
            return "Brasserie ou Café-Restaurant"
        return "Restaurant"
    if naf in ("10.71C", "10.71D", "47.24Z"):
        return "Boulangerie"
    if naf in ("87.10A", "87.30A"):
        return "EHPAD / Hôpital / Clinique"
    if naf == "92.00Z":
        return "Casino"
    if naf == "93.21Z":
        return "Parcs, Zoos & Loisirs"
    return "Restaurant"


def estimer_volume_et_scores(cat, eff, chambres, etoiles, nom_norm, ville_norm, flags, proc, ca_public=0):
    kg_source = "EST"
    if ca_public and ca_public >= 30000 and cat in RATIOS_KG_PAR_KEUR_CA:
        kg = int(round((ca_public / 1000.0) * RATIOS_KG_PAR_KEUR_CA[cat]))
        kg_source = "CA"
    else:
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

    return kg, kg_source, score, max(0, min(100, int(round(score_fs))))


def est_exclu_texte(txt_full, cat):
    if any(m in txt_full for m in ("auto entrepreneur", "autoentrepreneur", "micro entreprise", "microentreprise", "entreprise individuelle")):
        return True
    if any(m in txt_full for m in MOTS_EXCLUSION_PUBLIC):
        return True
    if any(m in txt_full for m in MOTS_EXCLUSION_GITES):
        return True
    if any(m in txt_full for m in MOTS_EXCLUSION_BARS_NUIT):
        return True
    if cat == "Hôtels" and any(m in txt_full for m in INDICES_EXCLUSION_PARTICULIERS_HOTELS):
        return True
    return False


def extraire_insee(osm_grid, procedures):
    print(f"=== 3/3 API INSEE / SIRENE ({len(DEPTS)} départements, hors EI/micro) ===")
    prospects_par_dept = {d: {} for d in DEPTS}
    coords_insee_par_dept = {d: set() for d in DEPTS}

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
                    # Exclusion GLOBALE des EI / auto-entrepreneurs / micro-entreprises (1xxx),
                    # groupements sans personnalité morale (2xxx) et secteur public (4xxx, 7xxx)
                    nj = str(ent.get("nature_juridique") or "").strip()
                    if not nj or nj.startswith(("1", "2", "4", "7")):
                        continue

                    nom_jur = (ent.get("nom_complet") or "").strip()
                    siren = str(ent.get("siren") or "")
                    tranche = str(ent.get("tranche_effectif_salarie") or "NN")
                    eff = EFFECTIF_MAP.get(tranche, 0)
                    ca_public = extraire_ca_public(ent)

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
                        if not siret or siret in prospects_par_dept[dept]:
                            continue
                        cp = str(et.get("code_postal") or "")
                        if not cp.startswith(dept):
                            continue

                        enseignes = et.get("liste_enseignes") or []
                        nom_comm = (enseignes[0] if enseignes else "") or et.get("nom_commercial") or nom_jur
                        nom_comm = nom_comm.strip()
                        txt_full = norm(f"{nom_comm} {nom_jur}")
                        cat = determiner_categorie(naf, txt_full)

                        if est_exclu_texte(txt_full, cat):
                            continue
                        if cat == "Hôtels":
                            if nj.startswith("65"):
                                continue
                            if eff == 0 and "hotel" not in txt_full and "auberge" not in txt_full:
                                continue

                        ville = (et.get("libelle_commune") or "").strip()
                        adresse = (et.get("geo_adresse") or et.get("adresse") or "").strip()
                        lat = et.get("latitude")
                        lon = et.get("longitude")
                        lat_f, lon_f = None, None
                        if lat and lon:
                            try:
                                lat_f, lon_f = float(lat), float(lon)
                            except ValueError:
                                lat_f, lon_f = None, None
                        if lat_f is None or lon_f is None:
                            fb = geocoder_adresse_fallback(adresse, cp, ville, dept)
                            if not fb:
                                continue
                            lat_f, lon_f = fb

                        osm = trouver_match_osm(lat_f, lon_f, norm(nom_comm), osm_grid)
                        chambres = osm["chambres"] if osm else 0
                        etoiles = osm["etoiles"] if osm else 0
                        if not etoiles and cat == "Hôtels":
                            m_st = re.search(r"([1-5])\s*(?:etoile|\*)", txt_full)
                            if m_st:
                                etoiles = int(m_st.group(1))

                        est_cc = any(k in norm(f"{adresse} {nom_comm}") for k in ("centre commercial", "galerie", "zac ", "carrefour", "auchan", "leclerc", "cora", "hyper u", "super u", "clos aux antes"))
                        est_chaine = (cat != "Hôtels") and any(g in f"{nom_comm} {nom_jur}".upper() for g in GROUPES_CHAINES_CHR)
                        flags = {
                            "terrasse_cc": bool((osm and osm["terrasse"]) or "terrasse" in txt_full or est_cc),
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
                        kg, kg_source, score, score_fs = estimer_volume_et_scores(
                            cat, eff, chambres, etoiles, txt_full, norm(ville), flags, proc, ca_public=ca_public
                        )

                        prospects_par_dept[dept][siret] = {
                            "siret": siret,
                            "nom": nom_comm,
                            "nom_juridique": nom_jur if nom_jur.upper() != nom_comm.upper() else "",
                            "categorie": cat,
                            "dept": dept,
                            "cp": cp,
                            "ville": ville,
                            "adresse": adresse,
                            "lat": round(lat_f, 6),
                            "lon": round(lon_f, 6),
                            "kg_estimes": kg,
                            "kg_source": kg_source,
                            "ca_public": ca_public,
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
                        coords_insee_par_dept[dept].add((round(lat_f, 3), round(lon_f, 3)))
                        nb_dept += 1

                total_pages = int(data.get("total_pages") or 1)
                if page >= total_pages or page >= 350:
                    break
                page += 1
                time.sleep(0.15)
        print(f"  -> Dept {dept} : {nb_dept} prospects INSEE retenus.")
    return prospects_par_dept, coords_insee_par_dept


def ajouter_osm_manquants(prospects_par_dept, coords_insee_par_dept, osm_points):
    """
    Repêche les bars, cafés, brasseries, restaurants et boulangeries présents sur OpenStreetMap
    (notamment dans les centres commerciaux comme Les Camélias) mais non trouvés dans l'INSEE.
    """
    nb = 0
    for pt in osm_points:
        if pt.get("matched"):
            continue
        cp = str(pt.get("cp") or "")
        dept = cp[:2] if len(cp) >= 2 and cp[:2] in prospects_par_dept else ""
        if not dept:
            continue

        # Vérifie qu'il n'y a pas déjà un point INSEE collé au même endroit (~100m)
        if (round(pt["lat"], 3), round(pt["lon"], 3)) in coords_insee_par_dept[dept]:
            continue

        am, sh, to = pt.get("amenity", ""), pt.get("shop", ""), pt.get("tourism", "")
        nom_norm = pt["nom_norm"]
        if to == "hotel":
            cat = "Hôtels"
        elif to in ("theme_park", "zoo"):
            cat = "Parcs, Zoos & Loisirs"
        elif sh == "bakery":
            cat = "Boulangerie"
        elif am in ("cafe", "bar"):
            cat = "Brasserie ou Café-Restaurant" if any(k in nom_norm for k in ("brasserie", "bistrot", "bistro", "restaurant")) else "Bar / Café"
        elif am == "restaurant":
            cat = "Brasserie ou Café-Restaurant" if any(k in nom_norm for k in ("brasserie", "bistrot", "bistro", "cafe")) else "Restaurant"
        else:
            continue

        if est_exclu_texte(nom_norm, cat):
            continue

        est_chaine = (cat != "Hôtels") and any(g in pt["nom"].upper() for g in GROUPES_CHAINES_CHR)
        flags = {
            "terrasse_cc": bool(pt["terrasse"] or "centre commercial" in norm(pt["adresse"])),
            "hotel_resto": bool(cat == "Hôtels" and any(k in nom_norm for k in ("restaurant", "brasserie", "logis"))),
            "ouvert_7j": False, "contrat_libre": False, "contrat_bloque": False,
            "fresh_shake": False, "est_chaine": est_chaine,
            "maitre_restaurateur": False, "routier": "routier" in nom_norm or "relais" in nom_norm,
            "michelin": False, "gault_millau": False, "routard": False,
        }
        kg, kg_source, score, score_fs = estimer_volume_et_scores(
            cat, 3, pt["chambres"], pt["etoiles"], nom_norm, norm(pt["ville"]), flags, "", ca_public=0
        )
        ref = pt["id"]
        if ref in prospects_par_dept[dept]:
            continue
        prospects_par_dept[dept][ref] = {
            "siret": ref,
            "nom": pt["nom"],
            "nom_juridique": "Repêché OpenStreetMap (Enseigne)",
            "categorie": cat,
            "dept": dept,
            "cp": cp,
            "ville": pt["ville"],
            "adresse": pt["adresse"],
            "lat": round(pt["lat"], 6),
            "lon": round(pt["lon"], 6),
            "kg_estimes": kg,
            "kg_source": kg_source,
            "ca_public": 0,
            "nb_chambres": pt["chambres"],
            "etoiles": pt["etoiles"],
            "score": score,
            "score_fs": score_fs,
            "tel": pt["tel"],
            "site": pt["site"],
            "dirigeant": "",
            "procedure": "",
            "procedure_date": "",
            "procedure_detail": "",
            "flags": flags,
        }
        nb += 1
    print(f"  -> {nb} établissements CHR OpenStreetMap (galeries/enseignes) repêchés.")


def ajouter_casernes(prospects_par_dept, casernes):
    nb = 0
    for c in casernes:
        cp = str(c.get("cp") or "")
        dept = cp[:2] if len(cp) >= 2 and cp[:2] in prospects_par_dept else ""
        if not dept:
            continue
        ref = c["id"]
        if ref in prospects_par_dept[dept]:
            continue
        prospects_par_dept[dept][ref] = {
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
            "kg_source": "EST",
            "ca_public": 0,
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
    prospects_par_dept, coords_insee_par_dept = extraire_insee(osm_grid, procedures)
    ajouter_osm_manquants(prospects_par_dept, coords_insee_par_dept, osm_points)
    ajouter_casernes(prospects_par_dept, casernes)

    os.makedirs("data", exist_ok=True)
    updated_at = datetime.now().strftime("%d/%m/%Y %H:%M")
    counts = {}
    total = 0

    for dept in DEPTS:
        liste = sorted(prospects_par_dept[dept].values(), key=lambda x: (-x["score"], -x["kg_estimes"]))
        counts[dept] = len(liste)
        total += len(liste)
        payload = {
            "updated_at": updated_at,
            "dept": dept,
            "count": len(liste),
            "prospects": liste,
        }
        with open(os.path.join("data", f"{dept}.json"), "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))

    manifest = {
        "updated_at": updated_at,
        "total": total,
        "depts": DEPTS,
        "counts": counts,
    }
    with open(os.path.join("data", "index.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    print(f"=== TERMINÉ : {total} prospects répartis dans data/<dept>.json ({len(DEPTS)} depts) en {int(time.time() - t0)}s ===")


if __name__ == "__main__":
    main()
