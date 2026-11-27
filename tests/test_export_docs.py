"""The docs export: everything the app teaches, in one Markdown file."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_export_has_every_stage_check_and_no_leftover_html(tmp_path):
    out = tmp_path / "docs.md"
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    subprocess.run([sys.executable, os.path.join(ROOT, "tools", "export_docs.py"), "--out",
                    str(out)], check=True, env=env, capture_output=True)
    text = out.read_text(encoding="utf-8")
    for n, stage in enumerate(["Truck", "Skin", "Name it", "Paint", "Icons", "Build"], 1):
        assert f"## Stage {n}: {stage}" in text
    assert text.count("**Professor Brower's lesson:**") == 9
    assert "### Decision: What finish?" in text and "**Plain (airbrush)**" in text
    assert "<b>" not in text and "</" not in text
    assert "Not an official SCS Software product." in text
    assert "## Changelog" in text and "#### Getting started" not in text
