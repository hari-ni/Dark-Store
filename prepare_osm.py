"""CLI: download OSM for the configured study area and write prepared data."""

from darkstore.osm_prepare import prepare_study_area

if __name__ == "__main__":
    paths = prepare_study_area()
    for name, path in paths.items():
        print(f"{name}: {path}")
