import importlib.util
import json
import re
from pathlib import Path

import pytest

from reliontree.cli import main

LABPROV = Path(__file__).resolve().parents[2] / "LaBook" / "backend" / "labprov" / "core.py"


def test_record_export_has_no_absolute_paths_and_validates(tmp_path):
    (tmp_path / "default_pipeline.star").write_text(
        "data_pipeline_processes\n\nloop_\n_rlnPipeLineProcessName\n_rlnPipeLineProcessAlias\n"
        "_rlnPipeLineProcessTypeLabel\n_rlnPipeLineProcessStatusLabel\n"
        "Import/job001/ None relion.import Succeeded\n\n"
        "data_pipeline_output_edges\n\nloop_\n_rlnPipeLineEdgeProcess\n_rlnPipeLineEdgeToNode\n"
        "Import/job001/ Import/job001/movies.star\n\n")
    job = tmp_path / "Import" / "job001"
    job.mkdir(parents=True)
    (job / "job.star").write_text(
        "data_joboptions_values\n\nloop_\n_rlnJobOptionVariable\n_rlnJobOptionValue\n"
        "fn_in %s/Movies/a.tif\nfn_gain '/far/away dir/gain.mrc'\nother_args '--scratch=/ssd/someone/tmp --j 4'\n"
        "qsub_extra1 someone@example.org\n\n" % tmp_path)
    out = tmp_path / "record.json"
    main(["tree", str(tmp_path), "--format", "record", "-o", str(out)])
    text = out.read_text()
    rec = json.loads(text)
    params = rec["activities"][0]["params"]
    assert params == {"fn_in": "Movies/a.tif", "fn_gain": "gain.mrc", "other_args": "--scratch=tmp --j 4"}
    assert rec["links"][0]["generated"] == ["file:Import/job001/movies.star"]
    assert str(tmp_path) not in text and not re.search(r'"/|=/', text)
    if not LABPROV.is_file():
        pytest.skip("LaBook is not checked out next to this repo")
    spec = importlib.util.spec_from_file_location("labprov_core", LABPROV)
    labprov = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(labprov)
    assert labprov.validate(rec) == []
