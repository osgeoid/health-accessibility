"""The Processing toolbox as a reader sees it after a fresh install: the algorithms of each provider in the running
QGIS with a new profile, to set beside qgis/algorithms-qgis-4.4.tsv (qgis/coverage.py). No pictures.
Run with: python qgis/shoot.py coverage
"""
import os
import sys

sys.path.insert(0, os.environ["SHOT_LIB"])
from qgis.core import QgsApplication  # noqa: E402

import shotlib as s  # noqa: E402


def count():
    import qgis.utils
    reg = QgsApplication.processingRegistry()
    algs = reg.algorithms()
    lines = [f"algorithms in the Processing registry: {len(algs)}"]
    for p in sorted(reg.providers(), key=lambda p: p.id()):
        lines.append(f"  provider {p.id()}: {len(p.algorithms())} ({p.name()}, active {p.isActive()})")
    lines.append("active plugins: " + ", ".join(sorted(qgis.utils.active_plugins)))
    (s.OUT / "coverage-gui.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


s.run("coverage", [count])
