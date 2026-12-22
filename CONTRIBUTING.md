# Contributing

## Testing

**1. Automated tests** (fast, no RELION project needed):

```bash
python3 -m venv .venv && .venv/bin/pip install pytest
.venv/bin/python -m pytest tests/ -v
```

Builds a fake RELION project internally and checks `tree`/`table`/JSON/HTML
output and exit codes.

**2. Against a real RELION project:**

```bash
source .venv/bin/activate
pip install -e .                        # installs the `reliontree` command into this venv
cd /path/to/your/relion_project          # must contain default_pipeline.star
reliontree                               # zero-config: opens the live view (prints http://127.0.0.1:8710/?k=<login code>)
reliontree tree . --format text          # ASCII tree
reliontree tree . --format json | head -30
reliontree table . --format csv | head -5
reliontree methods .
reliontree tree . --format html -o tree.html   # old single-file static export
```

**3. Docs preview** (the Zensical guide):

```bash
pip install zensical
zensical serve
```

Opens `http://localhost:8000` with the built guide.
