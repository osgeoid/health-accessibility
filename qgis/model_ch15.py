"""The model of Chapter 15, built in code exactly as the chapter builds it in the Model Designer.

The loss model: one puskesmas taken away, r.cost from the puskesmas of its class that are left, and the people then
beyond the limit. Used by qgis/check_ch15.py and qgis/shots_ch15.py. Importing it starts nothing.
"""
from qgis.PyQt.QtCore import QPointF, Qt
from qgis.core import (QgsProcessing, QgsProcessingModelAlgorithm, QgsProcessingModelChildAlgorithm,
                       QgsProcessingModelChildParameterSource, QgsProcessingModelOutput, QgsProcessingModelParameter,
                       QgsProcessingParameterFeatureSource, QgsProcessingParameterNumber, QgsProcessingParameterRasterLayer)

from model_ch13 import FAR, POP_RES

# the Model Designer names a model output after its label
OVER = "seconds_past_the_limit_without_it"
RESULT = "lost_puskesmas_with_the_people_beyond"


def build_model(fill=True):
    """The model of Chapter 15, as the Model Designer would save it.

    fill=False: without the Fill NoData cells step (the check shows what it changes)."""
    m = QgsProcessingModelAlgorithm("puskesmas_loss", "sumba")
    S = QgsProcessingModelChildParameterSource

    def param(defn, x, y):
        # the Model Designer names an input after its description (QgsModelDesignerDialog::autoGenerateParameterName),
        # and a Number input's variable is @ and that name
        assert defn.name() == QgsProcessingModelAlgorithm.safeName(defn.description()).lower(), defn.name()
        p = QgsProcessingModelParameter(defn.name())
        p.setPosition(QPointF(x, y))
        p.setLinksCollapsed(Qt.Edge.BottomEdge, True)
        m.addModelParameter(defn, p)

    Int = QgsProcessingParameterNumber.Type.Integer
    point = [QgsProcessing.SourceType.TypeVectorPoint]
    param(QgsProcessingParameterFeatureSource("lost_puskesmas", "Lost puskesmas", point), 110, 60)
    param(QgsProcessingParameterFeatureSource("puskesmas_of_its_class", "Puskesmas of its class", point), 330, 60)
    param(QgsProcessingParameterRasterLayer("friction", "Friction"), 550, 60)
    param(QgsProcessingParameterNumber("limit_of_its_class_seconds", "Limit of its class, seconds", Int, 7200), 770, 60)
    param(QgsProcessingParameterRasterLayer("time_to_the_other_class", "Time to the other class"), 990, 60)
    param(QgsProcessingParameterNumber("limit_of_the_other_class_seconds", "Limit of the other class, seconds", Int, 3600), 1210, 60)
    param(QgsProcessingParameterRasterLayer("population", "Population"), 1430, 60)

    def child(cid, alg, desc, x, y, output=None, **sources):
        c = QgsProcessingModelChildAlgorithm(alg)
        c.setChildId(cid)
        c.setDescription(desc)
        c.setPosition(QPointF(x, y))
        c.setLinksCollapsed(Qt.Edge.TopEdge, True)
        c.setLinksCollapsed(Qt.Edge.BottomEdge, True)
        for k, v in sources.items():
            c.addParameterSources(k, v if isinstance(v, list) else [v])
        if output:
            name, child_output, label = output
            o = QgsProcessingModelOutput(name, label)
            o.setChildId(cid)
            o.setChildOutputName(child_output)
            o.setPosition(QPointF(x + 260, y + 50))
            c.setModelOutputs({name: o})
        m.addChildAlgorithm(c)

    # predicate 2 = disjoint: every puskesmas of the class except the one at the lost point
    child("left", "native:extractbylocation", "Puskesmas left", 330, 170,
          INPUT=S.fromModelParameter("puskesmas_of_its_class"), PREDICATE=S.fromStaticValue([2]), INTERSECT=S.fromModelParameter("lost_puskesmas"))
    child("rcost", "grass:r.cost", "r.cost from the puskesmas left", 550, 280,
          input=S.fromModelParameter("friction"), start_points=S.fromChildOutput("left", "OUTPUT"),
          **{"-k": S.fromStaticValue(True), "-n": S.fromStaticValue(True)})
    # where no puskesmas of the class is left within reach (across a closed river), r.cost leaves no value: as in
    # Chapter 13, a time far past any limit, so the other class can still serve those cells
    if fill:
        child("fill", "native:fillnodata", "Fill NoData cells", 550, 390,
              INPUT=S.fromChildOutput("rcost", "output"), BAND=S.fromStaticValue(1), FILL_VALUE=S.fromStaticValue(FAR))
    child("over_new", "native:modelerrastercalc", "Seconds past the limit without it", 770, 500,
          output=("over_new", "OUTPUT", "Seconds past the limit without it"),
          LAYERS=[S.fromModelParameter("time_to_the_other_class"),
                  S.fromChildOutput("fill", "OUTPUT") if fill else S.fromChildOutput("rcost", "output")],
          EXPRESSION=S.fromExpression("'min(\"A@1\" - ' || @limit_of_the_other_class_seconds || ', \"B@1\" - ' || @limit_of_its_class_seconds || ')'"))
    child("grow", "grass:r.grow", "r.grow 2.5 cells", 770, 610,
          input=S.fromChildOutput("over_new", "OUTPUT"), radius=S.fromStaticValue(2.5), metric=S.fromStaticValue(0))
    child("warp", "gdal:warpreproject", "Warp onto the population grid", 770, 720,
          INPUT=S.fromChildOutput("grow", "output"), TARGET_CRS=S.fromStaticValue("EPSG:4326"),
          RESAMPLING=S.fromStaticValue(0), TARGET_RESOLUTION=S.fromStaticValue(POP_RES),
          TARGET_EXTENT=S.fromModelParameter("population"), TARGET_EXTENT_CRS=S.fromStaticValue("EPSG:4326"))
    child("people", "native:modelerrastercalc", "People beyond the limit", 990, 830,
          LAYERS=[S.fromModelParameter("population"), S.fromChildOutput("warp", "OUTPUT")],
          EXPRESSION=S.fromStaticValue('"A@1" * ("B@1" > 0)'), CRS=S.fromStaticValue("EPSG:4326"))
    child("stats", "native:rasterlayerstatistics", "Raster layer statistics", 990, 940,
          INPUT=S.fromChildOutput("people", "OUTPUT"), BAND=S.fromStaticValue(1))
    child("result", "native:fieldcalculator", "Write the count into the lost puskesmas", 330, 1050,
          output=("result", "OUTPUT", "Lost puskesmas with the people beyond"),
          INPUT=S.fromModelParameter("lost_puskesmas"), FIELD_NAME=S.fromStaticValue("beyond"),
          FIELD_TYPE=S.fromStaticValue(0), FIELD_LENGTH=S.fromStaticValue(12), FIELD_PRECISION=S.fromStaticValue(1),
          FORMULA=S.fromExpression("@Raster_layer_statistics_SUM"))
    m.updateDestinationParameters()
    return m
