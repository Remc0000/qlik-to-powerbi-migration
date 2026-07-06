"""
Driver: migrate a modern binary Qlik Sense .qvf to a Power BI .pbip project.

The upstream Qlik-To-PowerBI tool only reads ZIP-based QVFs. This driver
monkeypatches ``QVFExtractor.extract_all`` so it returns data recovered from the
modern binary container by ``binary_qvf_adapter.build_app_data``. Everything
downstream (11 intermediate JSON -> TMDL -> visuals -> .pbip) then runs unchanged.

Usage:
    python migrate_binary.py "<app.qvf>" --output-dir <dir> [migrate.py flags...]
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL_DIR = HERE.parent / "Qlik-To-PowerBI"

# Make both the tool and this extractor importable.
sys.path.insert(0, str(TOOL_DIR))
sys.path.insert(0, str(HERE))

from binary_qvf_adapter import build_app_data  # noqa: E402


def _install_patch() -> None:
    import qlik_export.qvf_extractor as qext

    def extract_all(self):  # noqa: ANN001
        return build_app_data(self.qvf_path)

    # Neutralise the .qvf-suffix / zip assumptions and inject our extractor.
    qext.QVFExtractor.extract_all = extract_all
    if hasattr(qext.QVFExtractor, "extract"):
        # Orchestrator prefers .extract() when present; force the extract_all path.
        delattr(qext.QVFExtractor, "extract")


def main(argv: list[str]) -> int:
    _install_patch()

    # The tool resolves intermediate JSON and artifact paths relative to CWD,
    # and expects to be run from its own root. Match that.
    import os
    os.chdir(str(TOOL_DIR))

    # Delegate to the real CLI with the (possibly modified) argv.
    import runpy

    sys.argv = ["migrate.py"] + argv
    runpy.run_path(str(TOOL_DIR / "migrate.py"), run_name="__main__")

    _repair_generated_m(argv)
    return 0


def _repair_generated_m(argv: list[str]) -> None:
    """Fix invalid Power Query M in the generated PBIP so it opens in Desktop.

    The Qlik->M converter emits partition sources with hard parse errors; Power
    BI parses every partition on load, so we repair them post-generation.
    """
    out_dir = None
    for i, a in enumerate(argv):
        if a == "--output-dir" and i + 1 < len(argv):
            out_dir = argv[i + 1]
    if not out_dir:
        return
    try:
        from fix_pbip_m import main as fix_main
    except ImportError:
        return
    for sm in Path(out_dir).rglob("*.SemanticModel"):
        print(f"\n[post] Repairing Power Query M in {sm.name} ...")
        fix_main(str(sm))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
