"""The model of Chapter 13, built in code exactly as the chapter builds it in the Model Designer.

Used by qgis/check_ch13.py and qgis/shots_ch13.py. Importing it starts nothing.
"""
from qgis.PyQt.QtCore import QPointF, Qt
from qgis.core import (QgsProcessing, QgsProcessingModelAlgorithm, QgsProcessingModelChildAlgorithm,
                       QgsProcessingModelChildParameterSource, QgsProcessingModelOutput, QgsProcessingModelParameter,
                       QgsProcessingParameterFeatureSource, QgsProcessingParameterNumber, QgsProcessingParameterRasterLayer)

POP_RES = 0.00083333333
FAR = 100000000          # seconds: about three years, past any limit
# the Model Designer names a model output after its label
OVER = "seconds_past_the_limit_with_the_candidate"
RESULT = "candidate_with_the_people_beyond"


def build_model(formula_as_value=False, fill=True):
    """The model of Chapter 13, as the Model Designer would save it.

    formula_as_value: the Formula of the last step typed as a plain Value instead of a Pre-calculated Value (the
    mistake the chapter warns about; the check runs it once).
    fill=False: without the Fill NoData cells step (the check shows what goes wrong in the rainy season)."""
    m = QgsProcessingModelAlgorithm("pustu_upgrade", "sumba")
    S = QgsProcessingModelChildParameterSource
    # boxes show only their title, as the Model Designer draws a tool added by hand; the steps go down in a column

    def param(defn, x, y):
        # the Model Designer names an input after its description (QgsModelDesignerDialog::autoGenerateParameterName),
        # and a Number input's variable is @ and that name
        assert defn.name() == QgsProcessingModelAlgorithm.safeName(defn.description()).lower(), defn.name()
        p = QgsProcessingModelParameter(defn.name())
        p.setPosition(QPointF(x, y))
        p.setLinksCollapsed(Qt.Edge.BottomEdge, True)
        m.addModelParameter(defn, p)

    param(QgsProcessingParameterFeatureSource("candidate", "Candidate", [QgsProcessing.SourceType.TypeVectorPoint]), 110, 60)
    param(QgsProcessingParameterRasterLayer("friction", "Friction"), 330, 60)
    param(QgsProcessingParameterRasterLayer("seconds_past_the_limit_now", "Seconds past the limit now"), 550, 60)
    param(QgsProcessingParameterNumber("limit_for_the_candidate_seconds", "Limit for the candidate, seconds", QgsProcessingParameterNumber.Type.Integer, 7200), 770, 60)
    param(QgsProcessingParameterRasterLayer("population", "Population"), 990, 60)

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

    child("rcost", "grass:r.cost", "r.cost from the candidate", 330, 170,
          input=S.fromModelParameter("friction"), start_points=S.fromModelParameter("candidate"),
          **{"-k": S.fromStaticValue(True), "-n": S.fromStaticValue(True)})
    # where the candidate cannot be reached at all (across a river closed in the rainy season), r.cost leaves no
    # value, and min() with no value gives no value: fill those cells with a time far past any limit
    if fill:
        child("fill", "native:fillnodata", "Fill NoData cells", 330, 280,
              INPUT=S.fromChildOutput("rcost", "output"), BAND=S.fromStaticValue(1), FILL_VALUE=S.fromStaticValue(FAR))
    child("over_new", "native:modelerrastercalc", "Seconds past the limit with the candidate", 550, 390,
          output=("over_new", "OUTPUT", "Seconds past the limit with the candidate"),
                 LAYERS=[S.fromModelParameter("seconds_past_the_limit_now"), S.fromChildOutput("fill", "OUTPUT") if fill else S.fromChildOutput("rcost", "output")],
                 EXPRESSION=S.fromExpression("'min(\"A@1\", \"B@1\" - ' || @limit_for_the_candidate_seconds || ')'"))
    child("grow", "grass:r.grow", "r.grow 2.5 cells", 550, 500,
          input=S.fromChildOutput("over_new", "OUTPUT"), radius=S.fromStaticValue(2.5), metric=S.fromStaticValue(0))
    child("warp", "gdal:warpreproject", "Warp onto the population grid", 550, 610,
          INPUT=S.fromChildOutput("grow", "output"), TARGET_CRS=S.fromStaticValue("EPSG:4326"),
          RESAMPLING=S.fromStaticValue(0), TARGET_RESOLUTION=S.fromStaticValue(POP_RES),
          TARGET_EXTENT=S.fromModelParameter("population"),
          TARGET_EXTENT_CRS=S.fromStaticValue("EPSG:4326"))
    child("people", "native:modelerrastercalc", "People beyond the limit", 770, 720,
          LAYERS=[S.fromModelParameter("population"), S.fromChildOutput("warp", "OUTPUT")],
          EXPRESSION=S.fromStaticValue('"A@1" * ("B@1" > 0)'), CRS=S.fromStaticValue("EPSG:4326"))
    child("stats", "native:rasterlayerstatistics", "Raster layer statistics", 770, 830,
          INPUT=S.fromChildOutput("people", "OUTPUT"), BAND=S.fromStaticValue(1))
    child("result", "native:fieldcalculator", "Write the count into the candidate", 330, 950,
          output=("result", "OUTPUT", "Candidate with the people beyond"),
                INPUT=S.fromModelParameter("candidate"), FIELD_NAME=S.fromStaticValue("beyond"),
                FIELD_TYPE=S.fromStaticValue(0), FIELD_LENGTH=S.fromStaticValue(12), FIELD_PRECISION=S.fromStaticValue(1),
                FORMULA=(S.fromStaticValue if formula_as_value else S.fromExpression)("@Raster_layer_statistics_SUM"))
    m.updateDestinationParameters()
    return m
