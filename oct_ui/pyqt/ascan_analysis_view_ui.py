# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'ascan_analysis_view.ui'
##
## Created by: Qt User Interface Compiler version 6.12.0
##
## WARNING! All changes made in this file will be lost when recompiling UI file!
################################################################################

from PySide6.QtCore import (QCoreApplication, QDate, QDateTime, QLocale,
    QMetaObject, QObject, QPoint, QRect,
    QSize, QTime, QUrl, Qt)
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QCursor,
    QFont, QFontDatabase, QGradient, QIcon,
    QImage, QKeySequence, QLinearGradient, QPainter,
    QPalette, QPixmap, QRadialGradient, QTransform)
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDoubleSpinBox,
    QFrame, QGridLayout, QGroupBox, QHBoxLayout,
    QHeaderView, QLabel, QPushButton, QScrollArea,
    QSizePolicy, QSpacerItem, QSplitter, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget)

from oct_ui.ui.widgets.ascan_plot import AScanPlot
from oct_ui.ui.widgets.spectrum_plot import SpectrumPlot

class Ui_AScanAnalysisView(object):
    def setupUi(self, AScanAnalysisView):
        if not AScanAnalysisView.objectName():
            AScanAnalysisView.setObjectName(u"AScanAnalysisView")
        AScanAnalysisView.resize(1000, 1036)
        self.verticalLayout = QVBoxLayout(AScanAnalysisView)
        self.verticalLayout.setSpacing(0)
        self.verticalLayout.setObjectName(u"verticalLayout")
        self.verticalLayout.setContentsMargins(0, 0, 0, 0)
        self.topLayout = QHBoxLayout()
        self.topLayout.setSpacing(8)
        self.topLayout.setObjectName(u"topLayout")
        self.topLayout.setContentsMargins(0, 0, 0, 0)
        self.labelZero = QLabel(AScanAnalysisView)
        self.labelZero.setObjectName(u"labelZero")

        self.topLayout.addWidget(self.labelZero)

        self.comboZero = QComboBox(AScanAnalysisView)
        self.comboZero.setObjectName(u"comboZero")

        self.topLayout.addWidget(self.comboZero)

        self.checkLog = QCheckBox(AScanAnalysisView)
        self.checkLog.setObjectName(u"checkLog")

        self.topLayout.addWidget(self.checkLog)

        self.spacerTop = QSpacerItem(20, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.topLayout.addItem(self.spacerTop)


        self.verticalLayout.addLayout(self.topLayout)

        self.splitterMain = QSplitter(AScanAnalysisView)
        self.splitterMain.setObjectName(u"splitterMain")
        self.splitterMain.setOrientation(Qt.Orientation.Horizontal)
        self.splitterPlots = QSplitter(self.splitterMain)
        self.splitterPlots.setObjectName(u"splitterPlots")
        self.splitterPlots.setOrientation(Qt.Orientation.Vertical)
        self.ascanPlot = AScanPlot(self.splitterPlots)
        self.ascanPlot.setObjectName(u"ascanPlot")
        self.splitterPlots.addWidget(self.ascanPlot)
        self.spectrumPlot = SpectrumPlot(self.splitterPlots)
        self.spectrumPlot.setObjectName(u"spectrumPlot")
        self.splitterPlots.addWidget(self.spectrumPlot)
        self.splitterMain.addWidget(self.splitterPlots)
        self.scrollSide = QScrollArea(self.splitterMain)
        self.scrollSide.setObjectName(u"scrollSide")
        self.scrollSide.setFrameShape(QFrame.Shape.NoFrame)
        self.scrollSide.setWidgetResizable(True)
        self.contentSide = QWidget()
        self.contentSide.setObjectName(u"contentSide")
        self.contentSide.setGeometry(QRect(0, 0, 986, 1003))
        self.sideLayout = QVBoxLayout(self.contentSide)
        self.sideLayout.setSpacing(4)
        self.sideLayout.setObjectName(u"sideLayout")
        self.sideLayout.setContentsMargins(2, 2, 2, 2)
        self.groupPeaks = QGroupBox(self.contentSide)
        self.groupPeaks.setObjectName(u"groupPeaks")
        self.peaksLayout = QVBoxLayout(self.groupPeaks)
        self.peaksLayout.setSpacing(4)
        self.peaksLayout.setObjectName(u"peaksLayout")
        self.peaksLayout.setContentsMargins(4, 4, 4, 4)
        self.tablePeaks = QTableWidget(self.groupPeaks)
        self.tablePeaks.setObjectName(u"tablePeaks")

        self.peaksLayout.addWidget(self.tablePeaks)


        self.sideLayout.addWidget(self.groupPeaks)

        self.groupQuality = QGroupBox(self.contentSide)
        self.groupQuality.setObjectName(u"groupQuality")
        self.qualityLayout = QGridLayout(self.groupQuality)
        self.qualityLayout.setSpacing(4)
        self.qualityLayout.setObjectName(u"qualityLayout")
        self.qualityLayout.setContentsMargins(4, 4, 4, 4)
        self.labelQualityMethod = QLabel(self.groupQuality)
        self.labelQualityMethod.setObjectName(u"labelQualityMethod")

        self.qualityLayout.addWidget(self.labelQualityMethod, 0, 0, 1, 1)

        self.valueQualityMethod = QLabel(self.groupQuality)
        self.valueQualityMethod.setObjectName(u"valueQualityMethod")
        self.valueQualityMethod.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)
        self.valueQualityMethod.setWordWrap(True)

        self.qualityLayout.addWidget(self.valueQualityMethod, 0, 1, 1, 1)

        self.labelQualityMissed = QLabel(self.groupQuality)
        self.labelQualityMissed.setObjectName(u"labelQualityMissed")

        self.qualityLayout.addWidget(self.labelQualityMissed, 1, 0, 1, 1)

        self.valueQualityMissed = QLabel(self.groupQuality)
        self.valueQualityMissed.setObjectName(u"valueQualityMissed")
        self.valueQualityMissed.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.qualityLayout.addWidget(self.valueQualityMissed, 1, 1, 1, 1)

        self.labelQualityRipple = QLabel(self.groupQuality)
        self.labelQualityRipple.setObjectName(u"labelQualityRipple")

        self.qualityLayout.addWidget(self.labelQualityRipple, 2, 0, 1, 1)

        self.valueQualityRipple = QLabel(self.groupQuality)
        self.valueQualityRipple.setObjectName(u"valueQualityRipple")
        self.valueQualityRipple.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.qualityLayout.addWidget(self.valueQualityRipple, 2, 1, 1, 1)

        self.labelQualityResidual = QLabel(self.groupQuality)
        self.labelQualityResidual.setObjectName(u"labelQualityResidual")

        self.qualityLayout.addWidget(self.labelQualityResidual, 3, 0, 1, 1)

        self.valueQualityResidual = QLabel(self.groupQuality)
        self.valueQualityResidual.setObjectName(u"valueQualityResidual")
        self.valueQualityResidual.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.qualityLayout.addWidget(self.valueQualityResidual, 3, 1, 1, 1)

        self.labelQualityNotes = QLabel(self.groupQuality)
        self.labelQualityNotes.setObjectName(u"labelQualityNotes")

        self.qualityLayout.addWidget(self.labelQualityNotes, 4, 0, 1, 1)

        self.valueQualityNotes = QLabel(self.groupQuality)
        self.valueQualityNotes.setObjectName(u"valueQualityNotes")
        self.valueQualityNotes.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)
        self.valueQualityNotes.setWordWrap(True)

        self.qualityLayout.addWidget(self.valueQualityNotes, 4, 1, 1, 1)


        self.sideLayout.addWidget(self.groupQuality)

        self.groupMarkers = QGroupBox(self.contentSide)
        self.groupMarkers.setObjectName(u"groupMarkers")
        self.markersLayout = QGridLayout(self.groupMarkers)
        self.markersLayout.setSpacing(4)
        self.markersLayout.setObjectName(u"markersLayout")
        self.markersLayout.setContentsMargins(4, 4, 4, 4)
        self.labelMarker1 = QLabel(self.groupMarkers)
        self.labelMarker1.setObjectName(u"labelMarker1")

        self.markersLayout.addWidget(self.labelMarker1, 0, 0, 1, 1)

        self.valueMarker1 = QLabel(self.groupMarkers)
        self.valueMarker1.setObjectName(u"valueMarker1")
        self.valueMarker1.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.markersLayout.addWidget(self.valueMarker1, 0, 1, 1, 1)

        self.labelMarker2 = QLabel(self.groupMarkers)
        self.labelMarker2.setObjectName(u"labelMarker2")

        self.markersLayout.addWidget(self.labelMarker2, 1, 0, 1, 1)

        self.valueMarker2 = QLabel(self.groupMarkers)
        self.valueMarker2.setObjectName(u"valueMarker2")
        self.valueMarker2.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.markersLayout.addWidget(self.valueMarker2, 1, 1, 1, 1)

        self.checkMarker3 = QCheckBox(self.groupMarkers)
        self.checkMarker3.setObjectName(u"checkMarker3")

        self.markersLayout.addWidget(self.checkMarker3, 2, 0, 1, 1)

        self.valueMarker3 = QLabel(self.groupMarkers)
        self.valueMarker3.setObjectName(u"valueMarker3")
        self.valueMarker3.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.markersLayout.addWidget(self.valueMarker3, 2, 1, 1, 1)

        self.labelDelta12 = QLabel(self.groupMarkers)
        self.labelDelta12.setObjectName(u"labelDelta12")

        self.markersLayout.addWidget(self.labelDelta12, 3, 0, 1, 1)

        self.valueDelta12 = QLabel(self.groupMarkers)
        self.valueDelta12.setObjectName(u"valueDelta12")
        self.valueDelta12.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.markersLayout.addWidget(self.valueDelta12, 3, 1, 1, 1)

        self.labelDelta23 = QLabel(self.groupMarkers)
        self.labelDelta23.setObjectName(u"labelDelta23")

        self.markersLayout.addWidget(self.labelDelta23, 4, 0, 1, 1)

        self.valueDelta23 = QLabel(self.groupMarkers)
        self.valueDelta23.setObjectName(u"valueDelta23")
        self.valueDelta23.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.markersLayout.addWidget(self.valueDelta23, 4, 1, 1, 1)

        self.labelGroupIndex = QLabel(self.groupMarkers)
        self.labelGroupIndex.setObjectName(u"labelGroupIndex")

        self.markersLayout.addWidget(self.labelGroupIndex, 5, 0, 1, 1)

        self.spinGroupIndex = QDoubleSpinBox(self.groupMarkers)
        self.spinGroupIndex.setObjectName(u"spinGroupIndex")
        self.spinGroupIndex.setKeyboardTracking(False)
        self.spinGroupIndex.setDecimals(3)
        self.spinGroupIndex.setMinimum(1.000000000000000)
        self.spinGroupIndex.setMaximum(4.000000000000000)
        self.spinGroupIndex.setSingleStep(0.010000000000000)
        self.spinGroupIndex.setValue(1.500000000000000)

        self.markersLayout.addWidget(self.spinGroupIndex, 5, 1, 1, 1)

        self.labelGeometric = QLabel(self.groupMarkers)
        self.labelGeometric.setObjectName(u"labelGeometric")

        self.markersLayout.addWidget(self.labelGeometric, 6, 0, 1, 1)

        self.valueGeometric = QLabel(self.groupMarkers)
        self.valueGeometric.setObjectName(u"valueGeometric")
        self.valueGeometric.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.markersLayout.addWidget(self.valueGeometric, 6, 1, 1, 1)


        self.sideLayout.addWidget(self.groupMarkers)

        self.groupGroupIndex = QGroupBox(self.contentSide)
        self.groupGroupIndex.setObjectName(u"groupGroupIndex")
        self.indexLayout = QGridLayout(self.groupGroupIndex)
        self.indexLayout.setSpacing(4)
        self.indexLayout.setObjectName(u"indexLayout")
        self.indexLayout.setContentsMargins(4, 4, 4, 4)
        self.labelOptical = QLabel(self.groupGroupIndex)
        self.labelOptical.setObjectName(u"labelOptical")

        self.indexLayout.addWidget(self.labelOptical, 0, 0, 1, 1)

        self.spinOptical = QDoubleSpinBox(self.groupGroupIndex)
        self.spinOptical.setObjectName(u"spinOptical")
        self.spinOptical.setKeyboardTracking(False)
        self.spinOptical.setDecimals(2)
        self.spinOptical.setMinimum(0.000000000000000)
        self.spinOptical.setMaximum(25000.000000000000000)
        self.spinOptical.setSingleStep(1.000000000000000)
        self.spinOptical.setValue(0.000000000000000)

        self.indexLayout.addWidget(self.spinOptical, 0, 1, 1, 1)

        self.buttonFromMarkers = QPushButton(self.groupGroupIndex)
        self.buttonFromMarkers.setObjectName(u"buttonFromMarkers")

        self.indexLayout.addWidget(self.buttonFromMarkers, 1, 0, 1, 2)

        self.labelMechanical = QLabel(self.groupGroupIndex)
        self.labelMechanical.setObjectName(u"labelMechanical")

        self.indexLayout.addWidget(self.labelMechanical, 2, 0, 1, 1)

        self.spinMechanical = QDoubleSpinBox(self.groupGroupIndex)
        self.spinMechanical.setObjectName(u"spinMechanical")
        self.spinMechanical.setKeyboardTracking(False)
        self.spinMechanical.setDecimals(2)
        self.spinMechanical.setMinimum(0.000000000000000)
        self.spinMechanical.setMaximum(25000.000000000000000)
        self.spinMechanical.setSingleStep(1.000000000000000)
        self.spinMechanical.setValue(0.000000000000000)

        self.indexLayout.addWidget(self.spinMechanical, 2, 1, 1, 1)

        self.labelNg66 = QLabel(self.groupGroupIndex)
        self.labelNg66.setObjectName(u"labelNg66")

        self.indexLayout.addWidget(self.labelNg66, 3, 0, 1, 1)

        self.valueNg66 = QLabel(self.groupGroupIndex)
        self.valueNg66.setObjectName(u"valueNg66")
        self.valueNg66.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.indexLayout.addWidget(self.valueNg66, 3, 1, 1, 1)

        self.labelOuter = QLabel(self.groupGroupIndex)
        self.labelOuter.setObjectName(u"labelOuter")

        self.indexLayout.addWidget(self.labelOuter, 4, 0, 1, 1)

        self.spinOuter = QDoubleSpinBox(self.groupGroupIndex)
        self.spinOuter.setObjectName(u"spinOuter")
        self.spinOuter.setKeyboardTracking(False)
        self.spinOuter.setDecimals(2)
        self.spinOuter.setMinimum(0.000000000000000)
        self.spinOuter.setMaximum(25000.000000000000000)
        self.spinOuter.setSingleStep(1.000000000000000)
        self.spinOuter.setValue(0.000000000000000)

        self.indexLayout.addWidget(self.spinOuter, 4, 1, 1, 1)

        self.labelAir = QLabel(self.groupGroupIndex)
        self.labelAir.setObjectName(u"labelAir")

        self.indexLayout.addWidget(self.labelAir, 5, 0, 1, 1)

        self.spinAir = QDoubleSpinBox(self.groupGroupIndex)
        self.spinAir.setObjectName(u"spinAir")
        self.spinAir.setKeyboardTracking(False)
        self.spinAir.setDecimals(2)
        self.spinAir.setMinimum(0.000000000000000)
        self.spinAir.setMaximum(25000.000000000000000)
        self.spinAir.setSingleStep(1.000000000000000)
        self.spinAir.setValue(0.000000000000000)

        self.indexLayout.addWidget(self.spinAir, 5, 1, 1, 1)

        self.labelNg67 = QLabel(self.groupGroupIndex)
        self.labelNg67.setObjectName(u"labelNg67")

        self.indexLayout.addWidget(self.labelNg67, 6, 0, 1, 1)

        self.valueNg67 = QLabel(self.groupGroupIndex)
        self.valueNg67.setObjectName(u"valueNg67")
        self.valueNg67.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.indexLayout.addWidget(self.valueNg67, 6, 1, 1, 1)

        self.buttonApplyIndex = QPushButton(self.groupGroupIndex)
        self.buttonApplyIndex.setObjectName(u"buttonApplyIndex")

        self.indexLayout.addWidget(self.buttonApplyIndex, 7, 0, 1, 2)


        self.sideLayout.addWidget(self.groupGroupIndex)

        self.groupFringe = QGroupBox(self.contentSide)
        self.groupFringe.setObjectName(u"groupFringe")
        self.fringeLayout = QGridLayout(self.groupFringe)
        self.fringeLayout.setSpacing(4)
        self.fringeLayout.setObjectName(u"fringeLayout")
        self.fringeLayout.setContentsMargins(4, 4, 4, 4)
        self.labelFringes = QLabel(self.groupFringe)
        self.labelFringes.setObjectName(u"labelFringes")

        self.fringeLayout.addWidget(self.labelFringes, 0, 0, 1, 1)

        self.spinFringes = QDoubleSpinBox(self.groupFringe)
        self.spinFringes.setObjectName(u"spinFringes")
        self.spinFringes.setKeyboardTracking(False)
        self.spinFringes.setDecimals(1)
        self.spinFringes.setMinimum(0.000000000000000)
        self.spinFringes.setMaximum(100000.000000000000000)
        self.spinFringes.setSingleStep(1.000000000000000)
        self.spinFringes.setValue(0.000000000000000)

        self.fringeLayout.addWidget(self.spinFringes, 0, 1, 1, 1)

        self.labelWavelength = QLabel(self.groupFringe)
        self.labelWavelength.setObjectName(u"labelWavelength")

        self.fringeLayout.addWidget(self.labelWavelength, 1, 0, 1, 1)

        self.valueWavelength = QLabel(self.groupFringe)
        self.valueWavelength.setObjectName(u"valueWavelength")
        self.valueWavelength.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.fringeLayout.addWidget(self.valueWavelength, 1, 1, 1, 1)


        self.sideLayout.addWidget(self.groupFringe)

        self.groupSpectrum = QGroupBox(self.contentSide)
        self.groupSpectrum.setObjectName(u"groupSpectrum")
        self.spectrumLayout = QGridLayout(self.groupSpectrum)
        self.spectrumLayout.setSpacing(4)
        self.spectrumLayout.setObjectName(u"spectrumLayout")
        self.spectrumLayout.setContentsMargins(4, 4, 4, 4)
        self.labelCentroid = QLabel(self.groupSpectrum)
        self.labelCentroid.setObjectName(u"labelCentroid")

        self.spectrumLayout.addWidget(self.labelCentroid, 0, 0, 1, 1)

        self.valueCentroid = QLabel(self.groupSpectrum)
        self.valueCentroid.setObjectName(u"valueCentroid")
        self.valueCentroid.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.spectrumLayout.addWidget(self.valueCentroid, 0, 1, 1, 1)

        self.labelBandwidth = QLabel(self.groupSpectrum)
        self.labelBandwidth.setObjectName(u"labelBandwidth")

        self.spectrumLayout.addWidget(self.labelBandwidth, 1, 0, 1, 1)

        self.valueBandwidth = QLabel(self.groupSpectrum)
        self.valueBandwidth.setObjectName(u"valueBandwidth")
        self.valueBandwidth.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.spectrumLayout.addWidget(self.valueBandwidth, 1, 1, 1, 1)

        self.labelLcTheory = QLabel(self.groupSpectrum)
        self.labelLcTheory.setObjectName(u"labelLcTheory")

        self.spectrumLayout.addWidget(self.labelLcTheory, 2, 0, 1, 1)

        self.valueLcTheory = QLabel(self.groupSpectrum)
        self.valueLcTheory.setObjectName(u"valueLcTheory")
        self.valueLcTheory.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.spectrumLayout.addWidget(self.valueLcTheory, 2, 1, 1, 1)

        self.labelLcMeasured = QLabel(self.groupSpectrum)
        self.labelLcMeasured.setObjectName(u"labelLcMeasured")

        self.spectrumLayout.addWidget(self.labelLcMeasured, 3, 0, 1, 1)

        self.valueLcMeasured = QLabel(self.groupSpectrum)
        self.valueLcMeasured.setObjectName(u"valueLcMeasured")
        self.valueLcMeasured.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.spectrumLayout.addWidget(self.valueLcMeasured, 3, 1, 1, 1)


        self.sideLayout.addWidget(self.groupSpectrum)

        self.spacerSide = QSpacerItem(20, 20, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.sideLayout.addItem(self.spacerSide)

        self.scrollSide.setWidget(self.contentSide)
        self.splitterMain.addWidget(self.scrollSide)

        self.verticalLayout.addWidget(self.splitterMain)

        self.verticalLayout.setStretch(1, 1)

        self.retranslateUi(AScanAnalysisView)

        QMetaObject.connectSlotsByName(AScanAnalysisView)
    # setupUi

    def retranslateUi(self, AScanAnalysisView):
        self.labelZero.setText(QCoreApplication.translate("AScanAnalysisView", u"Nullpunkt", None))
        self.checkLog.setText(QCoreApplication.translate("AScanAnalysisView", u"Logarithmisch (dB)", None))
        self.groupPeaks.setTitle(QCoreApplication.translate("AScanAnalysisView", u"Peaks", None))
        self.groupQuality.setTitle(QCoreApplication.translate("AScanAnalysisView", u"Qualit\u00e4t", None))
        self.labelQualityMethod.setText(QCoreApplication.translate("AScanAnalysisView", u"Methode", None))
        self.labelQualityMissed.setText(QCoreApplication.translate("AScanAnalysisView", u"Verpasste Bilder", None))
        self.labelQualityRipple.setText(QCoreApplication.translate("AScanAnalysisView", u"Geschwindigkeits-Welligkeit", None))
        self.labelQualityResidual.setText(QCoreApplication.translate("AScanAnalysisView", u"Positionsresiduum (RMS)", None))
        self.labelQualityNotes.setText(QCoreApplication.translate("AScanAnalysisView", u"Hinweise", None))
        self.groupMarkers.setTitle(QCoreApplication.translate("AScanAnalysisView", u"Marker", None))
        self.labelMarker1.setText(QCoreApplication.translate("AScanAnalysisView", u"Marker 1", None))
        self.labelMarker2.setText(QCoreApplication.translate("AScanAnalysisView", u"Marker 2", None))
        self.checkMarker3.setText(QCoreApplication.translate("AScanAnalysisView", u"Marker 3", None))
        self.labelDelta12.setText(QCoreApplication.translate("AScanAnalysisView", u"\u0394z 1\u20132", None))
        self.labelDelta23.setText(QCoreApplication.translate("AScanAnalysisView", u"\u0394z 2\u20133", None))
        self.labelGroupIndex.setText(QCoreApplication.translate("AScanAnalysisView", u"Gruppenindex n_G", None))
#if QT_CONFIG(tooltip)
        self.spinGroupIndex.setToolTip(QCoreApplication.translate("AScanAnalysisView", u"Zur Umrechnung der optischen Dicke (Stage-Weg) in die geometrische Dicke", None))
#endif // QT_CONFIG(tooltip)
        self.labelGeometric.setText(QCoreApplication.translate("AScanAnalysisView", u"Geometrisch 1\u20132", None))
        self.groupGroupIndex.setTitle(QCoreApplication.translate("AScanAnalysisView", u"Gruppenindex-Rechner", None))
        self.labelOptical.setText(QCoreApplication.translate("AScanAnalysisView", u"Optische Dicke z_G", None))
        self.spinOptical.setSuffix(QCoreApplication.translate("AScanAnalysisView", u" \u00b5m", None))
        self.buttonFromMarkers.setText(QCoreApplication.translate("AScanAnalysisView", u"aus Markern", None))
#if QT_CONFIG(tooltip)
        self.labelMechanical.setToolTip(QCoreApplication.translate("AScanAnalysisView", u"Mechanische Dicke s_G", None))
#endif // QT_CONFIG(tooltip)
        self.labelMechanical.setText(QCoreApplication.translate("AScanAnalysisView", u"Mech. Dicke s_G", None))
        self.spinMechanical.setSuffix(QCoreApplication.translate("AScanAnalysisView", u" \u00b5m", None))
        self.labelNg66.setText(QCoreApplication.translate("AScanAnalysisView", u"n_G (Gl. 66)", None))
        self.labelOuter.setText(QCoreApplication.translate("AScanAnalysisView", u"Abstand z\u2081", None))
#if QT_CONFIG(tooltip)
        self.spinOuter.setToolTip(QCoreApplication.translate("AScanAnalysisView", u"Abstand der \u00e4u\u00dferen Grenzfl\u00e4chen (Stage-Weg)", None))
#endif // QT_CONFIG(tooltip)
        self.spinOuter.setSuffix(QCoreApplication.translate("AScanAnalysisView", u" \u00b5m", None))
        self.labelAir.setText(QCoreApplication.translate("AScanAnalysisView", u"Luftspalt z_A", None))
        self.spinAir.setSuffix(QCoreApplication.translate("AScanAnalysisView", u" \u00b5m", None))
        self.labelNg67.setText(QCoreApplication.translate("AScanAnalysisView", u"n_G (Gl. 67)", None))
#if QT_CONFIG(tooltip)
        self.buttonApplyIndex.setToolTip(QCoreApplication.translate("AScanAnalysisView", u"Gruppenindex aus Gl. 66 als n_G f\u00fcr die Marker verwenden", None))
#endif // QT_CONFIG(tooltip)
        self.buttonApplyIndex.setText(QCoreApplication.translate("AScanAnalysisView", u"\u00dcbernehmen", None))
        self.groupFringe.setTitle(QCoreApplication.translate("AScanAnalysisView", u"Wellenl\u00e4nge aus Streifenzahl", None))
        self.labelFringes.setText(QCoreApplication.translate("AScanAnalysisView", u"Streifen N", None))
        self.labelWavelength.setText(QCoreApplication.translate("AScanAnalysisView", u"\u03bb = 2 \u0394z / N", None))
        self.groupSpectrum.setTitle(QCoreApplication.translate("AScanAnalysisView", u"Spektrum", None))
        self.labelCentroid.setText(QCoreApplication.translate("AScanAnalysisView", u"Schwerpunkt \u03bb\u2080", None))
        self.labelBandwidth.setText(QCoreApplication.translate("AScanAnalysisView", u"Bandbreite \u0394\u03bb (FWHM)", None))
        self.labelLcTheory.setText(QCoreApplication.translate("AScanAnalysisView", u"l_c theoretisch", None))
        self.labelLcMeasured.setText(QCoreApplication.translate("AScanAnalysisView", u"l_c gemessen", None))
        pass
    # retranslateUi

