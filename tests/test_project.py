"""Project files (.mtproj): save, open, and moving a project folder."""
import json
import os
import shutil

import pytest

from modtutor.core.paintjob import ColorMask, Metallic, PaintJobSpec
from modtutor.core.pictures import PictureView
from modtutor.core.project import (EXTENSION, ProjectError, load_project, save_project,
                                   spec_from_dict, spec_to_dict)


def make_spec(folder):
    skin = os.path.join(folder, "skin.png")
    open(skin, "wb").write(b"not really a png, only its path matters here")
    return PaintJobSpec(truck="peterbilt.389", cabins=["legacy.peterbilt.389.cabin"],
                        skin_png=skin, id="widewhite", name="Wide White Stripe",
                        author="Nerdy Pappy", base_color=(0.05, 0.55, 0.5),
                        mode="colormask", mask=ColorMask(green=(1.0, 0.0, 1.0), red_locked=True),
                        picture_view=PictureView(0.4, 0.3, 2.0))


def test_round_trip(tmp_path):
    spec = make_spec(str(tmp_path))
    path = str(tmp_path / f"wide{EXTENSION}")
    save_project(path, {"game": "ats", "source": "stock", "finish": "colormask"}, spec)
    meta, back, problems = load_project(path)
    assert problems == []
    assert meta == {"game": "ats", "source": "stock", "finish": "colormask"}
    assert back == spec
    assert isinstance(back.base_color, tuple) and isinstance(back.mask, ColorMask)
    assert isinstance(back.picture_view, PictureView) and back.picture_view.zoom == 2.0


def test_metallic_round_trip():
    spec = PaintJobSpec(truck="t", cabins=[], skin_png="", id="x", name="X",
                        metallic=Metallic(flake_uvscale=20.0))
    assert spec_from_dict(json.loads(json.dumps(spec_to_dict(spec)))) == spec


def test_plain_readable_json(tmp_path):
    spec = make_spec(str(tmp_path))
    path = str(tmp_path / f"wide{EXTENSION}")
    save_project(path, {"game": "ats"}, spec)
    data = json.loads(open(path).read())
    assert data["format"] == "mod-tutor-project" and data["version"] == 1
    assert data["files"]["skin_png"]["relative"] == "skin.png"


def test_moved_folder_finds_its_pictures(tmp_path):
    a = tmp_path / "a"
    a.mkdir()
    spec = make_spec(str(a))
    save_project(str(a / f"p{EXTENSION}"), {"game": "ats"}, spec)
    b = tmp_path / "b"
    shutil.move(str(a), str(b))
    _meta, back, problems = load_project(str(b / f"p{EXTENSION}"))
    assert problems == [] and back.skin_png == str(b / "skin.png")


def test_missing_picture_is_reported_not_fatal(tmp_path):
    spec = make_spec(str(tmp_path))
    path = str(tmp_path / f"p{EXTENSION}")
    save_project(path, {"game": "ats"}, spec)
    os.remove(spec.skin_png)
    _meta, back, problems = load_project(path)
    assert back.skin_png == "" and "skin.png" in problems[0]


def test_unknown_keys_are_ignored(tmp_path):
    path = tmp_path / f"p{EXTENSION}"
    path.write_text(json.dumps({"format": "mod-tutor-project", "version": 1, "future": 1,
                                "spec": {"truck": "t", "id": "x", "name": "X", "sparkles": 9}}))
    _meta, back, _problems = load_project(str(path))
    assert back.id == "x"


@pytest.mark.parametrize("content, words", [
    ("{ nope", "readable JSON"),
    ('{"format": "something-else"}', "isn't a Mod Tutor project"),
    ('{"format": "mod-tutor-project", "version": 99}', "newer Mod Tutor"),
])
def test_bad_files_are_explained(tmp_path, content, words):
    path = tmp_path / f"p{EXTENSION}"
    path.write_text(content)
    with pytest.raises(ProjectError, match=words):
        load_project(str(path))
