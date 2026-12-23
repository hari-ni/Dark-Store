# PRD: Dark Store Site Selection

Draft · 21 December 2026

## Overview

A tool that helps decide where to open a dark store. It weighs delivery coverage, expected engagement, fixed costs and overlap with existing stores.

It supports three flows:

1. Evaluate a site the user picks.
2. Find the best site in a region or locality.
3. Start in an entirely new city.

## Common rules

**Coverage conditions.** Coverage is shown for normal, peak and rainy conditions.

**Coverage target.** 6.0 minutes of ride time, measured as the shortest travel time on the road network. This is a floor for both ranking approaches and a soft requirement for new cities.

**Fixed costs.** Lease rent plus all maintenance: electricity, staff, and onboarding or learning (spread over 12 months). Each cost is counted once.

**Overlap.** Half of the existing store’s orders in an overlap zone move to the new store. Only that half counts for the new store, at its own margin. Overlap is recalculated for each condition.

**Profit and break-even**

- Counted orders a day (V) = gap orders + 50% × existing store orders in overlap
- Monthly profit = V × 30 × margin per order − fixed costs
- Break-even orders a day = fixed costs ÷ (margin per order × 30)

Gap and overlap orders are captured orders, not total market demand. Margin per order is what remains after fulfilling the order, before fixed costs. Calculations use full precision and are rounded only for display.

## Flow 1: Evaluate a site

**Input:** a site picked by the user.

**Outputs:**

- Geographic coverage in each of the three conditions
- Zones that overlap existing dark store coverage
- Newly covered areas, including new localities and filled gaps

## Flow 2: Find the best site

**Input:** a region or locality.

The tool assesses expected engagement and estimates the affordable lease rent from it.

### Approach A: most coverage

Not optimised for fixed costs.

1. Identify all empty buildings and plots.
2. Measure what each can cover within 6 minutes.
3. Assess maximum coverage, accounting for overlap.
4. Return the top 3 sites, with coverage in all three conditions.

### Approach B: lease rent

Not optimised for coverage.

1. Identify all empty plots and buildings.
2. Apply the 6-minute coverage floor.
3. Estimate fixed costs and the affordable lease rent for each site.
4. Rank by affordable lease rent minus asking lease rent. Return the top 3, with fixed costs, coverage in all three conditions, gaps and overlaps.

### Comparison and recommendation

- Present the candidates from both approaches. There may be fewer than six if the same site appears in both.
- Rank passing candidates by weighted monthly profit, then coverage retention, then lease rent per network order.
- Factor in engagement and recommend the best tradeoff.
- If engagement takes revenue well past break-even, leaving sufficient profit, fixed costs matter less. If it does not, they matter more.

## Flow 3: Start in a new city

**Input:** a city.

**Outputs:** demand, fixed costs and coverage.

Coverage looser than the normal bound is acceptable to get started.

## Users, scope and success

**User.** A quick-commerce expansion or city operations product manager.

**Success.** Changing the scenario visibly changes reach and score. Overlap is shown separately. Every recommendation shows its assumptions, and each can be edited.

**Out of scope.** Live traffic, rider scheduling and predicting a real operator’s network. Delivery-partner supply is assumed unlimited.

## Assumptions

All values are illustrative placeholders, they are not measured data.

| Assumption | Value |
| --- | --- |
| Delivery promise | 10 minutes |
| Pick and pack | about 3 minutes |
| Handover | about 1 minute |
| Capture share of market demand | 40% |
| Overlap counted for the new store | 50% (agreed, replaces 40% steal share) |
| Condition weights: normal, peak, rain | 60%, 25%, 15% |
| Store size | 3,000 sq ft |
| Basket value: high-basket segment | ₹650 |
| Basket value: medium-basket segment | ₹500 |
| Basket value: low-basket segment | ₹400 |
| Gross margin, including commission | 20% of basket |
| Customer fees per order | ₹15 |
| Delivery and packing cost per order | ₹55 |
| Maintenance (part of fixed costs) | ₹22 lakh a month |
| Target profit | ₹0.5 lakh a month |
| Days per month | 30 |

| Zone tier | Lease rent per sq ft a month | Monthly lease rent, 3,000 sq ft |
| --- | --- | --- |
| Premium core | ₹150–250 | ₹4.5–7.5 lakh |
| Mid | ₹100–160 | ₹3–4.8 lakh |
| Fringe | ₹60–110 | ₹1.8–3.3 lakh |

## The 6-minute calculation

Ride budget = 10-minute promise − 3 minutes pick and pack − 1 minute handover = **6 minutes**.

Distance in 6 minutes = base speed × scenario multiplier × 6 ÷ 60.

| Road type and condition | Effective speed | Distance in 6 minutes |
| --- | --- | --- |
| Arterial, normal | 25 × 1.0 = 25 km/h | 2.50 km |
| Arterial, peak (7 PM) | 25 × 0.5 = 12.5 km/h | 1.25 km |
| Arterial, rain | 25 × 0.7 = 17.5 km/h | 1.75 km |
| Local, normal | 15 × 1.0 = 15 km/h | 1.50 km |
| Local, peak (7 PM) | 15 × 0.8 = 12 km/h | 1.20 km |
| Local, rain | 15 × 0.75 = 11.25 km/h | 1.13 km |

These distances are illustrative, measured along the road and not as a radius. Actual coverage is the shortest travel time on the road network, within 6.0 minutes. One-ways, rail lines, lakes and flyover access shorten real reach. In rain, flagged low-lying roads are also closed.

## Estimation formulas

| Estimate | Calculation |
| --- | --- |
| Market demand per day | Sum over cells of (households or workers ÷ 1,000) × order rate × frequency multiplier |
| Gap orders (G) | Market demand in uncovered cells the new site reaches × capture share |
| Overlap orders (O) | Existing store’s current daily orders in cells the new site also reaches |
| Counted overlap (S) | O × 50% |
| Store volume (V) | G + S |
| Stress rescue (R) | Captured orders in cells existing stores lose in peak or rain that the new site still reaches; zero in normal |
| Weighted figure | Sum over conditions of weight × value |
| Monthly profit | V × 30 × margin per order − fixed costs |
| Break-even orders a day | Fixed costs ÷ (margin per order × 30) |
| Coverage retention | Lower of peak and rain gap orders ÷ normal gap orders |

Demand uses grid cells of about 250 m. Base order rates per day per 1,000: dense apartments 60, mixed residential 35, offices 20, villas 15, parks and lakes 0. Frequency multipliers: young professionals and hostels 1.3, mixed households 1.0, older residential 0.8.

### Break-even by locality

Break-even is calculated for every site. It is never a fixed input.

| Locality example | Basket | Margin per order | Lease rent | Fixed costs | Break-even orders a day |
| --- | --- | --- | --- | --- | --- |
| Mostly high-basket customers | ₹650 | ₹90 | ₹3.9 lakh | ₹25.9 lakh | 959 |
| Site X mix | ₹565 | ₹73 | ₹3.9 lakh | ₹25.9 lakh | 1,183 |
| Mostly low-basket customers | ₹400 | ₹40 | ₹3.9 lakh | ₹25.9 lakh | 2,158 |
| Site X mix, premium lease | ₹565 | ₹73 | ₹6 lakh | ₹28 lakh | 1,279 |
| Site X mix, fringe lease | ₹565 | ₹73 | ₹2.5 lakh | ₹24.5 lakh | 1,119 |

- Basket value = sum of (segment share of orders × segment basket value)
- Margin per order = basket value × gross margin % + fees − delivery and packing cost
- Fixed costs = local lease rent + local maintenance
- Break-even orders a day = fixed costs ÷ (margin per order × 30)

Engagement sets order volume through order frequency and basket value through the customer mix. Segments are defined from each locality’s data, such as order history, income level and household type. All basket, margin and cost values are placeholders.

## Worked example: Site X

An unserved pocket in a mid-tier zone with a lease rent of ₹130 per sq ft. The first calculation is for normal conditions.

| Gap cell type | Cells × per cell × rate × frequency | Orders a day |
| --- | --- | --- |
| Dense apartments | 15 × 900 households × 60/1,000 × 1.3 | 1,053 |
| Mixed residential | 40 × 500 households × 35/1,000 × 1.0 | 700 |
| Offices | 10 × 1,500 workers × 20/1,000 × 1.0 | 300 |
| Parks and lake | 15 cells | 0 |
| Total market demand | 80 cells | 2,053 |

1. G = 2,053 × 40% = 821 orders a day.
2. O = 900, so S = 900 × 50% = 450.
3. V = 821 + 450 = 1,271.
4. Customer mix: 50% high-basket, 40% medium-basket, 10% low-basket. Basket = 0.5 × ₹650 + 0.4 × ₹500 + 0.1 × ₹400 = ₹565.
5. Margin per order = ₹565 × 20% + ₹15 − ₹55 = ₹73. Overlap orders are assumed to have the same margin.
6. Fixed costs = lease rent (3,000 × ₹130 = ₹3.9 lakh) + maintenance ₹22 lakh = ₹25.9 lakh.
7. Break-even = ₹25.9 lakh ÷ (₹73 × 30) = about 1,183 orders a day.
8. Monthly profit in normal conditions = V × 30 × ₹73 − ₹25.9 lakh = about **₹1.94 lakh**.

Decisions use the weighted figures below, not the normal-condition result.

### Weighting the three conditions

Peak and rain values for overlap and rescue are placeholders.

| Measure | Normal | Peak | Rain | Weighted |
| --- | --- | --- | --- | --- |
| Weight | 60% | 25% | 15% | 100% |
| Gap orders (G) | 821 | 590 | 640 | 736 |
| Existing orders in overlap (O) | 900 | 600 | 700 | 795 |
| Counted overlap (S) | 450 | 300 | 350 | 398 |
| Store volume (V) | 1,271 | 890 | 990 | 1,134 |
| Stress rescue (R) | 0 | 100 | 100 | 40 |
| Network orders (G + R) | 821 | 690 | 740 | 776 |
| Monthly profit | ₹1.94 lakh | −₹6.41 lakh | −₹4.22 lakh | −₹1.07 lakh |

- **Viability fails:** weighted V of 1,134 is below break-even of 1,183.
- **Network check fails:** 776 orders is 66% of break-even.
- **Rain warning:** if rain applied all month, the store would lose about ₹4.22 lakh.
- Coverage retention = 590 ÷ 821 = 72%.
- **Result: reject Site X** on these placeholder values.

### Affordable lease rent from engagement

Affordable lease rent = weighted V × 30 × margin − maintenance − target profit.

For Site X: ₹24.83 lakh − ₹22 lakh − ₹0.5 lakh = about **₹2.33 lakh a month**, or ₹78 per sq ft. The asking lease rent of ₹3.9 lakh is about ₹1.57 lakh higher.

## Decision rules

1. **Viability:** weighted V must reach break-even.
2. **Network:** weighted G + R must reach break-even. If a site passes viability only because of overlap, reject it.
3. **Neighbor check:** flag any site that pushes an existing store below its own break-even.
4. **Ranking:** rank passing sites by weighted monthly profit, then coverage retention, then lease rent per network order (weighted G + R).
5. **Rain warning:** flag any site that would make a loss if rain applied all month.

## Gap size and site search

This test only shortlists areas; the site checks make the final call. An area is shortlisted if market demand × 40% reaches the locality’s break-even, and it is continuous, at least 8 cells or about 0.5 sq km. With Site X’s mix and costs, that needs about 2,957 market orders a day. Site X’s area has 2,053, so it would not be shortlisted.

Search backwards from the gap to find locations that can reach it within 6 minutes. Then match empty buildings and plots in that zone, from a supplied property list.

## Edge cases

| Case | Handling |
| --- | --- |
| Flyovers | Entry and exit only at the ends |
| One-way streets | Direction respected in both searches |
| Railway lines and lakes | Only real crossings connect |
| Peak congestion | Routes recalculated with slower speeds |
| Rain | Slower speeds and flagged road closures |
| Gated campuses | Optional entry points |
| Store near capacity | Show neighbor load beside overlap |
| Construction works | Manual closure list |

## Data and build

Roads, one-ways, bridges, rail lines and water bodies come from OpenStreetMap, with attribution. Store locations, demand, lease rent, maintenance costs, flood-prone roads and speeds stay editable assumptions.

1. Prepare road and demand-grid data for the study area.
2. Build site evaluation with the three conditions and scorecard.
3. Add best-site search, then new-city entry.
4. Before release, compare 4–5 route times with a routing app.

## Open points

The suggestions below are proposals and are not yet agreed.

| Open point | Question | Suggestion |
| --- | --- | --- |
| Real inputs | What are the actual basket values, customer mix, margin, maintenance costs, capture share, condition weights and peak and rain overlap? | Replace placeholders with operating data |
| Property data | Where does the empty building and plot list come from? | Name a source and refresh cycle |
| Site suitability | What permits, power, access and flood risk rule a site out? | Add a pass or fail checklist |
| New city | How is demand estimated, and how loose can coverage be? | Use comparable cities and set a time limit |
