import csv
import json
import os
import time
from datetime import datetime, timezone
from math import asin, cos, radians, sin, sqrt
from pathlib import Path

import requests

API_KEY = os.environ["GOOGLE_MAPS_API_KEY"]
URL_BUSCAR = "https://places.googleapis.com/v1/places:searchText"
URL_DETALLE = "https://places.googleapis.com/v1/places/"
MAX_PAGES = int(os.environ.get("MAX_PAGES", "1"))
OUT = Path("docs/data/restaurantes.json")
DISTINCIONES = Path("data/distinciones.csv")

BARRIOS = {
    "Salamanca": "barrio de Salamanca, Madrid",
    "Chamberí": "Chamberí, Madrid",
    "Malasaña": "Malasaña, Madrid",
    "Chueca": "Chueca, Madrid",
    "La Latina": "La Latina, Madrid",
    "Centro / Sol": "Sol, Centro, Madrid",
    "Lavapiés": "Lavapiés, Madrid",
    "Retiro": "Retiro, Madrid",
    "Chamartín": "Chamartín, Madrid",
    "Tetuán": "Tetuán, Madrid",
    "Argüelles": "Argüelles, Madrid",
    "Moncloa": "Moncloa, Madrid",
    "Conde de Orgaz": "Conde de Orgaz, Madrid",
    "Hortaleza": "Hortaleza, Madrid",
    "Ibiza (Retiro)": "Ibiza, Retiro, Madrid",
}

# Punto central aproximado (lat, lng) y radio en metros de cada zona.
# Se usa para asignar barrio a los restaurantes que no lo tienen.
# Ajusta estos números si ves restaurantes en el barrio equivocado.
BARRIOS_GEO = {
    "Salamanca": (40.4300, -3.6780, 1300),
    "Chamberí": (40.4340, -3.7030, 1100),
    "Malasaña": (40.4265, -3.7040, 500),
    "Chueca": (40.4225, -3.6975, 450),
    "La Latina": (40.4110, -3.7090, 550),
    "Centro / Sol": (40.4170, -3.7035, 500),
    "Lavapiés": (40.4090, -3.7010, 550),
    "Retiro": (40.4150, -3.6800, 1000),
    "Chamartín": (40.4590, -3.6780, 1600),
    "Tetuán": (40.4600, -3.6990, 1200),
    "Argüelles": (40.4310, -3.7145, 700),
    "Moncloa": (40.4350, -3.7190, 800),
    "Conde de Orgaz": (40.4720, -3.6290, 1200),
    "Hortaleza": (40.4730, -3.6450, 2000),
    "Ibiza (Retiro)": (40.4205, -3.6700, 600),
}

COCINAS = {
    "Mediterránea": "mediterráneo",
    "Española": "español",
    "Japonesa": "japonés",
    "Italiana": "italiano",
    "Mexicana": "mexicano",
    "Peruana": "peruano",
    "China": "chino",
    "India": "indio",
    "Árabe": "árabe",
    "Americana": "americano",
}

FIELDS_BUSCAR = ",".join([
    "places.id",
    "places.displayName",
    "places.formattedAddress",
    "places.location",
    "places.rating",
    "places.userRatingCount",
    "places.priceLevel",
    "places.primaryTypeDisplayName",
    "places.googleMapsUri",
    "places.businessStatus",
    "nextPageToken",
])

FIELDS_DETALLE = ",".join([
    "id",
    "displayName",
    "formattedAddress",
    "location",
    "rating",
    "userRatingCount",
    "priceLevel",
    "primaryTypeDisplayName",
    "googleMapsUri",
    "businessStatus",
])

PRECIO = {
    "PRICE_LEVEL_FREE": 0,
    "PRICE_LEVEL_INEXPENSIVE": 1,
    "PRICE_LEVEL_MODERATE": 2,
    "PRICE_LEVEL_EXPENSIVE": 3,
    "PRICE_LEVEL_VERY_EXPENSIVE": 4,
}


def distancia_m(lat1, lng1, lat2, lng2):
    r = 6371000
    p1, p2 = radians(lat1), radians(lat2)
    dp = p2 - p1
    dl = radians(lng2 - lng1)
    a = sin(dp / 2) ** 2 + cos(p1) * cos(p2) * sin(dl / 2) ** 2
    return 2 * r * asin(sqrt(a))


def asignar_barrio(lat, lng):
    mejor, mejor_ratio = None, None
    for nombre, (blat, blng, radio) in BARRIOS_GEO.items():
        ratio = distancia_m(lat, lng, blat, blng) / radio
        if ratio <= 1 and (mejor_ratio is None or ratio < mejor_ratio):
            mejor, mejor_ratio = nombre, ratio
    return mejor


def construir(p):
    loc = p.get("location", {})
    return {
        "id": p["id"],
        "nombre": p.get("displayName", {}).get("text", ""),
        "direccion": p.get("formattedAddress", ""),
        "lat": loc.get("latitude"),
        "lng": loc.get("longitude"),
        "rating": p.get("rating"),
        "resenas": p.get("userRatingCount", 0),
        "precio": PRECIO.get(p.get("priceLevel")),
        "tipo": p.get("primaryTypeDisplayName", {}).get("text", ""),
        "url": p.get("googleMapsUri", ""),
        "barrios": [],
        "cocinas": [],
        "michelin": "",
        "estrellas": 0,
        "verde": False,
        "repsol": 0,
    }


def buscar(query):
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": API_KEY,
        "X-Goog-FieldMask": FIELDS_BUSCAR,
    }
    token = None
    for _ in range(MAX_PAGES):
        body = {
            "textQuery": query,
            "languageCode": "es",
            "regionCode": "ES",
            "pageSize": 20,
            "includedType": "restaurant",
        }
        if token:
            body["pageToken"] = token
        r = requests.post(URL_BUSCAR, json=body, headers=headers, timeout=60)
        if r.status_code != 200:
            print(f"  ! Error {r.status_code} en '{query}': {r.text[:300]}")
            return
        data = r.json()
        for p in data.get("places", []):
            yield p
        token = data.get("nextPageToken")
        if not token:
            return
        time.sleep(0.3)


def detalle(place_id):
    headers = {"X-Goog-Api-Key": API_KEY, "X-Goog-FieldMask": FIELDS_DETALLE}
    r = requests.get(
        URL_DETALLE + place_id,
        headers=headers,
        params={"languageCode": "es", "regionCode": "ES"},
        timeout=60,
    )
    if r.status_code != 200:
        print(f"  ! Error {r.status_code} en detalle {place_id}: {r.text[:300]}")
        return None
    return r.json()


def cargar_distinciones():
    res = {}
    if not DISTINCIONES.exists():
        return res
    with open(DISTINCIONES, encoding="utf-8-sig", newline="") as f:
        for fila in csv.DictReader(f):
            pid = (fila.get("place_id") or "").strip()
            if not pid:
                continue
            michelin = (fila.get("michelin") or "").strip()
            m = michelin.lower()
            estrellas = 0
            if "estrella" in m and m[:1] in ("1", "2", "3"):
                estrellas = int(m[:1])
            verde = (fila.get("verde") or "").strip().lower() in ("1", "si", "sí", "x", "true")
            try:
                repsol = int((fila.get("repsol") or "0").strip() or 0)
            except ValueError:
                repsol = 0
            res[pid] = {
                "michelin": michelin,
                "estrellas": estrellas,
                "verde": verde,
                "repsol": repsol,
            }
    return res


def main():
    lugares = {}
    total = len(BARRIOS) * len(COCINAS)
    n = 0

    for barrio, zona in BARRIOS.items():
        for cocina, termino in COCINAS.items():
            n += 1
            query = f"restaurante {termino} en {zona}"
            print(f"[{n}/{total}] {query}")
            for p in buscar(query):
                if p.get("businessStatus") not in (None, "OPERATIONAL"):
                    continue
                if "Madrid" not in p.get("formattedAddress", ""):
                    continue
                d = lugares.setdefault(p["id"], construir(p))
                if barrio not in d["barrios"]:
                    d["barrios"].append(barrio)
                if cocina not in d["cocinas"]:
                    d["cocinas"].append(cocina)

    distinciones = cargar_distinciones()
    print(f"Distinciones cargadas: {len(distinciones)}")

    # Restaurantes con distinción que no salieron en las búsquedas
    for pid in distinciones:
        if pid in lugares:
            continue
        p = detalle(pid)
        time.sleep(0.2)
        if not p:
            continue
        if p.get("businessStatus") not in (None, "OPERATIONAL"):
            continue
        lugares[pid] = construir(p)

    # Aplicar distinciones
    for pid, dist in distinciones.items():
        if pid in lugares:
            lugares[pid].update(dist)

    # Asignar barrio por coordenadas a los que no tienen
    asignados = 0
    for d in lugares.values():
        if d["barrios"] or d["lat"] is None or d["lng"] is None:
            continue
        b = asignar_barrio(d["lat"], d["lng"])
        if b:
            d["barrios"].append(b)
            asignados += 1
    print(f"Barrios asignados por coordenadas: {asignados}")

    salida = {
        "generado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "barrios": list(BARRIOS.keys()),
        "cocinas": list(COCINAS.keys()),
        "lugares": sorted(lugares.values(), key=lambda x: x["nombre"]),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(salida, ensure_ascii=False), encoding="utf-8")
    print(f"Guardados {len(lugares)} restaurantes en {OUT}")


if __name__ == "__main__":
    main()
