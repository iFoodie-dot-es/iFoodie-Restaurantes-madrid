import csv
import os
import time
from pathlib import Path

import requests

API_KEY = os.environ["GOOGLE_MAPS_API_KEY"]
URL = "https://places.googleapis.com/v1/places:searchText"
ARCHIVO = Path("data/distinciones.csv")
CAMPOS = ["nombre", "michelin", "verde", "repsol", "anio", "place_id", "nombre_google", "direccion"]

HEADERS = {
    "Content-Type": "application/json",
    "X-Goog-Api-Key": API_KEY,
    "X-Goog-FieldMask": "places.id,places.displayName,places.formattedAddress",
}


def buscar(nombre):
    body = {
        "textQuery": f"{nombre} Madrid",
        "languageCode": "es",
        "regionCode": "ES",
        "pageSize": 3,
    }
    r = requests.post(URL, json=body, headers=HEADERS, timeout=60)
    if r.status_code != 200:
        print(f"  ! Error {r.status_code}: {r.text[:300]}")
        return None
    lugares = r.json().get("places", [])
    return lugares[0] if lugares else None


def main():
    with open(ARCHIVO, encoding="utf-8-sig", newline="") as f:
        filas = list(csv.DictReader(f))

    for fila in filas:
        nombre = (fila.get("nombre") or "").strip()
        if not nombre:
            continue
        if (fila.get("place_id") or "").strip():
            continue  # ya resuelto
        p = buscar(nombre)
        time.sleep(0.2)
        if not p:
            print(f"SIN RESULTADO: {nombre}")
            continue
        fila["place_id"] = p["id"]
        fila["nombre_google"] = p.get("displayName", {}).get("text", "")
        fila["direccion"] = p.get("formattedAddress", "")
        print(f"{nombre}  ->  {fila['nombre_google']}  |  {fila['direccion']}")

    with open(ARCHIVO, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS, extrasaction="ignore")
        w.writeheader()
        w.writerows(filas)


if __name__ == "__main__":
    main()
