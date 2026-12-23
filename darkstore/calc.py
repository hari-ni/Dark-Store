"""PRD calculation formulas. Full precision; round only for display."""

from __future__ import annotations

from typing import Any, Iterable, Mapping, Sequence

CONDITIONS = ("normal", "peak", "rain")


def ride_budget_minutes(
    delivery_promise_minutes: float,
    pick_pack_minutes: float,
    handover_minutes: float,
) -> float:
    return delivery_promise_minutes - pick_pack_minutes - handover_minutes


def distance_in_ride_budget_km(speed_kmh: float, ride_minutes: float) -> float:
    return speed_kmh * ride_minutes / 60.0


def effective_speed_kmh(base_speed_kmh: float, multiplier: float) -> float:
    return base_speed_kmh * multiplier


def cell_market_demand(
    population: float,
    order_rate_per_1000: float,
    frequency_multiplier: float,
) -> float:
    return (population / 1000.0) * order_rate_per_1000 * frequency_multiplier


def market_demand(cells: Iterable[Mapping[str, float]]) -> float:
    total = 0.0
    for cell in cells:
        total += cell_market_demand(
            cell["population"],
            cell["order_rate_per_1000"],
            cell["frequency_multiplier"],
        )
    return total


def site_x_market_demand(assumptions: Mapping[str, Any]) -> float:
    rates = assumptions["demand_grid"]["order_rate_per_day_per_1000"]
    frequencies = assumptions["demand_grid"]["frequency_multipliers"]
    cells = []
    for row in assumptions["site_x"]["cells"]:
        cells.extend(
            [
                {
                    "population": row["population"],
                    "order_rate_per_1000": rates[row["type"]],
                    "frequency_multiplier": frequencies[row["frequency"]],
                }
            ]
            * int(row["cells"])
        )
    return market_demand(cells)


def gap_orders(uncovered_market_demand: float, capture_share: float) -> float:
    return uncovered_market_demand * capture_share


def counted_overlap(existing_store_orders: float, overlap_share: float) -> float:
    return existing_store_orders * overlap_share


def store_volume(gap: float, counted: float) -> float:
    return gap + counted


def basket_value(mix: Mapping[str, float], basket_values: Mapping[str, float]) -> float:
    return sum(float(mix[segment]) * float(basket_values[segment]) for segment in mix)


def margin_per_order(
    basket: float,
    gross_margin: float,
    customer_fee: float,
    delivery_and_packing_cost: float,
) -> float:
    return basket * gross_margin + customer_fee - delivery_and_packing_cost


def monthly_lease_rent(store_size_sqft: float, rent_per_sqft: float) -> float:
    return store_size_sqft * rent_per_sqft


def fixed_costs(lease_rent: float, maintenance: float) -> float:
    return lease_rent + maintenance


def break_even_orders_per_day(
    fixed: float,
    margin: float,
    days_per_month: float,
) -> float:
    if margin <= 0:
        return float("inf")
    return fixed / (margin * days_per_month)


def monthly_profit(
    volume: float,
    days_per_month: float,
    margin: float,
    fixed: float,
) -> float:
    return volume * days_per_month * margin - fixed


def weighted_figure(values: Mapping[str, float], weights: Mapping[str, float]) -> float:
    return sum(float(weights[condition]) * float(values[condition]) for condition in weights)


def network_orders(gap: float, stress_rescue: float) -> float:
    return gap + stress_rescue


def coverage_retention(gap_peak: float, gap_rain: float, gap_normal: float) -> float:
    if gap_normal == 0:
        return 0.0
    return min(gap_peak, gap_rain) / gap_normal


def affordable_lease_rent(
    weighted_volume: float,
    days_per_month: float,
    margin: float,
    maintenance: float,
    target_profit: float,
) -> float:
    return weighted_volume * days_per_month * margin - maintenance - target_profit


def lease_rent_per_network_order(monthly_lease: float, weighted_network: float) -> float:
    if weighted_network <= 0:
        return float("inf")
    return monthly_lease / weighted_network


def gap_shortlist_market_demand(break_even: float, capture_share: float) -> float:
    return break_even / capture_share


def viability_passes(weighted_volume: float, break_even: float) -> bool:
    return weighted_volume >= break_even


def network_passes(weighted_network: float, break_even: float) -> bool:
    return weighted_network >= break_even


def rain_warning(rain_monthly_profit: float) -> bool:
    return rain_monthly_profit < 0


def neighbor_pushed_below_break_even(
    existing_volume: float,
    overlap_orders_moved: float,
    existing_break_even: float,
) -> bool:
    remaining = existing_volume - overlap_orders_moved
    return existing_volume >= existing_break_even and remaining < existing_break_even


def round_for_display(value: float, digits: int = 0) -> float:
    return round(value, digits)


def score_from_condition_orders(
    *,
    gap_by_condition: Mapping[str, float],
    overlap_by_condition: Mapping[str, float],
    rescue_by_condition: Mapping[str, float],
    mix: Mapping[str, float],
    lease_rent_per_sqft: float,
    assumptions: Mapping[str, Any],
    maintenance: float | None = None,
) -> dict[str, Any]:
    """Score a site from per-condition G, O, and R. Break-even is calculated, never taken as an input."""
    weights = assumptions["condition_weights"]
    overlap_share = float(assumptions["overlap_share_for_new_store"])
    days = float(assumptions["days_per_month"])
    maintenance_cost = (
        float(assumptions["maintenance_inr_per_month"]) if maintenance is None else float(maintenance)
    )
    basket = basket_value(mix, assumptions["basket_value_inr"])
    margin = margin_per_order(
        basket,
        float(assumptions["gross_margin"]),
        float(assumptions["customer_fee_per_order_inr"]),
        float(assumptions["delivery_and_packing_cost_per_order_inr"]),
    )
    lease = monthly_lease_rent(float(assumptions["store_size_sqft"]), lease_rent_per_sqft)
    fixed = fixed_costs(lease, maintenance_cost)
    break_even = break_even_orders_per_day(fixed, margin, days)

    by_condition: dict[str, dict[str, float]] = {}
    volumes: dict[str, float] = {}
    networks: dict[str, float] = {}
    profits: dict[str, float] = {}
    counted: dict[str, float] = {}

    for condition in CONDITIONS:
        gap = float(gap_by_condition[condition])
        overlap = float(overlap_by_condition[condition])
        rescue = float(rescue_by_condition[condition])
        counted_orders = counted_overlap(overlap, overlap_share)
        volume = store_volume(gap, counted_orders)
        network = network_orders(gap, rescue)
        profit = monthly_profit(volume, days, margin, fixed)
        by_condition[condition] = {
            "gap_orders": gap,
            "overlap_orders": overlap,
            "counted_overlap": counted_orders,
            "store_volume": volume,
            "stress_rescue": rescue,
            "network_orders": network,
            "monthly_profit": profit,
        }
        volumes[condition] = volume
        networks[condition] = network
        profits[condition] = profit
        counted[condition] = counted_orders

    weighted_gap = weighted_figure(gap_by_condition, weights)
    weighted_overlap = weighted_figure(overlap_by_condition, weights)
    weighted_counted = weighted_figure(counted, weights)
    weighted_volume = weighted_figure(volumes, weights)
    weighted_rescue = weighted_figure(rescue_by_condition, weights)
    weighted_network = weighted_figure(networks, weights)
    weighted_profit = weighted_figure(profits, weights)
    retention = coverage_retention(
        float(gap_by_condition["peak"]),
        float(gap_by_condition["rain"]),
        float(gap_by_condition["normal"]),
    )
    affordable = affordable_lease_rent(
        weighted_volume,
        days,
        margin,
        maintenance_cost,
        float(assumptions["target_profit_inr_per_month"]),
    )
    viable = viability_passes(weighted_volume, break_even)
    network_ok = network_passes(weighted_network, break_even)

    return {
        "basket_value": basket,
        "margin_per_order": margin,
        "monthly_lease_rent": lease,
        "fixed_costs": fixed,
        "break_even_orders_per_day": break_even,
        "by_condition": by_condition,
        "weighted": {
            "gap_orders": weighted_gap,
            "overlap_orders": weighted_overlap,
            "counted_overlap": weighted_counted,
            "store_volume": weighted_volume,
            "stress_rescue": weighted_rescue,
            "network_orders": weighted_network,
            "monthly_profit": weighted_profit,
        },
        "coverage_retention": retention,
        "affordable_lease_rent": affordable,
        "affordable_lease_rent_per_sqft": affordable / float(assumptions["store_size_sqft"]),
        "lease_rent_per_network_order": lease_rent_per_network_order(lease, weighted_network),
        "viability_passes": viable,
        "network_passes": network_ok,
        "rain_warning": rain_warning(profits["rain"]),
        "passes_decision_rules": viable and network_ok,
        "placeholder_label": assumptions.get("label"),
    }


def rank_passing_sites(sites: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    passing = [site for site in sites if site.get("passes_decision_rules")]
    return sorted(
        passing,
        key=lambda site: (
            -float(site["weighted"]["monthly_profit"]),
            -float(site["coverage_retention"]),
            float(site["lease_rent_per_network_order"]),
        ),
    )
