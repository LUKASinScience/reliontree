"""Mobile layout: viewport tag, job list first on small screens, touch gestures, smaller map cube on phones."""
from reliontree.relion_treebuild import build_tree
from reliontree.render_html import render_html
from reliontree.view3d_page import render_view3d

PIPELINE = """data_pipeline_general

_rlnPipeLineJobCounter 2

data_pipeline_processes

loop_
_rlnPipeLineProcessName #1
_rlnPipeLineProcessAlias #2
_rlnPipeLineProcessTypeLabel #3
_rlnPipeLineProcessStatusLabel #4
Import/job001/ None relion.importtomo Succeeded
"""


def test_page_has_mobile_layout(tmp_path):
    (tmp_path / "default_pipeline.star").write_text(PIPELINE)
    page = render_html(build_tree(tmp_path), title="t")
    assert 'name="viewport"' in page and "width=device-width" in page
    assert 'id="treeBtn"' in page and 'id="backBtn"' in page and "@media (max-width: 760px)" in page
    assert "touch-action: none" in page                       # the tree svg hands gestures to the pan/pinch code
    assert 'addEventListener("pointerdown"' in page and "pinch" in page
    assert 'addEventListener("mousedown"' not in page         # mouse-only panning is gone


def test_view3d_has_pinch_and_phone_detail():
    page = render_view3d("Refine3D/job001", ["a.mrc"], "tok")
    assert "pinch0" in page and "pointercancel" in page
    assert '<option>96</option>' in page and 'max-width:760px' in page
