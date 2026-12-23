const state = {
  map: null,
  payload: null,
  assumptions: null,
  coverage: null,
  condition: "normal",
  evaluation: null,
  flow: "evaluate",
  layers: [],
  region: null,
  regionLayer: null,
  drawing: false,
  drawStart: null,
  justDrew: false,
  searchResult: null,
  newCity: null,
};

const CONDITION_LABELS = { normal: "Normal", peak: "Peak", rain: "Rain" };
const BENGALURU_NOTE =
  "Note: The scope of this prototype is only Central-south Bengaluru. All the coverage, engagement, existing stores, and empty plots are illustrative placeholders.";

const ASSUMPTION_GROUPS = [
  {
    title: "Delivery promise",
    fields: [
      ["delivery_promise_minutes", "Customer delivery promise (minutes)"],
      ["pick_pack_minutes", "Pick and pack time (minutes)"],
      ["handover_minutes", "Handover time (minutes)"],
    ],
  },
  {
    title: "Demand and margin",
    fields: [
      ["capture_share", "Share of local demand this operator can capture"],
      ["overlap_share_for_new_store", "Share of overlap orders counted for the new store"],
      ["basket_value_inr.high", "High-basket order value (₹)"],
      ["basket_value_inr.medium", "Medium-basket order value (₹)"],
      ["basket_value_inr.low", "Low-basket order value (₹)"],
      ["routing.default_customer_mix.high", "High-basket share of orders"],
      ["routing.default_customer_mix.medium", "Medium-basket share of orders"],
      ["routing.default_customer_mix.low", "Low-basket share of orders"],
      ["gross_margin", "Gross margin, including commission"],
      ["customer_fee_per_order_inr", "Customer fee per order (₹)"],
      ["delivery_and_packing_cost_per_order_inr", "Delivery and packing cost per order (₹)"],
    ],
  },
  {
    title: "Costs",
    fields: [
      ["store_size_sqft", "Store size (sq ft)"],
      ["maintenance_inr_per_month", "Maintenance cost (₹ / month)"],
      ["target_profit_inr_per_month", "Target profit (₹ / month)"],
    ],
  },
  {
    title: "Condition weights and speeds",
    fields: [
      ["condition_weights.normal", "Weight for Normal conditions"],
      ["condition_weights.peak", "Weight for Peak conditions"],
      ["condition_weights.rain", "Weight for Rain"],
      ["speeds_kmh.arterial_base", "Arterial road speed (km/h)"],
      ["speeds_kmh.local_base", "Local road speed (km/h)"],
      ["new_city.ride_minutes", "New-city ride budget (minutes)"],
    ],
  },
];

function readPath(object, path) {
  return path.split(".").reduce((current, key) => current[key], object);
}

function writePath(object, path, value) {
  const parts = path.split(".");
  let current = object;
  parts.forEach((part, index) => {
    if (index === parts.length - 1) current[part] = value;
    else {
      current[part] = current[part] || {};
      current = current[part];
    }
  });
}

function n(value) {
  if (!Number.isFinite(value)) return "none";
  return Math.round(value).toLocaleString("en-IN");
}

function pct(value) {
  return `${Math.round(value * 100)}%`;
}

function lakh(value) {
  const sign = value < 0 ? "−" : "";
  return `${sign}₹${Math.abs(value / 1e5).toFixed(2)} lakh`;
}

function conditionLabel(condition) {
  return CONDITION_LABELS[condition] || condition;
}

function plotLabel(name, plotId) {
  const source = `${name || ""} ${plotId || ""}`;
  const match = source.match(/(\d+)/);
  return match ? `Empty plot ${match[1]} (placeholder)` : (name || "Selected site");
}

function plotNumber(plot) {
  const match = `${plot.id || ""} ${plot.name || ""}`.match(/(\d+)/);
  return match ? match[1] : "";
}

function storeLabel(store) {
  const match = `${store.id || store.store_id || ""} ${store.name || ""}`.match(/(\d+)/);
  return match ? `Existing store ${match[1]} (placeholder)` : store.name;
}

function samePoint(left, right) {
  return Math.abs(left.lat - right.lat) < 1e-8 && Math.abs(left.lon - right.lon) < 1e-8;
}

function clearLayers() {
  state.layers.forEach((layer) => state.map.removeLayer(layer));
  state.layers = [];
}

function addLayer(layer) {
  layer.addTo(state.map);
  state.layers.push(layer);
}

function existingIds() {
  const coverage = state.evaluation
    ? state.evaluation.geography[state.condition].existing_cell_ids
    : (state.coverage && state.coverage.existing_cell_ids[state.condition]) || [];
  return new Set(coverage);
}

function cellColor(cellId) {
  const existing = existingIds();
  if (!state.evaluation) return existing.has(cellId) ? "#8d9bc4" : "#d9e2e4";
  const geo = state.evaluation.geography[state.condition];
  const overlap = new Set(geo.overlap_cell_ids);
  const newly = new Set(geo.newly_covered_cell_ids);
  if (overlap.has(cellId)) return "#e39b2d";
  if (newly.has(cellId)) return "#2f9e6e";
  if (existing.has(cellId)) return "#8d9bc4";
  return "#d9e2e4";
}

function selectedSiteIcon() {
  return L.divIcon({
    className: "site-hex",
    html: '<svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true"><polygon points="12,1 22,7 22,17 12,23 2,17 2,7" fill="#1d4fbf" stroke="#ffffff" stroke-width="2"/></svg>',
    iconSize: [24, 24],
    iconAnchor: [12, 12],
  });
}

function plotIcon(plot, inRegion) {
  return L.divIcon({
    className: `plot-marker${inRegion ? "" : " dim"}`,
    html: `<span>${plotNumber(plot)}</span>`,
    iconSize: [22, 22],
    iconAnchor: [11, 11],
  });
}

function applyStudyBounds(bbox) {
  const bounds = L.latLngBounds([bbox.south, bbox.west], [bbox.north, bbox.east]);
  state.map.setMaxBounds(bounds.pad(0.01));
  state.map.options.maxBoundsViscosity = 1;
  state.map.invalidateSize();
  state.map.fitBounds(bounds);
  const minZoom = state.map.getBoundsZoom(bounds, false);
  state.map.setMinZoom(minZoom);
}

function refreshMapSize() {
  if (!state.map) return;
  state.map.invalidateSize();
  if (!state.payload) return;
  const bbox = state.payload.meta.bbox;
  const bounds = L.latLngBounds([bbox.south, bbox.west], [bbox.north, bbox.east]);
  state.map.setMinZoom(state.map.getBoundsZoom(bounds, false));
}

function noteLabel(text) {
  const source = String(text || "")
    .replace(/^ILLUSTRATIVE PLACEHOLDERS\s*[—-]\s*/i, "")
    .trim();
  if (!source) return "";
  return source.startsWith("Note:") ? source : `Note: ${source}`;
}

function syncEvaluateIntro() {
  const intro = document.getElementById("evaluate-intro");
  intro.hidden = state.flow !== "evaluate" || Boolean(state.evaluation);
}

function drawRegion() {
  if (state.regionLayer) {
    state.map.removeLayer(state.regionLayer);
    state.regionLayer = null;
  }
  if (state.flow !== "search" || !state.region) return;
  state.regionLayer = L.rectangle(
    [[state.region.south, state.region.west], [state.region.north, state.region.east]],
    { color: "#1d4fbf", weight: 2, fillOpacity: 0.05, interactive: false }
  ).addTo(state.map);
}

function renderLegend() {
  const key = document.getElementById("map-key");
  const parts = ['<span><i class="swatch old"></i>Existing coverage</span>'];
  if (state.evaluation) {
    parts.push('<span><i class="swatch new"></i>Newly covered</span>');
    parts.push('<span><i class="swatch over"></i>Overlap</span>');
  }
  if (state.flow === "search") {
    parts.push('<span><i class="swatch region"></i>Search region</span>');
    parts.push("<span>○ Empty plot (placeholder)</span>");
  }
  parts.push("<span>● Existing store</span>");
  parts.push('<span><i class="swatch hex"></i>Selected site</span>');
  key.innerHTML = parts.join("");
}

function drawMap() {
  if (!state.payload) return;
  clearLayers();
  state.payload.grid.cells.forEach((cell) => {
    if (cell.cell_type === "parks_lakes") return;
    const covered = existingIds().has(cell.id) || Boolean(state.evaluation);
    addLayer(L.rectangle(
      [[cell.bounds[0][0], cell.bounds[0][1]], [cell.bounds[1][0], cell.bounds[1][1]]],
      {
        color: "#ffffff",
        weight: 0.4,
        fillColor: cellColor(cell.id),
        fillOpacity: covered && (existingIds().has(cell.id) || state.evaluation) ? 0.45 : 0.12,
        interactive: false,
      }
    ));
  });
  (state.payload.placeholders.existing_stores || []).forEach((store) => {
    addLayer(L.circleMarker([store.lat, store.lon], {
      radius: 7, color: "#17232b", fillColor: "#17232b", fillOpacity: 1,
    }).bindTooltip(storeLabel(store)));
  });
  if (state.flow === "search") {
    (state.payload.placeholders.empty_plots || []).forEach((plot) => {
      const inRegion = !state.region || (
        plot.lat >= state.region.south && plot.lat <= state.region.north
        && plot.lon >= state.region.west && plot.lon <= state.region.east
      );
      const marker = L.marker([plot.lat, plot.lon], {
        icon: plotIcon(plot, inRegion),
        keyboard: false,
      }).bindTooltip(plotLabel(plot.name, plot.id));
      marker.on("click", (event) => {
        L.DomEvent.stopPropagation(event);
        evaluateAt(plot.lat, plot.lon, plot.lease_rent_inr_per_sqft_month);
      });
      addLayer(marker);
    });
  }
  if (state.evaluation) {
    addLayer(L.marker([state.evaluation.lat, state.evaluation.lon], {
      icon: selectedSiteIcon(),
      zIndexOffset: 1200,
      keyboard: false,
    }).bindTooltip("Selected site"));
  }
  drawRegion();
  renderLegend();
}

function renderAssumptions() {
  const root = document.getElementById("inputs");
  root.innerHTML = ASSUMPTION_GROUPS.map((group) => `
    <div class="group-title">${group.title}</div>
    ${group.fields.map(([key, label]) => (
      `<label>${label}<input type="number" step="any" data-key="${key}" value="${readPath(state.assumptions, key)}"></label>`
    )).join("")}
  `).join("");
}

function collectAssumptions() {
  const overrides = {};
  document.querySelectorAll("#inputs input").forEach((input) => {
    writePath(overrides, input.dataset.key, Number(input.value));
  });
  return overrides;
}

function verdictText(score) {
  if (score.viability_passes && score.network_passes) return "This site passes the viability and network checks.";
  if (score.viability_passes) return "Reject this site: it reaches break-even only by taking orders from existing stores.";
  return "Do not build: weighted orders stay below break-even.";
}

function scorecardHtml(evaluation, heading) {
  const score = evaluation.score;
  const geo = evaluation.geography;
  const used = evaluation.assumptions_used;
  const mix = evaluation.customer_mix;
  const neighbors = (evaluation.neighbor_flags || []).filter((item) => item.flagged).map((item) => storeLabel(item)).join(", ");
  const asking = evaluation.score.monthly_lease_rent;
  return `
    ${heading ? `<h3>${heading}</h3>` : ""}
    <div class="block">
      <h3>Conclusion</h3>
      <div class="verdict">${verdictText(score)}</div>
      <p>Rain warning: ${score.rain_warning ? "Yes, a rain-only month would lose money." : "No rain-month loss on these placeholders."}</p>
      <p>Neighbor stores pushed below break-even: ${neighbors || "None"}.</p>
      <p class="synopsis">Synopsis: weighted orders ${n(score.weighted.store_volume)} vs break-even ${n(score.break_even_orders_per_day)}. Weighted monthly profit ${lakh(score.weighted.monthly_profit)}. Viability ${score.viability_passes ? "Pass" : "Fail"}. Network ${score.network_passes ? "Pass" : "Fail"}.</p>
    </div>
    <details class="score-details">
      <summary>Assumptions, calculations, estimates, and inference</summary>
      <div class="block">
        <h3>Assumptions used for this site</h3>
        <p class="hint">${noteLabel(used.placeholder_label)}</p>
        <table>
          <tr><td>Ride budget</td><td>${evaluation.ride_minutes.toFixed(1)} min</td></tr>
          <tr><td>Capture share of local demand</td><td>${pct(used.capture_share)}</td></tr>
          <tr><td>Overlap orders counted for the new store</td><td>${pct(used.overlap_share_for_new_store)}</td></tr>
          <tr><td>High / medium / low basket share of orders</td><td>${pct(mix.high)} / ${pct(mix.medium)} / ${pct(mix.low)}</td></tr>
          <tr><td>Asking lease rent</td><td>₹${evaluation.lease_rent_inr_per_sqft_month}/sq ft · ${evaluation.zone} zone</td></tr>
          <tr><td>Maintenance</td><td>${lakh(used.maintenance_inr_per_month)} / month</td></tr>
          <tr><td>Condition weights, Normal / Peak / Rain</td><td>${pct(used.condition_weights.normal)} / ${pct(used.condition_weights.peak)} / ${pct(used.condition_weights.rain)}</td></tr>
        </table>
      </div>
      <div class="block">
        <h3>Calculations</h3>
        <table>
          <tr><td>Basket value</td><td>₹${score.basket_value.toFixed(0)}</td></tr>
          <tr><td colspan="2" class="formula">High share × high basket + medium share × medium basket + low share × low basket</td></tr>
          <tr><td>Margin per order</td><td>₹${score.margin_per_order.toFixed(0)}</td></tr>
          <tr><td colspan="2" class="formula">Basket × gross margin + customer fee − delivery and packing cost</td></tr>
          <tr><td>Monthly lease rent</td><td>${lakh(score.monthly_lease_rent)}</td></tr>
          <tr><td colspan="2" class="formula">Store size × asking rent per sq ft</td></tr>
          <tr><td>Fixed costs</td><td>${lakh(score.fixed_costs)}</td></tr>
          <tr><td colspan="2" class="formula">Lease rent + maintenance</td></tr>
          <tr><td>Break-even orders a day</td><td>${n(score.break_even_orders_per_day)}</td></tr>
          <tr><td colspan="2" class="formula">Fixed costs ÷ (margin per order × 30 days)</td></tr>
          <tr><td>Gap orders, Normal</td><td>${n(score.by_condition.normal.gap_orders)}</td></tr>
          <tr><td colspan="2" class="formula">Uncovered demand in newly covered cells × capture share</td></tr>
          <tr><td>Overlap orders, Normal</td><td>${n(score.by_condition.normal.overlap_orders)}</td></tr>
          <tr><td colspan="2" class="formula">Existing store orders in cells the new site also covers</td></tr>
          <tr><td>Counted overlap, Normal</td><td>${n(score.by_condition.normal.counted_overlap)}</td></tr>
          <tr><td colspan="2" class="formula">Existing store orders in overlap × overlap share</td></tr>
          <tr><td>Store volume, Normal</td><td>${n(score.by_condition.normal.store_volume)}</td></tr>
          <tr><td colspan="2" class="formula">Gap orders + counted overlap</td></tr>
        </table>
      </div>
      <div class="block">
        <h3>Output estimates</h3>
        <div class="scroll"><table>
          <tr><th>Condition</th><th>Covered</th><th>New</th><th>Overlap</th><th>Gap orders</th><th>Volume</th><th>Profit</th></tr>
          ${["normal", "peak", "rain"].map((condition) => `
            <tr>
              <td>${conditionLabel(condition)}</td>
              <td>${geo[condition].covered_cells}</td>
              <td>${geo[condition].newly_covered_cells}</td>
              <td>${geo[condition].overlap_cells}</td>
              <td>${n(score.by_condition[condition].gap_orders)}</td>
              <td>${n(score.by_condition[condition].store_volume)}</td>
              <td>${lakh(score.by_condition[condition].monthly_profit)}</td>
            </tr>`).join("")}
        </table></div>
        <table>
          <tr><td>Weighted orders a day</td><td>${n(score.weighted.store_volume)}</td></tr>
          <tr><td>Weighted gap + rescue orders</td><td>${n(score.weighted.network_orders)}</td></tr>
          <tr><td>Weighted monthly profit</td><td>${lakh(score.weighted.monthly_profit)}</td></tr>
        </table>
      </div>
      <div class="block">
        <h3>Inference</h3>
        <table>
          <tr><td>Viability: weighted volume vs break-even</td><td>${n(score.weighted.store_volume)} vs ${n(score.break_even_orders_per_day)} · ${score.viability_passes ? "Pass" : "Fail"}</td></tr>
          <tr><td>Network: gap + rescue vs break-even</td><td>${n(score.weighted.network_orders)} vs ${n(score.break_even_orders_per_day)} · ${score.network_passes ? "Pass" : "Fail"}</td></tr>
          <tr><td>Coverage retention</td><td>${pct(score.coverage_retention)}</td></tr>
          <tr><td>Affordable lease vs asking lease</td><td>${score.affordable_lease_rent > 0 ? lakh(score.affordable_lease_rent) : "none"} vs ${lakh(asking)}</td></tr>
        </table>
      </div>
    </details>
  `;
}

function renderScorecard(targetId) {
  const card = document.getElementById(targetId);
  if (!state.evaluation) {
    card.innerHTML = "";
    syncEvaluateIntro();
    return;
  }
  card.innerHTML = scorecardHtml(state.evaluation);
  syncEvaluateIntro();
}

function apiError(result, fallback) {
  if (!result || result.detail == null) return fallback;
  if (typeof result.detail === "string") return result.detail;
  if (Array.isArray(result.detail)) {
    return result.detail.map((item) => item.msg || JSON.stringify(item)).join("; ");
  }
  if (typeof result.detail === "object") return JSON.stringify(result.detail);
  return String(result.detail);
}

function regionBounds() {
  if (!state.region) return null;
  return {
    south: Number(state.region.south),
    west: Number(state.region.west),
    north: Number(state.region.north),
    east: Number(state.region.east),
  };
}

function candidateEvaluations() {
  return ((state.searchResult && state.searchResult.candidates) || []).map((item) => ({
    ...item,
    plot_name: plotLabel(item.plot_name, item.plot_id),
  }));
}

function evaluationIsCandidate() {
  if (!state.evaluation) return false;
  return candidateEvaluations().some((item) => samePoint(item, state.evaluation));
}

function renderSearchResults() {
  const root = document.getElementById("search-results");
  if (state.flow !== "search") {
    root.hidden = true;
    return;
  }
  root.hidden = false;
  const result = state.searchResult;
  if (!state.region) {
    root.innerHTML = "<p>Select a region to rank placeholder empty plots.</p>";
    return;
  }
  if (!result) {
    root.innerHTML = "<p>Searching plots in the selected region…</p>";
    return;
  }
  if (result.empty_message) {
    root.innerHTML = `<p>${result.empty_message}</p>`;
    return;
  }
  const shortlist = (items, extra) => (items || []).map((item) => (
    `<li>${plotLabel(item.plot_name, item.plot_id)}: ${extra(item)}</li>`
  )).join("");
  const rows = candidateEvaluations().map((item) => `
    <tr data-plot="${item.plot_id}" data-lat="${item.lat}" data-lon="${item.lon}" data-rent="${item.lease_rent_inr_per_sqft_month}">
      <td>${item.plot_name}</td>
      <td>${(item.found_by || []).join(", ")}</td>
      <td>${item.geography.normal.covered_cells} / ${item.geography.peak.covered_cells} / ${item.geography.rain.covered_cells}</td>
      <td>${n(item.score.weighted.store_volume)} / ${n(item.score.break_even_orders_per_day)}</td>
      <td>${lakh(item.score.weighted.monthly_profit)}</td>
      <td>${item.score.passes_decision_rules ? "Pass" : "Reject"}</td>
    </tr>`).join("");
  const recommendation = result.recommendation
    ? `<p><strong>Recommendation:</strong> ${plotLabel(result.recommendation.plot_name, result.recommendation.plot_id)}. ${result.recommendation.reason}</p>`
    : "<p>No candidate in this region passed both viability and network checks.</p>";
  const evaluations = candidateEvaluations().map((item) => `
    <article class="site-eval" data-eval-plot="${item.plot_id}">
      ${scorecardHtml(item, item.plot_name)}
    </article>
  `).join("");
  root.innerHTML = `
    <div class="block">
      <h3>Most coverage</h3>
      <p class="hint">Top plots by 6-minute coverage, counting overlap cells at half. This shortlist is not optimised for fixed costs.</p>
      <ul>${shortlist(result.approach_a, (item) => item.score.toFixed(1))}</ul>
    </div>
    <div class="block">
      <h3>Lease rent</h3>
      <p class="hint">Top plots by affordable lease rent minus asking lease rent, after the 6-minute coverage floor. This shortlist is not optimised for coverage.</p>
      <ul>${shortlist(result.approach_b, (item) => lakh(item.affordable_minus_asking))}</ul>
    </div>
    <div class="block">
      <h3>Combined comparison</h3>
      <p class="hint">Passing candidates are ranked by weighted monthly profit, then coverage retention, then lease rent per network order. Click a row to pin that plot on the map.</p>
      <div class="scroll"><table>
        <tr><th>Plot</th><th>Found by</th><th>Cells N/P/R</th><th>Orders / break-even</th><th>Profit</th><th>Decision</th></tr>
        ${rows}
      </table></div>
      ${recommendation}
    </div>
    <div class="block">
      <h3>Evaluations for each shortlisted site</h3>
      <p class="hint">Each finalized site uses the same conclusion, assumptions, calculations, estimates, and inference as Evaluate a site.</p>
      ${evaluations}
    </div>
  `;
}

function renderNewCity() {
  const root = document.getElementById("new-city-summary");
  if (!state.newCity) {
    root.innerHTML = "";
    return;
  }
  const city = state.newCity;
  root.innerHTML = `
    <div class="block">
      <h3>Demand, costs, and coverage</h3>
      <table>
        <tr><td>Placeholder market demand</td><td>${n(city.market_demand)} orders/day</td></tr>
        <tr><td>Ride budget used to get started</td><td>${city.ride_minutes} min</td></tr>
        <tr><td>Best placeholder plot coverage</td><td>${city.covered_cells == null ? "none" : city.covered_cells + " cells"}</td></tr>
        <tr><td>Fixed costs at that plot</td><td>${city.fixed_costs == null ? "none" : lakh(city.fixed_costs)}</td></tr>
      </table>
      <p class="hint">${city.label}</p>
      <ul>${(city.open_points || []).map((item) => `<li>${item}</li>`).join("")}</ul>
    </div>
  `;
}

function setRegionStatus() {
  const node = document.getElementById("region-status");
  if (!state.region) {
    node.textContent = "No region selected yet.";
    return;
  }
  node.textContent = `Region: ${state.region.label || "drawn rectangle"} · south ${state.region.south.toFixed(3)}, west ${state.region.west.toFixed(3)}, north ${state.region.north.toFixed(3)}, east ${state.region.east.toFixed(3)}`;
}

async function refreshCoverage() {
  const response = await fetch("/api/coverage", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ assumptions: collectAssumptions() }),
  });
  state.coverage = await response.json();
}

async function loadMap() {
  const response = await fetch("/api/map");
  state.payload = await response.json();
  state.assumptions = state.payload.assumptions;
  state.coverage = state.payload.baseline_coverage;
  document.getElementById("banner").textContent = state.newCity
    ? `${state.payload.meta.study_area_label}. Demand, stores, plots, rents, and coverage are illustrative placeholders.`
    : BENGALURU_NOTE;
  const bbox = state.payload.meta.bbox;
  if (!state.map) {
    state.map = L.map("map", { maxBoundsViscosity: 1 });
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
    }).addTo(state.map);
    bindMapTools();
  }
  applyStudyBounds(bbox);
  renderAssumptions();
  drawMap();
  renderScorecard("card");
  renderSearchResults();
  refreshMapSize();
}

async function evaluateAt(lat, lon, rent) {
  const body = { lat, lon, assumptions: collectAssumptions() };
  if (rent != null) body.lease_rent_inr_per_sqft_month = rent;
  const response = await fetch("/api/evaluate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  state.evaluation = await response.json();
  drawMap();
  if (state.flow === "search") {
    const custom = !evaluationIsCandidate();
    document.getElementById("card").hidden = !custom;
    if (custom) renderScorecard("card");
    else document.getElementById("card").innerHTML = "";
    const match = candidateEvaluations().find((item) => samePoint(item, state.evaluation));
    if (match) {
      const block = document.querySelector(`[data-eval-plot="${match.plot_id}"]`);
      if (block) block.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
    return;
  }
  document.getElementById("card").hidden = false;
  renderScorecard("card");
}

async function runSearch() {
  if (!state.region) {
    state.searchResult = null;
    renderSearchResults();
    return;
  }
  state.searchResult = null;
  renderSearchResults();
  const response = await fetch("/api/search", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ assumptions: collectAssumptions(), bbox: regionBounds() }),
  });
  const result = await response.json();
  if (!response.ok) {
    state.searchResult = { empty_message: apiError(result, "Search failed"), candidates: [] };
  } else {
    state.searchResult = result;
  }
  renderSearchResults();
}

function setFlow(flow) {
  state.flow = flow;
  document.querySelectorAll(".flows button").forEach((button) => {
    button.setAttribute("aria-pressed", button.dataset.flow === flow);
  });
  document.getElementById("search-intro").hidden = flow !== "search";
  document.getElementById("search-tools").hidden = flow !== "search";
  document.getElementById("new-city-box").hidden = flow !== "new-city";
  document.getElementById("search-results").hidden = flow !== "search";
  if (flow === "evaluate") {
    document.getElementById("hint").textContent = "Existing store coverage is shown first. Pick any location on the map to evaluate a site. After you pick a site, overlap and new coverage appear.";
    document.getElementById("card").hidden = false;
    renderScorecard("card");
  } else if (flow === "search") {
    document.getElementById("hint").textContent = "Search a locality or draw a rectangle, then review ranked plots in that region. Click any other location to evaluate it.";
    setDrawing(false);
    state.evaluation = null;
    document.getElementById("card").hidden = true;
    document.getElementById("card").innerHTML = "";
    renderSearchResults();
    syncEvaluateIntro();
  } else {
    document.getElementById("hint").textContent = "Load a city to see placeholder demand, fixed costs, and coverage.";
    document.getElementById("card").hidden = true;
    renderNewCity();
    syncEvaluateIntro();
  }
  drawMap();
  refreshMapSize();
}

function setDrawing(on) {
  state.drawing = on;
  document.getElementById("draw-region").setAttribute("aria-pressed", on);
  if (!state.map) return;
  if (on) state.map.dragging.disable();
  else state.map.dragging.enable();
}

function bindMapTools() {
  state.map.on("click", (event) => {
    if (state.drawing || state.justDrew) return;
    if (state.flow === "evaluate" || state.flow === "search") {
      evaluateAt(event.latlng.lat, event.latlng.lng);
    }
  });
  state.map.on("mousedown", (event) => {
    if (!state.drawing || state.flow !== "search") return;
    state.drawStart = event.latlng;
  });
  state.map.on("mouseup", async (event) => {
    if (!state.drawing || !state.drawStart || state.flow !== "search") return;
    const south = Math.min(state.drawStart.lat, event.latlng.lat);
    const north = Math.max(state.drawStart.lat, event.latlng.lat);
    const west = Math.min(state.drawStart.lng, event.latlng.lng);
    const east = Math.max(state.drawStart.lng, event.latlng.lng);
    state.drawStart = null;
    setDrawing(false);
    if (north - south < 0.002 || east - west < 0.002) return;
    state.region = { south, west, north, east, label: "drawn rectangle" };
    state.evaluation = null;
    state.justDrew = true;
    setTimeout(() => { state.justDrew = false; }, 300);
    setRegionStatus();
    drawMap();
    await runSearch();
  });
}

document.getElementById("conditions").innerHTML = ["normal", "peak", "rain"].map((condition) => (
  `<button data-condition="${condition}" aria-pressed="${condition === "normal"}">${conditionLabel(condition)}</button>`
)).join("");

document.getElementById("conditions").onclick = (event) => {
  if (event.target.tagName !== "BUTTON") return;
  state.condition = event.target.dataset.condition;
  document.querySelectorAll("#conditions button").forEach((button) => {
    button.setAttribute("aria-pressed", button === event.target);
  });
  drawMap();
};

document.querySelector(".flows").onclick = (event) => {
  if (event.target.tagName === "BUTTON") setFlow(event.target.dataset.flow);
};

document.getElementById("apply-assumptions").onclick = async () => {
  await refreshCoverage();
  if (state.evaluation) {
    await evaluateAt(
      state.evaluation.lat,
      state.evaluation.lon,
      state.evaluation.lease_rent_inr_per_sqft_month
    );
  } else {
    drawMap();
  }
  if (state.flow === "search") await runSearch();
};

document.getElementById("search-results").onclick = (event) => {
  const row = event.target.closest("tr[data-plot]");
  if (row) evaluateAt(Number(row.dataset.lat), Number(row.dataset.lon), Number(row.dataset.rent));
};

document.getElementById("search-locality").onclick = async () => {
  const query = document.getElementById("locality-query").value.trim();
  if (!query) return;
  document.getElementById("region-status").textContent = `Looking up ${query}…`;
  const response = await fetch("/api/locality", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query }),
  });
  const result = await response.json();
  if (!response.ok) {
    document.getElementById("region-status").textContent = apiError(result, "Locality lookup failed");
    return;
  }
  state.region = { ...result.bbox, label: result.display_name };
  state.evaluation = null;
  state.map.fitBounds([[state.region.south, state.region.west], [state.region.north, state.region.east]]);
  setRegionStatus();
  drawMap();
  await runSearch();
};

document.getElementById("draw-region").onclick = () => setDrawing(!state.drawing);

document.getElementById("clear-region").onclick = () => {
  state.region = null;
  state.searchResult = null;
  state.evaluation = null;
  setDrawing(false);
  setRegionStatus();
  document.getElementById("card").hidden = true;
  document.getElementById("card").innerHTML = "";
  drawMap();
  renderSearchResults();
};

document.getElementById("load-city").onclick = async () => {
  const city = document.getElementById("city-name").value.trim();
  if (!city) return;
  document.getElementById("banner").textContent = `Preparing OpenStreetMap data for ${city}…`;
  const response = await fetch("/api/new-city", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ city, assumptions: collectAssumptions() }),
  });
  const result = await response.json();
  if (!response.ok) {
    document.getElementById("banner").textContent = apiError(result, "New city load failed");
    return;
  }
  state.payload = result.map;
  state.coverage = result.map.baseline_coverage;
  state.evaluation = result.best_coverage_site;
  state.newCity = result;
  document.getElementById("banner").textContent =
    `Note: ${result.map.meta.study_area_label} Ride budget ${result.ride_minutes} min. Placeholder demand ${n(result.market_demand)} orders/day.`;
  applyStudyBounds(state.payload.meta.bbox);
  renderNewCity();
  document.getElementById("card").hidden = true;
  document.getElementById("card").innerHTML = "";
  drawMap();
  refreshMapSize();
};

window.addEventListener("resize", refreshMapSize);

document.getElementById("reset-city").onclick = async () => {
  await fetch("/api/reset-bengaluru", { method: "POST" });
  state.evaluation = null;
  state.newCity = null;
  state.region = null;
  state.searchResult = null;
  renderNewCity();
  await loadMap();
};

loadMap();
