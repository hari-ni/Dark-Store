"""Every PRD formula, using the Site X worked example and the locality break-even table."""

from __future__ import annotations

import pytest

from darkstore.calc import (
    affordable_lease_rent,
    basket_value,
    break_even_orders_per_day,
    cell_market_demand,
    counted_overlap,
    coverage_retention,
    distance_in_ride_budget_km,
    effective_speed_kmh,
    fixed_costs,
    gap_orders,
    gap_shortlist_market_demand,
    margin_per_order,
    market_demand,
    monthly_lease_rent,
    monthly_profit,
    neighbor_pushed_below_break_even,
    network_orders,
    network_passes,
    rain_warning,
    rank_passing_sites,
    ride_budget_minutes,
    round_for_display,
    score_from_condition_orders,
    site_x_market_demand,
    store_volume,
    viability_passes,
    weighted_figure,
)
from darkstore.config import load_assumptions, ride_budget_minutes as config_ride_budget


@pytest.fixture
def assumptions():
    return load_assumptions()


def test_assumptions_are_labeled_placeholders(assumptions):
    assert assumptions["label"].startswith("Note:")
    assert "placeholder" in assumptions["label"].lower() or "not measured" in assumptions["label"].lower()


def test_ride_budget_is_six_minutes(assumptions):
    budget = ride_budget_minutes(
        assumptions["delivery_promise_minutes"],
        assumptions["pick_pack_minutes"],
        assumptions["handover_minutes"],
    )
    assert budget == 6.0
    assert config_ride_budget(assumptions) == 6.0


@pytest.mark.parametrize(
    "base, multiplier, expected_speed, expected_km",
    [
        (25, 1.0, 25.0, 2.50),
        (25, 0.5, 12.5, 1.25),
        (25, 0.7, 17.5, 1.75),
        (15, 1.0, 15.0, 1.50),
        (15, 0.8, 12.0, 1.20),
        (15, 0.75, 11.25, 1.13),
    ],
)
def test_illustrative_distance_in_six_minutes(base, multiplier, expected_speed, expected_km):
    speed = effective_speed_kmh(base, multiplier)
    assert speed == expected_speed
    distance = distance_in_ride_budget_km(speed, 6.0)
    # PRD displays local rain as 1.13 km; full precision is 11.25 * 6 / 60 = 1.125.
    if expected_km == 1.13:
        assert distance == pytest.approx(1.125)
    else:
        assert distance == expected_km


def test_site_x_market_demand_by_cell_type(assumptions):
    rates = assumptions["demand_grid"]["order_rate_per_day_per_1000"]
    freq = assumptions["demand_grid"]["frequency_multipliers"]
    dense = 15 * cell_market_demand(900, rates["dense_apartments"], freq["young_professionals"])
    mixed = 40 * cell_market_demand(500, rates["mixed_residential"], freq["mixed_households"])
    offices = 10 * cell_market_demand(1500, rates["offices"], freq["mixed_households"])
    parks = 15 * cell_market_demand(0, rates["parks_lakes"], freq["mixed_households"])
    assert dense == 1053
    assert mixed == 700
    assert offices == 300
    assert parks == 0
    assert dense + mixed + offices + parks == 2053
    assert site_x_market_demand(assumptions) == 2053


def test_villas_and_frequency_multipliers(assumptions):
    rates = assumptions["demand_grid"]["order_rate_per_day_per_1000"]
    freq = assumptions["demand_grid"]["frequency_multipliers"]
    assert rates["villas"] == 15
    assert freq["young_professionals"] == 1.3
    assert freq["mixed_households"] == 1.0
    assert freq["older_residential"] == 0.8
    villa = cell_market_demand(1000, rates["villas"], freq["older_residential"])
    assert villa == 12.0
    cells = [
        {"population": 1000, "order_rate_per_1000": rates["villas"], "frequency_multiplier": freq["older_residential"]},
        {"population": 1000, "order_rate_per_1000": rates["offices"], "frequency_multiplier": freq["young_professionals"]},
    ]
    assert market_demand(cells) == 12.0 + 26.0


def test_gap_overlap_and_volume_full_precision_and_site_x_table(assumptions):
    capture = assumptions["capture_share"]
    overlap_share = assumptions["overlap_share_for_new_store"]
    full_gap = gap_orders(2053, capture)
    assert full_gap == pytest.approx(821.2)
    # Worked example rounds gap to 821 for the rest of the Site X table.
    example_gap = 821
    overlap = assumptions["site_x"]["overlap_orders_normal"]
    counted = counted_overlap(overlap, overlap_share)
    assert counted == 450
    assert store_volume(example_gap, counted) == 1271
    peak = assumptions["site_x"]["conditions"]["peak"]
    rain = assumptions["site_x"]["conditions"]["rain"]
    assert counted_overlap(peak["overlap_orders"], overlap_share) == 300
    assert counted_overlap(rain["overlap_orders"], overlap_share) == 350
    assert store_volume(peak["gap_orders"], 300) == 890
    assert store_volume(rain["gap_orders"], 350) == 990


def test_site_x_basket_and_margin(assumptions):
    mix = assumptions["site_x"]["customer_mix"]
    basket = basket_value(mix, assumptions["basket_value_inr"])
    assert basket == 565
    margin = margin_per_order(
        basket,
        assumptions["gross_margin"],
        assumptions["customer_fee_per_order_inr"],
        assumptions["delivery_and_packing_cost_per_order_inr"],
    )
    assert margin == 73
    high_margin = margin_per_order(650, 0.2, 15, 55)
    low_margin = margin_per_order(400, 0.2, 15, 55)
    assert high_margin == 90
    assert low_margin == 40


def test_site_x_fixed_costs_and_break_even(assumptions):
    lease = monthly_lease_rent(
        assumptions["store_size_sqft"],
        assumptions["site_x"]["lease_rent_inr_per_sqft_month"],
    )
    assert lease == 390_000
    fixed = fixed_costs(lease, assumptions["maintenance_inr_per_month"])
    assert fixed == 2_590_000
    break_even = break_even_orders_per_day(fixed, 73, assumptions["days_per_month"])
    assert break_even == pytest.approx(2_590_000 / (73 * 30))
    assert round_for_display(break_even) == 1183


@pytest.mark.parametrize(
    "basket, margin, lease, expected_fixed, expected_break_even",
    [
        (650, 90, 390_000, 2_590_000, 959),
        (565, 73, 390_000, 2_590_000, 1183),
        (400, 40, 390_000, 2_590_000, 2158),
        (565, 73, 600_000, 2_800_000, 1279),
        (565, 73, 250_000, 2_450_000, 1119),
    ],
)
def test_break_even_by_locality_table(
    assumptions, basket, margin, lease, expected_fixed, expected_break_even
):
    computed_margin = margin_per_order(
        basket,
        assumptions["gross_margin"],
        assumptions["customer_fee_per_order_inr"],
        assumptions["delivery_and_packing_cost_per_order_inr"],
    )
    assert computed_margin == margin
    fixed = fixed_costs(lease, assumptions["maintenance_inr_per_month"])
    assert fixed == expected_fixed
    break_even = break_even_orders_per_day(fixed, margin, assumptions["days_per_month"])
    assert round_for_display(break_even) == expected_break_even


def test_break_even_is_not_hard_coded(assumptions):
    cheap = break_even_orders_per_day(
        fixed_costs(monthly_lease_rent(3000, 80), assumptions["maintenance_inr_per_month"]),
        73,
        30,
    )
    dear = break_even_orders_per_day(
        fixed_costs(monthly_lease_rent(3000, 200), assumptions["maintenance_inr_per_month"]),
        73,
        30,
    )
    assert cheap != dear
    assert cheap < dear


def _site_x_score(assumptions):
    conditions = assumptions["site_x"]["conditions"]
    return score_from_condition_orders(
        gap_by_condition={name: conditions[name]["gap_orders"] for name in conditions},
        overlap_by_condition={name: conditions[name]["overlap_orders"] for name in conditions},
        rescue_by_condition={name: conditions[name]["stress_rescue"] for name in conditions},
        mix=assumptions["site_x"]["customer_mix"],
        lease_rent_per_sqft=assumptions["site_x"]["lease_rent_inr_per_sqft_month"],
        assumptions=assumptions,
    )


def test_site_x_profit_weighting_and_decision_rules(assumptions):
    score = _site_x_score(assumptions)
    days = assumptions["days_per_month"]
    margin = 73
    fixed = 2_590_000
    assert monthly_profit(1271, days, margin, fixed) == pytest.approx(193_490)
    assert monthly_profit(890, days, margin, fixed) == pytest.approx(-640_900)
    assert monthly_profit(990, days, margin, fixed) == pytest.approx(-421_900)
    # PRD: about ₹1.94 / −₹6.41 / −₹4.22 lakh. Full precision is kept; display is compared loosely.
    assert score["by_condition"]["normal"]["monthly_profit"] / 100_000 == pytest.approx(1.94, abs=0.01)
    assert score["by_condition"]["peak"]["monthly_profit"] / 100_000 == pytest.approx(-6.41, abs=0.01)
    assert score["by_condition"]["rain"]["monthly_profit"] / 100_000 == pytest.approx(-4.22, abs=0.01)

    weights = assumptions["condition_weights"]
    assert weighted_figure({"normal": 821, "peak": 590, "rain": 640}, weights) == pytest.approx(736.1)
    assert round_for_display(score["weighted"]["gap_orders"]) == 736
    assert weighted_figure({"normal": 900, "peak": 600, "rain": 700}, weights) == 795
    assert weighted_figure({"normal": 450, "peak": 300, "rain": 350}, weights) == pytest.approx(397.5)
    assert round_for_display(score["weighted"]["counted_overlap"]) == 398
    assert weighted_figure({"normal": 1271, "peak": 890, "rain": 990}, weights) == pytest.approx(1133.6)
    assert round_for_display(score["weighted"]["store_volume"]) == 1134
    assert weighted_figure({"normal": 0, "peak": 100, "rain": 100}, weights) == 40
    assert network_orders(821, 0) == 821
    assert network_orders(590, 100) == 690
    assert network_orders(640, 100) == 740
    assert weighted_figure({"normal": 821, "peak": 690, "rain": 740}, weights) == pytest.approx(776.1)
    assert round_for_display(score["weighted"]["network_orders"]) == 776
    assert round_for_display(score["weighted"]["monthly_profit"] / 100_000, 2) == -1.07

    assert score["coverage_retention"] == pytest.approx(590 / 821)
    assert round_for_display(score["coverage_retention"] * 100) == 72
    assert coverage_retention(590, 640, 821) == pytest.approx(590 / 821)

    affordable = affordable_lease_rent(
        score["weighted"]["store_volume"],
        days,
        margin,
        assumptions["maintenance_inr_per_month"],
        assumptions["target_profit_inr_per_month"],
    )
    # PRD uses displayed weighted V of 1,134: 24.83 lakh − 22 − 0.5 ≈ 2.33 lakh.
    displayed = affordable_lease_rent(1134, days, margin, 2_200_000, 50_000)
    assert round_for_display(displayed / 100_000, 2) == 2.33
    assert round_for_display(displayed / 3000) == 78
    assert affordable == pytest.approx(
        score["weighted"]["store_volume"] * 30 * 73 - 2_200_000 - 50_000
    )

    break_even = score["break_even_orders_per_day"]
    assert viability_passes(score["weighted"]["store_volume"], break_even) is False
    assert network_passes(score["weighted"]["network_orders"], break_even) is False
    assert rain_warning(score["by_condition"]["rain"]["monthly_profit"]) is True
    assert score["passes_decision_rules"] is False
    assert round_for_display(score["weighted"]["network_orders"] / break_even * 100) == 66


def test_gap_shortlist_threshold_site_x(assumptions):
    score = _site_x_score(assumptions)
    needed = gap_shortlist_market_demand(score["break_even_orders_per_day"], assumptions["capture_share"])
    assert round_for_display(needed) == 2957
    assert 2053 < needed


def test_neighbor_check_uses_half_overlap():
    assert neighbor_pushed_below_break_even(1200, 50, 1183) is True
    assert neighbor_pushed_below_break_even(1300, 50, 1183) is False
    assert neighbor_pushed_below_break_even(1100, 50, 1183) is False


def test_ranking_uses_profit_then_retention_then_lease_per_network_order():
    sites = [
        {
            "id": "a",
            "passes_decision_rules": True,
            "weighted": {"monthly_profit": 100},
            "coverage_retention": 0.7,
            "lease_rent_per_network_order": 10,
        },
        {
            "id": "b",
            "passes_decision_rules": True,
            "weighted": {"monthly_profit": 100},
            "coverage_retention": 0.8,
            "lease_rent_per_network_order": 12,
        },
        {
            "id": "c",
            "passes_decision_rules": False,
            "weighted": {"monthly_profit": 999},
            "coverage_retention": 1.0,
            "lease_rent_per_network_order": 1,
        },
        {
            "id": "d",
            "passes_decision_rules": True,
            "weighted": {"monthly_profit": 100},
            "coverage_retention": 0.8,
            "lease_rent_per_network_order": 9,
        },
    ]
    ranked = rank_passing_sites(sites)
    assert [site["id"] for site in ranked] == ["d", "b", "a"]
