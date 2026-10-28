# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'live_tab.ui'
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
from PySide6.QtWidgets import (QApplication, QCheckBox, QDoubleSpinBox, QFrame,
    QGroupBox, QHBoxLayout, QLabel, QProgressBar,
    QPushButton, QRadioButton, QSizePolicy, QSpacerItem,
    QSpinBox, QSplitter, QVBoxLayout, QWidget)

from oct_ui.ui.widgets.camera_view import CameraView
from oct_ui.ui.widgets.fringe_plot import FringePlot
from oct_ui.ui.widgets.profile_plot import ProfilePlot

class Ui_LiveTab(object):
    def setupUi(self, LiveTab):
        if not LiveTab.objectName():
            LiveTab.setObjectName(u"LiveTab")
        LiveTab.resize(900, 700)
        self.verticalLayout = QVBoxLayout(LiveTab)
        self.verticalLayout.setSpacing(4)
        self.verticalLayout.setObjectName(u"verticalLayout")
        self.verticalLayout.setContentsMargins(4, 4, 4, 4)
        self.stripLayout = QHBoxLayout()
        self.stripLayout.setSpacing(8)
        self.stripLayout.setObjectName(u"stripLayout")
        self.stripLayout.setContentsMargins(0, 0, 0, 0)
        self.labelStrip = QLabel(LiveTab)
        self.labelStrip.setObjectName(u"labelStrip")

        self.stripLayout.addWidget(self.labelStrip)

        self.radioStripHorizontal = QRadioButton(LiveTab)
        self.radioStripHorizontal.setObjectName(u"radioStripHorizontal")
        self.radioStripHorizontal.setChecked(True)

        self.stripLayout.addWidget(self.radioStripHorizontal)

        self.radioStripVertical = QRadioButton(LiveTab)
        self.radioStripVertical.setObjectName(u"radioStripVertical")

        self.stripLayout.addWidget(self.radioStripVertical)

        self.labelStripWidth = QLabel(LiveTab)
        self.labelStripWidth.setObjectName(u"labelStripWidth")

        self.stripLayout.addWidget(self.labelStripWidth)

        self.spinStripWidth = QSpinBox(LiveTab)
        self.spinStripWidth.setObjectName(u"spinStripWidth")
        self.spinStripWidth.setMinimum(1)
        self.spinStripWidth.setMaximum(512)
        self.spinStripWidth.setValue(8)

        self.stripLayout.addWidget(self.spinStripWidth)

        self.spacerStrip = QSpacerItem(20, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.stripLayout.addItem(self.spacerStrip)


        self.verticalLayout.addLayout(self.stripLayout)

        self.viewLayout = QHBoxLayout()
        self.viewLayout.setSpacing(8)
        self.viewLayout.setObjectName(u"viewLayout")
        self.viewLayout.setContentsMargins(0, 0, 0, 0)
        self.checkAutoLevels = QCheckBox(LiveTab)
        self.checkAutoLevels.setObjectName(u"checkAutoLevels")

        self.viewLayout.addWidget(self.checkAutoLevels)

        self.buttonClearPixel = QPushButton(LiveTab)
        self.buttonClearPixel.setObjectName(u"buttonClearPixel")
        self.buttonClearPixel.setEnabled(False)

        self.viewLayout.addWidget(self.buttonClearPixel)

        self.line = QFrame(LiveTab)
        self.line.setObjectName(u"line")
        self.line.setFrameShape(QFrame.Shape.VLine)
        self.line.setFrameShadow(QFrame.Shadow.Sunken)

        self.viewLayout.addWidget(self.line)

        self.spacerView = QSpacerItem(20, 20, QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Minimum)

        self.viewLayout.addItem(self.spacerView)

        self.labelRoi = QLabel(LiveTab)
        self.labelRoi.setObjectName(u"labelRoi")

        self.viewLayout.addWidget(self.labelRoi)

        self.checkSelectRoi = QCheckBox(LiveTab)
        self.checkSelectRoi.setObjectName(u"checkSelectRoi")

        self.viewLayout.addWidget(self.checkSelectRoi)

        self.buttonRoiFull = QPushButton(LiveTab)
        self.buttonRoiFull.setObjectName(u"buttonRoiFull")

        self.viewLayout.addWidget(self.buttonRoiFull)

        self.buttonRoiClear = QPushButton(LiveTab)
        self.buttonRoiClear.setObjectName(u"buttonRoiClear")
        self.buttonRoiClear.setEnabled(False)

        self.viewLayout.addWidget(self.buttonRoiClear)

        self.valueRoi = QLabel(LiveTab)
        self.valueRoi.setObjectName(u"valueRoi")
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(self.valueRoi.sizePolicy().hasHeightForWidth())
        self.valueRoi.setSizePolicy(sizePolicy)

        self.viewLayout.addWidget(self.valueRoi)

        self.viewLayout.setStretch(8, 1)

        self.verticalLayout.addLayout(self.viewLayout)

        self.valuePicked = QLabel(LiveTab)
        self.valuePicked.setObjectName(u"valuePicked")
        sizePolicy.setHeightForWidth(self.valuePicked.sizePolicy().hasHeightForWidth())
        self.valuePicked.setSizePolicy(sizePolicy)

        self.verticalLayout.addWidget(self.valuePicked)

        self.groupFringe = QGroupBox(LiveTab)
        self.groupFringe.setObjectName(u"groupFringe")
        self.fringeLayout = QVBoxLayout(self.groupFringe)
        self.fringeLayout.setSpacing(4)
        self.fringeLayout.setObjectName(u"fringeLayout")
        self.fringeLayout.setContentsMargins(4, 4, 4, 4)
        self.searchLayout = QHBoxLayout()
        self.searchLayout.setSpacing(6)
        self.searchLayout.setObjectName(u"searchLayout")
        self.searchLayout.setContentsMargins(0, 0, 0, 0)
        self.labelSearchRange = QLabel(self.groupFringe)
        self.labelSearchRange.setObjectName(u"labelSearchRange")

        self.searchLayout.addWidget(self.labelSearchRange)

        self.spinSearchRange = QDoubleSpinBox(self.groupFringe)
        self.spinSearchRange.setObjectName(u"spinSearchRange")
        self.spinSearchRange.setDecimals(0)
        self.spinSearchRange.setMinimum(10.000000000000000)
        self.spinSearchRange.setMaximum(5000.000000000000000)
        self.spinSearchRange.setSingleStep(50.000000000000000)
        self.spinSearchRange.setValue(500.000000000000000)

        self.searchLayout.addWidget(self.spinSearchRange)

        self.buttonFringeSearch = QPushButton(self.groupFringe)
        self.buttonFringeSearch.setObjectName(u"buttonFringeSearch")

        self.searchLayout.addWidget(self.buttonFringeSearch)

        self.buttonFringeAbort = QPushButton(self.groupFringe)
        self.buttonFringeAbort.setObjectName(u"buttonFringeAbort")
        self.buttonFringeAbort.setEnabled(False)

        self.searchLayout.addWidget(self.buttonFringeAbort)

        self.spacerSearch = QSpacerItem(20, 20, QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Minimum)

        self.searchLayout.addItem(self.spacerSearch)

        self.progressSearch = QProgressBar(self.groupFringe)
        self.progressSearch.setObjectName(u"progressSearch")
        self.progressSearch.setMinimum(0)
        self.progressSearch.setMaximum(100)
        self.progressSearch.setValue(0)
        self.progressSearch.setTextVisible(True)

        self.searchLayout.addWidget(self.progressSearch)

        self.buttonStoreZero = QPushButton(self.groupFringe)
        self.buttonStoreZero.setObjectName(u"buttonStoreZero")
        self.buttonStoreZero.setEnabled(False)

        self.searchLayout.addWidget(self.buttonStoreZero)


        self.fringeLayout.addLayout(self.searchLayout)

        self.resultLayout = QHBoxLayout()
        self.resultLayout.setSpacing(6)
        self.resultLayout.setObjectName(u"resultLayout")
        self.resultLayout.setContentsMargins(0, 0, 0, 0)

        self.fringeLayout.addLayout(self.resultLayout)

        self.valueSearch = QLabel(self.groupFringe)
        self.valueSearch.setObjectName(u"valueSearch")
        self.valueSearch.setWordWrap(True)

        self.fringeLayout.addWidget(self.valueSearch)


        self.verticalLayout.addWidget(self.groupFringe)

        self.splitterMain = QSplitter(LiveTab)
        self.splitterMain.setObjectName(u"splitterMain")
        self.splitterMain.setOrientation(Qt.Orientation.Vertical)
        self.cameraView = CameraView(self.splitterMain)
        self.cameraView.setObjectName(u"cameraView")
        self.splitterMain.addWidget(self.cameraView)
        self.splitterPlots = QSplitter(self.splitterMain)
        self.splitterPlots.setObjectName(u"splitterPlots")
        self.splitterPlots.setOrientation(Qt.Orientation.Horizontal)
        self.profilePlot = ProfilePlot(self.splitterPlots)
        self.profilePlot.setObjectName(u"profilePlot")
        self.splitterPlots.addWidget(self.profilePlot)
        self.fringePlot = FringePlot(self.splitterPlots)
        self.fringePlot.setObjectName(u"fringePlot")
        self.splitterPlots.addWidget(self.fringePlot)
        self.splitterMain.addWidget(self.splitterPlots)

        self.verticalLayout.addWidget(self.splitterMain)


        self.retranslateUi(LiveTab)

        QMetaObject.connectSlotsByName(LiveTab)
    # setupUi

    def retranslateUi(self, LiveTab):
        self.labelStrip.setText(QCoreApplication.translate("LiveTab", u"B-Scan-Streifen:", None))
        self.radioStripHorizontal.setText(QCoreApplication.translate("LiveTab", u"Horizontal", None))
        self.radioStripVertical.setText(QCoreApplication.translate("LiveTab", u"Vertikal", None))
        self.labelStripWidth.setText(QCoreApplication.translate("LiveTab", u"Breite:", None))
#if QT_CONFIG(tooltip)
        self.spinStripWidth.setToolTip(QCoreApplication.translate("LiveTab", u"\u00dcber diese Breite wird quer zum Streifen gemittelt", None))
#endif // QT_CONFIG(tooltip)
        self.spinStripWidth.setSuffix(QCoreApplication.translate("LiveTab", u" px", None))
#if QT_CONFIG(tooltip)
        self.checkAutoLevels.setToolTip(QCoreApplication.translate("LiveTab", u"Helligkeitsbereich der Anzeige automatisch anpassen", None))
#endif // QT_CONFIG(tooltip)
        self.checkAutoLevels.setText(QCoreApplication.translate("LiveTab", u"Auto-Skalierung", None))
#if QT_CONFIG(tooltip)
        self.buttonClearPixel.setToolTip(QCoreApplication.translate("LiveTab", u"Gew\u00e4hltes Pixel entfernen: stoppt die Fringe-Verfolgung (ein A-Scan braucht dann wieder ein Pixel)", None))
#endif // QT_CONFIG(tooltip)
        self.buttonClearPixel.setText(QCoreApplication.translate("LiveTab", u"Pixel l\u00f6schen", None))
        self.labelRoi.setText(QCoreApplication.translate("LiveTab", u"ROI:", None))
#if QT_CONFIG(tooltip)
        self.checkSelectRoi.setToolTip(QCoreApplication.translate("LiveTab", u"Rechteck f\u00fcr die ROI (Region of Interest) im Livebild einblenden; verschieben und an den Ecken aufziehen. Die ROI dient als Signalquelle f\u00fcr A-/B-Scans (Scan-Panel, \u201eSignalquelle\u201c) und kann mit \u201e\u00dcbernehmen\u201c im Kamera-Panel auf die Kamera angewendet werden", None))
#endif // QT_CONFIG(tooltip)
        self.checkSelectRoi.setText(QCoreApplication.translate("LiveTab", u"ROI zeichnen", None))
#if QT_CONFIG(tooltip)
        self.buttonRoiFull.setToolTip(QCoreApplication.translate("LiveTab", u"Das gesamte Bild als ROI markieren (z. B. f\u00fcr einen B-Scan \u00fcber das ganze Bild)", None))
#endif // QT_CONFIG(tooltip)
        self.buttonRoiFull.setText(QCoreApplication.translate("LiveTab", u"Ganzes Bild", None))
#if QT_CONFIG(tooltip)
        self.buttonRoiClear.setToolTip(QCoreApplication.translate("LiveTab", u"Markierte ROI entfernen", None))
#endif // QT_CONFIG(tooltip)
        self.buttonRoiClear.setText(QCoreApplication.translate("LiveTab", u"ROI l\u00f6schen", None))
        self.groupFringe.setTitle(QCoreApplication.translate("LiveTab", u"Fringe-Finder", None))
        self.labelSearchRange.setText(QCoreApplication.translate("LiveTab", u"Suchbereich \u00b1", None))
#if QT_CONFIG(tooltip)
        self.spinSearchRange.setToolTip(QCoreApplication.translate("LiveTab", u"Halbe Suchstrecke um die aktuelle Stage-Position", None))
#endif // QT_CONFIG(tooltip)
        self.spinSearchRange.setSuffix(QCoreApplication.translate("LiveTab", u" \u00b5m", None))
#if QT_CONFIG(tooltip)
        self.buttonFringeSearch.setToolTip(QCoreApplication.translate("LiveTab", u"F\u00e4hrt die Stage langsam \u00fcber den Suchbereich, verfolgt die Modulation des gew\u00e4hlten Pixels und stoppt am Maximum (Grobsuche, dann Feinsuche \u00fcber \u00b120 \u00b5m)", None))
#endif // QT_CONFIG(tooltip)
        self.buttonFringeSearch.setText(QCoreApplication.translate("LiveTab", u"Interferenz suchen", None))
#if QT_CONFIG(tooltip)
        self.buttonFringeAbort.setToolTip(QCoreApplication.translate("LiveTab", u"Suche abbrechen und die Stage anhalten", None))
#endif // QT_CONFIG(tooltip)
        self.buttonFringeAbort.setText(QCoreApplication.translate("LiveTab", u"Abbrechen", None))
#if QT_CONFIG(tooltip)
        self.buttonStoreZero.setToolTip(QCoreApplication.translate("LiveTab", u"Gefundene Position als Marke \u201eNullpunkt (OPD = 0)\u201c speichern", None))
#endif // QT_CONFIG(tooltip)
        self.buttonStoreZero.setText(QCoreApplication.translate("LiveTab", u"Als Nullpunkt speichern", None))
        pass
    # retranslateUi

