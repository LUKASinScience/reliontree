#!/usr/bin/env python3
"""reliontree -- standalone RELION job-lineage viewer, no ChimeraX/Qt/third-party dependencies required.

Usable by a human in a terminal, by a script/AI agent (--format json,
defined exit codes), or zero-config (no arguments: auto-detects the
project in the current directory and opens a live local view in the
browser -- see `reliontree` with no subcommand below).

    reliontree                                   # zero-config: detect + open the live view
    reliontree /path/to/project                  # same, pointed at an explicit directory
    reliontree tree /path/to/project -o tree.svg
    reliontree tree /path/to/project --job Class3D/job012 --format json
    reliontree table /path/to/project --format csv -o jobs.csv
    reliontree methods /path/to/project
    reliontree diff --job Refine3D/job039 --job Refine3D/job042
    reliontree why --job Refine3D/job042
    reliontree compare --job Refine3D/job039 --job Refine3D/job042 [--format json]
    reliontree maps --job Refine3D/job042 ; reliontree open --job Refine3D/job042 --map mask
    reliontree watch /path/to/project            # live-refreshing local view, stdlib http.server only

Exit codes (tree/table/methods/diff/why subcommands): 0 ok, 1 no RELION project found, 2 parse/job-lookup error.
"""

import argparse
import html
import json
import os
import re
import secrets
import gzip
import sys
import time
import webbrowser
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit

from . import chimerax_bridge, qr
from .relion_treebuild import build_tree, ordered_jobs, render_svg
from .relion_classes import class_iter_thumbs, class_overlap
from .relion_maps import list_job_maps
from .relion_volume import volume_payload
from .view3d_page import render_view3d
from .relion_diff import diff_options, diff_many_options, job_context
from .relion_export import history_rows, provenance_record, rows_to_csv, rows_to_markdown
from .relion_methods import draft_methods_paragraph
from .relion_orientation import job_orientation
from . import relion_plan
from .relion_pipeline import load_pipeline, resolve_job, unlisted_jobs
from .relion_project import ProjectNotFoundError, find_project
from .render_html import render_html


def _write(text, out_path):
    if out_path:
        Path(out_path).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text if text.endswith("\n") else text + "\n")


def _project(args):
    """The project dir for a one-shot command. A missing default_pipeline.star -> ProjectNotFoundError (exit 1);
    an empty, truncated or unreadable one -> ValueError (exit 2). A valid but job-less project passes (queries may be empty)."""
    project = Path(args.project) if getattr(args, "project", None) else find_project()
    star = project / "default_pipeline.star"
    if not star.is_file():
        raise ProjectNotFoundError("no RELION project found (no default_pipeline.star in %s)" % project)
    try:
        text = star.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ValueError("cannot read %s: %s" % (star, exc))
    # Real RELION files start with a blank line and "# version NNNNN" and end with a space, so: no
    # startswith("data_") and no endswith("\n"). Reject only empty files, files without any data_ block
    # (not STAR) and files cut off mid-line (last character is not whitespace).
    if not re.search(r"^data_", text, re.M) or not text[-1:].isspace():
        raise ValueError("%s is empty, truncated or not a RELION pipeline file" % star)
    return project


def _positive_int(text):
    try:
        n = int(text)
    except ValueError:
        n = 0
    if n < 1:
        raise argparse.ArgumentTypeError("%r is not a positive integer (omit the option for the whole lineage)" % text)
    return n


def _jobs(project, names):
    """Canonical ids for `names` (alias / trailing slash accepted); ValueError for a job that is not in the pipeline
    and for one that is listed but whose directory is gone ("missing")."""
    procs = load_pipeline(project)[0]
    out = []
    for name in names:
        job = resolve_job(project, name)
        if job not in procs:
            raise ValueError("job not found in pipeline: %s" % name)
        if not (project / job).is_dir():
            raise ValueError("job missing: %s is listed in the pipeline but its directory is not on disk" % job)
        out.append(job)
    return out


def _build(args):
    project = _project(args)
    job = resolve_job(project, args.job) if args.job else None
    return project, build_tree(project, selected=job, max_hops=args.max_hops)


def cmd_tree(args):
    project, tree = _build(args)
    jobs = ordered_jobs(tree)
    if args.format == "svg":
        _write(render_svg(tree), args.out)
    elif args.format == "html":
        html = render_html(tree, title=str(project))
        out = args.out or "tree.html"
        _write(html, out)
        if not args.out:
            webbrowser.open(Path(out).resolve().as_uri())
    elif args.format == "record":
        _write(json.dumps(provenance_record(project, tree, jobs), indent=1), args.out)
    elif args.format == "json":
        _write(json.dumps({
            "project": str(project),
            "jobs": jobs,
            "parents": {j: sorted(p) for j, p in tree["parents"].items()},
            "alias": {j: tree["alias"].get(j, "") for j in jobs},
            "artifacts": {j: {k: (v if isinstance(v, bool) else str(v) if v else v) for k, v in a.items()}
                          for j, a in tree["artifacts"].items()},
            "stats": tree["stats"],
        }, indent=2), args.out)
    else:
        lines = ["%s  [%s]%s" % (j, tree["artifacts"][j]["state"], "  (%s)" % tree["alias"][j] if tree["alias"].get(j) else "") for j in jobs]
        _write("\n".join(lines), args.out)


def cmd_table(args):
    _, tree = _build(args)
    jobs = ordered_jobs(tree)
    rows = history_rows(jobs, tree["artifacts"], tree["parents"], tree["stats"], tree["alias"])
    text = rows_to_markdown(rows) if args.format == "md" else rows_to_csv(rows)
    _write(text, args.out)


def cmd_methods(args):
    _, tree = _build(args)
    jobs = ordered_jobs(tree)
    _write(draft_methods_paragraph(jobs, tree["options"], tree["stats"], tree["alias"]), args.out)


def cmd_diff(args):
    """Compare 2+ jobs' recorded `job.star` options: exactly 2 gives a
    changed/unchanged split, 3+ gives a varying/constant split across all
    of them (e.g. sibling Refine3D jobs under the same Select job)."""
    project = _project(args)
    jobs = _jobs(project, args.job)
    tree = build_tree(project)
    label = lambda j: "%s (%s)" % (j, tree["alias"][j]) if tree["alias"].get(j) else j
    aliases = {j: tree["alias"].get(j, "") for j in jobs}

    if len(jobs) == 2:
        result = dict(diff_options(tree["options"][jobs[0]], tree["options"][jobs[1]]), alias=aliases)
        if args.format == "json":
            _write(json.dumps(result, indent=2), args.out)
            return
        lines = ["Comparing %s vs %s" % (label(jobs[0]), label(jobs[1])), "", "Changed:"]
        for key, (a, b) in sorted(result["changed"].items()):
            lines.append("  %-30s %s -> %s" % (key, a, b))
        if not result["changed"]:
            lines.append("  (none -- identical options)")
        _write("\n".join(lines), args.out)
    else:
        result = dict(diff_many_options({j: tree["options"][j] for j in jobs}), alias=aliases)
        if args.format == "json":
            _write(json.dumps(result, indent=2), args.out)
            return
        lines = ["Comparing %d jobs: %s" % (len(jobs), ", ".join(label(j) for j in jobs)), "", "Varying:"]
        for key, values in sorted(result["varying"].items()):
            lines.append("  %s" % key)
            for j in jobs:
                lines.append("    %-30s %s" % (j, values.get(j)))
        if not result["varying"]:
            lines.append("  (none -- all identical)")
        _write("\n".join(lines), args.out)


def _job_summary(tree, job, project):
    """One row per job for `compare`: what the browser's compare view shows at a glance."""
    art = tree["artifacts"].get(job) or {}
    st = tree["stats"].get(job) or {}
    return {"job": job, "alias": tree["alias"].get(job, ""), "type": job.split("/")[0], "state": art.get("state", "unknown"),
            "parents": sorted(tree["parents"].get(job, ())), "resolution_angstrom": st.get("resolution_angstrom"),
            "n_particles": st.get("n_particles"),
            "maps": [{"label": m["label"], "files": m["files"]} for m in list_job_maps(project / job)]}


def cmd_compare(args):
    """Everything about 2+ jobs side by side: state/resolution/particles, changed options, maps, and (two
    classification jobs) the particle overlap. The command-line twin of the browser's compare view."""
    project = _project(args)
    jobs = _jobs(project, args.job)
    tree = build_tree(project)
    out = {"jobs": [_job_summary(tree, j, project) for j in jobs]}
    out["options"] = (diff_options(tree["options"][jobs[0]], tree["options"][jobs[1]]) if len(jobs) == 2
                      else diff_many_options({j: tree["options"][j] for j in jobs}))
    out["overlap"] = None
    if len(jobs) == 2 and all(j.split("/")[0] in ("Class2D", "Class3D") for j in jobs):
        ov = class_overlap(project / jobs[0], project / jobs[1])
        if ov is not None:
            out["overlap"] = {"classes_a": ov["classes_a"], "classes_b": ov["order_b"], "score": ov["score"],
                              "counts": {"%d,%d" % k: v for k, v in ov["counts"].items()}}
    if args.format == "json":
        _write(json.dumps(out, indent=2), args.out)
        return
    lines = ["%-26s %-16s %-10s %-10s %10s %12s  %s" % ("job", "alias", "type", "state", "res (A)", "particles", "maps")]
    for r in out["jobs"]:
        res = "%.1f" % r["resolution_angstrom"] if r["resolution_angstrom"] else "-"
        lines.append("%-26s %-16s %-10s %-10s %10s %12s  %s" % (r["job"], r["alias"] or "-", r["type"], r["state"], res,
                     "{:,}".format(r["n_particles"]) if r["n_particles"] else "-", ", ".join(m["label"] for m in r["maps"]) or "-"))
    lines.append("")
    if len(jobs) == 2:
        lines.append("Changed options:")
        for key, (a, b) in sorted(out["options"]["changed"].items()):
            lines.append("  %-30s %s -> %s" % (key, a, b))
        if not out["options"]["changed"]:
            lines.append("  (none -- identical options)")
    else:
        lines.append("Varying options:")
        for key, values in sorted(out["options"]["varying"].items()):
            lines.append("  %s" % key)
            for j in jobs:
                lines.append("    %-28s %s" % (j, values.get(j)))
        if not out["options"]["varying"]:
            lines.append("  (none -- all identical)")
    if out["overlap"]:
        ov = out["overlap"]
        lines += ["", "Particle overlap (rows = %s class, columns = %s class; %.0f%% on the diagonal):" % (jobs[0], jobs[1], ov["score"] * 100),
                  "      " + "".join("%8d" % b for b in ov["classes_b"])]
        for a in ov["classes_a"]:
            lines.append("%5d " % a + "".join("%8d" % ov["counts"].get("%d,%d" % (a, b), 0) for b in ov["classes_b"]))
    _write("\n".join(lines), args.out)


def cmd_maps(args):
    """The maps a job holds, as the 3D buttons group them (label + file names)."""
    project = _project(args)
    args.job, = _jobs(project, [args.job])
    maps = list_job_maps(project / args.job)
    if args.format == "json":
        _write(json.dumps({"job": args.job, "maps": maps}, indent=2), args.out)
        return
    _write("\n".join("%-28s %s" % (m["label"], ", ".join(m["files"])) for m in maps) or "(no maps in %s)" % args.job, args.out)


def cmd_open(args):
    """Open a job's maps in the ONE ChimeraX that reliontree talks to (starts it if none runs) -- the 3D button, from the shell.
    --map picks an entry by its label (see `reliontree maps`); default: the most important one."""
    project = _project(args)
    args.job, = _jobs(project, [args.job])
    maps = list_job_maps(project / args.job)
    if not maps:
        raise ValueError("no maps in %s" % args.job)
    if args.map:
        picked = [m for m in maps if args.map.lower() in m["label"].lower()]
        if not picked:
            raise ValueError("no map entry matching %r; available: %s" % (args.map, ", ".join(m["label"] for m in maps)))
        entry = picked[0]
    else:
        entry = maps[0]
    for n in entry["files"]:
        if not _MAP_FILE.fullmatch(n):
            raise ValueError("bad file name %r" % n)
    msg = chimerax_bridge.open_files([project / args.job / n for n in entry["files"]], tile=entry["tile"] and not args.no_tile,
                                     style=args.template)
    print("%s: %s" % (entry["label"], msg))


def cmd_settings(args):
    """Show the ChimeraX settings; set them with --chimerax / --run-first / --template; --check runs ChimeraX --version."""
    new = {k: v for k, v in (("chimerax_cmd", args.chimerax), ("prelaunch", args.run_first), ("figure_template", args.template)) if v is not None}
    if new:
        chimerax_bridge.save_settings(new)
    info = chimerax_bridge.describe()
    if args.check:
        ok, text = chimerax_bridge.check_settings()
        info["check"] = {"ok": ok, "text": text}
    print(json.dumps(info, indent=2))
    if args.check and not info["check"]["ok"]:
        raise SystemExit(2)


def cmd_analyze(args):
    """Run relion-origin's per-particle checks (orientation gaps, mixing beyond chance) and write them where the view
    picks them up. relion-origin is an optional companion (numpy, pandas, starfile): it is imported here and nowhere
    else, so everything else in reliontree works without it."""
    project = _project(args)
    try:
        from relion_origin.annotations import annotate_project, write_annotations
    except ImportError:
        raise ValueError("`reliontree analyze` needs the optional companion relion-origin, which is not installed.\n"
                         "Install relion-origin:  pip install \"git+https://github.com/LUKASinScience/relion-origin\"")
    notes, skipped = annotate_project(project)
    path = write_annotations(project, "relion-origin", notes)
    print("wrote %d job(s) with findings to %s" % (len(notes), path))
    for job, why in skipped:
        print("skipped %s: %s" % (job, why), file=sys.stderr)


def cmd_plan(args):
    """plan check (dry run, default) / plan apply (register as Scheduled, runs nothing)."""
    project = _project(args)
    rows = relion_plan.resolve(project, relion_plan.load(args.plan))
    lines, bad = [], False
    for r in rows:
        lines.append("%s  <- %s%s" % (r["id"], r["from"], "  alias=" + r["alias"] if r["alias"] else ""))
        for k, (a, b) in sorted(r["changed"].items()):
            lines.append("    %-28s %s -> %s" % (k, a, b))
        for e in r["errors"]:
            lines.append("    ERROR: " + e)
            bad = True
    if args.apply and not bad:
        made = relion_plan.apply(project, rows)
        lines.append("")
        lines += ["registered %s as %s (Scheduled, not started)" % (k, v) for k, v in made.items()]
        Path(args.plan).with_suffix(".applied.json").write_text(json.dumps(made, indent=2))
    elif args.apply:
        lines.append("\nnot applied: fix the errors above")
    _write("\n".join(lines), None)
    if bad:
        sys.exit(2)


def cmd_overlap(args):
    """Particle overlap between two Class2D/Class3D jobs (rows: job A's
    classes, columns: job B's), from each job's final data.star."""
    project = _project(args)
    args.job_a, args.job_b = _jobs(project, [args.job_a, args.job_b])
    result = class_overlap(project / args.job_a, project / args.job_b)
    if result is None:
        raise ValueError("both jobs need a run_data.star / run_itNNN_data.star")
    ca, cb, counts = result["classes_a"], result["order_b"], result["counts"]
    if args.format == "json":
        _write(json.dumps({"classes_a": ca, "classes_b": cb, "score": result["score"],
                           "counts": {"%d,%d" % k: v for k, v in counts.items()}}, indent=2), args.out)
        return
    lines = ["Particles: rows = %s class, columns = %s class (columns ordered best-match first; %.0f%% of particles on the diagonal)" % (args.job_a, args.job_b, result["score"] * 100),
             "      " + "".join("%8d" % b for b in cb)]
    for a in ca:
        lines.append("%5d " % a + "".join("%8d" % counts.get((a, b), 0) for b in cb))
    _write("\n".join(lines), args.out)


def cmd_orphans(args):
    """Job folders on disk that are not in default_pipeline.star. Exit 0 either way: it is a finding, not an error."""
    names = unlisted_jobs(_project(args))
    if args.format == "json":
        print(json.dumps(names))
    else:
        print("\n".join(names) if names else "no unlisted job folders")


def cmd_why(args):
    """"Why does this job exist?": its parent(s), sibling jobs sharing a
    parent, and what changed in its options compared to its parent's."""
    project = _project(args)
    args.job, = _jobs(project, [args.job])
    tree = build_tree(project)
    ctx = dict(job_context(tree, args.job), alias=tree["alias"].get(args.job, ""))
    if args.format == "json":
        _write(json.dumps(ctx, indent=2), args.out)
        return
    lines = [
        "Job: %s%s" % (args.job, " (%s)" % ctx["alias"] if ctx["alias"] else ""),
        "",
        "Parent(s): %s" % (", ".join(ctx["parents"]) or "(none)"),
        "Sibling(s): %s" % (", ".join(ctx["siblings"]) or "(none)"),
        "",
    ]
    if ctx["diff_from_parent"] is not None:
        lines.append("Changed from parent (%s):" % ctx["diff_parent"])
        changed = ctx["diff_from_parent"]["changed"]
        for key, (a, b) in sorted(changed.items()):
            lines.append("  %-30s %s -> %s" % (key, a, b))
        if not changed:
            lines.append("  (none -- identical options)")
    elif ctx["parents"]:
        lines.append(
            "(parent %s is a different job type -- options aren't comparable)" % ctx["diff_parent"]
        )
    _write("\n".join(lines), args.out)


def _nav_link(label, primary=False, **query):
    # a plain link with an encoded query: folder names never end up inside JavaScript
    cls = "nav open-project" if primary else "nav"
    return '<a class="%s" href="%s">%s</a>' % (cls, html.escape("/?" + urlencode(query)), html.escape(label))


def _dir_entries_html(browse_dir, current_project=None, token=""):
    """The directory-listing part shared by the in-tree browse drawer and
    the no-project picker screen: an "open as project" button when
    `browse_dir` itself holds a default_pipeline.star, an "up" button, and
    one button-styled link per subdirectory (`*` marks RELION projects)."""
    parts = []
    if (browse_dir / "default_pipeline.star").is_file() and browse_dir != current_project:
        parts.append(_nav_link("Open this as project →", primary=True, open=browse_dir, t=token))
    if browse_dir.parent != browse_dir:
        parts.append(_nav_link(".. (up)", browse=browse_dir.parent, t=token))
    try:
        subdirs = sorted(p for p in browse_dir.iterdir() if p.is_dir() and not p.name.startswith("."))
    except OSError:
        subdirs = []
    for sub in subdirs:
        marker = " *" if (sub / "default_pipeline.star").is_file() else ""
        parts.append(_nav_link(sub.name + marker, browse=sub, t=token))
    return "\n".join(parts)


def _render_browse_panel(browse_dir, current_project, error=None, start_open=False, token=""):
    """The right-hand drawer's content: current project, an optional error,
    where we're browsing, and the shared directory-listing buttons.
    `start_open` renders it already expanded — used when the request itself
    was a `?browse=`/`?open=` navigation, so the drawer doesn't visibly
    snap shut on reload while you're mid-browse."""
    parts = ['<button class="close-btn" onclick="closeDrawers()">&times;</button>',
             '<h3>Project</h3>',
             '<p class="path">%s</p>' % html.escape(str(current_project))]
    if error:
        parts.append('<p class="note">%s</p>' % html.escape(error))
    parts.append('<p class="path">Browsing: %s</p>' % html.escape(str(browse_dir)))
    parts.append(_dir_entries_html(browse_dir, current_project, token))
    cls = "drawer open" if start_open else "drawer"
    return '<div id="browse" class="%s">\n%s\n</div>' % (cls, "\n".join(parts))


_PICKER_PAGE = """<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>reliontree — pick a project</title>
<style>
  body {{ font-family: sans-serif; background: #fafafa; margin: 0; padding: 32px; }}
  h1 {{ font-size: 16px; color: #444; margin: 0 0 16px 0; }}
  .card {{ max-width: 640px; border: 1px solid #ddd; background: white; border-radius: 8px; padding: 20px; }}
  .path {{ word-break: break-all; color: #444; margin-bottom: 10px; font-size: 13px; }}
  .note {{ color: #888; font-style: italic; }}
  a.nav {{ display: block; box-sizing: border-box; width: 100%; text-decoration: none; margin-bottom: 4px;
                padding: 6px 8px; border: 1px solid #eee; border-radius: 5px;
                background: white; cursor: pointer; font-size: 13px; color: #1565c0; }}
  a.nav:hover {{ background: #f0f6ff; }}
  a.nav.open-project {{ color: #fff; background: #1565c0; border-color: #1565c0; font-weight: bold; }}
  a.nav.open-project:hover {{ background: #0d47a1; }}
</style>
</head>
<body>
<h1>reliontree — no RELION project selected yet</h1>
<div class="card">
{error}
<p class="path">Browsing: {browse_dir}</p>
{entries}
</div>
</body>
</html>
"""


def _render_picker_page(browse_dir, error=None, token=""):
    """Standalone start screen for when reliontree is launched with no
    project directory at all (no default_pipeline.star found upward from
    cwd) — the same browse-and-open buttons as the in-tree drawer, full
    page, so there's always something to click instead of exiting with an
    error before a project is even chosen."""
    return _PICKER_PAGE.format(
        error='<p class="note">%s</p>' % html.escape(error) if error else "",
        browse_dir=html.escape(str(browse_dir)),
        entries=_dir_entries_html(browse_dir, token=token),
    )


_JOB_ID = re.compile(r"[A-Za-z0-9_]+/job\d+")


_MAP_FILE = re.compile(r"[\w.\-]+\.(?:mrc|map|bild)", re.IGNORECASE)


def _open_3d(query, project):
    """Open map/.bild files of one job in ChimeraX. The page names files by basename only (`f=`, repeatable);
    the path is built here from a validated job id, so nothing outside the job directory can be reached."""
    try:
        job = query.get("job", [""])[0].rstrip("/")
        if not _JOB_ID.fullmatch(job):
            raise ValueError("bad job id %r" % job)
        names = query.get("f", [])
        if not names or any(not _MAP_FILE.fullmatch(n) for n in names):
            raise ValueError("bad file name")
        paths = [project / job / n for n in names]
        return {"ok": chimerax_bridge.open_files(paths, tile=query.get("tile", [""])[0] == "1")}
    except (ValueError, KeyError) as exc:
        return {"error": str(exc)}


MAX_VIEW_JOBS = 3      # main job + (compare job) + mask/colour job: every one a validated job id, never a raw path
_PNG_NAME = re.compile(r"[\w.\-]+\.png")


def _ref(value, default_job, project):
    """(job, basename) for `name.mrc` (in `default_job`) or `Type/jobNNN:name.mrc`; ValueError on anything else."""
    job, sep, name = value.rpartition(":")
    job = job.rstrip("/") if sep else default_job
    if not _JOB_ID.fullmatch(job or ""):
        raise ValueError("bad job id %r" % job)
    if not _MAP_FILE.fullmatch(name) or name.lower().endswith(".bild"):
        raise ValueError("bad file name")
    f = project / job / name
    if not f.is_file() or not f.resolve().is_relative_to(project.resolve()):
        raise ValueError("no such map in %s" % job)
    return job, name


def _view_request(query, project):
    """(default_job, maps, mask, color) of a /view3d or /volume request; maps are 'name' (default job) or 'job:name'
    strings, mask/color the same or None. At most MAX_VIEW_JOBS distinct jobs. ValueError on anything invalid."""
    job = query.get("job", [""])[0].rstrip("/")
    names = query.get("f", [])
    if not names or len(names) > 12:
        raise ValueError("bad file name")
    job = job or names[0].rpartition(":")[0].rstrip("/")
    out, jobs = {}, set()

    def one(v):
        j, n = _ref(v, job, project)
        jobs.add(j)
        return n if j == job else "%s:%s" % (j, n)

    maps = [one(v) for v in names]
    for key in ("mask", "color"):
        out[key] = one(query[key][0]) if query.get(key, [""])[0] else None
    if len(jobs) > MAX_VIEW_JOBS:
        raise ValueError("maps from at most %d jobs per view" % MAX_VIEW_JOBS)
    return job, maps, out["mask"], out["color"]


def _job_map_files(query, project):
    """(job, [names]) of the .mrc/.map files a /view3d or /volume request names; ValueError on anything else."""
    return _view_request(query, project)[:2]


def _volume(query, project):
    """Gzipped 8-bit cube of one map (see relion_volume.py) for the in-browser 3D view."""
    job, names, _, _ = _view_request(query, project)
    try:
        detail = min(256, max(32, int(query.get("detail", ["128"])[0])))
    except ValueError:
        raise ValueError("bad detail")
    j, n = _ref(names[0], job, project)
    payload = volume_payload(project / j / n, detail)
    if payload is None:
        raise ValueError("not a float32 MRC map: %s" % n)
    return gzip.compress(payload, 3)


def _render_png(query, project):
    """Bytes of a PNG that `reliontree render` left in <project>/.reliontree/renders (basename only, nothing else)."""
    name = query.get("f", [""])[0]
    if not _PNG_NAME.fullmatch(name):
        raise ValueError("bad file name")
    try:
        f = (project / ".reliontree" / "renders" / name).resolve()
        if not f.is_relative_to((project / ".reliontree" / "renders").resolve()):
            raise OSError("outside the renders folder")
        return f.read_bytes()
    except OSError:
        raise ValueError("no such render")


def _api(route, query, project):
    """JSON for the page's lazy requests: per-iteration class thumbnails and
    two-job particle overlap. Job ids are matched against a strict pattern
    so a query can't point outside the project directory."""
    def job_dir(key):
        job = query.get(key, [""])[0].rstrip("/")
        if not _JOB_ID.fullmatch(job):
            raise ValueError("bad job id %r" % job)
        return project / job

    try:
        if route == "/class-thumbs":
            size = min(int(query.get("size", ["72"])[0]), 400)
            if "it" not in query:
                raise ValueError("missing parameter 'it' (the iteration number)")
            return {"thumbs": class_iter_thumbs(job_dir("job"), int(query["it"][0]), size)}
        if route == "/orientation":
            cls = query.get("cls", [""])[0]
            return job_orientation(job_dir("job"), int(cls) if cls.isdigit() else None) or {"error": "no angular distribution (angdist.bild) in this job"}
        result = class_overlap(job_dir("a"), job_dir("b"))
        if result is None:
            return {"error": "no data.star in one of the jobs"}
        return {"classes_a": result["classes_a"], "classes_b": result["classes_b"],
                "counts": {"%d,%d" % k: v for k, v in result["counts"].items()},
                "order_b": result["order_b"], "score": result["score"]}
    except KeyError as exc:
        return {"error": "missing parameter %s" % exc}
    except ValueError as exc:
        msg = str(exc)
        return {"error": "invalid number in the request (%s)" % msg if msg.startswith("invalid literal") else msg}


def cmd_mcp(args):
    from .mcp_server import serve
    project = _project(args)
    serve(project)


def make_server(args):
    """Build (not start) the live-view server for `args` (project, port, interval, job, max_hops); returns (server, url).
    cmd_watch serves it in the foreground, `start_background` in a thread (how CryoSTAR-Base embeds it)."""
    """Stdlib-only live view: regenerates the tree HTML on every request
    (auto-refresh meta tag drives the browser reload) — no Flask/Streamlit,
    no persistent background process beyond this one server. A right-hand
    panel lets you browse the filesystem and switch the RELION project
    directory without restarting the server (plain server-rendered links,
    no AJAX/JS framework). If no project directory is given and none is
    found upward from cwd, starts anyway with a bare file-browser start
    screen instead of exiting — you can navigate to one and open it."""
    if getattr(args, "project", None):
        project = Path(args.project)
    else:
        try:
            project = find_project()
        except ProjectNotFoundError:
            project = None
    state = {"project": project}
    # Changing settings or opening ChimeraX can run a shell command on this machine, so those routes only answer
    # requests that carry this per-run token (embedded in our own page, unreadable for other sites: no CORS headers)
    # AND arrive with our own Host/Origin (blocks DNS rebinding and cross-site forms).
    page_token = secrets.token_urlsafe(16)
    # Nothing is served without the session cookie, and the cookie is only handed out for a login code (`?k=`). Codes live
    # in this process; the URL that `watch` prints holds a reusable one (the terminal is private), `reliontree render` mints
    # a one-time one per Chrome run (its command line is visible to other users via `ps`, a spent code is worthless).
    codes = {}
    # Remote mode (`watch --remote HOST`): read-only view for another device over a private connection (Tailscale, SSH tunnel).
    # Exactly one extra hostname is accepted; the routes that change settings, start ChimeraX, browse folders or switch the
    # project do not exist (404), they are not just hidden in the page. See docs/adr/0001-remote-mode-is-read-only.md.
    remote = getattr(args, "remote", None)
    lan_test = getattr(args, "lan_test", None)   # the Wi-Fi address to listen on (never all interfaces: a VPN could be one)
    if lan_test:    # home Wi-Fi test: plain http on this computer's LAN address, read-only like --remote (see cmd_watch's warning)
        if not args.port:
            raise SystemExit("reliontree: --lan-test needs a fixed --port (not 0)")
        remote = args.remote = "%s:%d" % (lan_test, args.port)
    if remote and project is None:
        raise SystemExit("reliontree: --remote needs a project (run it inside one or pass the folder); the folder picker is off in remote mode")
    gone = ("/open-3d", "/settings", "/settings-check")

    class Handler(BaseHTTPRequestHandler):
        def end_headers(self):
            self.send_header("Referrer-Policy", "no-referrer")     # the login code must not travel in a Referer header
            super().end_headers()

        def _own_origin(self):
            origin = self.headers.get("Origin")
            return (self.headers.get("Host", "") in own_hosts
                    and (origin is None or origin in ["http://" + h for h in own_hosts] + ["https://" + h for h in own_hosts if remote and h == remote]))

        def _authorized(self, token):
            return self._own_origin() and secrets.compare_digest(str(token or ""), page_token)

        def _logged_in(self):
            jar = SimpleCookie(self.headers.get("Cookie", ""))
            return cookie_name in jar and secrets.compare_digest(jar[cookie_name].value, page_token)

        def _login(self):
            """True when the request may proceed. A valid `?k=` code is traded for the cookie and the URL is redirected without it."""
            parts = urlsplit(self.path)
            pairs = parse_qsl(parts.query, keep_blank_values=True)
            key = next((v for k, v in pairs if k == "k"), None)
            if key in codes and (not isinstance(codes[key], float) or codes[key] > time.time()):     # float = expiry time
                if codes[key] is True:
                    codes.pop(key, None)
                self.send_response(302)
                extra = ""
                if remote:      # 30 days, but the token changes at every start, so a restart ends every login
                    extra = "; Max-Age=2592000" + ("; Secure" if ":" not in remote and self.headers.get("Host", "") == remote else "")   # Secure: only over the https name
                self.send_header("Set-Cookie", "%s=%s; Path=/; HttpOnly; SameSite=Strict%s" % (cookie_name, page_token, extra))
                self.send_header("Location", parts.path + ("?" + urlencode([(k, v) for k, v in pairs if k != "k"]) if len(pairs) > 1 else ""))
                self.end_headers()
                return False
            if self._logged_in():
                return True
            self._text("forbidden: open the address that 'reliontree watch' printed (it carries the login code)", 403)
            return False

        def _deny(self):
            self._json({"error": "forbidden (open this page from the reliontree server itself)"}, status=403)

        def do_POST(self):
            try:
                if not self._own_origin() or not self._logged_in():
                    self._deny()
                    return
                if remote or urlsplit(self.path).path != "/settings":
                    self._json({"error": "not found"}, status=404)
                    return
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 20000 or "application/json" not in self.headers.get("Content-Type", ""):
                    self._json({"error": "expected a small JSON body"}, status=400)
                    return
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(body, dict) or not self._authorized(body.get("t")):
                    self._deny()
                    return
                try:
                    chimerax_bridge.save_settings(body)
                except ValueError as exc:
                    self._json({"error": str(exc)})
                    return
                self._json(chimerax_bridge.describe())
            except (ValueError, OSError) as exc:
                self._json({"error": str(exc)})

        def do_GET(self):
            try:
                if not self._own_origin():      # every route: blocks DNS rebinding and cross-site requests
                    self._deny()
                    return
                if not self._login():
                    return
                query = parse_qs(urlsplit(self.path).query)
                error = None
                route = urlsplit(self.path).path
                if remote and (route in gone or "open" in query or "browse" in query):
                    self._text("not found: %s" % route, 404)    # remote mode is read-only: these routes do not exist
                    return
                if route == "/phone":
                    # QR code for the phone, only in --lan-test and only for a browser on this computer itself
                    if not (lan_test and self.client_address[0] in ("127.0.0.1", lan_test)):
                        self._text("not found: %s" % route, 404)
                        return
                    addr = "http://%s/?k=%s" % (remote, server.login_url(ttl=300).split("k=")[1])    # valid for 5 minutes: iOS may load a scanned link twice, a single-use code would fail the second time
                    frag = ("%s<div class=qrtxt><p><b>Scan with your phone</b></p>"
                            "<p style='color:#6b7280;font-size:10px' title='Same Wi-Fi only, plain http, read-only. The link holds a private key: do not share the QR code.'>Same Wi-Fi only. Private key inside, do not share.</p></div>" % qr.svg(addr, scale=4).replace('width="', 'data-w="', 1))
                    body = (frag if "frag" in query else "<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'><title>reliontree on the phone</title>"
                            "<body style='font-family:sans-serif;text-align:center;margin:2em auto;max-width:300px'>%s" % frag).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if route not in ("/", "/open-3d", "/settings", "/settings-check", "/class-thumbs", "/overlap", "/orientation", "/view3d", "/volume", "/render", "/view3d-state"):
                    self._text("not found: %s" % route, 404)
                    return
                if ("open" in query or "browse" in query) and not self._authorized(query.get("t", [""])[0]):
                    self._deny()                # these switch the project / list directories: page links carry the token
                    return
                if "open" in query:
                    candidate = Path(query["open"][0]).resolve()
                    if (candidate / "default_pipeline.star").is_file():
                        state["project"] = candidate
                    else:
                        error = "not a RELION project (no default_pipeline.star): %s" % candidate
                    self.send_response(302)
                    self.send_header("Location", "/")
                    self.end_headers()
                    return

                if route in ("/open-3d", "/settings", "/settings-check"):
                    if not self._authorized(query.get("t", [""])[0]):
                        self._deny()
                        return
                    if route == "/settings":
                        self._json(chimerax_bridge.describe())
                    elif route == "/settings-check":
                        ok, text = chimerax_bridge.check_settings()
                        self._json({"ok": ok, "text": text})
                    elif state["project"] is not None:
                        self._json(_open_3d(query, state["project"]))
                    return
                if route in ("/view3d", "/volume", "/render", "/view3d-state"):
                    if not self._authorized(query.get("t", [""])[0]) or state["project"] is None:
                        self._deny()
                        return
                    try:
                        if route == "/volume":
                            body, ctype, enc = _volume(query, state["project"]), "application/octet-stream", "gzip"
                        elif route == "/render":
                            body, ctype, enc = _render_png(query, state["project"]), "image/png", None
                        elif route == "/view3d-state":      # the page tells `reliontree render` how it ended: ready / nogl / failed
                            server.view_state = re.sub(r"[^\w .:,/\-]", "", query.get("s", [""])[0])[:200]
                            body, ctype, enc = b"ok", "text/plain", None
                        else:
                            job, names, mask, color = _view_request(query, state["project"])
                            body = render_view3d(job, names, page_token, mask=mask, color=color,
                                                 render=os.environ.get("RELIONTREE_RENDER", "auto")).encode("utf-8")
                            ctype, enc = "text/html; charset=utf-8", None
                    except ValueError as exc:
                        self._json({"error": str(exc)}, status=400)
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", ctype)
                    if enc:
                        self.send_header("Content-Encoding", enc)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if route in ("/class-thumbs", "/overlap", "/orientation") and state["project"] is not None:
                    self._json(_api(route, query, state["project"]))
                    return

                if state["project"] is None:
                    browse_dir = Path(query.get("browse", [str(Path.cwd())])[0])
                    body = _render_picker_page(browse_dir, error, page_token).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return

                browse_dir = Path(query.get("browse", [str(state["project"])])[0])
                # `?job=` (blank clears it) lets the page itself pick a job and
                # rebuild the tree scoped to just its upstream lineage — the
                # same "Show Job Tree from here" idea as InstantMap's picker,
                # just a link instead of a Qt dialog.
                selected_job = query["job"][0] if "job" in query else args.job
                selected_job = selected_job or None
                max_hops = args.max_hops
                if query.get("max_hops", [""])[0]:
                    try:
                        max_hops = int(query["max_hops"][0])
                        if max_hops < 1:
                            raise ValueError
                    except ValueError:
                        self._text("bad max_hops %r: use a positive integer (leave it out for the whole lineage)" % query["max_hops"][0], 400)
                        return
                try:
                    tree = build_tree(state["project"], selected=selected_job, max_hops=max_hops)
                except ValueError:
                    # stale ?job= from before a directory switch, or a typo'd
                    # job id — fall back to the full tree rather than 500ing.
                    selected_job = None
                    tree = build_tree(state["project"], selected=None, max_hops=None)
                browse_html = None if remote else _render_browse_panel(browse_dir, state["project"], error,
                                                     start_open=("browse" in query or "open" in query), token=page_token)
                page = render_html(tree, title=str(state["project"]), token=page_token,
                                    refresh_seconds=args.interval, browse_html=browse_html,
                                    selected_job=selected_job, interactive=True, remote=bool(remote),
                                    phone_link=bool(lan_test and self.client_address[0] in ("127.0.0.1", lan_test)))
                body = page.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except Exception as exc:
                self.send_response(500)
                self.end_headers()
                self.wfile.write(str(exc).encode("utf-8"))

        def _text(self, message, status):
            body = message.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, payload, status=None):
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status or (200 if "error" not in payload else 400))
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *a):
            pass  # keep stdout clean; errors still surface via the page

    server = ThreadingHTTPServer((lan_test or "127.0.0.1", args.port), Handler)
    port = server.server_address[1]     # the real one: --port 0 lets the system pick
    cookie_name = "reliontree_%d" % port
    own_hosts = ("127.0.0.1:%d" % port, "localhost:%d" % port) + ((remote,) if remote else ())
    server.page_token, server.view_state = page_token, ""

    def login_url(once=False, ttl=None):
        code = secrets.token_urlsafe(16)
        codes[code] = (time.time() + ttl) if ttl else once    # ttl: usable again and again until it runs out (a phone may load a link twice)
        return "http://127.0.0.1:%d/?k=%s" % (port, code)
    server.login_url = login_url
    return server, "http://127.0.0.1:%d/" % port


def cmd_render(args):
    """Headless-Chrome PNGs of the 3D view (no display needed). Server + browser live only for this call."""
    import socket
    from . import relion_render as rr
    project = _project(args)
    chrome = rr.find_chrome(args.chrome)
    if not chrome:
        raise ValueError("no Chrome/Chromium found (looked on PATH and in /Applications); pass --chrome PATH. "
                         "Nothing was rendered. Tip: google-chrome, chromium or a conda 'chromium' package all work.")
    if args.level != "auto":
        float(args.level)       # ValueError -> exit 2
    jobs = [j.rstrip("/") for j in (args.job or [])] or rr.default_jobs(project)
    if not jobs:
        raise ValueError("no job with a map to render in %s" % project)
    mode = args.render if args.render != "auto" else os.environ.get("RELIONTREE_RENDER", "auto")
    mode = mode if mode in ("auto", "gpu", "soft") else "auto"
    out_dir = Path(args.out) if args.out else project / rr.RENDER_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    angles = [(args.rx, (args.ry + 360.0 * i / args.turntable) % 360) for i in range(args.turntable)] if args.turntable > 1 else [(args.rx, args.ry)]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    bg = start_background(project, port=port)
    done = skipped = failed = 0
    try:
        token = bg.server.page_token
        for job in jobs:
            if not _JOB_ID.fullmatch(job):
                print("skip %s: not a job id" % job, file=sys.stderr)
                failed += 1
                continue
            files = rr.job_files(project, job)
            if not files:
                print("skip %s: no map" % job, file=sys.stderr)
                failed += 1
                continue
            cols, rows = rr.tile_shape(len(files))
            for rx, ry in angles:
                out = out_dir / rr.out_name(job, files, rx, ry, args.size, args.level)
                if not args.force and rr.is_fresh(out, project, job, files):
                    skipped += 1
                    continue
                ok = False
                for soft in ([False, True] if mode == "auto" else [mode == "soft"]):
                    bg.server.view_state = ""
                    url = rr.view_url(bg.url, token, bg.server.login_url(once=True).split("k=")[1], job, files, rx, ry, args.level, "soft" if soft else ("gpu" if mode == "gpu" else "auto"))
                    ok = rr.shoot(chrome, url, out, args.size * cols, args.size * rows, soft)
                    ok = ok and bg.server.view_state.startswith("ready")
                    if ok:
                        break
                    out.unlink(missing_ok=True)
                if ok:
                    done += 1
                    print("wrote %s  (%s)" % (out, bg.server.view_state[:60]))
                else:
                    failed += 1
                    print("failed: %s (page said %r)" % (job, bg.server.view_state), file=sys.stderr)
    finally:
        bg.stop()
    print("render: %d written, %d up to date, %d failed -> %s" % (done, skipped, failed, out_dir))
    if failed and not done and not skipped:
        sys.exit(1)


def _private_ip(value):
    import ipaddress
    try:
        ip = ipaddress.IPv4Address(value)
    except ValueError:
        raise argparse.ArgumentTypeError("%r is not an IPv4 address (example: 192.168.178.20, see System Settings > Wi-Fi > Details)" % value)
    if not ip.is_private or ip.is_unspecified:
        raise argparse.ArgumentTypeError("%s is not a private home-network address" % value)
    return value


def _remote_host(value):
    if not re.fullmatch(r"[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?(:\d{1,5})?", value) or value.startswith(("127.", "0.0.0.0")):
        raise argparse.ArgumentTypeError("%r is not a hostname (example: my-mac.tailnet.ts.net)" % value)
    return value.lower()


def _print_qr(address):
    """Scan it with the phone camera: the same address as the line above."""
    from . import qr
    try:
        print("\n" + qr.terminal(address) + "\n(scan with the phone camera)", flush=True)
    except ValueError:      # an address longer than a small QR code: the printed line still works
        pass


def cmd_watch(args):
    server, url = make_server(args)
    url = server.login_url()
    remote = getattr(args, "remote", None)
    if getattr(args, "lan_test", None):
        code = url.split("k=")[1]
        print("\nreliontree phone test (read-only, plain http, same Wi-Fi only)\n", flush=True)
        print("  1. On THIS computer open:   http://%s/?k=%s" % (remote, code), flush=True)
        print("  2. Scan the QR code in the page (top right) with the phone camera.", flush=True)
        print("\n  Stop with Ctrl-C. A new login code is made at every start; do not share it.", flush=True)
        print("  The connection is not encrypted: use it for a short test at home, with public data only.\n", flush=True)
        args.no_open = True
    elif remote:
        port = server.server_address[1]
        scheme = "http" if ":" in remote else "https"
        print("reliontree watch --remote (read-only): %s://%s/?k=%s" % (scheme, remote, url.split("k=")[1]), flush=True)
        print("1. publish it inside your private network:  tailscale serve --bg http://127.0.0.1:%d" % port, flush=True)
        print("   or, without Tailscale, on the device:  ssh -L %d:127.0.0.1:%d <this-host>  and open  http://localhost:%d/?k=%s" % (port, port, port, url.split("k=")[1]), flush=True)
        print("   never use 'tailscale funnel': it would make the page public. A new login code is made at every start.", flush=True)
        _print_qr("%s://%s/?k=%s" % (scheme, remote, url.split("k=")[1]))
        args.no_open = True
    else:
        print("reliontree watch: %s (refreshing every %ds, Ctrl-C to stop)" % (url, args.interval), flush=True)
    if remote and sys.platform == "darwin":
        # A locked screen does not stop the server, but an idle Mac going to sleep does: hold it awake as long as this process lives.
        try:
            import subprocess
            subprocess.Popen(["caffeinate", "-i", "-s", "-w", str(os.getpid())])
            print("  This Mac stays awake while reliontree runs (a locked screen is fine; closing the lid is not).\n", flush=True)
        except OSError:
            pass
    if os.environ.get("SSH_CONNECTION"):    # on a login node: the command for the laptop that forwards the port
        host = os.environ.get("HOSTNAME") or "<this-host>"
        print("on your own computer:  ssh -L %d:127.0.0.1:%d %s   then open the address above in its browser" % (server.server_address[1], server.server_address[1], host), flush=True)
    if not args.no_open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()


class BackgroundServer:
    """The live view served from a thread of the calling process (no subprocess, no PATH lookup). `stop()` frees the port."""

    def __init__(self, server, url):
        import threading
        self.server, self.url = server, url
        self.thread = threading.Thread(target=server.serve_forever, name="reliontree-view", daemon=True)
        self.thread.start()

    def alive(self):
        return self.thread.is_alive()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)


def start_background(project, port=8710, interval=10):
    """Start the read-only live view of one RELION project in a background thread and return a BackgroundServer.
    Raises OSError if the port is busy and ValueError if `project` has no default_pipeline.star."""
    project = Path(project)
    if not (project / "default_pipeline.star").is_file():
        raise ValueError("not a RELION project (no default_pipeline.star): %s" % project)
    args = argparse.Namespace(project=str(project), job=None, max_hops=None, port=int(port), interval=interval, no_open=True)
    return BackgroundServer(*make_server(args))


def _default(project=None):
    """No subcommand: zero-config path — use `project` if given (`reliontree
    /path/to/project`), else auto-detect from cwd, else start anyway with
    the bare directory-picker start screen — and open the live `watch` view
    (browsing/switching directories, picking a job to scope the tree to,
    and auto-refresh all need the local stdlib server; a static file can't
    do any of that). Use `reliontree tree --format html -o tree.html` for
    the old dependency-free single-file export (e.g. to hand off from a
    login node with no browser/port available there)."""
    args = argparse.Namespace(
        project=project, job=None, max_hops=None,
        port=int(os.environ.get("RELIONTREE_PORT", 8710)), interval=10, no_open=False,
    )
    cmd_watch(args)


def _build_parser():
    p = argparse.ArgumentParser(
        prog="reliontree",
        description=__doc__.split("\n\n")[0],
        epilog=(
            "examples:\n"
            "  reliontree                     zero-config: detect + open the live view\n"
            "  reliontree /path/to/project    same, pointed at an explicit directory\n"
            "  reliontree tree . --format json\n"
            "  reliontree watch . --port 8710"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    from . import __version__
    p.add_argument("--version", action="version", version="reliontree " + __version__)
    sub = p.add_subparsers(dest="cmd")

    def common(sp):
        sp.add_argument("project", nargs="?", help="RELION project directory (default: auto-detect from cwd)")
        sp.add_argument("--job", help="restrict to this job's upstream lineage, e.g. Class3D/job012")
        sp.add_argument("--max-hops", type=_positive_int, default=None, help="limit upstream depth from --job (positive; omit for the whole lineage)")
        sp.add_argument("-o", "--out", help="output file (default: stdout, or tree.html for --format html)")

    sp = sub.add_parser("tree", help="job lineage as text/svg/html/json, or a provenance record")
    common(sp)
    sp.add_argument("--format", choices=["text", "svg", "html", "json", "record"], default="text")
    sp.set_defaults(func=cmd_tree)

    sp = sub.add_parser("table", help="job lineage as a CSV/Markdown table")
    common(sp)
    sp.add_argument("--format", choices=["csv", "md"], default="csv")
    sp.set_defaults(func=cmd_table)

    sp = sub.add_parser("methods", help="draft methods-section paragraph")
    common(sp)
    sp.set_defaults(func=cmd_methods)

    sp = sub.add_parser("diff", help="compare 2+ jobs' recorded options (changed/varying vs. unchanged/constant)")
    sp.add_argument("project", nargs="?", help="RELION project directory (default: auto-detect from cwd)")
    sp.add_argument("--job", action="append", required=True,
                     help="a job to compare, e.g. --job Refine3D/job039 --job Refine3D/job042 (repeat for 3+)")
    sp.add_argument("--format", choices=["text", "json"], default="text")
    sp.add_argument("-o", "--out", help="output file (default: stdout)")
    sp.set_defaults(func=cmd_diff)

    sp = sub.add_parser("compare", help="2+ jobs side by side: resolution/particles/maps, changed options, class overlap (the compare view, in the shell)")
    sp.add_argument("project", nargs="?", help="RELION project directory (default: auto-detect from cwd)")
    sp.add_argument("--job", action="append", required=True, help="a job to compare; repeat for 3 or more")
    sp.add_argument("--format", choices=["text", "json"], default="text")
    sp.add_argument("-o", "--out", help="output file (default: stdout)")
    sp.set_defaults(func=cmd_compare)

    sp = sub.add_parser("maps", help="the maps (and .bild files) a job holds, grouped as the 3D buttons do")
    sp.add_argument("project", nargs="?", help="RELION project directory (default: auto-detect from cwd)")
    sp.add_argument("--job", required=True, help="e.g. Refine3D/job042")
    sp.add_argument("--format", choices=["text", "json"], default="text")
    sp.add_argument("-o", "--out", help="output file (default: stdout)")
    sp.set_defaults(func=cmd_maps)

    sp = sub.add_parser("open", help="open a job's maps in ChimeraX (one window; starts it if needed), optionally with a FigureStyle template")
    sp.add_argument("project", nargs="?", help="RELION project directory (default: auto-detect from cwd)")
    sp.add_argument("--job", required=True, help="e.g. Refine3D/job042")
    sp.add_argument("--map", help="part of a map entry's label, e.g. mask, half, post (see `reliontree maps`)")
    sp.add_argument("--no-tile", action="store_true", help="do not tile several maps side by side")
    sp.add_argument("--template", help="FigureStyle template to apply (default: the setting)")
    sp.set_defaults(func=cmd_open)

    sp = sub.add_parser("settings", help="show or set how ChimeraX is started (command, 'run first' snippet such as module load, FigureStyle template)")
    sp.add_argument("--chimerax", help="ChimeraX command (one line)")
    sp.add_argument("--run-first", help="shell snippet run before ChimeraX, e.g. 'module load chimerax'")
    sp.add_argument("--template", help="FigureStyle template name (empty string = none)")
    sp.add_argument("--check", action="store_true", help="run the snippet and `ChimeraX --version` (up to 60 s)")
    sp.set_defaults(func=cmd_settings)

    sp = sub.add_parser("analyze", help="run the optional relion-origin checks and show the findings as pills on the job cards")
    sp.add_argument("project", nargs="?", help="RELION project directory (default: auto-detect from cwd)")
    sp.set_defaults(func=cmd_analyze)

    sp = sub.add_parser("plan", help="plan.json -> new jobs: dry run by default, --apply registers them as Scheduled (runs nothing)")
    sp.add_argument("plan", help="plan file (JSON)")
    sp.add_argument("project", nargs="?", help="RELION project directory (default: auto-detect from cwd)")
    sp.add_argument("--apply", action="store_true", help="register via relion_pipeliner --addJobFromStar")
    sp.set_defaults(func=cmd_plan)

    sp = sub.add_parser("overlap", help="particle overlap matrix between two classification jobs")
    sp.add_argument("project", nargs="?", help="RELION project directory (default: auto-detect from cwd)")
    sp.add_argument("job_a", help="e.g. Class3D/job010")
    sp.add_argument("job_b", help="e.g. Class3D/job015")
    sp.add_argument("--format", choices=["text", "json"], default="text")
    sp.add_argument("-o", "--out", help="output file (default: stdout)")
    sp.set_defaults(func=cmd_overlap)

    sp = sub.add_parser("why", help="why does this job exist: parent(s), siblings, and what changed from the parent")
    sp.add_argument("project", nargs="?", help="RELION project directory (default: auto-detect from cwd)")
    sp.add_argument("--job", required=True, help="the job to explain, e.g. Refine3D/job042")
    sp.add_argument("--format", choices=["text", "json"], default="text")
    sp.add_argument("-o", "--out", help="output file (default: stdout)")
    sp.set_defaults(func=cmd_why)

    sp = sub.add_parser("orphans", help="job folders that default_pipeline.star does not list (jobs run by hand)")
    sp.add_argument("project", nargs="?", help="RELION project directory (default: auto-detect from cwd)")
    sp.add_argument("--format", choices=["text", "json"], default="text")
    sp.set_defaults(func=cmd_orphans)

    sp = sub.add_parser("watch", help="live-refreshing local view (stdlib http.server, no Flask/Streamlit)")
    sp.add_argument("project", nargs="?", help="RELION project directory (default: auto-detect from cwd)")
    sp.add_argument("--job", help="restrict to this job's upstream lineage")
    sp.add_argument("--max-hops", type=_positive_int, default=None)
    sp.add_argument("--port", type=int, default=8710)
    sp.add_argument("--interval", type=int, default=10, help="browser auto-refresh interval in seconds")
    sp.add_argument("--no-open", action="store_true", help="don't auto-open the browser")
    sp.add_argument("--lan-test", metavar="WIFI_IP", type=_private_ip,
                    help="TEST ONLY: read-only view on your home Wi-Fi without encryption, listening only on this address of your computer (like --remote)")
    sp.add_argument("--remote", metavar="HOSTNAME", type=_remote_host,
                    help="read-only mode for a phone or tablet: also accept this one hostname (e.g. my-mac.tailnet.ts.net), settings, ChimeraX and folder browsing are switched off")
    sp.set_defaults(func=cmd_watch)

    sp = sub.add_parser("render", help="headless Chrome PNGs of the 3D view of jobs' main maps (no display needed; works in a batch script)")
    sp.add_argument("project", nargs="?", help="RELION project directory (default: auto-detect from cwd)")
    sp.add_argument("--job", action="append", help="job id such as Refine3D/job012 (repeatable; default: every job with a main map)")
    sp.add_argument("--out", help="output directory (default: <project>/.reliontree/renders)")
    sp.add_argument("--chrome", help="Chrome/Chromium executable (default: look on PATH and in /Applications)")
    sp.add_argument("--render", choices=("auto", "gpu", "soft"), default="auto", help="auto: GPU first, software (SwiftShader) if WebGL fails")
    sp.add_argument("--size", type=_positive_int, default=800, help="pixels per map tile (default 800)")
    sp.add_argument("--rx", type=float, default=0.0, help="start rotation about x in degrees")
    sp.add_argument("--ry", type=float, default=0.0, help="start rotation about y in degrees")
    sp.add_argument("--level", default="auto", help="surface level in map units, or auto")
    sp.add_argument("--turntable", type=int, default=0, metavar="N", help="N pictures around the y axis, starting at --ry")
    sp.add_argument("--force", action="store_true", help="redraw even if the PNG is newer than the maps")
    sp.set_defaults(func=cmd_render)

    sp = sub.add_parser("mcp", help="read-only MCP server (stdio) over a RELION project, for AI assistants")
    sp.add_argument("project", nargs="?", help="RELION project directory (default: auto-detect from cwd)")
    sp.set_defaults(func=cmd_mcp)

    sp = sub.add_parser("listener-path", help="print the path of the ChimeraX listener script (use: runscript <path> in a running ChimeraX)")
    sp.set_defaults(func=lambda args: print(chimerax_bridge.LISTENER_SCRIPT))

    p.subcommand_names = frozenset(sub.choices)
    return p


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    p = _build_parser()
    subcommands = p.subcommand_names   # read from the parser: a hand-kept list drifted (plan, analyze never worked)

    # `reliontree /path/to/project` (no subcommand) — the same zero-config
    # `watch` view as bare `reliontree`, just pointed at an explicit
    # directory instead of auto-detecting from cwd. argparse's subparsers
    # can't cleanly accept "either a subcommand name or a bare path" as the
    # first token, so it's sniffed here instead of fighting argparse for it.
    if argv and argv[0] not in subcommands and not argv[0].startswith("-"):
        if not Path(argv[0]).exists():
            print("reliontree: %r is neither a command nor an existing directory (commands: %s)" % (argv[0], ", ".join(sorted(subcommands))),
                  file=sys.stderr)
            sys.exit(2)
        _default(project=argv[0])
        return

    args = p.parse_args(argv)
    try:
        if args.cmd is None:
            # zero-config: `reliontree` with no arguments at all
            _default()
        else:
            args.func(args)
    except ProjectNotFoundError as exc:
        print("reliontree: %s" % exc, file=sys.stderr)
        sys.exit(1)
    except (ValueError, OSError) as exc:
        print("reliontree: %s" % exc, file=sys.stderr)
        if getattr(exc, "errno", None) == 48:     # EADDRINUSE: another reliontree (or program) holds the port
            print("this port is taken, probably by another reliontree: pick a different one with --port <number> (each run has its own login code)", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
