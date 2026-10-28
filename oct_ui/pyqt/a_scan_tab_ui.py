# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'a_scan_tab.ui'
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
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QPushButton,
    QSizePolicy, QSpacerItem, QVBoxLayout, QWidget)

from oct_ui.ui.widgets.ascan_analysis_view import AScanAnalysisView

class Ui_AScanTab(object):
    def setupUi(self, AScanTab):
        if not AScanTab.objectName():
            AScanTab.setObjectName(u"AScanTab")
        AScanTab.resize(1000, 700)
        self.verticalLayout = QVBoxLayout(AScanTab)
        self.verticalLayout.setSpacing(4)
        self.verticalLayout.setObjectName(u"verticalLayout")
        self.verticalLayout.setContentsMargins(4, 4, 4, 4)
        self.valueFile = QLabel(AScanTab)
        self.valueFile.setObjectName(u"valueFile")
        self.valueFile.setWordWrap(True)

        self.verticalLayout.addWidget(self.valueFile)

        self.ascanView = AScanAnalysisView(AScanTab)
        self.ascanView.setObjectName(u"ascanView")

        self.verticalLayout.addWidget(self.ascanView)

        self.bottomLayout = QHBoxLayout()
        self.bottomLayout.setSpacing(8)
        self.bottomLayout.setObjectName(u"bottomLayout")
        self.bottomLayout.setContentsMargins(0, 0, 0, 0)
        self.buttonExportCsv = QPushButton(AScanTab)
        self.buttonExportCsv.setObjectName(u"buttonExportCsv")

        self.bottomLayout.addWidget(self.buttonExportCsv)

        self.buttonOpenAnalysis = QPushButton(AScanTab)
        self.buttonOpenAnalysis.setObjectName(u"buttonOpenAnalysis")

        self.bottomLayout.addWidget(self.buttonOpenAnalysis)

        self.spacerBottom = QSpacerItem(20, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.bottomLayout.addItem(self.spacerBottom)


        self.verticalLayout.addLayout(self.bottomLayout)

        self.verticalLayout.setStretch(1, 1)

        self.retranslateUi(AScanTab)

        QMetaObject.connectSlotsByName(AScanTab)
    # setupUi

    def retranslateUi(self, AScanTab):
#if QT_CONFIG(tooltip)
        self.buttonExportCsv.setToolTip(QCoreApplication.translate("AScanTab", u"Exportiert z, Rohsignal und Envelope der g\u00fcltigen Bilder", None))
#endif // QT_CONFIG(tooltip)
        self.buttonExportCsv.setText(QCoreApplication.translate("AScanTab", u"CSV exportieren \u2026", None))
        self.buttonOpenAnalysis.setText(QCoreApplication.translate("AScanTab", u"In Auswertung \u00f6ffnen", None))
        pass
    # retranslateUi

