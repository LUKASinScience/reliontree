# Library and other tools

## Using reliontree as a library

Everything the CLI does is also a plain importable function — useful for a
notebook, a script, or another tool's pipeline:

```python
import reliontree

project = reliontree.find_project(".")        # or a specific path
tree = reliontree.build_tree(project)
html = reliontree.render_html(tree, title=str(project))

rows = reliontree.history_rows(
    reliontree.ordered_jobs(tree), tree["artifacts"], tree["parents"], tree["stats"],
)
csv_text = reliontree.rows_to_csv(rows)

# compare two jobs' options, or ask why a job exists relative to its parent
diff = reliontree.diff_options(tree["options"]["Refine3D/job039"], tree["options"]["Refine3D/job042"])
context = reliontree.job_context(tree, "Refine3D/job042")
```

`tree` is a plain dict — no custom classes to learn. The core keys are `layers`, `parents`, `artifacts`, `stats`, `options`
and `job_dirs`; around them: `alias`, `notes`, `classes`, `selection`, `latest`/`best`/`main`/`side` (the path to the latest
result), `masks`/`chips`, `annotations` and `experiment` (`{"type": "sta" | "spa" | "unknown", "evidence": ...}`).

## How reliontree fits alongside other RELION tools

[Follow_Relion_gracefully](https://github.com/dzyla/Follow_Relion_gracefully)
and [CNIO_Relion_Tools](https://github.com/cryoEM-CNIO/CNIO_Relion_Tools)
are Streamlit/Dash apps — a good fit when running a small web server and
reaching it from a browser is easy.
[himena-relion](https://github.com/hanjinliu/himena-relion) is a desktop
GUI, which makes sense when you want a full interactive workstation tool
with a display attached. reliontree targets a narrower situation those
aren't aimed at: an SSH-only cluster login node with no display and often
no spare port to open. Its default view is still live in a browser, just
via Python's own stdlib `http.server` bound to `127.0.0.1` — nothing to
install, no port beyond your own machine. When even that's not reachable,
`reliontree tree --format html -o tree.html` falls back to a single static
file instead.

Want to run `reliontree watch` as its own SLURM job instead of inside a GPU
allocation (it never needs a GPU, and shouldn't tie one up)? `contrib/slurm/`
in the repo has a minimal, CPU-only `sbatch` template and the SSH-tunnel
steps to reach it from your laptop.

Cluster provides software via `module load` instead of `pip install`?
`contrib/modules/` has an Lmod/Tcl modulefile — once an admin sets it up,
`module load reliontree` puts the exact same `reliontree` command (all the
same subcommands and options) on `PATH`.


## Desktop app (experimental)

`desktop/` holds a small [Tauri](https://v2.tauri.app) app that saves you the tunnel command: enter host, optional user
and port, and the project folder on the cluster. It runs
`ssh -L P:127.0.0.1:P host reliontree watch <project> --no-open --port P` with the system `ssh` (`BatchMode=yes`, so it
needs an ssh key or agent; it never asks for a password or 2FA code), picks another port if P is busy, and opens the
printed login address in its own window. Closing that window ends ssh and the server on the cluster. No Python on your
computer; `reliontree` must be installed on the cluster. Windows needs the OpenSSH client (Settings > Optional features).
**Local folder** mode opens a RELION project on your own computer (or a mounted share) without Python: the app ships
reliontree frozen with PyInstaller as a sidecar and runs `reliontree watch --no-open --port P <folder>` itself; closing
the window stops it. On Windows the ChimeraX buttons cannot start ChimeraX (that goes through `bash`); they say so, and
a ChimeraX where you ran the listener yourself (`runscript` of `reliontree listener-path`) still receives the maps.
Builds are unsigned (macOS Gatekeeper and Windows SmartScreen will warn); the `desktop.yml` workflow builds them.
Build locally: `pip install pyinstaller && bash scripts/build_sidecar.sh`, then `cd desktop && npm install && npx tauri build`
(tests: `cd desktop/src-tauri && cargo test`, which also needs the sidecar built first).

## Optional companion: relion-origin

reliontree works alone. If [relion-origin](https://github.com/LUKASinScience/relion-origin) is installed too, `reliontree analyze`
runs its per-particle checks (orientation gaps on the viewing sphere, classes that mix more than chance) and the findings
appear as pills on the job cards. relion-origin is imported by that one command only; everything else here never touches it.

```bash
pip install "git+https://github.com/LUKASinScience/relion-origin"     # numpy, pandas, starfile; brings reliontree along
reliontree analyze /path/to/project                                    # writes <project>/.reliontree/annotations/relion-origin.json
```

## Notes from other tools (annotations)

Other tools can attach short notes to jobs, shown as coloured pills on the job
card, a ⚑ in the sidebar and a "Notes from tools" section in the job panel.
The contract is only a file, so reliontree stays dependency-free and any tool
can write it:

```
<project>/.reliontree/annotations/<tool>.json
{"Class3D/job004": [{"label": "views: 52% of sphere sparse", "level": "warn", "detail": "..."}]}
```

`level` is `good`, `warn`, `bad` or `info`. One file per tool, so writers never
overwrite each other; malformed entries are ignored and text is length-capped.
Any script can write such a file. Two companion tools of the same author do (relion-origin: per-particle QC and
orientation gaps; relion-copilot: next-step proposals); relion-origin is [on GitHub](https://github.com/LUKASinScience/relion-origin), relion-copilot is not public. reliontree does not need either:
it has no dependencies, never imports them, and shows what it finds on its own (project type, orientation globe)
without them.

## Other tools

reliontree is standalone. [LaBook](https://github.com/LUKASinScience/LaBook) can read the same RELION project folders (its [Provenance tab](https://lukasinscience.github.io/LaBook/guide/lab-memory-provenance/) drafts a Methods paragraph and exports a JSON record). The two tools do not exchange data; reliontree is the interactive view, LaBook the notebook. [relion-origin](https://github.com/LUKASinScience/relion-origin) is a QC tool for RELION particle sets and depends on reliontree.
