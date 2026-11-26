"""Locale reading and the scanner's use of it. All files are synthetic, made here."""
import json
import os

from modtutor.__main__ import main
from modtutor.core.locale import load_locale, parse_pairs
from modtutor.core.scan import scan_source

HERE = os.path.dirname(__file__)
MOD = os.path.join(HERE, "fixtures", "example_mod")
MARK = "# MODTUTOR-FIXTURE: synthetic test data, not from any game or mod\n"


def write(root, rel, text):
    path = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(MARK + text)
    return path


def make_locale(tmp_path, cabin_key):
    root = str(tmp_path / "loc")
    write(root, "locale/en_us/local.sii",
          'SiiNunit\n{\nlocalization_db : .localization\n{\n@include "extra.sui"\n'
          f'\tkey[]: "{cabin_key}"\n\tval[]: "Tall Sleeper"\n'
          '# key[]: "commented"\n# val[]: "never read"\n}\n}\n')
    write(root, "locale/en_us/extra.sui", '\tkey[]: "inch"\n\tval[]: "51\\" Sleeper"\n')
    write(root, "locale/en_us/local.override.sii", f'\tkey[]: "{cabin_key}"\n\tval[]: "Tall Sleeper XL"\n')
    return root


def test_parse_pairs_handles_escapes_and_comments():
    pairs = parse_pairs('\tkey[]: "a"\n\tval[]: "51\\" Sleeper"\n# key[]: "b"\n# val[]: "x"\n')
    assert pairs == {"a": '51" Sleeper'}


def test_load_locale_reads_all_files_override_last(tmp_path):
    loc = load_locale(make_locale(tmp_path, "cabin_tall"))
    assert loc.name("@@cabin_tall@@") == "Tall Sleeper XL"
    assert loc.name("@@inch@@") == '51" Sleeper'
    assert loc.name("@@unknown@@") is None and loc.name("Plain Name") is None
    assert "commented" not in loc.strings


def test_scan_with_locale_fills_display_names(tmp_path):
    truck = str(tmp_path / "truck")
    write(truck, "def/vehicle/truck/example.hauler/cabin/tall.sii",
          'SiiNunit\n{\naccessory_cabin_data : tall.example.hauler.cabin\n{\n'
          '\tname: "@@cabin_tall@@"\n}\n}\n')
    loc = load_locale(make_locale(tmp_path, "cabin_tall"))
    cab = scan_source(truck, game="ats", locale=loc)[0].cabins[0]
    assert (cab.name, cab.display_name) == ("@@cabin_tall@@", "Tall Sleeper XL")
    plain = scan_source(MOD, game="ats", locale=loc)[0].cabins[0]
    assert plain.display_name is None                 # plain names need no locale


def test_scan_out_skips_archives_without_cabs(tmp_path, capsys):
    paint_only = str(tmp_path / "paint_dlc")
    write(paint_only, "def/vehicle/truck/example.hauler/paint_job/stripes.sii",
          'SiiNunit\n{\naccessory_paint_job_data : stripes.example.hauler.paint_job\n{\n'
          '\tname: "Stripes"\n}\n}\n')
    out = tmp_path / "out"
    assert main(["scan", paint_only, "--game", "ats", "--out", str(out)]) == 0
    assert "skipped example.hauler" in capsys.readouterr().out
    assert not out.exists() or not os.listdir(out)
    assert main(["scan", MOD, "--game", "ats", "--out", str(out)]) == 0
    assert json.loads((out / "example.hauler.json").read_text())["cabins"]
