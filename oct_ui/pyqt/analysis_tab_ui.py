# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'analysis_tab.ui'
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
from PySide6.QtWidgets import (QApplication, QComboBox, QDoubleSpinBox, QFrame,
    QGridLayout, QGroupBox, QHBoxLayout, QLabel,
    QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy,
    QSpacerItem, QSplitter, QStackedWidget, QTabWidget,
    QVBoxLayout, QWidget)

from oct_ui.ui.widgets.ascan_analysis_view import AScanAnalysisView
from oct_ui.ui.widgets.bscan_view import BScanView
from oct_ui.ui.widgets.elided_label import ElidedLabel

class Ui_AnalysisTab(object):
    def setupUi(self, AnalysisTab):
        if not AnalysisTab.objectName():
            AnalysisTab.setObjectName(u"AnalysisTab")
        AnalysisTab.resize(1000, 700)
        self.verticalLayout = QVBoxLayout(AnalysisTab)
        self.verticalLayout.setSpacing(4)
        self.verticalLayout.setObjectName(u"verticalLayout")
        self.verticalLayout.setContentsMargins(4, 4, 4, 4)
        self.topLayout = QHBoxLayout()
        self.topLayout.setSpacing(8)
        self.topLayout.setObjectName(u"topLayout")
        self.topLayout.setContentsMargins(0, 0, 0, 0)
        self.buttonOpen = QPushButton(AnalysisTab)
        self.buttonOpen.setObjectName(u"buttonOpen")
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(self.buttonOpen.sizePolicy().hasHeightForWidth())
        self.buttonOpen.setSizePolicy(sizePolicy)

        self.topLayout.addWidget(self.buttonOpen)

        self.valueFile = ElidedLabel(AnalysisTab)
        self.valueFile.setObjectName(u"valueFile")
        sizePolicy1 = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        sizePolicy1.setHorizontalStretch(1)
        sizePolicy1.setVerticalStretch(0)
        sizePolicy1.setHeightForWidth(self.valueFile.sizePolicy().hasHeightForWidth())
        self.valueFile.setSizePolicy(sizePolicy1)

        self.topLayout.addWidget(self.valueFile)


        self.verticalLayout.addLayout(self.topLayout)

        self.splitterMain = QSplitter(AnalysisTab)
        self.splitterMain.setObjectName(u"splitterMain")
        self.splitterMain.setOrientation(Qt.Orientation.Horizontal)
        self.stackedResult = QStackedWidget(self.splitterMain)
        self.stackedResult.setObjectName(u"stackedResult")
        self.pageEmpty = QWidget()
        self.pageEmpty.setObjectName(u"pageEmpty")
        self.emptyLayout = QVBoxLayout(self.pageEmpty)
        self.emptyLayout.setSpacing(4)
        self.emptyLayout.setObjectName(u"emptyLayout")
        self.emptyLayout.setContentsMargins(4, 4, 4, 4)
        self.labelEmpty = QLabel(self.pageEmpty)
        self.labelEmpty.setObjectName(u"labelEmpty")
        self.labelEmpty.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.emptyLayout.addWidget(self.labelEmpty)

        self.stackedResult.addWidget(self.pageEmpty)
        self.pageAScan = QWidget()
        self.pageAScan.setObjectName(u"pageAScan")
        self.ascanLayout = QVBoxLayout(self.pageAScan)
        self.ascanLayout.setSpacing(4)
        self.ascanLayout.setObjectName(u"ascanLayout")
        self.ascanLayout.setContentsMargins(0, 0, 0, 0)
        self.ascanView = AScanAnalysisView(self.pageAScan)
        self.ascanView.setObjectName(u"ascanView")

        self.ascanLayout.addWidget(self.ascanView)

        self.stackedResult.addWidget(self.pageAScan)
        self.pageBScan = QWidget()
        self.pageBScan.setObjectName(u"pageBScan")
        self.bscanLayout = QVBoxLayout(self.pageBScan)
        self.bscanLayout.setSpacing(4)
        self.bscanLayout.setObjectName(u"bscanLayout")
        self.bscanLayout.setContentsMargins(0, 0, 0, 0)
        self.bscanView = BScanView(self.pageBScan)
        self.bscanView.setObjectName(u"bscanView")

        self.bscanLayout.addWidget(self.bscanView)

        self.valueMarkers = QLabel(self.pageBScan)
        self.valueMarkers.setObjectName(u"valueMarkers")
        self.valueMarkers.setWordWrap(True)

        self.bscanLayout.addWidget(self.valueMarkers)

        self.stackedResult.addWidget(self.pageBScan)
        self.splitterMain.addWidget(self.stackedResult)
        self.tabsSide = QTabWidget(self.splitterMain)
        self.tabsSide.setObjectName(u"tabsSide")
        self.tabsSide.setStyleSheet(u"QTabWidget::pane { border: 0; margin: 0; padding: 0; top: 0; }")
        self.tabsSide.setElideMode(Qt.TextElideMode.ElideRight)
        self.tabsSide.setDocumentMode(True)
        self.pageReview = QWidget()
        self.pageReview.setObjectName(u"pageReview")
        self.reviewLayout = QVBoxLayout(self.pageReview)
        self.reviewLayout.setObjectName(u"reviewLayout")
        self.reviewLayout.setContentsMargins(0, 0, 0, 0)
        self.scrollSide = QScrollArea(self.pageReview)
        self.scrollSide.setObjectName(u"scrollSide")
        self.scrollSide.setFrameShape(QFrame.Shape.NoFrame)
        self.scrollSide.setWidgetResizable(True)
        self.contentSide = QWidget()
        self.contentSide.setObjectName(u"contentSide")
        self.contentSide.setGeometry(QRect(0, 0, 932, 632))
        self.sideLayout = QVBoxLayout(self.contentSide)
        self.sideLayout.setSpacing(4)
        self.sideLayout.setObjectName(u"sideLayout")
        self.sideLayout.setContentsMargins(2, 2, 2, 2)
        self.groupInfo = QGroupBox(self.contentSide)
        self.groupInfo.setObjectName(u"groupInfo")
        font = QFont()
        font.setPointSize(13)
        self.groupInfo.setFont(font)
        self.groupInfo.setCheckable(True)
        self.groupInfo.setChecked(True)
        self.infoLayout = QVBoxLayout(self.groupInfo)
        self.infoLayout.setSpacing(4)
        self.infoLayout.setObjectName(u"infoLayout")
        self.infoLayout.setContentsMargins(4, 4, 4, 4)
        self.textInfo = QPlainTextEdit(self.groupInfo)
        self.textInfo.setObjectName(u"textInfo")
        self.textInfo.setMinimumSize(QSize(0, 150))
        self.textInfo.setReadOnly(True)

        self.infoLayout.addWidget(self.textInfo)


        self.sideLayout.addWidget(self.groupInfo)

        self.groupReprocess = QGroupBox(self.contentSide)
        self.groupReprocess.setObjectName(u"groupReprocess")
        self.reprocessLayout = QGridLayout(self.groupReprocess)
        self.reprocessLayout.setSpacing(4)
        self.reprocessLayout.setObjectName(u"reprocessLayout")
        self.reprocessLayout.setContentsMargins(4, 4, 4, 4)
        self.labelCorrelation = QLabel(self.groupReprocess)
        self.labelCorrelation.setObjectName(u"labelCorrelation")

        self.reprocessLayout.addWidget(self.labelCorrelation, 0, 0, 1, 1)

        self.comboCorrelation = QComboBox(self.groupReprocess)
        self.comboCorrelation.setObjectName(u"comboCorrelation")

        self.reprocessLayout.addWidget(self.comboCorrelation, 0, 1, 1, 1)

        self.labelEnvelope = QLabel(self.groupReprocess)
        self.labelEnvelope.setObjectName(u"labelEnvelope")

        self.reprocessLayout.addWidget(self.labelEnvelope, 1, 0, 1, 1)

        self.comboEnvelope = QComboBox(self.groupReprocess)
        self.comboEnvelope.setObjectName(u"comboEnvelope")

        self.reprocessLayout.addWidget(self.comboEnvelope, 1, 1, 1, 1)

        self.labelSyncOffset = QLabel(self.groupReprocess)
        self.labelSyncOffset.setObjectName(u"labelSyncOffset")

        self.reprocessLayout.addWidget(self.labelSyncOffset, 2, 0, 1, 1)

        self.spinSyncOffset = QDoubleSpinBox(self.groupReprocess)
        self.spinSyncOffset.setObjectName(u"spinSyncOffset")
        self.spinSyncOffset.setKeyboardTracking(False)
        self.spinSyncOffset.setDecimals(1)
        self.spinSyncOffset.setMinimum(-50000.000000000000000)
        self.spinSyncOffset.setMaximum(50000.000000000000000)
        self.spinSyncOffset.setSingleStep(10.000000000000000)
        self.spinSyncOffset.setValue(0.000000000000000)

        self.reprocessLayout.addWidget(self.spinSyncOffset, 2, 1, 1, 1)

        self.buttonRecompute = QPushButton(self.groupReprocess)
        self.buttonRecompute.setObjectName(u"buttonRecompute")

        self.reprocessLayout.addWidget(self.buttonRecompute, 3, 0, 1, 2)

        self.buttonSaveResult = QPushButton(self.groupReprocess)
        self.buttonSaveResult.setObjectName(u"buttonSaveResult")

        self.reprocessLayout.addWidget(self.buttonSaveResult, 4, 0, 1, 2)


        self.sideLayout.addWidget(self.groupReprocess)

        self.groupExport = QGroupBox(self.contentSide)
        self.groupExport.setObjectName(u"groupExport")
        self.exportLayout = QGridLayout(self.groupExport)
        self.exportLayout.setSpacing(4)
        self.exportLayout.setObjectName(u"exportLayout")
        self.exportLayout.setContentsMargins(4, 4, 4, 4)
        self.buttonExportCsv = QPushButton(self.groupExport)
        self.buttonExportCsv.setObjectName(u"buttonExportCsv")

        self.exportLayout.addWidget(self.buttonExportCsv, 0, 0, 1, 1)

        self.buttonExportPng = QPushButton(self.groupExport)
        self.buttonExportPng.setObjectName(u"buttonExportPng")

        self.exportLayout.addWidget(self.buttonExportPng, 0, 1, 1, 1)

        self.buttonExportTiff = QPushButton(self.groupExport)
        self.buttonExportTiff.setObjectName(u"buttonExportTiff")

        self.exportLayout.addWidget(self.buttonExportTiff, 1, 0, 1, 1)

        self.buttonExportOme = QPushButton(self.groupExport)
        self.buttonExportOme.setObjectName(u"buttonExportOme")

        self.exportLayout.addWidget(self.buttonExportOme, 1, 1, 1, 1)


        self.sideLayout.addWidget(self.groupExport)

        self.spacerSide = QSpacerItem(20, 20, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.sideLayout.addItem(self.spacerSide)

        self.scrollSide.setWidget(self.contentSide)

        self.reviewLayout.addWidget(self.scrollSide)

        self.tabsSide.addTab(self.pageReview, "")
        self.pageTools = QWidget()
        self.pageTools.setObjectName(u"pageTools")
        self.toolsLayout = QVBoxLayout(self.pageTools)
        self.toolsLayout.setObjectName(u"toolsLayout")
        self.toolsLayout.setContentsMargins(0, 0, 0, 0)
        self.tabsSide.addTab(self.pageTools, "")
        self.splitterMain.addWidget(self.tabsSide)

        self.verticalLayout.addWidget(self.splitterMain)

        self.verticalLayout.setStretch(1, 1)

        self.retranslateUi(AnalysisTab)

        self.stackedResult.setCurrentIndex(0)
        self.tabsSide.setCurrentIndex(0)


        QMetaObject.connectSlotsByName(AnalysisTab)
    # setupUi

    def retranslateUi(self, AnalysisTab):
#if QT_CONFIG(tooltip)
        self.buttonOpen.setToolTip(QCoreApplication.translate("AnalysisTab", u"HDF5-Messdatei laden", None))
#endif // QT_CONFIG(tooltip)
        self.buttonOpen.setText(QCoreApplication.translate("AnalysisTab", u"Messung \u00f6ffnen \u2026", None))
        self.groupInfo.setTitle(QCoreApplication.translate("AnalysisTab", u"Messung", None))
        self.groupReprocess.setTitle(QCoreApplication.translate("AnalysisTab", u"Neu berechnen", None))
        self.labelCorrelation.setText(QCoreApplication.translate("AnalysisTab", u"Korrelation", None))
        self.labelEnvelope.setText(QCoreApplication.translate("AnalysisTab", u"Envelope", None))
        self.labelSyncOffset.setText(QCoreApplication.translate("AnalysisTab", u"Sync-Offset", None))
#if QT_CONFIG(tooltip)
        self.spinSyncOffset.setToolTip(QCoreApplication.translate("AnalysisTab", u"Zeitkorrektur der Kamerazeitstempel (nur Zeitstempel-Methode)", None))
#endif // QT_CONFIG(tooltip)
        self.spinSyncOffset.setSuffix(QCoreApplication.translate("AnalysisTab", u" \u00b5s", None))
        self.buttonRecompute.setText(QCoreApplication.translate("AnalysisTab", u"Neu berechnen", None))
#if QT_CONFIG(tooltip)
        self.buttonSaveResult.setToolTip(QCoreApplication.translate("AnalysisTab", u"\u00dcberschreibt Positionen und Verarbeitung (/axis, /processed) in der Messdatei; Rohdaten bleiben unver\u00e4ndert", None))
#endif // QT_CONFIG(tooltip)
        self.buttonSaveResult.setText(QCoreApplication.translate("AnalysisTab", u"Ergebnis in Datei speichern", None))
        self.groupExport.setTitle(QCoreApplication.translate("AnalysisTab", u"Export", None))
#if QT_CONFIG(tooltip)
        self.buttonExportCsv.setToolTip(QCoreApplication.translate("AnalysisTab", u"A-Scan: z, Rohsignal und Envelope", None))
#endif // QT_CONFIG(tooltip)
        self.buttonExportCsv.setText(QCoreApplication.translate("AnalysisTab", u"CSV \u2026", None))
#if QT_CONFIG(tooltip)
        self.buttonExportPng.setToolTip(QCoreApplication.translate("AnalysisTab", u"B-Scan als Bild", None))
#endif // QT_CONFIG(tooltip)
        self.buttonExportPng.setText(QCoreApplication.translate("AnalysisTab", u"PNG \u2026", None))
#if QT_CONFIG(tooltip)
        self.buttonExportTiff.setToolTip(QCoreApplication.translate("AnalysisTab", u"B-Scan als TIFF", None))
#endif // QT_CONFIG(tooltip)
        self.buttonExportTiff.setText(QCoreApplication.translate("AnalysisTab", u"TIFF \u2026", None))
#if QT_CONFIG(tooltip)
        self.buttonExportOme.setToolTip(QCoreApplication.translate("AnalysisTab", u"B-Scan als OME-TIFF mit Kalibrierung", None))
#endif // QT_CONFIG(tooltip)
        self.buttonExportOme.setText(QCoreApplication.translate("AnalysisTab", u"OME-TIFF \u2026", None))
        self.tabsSide.setTabText(self.tabsSide.indexOf(self.pageReview), QCoreApplication.translate("AnalysisTab", u"Messung", None))
        self.tabsSide.setTabText(self.tabsSide.indexOf(self.pageTools), QCoreApplication.translate("AnalysisTab", u"Werkzeuge", None))
        pass
    # retranslateUi

