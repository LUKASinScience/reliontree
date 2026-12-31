"""Wrap the dependency-free SVG job-tree render in a minimal self-contained
HTML page. No JS framework, no server required — opens directly via
`file://` in any browser. Pure stdlib."""

import html
import json
from pathlib import Path

from .view_assets import VIEW_CSS, VIEW_JS
from .relion_maps import RANK_MASK, card_maps, list_job_maps
from .relion_fsc import fsc_curves
from .relion_orientation import _class_files, has_orientation, job_orientation
from .relion_treebuild import pick_classes, render_svg, ordered_jobs, job_type, JOB_TYPE_COLORS, DEFAULT_TYPE_COLOR
from .relion_classes import class_convergence, class_iter_thumbs, SETTLED_CHANGES, TINY_SHARE
from .relion_export import history_rows, rows_to_csv
from .theme import THEME_CSS

_PAGE = """<!doctype html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>reliontree — {title_short}</title>
<style>
{theme_css}
  body {{ display: flex; height: 100vh; margin: 0; }}
  h1 {{ font-size: 14px; color: var(--text-muted); margin: 0 0 12px 0; word-break: break-all; }}
  #sidebar {{ width: 280px; flex: none; overflow-y: auto; border-right: 1px solid var(--border);
              background: var(--surface); padding: 12px 0; }}
  #sidebar input[type=text] {{ width: calc(100% - 24px); margin: 0 12px 8px; padding: 6px; box-sizing: border-box; }}
  .job-item {{ display: flex; flex-wrap: wrap; align-items: center; gap: 2px 6px;
               padding: 5px 12px 5px 9px; cursor: pointer; font-size: 12px; border-left: 4px solid transparent; }}
  .job-item.side .job-label {{ opacity: 0.6; }}
  .job-item .jid {{ font-size: 10px; color: var(--text-muted); }}
  .job-item .star {{ color: var(--accent); font-size: 11px; }}
  .job-item:hover {{ background: var(--neutral-bg) !important; }}
  .job-item.selected {{ background: var(--accent-bg) !important; font-weight: bold; }}
  .job-item .job-label {{ flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
  .job-item .job-meta {{ flex: 0 0 100%; display: flex; align-items: center; gap: 6px;
                          font-size: 11px; color: var(--text-muted); padding-left: 20px; }}
  .job-item .tree-btn {{ flex: none; font-size: 11px; padding: 1px 6px; border: 1px solid var(--border);
                          border-radius: 4px; background: var(--surface); cursor: pointer; color: var(--text); }}
  .job-item .tree-btn:hover {{ background: var(--accent-bg); }}
  .job-item input[type=checkbox] {{ flex: none; margin: 0; }}
  .job-item .badge {{ flex: none; }}
  @keyframes pulse {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.4; }} }}
  .badge-running {{ animation: pulse 1.5s ease-in-out infinite; }}
  #compareBar {{ padding: 6px 12px; font-size: 11px; color: var(--text-muted); display: flex;
                 flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 4px;
                 border-bottom: 1px solid var(--border); }}
  #compareBar button {{ font-size: 11px; padding: 3px 8px; }}
  #compareBar button:disabled {{ color: var(--text-muted); cursor: default; opacity: 0.5; }}
  .drawer table.diff td, .modal-box table.diff td {{ border-bottom: 1px solid var(--border); }}
  .drawer table.diff td:not(.key) {{ word-break: break-word; }}
  .drawer table.diff td.diff-key {{ white-space: normal; word-break: break-word; }}
  .drawer .diff-key, .modal-box .diff-key {{ font-weight: bold; }}
  .modal-box table.diff th {{ text-align: left; padding: 4px 10px 4px 0; border-bottom: 1px solid var(--border); }}
  .drawer .why-btn {{ font-size: 12px; margin-bottom: 12px; }}
  #main {{ flex: 1; overflow: auto; padding: 24px; }}
  .wrap {{ overflow: auto; padding: 12px; }}
  .job-card {{ cursor: pointer; }}
  .job-card, .edge {{ transition: opacity 0.12s; }}
  svg .dim {{ opacity: 0.15 !important; }}
  .focus-main .job-card:not(.main), .focus-main .edge:not(.main) {{ opacity: 0.18 !important; }}
  #updated {{ font-size: 12px; color: var(--text-muted); align-self: center; margin-left: 8px; }}
  #toolbar button.on {{ background: var(--accent-bg); border-color: var(--accent); }}
  #toolbar {{ margin-bottom: 12px; display: flex; gap: 8px; flex-wrap: wrap; }}
  #toolbar button {{ font-size: 12px; }}
  #toolbar label {{ font-size: 12px; color: var(--text-muted); display: flex; align-items: center; gap: 4px; margin-left: 8px; }}
  #jobTable tbody tr {{ cursor: pointer; }}
  #jobTable tbody tr:hover {{ background: var(--neutral-bg); }}

  /* Both side panels are the same kind of thing: a slide-in drawer fixed to
     the right edge, opened by a toolbar button, one at a time. Neither
     reserves permanent layout width the way the old always-on #browse
     sidebar did. */
  .drawer {{ position: fixed; top: 0; right: 0; height: 100vh; width: 320px;
             background: var(--surface); border-left: 1px solid var(--border); box-shadow: var(--shadow);
             padding: 16px; font-size: 13px; overflow-y: auto; overflow-x: hidden;
             transform: translateX(100%); transition: transform 0.15s ease; z-index: 20; }}
  .drawer.open {{ transform: translateX(0); }}
  #detail {{ width: min(100vw, max(540px, 68vw)); max-width: 1300px; }}
  .drawer .chips {{ display: flex; flex-wrap: wrap; gap: 6px; margin: 0 0 12px 0; }}
  .drawer .chip {{ background: var(--neutral-bg); border-radius: 12px; padding: 2px 10px; font-size: 12px; }}
  .drawer details.sec {{ border-top: 1px solid var(--border); padding: 8px 0; }}
  .drawer details.sec > summary {{ font-weight: bold; font-size: 14px; cursor: pointer; padding: 4px 0; }}
  .drawer h2, .drawer h3, .modal-box h2, .modal-box h3 {{ margin: 0 0 12px 0; font-size: 15px; }}
  .drawer .close-btn, .modal-box .close-btn {{ float: right; border: none; background: none; font-size: 16px;
                         cursor: pointer; color: var(--text-muted); line-height: 1; }}
  .drawer .close-btn:hover, .modal-box .close-btn:hover {{ color: var(--text); }}
  .drawer .close-btn, .modal-box .close-btn, .qrx {{ font-size: 26px; min-width: 40px; min-height: 40px; }}
  .drawer table {{ border-collapse: collapse; width: 100%; table-layout: fixed; }}
  .modal-box table {{ border-collapse: collapse; width: 100%; }}
  .drawer td, .modal-box td {{ padding: 3px 8px 3px 0; vertical-align: top; font-size: 12px; border-bottom: none; }}
  .drawer td.key {{ color: var(--text-muted); white-space: nowrap; }}
  .drawer .path {{ word-break: break-all; color: var(--text); margin-bottom: 10px; font-size: 12px; }}
  .drawer .note, .modal-box .note {{ color: var(--text-muted); font-style: italic; font-size: 12px; }}
  .drawer a.nav {{ display: block; box-sizing: border-box; width: 100%; text-decoration: none; margin-bottom: 4px;
                         border: 1px solid var(--border); border-radius: 6px; background: var(--surface);
                         padding: 6px 8px; font-size: 12px; color: var(--accent); }}
  .drawer a.nav:hover {{ background: var(--accent-bg); }}
  .drawer a.nav.open-project {{ color: var(--accent-text); background: var(--accent); border-color: var(--accent); font-weight: bold; }}
  .drawer a.nav.open-project:hover {{ filter: brightness(0.9); }}

  /* Compare needs real width for N side-by-side values -- the 320px
     side drawer that works for a single job's key/value list was always
     too cramped for this, hence the separate centered modal. */
  .modal-overlay {{ display: none; position: fixed; inset: 0; background: rgba(0,0,0,0.4);
                     z-index: 30; align-items: center; justify-content: center; }}
  .modal-overlay.open {{ display: flex; }}
  .modal-box {{ position: relative; background: var(--surface); border-radius: var(--radius);
                box-shadow: var(--shadow); padding: 24px; width: min(900px, 92vw);
                max-height: 85vh; overflow-y: auto; overflow-x: auto; }}
  .modal-box table.diff {{ table-layout: auto; }}
  .modal-box td.diff-key {{ padding-top: 10px; }}
  /* Mobile layout: the Job list is the start page, the tree opens with the "Tree" button. */
  #topRow {{ display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; }}
  #topRow h1 {{ min-width: 0; }}
  #qrDock {{ flex: none; margin: 0 0 8px; }}
  .qrcard {{ position: relative; display: flex; align-items: center; gap: 10px; padding: 8px 26px 8px 8px; background: var(--surface); border: 1px solid var(--border); border-radius: 10px; font-size: 11px; line-height: 1.3; max-width: 250px; }}
  .qrcard svg {{ flex: none; width: 96px; height: 96px; border-radius: 6px; }}
  .qrcard .qrtxt {{ min-width: 0; }}
  .qrcard p {{ margin: 0 0 4px; }}
  .qrx {{ position: absolute; top: 2px; right: 2px; border: 0; background: none; font-size: 16px; line-height: 1; padding: 2px 6px; cursor: pointer; z-index: 1; }}
  .remote #v3chi, .remote [onclick*="open3d"], .remote button[title*="in ChimeraX"] {{ display: none !important; }}
  #treeBtn, #backBtn, #phoneBar {{ display: none; }}
  /* Touch screens at any width (tablets): bigger targets, no iOS focus-zoom; the two-pane layout stays */
  @media (pointer: coarse) {{
    button, select, #sidebar input[type=text] {{ min-height: 40px; }}
    #sidebar input[type=text], select {{ font-size: 16px; }}
    .job-item {{ padding-top: 10px; padding-bottom: 10px; }}
    .job-item .pick, .job-item .tree-btn {{ min-width: 36px; min-height: 36px; }}
    .drawer {{ width: min(420px, 92vw); }}
  }}
  @media (min-width: 761px) and (max-width: 1100px) {{ #sidebar {{ width: 240px; }} }}
  @media (max-width: 760px) {{
    body {{ display: block; height: auto; background: var(--bg); }}
    #sidebar {{ width: auto; border-right: 0; min-height: 100vh; box-sizing: border-box; padding-bottom: env(safe-area-inset-bottom); }}
    #main {{ display: none; padding: 0 12px 12px; }}
    body.show-main #main {{ display: block; }}
    body.show-main #sidebar {{ display: none; }}
    /* same idea as LaBook's phone top bar: slim, sticky, one primary button */
    #phoneBar, #backBtn {{ display: flex; align-items: center; gap: 8px; position: sticky; top: 0; z-index: 20; height: 48px;
        padding: 0 12px; margin: 0 0 8px; background: var(--surface); border-bottom: 1px solid var(--border); box-sizing: border-box; }}
    #phoneBar b {{ flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 15px; }}
    #treeBtn {{ display: inline-block; margin: 0; padding: 0 14px; min-height: 36px; }}
    #backBtn {{ width: calc(100% + 24px); margin: 0 -12px 8px; border-width: 0 0 1px; text-align: left; font-size: 14px; }}
    #sidebar input[type=text], #sidebar select {{ font-size: 16px; min-height: 40px; }}     /* 16px: iOS Safari zooms smaller inputs on focus */
    #qrDock {{ display: none !important; }}
    #main select {{ max-width: 100%; box-sizing: border-box; }}
    #pathBar {{ display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }}     /* pointless to scan from the phone itself */
    #compareBar, .job-item input[type=checkbox], .job-item .pick, .job-item .tree-btn {{ display: none !important; }}   /* compare and path picking need a mouse */
    .job-item {{ margin: 0 12px 8px; padding: 12px; border-top: 1px solid var(--border); border-right: 1px solid var(--border); border-bottom: 1px solid var(--border); border-radius: 10px; background: var(--surface); }}
    .job-item .job-label {{ font-size: 15px; }}
    #sidebar button, #sidebar select, #main button, #main select {{ min-height: 40px; }}
    .drawer, #detail {{ width: 100vw; max-width: 100vw; box-sizing: border-box; }}
  }}
{view_css}
</style>
</head>
<body class="{body_class}">
<div id="sidebar">
  <div id="phoneBar"><b title="{title}">{title_short}</b><button id="treeBtn" onclick="document.body.classList.add('show-main')">&#9638; Tree</button></div>
  <input id="jobFilter" type="text" placeholder="filter jobs...">
  <div id="filterRow" style="display:flex; gap:6px; margin:0 12px 8px;">
    <select id="typeFilter" style="flex:1; min-width:0;"><option value="">all types</option></select>
    <select id="stateFilter" style="flex:1; min-width:0;">
      <option value="">all states</option>
      <option value="succeeded">succeeded</option>
      <option value="failed">failed</option>
      <option value="running">running</option>
      <option value="aborted">aborted</option>
      <option value="scheduled">scheduled</option>
      <option value="missing">missing</option>
      <option value="unknown">unknown</option>
    </select>
  </div>
  <div style="margin:0 12px 8px;">
    <select id="convFilter" style="width:100%;" title="Class2D/Class3D only: share of particles still switching class in the last iteration">
      <option value="">any convergence</option>
      <option value="open">not converged (&gt;5% switching)</option>
      <option value="done">converged (&le;5% switching)</option>
    </select>
  </div>
  <div id="compareBar">
    <span id="compareCount">0 selected</span>
    <button id="compareBtn" disabled onclick="showCompare()">Compare</button>
  </div>
  <div id="jobList"></div>
</div>
<div id="main">
<button id="backBtn" onclick="document.body.classList.remove('show-main')">&larr; Jobs</button>
<div id="topRow"><h1 title="{title}">{title_short}{experiment_badge}</h1>{qr_dock}</div>
<div id="toolbar">
  <button id="viewToggle" onclick="toggleView()">&#9638; Table view</button>
  <select id="exportSel" onchange="doExport(this.value); this.value = ''" title="export the tree or the table">
    <option value="">Export&hellip;</option><option value="svg">SVG (tree)</option><option value="png">PNG (tree)</option>
    <option value="csv">CSV (table)</option><option value="json">JSON (data)</option></select>
  <button onclick="location.reload()">&#8635; Update now</button>
  <span id="pathBar"><span class="lbl">Paths</span>
    <span class="seg"><button id="vAll" class="on" onclick="setViewMode('all')" title="whole tree, selected paths highlighted">Full tree</button><button id="vOnly" onclick="setViewMode('only')" disabled title="only the selected paths, laid out compactly">Selection only</button></span>
    <button id="pLatest" onclick="showLatest()" title="path that led to the latest result">&#9733; Latest</button>
    <select id="pathPick" onchange="pickPath(this.value); this.value = ''" title="choose a result to show its path (first pick = A, next = B)"><option value="">Path to&hellip;</option></select>
    <span id="pA" class="pchip pchip-a" hidden></span><span id="pB" class="pchip pchip-b" hidden></span>
    <button id="pClear" onclick="clearPaths()" title="deselect both paths" hidden>Clear</button></span>
  <span id="zoomBar"><button onclick="zoomBy(1/1.25)" title="zoom out">&minus;</button><button onclick="zoomBy(1.25)" title="zoom in">+</button>
    <button onclick="actualSize()" title="cards at actual size, back to the top">100%</button><button onclick="overview()" title="whole tree on one screen">Overview</button></span>
  {auto_refresh_toggle}
  <span id="updated"></span>
  {browse_button}{settings_button}
</div>
{scope_banner}
<div id="pathPanel" hidden></div>
<div class="wrap" id="treeView">
{svg}
</div>
<div class="wrap" id="tableView" style="display:none">
  <table id="jobTable"><thead><tr>
    <th>Job</th><th>Type</th><th>State</th><th>Parent(s)</th><th>Resolution</th><th>Particles</th><th>Switch/it</th>
  </tr></thead><tbody></tbody></table>
</div>
</div>
<div id="detail" class="drawer"></div>
<div id="compareModal" class="modal-overlay" onclick="if (event.target === this) closeCompareModal()">
  <div class="modal-box">
    <button class="close-btn" onclick="closeCompareModal()">&times;</button>
    <div id="compareModalBody"></div>
  </div>
</div>
{browse_panel}
{settings_panel}
<script>
const JOBS = {jobs_json};
const CSV_TEXT = {csv_json};
const INTERACTIVE = {interactive_json};
const TOKEN = {token_json};
const TYPE_COLORS = {type_colors_json};
const ORIENT = {orient_json};

function download(filename, text, mime) {{
  const blob = new Blob([text], {{type: mime}});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
  URL.revokeObjectURL(a.href);
}}

function svgSource() {{
  // export the whole tree at 1:1, not the current pan/zoom window
  const c = document.querySelector(".wrap svg").cloneNode(true);
  c.setAttribute("width", c.dataset.w); c.setAttribute("height", c.dataset.h);
  c.setAttribute("viewBox", "0 0 " + c.dataset.w + " " + c.dataset.h);
  return new XMLSerializer().serializeToString(c);
}}

function exportSvg() {{
  download("tree.svg", svgSource(), "image/svg+xml");
}}

function exportPng() {{
  const svg = document.querySelector(".wrap svg");
  const w = +svg.dataset.w, h = +svg.dataset.h;
  const img = new Image();
  const svgBlob = new Blob([svgSource()], {{type: "image/svg+xml;charset=utf-8"}});
  const url = URL.createObjectURL(svgBlob);
  img.onload = () => {{
    const canvas = document.createElement("canvas");
    canvas.width = w; canvas.height = h;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "white";
    ctx.fillRect(0, 0, w, h);
    ctx.drawImage(img, 0, 0, w, h);
    URL.revokeObjectURL(url);
    canvas.toBlob(blob => {{
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "tree.png";
      a.click();
      URL.revokeObjectURL(a.href);
    }});
  }};
  img.src = url;
}}

function doExport(kind) {{
  ({{svg: exportSvg, png: exportPng, csv: exportCsv, json: exportJson}})[kind]?.();
}}

function exportCsv() {{
  download("jobs.csv", CSV_TEXT, "text/csv");
}}

function exportJson() {{
  download("jobs.json", JSON.stringify(JOBS, null, 2), "application/json");
}}

function esc(s) {{
  if (s === undefined || s === null) return "";
  return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}}

// Lineage highlight: hovering (or selecting) a job keeps its ancestors and
// descendants lit and dims the rest of the tree. Pure DOM, uses JOBS[*].parents.
let pinned = null;
function lineage(job) {{
  const kids = {{}};
  for (const j of Object.keys(JOBS)) for (const p of JOBS[j].parents) (kids[p] = kids[p] || []).push(j);
  const keep = new Set([job]);
  for (const [next, start] of [[j => JOBS[j] ? JOBS[j].parents : [], job], [j => kids[j] || [], job]]) {{
    const todo = [start];
    while (todo.length) for (const n of next(todo.pop())) if (!keep.has(n)) {{ keep.add(n); todo.push(n); }}
  }}
  return keep;
}}
function highlight(job) {{
  if (typeof PATH !== "undefined" && (PATH.A || PATH.B)) job = null;
  const keep = job ? lineage(job) : null;
  document.querySelectorAll("svg .job-card").forEach(el => el.classList.toggle("dim", !!keep && !keep.has(el.dataset.job)));
  document.querySelectorAll("svg .edge").forEach(el => el.classList.toggle("dim", !!keep && !(keep.has(el.dataset.from) && keep.has(el.dataset.to))));
}}

function openDrawer(id) {{
  document.querySelectorAll(".drawer").forEach(el => el.classList.toggle("open", el.id === id));
}}

function closeDrawers() {{
  pinned = null;
  highlight(null);
  try {{ history.replaceState(null, "", location.pathname + location.search); }} catch (e) {{}}
  document.querySelectorAll(".drawer").forEach(el => el.classList.remove("open"));
}}

const compareSelection = new Set();

function jobType(job) {{
  return job.split("/")[0];
}}

function formatDuration(seconds) {{
  if (!seconds && seconds !== 0) return null;
  const h = Math.floor(seconds / 3600);
  const m = Math.round((seconds % 3600) / 60);
  return (h ? h + "h " : "") + m + "m";
}}

// Same rules as relion_diff.diff_options/diff_many_options in Python (kept
// in sync by hand -- small enough that a shared build step isn't worth it).
function diffOptions(a, b) {{
  const keys = Array.from(new Set([...Object.keys(a), ...Object.keys(b)])).sort();
  const changed = {{}}, unchanged = {{}};
  for (const k of keys) {{
    const va = a[k], vb = b[k];
    if (va !== vb) changed[k] = [va, vb]; else unchanged[k] = va;
  }}
  return {{changed, unchanged}};
}}

function diffManyOptions(jobsOptions) {{
  const jobs = Object.keys(jobsOptions);
  const keys = Array.from(new Set(jobs.flatMap(j => Object.keys(jobsOptions[j])))).sort();
  const varying = {{}}, constant = {{}};
  for (const k of keys) {{
    const values = {{}};
    for (const j of jobs) values[j] = jobsOptions[j][k];
    const distinct = new Set(Object.values(values));
    if (distinct.size > 1) varying[k] = values; else constant[k] = values[jobs[0]];
  }}
  return {{varying, constant}};
}}

function updateCompareBar() {{
  document.getElementById("compareCount").textContent = compareSelection.size + " selected";
  document.getElementById("compareBtn").disabled = compareSelection.size < 2;
}}

function showCompare() {{
  // A real side-by-side table (one column per job) in the wide modal --
  // the narrow 320px side drawer never had room for N value columns,
  // which is what forced scrolling either direction.
  const jobs = Array.from(compareSelection);
  const jobsOptions = {{}};
  for (const j of jobs) jobsOptions[j] = JOBS[j].options;
  const {{varying}} = diffManyOptions(jobsOptions);
  let rows = "";
  for (const k of Object.keys(varying).sort()) {{
    rows += "<tr><td class='key diff-key'>" + esc(k) + "</td>" +
      jobs.map(j => "<td>" + esc(varying[k][j]) + "</td>").join("") + "</tr>";
  }}
  const header = "<tr><th>Parameter</th>" + jobs.map(j => "<th>" + esc(j) + "</th>").join("") + "</tr>";
  const withMap = jobs.filter(j => mainMap(j));
  let body = "<h2>Compare " + jobs.length + " jobs</h2>" +
    (INTERACTIVE && withMap.length >= 2 ? "<p><button onclick='openBrowserCompare(" + JSON.stringify(withMap.slice(0, 2)) + ")' title='main maps of the first two jobs with a map, side by side in the browser (difference available there)'>\u25b6 compare maps in 3D (browser)</button></p>" : "") +
    "<table class=diff><thead>" + header + "</thead><tbody>" +
    (rows || "<tr><td class=note colspan=" + (jobs.length + 1) + ">(all identical)</td></tr>") +
    "</tbody></table>";
  const clsJobs = jobs.filter(j => (JOBS[j].classes || []).length).sort();
  if (clsJobs.length > 1) {{
    body += "<h3 style='margin-top:20px'>Particle overlap between classifications</h3>";
    if (!INTERACTIVE) body += "<p class=note>Overlap is computed live &mdash; run <code>reliontree watch</code> to see it here, or <code>reliontree overlap</code> on the command line.</p>";
    for (let i = 0; i + 1 < clsJobs.length && INTERACTIVE; i++) body += "<div class=overlap data-a='" + esc(clsJobs[i]) + "' data-b='" + esc(clsJobs[i + 1]) + "'><p class=note>loading " + esc(clsJobs[i]) + " &rarr; " + esc(clsJobs[i + 1]) + "&hellip;</p></div>";
  }}
  document.getElementById("compareModalBody").innerHTML = body;
  document.getElementById("compareModal").classList.add("open");
  document.querySelectorAll("#compareModalBody .overlap").forEach(el => loadOverlap(el));
}}

// Heatmap: row = class of job A, column = class of job B, cell shade and %
// = share of that A class's particles that ended up in that B class.
function loadOverlap(el) {{
  const a = el.dataset.a, b = el.dataset.b;
  fetch("/overlap?a=" + encodeURIComponent(a) + "&b=" + encodeURIComponent(b)).then(r => r.json()).then(j => {{
    if (j.error) {{ el.innerHTML = "<p class=note>" + esc(a) + " &rarr; " + esc(b) + ": " + esc(j.error) + "</p>"; return; }}
    const cnt = (x, y) => j.counts[x + "," + y] || 0;
    let t = "<p style='margin:12px 0 4px'><b>" + esc(a) + "</b> (rows) &rarr; <b>" + esc(b) + "</b> (columns, best match first), % of each row's particles &mdash; <b>" +
      Math.round(j.score * 100) + "%</b> of particles on the diagonal</p><table class=diff style='width:auto'><tr><td></td>" +
      j.order_b.map(y => "<th>c" + y + "</th>").join("") + "</tr>";
    for (const x of j.classes_a) {{
      const tot = j.classes_b.reduce((sum, y) => sum + cnt(x, y), 0) || 1;
      t += "<tr><th>c" + x + "</th>" + j.order_b.map(y => {{
        const f = cnt(x, y) / tot;
        return "<td title='" + cnt(x, y).toLocaleString('en-US') + " particles' style='text-align:center;min-width:48px;padding:6px;background:color-mix(in srgb, var(--accent) " +
          Math.round(f * 100) + "%, transparent)'>" + (f * 100).toFixed(0) + "%</td>";
      }}).join("") + "</tr>";
    }}
    el.innerHTML = t + "</table>";
  }}).catch(() => {{ el.innerHTML = "<p class=note>overlap request failed</p>"; }});
}}

function closeCompareModal() {{
  document.getElementById("compareModal").classList.remove("open");
}}

function showWhy(job) {{
  const info = JOBS[job];
  const siblings = Object.keys(JOBS).filter(other =>
    other !== job && JOBS[other].parents.some(p => info.parents.includes(p)));
  const sameTypeParent = info.parents.find(p => jobType(p) === jobType(job));

  let body = "<h2>" + esc(job) + " vs. its parent job</h2>";
  body += "<p class=note>Where this job comes from, and (if its parent is the same job type) exactly which parameters you changed to get here.</p>";
  body += "<p class=note>Parent(s): " + (info.parents.map(esc).join(", ") || "(none)") + "</p>";
  body += "<p class=note>Sibling(s) &mdash; other jobs from the same parent: " + (siblings.map(esc).join(", ") || "(none)") + "</p>";
  if (sameTypeParent) {{
    const {{changed}} = diffOptions(JOBS[sameTypeParent].options, info.options);
    body += "<h3>Parameters changed from " + esc(sameTypeParent) + "</h3><table class=diff>";
    for (const k of Object.keys(changed).sort()) {{
      body += "<tr><td class='key diff-key'>" + esc(k) + "</td><td>" + esc(changed[k][0]) +
        " &rarr; " + esc(changed[k][1]) + "</td></tr>";
    }}
    body += (Object.keys(changed).length ? "" : "<tr><td class=note>(none -- identical options)</td></tr>") + "</table>";
  }} else if (info.parents.length) {{
    body += "<p class=note>(parent is a different job type -- options aren't comparable)</p>";
  }}
  const detail = document.getElementById("detail");
  detail.innerHTML = "<button class='close-btn' onclick='closeDrawers()'>&times;</button>" + body;
  openDrawer("detail");
}}

function toggleView() {{
  const showingTable = document.getElementById("tableView").style.display !== "none";
  document.getElementById("treeView").style.display = showingTable ? "" : "none";
  document.getElementById("tableView").style.display = showingTable ? "none" : "";
  document.getElementById("viewToggle").textContent = showingTable ? "Table view" : "Tree view";
  if (!showingTable) renderTableView(); else if (typeof applyView === "function") applyView();
  // Auto-refresh does a real location.reload() (see below), which always
  // comes back on tree view -- same "my choice keeps resetting" bug as
  // the sidebar filters, fixed the same way: persist across the reload.
  try {{ sessionStorage.setItem("reliontree.view", showingTable ? "tree" : "table"); }} catch (e) {{}}
}}

const SETTLED = {settled}, TINY = {tiny};
// Share of particles that switched class in the last iteration (it0 is the
// untrained start and meaningless); null for non-classification jobs.
function switchRate(job) {{
  const h = (JOBS[job].classes || []).filter(x => x.changes_classes !== null && x.iter > 0);
  return h.length > 1 ? h[h.length - 1].changes_classes : null;
}}
function switchHtml(job) {{
  const r = switchRate(job);
  if (r === null) return "";
  return "<span style='color:" + (r <= SETTLED ? "#2e7d32" : "#e65100") + "'>" + (r * 100).toFixed(1) + "%</span>";
}}

function renderTableView() {{
  const body = document.querySelector("#jobTable tbody");
  body.innerHTML = "";
  for (const job of Object.keys(JOBS)) {{
    const info = JOBS[job];
    const tr = document.createElement("tr");
    tr.onclick = () => {{ toggleView(); selectJob(job); }};
    tr.innerHTML = "<td>" + esc(job) + (info.alias ? " <span class=note>" + esc(info.alias) + "</span>" : "") + "</td><td>" + esc(jobType(job)) + "</td>" +
      "<td><span class='badge badge-" +
      ({{succeeded: "good", failed: "bad", running: "warn", aborted: "warn"}}[info.state] || "neutral") +
      "'>" + esc(info.state) + "</span></td>" +
      "<td>" + esc(info.parents.join(", ")) + "</td>" +
      "<td>" + (info.resolution_angstrom ? info.resolution_angstrom.toFixed(1) + " Å" : "") + "</td>" +
      "<td>" + (info.n_particles ? info.n_particles.toLocaleString('en-US') : "") + "</td>" +
      "<td>" + switchHtml(job) + "</td>";
    body.appendChild(tr);
  }}
}}

// Jobs whose folder is gone (trimmed or deposited projects) are hidden in the list until asked for.
let showMissing = false;
try {{ showMissing = sessionStorage.getItem("reliontree.showMissing") === "1"; }} catch (e) {{}}
function toggleMissing() {{
  showMissing = !showMissing;
  try {{ sessionStorage.setItem("reliontree.showMissing", showMissing ? "1" : "0"); }} catch (e) {{}}
  renderJobList(document.getElementById("jobFilter").value);
}}

function renderJobList(filter) {{
  const list = document.getElementById("jobList");
  const typeFilter = document.getElementById("typeFilter").value;
  const stateFilter = document.getElementById("stateFilter").value;
  const convFilter = document.getElementById("convFilter").value;
  list.innerHTML = "";
  const nMissing = Object.keys(JOBS).filter(j => JOBS[j].state === "missing").length;
  const missingVisible = showMissing || stateFilter === "missing";
  if (nMissing && stateFilter !== "missing") {{
    const row = document.createElement("div");
    row.className = "missing-toggle";
    row.textContent = (showMissing ? "\u25be hide " : "\u25b8 show ") + nMissing + " missing jobs (folder not on disk)";
    row.onclick = toggleMissing;
    list.appendChild(row);
  }}
  for (const job of Object.keys(JOBS)) {{
    if (JOBS[job].state === "missing" && !missingVisible) continue;
    if (filter && (job + " " + JOBS[job].alias + " " + JOBS[job].notes + " " + JOBS[job].state + " " + JOBS[job].annotations.map(a => a.label).join(" ")).toLowerCase().indexOf(filter.toLowerCase()) === -1) continue;
    if (typeFilter && jobType(job) !== typeFilter) continue;
    if (stateFilter && JOBS[job].state !== stateFilter) continue;
    if (convFilter) {{
      const r = switchRate(job);
      if (r === null || (convFilter === "open") !== (r > SETTLED)) continue;
    }}
    const div = document.createElement("div");
    div.className = "job-item";
    div.dataset.job = job;
    const jobColor = TYPE_COLORS[job] || "#616161";
    div.style.borderLeftColor = jobColor;
    if (JOBS[job].side) div.classList.add("side");

    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.title = "Select for Compare";
    checkbox.checked = compareSelection.has(job);
    checkbox.onclick = (e) => {{
      e.stopPropagation();
      if (checkbox.checked) compareSelection.add(job); else compareSelection.delete(job);
      updateCompareBar();
    }};
    div.appendChild(checkbox);

    const info = JOBS[job];
    const label = document.createElement("span");
    label.className = "job-label";
    label.textContent = JOBS[job].alias || job;
    label.title = job + (JOBS[job].notes ? "\\n" + JOBS[job].notes : "");
    div.appendChild(label);
    if (JOBS[job].annotations.length) {{
      const worst = JOBS[job].annotations[0], flag = document.createElement("span");
      flag.className = "flag lvl-" + worst.level;
      flag.textContent = "\u2691";
      flag.title = JOBS[job].annotations.map(a => a.source + ": " + a.label).join("\\n");
      div.appendChild(flag);
    }}
    if (JOBS[job].alias) {{
      const jid = document.createElement("span");
      jid.className = "jid";
      jid.textContent = job.split("/")[1];
      div.appendChild(jid);
    }}
    if (JOBS[job].latest || JOBS[job].best) {{
      const star = document.createElement("span");
      star.className = "star";
      star.textContent = "\u2605";
      star.title = [JOBS[job].latest ? "latest result" : "", JOBS[job].best ? "best resolution" : ""].filter(Boolean).join(" + ");
      div.appendChild(star);
    }}
    div.onclick = () => selectJob(job);
    if (document.getElementById("card-" + job)) {{
      for (const slot of ["A", "B"]) {{
        const pb = document.createElement("button");
        pb.type = "button"; pb.className = "pick pick-" + slot.toLowerCase(); pb.textContent = slot;
        pb.title = "show the path to this job as path " + slot + (slot === "B" ? " (compare)" : "");
        pb.onclick = (e) => {{ e.stopPropagation(); setPath(slot, job); }};
        div.appendChild(pb);
      }}
    }}
    if (INTERACTIVE) {{
      const btn = document.createElement("button");
      btn.className = "tree-btn";
      btn.type = "button";
      btn.title = "Build tree from this job";
      btn.textContent = "tree";
      btn.onclick = (e) => {{
        e.stopPropagation();
        location.href = "/?job=" + encodeURIComponent(job);
      }};
      div.appendChild(btn);
    }}

    const meta = document.createElement("span");
    meta.className = "job-meta";
    const stateBadge = document.createElement("span");
    const stateLevel = {{succeeded: "good", failed: "bad", running: "warn", aborted: "warn"}}[info.state] || "neutral";
    stateBadge.className = "badge badge-" + stateLevel + (info.state === "running" ? " badge-running" : "");
    stateBadge.textContent = info.state;
    meta.appendChild(stateBadge);
    let extra = "";
    const cls = (info.classes || []).filter(x => x.iter > 0);
    if (cls.length) extra += "it " + cls[cls.length - 1].iter + "  ";
    if (info.resolution_angstrom) extra += info.resolution_angstrom.toFixed(1) + " Å";
    if (info.n_particles) extra += (extra.trim() ? "  " : "") + info.n_particles.toLocaleString('en-US');
    if (extra) meta.appendChild(document.createTextNode(extra));
    const sw = document.createElement("span");
    sw.innerHTML = switchHtml(job) ? "&#8635; " + switchHtml(job) : "";
    sw.title = "particles switching class in the last iteration";
    meta.appendChild(sw);
    div.appendChild(meta);

    list.appendChild(div);
  }}
  try {{ markSidebar(); }} catch (e) {{}}  // path view not initialised yet on the first call
}}


// Phone QR (--lan-test, on the computer itself only): a card at the top right, switched on or off like LaBook's phone scanning.
// Every open fetches a fresh single-use login code, so a code is never kept lying around in the page.
function toggleQr(force) {{
  const dock = document.getElementById("qrDock");
  if (!dock) return;
  let on = force;
  if (on === undefined) {{ try {{ on = localStorage.getItem("rt_qr") === "0"; }} catch (e) {{ on = true; }} }}
  try {{ localStorage.setItem("rt_qr", on ? "1" : "0"); }} catch (e) {{}}
  if (!on) {{
    dock.innerHTML = "<button onclick='toggleQr(true)' title='show the QR code to open this page on your phone'>&#128241; Phone</button>";
    return;
  }}
  dock.innerHTML = "<div class=qrcard>...</div>";
  fetch("/phone?frag=1").then(r => r.text()).then(h => {{
    dock.innerHTML = "<div class=qrcard><button class=qrx onclick='toggleQr(false)' title='turn the phone QR off'>&times;</button>" + h + "</div>";
  }}).catch(() => {{ dock.textContent = "could not load the QR code"; }});
}}
if (document.getElementById("qrDock")) {{ let on = true; try {{ on = localStorage.getItem("rt_qr") !== "0"; }} catch (e) {{}} toggleQr(on); }}

// Collapsed by default. One card per class (map thumbnail, share bar) and
// a convergence chart: % of particles that switched class each iteration,
// dashed line = the 5% "settled" level the copilot uses.
const CLASS_COLORS = ["#4e79a7", "#f28e2b", "#59a14f", "#e15759", "#76b7b2", "#edc948", "#b07aa1", "#9c755f"];
const classThumbCache = {{}};
function chosenBy(job, i) {{ const c = job && JOBS[job].chosen[i + 1]; return c ? c.join(", ") : ""; }}
// Mini projections (top row) and central sections (bottom row) of every class map, next to its 2D thumbnail. From the 8-bit cube of /volume.
function drawClassMaps(el, buf) {{
  const px = +el.dataset.size || 80, names = ["XY", "XZ", "YZ"];
  if (el.dataset.size) el.style.gridTemplateColumns = "repeat(6,minmax(0," + px + "px))";
  const dv = new DataView(buf), nx = dv.getUint16(0, true), ny = dv.getUint16(2, true), nz = dv.getUint16(4, true), d = new Uint8Array(buf, 20, nx * ny * nz);
  const at = (x, y, z) => d[x + nx * (y + ny * z)];
  const axes = [[nx, ny, nz, (u, v, a) => at(u, v, a)], [nx, nz, ny, (u, v, a) => at(u, a, v)], [ny, nz, nx, (u, v, a) => at(a, u, v)]];
  el.innerHTML = "";
  for (const proj of [true, false]) for (const [ai, [w, h, n, get]] of axes.entries()) {{
    const f = new Float32Array(w * h); let lo = 1e9, hi = -1e9;
    for (let v = 0; v < h; v++) for (let u = 0; u < w; u++) {{
      let t = 0; if (proj) {{ for (let a = 0; a < n; a++) t += get(u, v, a); t /= n; }} else t = get(u, v, n >> 1);
      f[v * w + u] = t; if (t < lo) lo = t; if (t > hi) hi = t;
    }}
    const c = document.createElement("canvas"); c.width = w; c.height = h; c.style.cssText = "display:block;width:100%;height:auto;border-radius:3px;background:#000";
    const g = c.getContext("2d"), im = g.createImageData(w, h), k = 255 / Math.max(hi - lo, 1e-6);
    for (let i = 0; i < f.length; i++) {{ const v = (f[i] - lo) * k; im.data[4 * i] = im.data[4 * i + 1] = im.data[4 * i + 2] = v; im.data[4 * i + 3] = 255; }}
    g.putImageData(im, 0, 0);
    const cell = document.createElement("div"); cell.style.position = "relative"; cell.appendChild(c);
    const tg = document.createElement("span"); tg.textContent = (proj ? "proj " : "sec ") + names[ai];
    tg.style.cssText = "position:absolute;left:2px;top:1px;font:9px system-ui;color:#fff;text-shadow:0 0 2px #000,0 0 2px #000;pointer-events:none";
    cell.appendChild(tg); el.appendChild(cell);
  }}
}}
function fillClassMaps() {{
  document.querySelectorAll(".cmaps:not([data-done])").forEach(el => {{
    el.dataset.done = "1"; el.title = (el.title || "") + " (click: sections with sliders in the 3D view)";
    el.onclick = () => {{ show3d(view3dUrl([{{job: el.dataset.job, f: el.dataset.f}}], {{vm: "sec"}})); const h = document.getElementById("v3host"); if (h) h.scrollIntoView({{block: "nearest", behavior: "smooth"}}); }};
    fetch("/volume?t=" + encodeURIComponent(TOKEN) + "&job=" + encodeURIComponent(el.dataset.job) + "&f=" + encodeURIComponent(el.dataset.f) + "&detail=96")
      .then(r => r.ok ? r.arrayBuffer() : Promise.reject()).then(b => drawClassMaps(el, b)).catch(() => {{ el.style.display = "none"; }});
  }});
}}
if (INTERACTIVE) new MutationObserver(fillClassMaps).observe(document.body, {{childList: true, subtree: true}});
const clsView = {{sort: false, hide: false}};
function clsOrder(shares) {{
  let ix = shares.map((_, i) => i);
  if (clsView.hide) ix = ix.filter(i => shares[i] >= TINY);
  if (clsView.sort) ix.sort((a, b) => shares[b] - shares[a]);
  return ix;
}}
function classCards(hist, idx, thumbs, flags, job) {{
  const e = hist[idx];
  return clsOrder(e.shares).map(i => {{
    const s = e.shares[i];
    const kept = flags ? flags[i] : null;
    const tiny = kept === false || (kept === null && s < TINY);
    return "<div style='display:flex;flex-wrap:wrap;align-items:center;gap:6px 8px;width:100%;max-width:1500px;margin:4px 0" + (tiny ? ";opacity:.45" : "") +
      (kept ? ";border-left:4px solid #2e7d32;padding-left:6px" : "") + "'>" +
      (thumbs && thumbs[i] ? "<img src='" + thumbs[i] + "' width=110 height=110 style='flex:none;order:-2;border-radius:4px;cursor:zoom-in' title='enlarge' onclick='bigClass(" + i + ")'>" : "") +
      "<div style='flex:1 1 100%;order:5'><div style='font-size:12px'>class " + (i + 1) + " &middot; " + (s * 100).toFixed(1) + "%" +
      (chosenBy(job, i) ? " &middot; <b style='color:#2e7d32'>&#10003; kept by " + esc(chosenBy(job, i)) + "</b>" : "") +
      (kept === true ? " &middot; <b style='color:#2e7d32'>&#10003; selected</b>" : kept === false ? " &middot; discarded" :
        tiny ? " &middot; nearly empty" : "") + "</div>" +
      "<div style='background:var(--border);height:8px;border-radius:4px'><div style='height:8px;border-radius:4px;background:" +
      CLASS_COLORS[i % CLASS_COLORS.length] + ";width:" + Math.max(1, Math.round(s * 100)) + "%'></div></div></div>" +
      (INTERACTIVE && job ? "<span class=cmaps data-job='" + esc(job) + "' data-f='run_it" + String(e.iter).padStart(3, "0") + "_class" + String(i + 1).padStart(3, "0") + ".mrc' title='top row: mean projections, bottom row: central sections; XY looks along z, XZ along y, YZ along x' style='order:-1;flex:1 1 0;min-width:0;max-width:1400px;display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:2px;cursor:zoom-in'></span>" : "") +
      (INTERACTIVE && job ? "<button style='flex:none' title='open this class map in ChimeraX' onclick='open3d(&quot;" + esc(job) + "&quot;,[&quot;run_it" + String(e.iter).padStart(3, "0") + "_class" + String(i + 1).padStart(3, "0") + ".mrc&quot;],false,this)'>3D</button>" : "") +
      "</div>";
  }}).join("");
}}
// Hand one class map to ChimeraX via the local server (no port is opened in ChimeraX).
function open3dRequest(job, files, tile) {{
  return fetch("/open-3d?t=" + encodeURIComponent(TOKEN) + "&job=" + encodeURIComponent(job) +
    files.map(f => "&f=" + encodeURIComponent(f)).join("") + (tile ? "&tile=1" : "")).then(r => r.json());
}}
function open3d(job, files, tile, btn) {{
  const label = btn.textContent;
  btn.disabled = true;
  open3dRequest(job, files, tile)
    .then(j => {{ btn.title = j.ok || j.error; btn.textContent = j.ok ? "\u2713 " + label : "! " + label; }})
    .catch(() => {{ btn.textContent = "! " + label; }})
    .finally(() => {{ setTimeout(() => {{ btn.disabled = false; btn.textContent = label; }}, 2500); }});
}}
// Browser 3D viewer helpers. refs = [(job, file)]; the first ref's job is the default job of the URL, others are written "job:file".
function view3dUrl(refs, opts) {{
  opts = opts || {{}};
  const enc = encodeURIComponent, main = refs[0].job, q = r => r.job === main ? r.f : r.job + ":" + r.f;
  return "/view3d?t=" + enc(TOKEN) + "&job=" + enc(main) + refs.map(r => "&f=" + enc(q(r))).join("") +
    (opts.mask ? "&mask=" + enc(opts.mask) : "") + (opts.color ? "&color=" + enc(opts.color) : "") + (opts.mode ? "&mode=" + enc(opts.mode) : "") + (opts.vm ? "&vm=" + enc(opts.vm) : "");
}}
// the job's main result map: post-processed / final map / first class
function mainMap(job) {{
  const m = ((JOBS[job] && JOBS[job].maps) || []).find(x => x.rank <= 2);
  return m ? {{job: m.job || job, f: m.files[0]}} : null;
}}
function openBrowserCompare(jobs) {{
  const refs = jobs.map(mainMap).filter(Boolean).slice(0, 2);
  if (refs.length < 2) {{ alert("Both jobs need a map to compare."); return; }}
  show3d(view3dUrl(refs));
}}
// In-page 3D view: embedded in the job panel (#v3host), else a floating dock (compare view). No new tab.
// "Open in ChimeraX" opens the maps shown.
let V3OPTS = "", V3JOB = "";      // the job's 3D option buttons, shown above the embedded viewer
function show3d(url) {{
  let d = document.getElementById("v3host");
  const embedded = !!d;
  if (!d) {{
    d = document.getElementById("v3dock");
    if (!d) {{
      d = document.createElement("div"); d.id = "v3dock";
      d.style.cssText = "position:fixed;right:12px;bottom:12px;width:min(520px,94vw);height:440px;z-index:50;background:var(--surface);border:1px solid var(--border);border-radius:8px;box-shadow:0 4px 18px rgba(0,0,0,.25)";
      document.body.appendChild(d);
    }}
  }}
  if (!d.firstChild) {{
    d.style.display = "flex"; d.style.flexDirection = "column";
    d.innerHTML = "<div style='display:flex;gap:6px;align-items:center;padding:4px 0'><b style='flex:1'>3D view</b>" +
      (embedded ? "<button title='show all maps of this job again, in 3D' onclick='autoShow3d(V3JOB)'>&#9654; show all (3D)</button>" : "") +
      "<button id=v3chi title='open the maps shown here in ChimeraX'>Open in ChimeraX</button>" +
      (embedded ? "" : "<button onclick='document.getElementById(&quot;v3dock&quot;).remove()'>&times;</button>") + "</div>" +
      (embedded ? V3OPTS : "") +
      "<iframe id=v3frame style='border:0;width:100%;height:" + (embedded ? "max(560px,calc(100vh - 150px))" : "100%") + ";flex:" + (embedded ? "none" : "1") + ";background:#14171c;border-radius:6px'></iframe>";
  }}
  const u = new URL(url, location.href), job = u.searchParams.get("job");
  const files = u.searchParams.getAll("f").filter(f => f.indexOf(":") < 0);
  document.getElementById("v3chi").onclick = function() {{ open3d(job, files, files.length > 1, this); }};
  document.getElementById("v3frame").src = url;
}}
// opening a job with a map shows its main map right away; all classes side by side when the job has several
function autoShow3d(job) {{
  V3JOB = job;
  const m = ((JOBS[job] && JOBS[job].maps) || []).find(x => x.rank <= 2);
  if (m && INTERACTIVE) show3d(view3dUrl(m.files.slice(0, 12).map(f => ({{job: m.job || job, f: f}}))));
}}
// "Open in ChimeraX" section of a job's detail drawer: every map the job holds (see relion_maps.py) + angular distributions.
function maps3dBlock(job, info) {{
  if (!INTERACTIVE) return "";
  const btn = (label, files, tile, owner) => "<button style='margin:2px 4px 2px 0' onclick='open3d(&quot;" + esc(owner || job) + "&quot;," +
    esc(JSON.stringify(files)).replace(/"/g, "&quot;") + "," + tile + ",this)'>" + esc(label) + "</button>";
  const web = (label, files, owner) => "<button title='open in this browser (no ChimeraX needed)' style='margin:2px 4px 2px 0' onclick='show3d(&quot;" +
    esc("/view3d?t=" + encodeURIComponent(TOKEN) + "&job=" + encodeURIComponent(owner || job) + files.map(f => "&f=" + encodeURIComponent(f)).join("")) + "&quot;)'>" + esc(label) + "</button>";
  const all = (info.maps || []).flatMap(m => m.files), maskRef = (info.maps || []).find(m => m.rank === 4);
  let b = (info.maps || []).map(m => btn(m.label, m.files, m.tile, m.job) + web("\u25b6 browser", m.files, m.job)).join("<br>");
  if (all.includes("relion_locres.mrc") && all.includes("relion_locres_filtered.mrc"))     // local resolution as colour on the filtered map
    b += "<br><button title='open in this browser: filtered map coloured by local resolution' style='margin:2px 4px 2px 0' onclick='show3d(&quot;" +
      esc(view3dUrl([{{job: job, f: "relion_locres_filtered.mrc"}}], {{color: job + ":relion_locres.mrc"}})) + "&quot;)'>\u25b6 browser, coloured by local resolution</button>";
  if (maskRef && (info.maps || []).some(m => m.rank <= 2)) {{      // main map with the job's mask as a see-through shell
    const mm = mainMap(job);
    if (mm) b += "<br><button title='open in this browser: main map with the mask as a see-through shell' style='margin:2px 4px 2px 0' onclick='show3d(&quot;" +
      esc(view3dUrl([mm], {{mask: (maskRef.job || job) + ":" + maskRef.files[0]}})) + "&quot;)'>\u25b6 browser, with mask</button>";
  }}
  b += (info.bild || []).slice(0, 8).map(f => btn("angdist " + f.replace(/^run(_it\\d+)?(_half\\d)?_/, "").replace("_angdist.bild", ""), [f], "false")).join("");
  const shots = (info.renders || []).slice(0, 12).map(n => "<a href='/render?t=" + encodeURIComponent(TOKEN) + "&f=" + encodeURIComponent(n) + "' target=_blank><img loading=lazy title='" + esc(n) +
    "' style='width:96px;height:96px;object-fit:contain;background:#14171c;border-radius:4px;margin:2px' src='/render?t=" + encodeURIComponent(TOKEN) + "&f=" + encodeURIComponent(n) + "'></a>").join("");
  if (shots) b += "<details class=sec open><summary>Renders</summary><p class=note>from <code>reliontree render</code></p>" + shots + "</details>";
  return b ? "<details class=sec open><summary>3D view: in this browser or in ChimeraX</summary><p class=note>▶ browser needs no ChimeraX; ChimeraX buttons use one window for all clicks; set how it starts under &#9881; Settings</p>" + b + "</details>" : "";
}}
// A small "3D" chip (and "Mask" when the job holds or uses one) on the top-right edge of every card that has a map.
function addCardChips() {{
  if (!INTERACTIVE) return;
  const NS = "http://www.w3.org/2000/svg";
  document.querySelectorAll("svg .job-card").forEach(el => {{
    const job = el.dataset.job, specs = (JOBS[job] && JOBS[job].cardmaps) || [];
    if (!specs.length) return;
    const x = +el.dataset.x, y = +el.dataset.y, w = +el.dataset.w, h = +el.dataset.h;
    const labels = specs.map((m, i) => i === 0 ? "3D" : "Mask");
    const widths = labels.map(t => t.length * 6.5 + 14);
    let cx = x + w - 6 - widths.reduce((a, b) => a + b + 4, -4);
    specs.forEach((m, i) => {{
      const g = document.createElementNS(NS, "g");
      g.setAttribute("class", "chip3d");
      g.style.cursor = "pointer";
      g.innerHTML = "<title>open " + esc(m.label) + (m.files.length > 1 ? " (" + m.files.length + " maps)" : "") + " in ChimeraX (Shift-click: in this browser)</title>" +
        "<rect x='" + cx + "' y='" + (y - 7) + "' width='" + widths[i] + "' height='15' rx='7.5' stroke='#fff' stroke-width='1.5' fill='" + (i === 0 ? "#1565c0" : "#6a1b9a") + "'/>" +
        "<text x='" + (cx + widths[i] / 2) + "' y='" + (y + 3.5) + "' fill='#fff' font-size='10' font-weight='bold' text-anchor='middle'>" + labels[i] + "</text>";
      ["click", "mousedown", "mouseup"].forEach(ev => g.addEventListener(ev, e => e.stopPropagation()));
      g.addEventListener("click", ev => {{
        if (ev.shiftKey) {{      // Shift-click: the browser viewer (no ChimeraX needed); the main chip adds the job's mask when it has one
          const mk = i === 0 && specs[1] ? (specs[1].job || job) + ":" + specs[1].files[0] : null;
          show3d(view3dUrl(m.files.map(f => ({{job: m.job || job, f: f}})), {{mask: mk}}));
          return;
        }}
        const t = g.querySelector("text");
        t.textContent = "\u2026";
        open3dRequest(m.job || job, m.files, m.tile).then(j => {{ g.querySelector("title").textContent = j.ok || j.error; t.textContent = j.ok ? "\u2713" : "!"; }})
          .catch(() => {{ t.textContent = "!"; }}).finally(() => setTimeout(() => {{ t.textContent = labels[i]; }}, 2500));
      }});
      el.appendChild(g);
      cx += widths[i] + 4;
    }});
  }});
}}
// Settings drawer: how to start ChimeraX when none with a reliontree listener is running (path, shell snippet such as module load).
function settingsPost(body) {{
  body.t = TOKEN;
  return fetch("/settings", {{method: "POST", headers: {{"Content-Type": "application/json"}}, body: JSON.stringify(body)}}).then(r => r.json());
}}
function fillSettings(j) {{
  if (j.error) {{ document.getElementById("setOut").textContent = j.error; return; }}
  document.getElementById("setCmd").value = j.settings.chimerax_cmd;
  document.getElementById("setPre").value = j.settings.prelaunch;
  document.getElementById("setTpl").value = j.settings.figure_template || "";
  document.getElementById("setCmd").placeholder = j.auto ? "empty = " + j.auto : "empty = auto-detect (none found on this machine)";
  document.getElementById("setListener").textContent = j.listener ? "A ChimeraX with a listener is connected: clicks go to it."
    : (j.starting ? "ChimeraX was just started and is coming up." : "No ChimeraX with a listener is running: the next click starts one (with reliontree\\'s own listener).");
}}
function openSettings() {{ openDrawer("settings"); document.getElementById("setOut").textContent = ""; fetch("/settings?t=" + encodeURIComponent(TOKEN)).then(r => r.json()).then(fillSettings); }}
function saveSettings() {{
  settingsPost({{chimerax_cmd: document.getElementById("setCmd").value, prelaunch: document.getElementById("setPre").value, figure_template: document.getElementById("setTpl").value}})
    .then(j => {{ fillSettings(j); if (!j.error) document.getElementById("setOut").textContent = "Saved."; }});
}}
function checkSettings() {{
  const out = document.getElementById("setOut");
  out.textContent = "Checking (runs 'Run first' and ChimeraX --version, up to 60 s)\u2026";
  settingsPost({{chimerax_cmd: document.getElementById("setCmd").value, prelaunch: document.getElementById("setPre").value, figure_template: document.getElementById("setTpl").value}})
    .then(j => {{ if (j.error) {{ out.textContent = j.error; return null; }} return fetch("/settings-check?t=" + encodeURIComponent(TOKEN)).then(r => r.json()); }})
    .then(j => {{ if (j) out.textContent = (j.ok ? "OK\\n" : "FAILED\\n") + j.text; }}).catch(e => {{ out.textContent = String(e); }});
}}

// Slider over iterations (watch mode: thumbnails are fetched per iteration
// on demand; a static export only has the final iteration's thumbnails).
let classCtx = null;
function setClassIter(idx) {{
  const c = classCtx, e = c.hist[idx];
  c.idx = idx;
  document.getElementById("classIterLabel").textContent = "iteration " + e.iter;
  const paint = th => {{ if (c.idx === idx) document.getElementById("classCards").innerHTML = classCards(c.hist, idx, th, null, c.job); }};
  if (!INTERACTIVE) {{ paint(idx === c.hist.length - 1 ? c.thumbs : null); return; }}
  const key = c.job + "@" + e.iter;
  if (classThumbCache[key]) {{ paint(classThumbCache[key]); return; }}
  paint(null);
  fetch("/class-thumbs?job=" + encodeURIComponent(c.job) + "&it=" + e.iter + "&size=128")
    .then(r => r.json()).then(j => {{ classThumbCache[key] = j.thumbs || []; paint(classThumbCache[key]); }}).catch(() => {{}});
}}

function bigClass(i) {{
  const c = classCtx, e = c.hist[c.idx];
  const key = c.job + "@" + e.iter;
  const show = uri => {{
    document.getElementById("compareModalBody").innerHTML = "<h2>" + esc(c.job) + " &middot; class " + (i + 1) + " &middot; iteration " +
      e.iter + "</h2><img src='" + uri + "' style='width:min(100%,520px);image-rendering:auto;border-radius:6px'>";
    document.getElementById("compareModal").classList.add("open");
  }};
  if (!INTERACTIVE) {{ const t = c.thumbs && c.thumbs[i]; if (t) show(t); return; }}
  fetch("/class-thumbs?job=" + encodeURIComponent(c.job) + "&it=" + e.iter + "&size=360")
    .then(r => r.json()).then(j => {{ if (j.thumbs && j.thumbs[i]) show(j.thumbs[i]); }}).catch(() => {{}});
}}

// "Select classes" job: the parent classification's classes at its final
// iteration, kept ones marked (RELION only stores positional keep flags).
function selectionBlock(info) {{
  const sel = info.selection;
  if (!sel) return "";
  const hist = JOBS[sel.parent].classes, idx = hist.length - 1;
  const kept = sel.flags.map((f, i) => f ? i + 1 : null).filter(x => x);
  return "<details class=sec open><summary>Selected classes &middot; " + kept.length + " of " + sel.flags.length + " kept</summary>" +
    "<p class=note>From " + esc(sel.parent) + " (iteration " + hist[idx].iter + "): class " + kept.join(", ") + "</p>" +
    "<div id=selCards>" + classCards(hist, idx, info.class_thumbs, sel.flags) + "</div></details>";
}}
function paintSelection(info) {{
  const sel = info.selection, hist = JOBS[sel.parent].classes, e = hist[hist.length - 1];
  fetch("/class-thumbs?job=" + encodeURIComponent(sel.parent) + "&it=" + e.iter + "&size=128").then(r => r.json()).then(j => {{
    const el = document.getElementById("selCards");
    if (el) el.innerHTML = classCards(hist, hist.length - 1, j.thumbs || [], sel.flags);
  }}).catch(() => {{}});
}}

// Collapsed-or-open section: class cards for the chosen iteration (slider),
// a convergence chart, and every class's share over the iterations overlaid.
function classesBlock(job, hist, thumbs) {{
  if (!hist || !hist.length) return "";
  const last = hist[hist.length - 1];
  classCtx = {{job: job, hist: hist, thumbs: thumbs, idx: hist.length - 1}};
  const slider = hist.length > 1 ?
    "<div style='display:flex;align-items:center;gap:8px;margin:4px 0 8px'><input type=range min=0 max=" + (hist.length - 1) +
    " value=" + (hist.length - 1) + " style='flex:1' oninput='setClassIter(+this.value)'><span id=classIterLabel class=note>iteration " + last.iter + "</span></div>" : "<span id=classIterLabel hidden></span>";
  const bar = "<div style='margin:2px 0 4px;font-size:12px'><label><input type=checkbox onchange='clsView.sort=this.checked;setClassIter(classCtx.idx)'" + (clsView.sort ? " checked" : "") + "> sort by share</label> &nbsp; " +
    "<label><input type=checkbox onchange='clsView.hide=this.checked;setClassIter(classCtx.idx)'" + (clsView.hide ? " checked" : "") + "> hide nearly empty</label></div>";
  const cards = "<div id=classCards style='display:flex;flex-wrap:wrap;gap:6px 14px'>" + classCards(hist, hist.length - 1, thumbs, null, job) + "</div>";
  // it0 is the untrained start (switch rate is meaningless there) -- skip it.
  const ch = hist.filter(h => h.changes_classes !== null && h.iter > 0);
  const W = 480, H = 150, L = 40, B = 18, T = 8, R = 8, axis = "var(--text-muted)";
  function chart(title, series, ymax, yfmt, mark) {{
    const its = hist.filter(h => h.iter > 0), n = its.length;
    const X = k => L + k * (W - L - R) / Math.max(n - 1, 1), Y = v => T + (1 - v / ymax) * (H - T - B);
    let g = "<p class=note style='margin:10px 0 2px'>" + title + "</p><svg width=" + W + " height=" + H + " style='font-size:10px'>" +
      "<line x1=" + L + " y1=" + (H - B) + " x2=" + (W - R) + " y2=" + (H - B) + " stroke='" + axis + "'/>" +
      "<line x1=" + L + " y1=" + T + " x2=" + L + " y2=" + (H - B) + " stroke='" + axis + "'/>" +
      "<text x=" + (L - 4) + " y=" + (H - B) + " text-anchor=end fill='" + axis + "'>0</text>" +
      "<text x=" + (L - 4) + " y=" + (T + 8) + " text-anchor=end fill='" + axis + "'>" + yfmt(ymax) + "</text>" +
      "<text x=" + L + " y=" + (H - 4) + " fill='" + axis + "'>it" + its[0].iter + "</text>" +
      "<text x=" + (W - R) + " y=" + (H - 4) + " text-anchor=end fill='" + axis + "'>it" + its[n - 1].iter + "</text>";
    if (mark !== null) g += "<line x1=" + L + " y1=" + Y(mark).toFixed(1) + " x2=" + (W - R) + " y2=" + Y(mark).toFixed(1) +
      " stroke='" + axis + "' stroke-dasharray='3 3'/><text x=" + (W - R) + " y=" + (Y(mark) - 2).toFixed(1) +
      " text-anchor=end fill='" + axis + "'>" + yfmt(mark) + "</text>";
    for (const [color, vals] of series) {{
      g += "<polyline fill=none stroke='" + color + "' stroke-width=2 points='" +
        vals.map((v, k) => X(k).toFixed(1) + "," + Y(v).toFixed(1)).join(" ") + "'/>";
    }}
    return g + "</svg>";
  }}
  let conv = "";
  if (ch.length > 1) {{
    const ymax = Math.max(SETTLED * 1.2, ...ch.map(x => x.changes_classes)) * 1.1;
    const adv = JOBS[job].convergence;
    if (adv && !adv.converged) conv += "<p style='margin:10px 0 0;color:#e65100;font-size:12px'><b>" + esc(adv.message) + "</b></p>";
    conv += chart("Convergence: " + (ch[ch.length - 1].changes_classes * 100).toFixed(1) +
      "% of particles switched class in iteration " + ch[ch.length - 1].iter + " (dashed = " + (SETTLED * 100) + "%, settled)",
      [["var(--accent)", ch.map(x => x.changes_classes)]], ymax, v => (v * 100).toFixed(0) + "%", SETTLED);
    // every class's share over the iterations, overlaid in one chart
    const its = hist.filter(h => h.iter > 0);
    conv += chart("Class share per iteration (all classes overlaid)",
      last.shares.map((_, i) => [CLASS_COLORS[i % CLASS_COLORS.length], its.map(h => h.shares[i] || 0)]),
      Math.max(0.1, ...its.flatMap(h => h.shares)) * 1.1, v => (v * 100).toFixed(0) + "%", null);
  }}
  return "<details class=sec open><summary>Classes</summary>" + slider + bar + cards + conv + "</details>";
}}

function selectJob(job) {{
  pinned = job;
  highlight(job);
  try {{ history.replaceState(null, "", "#" + encodeURIComponent(job)); }} catch (e) {{}}
  document.querySelectorAll(".job-item").forEach(el => {{
    el.classList.toggle("selected", el.dataset.job === job);
  }});

  const info = JOBS[job];
  const detail = document.getElementById("detail");
  const chips = [];
  if (info.latest) chips.push("<span class=chip>&#9733; latest result</span>");
  if (info.best) chips.push("<span class=chip>&#9733; best resolution</span>");
  chips.push("<span class=chip>" + esc(info.state) + "</span>");
  if (info.resolution_angstrom) chips.push("<span class=chip>" + info.resolution_angstrom.toFixed(1) + " &Aring;" + (info.fsc_resolution ? " (RELION shell)" : "") + "</span>");
  if (info.fsc_resolution) chips.push("<span class=chip>" + info.fsc_resolution.toFixed(2) + " &Aring; (FSC 0.143, interpolated)</span>");
  if (info.n_particles) chips.push("<span class=chip>" + info.n_particles.toLocaleString('en-US') + " particles</span>");
  const runtime = formatDuration(info.runtime_seconds);
  if (runtime) chips.push("<span class=chip>" + runtime + "</span>");
  const optKeys = Object.keys(info.options).sort();
  const optRows = optKeys.map(k => "<tr><td class=key>" + esc(k) + "</td><td>" + esc(info.options[k]) + "</td></tr>").join("");
  const q = job.replace(/'/g, "\\\\'");
  V3OPTS = maps3dBlock(job, info).replace("<details class=sec open>", "<details class=sec>");
  detail.innerHTML = "<button class='close-btn' onclick='closeDrawers()'>&times;</button>" +
    "<h2>" + esc(info.alias || job) + "</h2>" + (info.alias ? "<p class=note style='margin:-8px 0 8px'>" + esc(job) + "</p>" : "") +
    (document.getElementById("card-" + job) ? "<div class=pathbtns><button class=pa-btn onclick=\\"setPath('A','" + q + "')\\">&#9679; Path A</button>" +
      "<button class=pb-btn onclick=\\"setPath('B','" + q + "')\\">&#9679; Path B (compare)</button></div>" : "") +
    "<div class=chips>" + chips.join("") + "</div>" +
    classesBlock(job, info.classes, info.class_thumbs) + selectionBlock(info) +
    (INTERACTIVE && !(info.classes && info.classes.length) && mainMap(job) ? "<p class=note style='margin:10px 0 2px'>Main map: mean projections (top) and central sections (bottom)</p><span class=cmaps data-size=260 data-job='" + esc(mainMap(job).job) + "' data-f='" + esc(mainMap(job).f) + "' style='display:grid;gap:3px'></span>" : "") +
    (INTERACTIVE && (info.maps || []).some(x => x.rank <= 2) ? "<div id=v3host style='margin:8px 0'></div>" : "") +
    orientationSection(job, info) +
    fscSection(info) +
    (info.annotations.length ? "<details class=sec open><summary>Notes from tools</summary>" + info.annotations.map(a =>
      "<p style='margin:6px 0'><span class='lvl-dot lvl-" + a.level + "'></span><b>" + esc(a.label) + "</b> <span class=note>" + esc(a.source) + "</span>" +
      (a.detail ? "<br><span style='font-size:12px'>" + esc(a.detail) + "</span>" : "") + "</p>").join("") + "</details>" : "") +
    (info.notes ? "<details class=sec open><summary>Notes</summary><p style='white-space:pre-wrap;margin:4px 0'>" + esc(info.notes) + "</p></details>" : "") +
    "<details class=sec open><summary>Lineage</summary>" +
    "<p class=note>Parents: " + (info.parents.map(esc).join(", ") || "(none)") + "</p>" +
    "<button class='why-btn' onclick=\\"showWhy('" + q + "')\\">What changed vs. parent job? &rarr;</button></details>" +
    "<details class=sec><summary>Parameters (" + optKeys.length + ")</summary><table>" + optRows + "</table></details>";
  if (INTERACTIVE && info.classes && info.classes.length) setClassIter(info.classes.length - 1);
  if (INTERACTIVE && info.selection) paintSelection(info);
  openDrawer("detail");
  autoShow3d(job);
  if (info.orient) loadGlobe(job, null);
  centerOn(job);
}}

const typeFilterEl = document.getElementById("typeFilter");
for (const t of Array.from(new Set(Object.keys(JOBS).map(jobType))).sort()) {{
  const opt = document.createElement("option");
  opt.value = t; opt.textContent = t;
  typeFilterEl.appendChild(opt);
}}

// Auto-refresh reloads the whole page (simplest way to pick up new jobs
// on both a static file:// export and this server, per the docstring
// above) -- that would otherwise silently reset any filter/scroll the
// user had set, which reads as "my selection keeps jumping back". Persist
// across reloads in sessionStorage (survives the reload, not a new tab).
const jobFilterEl = document.getElementById("jobFilter");
const stateFilterEl = document.getElementById("stateFilter");
const convFilterEl = document.getElementById("convFilter");
try {{
  convFilterEl.value = sessionStorage.getItem("reliontree.convFilter") || "";
  jobFilterEl.value = sessionStorage.getItem("reliontree.jobFilter") || "";
  typeFilterEl.value = sessionStorage.getItem("reliontree.typeFilter") || "";
  stateFilterEl.value = sessionStorage.getItem("reliontree.stateFilter") || "";
}} catch (e) {{}}

function onFilterChange() {{
  try {{
    sessionStorage.setItem("reliontree.jobFilter", jobFilterEl.value);
    sessionStorage.setItem("reliontree.typeFilter", typeFilterEl.value);
    sessionStorage.setItem("reliontree.stateFilter", stateFilterEl.value);
    sessionStorage.setItem("reliontree.convFilter", convFilterEl.value);
  }} catch (e) {{}}
  renderJobList(jobFilterEl.value);
}}
jobFilterEl.addEventListener("input", onFilterChange);
typeFilterEl.addEventListener("change", onFilterChange);
stateFilterEl.addEventListener("change", onFilterChange);
convFilterEl.addEventListener("change", onFilterChange);
renderJobList(jobFilterEl.value);

try {{
  if (sessionStorage.getItem("reliontree.view") === "table") toggleView();
}} catch (e) {{}}

try {{
  const savedScroll = sessionStorage.getItem("reliontree.sidebarScroll");
  if (savedScroll) document.getElementById("sidebar").scrollTop = parseInt(savedScroll, 10);
  document.getElementById("sidebar").addEventListener("scroll", e => {{
    try {{ sessionStorage.setItem("reliontree.sidebarScroll", e.target.scrollTop); }} catch (err) {{}}
  }});
}} catch (e) {{}}

const AUTO_REFRESH_SECONDS = {auto_refresh_seconds};
if (AUTO_REFRESH_SECONDS > 0) {{
  const toggle = document.getElementById("autoRefreshToggle");
  setInterval(() => {{
    // Skip a reload while the detail drawer is open (Compare, "Why this
    // job?", or plain job details) -- location.reload() would otherwise
    // wipe out whatever you're in the middle of comparing/reading.
    const detailOpen = document.getElementById("detail").classList.contains("open");
    if (toggle.checked && !detailOpen) location.reload();
  }}, AUTO_REFRESH_SECONDS * 1000);
}}

document.querySelectorAll(".job-card").forEach(el => {{
  el.style.cursor = "pointer";
  el.addEventListener("click", () => {{ if (!dragged) selectJob(el.dataset.job); }});
  el.addEventListener("mouseenter", () => highlight(el.dataset.job));
  el.addEventListener("mouseleave", () => highlight(pinned));
}});

if (!document.body.classList.contains("remote")) addCardChips();    // the chips open ChimeraX
// Deep link: #Class3D/job004 opens that job's drawer.
document.querySelectorAll(".mask-chip").forEach(el => el.addEventListener("click", e => {{ e.stopPropagation(); selectJob(el.dataset.job); }}));
{view_js}
restorePaths();
try {{
  const hashJob = decodeURIComponent(location.hash.slice(1));
  if (hashJob && JOBS[hashJob]) selectJob(hashJob);
}} catch (e) {{}}

// "updated 12 s ago" -- the page is a snapshot (auto-refresh reloads it).
const loadedAt = Date.now();
function tickUpdated() {{
  const s = Math.round((Date.now() - loadedAt) / 1000);
  const running = Object.keys(JOBS).filter(j => JOBS[j].state === "running").length;
  document.getElementById("updated").textContent = "updated " + (s < 60 ? s + " s" : Math.round(s / 60) + " min") + " ago" +
    (running ? " \u00b7 " + running + " running" : "");
}}
tickUpdated();
setInterval(tickUpdated, 1000);
</script>
</body>
</html>
"""


_SETTINGS_BUTTON = """<button onclick="openSettings()" title="how ChimeraX is started for the 3D buttons">&#9881; Settings</button>"""

_SETTINGS_PANEL = """<div id="settings" class="drawer">
  <button class="close-btn" onclick="closeDrawers()">&times;</button>
  <h2>Settings</h2>
  <details class="sec" open><summary>ChimeraX for the 3D buttons</summary>
  <p class="note">Used only when no ChimeraX with a listener is running. reliontree then starts one with its own listener
  (no InstantMap needed), so every later click opens its maps in that same window. For a ChimeraX you already have open,
  run <code>instantmap listen</code> or <code>runscript</code> with the path from <code>reliontree listener-path</code>. These lines run on the
  machine where reliontree runs; on a cluster that needs a display (for example <code>ssh -X</code>). Quote paths with spaces.</p>
  <p style="margin:8px 0 2px"><b>ChimeraX command</b></p>
  <input id="setCmd" type="text" style="width:100%;box-sizing:border-box" spellcheck="false">
  <p style="margin:10px 0 2px"><b>Run first</b> <span class="note">(shell, e.g. <code>module load chimerax</code>)</span></p>
  <textarea id="setPre" rows="3" style="width:100%;box-sizing:border-box;font-family:monospace" spellcheck="false"
            placeholder="module load chimerax"></textarea>
  <p style="margin:10px 0 2px"><b>FigureStyle template</b> <span class="note">(optional, e.g. <code>Cryo-EM Publication Surface</code>)</span></p>
  <input id="setTpl" type="text" style="width:100%;box-sizing:border-box" spellcheck="false" placeholder="empty = open maps as they are">
  <p class="note">Applied to the maps of each 3D click: the first map becomes the template's map, the second its second map (mask, half map).
  Needs the FigureStyle bundle (1.2 or newer, local version) in that ChimeraX; without it the maps still open.</p>
  <p style="margin:10px 0"><button onclick="saveSettings()">Save</button> <button onclick="checkSettings()">Check</button></p>
  <pre id="setOut" style="white-space:pre-wrap;font-size:12px;max-height:220px;overflow:auto"></pre>
  <p id="setListener" class="note"></p>
  </details>
</div>"""

_NO_BROWSE_PANEL = """<div id="browse" class="drawer">
<button class="close-btn" onclick="closeDrawers()">&times;</button>
<h3>Project</h3>
<p class="note">Directory switching needs a local server —
run <code>reliontree watch</code> instead of a static export.</p></div>"""


_EXPERIMENT_NAMES = {"sta": "STA \u00b7 subtomogram averaging", "spa": "SPA \u00b7 single particle"}


def _experiment_badge(experiment):
    """Small badge next to the project name: what kind of project this is, with the evidence as tooltip."""
    if not experiment or experiment.get("type") not in _EXPERIMENT_NAMES:
        return ""
    return ' <span class="exp-badge" title="detected from: %s">%s</span>' % (
        html.escape(experiment.get("evidence", "")), _EXPERIMENT_NAMES[experiment["type"]])


def _static_orientation(tree, interactive):
    """{job: orientation data} embedded for a static export (the live view fetches it on demand): just the final
    refinement on the path to the latest result, so the file stays small."""
    if interactive:
        return {}
    for job in sorted(tree.get("main", ()), reverse=True):
        if job.startswith("Refine3D/") and has_orientation(tree["job_dirs"][job]):
            data = job_orientation(tree["job_dirs"][job])
            return {job: data} if data else {}
    return {}


def _js(obj):
    """JSON for embedding inside a <script> block: `</script>` in a job note,
    alias or tool annotation must not be able to end the block."""
    return json.dumps(obj).replace("</", "<\\/")


def _renders_of(job_dir, job):
    """Names of the PNGs `reliontree render` left for this job in <project>/.reliontree/renders (newest first)."""
    d = Path(job_dir).parent.parent / ".reliontree" / "renders"
    try:
        found = [f for f in d.iterdir() if f.name.startswith(job.replace("/", "_") + "_") and f.suffix == ".png"]
    except OSError:
        return []
    return [f.name for f in sorted(found, key=lambda f: -f.stat().st_mtime)]


def render_html(tree, title="RELION job tree", refresh_seconds=None, browse_html=None,
                 selected_job=None, interactive=False, token="", remote=False, phone_link=False):
    """A single self-contained HTML string embedding the SVG tree plus a
    click-to-browse sidebar: a filterable job list and a detail panel
    (state, resolution, particle count, parents, job options) driven by
    plain data already computed in `tree`; an export toolbar (SVG/PNG/CSV/
    JSON, all generated client-side, no round trip) with a manual "Update
    now" button (`location.reload()` — works identically for a static
    `file://` page and a `watch`-mode one) and, when `refresh_seconds` is
    set, an auto-refresh checkbox driven by `setInterval` (replaces the old
    unconditional `<meta refresh>`, which couldn't be turned off and lost
    the current `?browse=` query on reload); and, when `browse_html` is
    supplied (only `cmd_watch` does — it needs a live server to list
    directories), a right-hand project/file-browser panel. When
    `interactive` (only `cmd_watch` sets it), the detail panel gets a
    "Build tree from this job" action that navigates to `?job=...` — the
    same "show me the lineage of just this job" idea as InstantMap's job
    picker, as a link instead of a Qt dialog; `selected_job`, if set, shows
    a banner naming the current scope with a link back to the full tree.
    No framework, just a couple of `<script>` blocks of vanilla JS."""
    if refresh_seconds:
        auto_refresh_toggle = (
            '<label><input type="checkbox" id="autoRefreshToggle" checked> '
            'Auto-refresh (%ds)</label>' % refresh_seconds
        )
    else:
        auto_refresh_toggle = ""
    if selected_job:
        scope_banner = (
            '<p style="font-size:12px;color:var(--text-muted);margin:0 0 12px 0;">'
            'Showing upstream lineage of <b>%s</b> — <a href="/?job=">show full tree</a></p>' %
            html.escape(selected_job)
        )
    else:
        scope_banner = ""
    jobs = {}
    _maps_of = {j: (list_job_maps(tree["job_dirs"][j]) if interactive else []) for j in ordered_jobs(tree)}
    for j in list(_maps_of):          # masks this job USES live in the MaskCreate job's folder: offer them here too
        for mask_job in tree.get("chips", {}).get(j, [])[:3]:
            if mask_job in tree["job_dirs"] and mask_job != j:
                own = [m for m in list_job_maps(tree["job_dirs"][mask_job]) if m["rank"] == RANK_MASK][:1]
                label = "Mask (%s)" % (tree.get("alias", {}).get(mask_job) or mask_job.split("/")[-1])
                _maps_of[j] = _maps_of[j] + [dict(m, label=label, job=mask_job) for m in own]
        _maps_of[j].sort(key=lambda m: m["rank"])
    for job in sorted(ordered_jobs(tree), key=lambda j: (int(j.rsplit("job", 1)[-1]) if j.rsplit("job", 1)[-1].isdigit() else 0, j)):  # chronological
        artifacts = tree["artifacts"].get(job, {})
        stats = tree["stats"].get(job, {})
        thumb_job = tree["selection"][job]["parent"] if job in tree["selection"] else job
        jobs[job] = {
            "state": artifacts.get("state", "unknown"),
            "alias": tree["alias"].get(job, ""),
            "notes": tree["notes"].get(job, ""),
            "latest": job == tree["latest"], "best": job == tree["best"],
            "main": job in tree["main"], "side": job in tree["side"],
            "chips": tree["chips"].get(job, []),
            "annotations": tree.get("annotations", {}).get(job, []),
            "orient": has_orientation(tree["job_dirs"][job]),
            "fsc": fsc_curves(tree["job_dirs"][job]) if job_type(job) in ("PostProcess", "Refine3D") else None,
            "renders": _renders_of(tree["job_dirs"][job], job) if interactive else [],
            "maps": _maps_of[job], "cardmaps": card_maps(_maps_of[job]), "bild": [p.name for _, p in sorted(_class_files(tree["job_dirs"][job]).items())],
            "resolution_angstrom": stats.get("resolution_angstrom"),
            "fsc_resolution": tree.get("best_fsc") if job == tree["best"] else None,
            "n_particles": stats.get("n_particles"),
            "runtime_seconds": stats.get("runtime_seconds"),
            "parents": sorted(tree["parents"].get(job, [])),
            "options": tree["options"].get(job, {}),
            "selection": tree["selection"].get(job),
            "chosen": tree["chosen"].get(job, {}),
            "convergence": class_convergence(tree["classes"].get(job, [])),
            "class_thumbs": [] if interactive else (
                class_iter_thumbs(tree["job_dirs"][thumb_job], tree["classes"][thumb_job][-1]["iter"], 80,
                                  only=pick_classes(tree, thumb_job))
                if tree["classes"].get(thumb_job) else []),
            "classes": tree["classes"].get(job, []),
        }
    rows = history_rows(ordered_jobs(tree), tree["artifacts"], tree["parents"], tree["stats"], tree.get("alias"))
    type_colors = {
        job: JOB_TYPE_COLORS.get(job_type(job), DEFAULT_TYPE_COLOR)
        for job in ordered_jobs(tree)
    }
    return _PAGE.format(
        experiment_badge=_experiment_badge(tree.get("experiment")),
        orient_json=_js(_static_orientation(tree, interactive)),
        title=html.escape(title), title_short=html.escape(title.rstrip("/").split("/")[-1] or title), theme_css=THEME_CSS, svg=render_svg(tree, fit=True),
        jobs_json=_js(jobs), csv_json=_js(rows_to_csv(rows)),
        browse_panel=browse_html if browse_html is not None else _NO_BROWSE_PANEL,
        auto_refresh_toggle=auto_refresh_toggle,
        auto_refresh_seconds=refresh_seconds or 0,
        scope_banner=scope_banner,
        interactive_json=json.dumps(bool(interactive)),
        token_json=json.dumps(token if interactive else ""),
        settings_button=_SETTINGS_BUTTON if interactive and not remote else "",
        settings_panel=_SETTINGS_PANEL if interactive and not remote else "",
        browse_button=""  if remote else "<button onclick=\"openDrawer('browse')\" style=\"margin-left:auto\">&#128194; Browse project</button>",
        body_class="remote" if remote else "",
        qr_dock='<div id="qrDock"></div>' if phone_link else "",
        view_css=VIEW_CSS, view_js=VIEW_JS,
        settled=SETTLED_CHANGES, tiny=TINY_SHARE,
        type_colors_json=_js(type_colors),
    )
