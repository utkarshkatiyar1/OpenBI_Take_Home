// Presentation only.
// Every number shown here is returned by the API (metrics/definitions.py).
// Nothing is calculated in this file.

const STAGES = ["Applied", "Screen", "Interview", "Offer", "Hired", "Rejected", "Withdrawn"];

let token = null;
try {
  token = sessionStorage.getItem("tok");
} catch (e) {
  /* storage can be unavailable (private mode); the page still works without it */
}

const $ = (id) => document.getElementById(id);

// ---------- formatting helpers ----------

const HTML_ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => HTML_ESCAPES[ch]);
}

function fmt(value, unit) {
  if (value == null) return "n/a";
  switch (unit) {
    case "inr":
      return "₹" + Number(value).toLocaleString("en-IN");
    case "percent":
      return value + "%";
    case "days":
      return value + " days";
    default:
      return Number(value).toLocaleString("en-IN");
  }
}

const pill = (stage) => `<span class="pill ${esc(stage)}">${esc(stage)}</span>`;
const dateOnly = (ts) => esc(String(ts || "").slice(0, 10));

// ---------- API ----------

async function api(path) {
  const res = await fetch(path, { headers: { Authorization: "Bearer " + token } });
  if (res.status === 401) {
    signOut();
    throw new Error("Session expired");
  }
  if (!res.ok) throw new Error("Request failed (" + res.status + ")");
  return res.json();
}

// ---------- rendering ----------

function card(label, value, delta) {
  const cls = (delta && delta.cls) || "";
  const text = delta ? delta.text : "";
  return `
    <div class="card">
      <div class="l">${esc(label)}</div>
      <div class="v">${esc(value)}</div>
      <div class="d ${cls}">${esc(text)}</div>
    </div>`;
}

// Describes a period-over-period result. The delta itself comes from the API.
function describeChange(pop) {
  if (pop.delta == null) return { text: "No prior period data" };
  const sign = pop.delta > 0 ? "+" : "";
  let cls = "";
  if (pop.improved != null) cls = pop.improved ? "up" : "down";
  return { text: `${sign}${pop.delta} vs previous period (${pop.previous})`, cls };
}

// columns: [field, heading, optionalRenderer]
function renderTable(elementId, columns, rows, emptyMessage) {
  const el = $(elementId);
  if (!rows.length) {
    el.innerHTML = `<tbody><tr><td class="empty">${esc(emptyMessage || "Nothing to show")}</td></tr></tbody>`;
    return;
  }
  const head = columns.map(([, heading]) => `<th>${esc(heading)}</th>`).join("");
  const body = rows
    .map((row) => {
      const cells = columns
        .map(([field, , render]) => `<td>${render ? render(row[field]) : esc(row[field])}</td>`)
        .join("");
      return `<tr>${cells}</tr>`;
    })
    .join("");
  el.innerHTML = `<thead><tr>${head}</tr></thead><tbody>${body}</tbody>`;
}

function renderKpis(summary) {
  $("kpis").innerHTML = [
    card(summary.unique_people.label, fmt(summary.unique_people.value)),
    card("At Offer on " + summary.pipeline_at_offer.params.as_of, fmt(summary.pipeline_at_offer.value)),
    card(summary.time_to_hire.label, fmt(summary.time_to_hire.current, "days"), describeChange(summary.time_to_hire)),
    card(summary.hires.label, fmt(summary.hires.current), describeChange(summary.hires)),
    card("Offer acceptance, all time", fmt(summary.offer_acceptance.value, "percent")),
    card("Engineering offered salary", fmt(summary.engineering_offered_salary.value, "inr")),
  ].join("");

  $("kpinote").textContent =
    `Period ${summary.period[0]} to ${summary.period[1]}. ` +
    "Comparisons are against the equal-length period before it. " +
    "Figures cover only requisitions you have access to.";
}

function renderFunnel(steps) {
  $("funnel").innerHTML = steps
    .map(
      (step) => `
        <div class="step">
          <span>${esc(step.from)} → ${esc(step.to)}</span>
          <div class="track"><div class="fill" style="width:${Number(step.value) || 0}%"></div></div>
          <b>${esc(fmt(step.value, "percent"))}</b>
        </div>`
    )
    .join("");
}

function renderRequisitions(reqs) {
  renderTable(
    "reqs",
    [
      ["req_id", "Req"],
      ["title", "Title"],
      ["department", "Department"],
      ["location", "Location"],
      ["status", "Status"],
      ["headcount", "Headcount"],
    ],
    reqs,
    "No requisitions are assigned to you"
  );

  // keep the current choice when the list is refreshed
  const select = $("reqf");
  const selected = select.value;
  select.length = 1;
  reqs.forEach((r) => select.add(new Option(`${r.req_id} · ${r.title}`, r.req_id)));
  select.value = selected;
}

// ---------- candidates table ----------

let candidateRows = [];

async function loadCandidates() {
  try {
    const params = new URLSearchParams({ limit: "200" });
    if ($("reqf").value) params.set("req_id", $("reqf").value);
    if ($("stagef").value) params.set("stage", $("stagef").value);
    candidateRows = await api("/api/applications?" + params);
    renderCandidates();
  } catch (err) {
    $("msg").textContent = err.message;
  }
}

function renderCandidates() {
  const needle = $("q").value.trim().toLowerCase();
  const rows = needle
    ? candidateRows.filter((r) => `${r.full_name} ${r.email}`.toLowerCase().includes(needle))
    : candidateRows;

  renderTable(
    "apps",
    [
      ["application_id", "Application"],
      ["full_name", "Candidate"],
      ["email", "Email"],
      ["req_id", "Req"],
      ["title", "Role"],
      ["current_stage", "Stage", pill],
      ["applied_at", "Applied", dateOnly],
    ],
    rows,
    "No candidates match"
  );
}

// ---------- page load ----------

async function load() {
  $("msg").textContent = "";
  try {
    const period = `start=${$("start").value}&end=${$("end").value}`;
    const [me, summary, reqs] = await Promise.all([
      api("/api/me"),
      api("/api/summary?" + period),
      api("/api/requisitions"),
    ]);

    $("who").textContent = me.name;
    $("role").textContent = me.role.replace("_", " ");

    renderKpis(summary);
    renderFunnel(summary.funnel);
    renderRequisitions(reqs);
    await loadCandidates();
  } catch (err) {
    $("msg").textContent = err.message;
  }
}

// ---------- sign in / out ----------

async function signIn(event) {
  event.preventDefault();
  $("lerr").textContent = "";
  $("go").disabled = true;
  try {
    const res = await fetch("/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: $("em").value, password: $("pw").value }),
    });
    if (!res.ok) {
      $("lerr").textContent = "Email or password is incorrect";
      return;
    }
    token = (await res.json()).access_token;
    try {
      sessionStorage.setItem("tok", token);
    } catch (e) {
      /* see above */
    }
    $("pw").value = "";
    showApp();
  } catch (err) {
    $("lerr").textContent = "Could not reach the server";
  } finally {
    $("go").disabled = false;
  }
}

function signOut() {
  try {
    sessionStorage.removeItem("tok");
  } catch (e) {
    /* see above */
  }
  token = null;
  $("app").classList.add("hidden");
  $("login").classList.remove("hidden");
}

function showApp() {
  $("login").classList.add("hidden");
  $("app").classList.remove("hidden");
  load();
}

// ---------- wiring ----------

STAGES.forEach((stage) => $("stagef").add(new Option(stage, stage)));

$("login").addEventListener("submit", signIn);
$("out").onclick = signOut;
$("ref").onclick = load;
$("reqf").onchange = loadCandidates;
$("stagef").onchange = loadCandidates;
$("q").oninput = renderCandidates;

if (token) showApp();
