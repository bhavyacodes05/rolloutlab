"use strict";
const $ = (id) => document.getElementById(id);
let activeRun = null;
let pinnedRun = null;
let selectedWeight = null;
let chartMetric = "latency";
const stages = [5, 25, 50, 90, 100];
const reasons = {
  insufficient_data: "Too few requests",
  error_budget: "Error limit exceeded",
  latency_regression: "p95 ratio exceeded",
  within_policy: "Within guardrails",
};
const labels = { continue: ["Pass", "pass"], rollback: ["Rollback", "fail"], pause: ["Pause", "wait"] };
function element(tag, data, cls) {
  const node = document.createElement(tag);
  node.textContent = data;
  if (cls) node.className = cls;
  return node;
}
function drawStages(run) {
  $("stages").replaceChildren(...stages.map((weight) => {
    const stage = run?.timeline.find((entry) => entry.weight === weight);
    const [text, cls] = stage ? labels[stage.decision] :
      (weight === 100 && run?.outcome === "promote" ? ["Promoted", "pass"] : ["Pending", ""]);
    const li = element("li", "", cls);
    const caption = [element("strong", weight + "%"), element("span", text)];
    if (stage) {
      const button = element("button", "");
      button.type = "button";
      button.dataset.stage = weight;
      button.setAttribute("aria-label", "Inspect " + weight + "% stage");
      button.setAttribute("aria-pressed", String(weight === selectedWeight));
      button.append(...caption);
      button.addEventListener("click", () => selectStage(weight));
      li.append(button);
    } else {
      li.append(...caption);
    }
    return li;
  }));
}
function drawResult(run) {
  const title = { promote: "Promoted", rollback: "Rolled back", pause: "Paused" }[run.outcome];
  const failure = run.timeline.at(-1).reasons.map((code) => reasons[code]).join(" and ");
  const detail = {
    promote: "Every measured stage passed. The new version receives all traffic.",
    rollback: failure + ". Traffic returned to the stable version.",
    pause: failure + ". Traffic stays at the current weight while more data is collected.",
  };
  $("result").className = "result " + run.outcome;
  $("result-title").textContent = title;
  $("result-detail").textContent = detail[run.outcome];
  $("weight").textContent = run.final_weight + "%";
  activeRun = run;
  selectedWeight = run.timeline.at(-1).weight;
  $("evidence").hidden = false;
  $("pin-run").disabled = false;
  drawStages(run);
  drawEvidence();
  drawComparison();
  $("measurements").replaceChildren(...run.timeline.map((stage) => {
    const c = stage.canary, s = stage.stable;
    const row = element("tr", "", labels[stage.decision][1]);
    const items = [
      stage.weight + "%",
      c.requests.toLocaleString() + " / " + s.requests.toLocaleString(),
      c.error_pct.toFixed(2) + "% / " + s.error_pct.toFixed(2) + "%",
      c.p95_ms + " / " + s.p95_ms + " ms (" + stage.p95_ratio.toFixed(2) + "×)",
    ];
    items.forEach((item) => row.append(element("td", item)));
    const decision = element("td", "");
    decision.append(element("strong", stage.reasons.map((code) => reasons[code]).join(" + ")));
    row.append(decision);
    return row;
  }));
}
function selectStage(weight) {
  selectedWeight = weight;
  $("stages").querySelectorAll("button").forEach((button) =>
    button.setAttribute("aria-pressed", String(Number(button.dataset.stage) === weight))
  );
  drawEvidence();
}
function svgElement(tag, attrs = {}, content = "") {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  Object.entries(attrs).forEach(([key, value]) => node.setAttribute(key, value));
  if (content) node.textContent = content;
  return node;
}
function drawEvidence() {
  const run = activeRun;
  const latency = chartMetric === "latency";
  const chartTitle = latency ? "p95 latency by traffic stage" : "Error rate by traffic stage";
  const svg = svgElement("svg", {
    viewBox: "0 0 540 190", class: "chart-square", role: "img", "aria-label": chartTitle,
  });
  const unit = latency ? " ms" : "%";
  const series = run.timeline.map((stage) => ({
    weight: stage.weight,
    stable: latency ? stage.stable.p95_ms : stage.stable.error_pct,
    canary: latency ? stage.canary.p95_ms : stage.canary.error_pct,
    limit: latency ? run.policy.max_p95_ratio * stage.stable.p95_ms : run.policy.max_error_pct,
  }));
  const max = Math.max(...series.flatMap((s) => [s.stable, s.canary, s.limit])) * 1.13;
  const left = 64, right = 508, top = 15, bottom = 154;
  const x = (weight) => left + (stages.indexOf(weight) + 0.5) * (right - left) / 4;
  const y = (value) => bottom - value * (bottom - top) / max;
  svg.append(svgElement("title", {}, chartTitle),
    svgElement("desc", {}, series.map((s) => s.weight + "% traffic: canary " + s.canary.toFixed(2) +
      unit + ", stable " + s.stable.toFixed(2) + unit + ", guardrail " + s.limit.toFixed(2) + unit).join(". ")));
  svg.append(svgElement("rect", { x: x(selectedWeight) - 25, y: top, width: 50, height: bottom - top, class: "selected" }));
  for (let i = 0; i <= 3; i++) {
    const value = max * i / 3;
    svg.append(svgElement("line", { x1: left, x2: right, y1: y(value), y2: y(value), class: "gridline" }),
      svgElement("text", { x: left - 5, y: y(value) + 4, "text-anchor": "end" }, value.toFixed(latency ? 0 : 1) + unit));
  }
  stages.slice(0, -1).forEach((weight) =>
    svg.append(svgElement("text", { x: x(weight), y: 178, "text-anchor": "middle" }, weight + "%"))
  );
  ["limit", "stable", "canary"].forEach((key) => {
    const points = series.map((s) => x(s.weight) + "," + y(s[key])).join(" ");
    const last = series.at(-1);
    svg.append(svgElement("polyline", { points, class: "series " + key }));
    if (key === "limit" && series.length === 1) {
      svg.append(svgElement("line", { x1: x(last.weight) - 14, x2: x(last.weight) + 14,
        y1: y(last.limit), y2: y(last.limit), class: "series limit" }));
    }
    if (key !== "limit") series.forEach((s) =>
      svg.append(svgElement("circle", { cx: x(s.weight), cy: y(s[key]), r: 4, class: "dot " + key }))
    );
  });
  $("cohort-chart").replaceChildren(svg);
  const stage = run.timeline.find((item) => item.weight === selectedWeight);
  const noData = stage.decision === "pause";
  const minimum = Math.min(stage.stable.requests, stage.canary.requests);
  const errorFail = stage.reasons.includes("error_budget");
  const latencyFail = stage.reasons.includes("latency_regression");
  const interpretation = noData
    ? "Paused because the smaller cohort has " + minimum + " requests, below the " + run.policy.min_samples +
      " minimum. The error and latency points are descriptive; they did not vote on the release."
    : stage.decision === "rollback"
      ? "The sample floor passed. " + stage.reasons.map((code) => reasons[code]).join(" and ") +
        ", so the candidate was sent back to 0%."
      : "Both cohorts met the sample floor and stayed within the canary guardrails.";
  $("stage-title").textContent = "At " + stage.weight + "% canary traffic";
  $("stage-explanation").textContent = interpretation;
  function guard(title, value, cls) {
    const card = element("div", "", cls);
    card.append(element("dt", title), element("dd", value));
    return card;
  }
  $("stage-guards").replaceChildren(
    guard("Sample floor", minimum + " / " + run.policy.min_samples + " required", noData ? "wait" : "pass"),
    guard("Canary error limit", noData ? "Not evaluated" :
      stage.canary.error_pct.toFixed(2) + "% / " + run.policy.max_error_pct + "% max", noData ? "" : errorFail ? "fail" : "pass"),
    guard("Canary p95 limit", noData ? "Not evaluated" :
      stage.p95_ratio.toFixed(2) + "× / " + run.policy.max_p95_ratio + "× max", noData ? "" : latencyFail ? "fail" : "pass"),
  );
}
function setChartMetric(metric) {
  chartMetric = metric;
  $("chart-latency").setAttribute("aria-pressed", String(metric === "latency"));
  $("chart-error").setAttribute("aria-pressed", String(metric === "error"));
  if (activeRun) drawEvidence();
}
$("chart-latency").addEventListener("click", () => setChartMetric("latency"));
$("chart-error").addEventListener("click", () => setChartMetric("error"));

function drawComparison() {
  $("comparison").hidden = !pinnedRun || !activeRun;
  $("pin-run").textContent = pinnedRun ? "Clear pin" : "Pin this run";
  if (!pinnedRun || !activeRun) return;
  function card(title, run) {
    const article = element("article", "");
    const result = { promote: "Promote", rollback: "Rollback", pause: "Pause" }[run.outcome];
    article.append(element("span", title), element("strong", result + " at " + run.final_weight + "% traffic"),
      element("span", "Sample floor " + run.policy.min_samples + " · errors " + run.policy.max_error_pct +
        "% · p95 " + run.policy.max_p95_ratio + "×"));
    return article;
  }
  const note = pinnedRun === activeRun ? "Pinned. Change a guardrail and run the same scenario again." :
    pinnedRun.scenario !== activeRun.scenario ? "These runs use different scenarios, so metrics may also have changed." :
      "Same scenario and seed. Differences in the outcome come from your guardrails.";
  $("comparison").replaceChildren(card("Pinned run", pinnedRun), card("Current run", activeRun), element("p", note));
}
$("pin-run").addEventListener("click", () => {
  pinnedRun = pinnedRun ? null : activeRun;
  drawComparison();
});

drawStages();
$("controls").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("request-error").hidden = true;
  $("launch").disabled = true;
  const data = {
    scenario: $("scenario").value,
    policy: {
      min_samples: $("samples").valueAsNumber,
      max_error_pct: $("errors").valueAsNumber,
      max_p95_ratio: $("ratio").valueAsNumber,
    },
  };
  try {
    const response = await fetch("/api/simulate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error);
    drawResult(result);
  } catch (error) {
    $("request-error").textContent = "Could not run: " + error.message;
    $("request-error").hidden = false;
  } finally {
    $("launch").disabled = false;
  }
});
