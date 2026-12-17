"""Coverage of the Processing toolbox: which algorithms of QGIS 4.4 this tutorial uses (series rule 4).

Run with the Python of QGIS (from the repo root):
  PYTHONUNBUFFERED=1 python-qgis.bat qgis/coverage.py > figures/raw/coverage-headless.txt 2>&1

Writes
  qgis/algorithms-qgis-4.4.tsv   every algorithm of the Processing registry: the master list each tutorial of the
                                 series copies (provider, id, name, group, deprecated, expression, data-defined)
Prints
  counts per provider, the algorithms that take an expression, and the algorithms each chapter uses.

An algorithm counts as used by a chapter when the chapter's check script runs it (`processing.run("id"` in
qgis/check_chNN.py) and the chapter names it in bold. Bold names that only share a name with an algorithm (the Field
Calculator of the attribute table, the Buffer of a label, Rename Layer of the Layers panel) are listed apart.
"""
import glob
import re
import sys
from pathlib import Path

from qgis.core import (Qgis, QgsApplication, QgsProcessingParameterDefinition, QgsProcessingParameterExpression)

ROOT = Path(__file__).resolve().parent.parent
app = QgsApplication([], False)
app.initQgis()
sys.path.append(str(Path(QgsApplication.prefixPath()) / "python" / "plugins"))
from processing.core.Processing import Processing  # noqa: E402

Processing.initialize()
reg = QgsApplication.processingRegistry()

rows = []
for alg in reg.algorithms():
    params = alg.parameterDefinitions()
    expr = any(isinstance(p, QgsProcessingParameterExpression) for p in params)
    dyn = any(p.isDynamic() for p in params)
    dep = bool(alg.flags() & alg.Flag.Deprecated) if hasattr(alg, "Flag") else bool(alg.flags() & 0x20)
    rows.append((alg.provider().id(), alg.id(), alg.displayName(), alg.group(), dep, expr, dyn))
rows.sort(key=lambda r: (r[0], r[1]))

out = ROOT / "qgis" / "algorithms-qgis-4.4.tsv"
with open(out, "w", encoding="utf-8", newline="\n") as f:
    f.write("provider\tid\tname\tgroup\tdeprecated\texpression\tdata_defined\n")
    for r in rows:
        f.write("\t".join(str(x) if not isinstance(x, bool) else ("yes" if x else "") for x in r) + "\n")

print("QGIS", Qgis.version())
print("algorithms:", len(rows), "deprecated:", sum(r[4] for r in rows))
for pid in sorted({r[0] for r in rows}):
    print(f"  provider {pid}: {sum(r[0] == pid for r in rows)}")
print("not deprecated:", sum(not r[4] for r in rows))
print("take an expression parameter:", sum(r[5] for r in rows), "(not deprecated:",
      sum(r[5] and not r[4] for r in rows), ")")
for r in rows:
    if r[5]:
        print(f"    {r[1]}\t{r[2]}\t{r[3]}{'  (deprecated)' if r[4] else ''}")
print("have a data-defined parameter:", sum(r[6] for r in rows))

by_id = {r[1]: r for r in rows}
names = {}
for r in rows:
    names.setdefault(r[2].lower(), []).append(r[1])

used = {}
print("\nchapters:")
for ch in sorted(glob.glob(str(ROOT / "en" / "[0-9][0-9]-*.qmd"))):
    n = Path(ch).name[:2]
    text = Path(ch).read_text(encoding="utf-8")
    bold = {b.strip().rstrip(".…").lower() for b in re.findall(r"\*\*([^*]+?)\*\*", text)}
    script = ROOT / "qgis" / f"check_ch{n}.py"
    ran = set(re.findall(r"processing\.run\(\s*[\"']([a-z0-9_]+:[a-z0-9_]+)", script.read_text(encoding="utf-8"))) \
        if script.exists() else set()
    for aid in sorted(ran):
        name = by_id[aid][2]
        named = name.lower() in bold
        print(f"  Ch {n}: {aid} ({name}){'' if named else '  NOT NAMED IN BOLD'}")
        if named:
            used.setdefault(aid, []).append(int(n))
    same_name = sorted(b for b in bold if b in names and not set(names[b]) & ran)
    if same_name:
        print(f"  Ch {n}: bold names that only share a name with an algorithm: {same_name}")

print("\nused:", len(used), "of", len(rows), "algorithms;", sum(by_id[a][5] for a in used),
      "of", sum(r[5] for r in rows), "that take an expression")
for aid, chs in sorted(used.items(), key=lambda kv: (kv[1], kv[0])):
    r = by_id[aid]
    print(f"  {aid}\t{r[2]}\t{r[3]}\tchapters {chs}\texpression={'yes' if r[5] else 'no'}")
print("wrote", out.relative_to(ROOT).as_posix())
app.exitQgis()
