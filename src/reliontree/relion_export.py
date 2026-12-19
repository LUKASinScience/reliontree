"""Turning a RELION job lineage into a plain table (CSV/Markdown) for a
methods section or supplementary material — independent of the Job Tree
diagram. Pure — no Qt/ChimeraX dependency."""

import csv
import datetime
import io
import re
from pathlib import Path

from .relion_pipeline import load_meta, load_pipeline

COLUMNS = ["job", "alias", "type", "state", "parents", "resolution_angstrom", "n_particles"]
HEADERS = ["Job", "Alias", "Type", "State", "Parent(s)", "Resolution (Å)", "Particles"]


def history_rows(ordered_jobs, job_artifacts, job_parents, job_stats, job_alias=None):
    """One plain dict per job, in `ordered_jobs`' order — easy to test and
    to feed to either table writer below."""
    rows = []
    for job_id in ordered_jobs:
        fam = job_id.split("/")[0]
        artifacts = job_artifacts.get(job_id) or {}
        stats = job_stats.get(job_id) or {}
        parents = sorted(job_parents.get(job_id, ()))
        rows.append({
            "job": job_id,
            "alias": (job_alias or {}).get(job_id, ""),
            "type": fam,
            "state": artifacts.get("state", "unknown"),
            "parents": ", ".join(parents),
            "resolution_angstrom": stats.get("resolution_angstrom"),
            "n_particles": stats.get("n_particles"),
        })
    return rows


def _cell(row, column):
    value = row.get(column)
    if value is None:
        return ""
    if column == "resolution_angstrom":
        return "%.1f" % value
    if column == "n_particles":
        return format(value, ",")
    return str(value)


def rows_to_csv(rows):
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(HEADERS)
    for row in rows:
        writer.writerow([_cell(row, c) for c in COLUMNS])
    return buf.getvalue()


def rows_to_markdown(rows):
    lines = [
        "| " + " | ".join(HEADERS) + " |",
        "|" + "|".join("---" for _ in HEADERS) + "|",
    ]
    for row in rows:
        lines.append("| " + " | ".join(_cell(row, c) for c in COLUMNS) + " |")
    return "\n".join(lines)


# an absolute or ~ path inside a longer option value; "Class3D/job012/x.mrc" does not match
_ABS = re.compile(r"(?<![\w.\-/])(?:~|/)[^\s\"'=,;:]*")


def _rel(value, root):
    """`value` without absolute paths: relative inside the project, else the file name only."""
    def one(path):
        try:
            return Path(path).relative_to(root).as_posix()
        except ValueError:
            return Path(path).name
    if value.startswith(("/", "~/")):   # a whole path, which may contain spaces
        return one(value)
    return _ABS.sub(lambda m: one(m.group(0)), value)


def _utc(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def provenance_record(project, tree, jobs):
    """The jobs as a "labprov" schema_version 1 record (opened by LaBook's Provenance tab). No absolute paths;
    queue settings (qsub*: account names, mail addresses) are left out."""
    project = Path(project)
    root = project.resolve()
    _, node_to_prod, proc_to_in = load_pipeline(project)
    meta = load_meta(project)
    entities, ids = {}, {}

    def entity(node):
        if node not in ids:
            label = path = _rel(node, root)
            n = 1
            while "file:" + label in entities:   # two outside files with the same name
                n += 1
                label = "%s~%d" % (path, n)
            ids[node] = "file:" + label
            entities[ids[node]] = {"id": ids[node], "path": label, "size": None, "sha256": None}
        return ids[node]

    activities, links = [], []
    for job in jobs:
        m = meta.get(job, {})
        act = {"id": "job:" + job, "type": job.split("/")[0], "type_label": m.get("type", ""),
               "status": tree["artifacts"][job]["state"], "software": "sw:relion@unknown",
               "params": {k: _rel(str(v), root) for k, v in tree["options"].get(job, {}).items()
                          if not k.lower().startswith("qsub")}}
        if tree["alias"].get(job):
            act["alias"] = tree["alias"][job]
        done = project / job / "RELION_JOB_EXIT_SUCCESS"
        if done.is_file():
            act["ended"] = _utc(done.stat().st_mtime)
        activities.append(act)
        links.append({"activity": act["id"],
                      "used": sorted({entity(n) for n in proc_to_in.get(job, ())}),
                      "generated": sorted({entity(n) for n, prods in node_to_prod.items() if job in prods})})
    return {"schema_version": 1, "kind": "labprov-record", "source": "reliontree",
            "created": _utc(datetime.datetime.now().timestamp()),
            "software": [{"id": "sw:relion@unknown", "name": "RELION", "version": None}],
            "entities": list(entities.values()), "activities": activities, "links": links}
