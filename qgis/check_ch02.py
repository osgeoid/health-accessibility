"""Measure what Chapter 2 says: run its steps with the same Processing tools and expressions, and count the results.

  python-qgis.bat qgis/check_ch02.py

Starts from the end of Chapter 1 (sumba.gpkg in EPSG:9490, made here again from sample-data in a temporary folder),
then: the SIRS hospitals, their placeholder point and their kabupaten; the OSM puskesmas and places; the match of
the 60 puskesmas of the Kemenkes list, step by step; the points; and the checks. The numbers are in the ledger.
"""
import json
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path

from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransformContext, QgsDistanceArea,
                       QgsExpression, QgsExpressionContext, QgsExpressionContextUtils, QgsFeatureRequest,
                       QgsProject, QgsVectorFileWriter, QgsVectorLayer)

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "sample-data"
# python-qgis does not know where GRASS is (the QGIS window does); Chapter 3 needs it
for _g in sorted(Path(os.environ.get("OSGEO4W_ROOT", "."), "apps", "grass").glob("grass8*")):
    os.environ.setdefault("GISBASE", str(_g))
app = QgsApplication([], False)
app.initQgis()
sys.path.append(str(Path(QgsApplication.prefixPath()) / "python" / "plugins"))
import processing  # noqa: E402
from processing.core.Processing import Processing  # noqa: E402

Processing.initialize()
WORK = Path(tempfile.mkdtemp(prefix="ch02-"))
GPKG = WORK / "sumba.gpkg"
P = QgsProject.instance()
CRS = QgsCoordinateReferenceSystem("EPSG:9490")
P.setCrs(CRS)

# --- the expressions of the chapter, exactly as printed there -------------------------------------------------
SIRS_URI = "?type=csv&detectTypes=yes&xField=lon&yField=lat&crs=EPSG:4326&geomType=point"
PUSKESMAS_OSM = ("regexp_match(lower(\"name\"), '^(puskesmas|puskemas|pkm)\\\\b')\n"
                 "AND NOT regexp_match(lower(\"name\"), 'pembantu')")
KEY_OSM = "regexp_replace(regexp_replace(lower(\"name\"), '^(puskesmas|puskemas|pkm)', ''), '[^a-z]', '')"
KEY_PLACE = "regexp_replace(lower(\"name\"), '[^a-z]', '')"
KEY_KMK = "regexp_replace(lower(\"nama\"), '[^a-z]', '')"
TARGET = ("regexp_replace(lower(coalesce(\n"
          "  nullif(regexp_substr(\"alamat\", '(?:Ds\\\\.?|Kel\\\\.|Desa)\\\\s*([A-Za-z ]+?)\\\\s*(?:,|Kec\\\\.|$)'), ''),\n"
          "  \"nama\")), '[^a-z]', '')")
BY_NAME = ("array_first(aggregate('puskesmas_osm', 'array_agg', \"osm_id\",\n"
           "  filter:= \"kabupaten\" = attribute(@parent, 'kabupaten')\n"
           "           AND levenshtein(\"key\", attribute(@parent, 'key')) <= 2,\n"
           "  order_by:= levenshtein(\"key\", attribute(@parent, 'key'))))")
ALONE = ("if(aggregate(@layer, 'count', \"kode\",\n"
         "      filter:= \"kecamatan\" = attribute(@parent, 'kecamatan')) = 1,\n"
         "   array_first(aggregate('puskesmas_osm', 'array_agg', \"osm_id\",\n"
         "      filter:= \"kecamatan\" = upper(attribute(@parent, 'kecamatan')))),\n"
         "   NULL)")
OSM_MATCH = f"coalesce({BY_NAME},\n{ALONE})"
PLACE = ("array_first(aggregate('places', 'array_agg', \"osm_id\",\n"
         "  filter:= \"kecamatan\" = upper(attribute(@parent, 'kecamatan'))\n"
         "           AND (levenshtein(\"key\", attribute(@parent, 'target')) <= 2\n"
         "                OR levenshtein(\"key\", attribute(@parent, 'key')) <= 2)))")
DESA = ("array_first(aggregate('desa', 'array_agg', \"desa_kemendagri\",\n"
        "  filter:= \"kecamatan\" = upper(attribute(@parent, 'kecamatan'))\n"
        "           AND levenshtein(regexp_replace(lower(\"desa\"), '[^a-z]', ''),\n"
        "                           attribute(@parent, 'target')) <= 2))")
SOURCE = ("CASE\n  WHEN \"osm_match\" IS NOT NULL THEN 'osm'\n  WHEN \"place_match\" IS NOT NULL THEN 'place'\n"
          "  WHEN \"desa_match\" IS NOT NULL THEN 'desa'\n  ELSE 'kecamatan'\nEND")
POINT = ("CASE\n"
         "  WHEN \"source\" = 'osm' THEN geometry(get_feature('puskesmas_osm', 'osm_id', \"osm_match\"))\n"
         "  WHEN \"source\" = 'place' THEN geometry(get_feature('places', 'osm_id', \"place_match\"))\n"
         "  WHEN \"source\" = 'desa' THEN point_on_surface(geometry(get_feature('desa', 'desa_kemendagri', \"desa_match\")))\n"
         "  ELSE point_on_surface(geometry(get_feature('kecamatan', 'kecamatan', upper(\"kecamatan\"))))\n"
         "END")
FIX_HOSPITAL = "if(\"kode\" = 5317002, geometry(get_feature('osm_places', 'name', 'Tambolaka')), $geometry)"
EXPRESSIONS = dict(FIX_HOSPITAL=FIX_HOSPITAL, PUSKESMAS_OSM=PUSKESMAS_OSM, KEY_OSM=KEY_OSM, KEY_PLACE=KEY_PLACE, KEY_KMK=KEY_KMK, TARGET=TARGET,
                   OSM_MATCH=OSM_MATCH, PLACE=PLACE, DESA=DESA, SOURCE=SOURCE, POINT=POINT)


def save(layer, name, crs=CRS):
    o = QgsVectorFileWriter.SaveVectorOptions()
    o.driverName = "GPKG"
    o.layerName = name
    o.actionOnExistingFile = (QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteLayer if GPKG.exists()
                              else QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteFile)
    if crs is not None and layer.crs().isValid():
        o.ct = __import__("qgis.core", fromlist=["QgsCoordinateTransform"]).QgsCoordinateTransform(layer.crs(), crs, P)
    err = QgsVectorFileWriter.writeAsVectorFormatV3(layer, str(GPKG), P.transformContext(), o)
    assert err[0] == QgsVectorFileWriter.WriterError.NoError, err
    return load(name)


def load(name):
    lyr = QgsVectorLayer(f"{GPKG}|layername={name}", name, "ogr")
    assert lyr.isValid(), name
    for old in P.mapLayersByName(name):
        P.removeMapLayer(old.id())
    P.addMapLayer(lyr)
    return lyr


def run(alg, **params):
    params.setdefault("OUTPUT", "TEMPORARY_OUTPUT")
    return processing.run(alg, params)["OUTPUT"]


def add_field(layer, name, expression, ftype):
    """The field calculator, writing a new field into a GeoPackage layer (as the chapter does)."""
    from qgis.core import QgsField
    from qgis.PyQt.QtCore import QMetaType
    t = {"text": QMetaType.Type.QString, "int": QMetaType.Type.Int, "int64": QMetaType.Type.LongLong,
         "double": QMetaType.Type.Double}[ftype]
    layer.startEditing()
    layer.addAttribute(QgsField(name, t))
    layer.updateFields()
    idx = layer.fields().indexOf(name)
    e = QgsExpression(expression)
    ctx = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
    e.prepare(ctx)
    for f in layer.getFeatures():
        ctx.setFeature(f)
        v = e.evaluate(ctx)
        assert not e.hasEvalError(), (name, e.evalErrorString())
        layer.changeAttributeValue(f.id(), idx, v)
    assert layer.commitChanges(), layer.commitErrors()


def dd_m(a, b):
    d = QgsDistanceArea(); d.setSourceCrs(CRS, P.transformContext()); d.setEllipsoid("EPSG:7030")
    return d.measureLine(a.geometry().asPoint(), b.geometry().asPoint())


def count(layer, expression=None):
    req = QgsFeatureRequest(QgsExpression(expression)) if expression else QgsFeatureRequest()
    return sum(1 for _ in layer.getFeatures(req))


def expression_facts():
    """How QGIS reads the backslash and what regexp_substr returns when nothing matches."""
    ctx = QgsExpressionContext()
    for text in ("regexp_match('puskesmas bondokodi', '^(puskesmas|puskemas|pkm)\\\\b')",
                 "regexp_match('puskesmas bondokodi', '^(puskesmas|puskemas|pkm)\\b')",
                 "regexp_match('puskesmasku', '^(puskesmas|puskemas|pkm)\\\\b')",
                 "regexp_match('puskesmas pembantu x', '^(puskesmas|puskemas|pkm)\\\\b')",
                 "regexp_substr('Kec. Mahu', '(?:Ds\\\\.?|Kel\\\\.|Desa)\\\\s*([A-Za-z ]+?)\\\\s*(?:,|Kec\\\\.|$)')",
                 "regexp_substr('Kec. Mahu', '(?:Ds\\\\.?|Kel\\\\.|Desa)\\\\s*([A-Za-z ]+?)\\\\s*(?:,|Kec\\\\.|$)') IS NULL",
                 "regexp_substr('Ds. Kombapari, Kec. Katala Hamu Lingu', '(?:Ds\\\\.?|Kel\\\\.|Desa)\\\\s*([A-Za-z ]+?)\\\\s*(?:,|Kec\\\\.|$)')",
                 "nullif('', '')", "levenshtein('walandimu', 'wallandimu')", "levenshtein('lahihuruk', 'laihuruk')",
                 "levenshtein('padedewatu', 'padediwatu')", "levenshtein('puuweri', 'puweri')", "levenshtein('lindiwacu', 'lendiwacu')",
                 "levenshtein('kambatamapambuhang', 'kabatamapambuhang')"):
        e = QgsExpression(text)
        print(f"  expression {text} -> {e.evaluate(ctx)!r}{' ERROR ' + e.evalErrorString() if e.hasEvalError() else ''}")


def main():
    expression_facts()
    # end of Chapter 1: the boundaries and the puskesmas list in sumba.gpkg, EPSG:9490
    for name in ("kabupaten", "kecamatan", "desa"):
        save(QgsVectorLayer(f"{DATA / 'sumba_boundaries.gpkg'}|layername={name}", name, "ogr"), name)
    kmk_csv = QgsVectorLayer((DATA / "puskesmas_kmk_2024.csv").as_uri() + "?type=csv&detectTypes=yes&geomType=none", "k", "delimitedtext")
    kmk = save(kmk_csv, "puskesmas_kmk", crs=None)
    kab, kec, desa = load("kabupaten"), load("kecamatan"), load("desa")

    # --- hospitals ------------------------------------------------------------------------------------------
    sirs = QgsVectorLayer((DATA / "hospitals_sirs.csv").as_uri() + SIRS_URI, "hospitals_sirs", "delimitedtext")
    P.addMapLayer(sirs)
    e = sirs.extent()
    print(f"hospitals_sirs: {sirs.featureCount()} points, extent {e.xMinimum():.4f} {e.yMinimum():.4f} : {e.xMaximum():.4f} {e.yMaximum():.4f}")
    da = QgsDistanceArea(); da.setSourceCrs(sirs.crs(), P.transformContext()); da.setEllipsoid("EPSG:7030")
    far = next(sirs.getFeatures(QgsFeatureRequest(QgsExpression("\"kode\" = 5317002"))))
    print(f"  Reda Bolo point {far.geometry().asPoint().x()}, {far.geometry().asPoint().y()}; address {far['alamat']!r}")
    raw = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")) if len(sys.argv) > 1 else None
    if raw:
        same = sum(1 for r in raw["rs"] if r["koordinat"] == [-2.4185588, 108.4919086])
        print(f"  SIRS: {len(raw['rs'])} hospitals; {same} have exactly the coordinates -2.4185588, 108.4919086; "
              f"top coordinates {Counter(tuple(r['koordinat']) for r in raw['rs']).most_common(2)}")

    osm_places = QgsVectorLayer(f"{DATA / 'sumba_osm.gpkg'}|layername=places", "osm_places", "ogr")
    P.addMapLayer(osm_places)
    for word in ("Welonda", "Reda Bolo", "Reda Mbolo"):
        hits = [lyr for lyr in ("roads", "places", "health", "waterways") if count(
            QgsVectorLayer(f"{DATA / 'sumba_osm.gpkg'}|layername={lyr}", lyr, "ogr"), f"\"name\" ILIKE '%{word}%'")]
        print(f"  OSM layers with a name like '{word}': {hits}")
    tamb = [f for f in osm_places.getFeatures(QgsFeatureRequest(QgsExpression("\"name\" = 'Tambolaka'")))]
    print(f"  OSM places named Tambolaka: {[(f['place'], f.geometry().asWkt(5)) for f in tamb]}; "
          f"{da.measureLine(far.geometry().asPoint(), tamb[0].geometry().asPoint()) / 1000:.0f} km from the SIRS point")
    print(f"  Tambolaka is the capital of Sumba Barat Daya in bps_sumba.csv:",
          any(",5317,Sumba Barat Daya,Ibu Kota Wilayah,Tambolaka," in l for l in (DATA / "bps_sumba.csv").read_text(encoding="utf-8").splitlines()))
    fixed = run("native:geometrybyexpression", INPUT=sirs, OUTPUT_GEOMETRY=2, WITH_Z=False, WITH_M=False, EXPRESSION=FIX_HOSPITAL)
    joined = run("native:joinattributesbylocation", INPUT=fixed, JOIN=kab, PREDICATE=[5], JOIN_FIELDS=["kabupaten"],
                 METHOD=1, DISCARD_NONMATCHING=False, PREFIX="in_")
    print(f"  after the fix: extent {joined.extent().toString(4)}")
    for f in joined.getFeatures():
        flag = "" if f["kabupaten"] == f["in_kabupaten"] else "   <- the code and the point disagree"
        print(f"  {f['kode']} {f['nama']:36s} code: {f['kabupaten']:17s} point: {f['in_kabupaten']}{flag}")
    print("  hospitals per kabupaten by point:", dict(Counter(f["in_kabupaten"] for f in joined.getFeatures())),
          "| by jenis and point:", dict(Counter((f["in_kabupaten"], f["jenis"]) for f in joined.getFeatures())))
    print("  filter \"kabupaten\" <> \"in_kabupaten\" keeps", count(joined, "\"kabupaten\" <> \"in_kabupaten\""))
    hosp = save(joined, "hospitals")
    add_field(hosp, "source", "if(\"kode\" = 5317002, 'capital', 'sirs')", "text")
    # the SIRS points against the OSM hospitals: the nearest OSM feature tagged hospital, and its name
    health = QgsVectorLayer(f"{DATA / 'sumba_osm.gpkg'}|layername=health", "health", "ogr")
    near = run("native:joinbynearest", INPUT=hosp, INPUT_2=run("native:extractbyexpression", INPUT=health,
               EXPRESSION="\"amenity\" = 'hospital' AND regexp_match(lower(\"name\"), '^(rs|rumah sakit|rsud)')"),
               FIELDS_TO_COPY=["name"], DISCARD_NONMATCHING=False, PREFIX="osm_", NEIGHBORS=1)
    for f in near.getFeatures():
        print(f"  nearest OSM hospital to {f['nama']:36s}: {f['osm_name']!s:32s} {f['distance']:8.0f} m")
    print("  SIRS hospitals with an OSM hospital within 150 m:", sum(1 for f in near.getFeatures() if f["distance"] <= 150))

    # --- puskesmas in OpenStreetMap ------------------------------------------------------------------------
    print("health:", health.featureCount(), "features; amenity", dict(Counter(f["amenity"] for f in health.getFeatures())))
    cand = run("native:extractbyexpression", INPUT=health, EXPRESSION=PUSKESMAS_OSM)
    print(f"puskesmas in OSM by the filter: {cand.featureCount()}")
    cand = run("native:joinattributesbylocation", INPUT=cand, JOIN=kec, PREDICATE=[5], JOIN_FIELDS=["kecamatan", "kabupaten"],
               METHOD=1, DISCARD_NONMATCHING=False, PREFIX="")
    posm = save(cand, "puskesmas_osm")
    add_field(posm, "key", KEY_OSM, "text")
    for f in posm.getFeatures():
        print(f"  {f['osm_type']:8s} {f['osm_id']:>12} {f['name']:34s} key {f['key']:20s} {f['kecamatan']}")
    names = Counter(f["key"] for f in posm.getFeatures())
    print("  keys found more than once:", {k: v for k, v in names.items() if v > 1})
    pl = run("native:joinattributesbylocation", INPUT=osm_places, JOIN=kec, PREDICATE=[5], JOIN_FIELDS=["kecamatan"],
             METHOD=1, DISCARD_NONMATCHING=False, PREFIX="")
    places = save(pl, "places")
    add_field(places, "key", KEY_PLACE, "text")
    print(f"places: {places.featureCount()}; without kecamatan: {count(places, '\"kecamatan\" IS NULL')}")

    # --- the Kemenkes list: keys and matches ---------------------------------------------------------------
    add_field(kmk, "key", KEY_KMK, "text")
    add_field(kmk, "target", TARGET, "text")
    print("target taken from the address:", count(kmk, "regexp_substr(\"alamat\", '(?:Ds\\\\.?|Kel\\\\.|Desa)\\\\s*([A-Za-z ]+?)\\\\s*(?:,|Kec\\\\.|$)') <> ''"))
    add_field(kmk, "osm_match", OSM_MATCH, "int64")
    by_name = 0
    ctx = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(kmk))
    e = QgsExpression(BY_NAME); e.prepare(ctx)
    for f in kmk.getFeatures():
        ctx.setFeature(f)
        by_name += e.evaluate(ctx) is not None
    print(f"osm_match: {count(kmk, '\"osm_match\" IS NOT NULL')} (by name {by_name})")
    add_field(kmk, "place_match", f"if(\"osm_match\" IS NULL, {PLACE}, NULL)", "int64")
    add_field(kmk, "desa_match", f"if(\"osm_match\" IS NULL AND \"place_match\" IS NULL, {DESA}, NULL)", "text")
    add_field(kmk, "source", SOURCE, "text")
    print("source:", dict(Counter(f["source"] for f in kmk.getFeatures())))
    osm_by_id = {f["osm_id"]: f for f in posm.getFeatures()}
    pl_by_id = {f["osm_id"]: f for f in places.getFeatures()}
    for f in kmk.getFeatures():
        detail = {"osm": lambda: osm_by_id[f["osm_match"]]["name"], "place": lambda: f"{pl_by_id[f['place_match']]['name']} ({pl_by_id[f['place_match']]['place']})",
                  "desa": lambda: f["desa_match"], "kecamatan": lambda: ""}[f["source"]]()
        print(f"  {f['kode']} {f['nama']:20s} key {f['key']:18s} target {f['target']:18s} {f['source']:9s} {detail}")
    used = Counter(f["osm_match"] for f in kmk.getFeatures() if f["osm_match"])
    print("  OSM puskesmas used twice:", {k: v for k, v in used.items() if v > 1},
          "| OSM puskesmas not used:", [f["name"] for f in posm.getFeatures() if f["osm_id"] not in used])

    # --- the points -----------------------------------------------------------------------------------------
    pts = run("native:geometrybyexpression", INPUT=kmk, OUTPUT_GEOMETRY=2, WITH_Z=False, WITH_M=False, EXPRESSION=POINT)
    print(f"geometry by expression on the table: {pts.featureCount()} features, type {pts.geometryType().name}, "
          f"CRS '{pts.crs().authid()}', empty geometries {sum(1 for f in pts.getFeatures() if f.geometry().isEmpty())}")
    if not pts.crs().isValid():
        pts = run("native:assignprojection", INPUT=pts, CRS=CRS)
        print(f"  after Assign projection: CRS {pts.crs().authid()}")
    pts = run("native:joinattributesbylocation", INPUT=pts, JOIN=kec, PREDICATE=[5], JOIN_FIELDS=["kecamatan", "kabupaten"],
              METHOD=1, DISCARD_NONMATCHING=False, PREFIX="in_")
    pusk = save(pts, "puskesmas")
    print(f"  distinct points: {len({f.geometry().asWkt(1) for f in pusk.getFeatures()})} of {pusk.featureCount()}")
    tr = [f for f in posm.getFeatures() if f["key"] == "tanarara" and f["kabupaten"] == "Sumba Timur"]
    print(f"  the two Tanarara of Sumba Timur in OSM: {[(f['osm_type'], f['osm_id']) for f in tr]}, "
          f"{dd_m(tr[0], tr[1]):.0f} m apart; the list took {next(f['osm_match'] for f in kmk.getFeatures() if f['kode'] == 53110200009)}")
    print("CHECK puskesmas per kabupaten by point:", dict(Counter(f["in_kabupaten"] for f in pusk.getFeatures())),
          "| by the list:", dict(Counter(f["kabupaten"] for f in pusk.getFeatures())))
    bad = [(f["nama"], f["kecamatan"], f["in_kecamatan"], f["source"]) for f in pusk.getFeatures()
           if (f["in_kecamatan"] or "").upper() != f["kecamatan"].upper()]
    print(f"CHECK points outside the kecamatan of the list: {len(bad)} {bad}")
    print(f"  filter upper(\"kecamatan\") <> \"in_kecamatan\" keeps {count(pusk, 'upper(\"kecamatan\") <> \"in_kecamatan\"')}")
    groups = {}
    for f in posm.getFeatures():
        groups.setdefault(f["key"], []).append(f)
    for key, fs in groups.items():
        if len(fs) > 1:
            d = max(dd_m(a, b) for a in fs for b in fs)
            print(f"  duplicates '{key}': {len(fs)} features ({', '.join(f['osm_type'] for f in fs)}), at most {d:.0f} m apart")
    # Puu Weri: how far from its kecamatan
    for f in pusk.getFeatures(QgsFeatureRequest(QgsExpression("upper(\"kecamatan\") <> \"in_kecamatan\""))):
        k = next(kec.getFeatures(QgsFeatureRequest(QgsExpression(f"\"kecamatan\" = '{f['kecamatan'].upper()}'"))))
        print(f"  {f['nama']} lies {k.geometry().distance(f.geometry()):.0f} m outside {f['kecamatan']}")
    for layer, field in ((pusk, "in_kabupaten"), (hosp, "in_kabupaten")):
        t = run("qgis:statisticsbycategories", INPUT=layer, VALUES_FIELD_NAME=None, CATEGORIES_FIELD_NAME=[field])
        print(f"CHECK Statistics by categories on {layer.name()}: fields {t.fields().names()}; "
              + "; ".join(f"{f[field]} {f['count']}" for f in t.getFeatures()))
    served = {f["in_kecamatan"] for f in pusk.getFeatures()}
    print(f"CHECK kecamatan: {kec.featureCount()}; without a puskesmas point: {sorted({f['kecamatan'] for f in kec.getFeatures()} - served)}")
    named = {f["kecamatan"].upper() for f in kmk.getFeatures()}
    print(f"  kecamatan not named in the list's kecamatan field: {sorted({f['kecamatan'] for f in kec.getFeatures()} - named)}")
    print("expressions:", json.dumps(EXPRESSIONS, indent=1))
    print("work folder:", WORK)


if __name__ == "__main__":
    main()
    app.exitQgis()
