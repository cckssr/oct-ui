# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'b_scan_tab.ui'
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
from PySide6.QtWidgets import (QApplication, QCheckBox, QGridLayout, QHBoxLayout,
    QLabel, QPushButton, QSizePolicy, QSpacerItem,
    QVBoxLayout, QWidget)

from oct_ui.ui.widgets.bscan_view import BScanView

class Ui_BScanTab(object):
    def setupUi(self, BScanTab):
        if not BScanTab.objectName():
            BScanTab.setObjectName(u"BScanTab")
        BScanTab.resize(1000, 700)
        self.verticalLayout = QVBoxLayout(BScanTab)
        self.verticalLayout.setSpacing(4)
        self.verticalLayout.setObjectName(u"verticalLayout")
        self.verticalLayout.setContentsMargins(4, 4, 4, 4)
        self.topLayout = QHBoxLayout()
        self.topLayout.setSpacing(8)
        self.topLayout.setObjectName(u"topLayout")
        self.topLayout.setContentsMargins(0, 0, 0, 0)
        self.checkLog = QCheckBox(BScanTab)
        self.checkLog.setObjectName(u"checkLog")

        self.topLayout.addWidget(self.checkLog)

        self.buttonAutoLevels = QPushButton(BScanTab)
        self.buttonAutoLevels.setObjectName(u"buttonAutoLevels")

        self.topLayout.addWidget(self.buttonAutoLevels)

        self.spacerTop = QSpacerItem(20, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.topLayout.addItem(self.spacerTop)


        self.verticalLayout.addLayout(self.topLayout)

        self.valueInfo = QLabel(BScanTab)
        self.valueInfo.setObjectName(u"valueInfo")
        self.valueInfo.setWordWrap(True)

        self.verticalLayout.addWidget(self.valueInfo)

        self.bscanView = BScanView(BScanTab)
        self.bscanView.setObjectName(u"bscanView")

        self.verticalLayout.addWidget(self.bscanView)

        self.valueMarkers = QLabel(BScanTab)
        self.valueMarkers.setObjectName(u"valueMarkers")
        self.valueMarkers.setWordWrap(True)

        self.verticalLayout.addWidget(self.valueMarkers)

        self.bottomLayout = QGridLayout()
        self.bottomLayout.setSpacing(4)
        self.bottomLayout.setObjectName(u"bottomLayout")
        self.bottomLayout.setContentsMargins(0, 0, 0, 0)
        self.buttonExportPng = QPushButton(BScanTab)
        self.buttonExportPng.setObjectName(u"buttonExportPng")

        self.bottomLayout.addWidget(self.buttonExportPng, 0, 0, 1, 1)

        self.buttonExportTiff = QPushButton(BScanTab)
        self.buttonExportTiff.setObjectName(u"buttonExportTiff")

        self.bottomLayout.addWidget(self.buttonExportTiff, 0, 1, 1, 1)

        self.buttonExportOme = QPushButton(BScanTab)
        self.buttonExportOme.setObjectName(u"buttonExportOme")

        self.bottomLayout.addWidget(self.buttonExportOme, 1, 0, 1, 1)

        self.buttonOpenAnalysis = QPushButton(BScanTab)
        self.buttonOpenAnalysis.setObjectName(u"buttonOpenAnalysis")

        self.bottomLayout.addWidget(self.buttonOpenAnalysis, 1, 1, 1, 1)

        self.buttonExportRaw = QPushButton(BScanTab)
        self.buttonExportRaw.setObjectName(u"buttonExportRaw")

        self.bottomLayout.addWidget(self.buttonExportRaw, 0, 2, 1, 1)

        self.spacerBottom = QSpacerItem(20, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.bottomLayout.addItem(self.spacerBottom, 0, 3, 1, 1)


        self.verticalLayout.addLayout(self.bottomLayout)

        self.verticalLayout.setStretch(1, 1)
        self.verticalLayout.setStretch(2, 1)
        self.verticalLayout.setStretch(3, 1)

        self.retranslateUi(BScanTab)

        QMetaObject.connectSlotsByName(BScanTab)
    # setupUi

    def retranslateUi(self, BScanTab):
        self.checkLog.setText(QCoreApplication.translate("BScanTab", u"Logarithmisch (dB)", None))
#if QT_CONFIG(tooltip)
        self.buttonAutoLevels.setToolTip(QCoreApplication.translate("BScanTab", u"Helligkeitsbereich neu bestimmen (linear: 0 bis 99,5 %-Perzentil, logarithmisch: oberste 60 dB)", None))
#endif // QT_CONFIG(tooltip)
        self.buttonAutoLevels.setText(QCoreApplication.translate("BScanTab", u"Auto-Skalierung", None))
        self.buttonExportPng.setText(QCoreApplication.translate("BScanTab", u"PNG \u2026", None))
        self.buttonExportTiff.setText(QCoreApplication.translate("BScanTab", u"TIFF \u2026", None))
        self.buttonExportOme.setText(QCoreApplication.translate("BScanTab", u"OME-TIFF \u2026", None))
        self.buttonOpenAnalysis.setText(QCoreApplication.translate("BScanTab", u"In Auswertung \u00f6ffnen", None))
        self.buttonExportRaw.setText(QCoreApplication.translate("BScanTab", u"Rohdaten (CSV) \u2026", None))
#if QT_CONFIG(tooltip)
        self.buttonExportRaw.setToolTip(QCoreApplication.translate("BScanTab", u"Exportiert z und die aufgenommenen Grauwerte jeder Spalte (ohne Verarbeitung) der g\u00fcltigen Bilder", None))
#endif // QT_CONFIG(tooltip)
        pass
    # retranslateUi

