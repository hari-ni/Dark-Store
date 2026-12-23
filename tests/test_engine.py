"""Smoke tests for OSM-backed evaluation. Placeholder map data must stay labeled."""

from darkstore.engine import StudyArea, baseline_coverage, evaluate_site, search_best_sites


def test_prepared_placeholders_are_labeled():
    area = StudyArea()
    assert "PLACEHOLDER" in area.grid["label"]
    assert "PLACEHOLDER" in area.placeholders["label"]
    assert area.meta["attribution"].startswith("© OpenStreetMap")


def test_evaluate_calculates_break_even_per_site():
    area = StudyArea()
    plot = area.placeholders["empty_plots"][0]
    other = area.placeholders["empty_plots"][1]
    first = evaluate_site(area, plot["lat"], plot["lon"], lease_rent_per_sqft=plot["lease_rent_inr_per_sqft_month"])
    second = evaluate_site(area, other["lat"], other["lon"], lease_rent_per_sqft=other["lease_rent_inr_per_sqft_month"])
    assert first["score"]["break_even_orders_per_day"] > 0
    assert first["geography"]["normal"]["covered_cells"] >= 0
    if plot["lease_rent_inr_per_sqft_month"] != other["lease_rent_inr_per_sqft_month"]:
        assert first["score"]["break_even_orders_per_day"] != second["score"]["break_even_orders_per_day"]
    cheaper = evaluate_site(area, plot["lat"], plot["lon"], lease_rent_per_sqft=80)
    dearer = evaluate_site(area, plot["lat"], plot["lon"], lease_rent_per_sqft=200)
    assert cheaper["score"]["break_even_orders_per_day"] < dearer["score"]["break_even_orders_per_day"]


def test_changing_capture_share_changes_volume():
    area = StudyArea()
    plot = area.placeholders["empty_plots"][0]
    baseline = evaluate_site(area, plot["lat"], plot["lon"])
    area.assumptions["capture_share"] = 0.8
    area._existing_cache = {}
    changed = evaluate_site(area, plot["lat"], plot["lon"])
    assert changed["score"]["weighted"]["store_volume"] != baseline["score"]["weighted"]["store_volume"]


def test_search_returns_shortlists():
    area = StudyArea()
    result = search_best_sites(area)
    assert "approach_a" in result
    assert "approach_b" in result
    assert "candidates" in result
    for item in result["candidates"]:
        assert "score" in item
        assert "geography" in item
        assert "assumptions_used" in item
        assert item["score"]["break_even_orders_per_day"] > 0
        assert "normal" in item["geography"]


def test_baseline_coverage_is_available_before_site_selection():
    area = StudyArea()
    coverage = baseline_coverage(area)
    assert coverage["existing_cell_ids"]["normal"]
    payload = area.public_map_payload()
    assert payload["baseline_coverage"]["existing_cell_ids"]["normal"]


def test_search_bbox_limits_plots_to_region():
    area = StudyArea()
    plot = area.placeholders["empty_plots"][0]
    bbox = {
        "south": plot["lat"] - 0.002,
        "north": plot["lat"] + 0.002,
        "west": plot["lon"] - 0.002,
        "east": plot["lon"] + 0.002,
    }
    result = search_best_sites(area, bbox=bbox)
    ids = {item["plot_id"] for item in result["candidates"]}
    assert plot["id"] in ids or result["plots_in_region"] >= 1
    for item in result["candidates"]:
        match = next(plot_row for plot_row in area.placeholders["empty_plots"] if plot_row["id"] == item["plot_id"])
        assert bbox["south"] <= match["lat"] <= bbox["north"]
        assert bbox["west"] <= match["lon"] <= bbox["east"]
    outside = search_best_sites(
        area,
        bbox={"south": 0, "north": 0.1, "west": 0, "east": 0.1},
    )
    assert outside["plots_in_region"] == 0
    assert outside["empty_message"]
