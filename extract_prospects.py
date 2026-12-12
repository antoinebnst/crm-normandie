import json
import math
import os
import re
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime

# ==============================================================================
# EXTRACTION EXHAUSTIVE NORMANDIE (CAFÉ + FRESH & SHAKE) -> prospects.json
# ==============================================================================
DEPARTEMENTS = {
    "14": "Calvados",
    "27": "Eure",
    "50": "Manche",
    "61": "Orne",
    "76": "Seine-Maritime",
}

ACTIVER_ENRICHISSEMENT_OSM = True
FICHIER_JSON_SORTIE = "prospects.json"

CIBLES_NAF = [
    {"naf": "55.10Z", "categorie": "Hôtels", "effectif_min": "01"},
    {"naf": "55.20Z", "categorie": "Hôtels", "effectif_min": "02"},
    {"naf": "56.30Z", "categorie": "Bar / Café", "effectif_min": "00"},
    {"naf": "56.10A", "categorie": "Restaurant", "effectif_min": "01"},
    {"naf": "56.10C", "categorie": "Restaurant", "effectif_min": "02"},
    {"naf": "10.71C", "categorie": "Boulangerie", "effectif_min": "02"},
    {"naf": "10.71D", "categorie": "Boulangerie", "effectif_min": "02"},
    {"naf": "87.10A", "categorie": "EHPAD privé ou Clinique", "effectif_min": "03"},
    {"naf": "87.30A", "categorie": "EHPAD privé ou Clinique", "effectif_min": "03"},
    {"naf": "86.10Z", "categorie": "EHPAD privé ou Clinique", "effectif_min": "11"},
    {"naf": "93.21Z", "categorie": "Parcs, Zoos & Loisirs", "effectif_min": "00"},
    {"naf": "91.04Z", "categorie": "Parcs, Zoos & Loisirs", "effectif_min": "00"},
    {"naf": "93.29Z", "categorie": "Parcs, Zoos & Loisirs", "effectif_min": "01"},
]

MOTS_EXCLUSION_PUBLIC = [
    "MAIRIE", "COMMUNE DE", "VILLE DE", "DEPARTEMENT", "DÉPARTEMENT", "REGION ", "RÉGION ",
    "PREFECTURE", "PRÉFECTURE", "SOUS-PREFECTURE", "CCAS", "CIAS", "INTERCOMMUNAL",
    "COMMUNAUTE DE COMMUNES", "COMMUNAUTÉ DE COMMUNES", "METROPOLE", "MÉTROPOLE",
    "CENTRE HOSPITALIER", "HOPITAL PUBLIC", "HÔPITAL PUBLIC", "CHU ", "CHI ", "EPSM",
    "ETABLISSEMENT PUBLIC", "ÉTABLISSEMENT PUBLIC", "CROUS", "UNIVERSITE", "UNIVERSITÉ",
    "LYCEE ", "LYCÉE ", "COLLEGE ", "COLLÈGE ", "ECOLE PUBLIQUE", "ÉCOLE PUBLIQUE",
    "MINISTERE", "MINISTÈRE", "ARMEE", "ARMÉE", "GENDARMERIE", "POLICE",
    "SODEXO", "ELIOR", "COMPASS", "API RESTAURATION", "CONVIVIO", "RESTORIA",
    "KORIAN", "ORPEA", "EMEIS", "DOMUSVI", "COLISEE", "COLISÉE"
]

ORDRE_EFFECTIFS = {
    "NN": 0, "00": 0, "01": 1, "02": 2, "03": 3,
    "11": 4, "12": 5, "21": 6, "22": 7, "31": 8,
    "32": 9, "41": 10, "42": 11, "51": 12, "52": 13, "53": 14
}

LIBELLES_EFFECTIFS = {
    "NN": "Non renseigné", "00": "0 salarié", "01": "1-2 sal.",
    "02": "3-5 sal.", "03": "6-9 sal.", "11": "10-19 sal.",
    "12": "20-49 sal.", "21": "50-99 sal.", "22": "100-199 sal.",
    "31": "200-249 sal.", "32": "250-499 sal.", "41": "500-999 sal.",
    "42": "1000-1999 sal.", "51": "2000-4999 sal.", "52": "5000+ sal."
}

ZONES_STRATEGIQUES = {
    "14": ["14800", "14360", "14600", "14150", "14400", "14000", "14120", "14100", "14500"],
    "27": ["27000", "27200", "27400", "27500", "27100", "27620"],
    "50": ["50100", "50400", "50200", "50000", "50300", "50170", "50270"],
    "61": ["61000", "61100", "61200", "61300", "61400", "61140"],
    "76": ["76000", "76600", "76200", "76790", "76400", "76100", "76300", "76470"],
}

CP_BORD_DE_MER = {
    "14113", "14114", "14117", "14150", "14360", "14390", "14450", "14470",
    "14510", "14520", "14530", "14600", "14640", "14750", "14780", "14800",
    "14830", "14880", "14910", "14960", "14990",
    "50100", "50110", "50120", "50130", "50170", "50230", "50270", "50290",
    "50310", "50340", "50350", "50380", "50400", "50430", "50440", "50460",
    "50480", "50530", "50550", "50560", "50580", "50590", "50610", "50660",
    "50720", "50740", "50760", "50770",
    "76111", "76200", "76310", "76370", "76400", "76450", "76460", "76470",
    "76540", "76550", "76600", "76620", "76740", "76790", "76860", "76910", "76930", "76980"
}

GROUPES_NATIONAUX = [
    "ACCOR", "IBIS", "NOVOTEL", "MERCURE", "CAMPANILE", "B&B HOTEL", "PREMIERE CLASSE",
    "KYRIAD", "MCDONALD", "BURGER KING", "KFC", "STARBUCKS", "PAUL ", "BRIOCHE DOREE",
    "HIPPOPOTAMUS", "BUFFALO GRILL", "COURTEPAILLE", "DEL ARTE"
]

MOTS_BRASSERIE = [
    "BRASSERIE", "BISTROT", "COMPTOIR", "GRAND CAFE", "GRAND CAFÉ", "CAFE RESTAURANT",
    "CAFÉ RESTAURANT", "COFFEE", "SALON DE THE", "SALON DE THÉ", "TAVERNE", "PUB ", "GLACIER"
]

INDICES_CENTRE_COMMERCIAL = [
    "CENTRE COMMERCIAL", "GALERIE", "C.C", "CC ", "ZAC ", "ZONE COMMERCIALE",
    "PARC D'ACTIVITE", "PARC D ACTIVITE", "RIVES DE L'ORNE", "DOCKS VAUBAN",
    "SAINT-SEVER", "SAINT SEVER", "MONDEVILLE 2", "COTE DE NACRE", "CÔTE DE NACRE",
    "GRAND CAP", "MONT GAILLARD", "LA LEZARDE", "LA LÉZARDE", "TOURVILLE"
]

INDICES_TERRASSE = [
    "TERRASSE", "VERANDA", "VÉRANDA", "PATIO", "ESPLANADE", "QUAI",
    "FRONT DE MER", "DIGUE", "PLAGE", "PROMENADE", "PLACE ", "PORT "
]

INDICES_LOISIRS_FRESH_SHAKE = [
    "BOWLING", "LASER", "TRAMPOLINE", "KARTING", "ZOO", "PARC ANIMALIER",
    "PARC D'ATTRACTION", "PARC D ATTRACTION", "PARC DE LOISIRS", "PARC LOISIRS",
    "FESTYLAND", "CERZA", "CHAMPREPUS", "ANGE MICHEL", "BOCASSE", "NATUROSPACE",
    "KIDS", "PLAY", "PLAINES DE JEUX", "PLAINE DE JEUX", "JEUX INDOOR",
    "ESCAPE", "AQUA", "PISCINE", "MINI GOLF", "MINIGOLF", "ACCROBRANCHE", "AVENTURE"
]

INDICES_HOTEL_RESTO = [
    "RESTAURANT", "BRASSERIE", "AUBERGE", "RELAIS", "HOSTELLERIE",
    "LOGIS", "TABLE", "BISTROT", "GOURMAND"
]

INDICES_BOULANG_SNACK_PARKING = [
    "SNACK", "SANDWICH", "SALON DE THE", "SALON DE THÉ", "CAFE", "CAFÉ",
    "RESTAURATION", "DRIVE", "ROUTE DE", "AVENUE", "BOULEVARD", "ROND POINT",
    "ROND-POINT", "ZAC", "ZONE", "PARC"
]


def nettoyer_nom(texte):
    if not texte:
        return ""
    t = re.sub(r"\s+", " ", str(texte)).strip()
    t = re.sub(r"\((SARL|SAS|SASU|EURL|SA|SNC|EI)\)", "", t, flags=re.IGNORECASE).strip()
    return t.title()


def extraire_nom_commercial_et_juridique(etab, ent, info_osm=None):
    enseignes = etab.get("liste_enseignes") or []
    enseigne_principale = next((e for e in enseignes if e and str(e).strip()), "")
    nom_comm = etab.get("nom_commercial") or ""
    nom_osm = (info_osm or {}).get("nom_affiche") or ""
    nom_juridique = ent.get("nom_raison_sociale") or ent.get("nom_complet") or ""

    candidat = nom_osm or enseigne_principale or nom_comm or nom_juridique or "Établissement"
    nom_affiche = nettoyer_nom(candidat)
    nom_jur_propre = nettoyer_nom(nom_juridique)
    if nom_jur_propre.upper() == nom_affiche.upper():
        nom_jur_propre = ""
    return nom_affiche, nom_jur_propre


def est_structure_marche_public(nom, nature_juridique=""):
    nj = str(nature_juridique or "")
    if nj.startswith("7") or nj.startswith("4"):
        return True
    nom_up = (nom or "").upper()
    return any(mot in nom_up for mot in MOTS_EXCLUSION_PUBLIC)


def deviner_dept_par_coords(lat, lon):
    if lon < -0.95:
        return "50"
    if lon < 0.35 and lat > 48.95:
        return "14"
    if lat <= 48.95 and lon < 0.70:
        return "61"
    if lat > 49.35 and lon >= 0.10:
        return "76"
    return "27"


def recuperer_donnees_osm_normandie():
    if not ACTIVER_ENRICHISSEMENT_OSM:
        return defaultdict(list), [], []

    print("\n=== ENRICHISSEMENT OPENSTREETMAP (Grille géographique rapide) ===")
    bbox = "48.18,-1.95,50.10,1.80"
    query = f"""
    [out:json][timeout:60];
    (
      node["amenity"~"restaurant|cafe|bar|pub|fast_food|ice_cream|fire_station"]({bbox});
      way["amenity"~"restaurant|cafe|bar|pub|fast_food|ice_cream|fire_station"]({bbox});
      node["tourism"~"hotel|motel|theme_park|zoo|aquarium"]({bbox});
      way["tourism"~"hotel|motel|theme_park|zoo|aquarium"]({bbox});
      node["leisure"~"bowling_alley|amusement_arcade|trampoline_park|water_park"]({bbox});
      way["leisure"~"bowling_alley|amusement_arcade|trampoline_park|water_park"]({bbox});
      node["shop"~"bakery|pastry"]({bbox});
      way["shop"~"bakery|pastry"]({bbox});
    );
    out center tags;
    """
    url = "https://overpass-api.de/api/interpreter"
    data = urllib.parse.urlencode({"data": query}).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "ProspectionCafeNormandie/11.0"})
    grille_chr = defaultdict(list)
    casernes = []
    loisirs_osm = []

    try:
        with urllib.request.urlopen(req, timeout=70) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            elements = payload.get("elements", [])
            nb_chr = 0

            for el in elements:
                tags = el.get("tags") or {}
                lat = el.get("lat") or (el.get("center") or {}).get("lat")
                lon = el.get("lon") or (el.get("center") or {}).get("lon")
                if not lat or not lon:
                    continue
                lat, lon = float(lat), float(lon)

                if tags.get("amenity") == "fire_station":
                    nom_caserne = tags.get("name") or "Centre de Secours / Caserne de Pompiers"
                    ville_c = tags.get("addr:city") or ""
                    cp_c = tags.get("addr:postcode") or ""
                    rue_c = f"{tags.get('addr:housenumber', '')} {tags.get('addr:street', '')}".strip()
                    adresse_c = f"{rue_c} {cp_c} {ville_c}".strip()
                    dept_c = cp_c[:2] if len(cp_c) >= 2 and cp_c[:2] in DEPARTEMENTS else deviner_dept_par_coords(lat, lon)
                    casernes.append({
                        "siret": f"CASERNE-OSM-{el.get('id')}",
                        "nom": nom_caserne,
                        "nom_juridique": "",
                        "categorie": "Caserne de pompiers",
                        "dept": dept_c,
                        "cp": cp_c,
                        "ville": ville_c,
                        "adresse": adresse_c or f"Normandie ({dept_c})",
                        "lat": round(lat, 5),
                        "lon": round(lon, 5),
                        "effectif": "Amicale / Foyer",
                        "dirigeant": "Président Amicale / Chef de centre",
                        "tel": tags.get("phone") or tags.get("contact:phone") or "",
                        "site": tags.get("website") or "",
                        "nb_chambres": 0,
                        "chambres_estime": False,
                        "score": 74,
                        "kg_estimes": 140,
                        "fresh_shake": False,
                        "fresh_shake_raison": "",
                        "flags": {
                            "plus_100kg": True, "terrasse_cc": False, "hotel_resto": False,
                            "boulang_snack_parking": False, "ouvert_7j": True,
                            "contrat_libre": True, "contrat_bloque": False, "fresh_shake": False,
                        },
                    })
                elif tags.get("tourism") in ["theme_park", "zoo", "aquarium"] or tags.get("leisure") in [
                    "bowling_alley", "amusement_arcade", "trampoline_park", "water_park"
                ]:
                    nom_l = tags.get("name") or ""
                    if not nom_l:
                        continue
                    ville_l = tags.get("addr:city") or ""
                    cp_l = tags.get("addr:postcode") or ""
                    dept_l = cp_l[:2] if len(cp_l) >= 2 and cp_l[:2] in DEPARTEMENTS else deviner_dept_par_coords(lat, lon)
                    type_l = tags.get("tourism") or tags.get("leisure") or "Loisirs"
                    loisirs_osm.append({
                        "siret": f"LOISIR-OSM-{el.get('id')}",
                        "nom": nettoyer_nom(nom_l),
                        "nom_juridique": "",
                        "categorie": "Parcs, Zoos & Loisirs",
                        "dept": dept_l,
                        "cp": cp_l,
                        "ville": nettoyer_nom(ville_l),
                        "adresse": f"{cp_l} {ville_l}".strip() or f"Normandie ({dept_l})",
                        "lat": round(lat, 5),
                        "lon": round(lon, 5),
                        "effectif": "Site de loisirs",
                        "dirigeant": "",
                        "tel": tags.get("phone") or tags.get("contact:phone") or "",
                        "site": tags.get("website") or "",
                        "nb_chambres": 0,
                        "chambres_estime": False,
                        "score": 78,
                        "kg_estimes": 110,
                        "fresh_shake": True,
                        "fresh_shake_raison": f"Site de loisirs ({type_l})",
                        "flags": {
                            "plus_100kg": True, "terrasse_cc": True, "hotel_resto": False,
                            "boulang_snack_parking": False, "ouvert_7j": True,
                            "contrat_libre": False, "contrat_bloque": False, "fresh_shake": True,
                        },
                    })
                else:
                    nom_osm = tags.get("name") or ""
                    cell = (round(lat, 2), round(lon, 2))
                    grille_chr[cell].append({
                        "nom": nom_osm.upper(),
                        "nom_affiche": nom_osm,
                        "amenity": tags.get("amenity") or "",
                        "lat": lat,
                        "lon": lon,
                        "tel": tags.get("phone") or tags.get("contact:phone") or "",
                        "site": tags.get("website") or tags.get("contact:website") or "",
                        "terrasse": tags.get("outdoor_seating") in ["yes", "terrace"],
                        "chambres": tags.get("rooms") or "",
                        "horaires": tags.get("opening_hours") or "",
                    })
                    nb_chr += 1

            print(f"-> {nb_chr} points CHR, {len(casernes)} casernes et {len(loisirs_osm)} parcs/zoos/bowlings indexés.")
    except Exception as e:
        print(f"  [!] OpenStreetMap indisponible ({e}) — poursuite avec INSEE seul.")

    return grille_chr, casernes, loisirs_osm


def croiser_osm_rapide(lat1, lon1, nom_candidat, grille_osm):
    if not grille_osm:
        return None
    cy, cx = round(lat1, 2), round(lon1, 2)
    candidats = []
    for dy in (-0.01, 0, 0.01):
        for dx in (-0.01, 0, 0.01):
            candidats.extend(grille_osm.get((round(cy + dy, 2), round(cx + dx, 2)), []))
    if not candidats:
        return None

    nom_p = (nom_candidat or "").upper()
    mots_p = {m for m in nom_p.replace("-", " ").split() if len(m) >= 4 and m not in ["SARL", "SASU", "HOTEL", "CAFE", "RESTAURANT", "BOULANGERIE"]}
    meilleur = None
    dist_min = 0.0015
    for pt in candidats:
        dist = math.hypot(pt["lat"] - lat1, pt["lon"] - lon1)
        if dist > dist_min:
            continue
        correspondance_nom = any(m in pt["nom"] for m in mots_p) if mots_p else False
        if correspondance_nom or dist < 0.0004:
            dist_min = dist
            meilleur = pt
    return meilleur


def evaluer_eligibilite_fresh_shake(cat_finale, nom_up, texte_complet, cp, osm_terrasse, osm_horaires, info_osm):
    if cat_finale == "Parcs, Zoos & Loisirs" or any(k in texte_complet for k in INDICES_LOISIRS_FRESH_SHAKE):
        return True, "Parc / Zoo / Bowling / Loisirs"

    est_chr_adapte = (
        cat_finale in ["Bar / Café", "Brasserie ou Café-Restaurant"]
        or (info_osm and info_osm.get("amenity") in ["cafe", "bar", "pub", "ice_cream"])
        or any(k in nom_up for k in ["CAFE", "CAFÉ", "BAR ", "BRASSERIE", "GLACIER", "SALON DE THE", "SALON DE THÉ", "COFFEE"])
    )
    if not est_chr_adapte:
        return False, ""

    if any(k in texte_complet for k in INDICES_CENTRE_COMMERCIAL):
        return True, "Bar/Brasserie en Centre Commercial"

    a_terrasse = osm_terrasse or any(k in texte_complet for k in INDICES_TERRASSE)
    en_bord_de_mer = (cp in CP_BORD_DE_MER) or any(k in texte_complet for k in ["PLAGE", "DIGUE", "FRONT DE MER", "PORT "])
    horaires_up = (osm_horaires or "").upper()
    ouvert_aprem = (not horaires_up) or any(h in horaires_up for h in ["14:", "15:", "16:", "24/7", "08:00-20:00", "09:00-19:00"])

    if a_terrasse and ouvert_aprem:
        return True, "Bord de mer + Terrasse" if en_bord_de_mer else "Bar/Brasserie avec Terrasse"
    return False, ""


def calculer_potentiel(nom, adresse, categorie, tranche_eff, date_creation, cp, info_osm=None):
    nom_up = (nom or "").upper()
    adr_up = (adresse or "").upper()
    texte_complet = f"{nom_up} {adr_up}"
    rang_eff = ORDRE_EFFECTIFS.get(tranche_eff, 0)

    cat_finale = categorie
    if any(k in texte_complet for k in INDICES_LOISIRS_FRESH_SHAKE):
        cat_finale = "Parcs, Zoos & Loisirs"
    elif categorie in ["Restaurant", "Bar / Café"] and any(k in nom_up for k in MOTS_BRASSERIE):
        cat_finale = "Brasserie ou Café-Restaurant"
    elif any(k in nom_up for k in ["EHPAD", "CLINIQUE", "MAISON DE RETRAITE", "RESIDENCE SENIOR", "RÉSIDENCE SENIOR"]):
        cat_finale = "EHPAD privé ou Clinique"

    # Chambres hôtel
    nb_chambres, chambres_estime = 0, False
    if cat_finale == "Hôtels":
        raw_rooms = str((info_osm or {}).get("chambres", "")).strip()
        if raw_rooms.isdigit() and int(raw_rooms) > 0:
            nb_chambres, chambres_estime = int(raw_rooms), False
        else:
            nb_chambres = {0: 15, 1: 12, 2: 20, 3: 28, 4: 40, 5: 65, 6: 110}.get(rang_eff, 130 if rang_eff >= 7 else 18)
            chambres_estime = True

    osm_terrasse = bool(info_osm and info_osm.get("terrasse"))
    osm_horaires = (info_osm or {}).get("horaires", "")

    flag_terrasse_cc = osm_terrasse or any(k in texte_complet for k in (INDICES_TERRASSE + INDICES_CENTRE_COMMERCIAL))
    flag_hotel_resto = (cat_finale == "Hôtels") and (any(k in nom_up for k in INDICES_HOTEL_RESTO) or rang_eff >= 4 or nb_chambres >= 30)
    flag_boulang_snack_parking = (cat_finale == "Boulangerie") and (any(k in texte_complet for k in INDICES_BOULANG_SNACK_PARKING) or rang_eff >= 3)
    flag_ouvert_7j = ("Mo-Su" in osm_horaires) or ("24/7" in osm_horaires) or any(k in nom_up for k in ["ROUTIER", "RELAIS", "7/7", "7J/7"])

    est_fs, raison_fs = evaluer_eligibilite_fresh_shake(cat_finale, nom_up, texte_complet, cp, osm_terrasse, osm_horaires, info_osm)

    base_kg = {
        "EHPAD privé ou Clinique": 230, "Caserne de pompiers": 140, "Hôtels": 135,
        "Brasserie ou Café-Restaurant": 150, "Boulangerie": 110, "Restaurant": 100,
        "Bar / Café": 95, "Parcs, Zoos & Loisirs": 90,
    }.get(cat_finale, 85)
    if rang_eff >= 6:
        base_kg = int(base_kg * 2.2)
    elif rang_eff == 5:
        base_kg = int(base_kg * 1.7)
    elif rang_eff == 4:
        base_kg = int(base_kg * 1.35)
    elif rang_eff == 3:
        base_kg = int(base_kg * 1.1)
    elif rang_eff <= 1:
        base_kg = int(base_kg * 0.7)
    if cat_finale == "Hôtels" and nb_chambres >= 30:
        base_kg = max(base_kg, int(nb_chambres * 3.2))
    if flag_terrasse_cc:
        base_kg += 35
    if flag_hotel_resto:
        base_kg += 55
    if flag_boulang_snack_parking:
        base_kg += 40
    if flag_ouvert_7j:
        base_kg += 30
    kg_estimes = max(30, base_kg)

    flags = {
        "plus_100kg": kg_estimes >= 100,
        "terrasse_cc": flag_terrasse_cc,
        "hotel_resto": flag_hotel_resto,
        "boulang_snack_parking": flag_boulang_snack_parking,
        "ouvert_7j": flag_ouvert_7j,
        "contrat_libre": False,
        "contrat_bloque": False,
        "fresh_shake": est_fs,
    }

    pts_vol = 22 if (rang_eff >= 6 or nb_chambres >= 60) else (18 if (rang_eff == 5 or nb_chambres >= 30) else (14 if rang_eff == 4 else (10 if rang_eff == 3 else 6)))
    if flags["plus_100kg"]:
        pts_vol += 8

    pts_cible = 18 if cat_finale in ["EHPAD privé ou Clinique", "Brasserie ou Café-Restaurant", "Caserne de pompiers", "Parcs, Zoos & Loisirs"] else (
        (18 if (rang_eff >= 4 or nb_chambres >= 30) else 9) if cat_finale == "Hôtels" else (14 if (cat_finale == "Boulangerie" and rang_eff >= 3) else 10)
    )
    if flag_terrasse_cc:
        pts_cible += 5
    if flag_hotel_resto:
        pts_cible += 6
    if flag_boulang_snack_parking:
        pts_cible += 5
    if flag_ouvert_7j:
        pts_cible += 4
    pts_cible = min(30, pts_cible)

    pts_crea = 18 if (date_creation and date_creation >= "2025-12-01") else (11 if (date_creation and date_creation >= "2024-12-01") else 4)
    pts_struct = 3 if any(g in nom_up for g in GROUPES_NATIONAUX) else 12
    pts_zone = 10 if cp in ZONES_STRATEGIQUES.get((cp or "")[:2], []) else 4
    score = min(100, pts_vol + pts_cible + pts_crea + pts_struct + pts_zone)

    return score, cat_finale, kg_estimes, nb_chambres, chambres_estime, est_fs, raison_fs, flags


def interroger_api_insee(params_extra, page=1):
    params = {"etat_administratif": "A", "per_page": 25, "page": page, **params_extra}
    url = "https://recherche-entreprises.api.gouv.fr/search?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "ProspectionCafeNormandie/11.0"})
    for tentative in range(3):
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            time.sleep(1.5 * (tentative + 1))
    return {"results": [], "total_pages": 0}


def collecter_prospects():
    grille_osm, casernes_osm, loisirs_osm = recuperer_donnees_osm_normandie()
    prospects_par_siret = {}

    for c in casernes_osm:
        prospects_par_siret[c["siret"]] = c
    for l in loisirs_osm:
        prospects_par_siret[l["siret"]] = l

    print("\n=== EXTRACTION 100% EXHAUSTIVE INSEE (5 DÉPARTEMENTS NORMANDS) ===")
    for code_dept, nom_dept in DEPARTEMENTS.items():
        avant = len(prospects_par_siret)
        print(f"\n-> Département {code_dept} ({nom_dept})...")

        # Amicales Sapeurs-Pompiers
        data_p = interroger_api_insee({"q": "AMICALE SAPEURS POMPIERS", "departement": code_dept}, page=1)
        for ent in data_p.get("results", []):
            etab = ent.get("siege") or {}
            cp = str(etab.get("code_postal") or "")
            if not cp.startswith(code_dept) or etab.get("etat_administratif") != "A":
                continue
            siret = etab.get("siret")
            lat, lon = etab.get("latitude"), etab.get("longitude")
            if not siret or not lat or not lon or siret in prospects_par_siret:
                continue
            prospects_par_siret[siret] = {
                "siret": siret,
                "nom": nettoyer_nom(ent.get("nom_complet") or "Amicale des Sapeurs-Pompiers"),
                "nom_juridique": "",
                "categorie": "Caserne de pompiers",
                "dept": code_dept,
                "cp": cp,
                "ville": nettoyer_nom(etab.get("libelle_commune") or ""),
                "adresse": etab.get("geo_adresse") or etab.get("adresse") or "",
                "lat": round(float(lat), 5),
                "lon": round(float(lon), 5),
                "effectif": "Amicale / Foyer",
                "dirigeant": "Bureau de l'Amicale",
                "tel": "", "site": "", "nb_chambres": 0, "chambres_estime": False,
                "score": 76, "kg_estimes": 145, "fresh_shake": False, "fresh_shake_raison": "",
                "flags": {
                    "plus_100kg": True, "terrasse_cc": False, "hotel_resto": False,
                    "boulang_snack_parking": False, "ouvert_7j": True,
                    "contrat_libre": True, "contrat_bloque": False, "fresh_shake": False,
                },
            }

        # Pagination dynamique exhaustive sur chaque code NAF
        for cible in CIBLES_NAF:
            naf = cible["naf"]
            rang_min = ORDRE_EFFECTIFS.get(cible["effectif_min"], 0)
            page = 1
            total_pages = 1

            while page <= total_pages and page <= 400:  # Plafond API 10 000 résultats / requête
                data = interroger_api_insee({"activite_principale": naf, "departement": code_dept}, page=page)
                if page == 1:
                    total_pages = min(400, int(data.get("total_pages") or 0))
                resultats = data.get("results", [])
                if not resultats:
                    break

                for ent in resultats:
                    nj = ent.get("nature_juridique") or ""
                    nom_ent = ent.get("nom_complet") or ent.get("nom_raison_sociale") or ""
                    if est_structure_marche_public(nom_ent, nj):
                        continue

                    etabs = ent.get("matching_etablissements") or [ent.get("siege", {})]
                    for etab in etabs:
                        if not etab or etab.get("etat_administratif") != "A":
                            continue
                        cp = str(etab.get("code_postal") or "")
                        if not cp.startswith(code_dept):
                            continue
                        siret = etab.get("siret")
                        if not siret or siret in prospects_par_siret:
                            continue

                        tranche = etab.get("tranche_effectif_salarie") or ent.get("tranche_effectif_salarie") or "NN"
                        if tranche != "NN" and ORDRE_EFFECTIFS.get(tranche, 0) < rang_min:
                            continue

                        lat, lon = etab.get("latitude"), etab.get("longitude")
                        if not lat or not lon:
                            continue
                        lat, lon = float(lat), float(lon)

                        nom_prelim = (etab.get("liste_enseignes") or [None])[0] or etab.get("nom_commercial") or nom_ent
                        info_osm = croiser_osm_rapide(lat, lon, nom_prelim, grille_osm)
                        nom_affiche, nom_jur = extraire_nom_commercial_et_juridique(etab, ent, info_osm)
                        if est_structure_marche_public(nom_affiche, nj):
                            continue

                        adresse = etab.get("geo_adresse") or etab.get("adresse") or ""
                        ville = nettoyer_nom(etab.get("libelle_commune") or "")
                        date_crea = etab.get("date_creation") or ent.get("date_creation") or ""

                        score, cat_finale, kg_estimes, nb_chambres, ch_est, est_fs, raison_fs, flags = calculer_potentiel(
                            nom_affiche, adresse, cible["categorie"], tranche, date_crea, cp, info_osm
                        )

                        dirigeants = ent.get("dirigeants") or []
                        dir_str = nettoyer_nom(f"{dirigeants[0].get('prenoms', '')} {dirigeants[0].get('nom', '')}") if dirigeants else ""

                        prospects_par_siret[siret] = {
                            "siret": siret,
                            "nom": nom_affiche,
                            "nom_juridique": nom_jur,
                            "categorie": cat_finale,
                            "dept": code_dept,
                            "cp": cp,
                            "ville": ville,
                            "adresse": adresse,
                            "lat": round(lat, 5),
                            "lon": round(lon, 5),
                            "effectif": LIBELLES_EFFECTIFS.get(tranche, "Non renseigné"),
                            "dirigeant": dir_str,
                            "tel": (info_osm or {}).get("tel", ""),
                            "site": (info_osm or {}).get("site", ""),
                            "nb_chambres": nb_chambres,
                            "chambres_estime": ch_est,
                            "score": score,
                            "kg_estimes": kg_estimes,
                            "fresh_shake": est_fs,
                            "fresh_shake_raison": raison_fs,
                            "flags": flags,
                        }

                page += 1
                time.sleep(0.16)

        print(f"   +{len(prospects_par_siret) - avant} prospects dans le {code_dept}.")

    liste = sorted(prospects_par_siret.values(), key=lambda x: x["score"], reverse=True)
    payload = {
        "updated_at": datetime.now().strftime("%d/%m/%Y à %H:%M"),
        "count": len(liste),
        "prospects": liste,
    }
    with open(FICHIER_JSON_SORTIE, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    print(f"\n=== TERMINÉ : {len(liste)} PROSPECTS EXPORTÉS DANS {FICHIER_JSON_SORTIE} ===")


if __name__ == "__main__":
    collecter_prospects()