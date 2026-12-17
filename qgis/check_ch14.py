"""Measure what Chapter 14 says: the best pustu upgrades chosen one round at a time, dry and rainy season.

  python-qgis.bat qgis/check_ch14.py

Starts where Chapter 13 ends (qgis/check_ch13.py, which runs the chapters before it, in the same temporary folder).
In each round the model of Chapter 13 runs, with Iterate over this layer, for every pustu still in play; the one that
leaves the fewest people beyond the puskesmas limit is chosen; its output Seconds past the limit with the candidate
becomes the input of the next round; and only the pustu that helped in this round go on (a pustu that helps no one
now cannot help anyone later: the seconds past the limit only go down). Round 1 of the dry season is Chapter 13's
pustu_results. Then the checks: the rainy-season inputs give the count of Chapter 10; after three rounds, the
puskesmas and the three chosen pustu built again from scratch (r.cost from each set, as Chapter 10) give the same
raster and the same count; and the three best of round 1 taken together give fewer people within reach than the
three rounds.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_ch13 as c13  # noqa: E402  (runs nothing on import; check_ch02 starts QGIS)
import rcost_by_hand as rb  # noqa: E402
c12, c10, c9, c8, c2, c3 = c13.c12, c13.c10, c13.c9, c13.c8, c13.c2, c13.c3
from qgis.core import (QgsProcessingContext, QgsProcessingFeedback,  # noqa: E402
                       QgsProcessingOutputLayerDefinition)
import processing  # noqa: E402
from model_ch13 import OVER, RESULT, build_model  # noqa: E402

REMOTE_P = c10.REMOTE.replace('"karakteristik', '"pk_karakteristik')
OTHER_P = c10.OTHER.replace('"karakteristik', '"pk_karakteristik')
ROUNDS = 3


def iterate(work, m, cands, friction, over, pop, tag):
    """The model over every candidate, the remote ones with 7200 and the others with 3600; merged, fid dropped."""
    from processing.gui.AlgorithmExecutor import executeIterating
    files = []
    for expr, limit, grp in ((REMOTE_P, 7200, "remote"), (OTHER_P, 3600, "other")):
        lyr = c2.run("native:extractbyexpression", INPUT=cands, EXPRESSION=expr)
        print(f"    {tag}: {lyr.featureCount()} {grp} (limit {limit})")
        if lyr.featureCount() == 0:
            continue
        params = {"candidate": lyr, "friction": friction, "seconds_past_the_limit_now": over, "limit_for_the_candidate_seconds": limit, "population": pop,
                  OVER: QgsProcessingOutputLayerDefinition(str(work / f"over_{tag}_{grp}.tif")),
                  RESULT: QgsProcessingOutputLayerDefinition(str(work / f"result_{tag}_{grp}.gpkg"))}
        ctx = QgsProcessingContext()
        ctx.setProject(c2.P)
        assert executeIterating(m, params, "candidate", ctx, QgsProcessingFeedback())
        got = sorted(work.glob(f"result_{tag}_{grp}_*.gpkg"))
        assert len(got) == lyr.featureCount(), (len(got), lyr.featureCount())
        files += got
    merged = c2.run("native:mergevectorlayers", LAYERS=[str(f) for f in files], CRS="EPSG:9490")
    return c2.save(c2.run("native:deletecolumn", INPUT=merged, COLUMN=["fid"]), tag)


def rows_of(layer):
    return sorted(((f["beyond"], f["name"] or "", f["osm_id"], f["pk_karakteristik_wilayah"], f["layer"])
                   for f in layer.getFeatures()), key=lambda r: (r[0], r[1]))


def people_beyond(work, name, over_path, pop):
    """r.grow, Warp, people, Raster layer statistics: Chapter 10 sections 3 to 5 on one over raster."""
    c3.grass("grass:r.grow", input=str(over_path), radius=2.5, metric=0, output=str(work / f"{name}_grown.tif"))
    w = c10.warp(work, work / f"{name}_grown.tif", pop)
    p = c10.calc4326(work, f"people_{name}", f'"sumba_population_2025@1" * ("{w.name()}@1" > 0)', [pop, w])
    return processing.run("native:rasterlayerstatistics", {"INPUT": p, "BAND": 1})["SUM"]


def from_scratch(work, name, friction, chosen_ids, pustu_limit):
    """Chapter 10, section 2, with the chosen pustu added to the puskesmas of their class."""
    ids = ", ".join(str(i) for i in chosen_ids) or "-1"
    sets = {}
    for grp, pk_expr, pu_expr in (("remote", c10.REMOTE, REMOTE_P), ("other", c10.OTHER, OTHER_P)):
        pk = c2.run("native:extractbyexpression", INPUT=c2.load("puskesmas"), EXPRESSION=pk_expr)
        pu = c2.run("native:extractbyexpression", INPUT=pustu_limit, EXPRESSION=f'({pu_expr}) AND "osm_id" IN ({ids})')
        both = c2.run("native:mergevectorlayers", LAYERS=[pk, pu], CRS="EPSG:9490")
        sets[grp] = (both.featureCount(), pu.featureCount())
        c8.rcost(work, f"time_{grp}_{name}", friction, both)
    t_o = c10.raster(work / f"time_other_{name}.tif")
    t_r = c10.raster(work / f"time_remote_{name}.tif")
    c8.calc(work, f"over_{name}", f'min("time_other_{name}@1" - 3600, "time_remote_{name}@1" - 7200)', [t_o, t_r])
    return work / f"over_{name}.tif", sets


def main():
    c13.main()
    print("\n===== Chapter 14 =====")
    work = c2.WORK
    pop = c10.raster(c2.DATA / "sumba_population_2025.tif", "sumba_population_2025")
    pl = c2.load("pustu_limit")
    m = build_model()
    seasons = (("dry", c10.raster(work / "friction_dry.tif", "friction_dry"), work / "over_puskesmas.tif", 807.5),
               ("rainy", c10.raster(work / "friction_wet.tif", "friction_wet"), work / "over_puskesmas_wet.tif", 4871.8))

    # the rainy-season inputs first: an existing puskesmas changes nothing
    first = next(c2.load("puskesmas_remote").getFeatures())
    kr = c2.run("native:extractbyexpression", INPUT=c2.load("puskesmas_remote"), EXPRESSION=f'"kode" = {first["kode"]!r}')
    res, _ = c13.run_model(m, {"candidate": kr, "friction": seasons[1][1], "seconds_past_the_limit_now": c10.raster(seasons[1][2]), "limit_for_the_candidate_seconds": 7200,
                               "population": pop, OVER: "TEMPORARY_OUTPUT", RESULT: str(work / "result_check_wet.gpkg")})
    print(f"CHECK rainy inputs: puskesmas {first['nama']} as the candidate on friction_wet and over_puskesmas_wet: "
          f"beyond {c13.beyond_of(work / 'result_check_wet.gpkg')[0][1]} (Chapter 10: 4,871.8)")

    for season, fr, over0, start in seasons:
        print(f"\n{season} season, puskesmas limit, people beyond at the start {start:,.1f} (Chapter 10)")
        over, count, cands, chosen = over0, start, pl, []
        for k in range(1, ROUNDS + 1):
            tag = f"round_{season}_{k}"
            if season == "dry" and k == 1:
                layer = c2.load("pustu_results")       # Chapter 13 is round 1 of the dry season
                print(f"  round 1 = Chapter 13's pustu_results ({layer.featureCount()} pustu)")
            else:
                layer = iterate(work, m, cands, fr, c10.raster(over), pop, tag)
            rows = rows_of(layer)
            helped = [r for r in rows if r[0] < count - 0.05]
            best = rows[0]
            print(f"  round {k}: {layer.featureCount()} pustu run; {len(helped)} bring someone within reach; "
                  f"best {best[1]} (osm {best[2]}, {best[3]}): {count:,.1f} -> {best[0]:,.1f}, {count - best[0]:,.1f} people; "
                  f"next: {[(r[1], r[0]) for r in rows[1:4]]}")
            if not helped:
                print("  nothing left to gain")
                break
            chosen.append(best)
            before = count
            over = work / (best[4].replace("result_", "over_") + ".tif")
            assert over.exists(), over
            count = best[0]
            # the next round: the pustu that helped, less the one chosen (as the chapter's Extract by expression)
            expr = f'"beyond" < {before:.1f} AND "osm_id" <> {best[2]}'
            nxt = c2.run("native:extractbyexpression", INPUT=layer, EXPRESSION=expr)
            print(f"    Extract by expression {expr}: {nxt.featureCount()}")
            cands = c2.run("native:deletecolumn", INPUT=nxt, COLUMN=["beyond", "layer", "path"])
            print(f"    on to round {k + 1}: {cands.featureCount()} pustu; fields {cands.fields().names()[-4:]}")
        print(f"  chosen: {[(r[1], r[2], r[0]) for r in chosen]}; people brought within reach {start - count:,.1f} "
              f"({(start - count) / start:.1%}); by round {[round(a - b[0], 1) for a, b in zip([start] + [r[0] for r in chosen], chosen)]}")
        ids = ", ".join(str(r[2]) for r in chosen)
        jk = c2.run("native:joinattributesbylocation", INPUT=c2.run("native:extractbyexpression", INPUT=pl,
                    EXPRESSION=f'"osm_id" IN ({ids})'), JOIN=c2.load("kecamatan"), PREDICATE=[5],
                    JOIN_FIELDS=["kecamatan", "kabupaten"], METHOD=2, PREFIX="kec_")
        print(f"  kecamatan of the chosen: {sorted((f['osm_id'], f['name'], f['kec_kecamatan'], f['kec_kabupaten']) for f in jk.getFeatures())}")

        # CHECK: built again from scratch
        exact_model = people_beyond(work, f"final_{season}", over, pop)
        scratch, sets = from_scratch(work, f"scratch_{season}", fr, [r[2] for r in chosen], pl)
        a0, _ = rb.read(over)
        a1, _ = rb.read(scratch)
        same = (np.isnan(a0) & np.isnan(a1)) | (a0 == a1)
        close = (np.isnan(a0) & np.isnan(a1)) | (np.abs(a0 - a1) < 1e-3)
        exact_scratch = people_beyond(work, f"scratch_{season}", scratch, pop)
        print(f"CHECK {season}: from scratch, facilities remote / other (of them pustu) {sets}; over equal in {int(same.sum())} "
              f"of {same.size} cells (within 0.001 s: {int(close.sum())}); people beyond {exact_scratch:,.4f} against the "
              f"model's {exact_model:,.4f} (field {count})")

        # the three best of round 1, together
        r1 = rows_of(c2.load("pustu_results") if season == "dry" else c2.load(f"round_{season}_1"))
        top = [r[2] for r in r1[:len(chosen)]]
        o3, _ = from_scratch(work, f"top_{season}", fr, top, pl)
        n3 = people_beyond(work, f"top_{season}", o3, pop)
        print(f"  the {len(top)} best of round 1 together {[(r[1], r[2]) for r in r1[:len(chosen)]]}: people beyond {n3:,.1f}, "
              f"within reach {start - n3:,.1f}; the sum of their round-1 gains {sum(start - r[0] for r in r1[:len(chosen)]):,.1f}; "
              f"the rounds {start - count:,.1f}")


if __name__ == "__main__":
    main()
    print(f"work folder: {c2.WORK}")
    c2.app.exitQgis()
