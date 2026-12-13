import csv
import io
import json
import math
import re
import time
import urllib.parse
import unicodedata
import urllib.request
from collections import defaultdict
from datetime import datetime

# ==============================================================================
# EXTRACTION EXHAUSTIVE NORMANDIE (CAFÉ + FRESH & SHAKE + BODACC RJ/LJ + LABELS)
# ==============================================================================
DEPARTEMENTS = {
    "14": "Calvados",
    "27": "Eure",
    "50": "Manche",
    "61": "Orne",
    "76": "Seine-Maritime",
    "22": "Côtes-d'Armor",
    "35": "Ille-et-Vilaine",
    "53": "Mayenne",
    "56": "Morbihan",
}

ACTIVER_ATOUT_FRANCE = True
ACTIVER_ENRICHISSEMENT_OSM = True
ACTIVER_VERIFICATION_BODACC = True
FICHIER_JSON_SORTIE = "prospects.json"

BBOX_DEPARTEMENTS = {
    "14": "48.75,-1.16,49.42,0.45",   # Calvados
    "27": "48.66,0.29,49.49,1.81",    # Eure
    "50": "48.45,-1.96,49.73,-0.73",  # Manche
    "61": "48.17,-0.87,48.98,0.98",   # Orne
    "76": "49.23,0.06,50.08,1.79",    # Seine-Maritime
    "22": "48.10,-3.67,48.92,-1.90",  # Côtes-d'Armor
    "35": "47.62,-2.30,48.72,-1.01",  # Ille-et-Vilaine
    "53": "47.72,-1.25,48.57,-0.04",  # Mayenne
    "56": "47.27,-3.74,48.22,-2.03",  # Morbihan
}

OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]

CIBLES_NAF = [
    {"naf": "55.10Z", "categorie": "Hôtels", "effectif_min": "01"},
    {"naf": "56.30Z", "categorie": "Bar / Café", "effectif_min": "00"},
    {"naf": "56.10A", "categorie": "Restaurant", "effectif_min": "00"},
    {"naf": "10.71C", "categorie": "Boulangerie", "effectif_min": "01"},
    {"naf": "10.71D", "categorie": "Boulangerie", "effectif_min": "01"},
    {"naf": "87.10A", "categorie": "EHPAD / Hôpital / Clinique", "effectif_min": "03"},
    {"naf": "87.30A", "categorie": "EHPAD / Hôpital / Clinique", "effectif_min": "03"},
    {"naf": "86.10Z", "categorie": "EHPAD / Hôpital / Clinique", "effectif_min": "11"},
    {"naf": "92.00Z", "categorie": "Casino", "effectif_min": "02"},
    {"naf": "93.21Z", "categorie": "Parcs, Zoos & Loisirs", "effectif_min": "00"},
    {"naf": "91.04Z", "categorie": "Parcs, Zoos & Loisirs", "effectif_min": "00"},
    {"naf": "93.29Z", "categorie": "Parcs, Zoos & Loisirs", "effectif_min": "01"},
]

MOTS_EXCLUSION_PUBLIC = [
    "MAIRIE", "COMMUNE DE", "VILLE DE", "DEPARTEMENT", "DÉPARTEMENT", "REGION ", "RÉGION ",
    "PREFECTURE", "PRÉFECTURE", "SOUS-PREFECTURE", "CCAS", "CIAS", "INTERCOMMUNAL",
    "COMMUNAUTE DE COMMUNES", "COMMUNAUTÉ DE COMMUNES", "METROPOLE", "MÉTROPOLE",
    "CROUS", "UNIVERSITE", "UNIVERSITÉ",
    "LYCEE ", "LYCÉE ", "COLLEGE ", "COLLÈGE ", "ECOLE PUBLIQUE", "ÉCOLE PUBLIQUE",
    "MINISTERE", "MINISTÈRE", "ARMEE", "ARMÉE", "GENDARMERIE", "POLICE",
    "SODEXO", "ELIOR", "COMPASS", "API RESTAURATION", "CONVIVIO", "RESTORIA"
]

GROUPES_EHPAD = [
    "KORIAN", "ORPEA", "EMEIS", "DOMUSVI", "COLISEE", "COLISÉE",
    "JARDINS D'ARCADIE", "JARDIN D'ARCADIE", "JARDINS ARCADIE", "CLARIANT", "CLARISE", "CLARIUS", "CLARISE"
]

INDICES_HOPITAL = [
    "CENTRE HOSPITALIER", "HOPITAL", "HÔPITAL", "CHU ", "CHI ", "EPSM", "CLINIQUE"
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

CP_GRANDES_VILLES = {
    "14000", "14120", "14200", "14123", "14800", "14360", "14600", "14100", "14400", "14150",
    "27000", "27200", "27400", "27140", "27300", "27500", "27100",
    "50100", "50110", "50120", "50130", "50000", "50400", "50300", "50200",
    "61000", "61100", "61200", "61300", "61140",
    "76000", "76100", "76120", "76130", "76140", "76230", "76300", "76600", "76610", "76620",
    "76200", "76400", "76790", "76500", "76190", "76290",
    "22000", "22190", "22300", "22100", "22700", "22500", "22400", "22200",
    "35000", "35200", "35700", "35400", "35300", "35500", "35800", "35510", "35170", "35136", "35760", "35600", "35260",
    "53000", "53100", "53200", "53810", "53940",
    "56000", "56100", "56600", "56270", "56400", "56300", "56700", "56340", "56170", "56800", "56470", "56640", "56370"
}

CP_VILLES_MOYENNES = {
    "14500", "14700", "14110", "14130", "14160", "14390", "14440", "14530", "14640",
    "27110", "27120", "27130", "27190", "27210", "27310", "27340", "27460", "27600", "27620",
    "50170", "50270", "50340", "50380", "50500", "50600", "50700", "50800",
    "61400", "61500", "61600", "61700", "61800",
    "76110", "76150", "76160", "76170", "76210", "76240", "76260", "76330", "76360", "76470", "76520",
    "22600", "22440", "22360", "22120", "22410", "22370", "22240", "22520", "22680", "22560", "22730", "22380", "22430", "22220", "22260",
    "35131", "35135", "35230", "35270", "35120", "35410", "35470", "35520", "35530", "35580", "35650", "35740", "35830", "35160", "35150",
    "53600", "53500", "53400", "53230", "53260", "53960", "53950", "53170", "53700", "53120",
    "56860", "56890", "56450", "56250", "56530", "56520", "56850", "56260", "56290", "56410", "56510", "56360", "56190", "56130", "56200", "56500", "56150", "56320", "56140"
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
    "76540", "76550", "76600", "76620", "76740", "76790", "76860", "76910", "76930", "76980",
    "22190", "22220", "22240", "22300", "22310", "22360", "22370", "22380", "22410", "22430",
    "22470", "22500", "22520", "22550", "22560", "22580", "22590", "22610", "22620", "22650",
    "22660", "22680", "22700", "22710", "22730", "22740", "22770", "22820", "22860", "22870",
    "35120", "35260", "35350", "35400", "35730", "35780", "35800", "35870", "35960",
    "56000", "56100", "56170", "56190", "56260", "56270", "56290", "56340", "56360", "56370",
    "56400", "56410", "56450", "56470", "56510", "56520", "56550", "56570", "56590", "56610",
    "56640", "56670", "56680", "56730", "56740", "56750", "56760", "56780", "56840", "56860", "56870"
}

GROUPES_NATIONAUX = [
    "STARBUCKS", "COLUMBUS CAFE", "COSTA COFFEE",
    "PAUL ", "BRIOCHE DOREE", "BRIOCHE DORÉE", "LA MIE CALINE", "LA MIE CÂLINE",
    "MARIE BLACHERE", "MARIE BLACHÈRE", "ANGE ", "FEUILLETTE", "BOULANGERIE LOUISE",
    "HIPPOPOTAMUS", "BUFFALO GRILL", "COURTEPAILLE", "DEL ARTE", "FLUNCH", "AUTOGRILL",
    "LEON DE BRUXELLES", "LÉON DE BRUXELLES", "AU BUREAU", "BISTRO REGENT", "BISTRO RÉGENT",
    "LA BOUCHERIE", "LA PATATERIE", "MEMPHIS COFFEE", "PIZZA PAI", "PIZZA PAÏ"
]

INDICES_RESIDENCE_APPART = [
    "RESIDENCE", "RÉSIDENCE", "APPART'CITY", "APPARTCITY", "APPARTHOTEL", "APPART-HOTEL",
    "APPART HOTEL", "PIERRE & VACANCES", "PIERRE ET VACANCES", "PV EXPLOITATION",
    "ODALYS", "NEMEA", "VILLAGE VACANCES", "MAEVA", "ADAGIO", "CITADINES",
    "SEJOURS & AFFAIRES", "SÉJOURS & AFFAIRES", "ZENITUDE", "DOMITYS", "LES SENIORIALES"
]

# Mots-clés normalisés (sans accents, apostrophes remplacées par espace)
INDICES_EXCLUSION_GITES_GLOBAL = [
    "GITE", "GITES", "CHAMBRE D HOTE", "CHAMBRES D HOTE", "CHAMBRE D HOTES", "CHAMBRES D HOTES",
    "MAISON D HOTE", "MAISONS D HOTE", "MAISON D HOTES", "MAISONS D HOTES",
    "TABLE D HOTE", "TABLES D HOTE", "TABLE D HOTES", "TABLES D HOTES",
    "BED AND BREAKFAST", "BED & BREAKFAST", "AIRBNB", "ABRITEL",
    "MEUBLE DE TOURISME", "MEUBLES DE TOURISME", "LOCATION SAISONNIERE", "LOCATIONS SAISONNIERES",
    "CAMPING", "CARAVANING", "MOBIL HOME", "MOBILHOME", "YOURTE", "ROULOTTE", "TINY HOUSE",
    "CONCIERGERIE", "LMNP", "LMP "
]

INDICES_EXCLUSION_PARTICULIERS_HOTELS = INDICES_EXCLUSION_GITES_GLOBAL + [
    "BNB", "BOOKING", "MEUBLE ", "LOCATION", "LOCATIONS", "LOCATIF",
    "SAISONNIER", "SAISONNIERE", "HEBERGEMENT", "CHAMBRE ", "CHAMBRES ",
    "APPART", "APPARTHOTEL", "APPART HOTEL", "APPARTCITY", "APPART CITY",
    "RESIDENCE", "PIERRE & VACANCES", "PIERRE ET VACANCES", "PV EXPLOITATION",
    "ODALYS", "NEMEA", "VILLAGE VACANCES", "MAEVA", "ADAGIO", "CITADINES",
    "SEJOURS & AFFAIRES", "ZENITUDE", "DOMITYS", "LES SENIORIALES",
    "PARC RESIDENTIEL", "CHALET", "CABANE", "INSOLITE", "LODGE",
    "STUDIO", "VILLA ", "MAISON DE VACANCES", "SCI ",
    "SERGIC", "TWENTY CAMPUS", "STUDEA", "NEXITY", "IMMOBILIER", "GESTION LOCATIVE",
    "LONGUERE", "LONGERE", "CHAUMIERE", "BERGERIE", "GRANGE", "PRESSOIR", "COLOMBIER", "FERME "
]

INDICES_HOTEL_PRO = [
    "HOTEL", "HOSTELLERIE", "LOGIS HOTEL", "AUBERGE DE JEUNESSE", "HOSTEL", "FUAJ",
    "IBIS", "NOVOTEL", "MERCURE", "CAMPANILE", "KYRIAD", "B&B HOTEL", "PREMIERE CLASSE",
    "BEST WESTERN", "BRIT HOTEL", "THE ORIGINALS", "GOLDEN TULIP", "HOLIDAY INN", "PULLMAN", "SOFITEL",
    "ACCOR", "BARRIERE", "RADISSON", "MARRIOTT", "FASTHOTEL", "HOTEL F1", "HOTELF1"
]

ENSEIGNES_HOTEL_CONFIRMEES = [
    "IBIS", "NOVOTEL", "MERCURE", "CAMPANILE", "KYRIAD", "B&B HOTEL", "PREMIERE CLASSE",
    "BEST WESTERN", "BRIT HOTEL", "THE ORIGINALS", "LOGIS HOTEL", "GOLDEN TULIP",
    "HOLIDAY INN", "PULLMAN", "SOFITEL", "ACCOR", "BARRIERE", "RADISSON", "MARRIOTT",
    "FASTHOTEL", "HOTEL F1", "HOTELF1"
]

ETOILES_PAR_ENSEIGNE = [
    (["SOFITEL", "PULLMAN", "ROYAL BARRIERE", "NORMANDY BARRIERE", "BARRIERE LE ROYAL", "BARRIERE LE NORMANDY"], 5),
    (["MERCURE", "NOVOTEL", "BEST WESTERN PLUS", "GOLDEN TULIP", "HOLIDAY INN", "RADISSON", "MGALLERY", "MARRIOTT"], 4),
    (["IBIS STYLES", "KYRIAD", "CAMPANILE", "BEST WESTERN", "BRIT HOTEL", "THE ORIGINALS", "LOGIS HOTEL", "LOGIS HÔTEL"], 3),
    (["IBIS BUDGET", "B&B HOTEL", "PREMIERE CLASSE", "PREMIÈRE CLASSE", "FASTHOTEL"], 2),
    (["IBIS "], 3),
    (["HOTEL F1", "HOTELF1"], 1),
]

MOTS_EXCLUSION_FASTFOOD_NUIT_BIERE = [
    # Restauration rapide
    "FAST FOOD", "FAST-FOOD", "KEBAB", "TACOS", "O'TACOS", "NAAN", "CHEESE NAAN", "FRITERIE", "STREET FOOD",
    "MCDONALD", "BURGER KING", "KFC", "SUBWAY", "QUICK ", "DOMINO'S", "DOMINOS", "FIVE GUYS", "POPEYES",
    # Bars de nuit / Discothèques / Chichas / Cocktails tardifs
    "BAR DE NUIT", "NIGHT CLUB", "NIGHTCLUB", "DISCOTHEQUE", "DISCOTHÈQUE",
    "BOITE DE NUIT", "BOÎTE DE NUIT", "CHICHA", "SHISHA", "BAR A COCKTAIL", "BAR À COCKTAIL",
    "COCKTAIL BAR", "KARAOKE", "KARAOKÉ", "LOUNGE BAR",
    # Bars à bière / Caves à bière / Pubs / Microbrasseries
    "BAR A BIERE", "BAR À BIÈRE", "BAR A BIERES", "BAR À BIÈRES",
    "CAVE A BIERE", "CAVE À BIÈRE", "BIERE", "BIÈRE", "BIERES", "BIÈRES",
    "BEER", "BEERS", "TAPROOM", "BREWERY", "MICROBRASSERIE", "MICRO-BRASSERIE",
    "V AND B", "V&B", "V & B", "CERVOISERIE", "DELIRIUM", "BERTHOM", "3 BRASSEURS", "MY BEERS",
    "IRISH PUB", "PUB "
]

MOTS_BRASSERIE = [
    "BRASSERIE", "BISTROT", "COMPTOIR", "GRAND CAFE", "GRAND CAFÉ", "CAFE RESTAURANT",
    "CAFÉ RESTAURANT", "COFFEE", "SALON DE THE", "SALON DE THÉ", "TAVERNE", "GLACIER"
]

INDICES_TABAC_PMU = [
    "TABAC", "PMU", "FDJ", "PRESSE", "LOTO", "CIVETTE",
    "LE NARVAL", "LE BRAZZA", "LE BALTO", "CAFE DE LA GARE", "CAFÉ DE LA GARE",
    "CAFE DU COMMERCE", "CAFÉ DU COMMERCE", "CAFE DE LA PLACE", "CAFÉ DE LA PLACE"
]

INDICES_GRAND_AXE = [
    "ROUTE NATIONALE", "RN ", "RN13", "RN14", "RN158", "RN12", "RN174", "RN175",
    "N13", "N14", "N158", "N12", "N174", "N175", "RN165", "RN166", "RN137", "RN24", "RN176", "N165", "N166", "N137", "N24", "N176", "A13", "A84", "A81", "A28", "A29"
]

INDICES_EXCLUSION_SPORT = [
    "CROSSFIT", "EQUITATION", "ÉQUITATION", "CENTRE EQUESTRE", "CENTRE ÉQUESTRE",
    "PONEY CLUB", "FITNESS", "MUSCULATION", "BASIC-FIT", "KEEPCOOL", "L'ORANGE BLEUE"
]

INDICES_EXCLUSION_FAUX_CASINO = [
    "SUPERMARCHE", "SUPERMARCHÉ", "GEANT", "GÉANT", "MONOPRIX", "FRANPRIX", "SPAR",
    "VIVAL", "SHOP", "DISTRIBUTION", "ALIMENTATION", "EPICERIE", "ÉPICERIE",
    "FDJ", "FRANCAISE DES JEUX", "FRANÇAISE DES JEUX", "PMU", "PARI", "LOTO", "TABAC"
]

INDICES_CENTRE_COMMERCIAL = [
    "CENTRE COMMERCIAL", "GALERIE", "C.C", "CC ", "ZAC ", "ZONE COMMERCIALE",
    "PARC D'ACTIVITE", "PARC D ACTIVITE", "RIVES DE L'ORNE", "DOCKS VAUBAN",
    "SAINT-SEVER", "SAINT SEVER", "MONDEVILLE 2", "COTE DE NACRE", "CÔTE DE NACRE",
    "GRAND CAP", "MONT GAILLARD", "LA LEZARDE", "LA LÉZARDE", "TOURVILLE", "ALMA", "GRAND QUARTIER", "CAP MALO", "LA MADELEINE", "LANGUEUX", "K2 LORIENT", "KERLANN"
]

INDICES_TERRASSE = [
    "TERRASSE", "VERANDA", "VÉRANDA", "PATIO", "ESPLANADE", "QUAI",
    "FRONT DE MER", "DIGUE", "PLAGE", "PROMENADE", "PLACE ", "PORT "
]

INDICES_LOISIRS_FRESH_SHAKE = [
    "BOWLING", "LASER", "TRAMPOLINE", "KARTING", "ZOO", "PARC ANIMALIER",
    "PARC D'ATTRACTION", "PARC D ATTRACTION", "PARC DE LOISIRS", "PARC LOISIRS",
    "FESTYLAND", "CERZA", "CHAMPREPUS", "ANGE MICHEL", "BOCASSE", "NATUROSPACE", "KINGOLAND", "BRANFERE", "BRANFÉRÉ", "COBAC PARC", "PONT SCORFF", "TREGOMEUR", "TRÉGOMEUR", "ARMORIPARK",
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

INDICES_ROUTIER = ["ROUTIER", "RELAIS ROUTIER", "LES ROUTIERS", "CENTRE ROUTIER", "AUBERGE ROUTIERE"]


def normaliser_txt(texte):
    if not texte:
        return ""
    s = unicodedata.normalize("NFD", str(texte))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = re.sub(r"[-'’_]", " ", s)
    s = re.sub(r"\s+", " ", s)
    return s.upper().strip()


def nettoyer_nom(texte, retirer_forme_juridique=False):
    if not texte:
        return ""
    t = re.sub(r"\s+", " ", str(texte)).strip()
    t = re.sub(r"\((SARL|SAS|SASU|EURL|SA|SNC|EI|SELARL|SCP)\)", "", t, flags=re.IGNORECASE).strip()
    if retirer_forme_juridique:
        t = re.sub(r"^(SARL|SASU|SAS|EURL|SNC|SA|EI|STE|STÉ|SOCIETE|SOCIÉTÉ|ETS|ETABLISSEMENTS|ÉTABLISSEMENTS)\s+", "", t, flags=re.IGNORECASE).strip()
        t = re.sub(r"\s+(SARL|SASU|SAS|EURL|SNC|SA|EI)$", "", t, flags=re.IGNORECASE).strip()
    return t.title()


def extraire_nom_commercial_et_juridique(etab, ent, info_osm=None, info_atout=None):
    enseignes = etab.get("liste_enseignes") or []
    enseigne_principale = next((e for e in enseignes if e and str(e).strip()), "")
    nom_comm = etab.get("nom_commercial") or ""
    nom_atout = (info_atout or {}).get("nom") or ""
    nom_osm = (info_osm or {}).get("nom_affiche") or ""
    brand_osm = (info_osm or {}).get("brand") or ""
    nom_juridique = ent.get("nom_raison_sociale") or ent.get("nom_complet") or ""

    candidat = nom_atout or nom_osm or enseigne_principale or nom_comm or brand_osm or nom_juridique or "Établissement"
    est_fallback_juridique = (candidat == nom_juridique)
    nom_affiche = nettoyer_nom(candidat, retirer_forme_juridique=est_fallback_juridique)
    nom_jur_propre = nettoyer_nom(nom_juridique)
    if nom_jur_propre.upper() == nom_affiche.upper():
        nom_jur_propre = ""
    return nom_affiche, nom_jur_propre


def est_structure_marche_public(nom, nature_juridique="", categorie=""):
    nom_up = (nom or "").upper()
    est_sante = (
        categorie == "EHPAD / Hôpital / Clinique"
        or any(k in nom_up for k in INDICES_HOPITAL)
        or any(k in nom_up for k in ["EHPAD", "MAISON DE RETRAITE", "RESIDENCE SENIOR", "RÉSIDENCE SENIOR"])
    )
    if est_sante:
        # On autorise les hôpitaux publics (CH, CHU, CHI) et EHPAD de groupes
        return any(mot in nom_up for mot in ["SODEXO", "ELIOR", "COMPASS", "API RESTAURATION", "CONVIVIO", "RESTORIA"])
    nj = str(nature_juridique or "")
    if nj.startswith("7") or nj.startswith("4"):
        return True
    return any(mot in nom_up for mot in MOTS_EXCLUSION_PUBLIC)


def est_exclu_fastfood_nuit_biere(nom, nom_jur, categorie, info_osm=None):
    if categorie not in ("Bar / Café", "Restaurant", "Brasserie ou Café-Restaurant"):
        return False
    texte = f"{nom or ''} {nom_jur or ''}".upper()
    if any(mot in texte for mot in MOTS_EXCLUSION_FASTFOOD_NUIT_BIERE):
        return True
    if info_osm:
        # Un établissement nommé Brasserie ou Restaurant ne doit pas être exclu si un contributeur OSM l'a tagué en pub
        est_brasserie_ou_resto = (categorie == "Restaurant") or any(k in texte for k in ["BRASSERIE", "RESTAURANT", "BISTROT"])
        if info_osm.get("amenity") in ("fast_food", "nightclub"):
            return True
        if info_osm.get("amenity") == "pub" and not est_brasserie_ou_resto:
            return True
        # Exclure les bars qui n'ouvrent que le soir (à partir de 17h) d'après OpenStreetMap
        if categorie == "Bar / Café":
            hor = (info_osm.get("horaires") or "").upper()
            if hor and "24/7" not in hor:
                ouvre_matin = any(h in hor for h in ["06:", "07:", "08:", "09:", "10:", "11:", "12:", "13:", "14:"])
                ouvre_soir = any(h in hor for h in ["17:", "18:", "19:", "20:", "21:", "22:"])
                if ouvre_soir and not ouvre_matin:
                    return True
    return False


def extraire_etoiles_hotel(nom, nom_jur, info_osm=None, info_atout=None):
    # 0. Classement officiel Atout France (source gouvernementale la plus fiable)
    if info_atout and int(info_atout.get("etoiles") or 0) >= 1:
        return int(info_atout["etoiles"])

    # 1. Tag OSM "stars"
    raw_stars = str((info_osm or {}).get("stars") or "").strip()
    m_osm = re.search(r"([1-5])", raw_stars)
    if m_osm:
        return int(m_osm.group(1))

    # 2. Mention explicite dans le nom ou la raison sociale (ex: "3*", "4 étoiles")
    txt = f"{nom or ''} {nom_jur or ''}".upper()
    m_txt = re.search(r"\b([1-5])\s*(?:\*|ETOILE|ÉTOILE|STARS?)", txt)
    if m_txt:
        return int(m_txt.group(1))

    # 3. Enseignes nationales classées
    for mots, nb in ETOILES_PAR_ENSEIGNE:
        if any(mot in txt for mot in mots):
            return nb
    return 0


def est_auberge_de_jeunesse(nom, nom_jur, info_osm=None):
    if info_osm and info_osm.get("tourism") == "hostel":
        return True
    txt = f"{nom or ''} {nom_jur or ''}".upper()
    return any(k in txt for k in ["AUBERGE DE JEUNESSE", "HOSTEL", "FUAJ"])


def deviner_dept_par_coords(lat, lon):
    if lon < -2.10:
        return "22" if lat >= 48.18 else "56"
    if lon < -1.05:
        if lat >= 48.55:
            return "50"
        return "35" if lon < -1.15 else "53"
    if lon < -0.15 and lat < 48.50:
        return "53"
    if lon < -0.95:
        return "50"
    if lon < 0.35 and lat > 48.95:
        return "14"
    if lat <= 48.95 and lon < 0.70:
        return "61"
    if lat > 49.35 and lon >= 0.10:
        return "76"
    return "27"


# ==============================================================================
# VÉRIFICATION AUTOMATIQUE BODACC (REDRESSEMENT & LIQUIDATION JUDICIAIRES)
# ==============================================================================
def recuperer_procedures_bodacc():
    if not ACTIVER_VERIFICATION_BODACC:
        return {}

    print("\n=== VÉRIFICATION BODACC (PROCÉDURES COLLECTIVES RJ / LJ EN NORMANDIE) ===")
    annee_min = datetime.now().year - 3
    procedures_par_siren = {}

    for code_dept in DEPARTEMENTS:
        where_clause = f"familleavis='collective' AND numerodepartement='{code_dept}' AND dateparution>='{annee_min}-01-01'"
        params = urllib.parse.urlencode({
            "where": where_clause,
            "select": "dateparution,registre,jugement,typeavis_lib"
        })
        url = f"https://bodacc-datadila.opendatasoft.com/api/explore/v2.1/catalog/datasets/annonces-commerciales/exports/json?{params}"
        req = urllib.request.Request(url, headers={"User-Agent": "ProspectionCafeNormandie/12.1"})
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                records = json.loads(resp.read().decode("utf-8"))
            records.sort(key=lambda r: str(r.get("dateparution") or ""))
            for rec in records:
                reg = rec.get("registre")
                reg_str = " ".join(reg) if isinstance(reg, list) else str(reg or "")
                sirens = re.findall(r"\b\d{9}\b", reg_str.replace(" ", ""))
                if not sirens:
                    continue
                siren = sirens[0]

                jug_raw = rec.get("jugement")
                if isinstance(jug_raw, str):
                    try:
                        jug = json.loads(jug_raw)
                    except Exception:
                        jug = {"nature": jug_raw}
                elif isinstance(jug_raw, dict):
                    jug = jug_raw
                else:
                    jug = {}

                nature = str(jug.get("nature") or rec.get("typeavis_lib") or "")
                famille = str(jug.get("famille") or "")
                complement = str(jug.get("complementJugement") or "")
                txt = f"{nature} {famille} {complement}".upper()
                date_j = str(jug.get("date") or rec.get("dateparution") or "")

                if "LIQUIDATION JUDICIAIRE" in txt:
                    if "EXTINCTION DU PASSIF" in txt:
                        procedures_par_siren.pop(siren, None)
                    else:
                        procedures_par_siren[siren] = {"type": "LJ", "date": date_j, "detail": nature[:120] or "Liquidation judiciaire"}
                elif "REDRESSEMENT JUDICIAIRE" in txt or "PLAN DE REDRESSEMENT" in txt:
                    if "EXTINCTION DU PASSIF" in txt or "FIN DE REDRESSEMENT" in txt:
                        procedures_par_siren.pop(siren, None)
                    else:
                        procedures_par_siren[siren] = {"type": "RJ", "date": date_j, "detail": nature[:120] or "Redressement judiciaire"}
                elif "CLOTURE" in txt or "CLÔTURE" in txt:
                    if "INSUFFISANCE" not in txt:
                        procedures_par_siren.pop(siren, None)

            print(f"   Dept {code_dept} : {len(records)} annonces BODACC analysées.")
        except Exception as e:
            print(f"   [!] BODACC indisponible pour le {code_dept} ({e}) — poursuite sans bloquer.")

    nb_rj = sum(1 for v in procedures_par_siren.values() if v["type"] == "RJ")
    nb_lj = sum(1 for v in procedures_par_siren.values() if v["type"] == "LJ")
    print(f"-> Total SIREN actifs sous procédure identifiés : {nb_rj} RJ, {nb_lj} LJ.")
    return procedures_par_siren


# ==============================================================================
# ENRICHISSEMENT ATOUT FRANCE (HÔTELS CLASSÉS : VRAI NOM, ÉTOILES, NB CHAMBRES)
# ==============================================================================
STOPWORDS_RUE = {
    "RUE", "AVENUE", "BOULEVARD", "PLACE", "ROUTE", "CHEMIN", "IMPASSE", "ALLEE",
    "COURS", "QUAI", "PROMENADE", "ESPLANADE", "PASSAGE", "SQUARE", "VOIE", "PARC",
    "SAINT", "SAINTE", "GENERAL", "MARECHAL", "PRESIDENT", "DOCTEUR", "DE", "DU",
    "DES", "LA", "LE", "LES", "AUX", "SUR", "SOUS", "CEDEX", "BIS", "TER", "FRANCE"
}


def extraire_signature_adresse(adr):
    norm = normaliser_txt(adr)
    m_num = re.search(r"\b(\d{1,4})\b", norm)
    num = m_num.group(1) if m_num else ""
    mots = {
        m for m in norm.split()
        if len(m) >= 4 and not m.isdigit() and m not in STOPWORDS_RUE
    }
    return num, mots


def trouver_url_csv_atout_france():
    urls_api = [
        "https://www.data.gouv.fr/api/1/datasets/hebergements-collectifs-classes-en-france/",
        "https://www.data.gouv.fr/api/1/datasets/?q=hebergements+collectifs+classes+atout+france&page_size=5",
    ]
    for url_api in urls_api:
        try:
            req = urllib.request.Request(url_api, headers={"User-Agent": "ProspectionCafeNormandie/13.0"})
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            datasets = data.get("data") if isinstance(data, dict) and "data" in data else [data]
            for ds in datasets:
                if not isinstance(ds, dict):
                    continue
                for res in (ds.get("resources") or []):
                    fmt = str(res.get("format") or "").lower()
                    r_url = str(res.get("url") or "")
                    if fmt == "csv" or r_url.lower().endswith(".csv"):
                        return r_url
        except Exception:
            continue
    return ""


def recuperer_hotels_atout_france():
    if not ACTIVER_ATOUT_FRANCE:
        return defaultdict(list)

    print("\n=== ENRICHISSEMENT ATOUT FRANCE (HÔTELS CLASSÉS EN NORMANDIE) ===")
    url_csv = trouver_url_csv_atout_france()
    if not url_csv:
        print("  [!] Dataset Atout France introuvable sur data.gouv.fr — poursuite sans Atout France.")
        return defaultdict(list)

    hotels_par_cp = defaultdict(list)
    try:
        req = urllib.request.Request(url_csv, headers={"User-Agent": "ProspectionCafeNormandie/13.0"})
        with urllib.request.urlopen(req, timeout=45) as resp:
            raw = resp.read()
        try:
            texte = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            texte = raw.decode("latin-1", errors="ignore")

        premiere_ligne = texte.splitlines()[0] if texte else ""
        delim = ";" if premiere_ligne.count(";") >= premiere_ligne.count(",") else ","
        reader = csv.DictReader(io.StringIO(texte), delimiter=delim)

        nb_total = 0
        for row in reader:
            row_norm = {normaliser_txt(k): (v or "").strip() for k, v in row.items() if k}

            cp = ""
            for k, v in row_norm.items():
                if "CODE POSTAL" in k or k == "CP":
                    cp = re.sub(r"\D", "", v)[:5]
                    break
            if len(cp) != 5 or cp[:2] not in DEPARTEMENTS:
                continue

            typo = ""
            for k, v in row_norm.items():
                if "TYPOLOGIE" in k or "TYPE" in k:
                    typo = normaliser_txt(v)
                    break
            if typo and ("HOTEL" not in typo or any(x in typo for x in ["RESIDENCE", "CAMPING", "VILLAGE", "PARC"])):
                continue

            nom_comm = ""
            for k, v in row_norm.items():
                if "NOM COMMERCIAL" in k or k == "NOM":
                    nom_comm = v
                    break
            if not nom_comm:
                continue

            adr = ""
            for k, v in row_norm.items():
                if "ADRESSE" in k:
                    adr = v
                    break

            etoiles = 0
            for k, v in row_norm.items():
                if "CLASSEMENT" in k and "DATE" not in k:
                    m_st = re.search(r"([1-5])", v)
                    if m_st:
                        etoiles = int(m_st.group(1))
                    break

            chambres = 0
            for k, v in row_norm.items():
                if "CHAMBRE" in k:
                    m_ch = re.search(r"(\d+)", v)
                    if m_ch:
                        chambres = int(m_ch.group(1))
                    break

            tel = ""
            for k, v in row_norm.items():
                if "TELEPHONE" in k or "TEL" == k:
                    tel = v
                    break

            site = ""
            for k, v in row_norm.items():
                if "SITE" in k or "WEB" in k or "URL" in k:
                    site = v
                    break

            num_rue, mots_rue = extraire_signature_adresse(adr)
            hotels_par_cp[cp].append({
                "nom": nom_comm,
                "nom_norm": normaliser_txt(nom_comm),
                "adresse": adr,
                "num_rue": num_rue,
                "mots_rue": mots_rue,
                "etoiles": etoiles,
                "chambres": chambres,
                "tel": tel,
                "site": site,
            })
            nb_total += 1

        print(f"-> {nb_total} hôtels classés Atout France indexés sur les 9 départements (Normandie / Bretagne / Mayenne).")
    except Exception as e:
        print(f"  [!] Atout France indisponible ({e}) — poursuite sans bloquer.")

    return hotels_par_cp


def croiser_atout_france(adresse, nom_prelim, nom_jur, cp, hotels_atout_par_cp):
    candidats = hotels_atout_par_cp.get(cp) or []
    if not candidats:
        return None

    num_insee, mots_rue_insee = extraire_signature_adresse(adresse)
    nom_insee_norm = normaliser_txt(f"{nom_prelim or ''} {nom_jur or ''}")
    mots_nom_insee = {
        m for m in nom_insee_norm.split()
        if len(m) >= 4 and m not in {"HOTEL", "HOTELLERIE", "SARL", "SASU", "EURL", "NORMANDIE", "GRAND", "PETIT", "RELAIS", "AUBERGE"}
    }

    meilleur = None
    meilleur_score = 0

    for h in candidats:
        score_m = 0
        # 1. Correspondance par adresse exacte (retrouve le vrai nom commercial même sous une SARL juridique)
        mots_rue_communs = mots_rue_insee & h["mots_rue"]
        if mots_rue_communs:
            if num_insee and h["num_rue"] and num_insee == h["num_rue"]:
                score_m += 100
            elif len(mots_rue_communs) >= 2 or (len(mots_rue_communs) == 1 and len(h["mots_rue"]) == 1):
                score_m += 55
            else:
                score_m += 30

        # 2. Correspondance par nom
        mots_nom_h = {
            m for m in h["nom_norm"].split()
            if len(m) >= 4 and m not in {"HOTEL", "HOTELLERIE", "NORMANDIE", "GRAND", "PETIT", "RELAIS", "AUBERGE"}
        }
        mots_nom_communs = mots_nom_insee & mots_nom_h
        if mots_nom_communs:
            score_m += 70 if len(mots_nom_communs) >= 2 else 45

        if score_m > meilleur_score:
            meilleur_score = score_m
            meilleur = h

    return meilleur if meilleur_score >= 55 else None


# ==============================================================================
# ENRICHISSEMENT OPENSTREETMAP (GRILLE RAPIDE + LABELS)
# ==============================================================================
def requete_overpass_avec_secours(query):
    data = urllib.parse.urlencode({"data": query}).encode("utf-8")
    dernier_err = None
    for url in OVERPASS_URLS:
        req = urllib.request.Request(url, data=data, headers={"User-Agent": "ProspectionCafeNormandie/13.0"})
        try:
            with urllib.request.urlopen(req, timeout=55) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            dernier_err = e
            time.sleep(1.5)
    raise dernier_err or RuntimeError("Aucun serveur Overpass disponible")


def recuperer_donnees_osm_normandie():
    if not ACTIVER_ENRICHISSEMENT_OSM:
        return defaultdict(list), [], []

    print("\n=== ENRICHISSEMENT OPENSTREETMAP (9 requêtes par département) ===")
    grille_chr = defaultdict(list)
    casernes = []
    loisirs_osm = []
    osm_vus = set()
    nb_chr_total = 0

    for code_dept, bbox in BBOX_DEPARTEMENTS.items():
        query = f"""
        [out:json][timeout:45];
        (
          node["amenity"~"restaurant|cafe|bar|pub|fast_food|ice_cream|fire_station|casino|hospital|clinic|nursing_home|social_facility"]({bbox});
          way["amenity"~"restaurant|cafe|bar|pub|fast_food|ice_cream|fire_station|casino|hospital|clinic|nursing_home|social_facility"]({bbox});
          node["tourism"~"hotel|hostel|theme_park|zoo|aquarium"]({bbox});
          way["tourism"~"hotel|hostel|theme_park|zoo|aquarium"]({bbox});
          node["leisure"~"bowling_alley|amusement_arcade|trampoline_park|water_park"]({bbox});
          way["leisure"~"bowling_alley|amusement_arcade|trampoline_park|water_park"]({bbox});
          node["shop"~"bakery|pastry|tobacco|newsagent"]({bbox});
          way["shop"~"bakery|pastry|tobacco|newsagent"]({bbox});
        );
        out center tags;
        """
        try:
            payload = requete_overpass_avec_secours(query)
            elements = payload.get("elements", [])
            nb_chr_dept = 0

            for el in elements:
                cle_el = (el.get("type"), el.get("id"))
                if cle_el in osm_vus:
                    continue
                osm_vus.add(cle_el)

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
                    dept_c = cp_c[:2] if len(cp_c) >= 2 and cp_c[:2] in DEPARTEMENTS else code_dept
                    pts_zone = 10 if (cp_c in CP_BORD_DE_MER or cp_c in CP_GRANDES_VILLES) else (5 if cp_c in CP_VILLES_MOYENNES else 0)
                    casernes.append({
                        "siret": f"CASERNE-OSM-{el.get('id')}",
                        "nom": nom_caserne,
                        "nom_juridique": "",
                        "categorie": "Caserne de pompiers",
                        "dept": dept_c,
                        "cp": cp_c,
                        "ville": ville_c,
                        "adresse": adresse_c or f"Secteur ({dept_c})",
                        "lat": round(lat, 5),
                        "lon": round(lon, 5),
                        "effectif": "Amicale / Foyer",
                        "dirigeant": "Président Amicale / Chef de centre",
                        "tel": tags.get("phone") or tags.get("contact:phone") or "",
                        "site": tags.get("website") or "",
                        "nb_chambres": 0,
                        "chambres_estime": False,
                        "etoiles": 0,
                        "score": min(100, 18 + 7 + 15 + pts_zone),
                        "score_fs": 0,
                        "kg_estimes": 100,
                        "fresh_shake": False,
                        "fresh_shake_raison": "",
                        "procedure": "", "procedure_date": "", "procedure_detail": "",
                        "flags": {
                            "plus_100kg": True, "terrasse_cc": False, "hotel_resto": False,
                            "boulang_snack_parking": False, "ouvert_7j": True,
                            "contrat_libre": True, "contrat_bloque": False, "fresh_shake": False, "est_chaine": False,
                            "maitre_restaurateur": False, "routier": False,
                            "michelin": False, "gault_millau": False, "routard": False,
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
                    dept_l = cp_l[:2] if len(cp_l) >= 2 and cp_l[:2] in DEPARTEMENTS else code_dept
                    type_l = tags.get("tourism") or tags.get("leisure") or "Loisirs"
                    pts_zone_fs = 30 if (cp_l in CP_BORD_DE_MER or cp_l in CP_GRANDES_VILLES) else (15 if cp_l in CP_VILLES_MOYENNES else 0)
                    loisirs_osm.append({
                        "siret": f"LOISIR-OSM-{el.get('id')}",
                        "nom": nettoyer_nom(nom_l),
                        "nom_juridique": "",
                        "categorie": "Parcs, Zoos & Loisirs",
                        "dept": dept_l,
                        "cp": cp_l,
                        "ville": nettoyer_nom(ville_l),
                        "adresse": f"{cp_l} {ville_l}".strip() or f"Secteur ({dept_l})",
                        "lat": round(lat, 5),
                        "lon": round(lon, 5),
                        "effectif": "Site de loisirs",
                        "dirigeant": "",
                        "tel": tags.get("phone") or tags.get("contact:phone") or "",
                        "site": tags.get("website") or "",
                        "nb_chambres": 0,
                        "chambres_estime": False,
                        "etoiles": 0,
                        "score": 25,
                        "score_fs": min(100, 40 + pts_zone_fs + 15 + 15),
                        "kg_estimes": 50,
                        "fresh_shake": True,
                        "fresh_shake_raison": f"Site de loisirs ({type_l})",
                        "procedure": "", "procedure_date": "", "procedure_detail": "",
                        "flags": {
                            "plus_100kg": False, "terrasse_cc": True, "hotel_resto": False,
                            "boulang_snack_parking": False, "ouvert_7j": True,
                            "contrat_libre": False, "contrat_bloque": False, "fresh_shake": True, "est_chaine": False,
                            "maitre_restaurateur": False, "routier": False,
                            "michelin": False, "gault_millau": False, "routard": False,
                        },
                    })
                else:
                    nom_osm = tags.get("name") or ""
                    tags_concat = " ".join(str(v) for k, v in tags.items() if any(w in k.lower() for w in ["award", "guide", "michelin", "description", "note", "name"])).upper()
                    cell = (round(lat, 2), round(lon, 2))
                    grille_chr[cell].append({
                        "nom": nom_osm.upper(),
                        "nom_affiche": nom_osm,
                        "brand": tags.get("brand") or "",
                        "amenity": tags.get("amenity") or "",
                        "tourism": tags.get("tourism") or "",
                        "shop": tags.get("shop") or "",
                        "housenumber": (tags.get("addr:housenumber") or "").strip(),
                        "stars": tags.get("stars") or "",
                        "lat": lat,
                        "lon": lon,
                        "tel": tags.get("phone") or tags.get("contact:phone") or "",
                        "site": tags.get("website") or tags.get("contact:website") or "",
                        "terrasse": tags.get("outdoor_seating") in ["yes", "terrace"],
                        "chambres": tags.get("rooms") or "",
                        "horaires": tags.get("opening_hours") or "",
                        "tags_labels": tags_concat,
                    })
                    nb_chr_dept += 1
                    nb_chr_total += 1

            print(f"   Dept {code_dept} : {nb_chr_dept} points CHR indexés.")
        except Exception as e:
            print(f"   [!] OSM indisponible pour le dept {code_dept} ({e}) — poursuite.")
        time.sleep(2.0)

    print(f"-> Total OSM : {nb_chr_total} points CHR, {len(casernes)} casernes et {len(loisirs_osm)} sites de loisirs.")
    return grille_chr, casernes, loisirs_osm


def osm_compatible_categorie(pt, categorie):
    if not categorie:
        return False
    am = pt.get("amenity") or ""
    tr = pt.get("tourism") or ""
    sh = pt.get("shop") or ""
    if categorie == "Hôtels":
        return tr in ("hotel", "hostel")
    if categorie == "Boulangerie":
        return sh in ("bakery", "pastry")
    if categorie == "Bar / Café":
        return am in ("cafe", "bar", "pub") or sh in ("tobacco", "newsagent")
    if categorie in ("Restaurant", "Brasserie ou Café-Restaurant"):
        return am in ("restaurant", "cafe", "bar", "fast_food", "ice_cream")
    if categorie == "EHPAD / Hôpital / Clinique":
        return am in ("hospital", "clinic", "nursing_home", "social_facility")
    if categorie == "Casino":
        return am == "casino"
    return False


def croiser_osm_rapide(lat1, lon1, nom_candidat, grille_osm, categorie=""):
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
    mots_p = {m for m in nom_p.replace("-", " ").split() if len(m) >= 4 and m not in ["SARL", "SASU", "EURL", "HOTEL", "CAFE", "RESTAURANT", "BOULANGERIE"]}
    meilleur = None
    meilleur_score_match = 999.0

    for pt in candidats:
        dist = math.hypot(pt["lat"] - lat1, pt["lon"] - lon1)
        if dist > 0.0015:
            continue
        correspondance_nom = any(m in pt["nom"] for m in mots_p) if mots_p else False
        cat_ok = osm_compatible_categorie(pt, categorie)

        # Match accepté si :
        # 1) Nom concordant (< 120m)
        # 2) Même catégorie métier + nom OSM renseigné (< 80m) — retrouve le vrai nom d'enseigne même sous une SARL !
        # 3) Très proche (< 35m)
        if correspondance_nom:
            score_m = dist * 0.5
        elif cat_ok and pt.get("nom_affiche") and dist < 0.0009:
            score_m = dist * 0.85
        elif dist < 0.0004:
            score_m = dist
        else:
            continue

        if score_m < meilleur_score_match:
            meilleur_score_match = score_m
            meilleur = pt
    return meilleur


def evaluer_eligibilite_fresh_shake(cat_finale, nom_up, texte_complet, cp, osm_terrasse, osm_horaires, info_osm):
    if cat_finale == "Parcs, Zoos & Loisirs" or any(k in texte_complet for k in INDICES_LOISIRS_FRESH_SHAKE):
        return True, "Parc / Zoo / Bowling / Loisirs", 40

    est_chr_adapte = (
        cat_finale in ["Bar / Café", "Brasserie ou Café-Restaurant"]
        or (info_osm and info_osm.get("amenity") in ["cafe", "bar", "ice_cream"])
        or any(k in nom_up for k in ["CAFE", "CAFÉ", "BAR ", "BRASSERIE", "GLACIER", "SALON DE THE", "SALON DE THÉ", "COFFEE"])
    )
    if not est_chr_adapte:
        return False, "", 0

    if any(k in texte_complet for k in INDICES_CENTRE_COMMERCIAL):
        return True, "Bar/Brasserie en Centre Commercial", 40

    a_terrasse = osm_terrasse or any(k in texte_complet for k in INDICES_TERRASSE)
    en_bord_de_mer = (cp in CP_BORD_DE_MER) or any(k in texte_complet for k in ["PLAGE", "DIGUE", "FRONT DE MER", "PORT "])
    horaires_up = (osm_horaires or "").upper()
    ouvert_aprem = (not horaires_up) or any(h in horaires_up for h in ["14:", "15:", "16:", "24/7", "08:00-20:00", "09:00-19:00"])

    if a_terrasse and ouvert_aprem:
        return True, ("Bord de mer + Terrasse" if en_bord_de_mer else "Bar/Brasserie avec Terrasse"), 30
    return False, "", 0


# ==============================================================================
# CALCUL DU POTENTIEL (VOLUMES RÉELS + 2 SCORES CAFÉ / F&S + LABELS + RJ/LJ)
# ==============================================================================
def calculer_potentiel(nom, nom_jur, adresse, categorie, tranche_eff, cp, info_osm=None, proc_bodacc=None, info_atout=None):
    nom_up = (nom or "").upper()
    jur_up = (nom_jur or "").upper()
    adr_up = (adresse or "").upper()
    tags_osm = (info_osm or {}).get("tags_labels", "")
    texte_complet = f"{nom_up} {jur_up} {adr_up} {tags_osm}"
    rang_eff = ORDRE_EFFECTIFS.get(tranche_eff, 0)

    cat_finale = categorie
    if categorie == "Casino":
        cat_finale = "Casino"
    elif any(k in texte_complet for k in INDICES_LOISIRS_FRESH_SHAKE):
        cat_finale = "Parcs, Zoos & Loisirs"
    elif categorie in ["Restaurant", "Bar / Café"] and any(k in nom_up for k in MOTS_BRASSERIE):
        cat_finale = "Brasserie ou Café-Restaurant"
    elif any(k in nom_up for k in ["EHPAD", "CLINIQUE", "MAISON DE RETRAITE", "RESIDENCE SENIOR", "RÉSIDENCE SENIOR", "HOPITAL", "HÔPITAL", "CENTRE HOSPITALIER"]):
        cat_finale = "EHPAD / Hôpital / Clinique"

    est_residence = (cat_finale == "Hôtels") and any(k in f"{nom_up} {jur_up}" for k in INDICES_RESIDENCE_APPART)
    est_tabac_pmu = any(k in nom_up for k in INDICES_TABAC_PMU)
    est_groupe_chr = (cat_finale != "Hôtels") and any(g in f"{nom_up} {jur_up}" for g in GROUPES_NATIONAUX)
    est_groupe_ehpad = (cat_finale == "EHPAD / Hôpital / Clinique") and any(g in f"{nom_up} {jur_up}" for g in GROUPES_EHPAD)
    est_hopital = (cat_finale == "EHPAD / Hôpital / Clinique") and any(k in f"{nom_up} {jur_up}" for k in INDICES_HOPITAL)

    nb_chambres, chambres_estime = 0, False
    if cat_finale == "Hôtels":
        ch_atout = int((info_atout or {}).get("chambres") or 0)
        raw_rooms = str((info_osm or {}).get("chambres", "")).strip()
        if ch_atout > 0:
            nb_chambres, chambres_estime = ch_atout, False
        elif raw_rooms.isdigit() and int(raw_rooms) > 0:
            nb_chambres, chambres_estime = int(raw_rooms), False
        else:
            nb_chambres = {0: 15, 1: 12, 2: 20, 3: 32, 4: 48, 5: 70, 6: 100}.get(rang_eff, 120 if rang_eff >= 7 else 18)
            chambres_estime = True

    osm_terrasse = bool(info_osm and info_osm.get("terrasse"))
    osm_horaires = (info_osm or {}).get("horaires", "")

    en_littoral_ou_gv = (cp in CP_BORD_DE_MER) or (cp in CP_GRANDES_VILLES)
    en_ville_moy = cp in CP_VILLES_MOYENNES
    sur_grand_axe = any(k in texte_complet for k in INDICES_GRAND_AXE)

    flag_terrasse_cc = osm_terrasse or any(k in texte_complet for k in (INDICES_TERRASSE + INDICES_CENTRE_COMMERCIAL))
    flag_hotel_resto = (cat_finale == "Hôtels") and (not est_residence) and any(k in nom_up for k in (INDICES_HOTEL_RESTO + ["JARDINS DE", "PRESTIGE", "MANOIR", "CHATEAU", "CHÂTEAU", "SEMINAIRE", "SÉMINAIRE"]))
    flag_boulang_snack_parking = (cat_finale == "Boulangerie") and (any(k in texte_complet for k in INDICES_BOULANG_SNACK_PARKING) or rang_eff >= 3)
    flag_ouvert_7j = ("Mo-Su" in osm_horaires) or ("24/7" in osm_horaires) or any(k in nom_up for k in ["ROUTIER", "RELAIS", "7/7", "7J/7"])

    lbl_routier = any(k in texte_complet for k in INDICES_ROUTIER)
    lbl_maitre = "MAITRE RESTAURATEUR" in texte_complet or "MAÎTRE RESTAURATEUR" in texte_complet
    lbl_michelin = "MICHELIN" in tags_osm or "BIB GOURMAND" in tags_osm
    lbl_gault = "GAULT" in tags_osm and "MILLAU" in tags_osm
    lbl_routard = "ROUTARD" in tags_osm

    # --- 1. ESTIMATION VOLUMES RÉELS (KG/AN) CALIBRÉE SANS SURESTIMATION ---
    if cat_finale == "Hôtels":
        kg = int(round(nb_chambres * 2.5))
        if flag_hotel_resto:
            kg += 60 if nb_chambres >= 40 else 35
        if est_residence:
            kg = max(20, kg // 3)
    elif cat_finale == "Brasserie ou Café-Restaurant":
        if "BISTROT" in nom_up and rang_eff <= 1 and not (en_littoral_ou_gv or en_ville_moy or sur_grand_axe):
            kg = 45
        else:
            kg = {0: 100, 1: 115, 2: 145, 3: 185, 4: 240, 5: 320}.get(rang_eff, 420)
            if en_littoral_ou_gv:
                kg += 35
            elif en_ville_moy:
                kg += 15
    elif cat_finale == "Bar / Café":
        est_cafe_bourg_place = any(k in texte_complet for k in ["PLACE", "GARE", "CAFÉ DE", "CAFE DE", "GRAND RUE", "GRANDE RUE", "ROUTE DE"])
        if est_tabac_pmu:
            kg = {0: 170, 1: 195, 2: 230, 3: 265, 4: 300}.get(rang_eff, 330)
            if en_littoral_ou_gv or en_ville_moy:
                kg += 25
        elif en_littoral_ou_gv or en_ville_moy or est_cafe_bourg_place or sur_grand_axe:
            kg = {0: 95, 1: 115, 2: 145, 3: 175, 4: 210}.get(rang_eff, 240)
        else:
            kg = {0: 40, 1: 50, 2: 75, 3: 95}.get(rang_eff, 115)
    elif cat_finale == "EHPAD / Hôpital / Clinique":
        if est_hopital:
            kg = {3: 110, 4: 140, 5: 175, 6: 215, 7: 260}.get(rang_eff, 310 if rang_eff >= 8 else 120)
        else:
            kg = {0: 95, 1: 105, 2: 120, 3: 145, 4: 190, 5: 260, 6: 340}.get(rang_eff, 420 if rang_eff >= 7 else 145)
            if est_groupe_ehpad and rang_eff <= 4:
                kg = max(kg, 180)
    elif cat_finale == "Casino":
        kg = 200 if rang_eff >= 5 else 160
    elif cat_finale == "Boulangerie":
        if rang_eff <= 1 and not flag_boulang_snack_parking:
            kg = 45
        else:
            kg = {0: 40, 1: 50, 2: 75, 3: 105, 4: 145, 5: 185}.get(rang_eff, 215)
            if flag_boulang_snack_parking:
                kg += 35
    elif cat_finale == "Restaurant":
        kg = {0: 45, 1: 55, 2: 85, 3: 100, 4: 125, 5: 160}.get(rang_eff, 200)
        if lbl_routier or sur_grand_axe:
            kg = max(kg + 60, 165)
    elif cat_finale == "Caserne de pompiers":
        kg = 100
    else:
        kg = 45

    if flag_terrasse_cc and not est_residence and cat_finale not in ("Parcs, Zoos & Loisirs", "EHPAD / Hôpital / Clinique"):
        kg += 15
    if flag_ouvert_7j and cat_finale not in ("Parcs, Zoos & Loisirs", "EHPAD / Hôpital / Clinique"):
        kg += 15
    kg_estimes = max(20, kg)

    # --- 2. SCORE CAFÉ (/100) — DOUBLE VOIE (GROS VOLUMES OU HÔTEL > 30 CH.) ---
    # Pilier 1 : Cœur de potentiel (60 pts max)
    if kg_estimes >= 500:
        pts_vol = 65
    elif kg_estimes >= 300:
        pts_vol = 48
    elif kg_estimes >= 180:
        pts_vol = 32
    elif kg_estimes >= 100:
        pts_vol = 18
    else:
        pts_vol = 0

    pts_hotel = 0
    if cat_finale == "Hôtels" and not est_residence:
        if nb_chambres >= 80:
            pts_hotel = 60
        elif nb_chambres >= 50:
            pts_hotel = 48
        elif nb_chambres > 30:
            pts_hotel = 38

    pts_coeur = max(pts_vol, pts_hotel)

    # Pilier 2 : Amplificateurs de débit & Labels (15 pts max)
    pts_amp = 0
    if flag_hotel_resto:
        pts_amp += 8
    est_profil_fort_debit = (
        cat_finale == "Brasserie ou Café-Restaurant"
        or est_tabac_pmu
        or lbl_routier
        or sur_grand_axe
        or flag_boulang_snack_parking
    )
    if est_profil_fort_debit:
        pts_amp += 7
    if lbl_maitre or lbl_michelin or lbl_gault or lbl_routard:
        pts_amp += 6
    if flag_terrasse_cc and cat_finale != "Parcs, Zoos & Loisirs":
        pts_amp += 5
    pts_amp = min(15, pts_amp)

    # Pilier 3 : Structure (15 pts max)
    # Tous les hôtels (indépendants + franchises) et indépendants CHR reçoivent +15 pts
    if cat_finale == "Hôtels":
        pts_struct = -30 if est_residence else 15
    elif est_groupe_chr:
        pts_struct = -20
    elif est_groupe_ehpad or est_hopital or cat_finale == "Casino":
        pts_struct = 5
    else:
        pts_struct = 15

    # Pilier 4 : Zone géographique (10 pts max — volontairement plafonné pour ne pas écraser un gros volume rural)
    if en_littoral_ou_gv:
        pts_zone = 10
    elif en_ville_moy or sur_grand_axe:
        pts_zone = 5
    else:
        pts_zone = 0

    score_cafe = max(0, min(100, pts_coeur + pts_amp + pts_struct + pts_zone))

    # --- 3. SCORE FRESH & SHAKE (/100) ---
    est_fs, raison_fs, pts_lieu_fs = evaluer_eligibilite_fresh_shake(
        cat_finale, nom_up, texte_complet, cp, osm_terrasse, osm_horaires, info_osm
    )
    if est_fs:
        pts_zone_fs = 30 if en_littoral_ou_gv else (15 if en_ville_moy else 0)
        pts_amp_fs = 15 if (flag_ouvert_7j or not osm_horaires) else 8
        pts_indep_fs = 3 if est_groupe_chr else 15
        score_fs = min(100, pts_lieu_fs + pts_zone_fs + pts_amp_fs + pts_indep_fs)
    else:
        score_fs = 0

    # --- 4. MALUS RJ / LJ (BODACC) ---
    proc_type = (proc_bodacc or {}).get("type", "")
    proc_date = (proc_bodacc or {}).get("date", "")
    proc_detail = (proc_bodacc or {}).get("detail", "")
    if proc_type in ("RJ", "LJ"):
        score_cafe = max(0, min(15, score_cafe - 50))
        if score_fs > 0:
            score_fs = max(0, min(15, score_fs - 50))

    flags = {
        "plus_100kg": kg_estimes >= 100,
        "terrasse_cc": flag_terrasse_cc,
        "hotel_resto": flag_hotel_resto,
        "boulang_snack_parking": flag_boulang_snack_parking,
        "ouvert_7j": flag_ouvert_7j,
        "contrat_libre": False,
        "contrat_bloque": False,
        "fresh_shake": est_fs,
        "est_chaine": est_groupe_chr,
        "maitre_restaurateur": lbl_maitre,
        "routier": lbl_routier,
        "michelin": lbl_michelin,
        "gault_millau": lbl_gault,
        "routard": lbl_routard,
    }

    return (
        score_cafe, score_fs, cat_finale, kg_estimes, nb_chambres, chambres_estime,
        est_fs, raison_fs, proc_type, proc_date, proc_detail, flags
    )


def interroger_api_insee(params_extra, page=1):
    params = {"etat_administratif": "A", "per_page": 25, "page": page, **params_extra}
    url = "https://recherche-entreprises.api.gouv.fr/search?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "ProspectionCafeNormandie/12.1"})
    for tentative in range(3):
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception:
            time.sleep(1.5 * (tentative + 1))
    return {"results": [], "total_pages": 0}


def collecter_prospects():
    procedures_bodacc = recuperer_procedures_bodacc()
    hotels_atout = recuperer_hotels_atout_france()
    grille_osm, casernes_osm, loisirs_osm = recuperer_donnees_osm_normandie()
    prospects_par_siret = {}

    for c in casernes_osm:
        prospects_par_siret[c["siret"]] = c
    for l in loisirs_osm:
        prospects_par_siret[l["siret"]] = l

    print("\n=== EXTRACTION 100% EXHAUSTIVE INSEE (9 DÉPARTEMENTS (NORMANDIE / BRETAGNE / MAYENNE)) ===")
    for code_dept, nom_dept in DEPARTEMENTS.items():
        avant = len(prospects_par_siret)
        print(f"\n-> Département {code_dept} ({nom_dept})...")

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
            pts_z = 10 if (cp in CP_BORD_DE_MER or cp in CP_GRANDES_VILLES) else (5 if cp in CP_VILLES_MOYENNES else 0)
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
                "tel": "", "site": "", "nb_chambres": 0, "chambres_estime": False, "etoiles": 0,
                "score": min(100, 18 + 7 + 15 + pts_z), "score_fs": 0, "kg_estimes": 100,
                "fresh_shake": False, "fresh_shake_raison": "",
                "procedure": "", "procedure_date": "", "procedure_detail": "",
                "flags": {
                    "plus_100kg": True, "terrasse_cc": False, "hotel_resto": False,
                    "boulang_snack_parking": False, "ouvert_7j": True,
                    "contrat_libre": True, "contrat_bloque": False, "fresh_shake": False, "est_chaine": False,
                    "maitre_restaurateur": False, "routier": False,
                    "michelin": False, "gault_millau": False, "routard": False,
                },
            }

        for cible in CIBLES_NAF:
            naf = cible["naf"]
            rang_min = ORDRE_EFFECTIFS.get(cible["effectif_min"], 0)
            page = 1
            total_pages = 1

            while page <= total_pages and page <= 400:
                data = interroger_api_insee({"activite_principale": naf, "departement": code_dept}, page=page)
                if page == 1:
                    total_pages = min(400, int(data.get("total_pages") or 0))
                resultats = data.get("results", [])
                if not resultats:
                    break

                for ent in resultats:
                    nj = ent.get("nature_juridique") or ""
                    nom_ent = ent.get("nom_complet") or ent.get("nom_raison_sociale") or ""
                    if est_structure_marche_public(nom_ent, nj, cible["categorie"]):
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

                        # Vérifier que le NAF de l'établissement lui-même correspond (rejette les 55.20Z / gîtes rattachés à un siège 55.10Z)
                        naf_etab = etab.get("activite_principale") or ""
                        if naf_etab and naf_etab != naf:
                            continue

                        nom_brut_norm = normaliser_txt(f"{nom_ent} {etab.get('nom_commercial') or ''} {' '.join(etab.get('liste_enseignes') or [])}")
                        # Exclusion stricte des gîtes, chambres/tables d'hôtes, Airbnb, campings sur TOUTES les catégories
                        if any(mot in nom_brut_norm for mot in INDICES_EXCLUSION_GITES_GLOBAL):
                            continue

                        tranche = etab.get("tranche_effectif_salarie") or ent.get("tranche_effectif_salarie") or "NN"
                        rang_tranche = ORDRE_EFFECTIFS.get(tranche, 0)
                        if cible["categorie"] == "Hôtels":
                            # Exclure les particuliers / EI (1xxx), indivisions (2xxx), SCI (65xx) et structures sans salarié
                            nj_s = str(nj)
                            if nj_s.startswith("1") or nj_s.startswith("2") or nj_s.startswith("65") or rang_tranche < 1:
                                continue
                            if any(mot in nom_brut_norm for mot in INDICES_EXCLUSION_PARTICULIERS_HOTELS):
                                continue
                        elif tranche != "NN" and rang_tranche < rang_min:
                            continue

                        lat, lon = etab.get("latitude"), etab.get("longitude")
                        if not lat or not lon:
                            continue
                        lat, lon = float(lat), float(lon)

                        adresse = etab.get("geo_adresse") or etab.get("adresse") or ""
                        nom_prelim = (etab.get("liste_enseignes") or [None])[0] or etab.get("nom_commercial") or nom_ent
                        info_atout = croiser_atout_france(adresse, nom_prelim, nom_ent, cp, hotels_atout) if cible["categorie"] == "Hôtels" else None
                        info_osm = croiser_osm_rapide(lat, lon, nom_prelim, grille_osm, cible["categorie"])
                        nom_affiche, nom_jur = extraire_nom_commercial_et_juridique(etab, ent, info_osm, info_atout)
                        txt_norm = normaliser_txt(f"{nom_affiche} {nom_jur}")
                        if any(mot in txt_norm for mot in INDICES_EXCLUSION_GITES_GLOBAL):
                            continue
                        if est_structure_marche_public(nom_affiche, nj, cible["categorie"]):
                            continue
                        if est_exclu_fastfood_nuit_biere(nom_affiche, nom_jur, cible["categorie"], info_osm):
                            continue

                        if cible["categorie"] == "Casino":
                            txt_c = f"{nom_affiche} {nom_jur}".upper()
                            if "CASINO" not in txt_c or any(m in txt_c for m in INDICES_EXCLUSION_FAUX_CASINO):
                                continue

                        if cible["categorie"] == "Parcs, Zoos & Loisirs":
                            txt_s = f"{nom_affiche} {nom_jur}".upper()
                            if any(m in txt_s for m in INDICES_EXCLUSION_SPORT):
                                continue

                        etoiles_hotel = 0
                        if cible["categorie"] == "Hôtels":
                            if not info_atout and any(mot in txt_norm for mot in INDICES_EXCLUSION_PARTICULIERS_HOTELS):
                                continue
                            etoiles_hotel = extraire_etoiles_hotel(nom_affiche, nom_jur, info_osm, info_atout)
                            est_auberge = est_auberge_de_jeunesse(nom_affiche, nom_jur, info_osm)
                            est_enseigne_hotel = any(mot in txt_norm for mot in ENSEIGNES_HOTEL_CONFIRMEES)
                            a_mot_hotel_pro = any(mot in txt_norm for mot in INDICES_HOTEL_PRO)
                            # Filtrage anti-gîtes strict : garder uniquement les vrais hôtels professionnels
                            # (classés Atout France / étoiles, enseignes/franchises, auberges de jeunesse, ou société hôtelière >= 3 salariés)
                            if not (info_atout or etoiles_hotel >= 1 or est_enseigne_hotel or est_auberge or (a_mot_hotel_pro and rang_tranche >= 2)):
                                continue
                        ville = nettoyer_nom(etab.get("libelle_commune") or "")
                        siren = siret[:9]
                        proc_bodacc = procedures_bodacc.get(siren)

                        (
                            score_cafe, score_fs, cat_finale, kg_estimes, nb_chambres, ch_est,
                            est_fs, raison_fs, proc_type, proc_date, proc_detail, flags
                        ) = calculer_potentiel(
                            nom_affiche, nom_jur, adresse, cible["categorie"], tranche, cp, info_osm, proc_bodacc, info_atout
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
                            "tel": (info_osm or {}).get("tel") or (info_atout or {}).get("tel") or "",
                            "site": (info_osm or {}).get("site") or (info_atout or {}).get("site") or "",
                            "nb_chambres": nb_chambres,
                            "chambres_estime": ch_est,
                            "etoiles": etoiles_hotel,
                            "score": score_cafe,
                            "score_fs": score_fs,
                            "kg_estimes": kg_estimes,
                            "fresh_shake": est_fs,
                            "fresh_shake_raison": raison_fs,
                            "procedure": proc_type,
                            "procedure_date": proc_date,
                            "procedure_detail": proc_detail,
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
    nb_proc = sum(1 for p in liste if p.get("procedure") in ("RJ", "LJ"))
    print(f"\n=== TERMINÉ : {len(liste)} PROSPECTS EXPORTÉS ({nb_proc} EN RJ/LJ SIGNALÉS) ===")


if __name__ == "__main__":
    collecter_prospects()