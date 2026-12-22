# Command reference

All commands take the project directory as first argument (default: found from the current directory).

| Command | Purpose |
|---|---|
| `reliontree` / `watch` | live local view in the browser |
| `tree` | job lineage as text, JSON, SVG, HTML or provenance record |
| `table` | job history as CSV or Markdown |
| `methods` | draft methods paragraph |
| `diff --job A --job B [...]` | compare recorded options |
| `compare --job A --job B [...]` | options + resolution/particles/maps + class overlap in one call |
| `overlap A B` | particle overlap between two classification jobs |
| `why --job X` | why a job exists |
| `maps --job X` | the maps a job holds |
| `open --job X [--map label] [--template name]` | open maps in the one ChimeraX window |
| `render [--job X] [--out DIR] [--turntable N] [--render auto\|gpu\|soft]` | PNGs of the 3D view through headless Chrome (needs Chrome or Chromium) |
| `settings [--chimerax ..] [--run-first ..] [--template ..] [--check]` | how ChimeraX is started |
| `analyze` | optional relion-origin checks shown on the cards |
| `plan plan.json [--apply]` | new jobs from a plan file; dry run unless `--apply` |
| `mcp` | read-only MCP server for AI assistants |
| `listener-path` | path of the ChimeraX listener script |

Details of `tree`, `table`, `methods`, `diff`, `why` and `watch` follow below. See also
[Comparing jobs](compare.md), [ChimeraX and 3D](chimerax.md) and [Scripts and AI assistants](ai.md).

## In detail

### `tree` — job lineage

```bash
reliontree tree .                              # ASCII tree in the terminal
reliontree tree . --format json                # machine-readable, for scripts/agents
reliontree tree . --format html -o tree.html   # explicit static HTML file
reliontree tree . --format svg -o tree.svg     # raw SVG only
reliontree tree . --job Class3D/job012         # just that job's upstream lineage
reliontree tree . --job Class3D/job012 --max-hops 3
```

`--job` accepts a job id (with or without a trailing slash) or RELION's alias (`--job remove_junk_1`).
`--max-hops` must be a positive integer (0 or negative is an error, exit 2); leave it out for the whole lineage.

`--format json` is the integration point for scripts or AI agents: a
structured graph (`jobs`, `parents`, `artifacts`, `stats`) instead of text to
parse, with defined exit codes (see below).

`--format record -o record.json` writes a provenance record ("labprov", schema version 1) that the Provenance tab
of LaBook will open from its next release on: jobs, status, parameters and input/output files. Paths are relative to the project (files outside
it keep only their name) and `qsub*` queue settings are left out. Other parameter text is copied as is, so read the
file before you share it.

### `table` — job history as CSV/Markdown

```bash
reliontree table . --format csv -o jobs.csv
reliontree table . --format md
```

One row per job: type, state, parent(s), resolution, particle count — for a
supplementary table or a quick spreadsheet import.

### `methods` — draft methods-section paragraph

```bash
reliontree methods .
```

One line per job, assembled from each job's own recorded parameters
(`job.star`) and outcome (resolution/particle count) — a starting point to
edit, not a citation-ready paragraph.

### `diff` — compare 2+ jobs' recorded options

```bash
reliontree diff --job Refine3D/job039 --job Refine3D/job042
reliontree diff --job Refine3D/job039 --job Refine3D/job040 --job Refine3D/job041 --format json
```

Exactly 2 `--job` values gives a changed/unchanged split; 3 or more gives a
varying/constant split across all of them at once — e.g. three Refine3D
jobs that share a Select job as input, run with different mask diameters.

### `why` — why does this job exist?

```bash
reliontree why --job Refine3D/job042
```

Its parent(s), its siblings (other jobs sharing a parent), and — when the
parent is the same job type (e.g. Refine3D from Refine3D, not Refine3D
from its Select input) — what changed in its options compared to the
parent's, since a diff against a differently-typed parent is mostly noise.
Both `diff` and `why` are also available live in the browser: check 2+
jobs in the sidebar for "Compare", or open a job's Details drawer for
"Why this job?" — computed client-side from data already on the page.

### `orphans` — jobs the pipeline file does not list

```bash
reliontree orphans
```

Prints the job folders (`Type/jobNNN`) on disk that `default_pipeline.star` does not list, for example jobs run by hand. They are
not part of the tree; `--format json` gives a list.

### `watch` — live-refreshing local view, with options

```bash
reliontree watch .
```

This is what bare `reliontree` runs under the hood with its defaults; the
`watch` subcommand exposes the knobs: `--port` (default `8710`),
`--interval` (auto-refresh seconds, default `10`), `--no-open` (skip
auto-opening the browser), plus the same `--job`/`--max-hops` as `tree`. A
local server (Python's stdlib `http.server`, no Flask/Streamlit) rebuilds
the tree on every request; usable on HPC/cloud too via an SSH tunnel.

**Login code.** `watch` prints its address with a login code (`http://127.0.0.1:8710/?k=...`) and opens exactly that address.
The code is traded for a session cookie, so nothing is served to anyone who does not have it (other users on a shared login
node get a 403). Open the printed address, not the bare one; on a cluster, forward the port with SSH and paste the printed
address into your laptop's browser. A restart prints a new code.

## Exit codes

For use in scripts or CI:

| Code | Meaning |
|---|---|
| `0` | ok |
| `1` | no RELION project found (no `default_pipeline.star` in the given/current directory or any parent) |
| `2` | parse or job-lookup error (e.g. `--job` names a job not in the pipeline) |

