<div align="center">

<img src="https://raw.githubusercontent.com/LUKASinScience/reliontree/main/docs/assets/logo.svg" alt="reliontree logo" width="96">

<h1>reliontree</h1>

One job, one cheese, one relentless mouse. Welcome to reliontree — the map of the hunt.

[![Tests](https://github.com/LUKASinScience/reliontree/actions/workflows/tests.yml/badge.svg)](https://github.com/LUKASinScience/reliontree/actions/workflows/tests.yml)
![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-blue)
[![License: AGPL-3.0-or-later](https://img.shields.io/badge/License-AGPL--3.0--or--later-green)](https://github.com/LUKASinScience/reliontree/blob/main/LICENSE)

[![Open the guide](https://img.shields.io/badge/%F0%9F%93%96_Open_the_guide-2563eb?style=for-the-badge)](https://lukasinscience.github.io/reliontree/)

</div>

![the mouse's hunting journey across a job tree](https://raw.githubusercontent.com/LUKASinScience/reliontree/main/docs/assets/mouse-hunt.gif)

**See your whole RELION project as a job tree in the browser.**

- **Find your way:** every job as a card with map thumbnails, class averages and convergence, and the path that led to a result
- **Compare:** changed parameters, resolution, maps and particle overlap between jobs
- **Write it up:** a draft methods paragraph and a job table from what was really run

Runs on a workstation, an HPC login node (no X11, no root) or a cloud VM. No ChimeraX needed, no further dependencies.

## Install and start

Not on PyPI yet, so run it straight from GitHub, from inside a RELION project directory:

```bash
uvx --from git+https://github.com/LUKASinScience/reliontree reliontree
```

It finds `default_pipeline.star` and opens a live view in your browser. No `uv`? Install it with
`pip install "git+https://github.com/LUKASinScience/reliontree"` (Python 3.9 or newer) and run `reliontree`.

On a cluster, forward the port with SSH and open the address `reliontree` prints. It carries a login code (`?k=...`),
so other users on a shared node get a 403.

## Commands

```bash
reliontree                                        # live view
reliontree tree . --job Class3D/job012            # how this job came to be
reliontree diff --job Refine3D/job039 --job Refine3D/job042   # what changed
reliontree methods .                              # draft methods paragraph
reliontree tree . --format html -o tree.html      # one static file, no server
```

## On a phone or tablet

reliontree runs in the browser of a phone or tablet as a read-only view; the computer keeps running it.

```bash
reliontree watch . --remote <hostname>              # private connection (Tailscale or SSH tunnel), prints a QR code
reliontree watch . --port 8922 --lan-test <wifi-ip> # short test on the home Wi-Fi, QR code in the page
```

The phone gets a job list with iteration, resolution and state, the job tree with touch pan and zoom, and the built-in
3D viewer. ChimeraX buttons, settings and the project browser are not there.

<table>
<tr>
<td width="50%"><img src="https://raw.githubusercontent.com/LUKASinScience/reliontree/main/docs/assets/screenshot-phone-jobs.png" alt="Job list on a phone"></td>
<td width="50%"><img src="https://raw.githubusercontent.com/LUKASinScience/reliontree/main/docs/assets/screenshot-phone-tree.png" alt="Job tree on a phone"></td>
</tr>
</table>

Details:
[Phone and tablet](https://lukasinscience.github.io/reliontree/phone/).

## More in the guide

| Topic | Page |
|---|---|
| All commands, options and exit codes | [Command reference](https://lukasinscience.github.io/reliontree/commands/) |
| Comparing jobs and classifications | [Comparing jobs](https://lukasinscience.github.io/reliontree/compare/) |
| Built-in 3D viewer and opening maps in ChimeraX | [ChimeraX and 3D](https://lukasinscience.github.io/reliontree/chimerax/) |
| Following a project from a phone or tablet (browser, read-only) | [Phone and tablet](https://lukasinscience.github.io/reliontree/phone/) |
| Scripts and AI assistants (read-only MCP server) | [Scripts and AI](https://lukasinscience.github.io/reliontree/ai/) |
| Python library, desktop app, SLURM and modules, notes from other tools | [Library and other tools](https://lukasinscience.github.io/reliontree/more/) |

<table>
<tr>
<td width="50%"><img src="https://raw.githubusercontent.com/LUKASinScience/reliontree/main/docs/assets/screenshot-tree.png" alt="Job tree view"></td>
<td width="50%"><img src="https://raw.githubusercontent.com/LUKASinScience/reliontree/main/docs/assets/screenshot-classes.png" alt="Class cards with projections and sections"></td>
</tr>
<tr>
<td width="50%"><img src="https://raw.githubusercontent.com/LUKASinScience/reliontree/main/docs/assets/screenshot-3d-viewer.png" alt="Built-in 3D viewer, four classes"></td>
<td width="50%"><img src="https://raw.githubusercontent.com/LUKASinScience/reliontree/main/docs/assets/screenshot-fsc.png" alt="FSC curves (synthetic example project)"></td>
</tr>
</table>

*Screenshots: RELION 5 tutorial data (β-galactosidase, JEOL CRYO ARM 200, recorded by T. Kato, N. Terahara and K. Namba,
Osaka University; full data set [EMPIAR-10204](https://www.ebi.ac.uk/empiar/EMPIAR-10204/), DOI
[10.6019/EMPIAR-10204](https://doi.org/10.6019/EMPIAR-10204), CC0) processed with
[RELION](https://relion.readthedocs.io) following its
[tutorial](https://relion.readthedocs.io/en/latest/SPA_tutorial/Introduction.html); only the precalculated results are shown.
The FSC plot is from a synthetic example project.
If you use RELION, please cite it as described on its website, e.g. Scheres SHW, *J. Struct. Biol.* 180, 519 (2012).*

<details>
<summary><b>Why "reliontree"</b></summary>

In relion, the mouse cursor hunts down exactly one piece of cheese per
job, chasing it all the way to the end. reliontree is about the whole
job tree: the mouse's full hunting journey across every job, in one run.

</details>

<details>
<summary><b>Origin</b></summary>

The pipeline-parsing and job-tree-diagram logic here started as the
Qt/ChimeraX-free core of the
[ChimeraX-InstantMap](https://github.com/LUKASinScience/ChimeraX-InstantMap)
plugin's RELION History tab — extracted into its own package since it
never needed ChimeraX to begin with. Homepage:
[github.com/LUKASinScience/ChimeraX-InstantMap](https://github.com/LUKASinScience/ChimeraX-InstantMap).

</details>

## Authors

- Lukas W. Bauer ([LUKASinScience](https://github.com/LUKASinScience)) — author
- Serhat Dönmez ([serhatdonmez98-cmd](https://github.com/serhatdonmez98-cmd)) — co-author;
  concept, screenshots for the README/docs
- Claude Code (Anthropic) — AI pair-programming assistant, wrote and
  reviewed a substantial part of this codebase alongside Lukas

## License

GNU Affero General Public License v3.0 (AGPL-3.0-or-later) — see
[LICENSE](LICENSE). ChimeraX-InstantMap itself stays MIT; both are the same
author's own code, so relicensing the part extracted here doesn't need
anyone else's sign-off. The practical effect of AGPL over plain GPL only
bites if someone runs `reliontree watch` as a shared network service for
other people — then those users must be offered the source, same as any
local modifications.

No third-party code is bundled or needed at run time (`dependencies = []`); the parts extracted from the author's own
ChimeraX-InstantMap plugin (MIT) are the same author's code. Formats and commands of RELION itself (GPL) are only read and
called, never copied.
