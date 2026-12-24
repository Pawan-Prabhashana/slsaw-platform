"""Build the static reference files shipped with the package.

Outputs
-------
src/slsaw/data/districts.json   25 districts: codes, trilingual names, population,
                                centroid, neighbours, ERA5 grid-cell weights
src/slsaw/data/gazetteer.json   place name (en/si/ta) -> district code
web/public/districts.geojson    simplified district outlines for the dashboard map

Source: OCHA COD-AB / COD-PS Sri Lanka, via HDX (CC BY-IGO).
"""

from __future__ import annotations

import json
import re
import zipfile

import pandas as pd
from shapely.geometry import box, mapping, shape
from shapely.ops import unary_union

from training.common import PACKAGE_DATA, RAW, ROOT, download

HDX = "https://data.humdata.org/dataset"
BOUNDARIES = (
    f"{HDX}/0bedcaf3-88cd-4591-b9d5-5d3220e26abf/resource/"
    "d0980336-8230-4dd7-b7f5-836bcb1c8a6c/download/lka_admin_boundaries.geojson.zip"
)
POPULATION = (
    f"{HDX}/e982aec3-478e-4910-ae5c-072ae2cf6933/resource/"
    "4405f46a-e4b3-4778-9290-131613a7ce71/download/lka_admpop_adm2_2023.csv"
)

# The boundary file truncates local names at 20 characters, so district names are kept here.
LOCAL_NAMES = {
    "Colombo": ("කොළඹ", "கொழும்பு"),
    "Gampaha": ("ගම්පහ", "கம்பஹா"),
    "Kalutara": ("කළුතර", "களுத்துறை"),
    "Kandy": ("මහනුවර", "கண்டி"),
    "Matale": ("මාතලේ", "மாத்தளை"),
    "Nuwara Eliya": ("නුවරඑළිය", "நுவரெலியா"),
    "Galle": ("ගාල්ල", "காலி"),
    "Matara": ("මාතර", "மாத்தறை"),
    "Hambantota": ("හම්බන්තොට", "அம்பாந்தோட்டை"),
    "Jaffna": ("යාපනය", "யாழ்ப்பாணம்"),
    "Mannar": ("මන්නාරම", "மன்னார்"),
    "Vavuniya": ("වවුනියාව", "வவுனியா"),
    "Mullaitivu": ("මුලතිව්", "முல்லைத்தீவு"),
    "Kilinochchi": ("කිලිනොච්චිය", "கிளிநொச்சி"),
    "Batticaloa": ("මඩකලපුව", "மட்டக்களப்பு"),
    "Ampara": ("අම්පාර", "அம்பாறை"),
    "Trincomalee": ("ත්‍රිකුණාමලය", "திருகோணமலை"),
    "Kurunegala": ("කුරුණෑගල", "குருநாகல்"),
    "Puttalam": ("පුත්තලම", "புத்தளம்"),
    "Anuradhapura": ("අනුරාධපුර", "அனுராதபுரம்"),
    "Polonnaruwa": ("පොළොන්නරුව", "பொலன்னறுவை"),
    "Badulla": ("බදුල්ල", "பதுளை"),
    "Monaragala": ("මොණරාගල", "மொணராகலை"),
    "Ratnapura": ("රත්නපුර", "இரத்தினபுரி"),
    "Kegalle": ("කෑගල්ල", "கேகாலை"),
}

# Spellings, landmarks and towns the press uses that are not division names.
EXTRA_PLACES = {
    "Colombo": [
        "Colombo Port",
        "Port City",
        "Galle Face",
        "Battaramulla",
        "Nugegoda",
        "Borella",
        "Maradana",
        "Pettah",
        "Fort",
        "Avissawella",
        "Mount Lavinia",
        "Dematagoda",
        "Rajagiriya",
        "Kotte",
        "Wellampitiya",
        "Mattakkuliya",
        "Grandpass",
        "බත්තරමුල්ල",
        "නුගේගොඩ",
        "මරදාන",
        "අවිස්සාවේල්ල",
    ],
    "Gampaha": [
        "Katunayake",
        "Bandaranaike International Airport",
        "BIA",
        "Kelaniya",
        "Kadawatha",
        "Ragama",
        "Kiribathgoda",
        "Muthurajawela",
        "Kerawalapitiya",
        "Yakkala",
        "Nittambuwa",
        "කටුනායක",
        "කඩවත",
        "රාගම",
        "කිරිබත්ගොඩ",
    ],
    "Kalutara": ["Aluthgama", "Wadduwa", "අලුත්ගම"],
    "Kandy": ["Peradeniya", "Nawalapitiya", "Gampola", "Katugastota", "පේරාදෙණිය", "නාවලපිටිය", "ගම්පොල"],
    "Matale": ["Sigiriya", "Knuckles", "සීගිරිය"],
    "Nuwara Eliya": [
        "Hatton",
        "Talawakelle",
        "Nanu Oya",
        "Norwood",
        "Maskeliya",
        "Laxapana",
        "හැටන්",
        "තලවකැලේ",
        "මස්කෙළිය",
    ],
    "Galle": ["Unawatuna", "Koggala", "හික්කඩුව"],
    "Matara": ["Mirissa", "මිරිස්ස"],
    "Hambantota": ["Mattala", "Yala", "Kataragama Road", "මත්තල"],
    "Jaffna": [
        "Palaly",
        "Kankesanthurai",
        "KKS",
        "Point Pedro",
        "Chavakachcheri",
        "පලාලි",
        "பலாலி",
        "பருத்தித்துறை",
        "யாழ்",
    ],
    "Trincomalee": ["Trinco", "China Bay", "Sampur"],
    "Puttalam": ["Norochcholai", "Lakvijaya", "Kalpitiya", "නොරොච්චෝලේ", "ලක්විජය"],
    "Anuradhapura": ["Mihintale", "Nochchiyagama", "මිහින්තලය"],
    "Polonnaruwa": ["Minneriya", "Habarana Road", "මින්නේරිය"],
    "Badulla": ["Ella", "Demodara", "බණ්ඩාරවෙල"],
    "Monaragala": ["Moneragala", "Kataragama", "Arugam", "කතරගම"],
    "Batticaloa": ["Kattankudy", "Batti", "காத்தான்குடி"],
    "Ampara": ["Arugam Bay", "Akkaraipattu", "ஆறுகம்பே"],
    "Ratnapura": ["Sabaragamuwa University", "Samanalawewa"],
    "Kegalle": ["Kitulgala", "Aranayake", "Kegalla"],
}
# Division names that are also ordinary words or common surnames in headlines.
AMBIGUOUS = {
    "Delft",
    "Fort",
    "Ella",
    "Kolonna",
    "Wilgamuwa",
    "Mahara",
    "Dompe",
    "Medirigiriya Road",
    "BIA",
    "KKS",
    "Mahawa",
    "Bibile Road",
    "නල්ලූර්",
    "දමන",
    "Damana",
    "Weligama Road",
}


def grid_weights(geometry, step: float = 0.25) -> list[list[float]]:
    """Share of the district covered by each ERA5 cell as [lat, lon, weight]."""
    west, south, east, north = geometry.bounds
    cells = []
    lat = round(south / step) * step - step
    while lat <= north + step:
        lon = round(west / step) * step - step
        while lon <= east + step:
            half = step / 2
            share = geometry.intersection(box(lon - half, lat - half, lon + half, lat + half)).area
            if share > 0:
                cells.append([round(lat, 2), round(lon, 2), share])
            lon += step
        lat += step
    total = sum(c[2] for c in cells)
    kept = [c for c in cells if c[2] / total >= 0.03]
    total = sum(c[2] for c in kept)
    return [[a, o, round(w / total, 4)] for a, o, w in kept]


def main() -> None:
    archive = zipfile.ZipFile(download(BOUNDARIES, RAW / "lka_admin_boundaries.geojson.zip"))
    admin2 = json.loads(archive.read("lka_admin2.geojson"))["features"]
    admin3 = json.loads(archive.read("lka_admin3.geojson"))["features"]
    population = pd.read_csv(download(POPULATION, RAW / "lka_admpop_adm2_2023.csv"), encoding="utf-8-sig")
    people = dict(zip(population["ADM2_PCODE"], population["T_TL"], strict=True))

    shapes = {f["properties"]["adm2_name"]: shape(f["geometry"]).buffer(0) for f in admin2}
    districts, outlines, gazetteer = [], [], {}
    for feature in admin2:
        props = feature["properties"]
        name, geometry = props["adm2_name"], shapes[props["adm2_name"]]
        code = props["adm2_srcid"]
        point = geometry.representative_point()
        si, ta = LOCAL_NAMES[name]
        districts.append(
            {
                "code": code,
                "desinventar": props["adm2_pcode"].replace(".", "").lower(),
                "name": name,
                "name_si": si,
                "name_ta": ta,
                "province": props["adm1_name"],
                "population": int(people[code]),
                "area_km2": round(props["area_sqkm"], 1),
                "lat": round(point.y, 4),
                "lon": round(point.x, 4),
                "neighbours": sorted(
                    f["properties"]["adm2_srcid"]
                    for f in admin2
                    if f is not feature and shapes[f["properties"]["adm2_name"]].distance(geometry) < 0.002
                ),
                "cells": grid_weights(geometry),
            }
        )
        simple = geometry.simplify(0.004)
        if simple.geom_type == "MultiPolygon":
            simple = unary_union([p for p in simple.geoms if p.area > 2e-4])
        outlines.append(
            {
                "type": "Feature",
                "properties": {"code": code, "name": name},
                "geometry": json.loads(json.dumps(mapping(simple)), parse_float=lambda v: round(float(v), 4)),
            }
        )
        for place in (name, si, ta, *EXTRA_PLACES.get(name, [])):
            gazetteer.setdefault(place, code)

    code_by_name = {d["name"]: d["code"] for d in districts}
    for feature in admin3:
        props = feature["properties"]
        names = [props["adm3_name"], props["adm3_name1"], props["adm3_name2"]]
        for raw in names:
            if not raw or len(raw) >= 19:  # truncated at source
                continue
            for part in re.split(r"[()]", raw):
                place = part.strip()
                if len(place) >= 4 and not re.search(r"\b(North|South|East|West)$", place):
                    gazetteer.setdefault(place, code_by_name[props["adm2_name"]])
    for word in AMBIGUOUS:
        gazetteer.pop(word, None)

    PACKAGE_DATA.mkdir(parents=True, exist_ok=True)
    (PACKAGE_DATA / "districts.json").write_text(
        json.dumps(districts, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (PACKAGE_DATA / "gazetteer.json").write_text(
        json.dumps(dict(sorted(gazetteer.items())), ensure_ascii=False, indent=0), encoding="utf-8"
    )
    public = ROOT / "web" / "public"
    public.mkdir(parents=True, exist_ok=True)
    (public / "districts.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": outlines}, separators=(",", ":"))
    )
    print(f"{len(districts)} districts, {len(gazetteer)} place names")


if __name__ == "__main__":
    main()
