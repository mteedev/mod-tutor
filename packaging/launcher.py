"""
launcher.py - what the packaged Mod Tutor runs (the AppImage and the Windows app).

    ModTutor              opens the window
    ModTutor --smoke      opens the window off-screen, checks it, and quits;
                          the release build runs this to prove the package works
    ModTutor --version    prints the version
"""
import os
import sys


def report(text: str) -> None:
    """Print it, and also write it to MODTUTOR_SMOKE_LOG if set: the Windows app has
    no console, so the release workflow reads the file instead."""
    print(text)
    path = os.environ.get("MODTUTOR_SMOKE_LOG")
    if path:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")


def build_check() -> list:
    """Build a tiny paint job into a temporary folder: proves the packaged copy can
    make pictures, textures and a game-ready .scs."""
    import tempfile
    import zipfile
    from PIL import Image
    from modtutor.core.paintjob import PaintJobSpec, build_paintjob
    from modtutor.core.pictures import starting_layout
    with tempfile.TemporaryDirectory() as tmp:
        skin = os.path.join(tmp, "skin.png")
        Image.new("RGBA", (1024, 1024), (255, 255, 255, 128)).save(skin)
        spec = PaintJobSpec(truck="example.hauler", cabins=["a.example.hauler.cabin"],
                            skin_png=skin, id="smoke", name="Smoke Test", author="Mod Tutor",
                            layers=starting_layout("Smoke Test", "Mod Tutor"))
        target = os.path.join(tmp, "smoke.scs")
        try:
            build_paintjob(spec).write_scs(target)
            with zipfile.ZipFile(target) as zf:
                infos = zf.infolist()
                if zf.testzip() is not None or not infos:
                    return ["the built .scs is damaged"]
                if any(i.create_system != 0 or i.external_attr != 0 for i in infos):
                    return ["the built .scs has Unix-style entries the game rejects"]
        except Exception as exc:                  # any failure here is a packaging problem
            return [f"building a paint job failed: {exc}"]
    return []


def smoke() -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from modtutor import __version__
    from modtutor.core.library import stock_profiles
    from modtutor.core.pictures import BUNDLED_FONTS, font_path
    from modtutor.ui.app import MainWindow
    app = QApplication.instance() or QApplication(sys.argv[:1])
    win = MainWindow(app)
    win.ask = lambda: "discard"
    problems = []
    if not stock_profiles("ats", None) or not stock_profiles("ets2", None):
        problems.append("stock truck lists are missing")
    for name in BUNDLED_FONTS:
        if not os.path.isfile(font_path(name)):
            problems.append(f"font {name} is missing")
    if win.windowIcon().isNull():
        problems.append("the window icon is missing")
    win.new_project()
    for i in range(len(win.stages)):
        win.show_stage(i)
    problems += build_check()
    if problems:
        report("SMOKE TEST FAILED: " + "; ".join(problems))
        return 1
    report(f"Mod Tutor {__version__}: smoke test passed "
          f"({len(stock_profiles('ats', None))} ATS + "
          f"{len(stock_profiles('ets2', None))} ETS2 stock trucks, all six stages open, "
          f"a test paint job built)")
    return 0


def main() -> int:
    if "--version" in sys.argv:
        from modtutor import __version__
        print(__version__)
        return 0
    if "--smoke" in sys.argv:
        return smoke()
    from modtutor.ui.app import run
    return run(sys.argv[:1])


if __name__ == "__main__":
    sys.exit(main())
