# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'camera_panel.ui'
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
    QGridLayout, QGroupBox, QLabel, QPushButton,
    QSizePolicy, QWidget)

class Ui_CameraPanel(object):
    def setupUi(self, CameraPanel):
        if not CameraPanel.objectName():
            CameraPanel.setObjectName(u"CameraPanel")
        CameraPanel.resize(327, 286)
        self.gridLayout = QGridLayout(CameraPanel)
        self.gridLayout.setSpacing(4)
        self.gridLayout.setObjectName(u"gridLayout")
        self.checkFrameRate = QCheckBox(CameraPanel)
        self.checkFrameRate.setObjectName(u"checkFrameRate")

        self.gridLayout.addWidget(self.checkFrameRate, 2, 0, 1, 1)

        self.labelGain = QLabel(CameraPanel)
        self.labelGain.setObjectName(u"labelGain")

        self.gridLayout.addWidget(self.labelGain, 1, 0, 1, 1)

        self.labelMissed = QLabel(CameraPanel)
        self.labelMissed.setObjectName(u"labelMissed")

        self.gridLayout.addWidget(self.labelMissed, 9, 0, 1, 1)

        self.buttonAutoExposure = QPushButton(CameraPanel)
        self.buttonAutoExposure.setObjectName(u"buttonAutoExposure")

        self.gridLayout.addWidget(self.buttonAutoExposure, 0, 3, 1, 1)

        self.valueMissed = QLabel(CameraPanel)
        self.valueMissed.setObjectName(u"valueMissed")
        self.valueMissed.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.gridLayout.addWidget(self.valueMissed, 9, 1, 1, 3)

        self.lineReadouts = QFrame(CameraPanel)
        self.lineReadouts.setObjectName(u"lineReadouts")
        self.lineReadouts.setMinimumSize(QSize(0, 20))
        self.lineReadouts.setFrameShape(QFrame.Shape.HLine)

        self.gridLayout.addWidget(self.lineReadouts, 5, 0, 1, 4)

        self.labelSaturation = QLabel(CameraPanel)
        self.labelSaturation.setObjectName(u"labelSaturation")

        self.gridLayout.addWidget(self.labelSaturation, 8, 0, 1, 1)

        self.valueFps = QLabel(CameraPanel)
        self.valueFps.setObjectName(u"valueFps")
        self.valueFps.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.gridLayout.addWidget(self.valueFps, 6, 1, 1, 3)

        self.valueSaturation = QLabel(CameraPanel)
        self.valueSaturation.setObjectName(u"valueSaturation")
        self.valueSaturation.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.gridLayout.addWidget(self.valueSaturation, 8, 1, 1, 3)

        self.valueDropped = QLabel(CameraPanel)
        self.valueDropped.setObjectName(u"valueDropped")
        self.valueDropped.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.gridLayout.addWidget(self.valueDropped, 10, 1, 1, 3)

        self.labelExposure = QLabel(CameraPanel)
        self.labelExposure.setObjectName(u"labelExposure")

        self.gridLayout.addWidget(self.labelExposure, 0, 0, 1, 1)

        self.labelRoi = QLabel(CameraPanel)
        self.labelRoi.setObjectName(u"labelRoi")

        self.gridLayout.addWidget(self.labelRoi, 3, 0, 1, 1)

        self.labelFps = QLabel(CameraPanel)
        self.labelFps.setObjectName(u"labelFps")

        self.gridLayout.addWidget(self.labelFps, 6, 0, 1, 1)

        self.valueMaxGray = QLabel(CameraPanel)
        self.valueMaxGray.setObjectName(u"valueMaxGray")
        self.valueMaxGray.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.gridLayout.addWidget(self.valueMaxGray, 7, 1, 1, 3)

        self.labelDropped = QLabel(CameraPanel)
        self.labelDropped.setObjectName(u"labelDropped")

        self.gridLayout.addWidget(self.labelDropped, 10, 0, 1, 1)

        self.labelMaxGray = QLabel(CameraPanel)
        self.labelMaxGray.setObjectName(u"labelMaxGray")

        self.gridLayout.addWidget(self.labelMaxGray, 7, 0, 1, 1)

        self.valueRoi = QLabel(CameraPanel)
        self.valueRoi.setObjectName(u"valueRoi")

        self.gridLayout.addWidget(self.valueRoi, 3, 1, 1, 3)

        self.spinGain = QDoubleSpinBox(CameraPanel)
        self.spinGain.setObjectName(u"spinGain")
        self.spinGain.setKeyboardTracking(False)
        self.spinGain.setDecimals(1)
        self.spinGain.setMinimum(0.000000000000000)
        self.spinGain.setMaximum(24.000000000000000)
        self.spinGain.setSingleStep(0.500000000000000)
        self.spinGain.setValue(0.000000000000000)

        self.gridLayout.addWidget(self.spinGain, 1, 1, 1, 2)

        self.spinFrameRate = QDoubleSpinBox(CameraPanel)
        self.spinFrameRate.setObjectName(u"spinFrameRate")
        self.spinFrameRate.setKeyboardTracking(False)
        self.spinFrameRate.setDecimals(1)
        self.spinFrameRate.setMinimum(0.100000000000000)
        self.spinFrameRate.setMaximum(5000.000000000000000)
        self.spinFrameRate.setSingleStep(5.000000000000000)
        self.spinFrameRate.setValue(30.000000000000000)

        self.gridLayout.addWidget(self.spinFrameRate, 2, 1, 1, 2)

        self.buttonRoiApply = QPushButton(CameraPanel)
        self.buttonRoiApply.setObjectName(u"buttonRoiApply")

        self.gridLayout.addWidget(self.buttonRoiApply, 4, 0, 1, 2)

        self.buttonRoiReset = QPushButton(CameraPanel)
        self.buttonRoiReset.setObjectName(u"buttonRoiReset")

        self.gridLayout.addWidget(self.buttonRoiReset, 4, 2, 1, 2)

        self.spinExposure = QDoubleSpinBox(CameraPanel)
        self.spinExposure.setObjectName(u"spinExposure")
        self.spinExposure.setKeyboardTracking(False)
        self.spinExposure.setDecimals(2)
        self.spinExposure.setMinimum(0.020000000000000)
        self.spinExposure.setMaximum(1000.000000000000000)
        self.spinExposure.setSingleStep(0.500000000000000)
        self.spinExposure.setValue(3.000000000000000)

        self.gridLayout.addWidget(self.spinExposure, 0, 1, 1, 2)


        self.retranslateUi(CameraPanel)

        QMetaObject.connectSlotsByName(CameraPanel)
    # setupUi

    def retranslateUi(self, CameraPanel):
        CameraPanel.setTitle(QCoreApplication.translate("CameraPanel", u"Kamera", None))
#if QT_CONFIG(tooltip)
        self.checkFrameRate.setToolTip(QCoreApplication.translate("CameraPanel", u"Feste Bildrate einstellen; ohne Haken l\u00e4uft die Kamera mit maximaler Geschwindigkeit", None))
#endif // QT_CONFIG(tooltip)
        self.checkFrameRate.setText(QCoreApplication.translate("CameraPanel", u"Bildrate fix", None))
        self.labelGain.setText(QCoreApplication.translate("CameraPanel", u"Verst\u00e4rkung", None))
        self.labelMissed.setText(QCoreApplication.translate("CameraPanel", u"Verpasst", None))
#if QT_CONFIG(tooltip)
        self.buttonAutoExposure.setToolTip(QCoreApplication.translate("CameraPanel", u"Belichtung automatisch auf etwa 70 % der maximalen Graustufe im ROI einstellen", None))
#endif // QT_CONFIG(tooltip)
        self.buttonAutoExposure.setText(QCoreApplication.translate("CameraPanel", u"Auto", None))
        self.labelSaturation.setText(QCoreApplication.translate("CameraPanel", u"Ges\u00e4ttigt", None))
        self.labelExposure.setText(QCoreApplication.translate("CameraPanel", u"Belichtung", None))
        self.labelRoi.setText(QCoreApplication.translate("CameraPanel", u"ROI", None))
        self.labelFps.setText(QCoreApplication.translate("CameraPanel", u"Bildrate", None))
        self.labelDropped.setText(QCoreApplication.translate("CameraPanel", u"Verworfen", None))
        self.labelMaxGray.setText(QCoreApplication.translate("CameraPanel", u"Max. Grauwert", None))
#if QT_CONFIG(tooltip)
        self.spinGain.setToolTip(QCoreApplication.translate("CameraPanel", u"Kameraverst\u00e4rkung in dB (wird auf die Stufen der Kamera gerundet)", None))
#endif // QT_CONFIG(tooltip)
        self.spinGain.setSuffix(QCoreApplication.translate("CameraPanel", u" dB", None))
        self.spinFrameRate.setSuffix(QCoreApplication.translate("CameraPanel", u" fps", None))
#if QT_CONFIG(tooltip)
        self.buttonRoiApply.setToolTip(QCoreApplication.translate("CameraPanel", u"Im Livebild gew\u00e4hlten ROI auf die Kamera anwenden (Breite wird auf Vielfache von 16 gerundet)", None))
#endif // QT_CONFIG(tooltip)
        self.buttonRoiApply.setText(QCoreApplication.translate("CameraPanel", u"\u00dcbernehmen", None))
#if QT_CONFIG(tooltip)
        self.buttonRoiReset.setToolTip(QCoreApplication.translate("CameraPanel", u"ROI zur\u00fccksetzen: gesamten Sensor verwenden", None))
#endif // QT_CONFIG(tooltip)
        self.buttonRoiReset.setText(QCoreApplication.translate("CameraPanel", u"Zur\u00fccksetzen", None))
#if QT_CONFIG(tooltip)
        self.spinExposure.setToolTip(QCoreApplication.translate("CameraPanel", u"Belichtungszeit in Millisekunden", None))
#endif // QT_CONFIG(tooltip)
        self.spinExposure.setSuffix(QCoreApplication.translate("CameraPanel", u" ms", None))
    # retranslateUi

