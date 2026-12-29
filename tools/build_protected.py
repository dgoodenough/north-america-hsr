"""South Florida's protected land, which the plan's lines go round (tools/build_links.py ROUTES).

    python tools/build_protected.py      # needs the network; the result is in git

From the USGS Protected Areas Database (PAD-US), units over 4,000 acres: everything managed for nature (GAP status
1 and 2, easements on farms aside), and the Everglades, Big Cypress, Lake Okeechobee and reservation units in KEEP
whatever their status. Outlines are simplified to about 300 m. Writes data/network/florida_protected.json, which
the tests hold the links to.
"""
import json
import os
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = ("https://services.arcgis.com/v01gqwM5QqNysAAi/arcgis/rest/services/"
       "PADUS_Protection_Status_by_GAP_Status_Code/FeatureServer/0/query")
BOX = "-82.8,25.0,-80.0,28.2"
KEEP = ("Everglades and Francis", "Everglades National", "Water Conservation", "Big Cypress", "Holey Land", "Miccosukee",
        "Seminole", "Stormwater Treatment", "Lake Okeechobee", "J. W. Corbett", "Dupuis", "Corkscrew", "Dinner Island",
        "Brighton", "Fisheating", "Rotenberger", "Okaloacoochee", "Fred C. Babcock", "Picayune", "Fakahatchee")


def wanted(p):
    name, kind = p["Unit_Nm"] or "", p["DesTp_Desc"] or ""
    nature = p["GAP_Sts"][:1] in "12" and "WRP" not in name and "Easement" not in kind and "Marine" not in kind
    return nature or name.startswith(KEEP)


def size(ring):
    """A ring's longer side, in degrees."""
    xs, ys = zip(*ring)
    return max(max(xs) - min(xs), max(ys) - min(ys))


def main():
    q = {"where": "GIS_Acres>4000", "geometry": BOX, "geometryType": "esriGeometryEnvelope", "inSR": 4326, "outSR": 4326,
         "maxAllowableOffset": 0.003, "geometryPrecision": 3, "outFields": "Unit_Nm,GAP_Sts,DesTp_Desc",
         "orderByFields": "OBJECTID", "resultRecordCount": 2000, "f": "geojson"}
    with urllib.request.urlopen(f"{URL}?{urllib.parse.urlencode(q)}", timeout=120) as r:
        units = [x for x in json.load(r)["features"] if wanted(x["properties"])]
    out = []
    for x in units:
        g = x["geometry"]
        parts = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        parts = [[r for r in p if size(r) > 0.01] for p in parts if size(p[0]) > 0.01]   # not islets and slivers under 1 km
        if parts:
            out.append({"name": x["properties"]["Unit_Nm"], "polygons": parts})
    with open(os.path.join(ROOT, "data", "network", "florida_protected.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, separators=(",", ":"))
    print(len(out), "protected units")


if __name__ == "__main__":
    main()
