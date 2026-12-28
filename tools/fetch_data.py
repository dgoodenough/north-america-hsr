"""Download the raw files the data tools read, into data/raw/ (not in git). Files already there are kept.

    python tools/fetch_data.py

Then: build_od.py, build_zones.py, build_links.py (it fetches its own elevation tiles), build_plan.py.
data/zones/nextgen_zones.csv is in git: it comes from Texas Transit's tools/build_nextgen_zones.py (the survey's
zone shapefile, nhts.ornl.gov/od/assets/data/NextGen_OD_Zone_ESRI_11152022.zip, and the Census Bureau's 2020
county centres of population).
"""
import os
import shutil
import urllib.request

RAW = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "raw")
NE = "https://naciscdn.org/naturalearth"
CENSUS = "https://www2.census.gov/programs-surveys"
FILES = {
    "od.zip": "https://nhts.ornl.gov/od/assets/data/2022_Passenger_OD_Annual.zip",
    "ne_10m_populated_places.zip": f"{NE}/10m/cultural/ne_10m_populated_places.zip",
    "ne_10m_lakes.zip": f"{NE}/10m/physical/ne_10m_lakes.zip",
    "ne_50m_land.zip": f"{NE}/50m/physical/ne_50m_land.zip",
    "growth/cbsa-est2019-alldata.csv": f"{CENSUS}/popest/datasets/2010-2019/metro/totals/cbsa-est2019-alldata.csv",
    "growth/np2023_d1_mid.csv": f"{CENSUS}/popproj/datasets/2023/2023-popproj/np2023_d1_mid.csv",   # params.json growth
}


def main():
    for name, url in FILES.items():
        path = os.path.join(RAW, name)
        if os.path.exists(path):
            print("have", name)
            continue
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with urllib.request.urlopen(url, timeout=300) as src, open(path + ".part", "wb") as out:
            shutil.copyfileobj(src, out)
        os.replace(path + ".part", path)
        print("got ", name)


if __name__ == "__main__":
    main()
