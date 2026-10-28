# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'calibration_tab.ui'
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
    QProgressBar, QPushButton, QScrollArea, QSizePolicy,
    QSpacerItem, QVBoxLayout, QWidget)

from oct_ui.ui.widgets.calibration_plot import CalibrationPlot

class Ui_CalibrationTab(object):
    def setupUi(self, CalibrationTab):
        if not CalibrationTab.objectName():
            CalibrationTab.setObjectName(u"CalibrationTab")
        CalibrationTab.resize(871, 1034)
        self.verticalLayout = QVBoxLayout(CalibrationTab)
        self.verticalLayout.setSpacing(4)
        self.verticalLayout.setObjectName(u"verticalLayout")
        self.verticalLayout.setContentsMargins(4, 4, 4, 4)
        self.scrollCalibration = QScrollArea(CalibrationTab)
        self.scrollCalibration.setObjectName(u"scrollCalibration")
        self.scrollCalibration.setFrameShape(QFrame.Shape.NoFrame)
        self.scrollCalibration.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scrollCalibration.setWidgetResizable(True)
        self.contentCalibration = QWidget()
        self.contentCalibration.setObjectName(u"contentCalibration")
        self.contentCalibration.setGeometry(QRect(0, 0, 863, 970))
        self.contentLayout = QVBoxLayout(self.contentCalibration)
        self.contentLayout.setSpacing(6)
        self.contentLayout.setObjectName(u"contentLayout")
        self.contentLayout.setContentsMargins(4, 4, 4, 4)
        self.groupActive = QGroupBox(self.contentCalibration)
        self.groupActive.setObjectName(u"groupActive")
        self.activeLayout = QGridLayout(self.groupActive)
        self.activeLayout.setSpacing(4)
        self.activeLayout.setObjectName(u"activeLayout")
        self.activeLayout.setContentsMargins(4, 4, 4, 4)
        self.labelActiveSync = QLabel(self.groupActive)
        self.labelActiveSync.setObjectName(u"labelActiveSync")

        self.activeLayout.addWidget(self.labelActiveSync, 0, 0, 1, 1)

        self.valueActiveSync = QLabel(self.groupActive)
        self.valueActiveSync.setObjectName(u"valueActiveSync")
        self.valueActiveSync.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)
        self.valueActiveSync.setWordWrap(True)

        self.activeLayout.addWidget(self.valueActiveSync, 0, 1, 1, 1)

        self.labelActiveScale = QLabel(self.groupActive)
        self.labelActiveScale.setObjectName(u"labelActiveScale")

        self.activeLayout.addWidget(self.labelActiveScale, 1, 0, 1, 1)

        self.valueActiveScale = QLabel(self.groupActive)
        self.valueActiveScale.setObjectName(u"valueActiveScale")
        self.valueActiveScale.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)
        self.valueActiveScale.setWordWrap(True)

        self.activeLayout.addWidget(self.valueActiveScale, 1, 1, 1, 1)

        self.labelActiveDate = QLabel(self.groupActive)
        self.labelActiveDate.setObjectName(u"labelActiveDate")

        self.activeLayout.addWidget(self.labelActiveDate, 2, 0, 1, 1)

        self.valueActiveDate = QLabel(self.groupActive)
        self.valueActiveDate.setObjectName(u"valueActiveDate")
        self.valueActiveDate.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)
        self.valueActiveDate.setWordWrap(True)

        self.activeLayout.addWidget(self.valueActiveDate, 2, 1, 1, 1)

        self.buttonReset = QPushButton(self.groupActive)
        self.buttonReset.setObjectName(u"buttonReset")

        self.activeLayout.addWidget(self.buttonReset, 3, 0, 1, 2)


        self.contentLayout.addWidget(self.groupActive)

        self.groupSync = QGroupBox(self.contentCalibration)
        self.groupSync.setObjectName(u"groupSync")
        self.syncLayout = QVBoxLayout(self.groupSync)
        self.syncLayout.setSpacing(4)
        self.syncLayout.setObjectName(u"syncLayout")
        self.syncLayout.setContentsMargins(4, 4, 4, 4)
        self.valueSyncHint = QLabel(self.groupSync)
        self.valueSyncHint.setObjectName(u"valueSyncHint")
        self.valueSyncHint.setWordWrap(True)

        self.syncLayout.addWidget(self.valueSyncHint)

        self.syncButtons = QHBoxLayout()
        self.syncButtons.setSpacing(6)
        self.syncButtons.setObjectName(u"syncButtons")
        self.syncButtons.setContentsMargins(0, 0, 0, 0)
        self.buttonSyncStart = QPushButton(self.groupSync)
        self.buttonSyncStart.setObjectName(u"buttonSyncStart")

        self.syncButtons.addWidget(self.buttonSyncStart)

        self.buttonSyncApply = QPushButton(self.groupSync)
        self.buttonSyncApply.setObjectName(u"buttonSyncApply")
        self.buttonSyncApply.setEnabled(False)

        self.syncButtons.addWidget(self.buttonSyncApply)

        self.spacerSyncButtons = QSpacerItem(20, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.syncButtons.addItem(self.spacerSyncButtons)


        self.syncLayout.addLayout(self.syncButtons)

        self.syncResultLayout = QGridLayout()
        self.syncResultLayout.setSpacing(4)
        self.syncResultLayout.setObjectName(u"syncResultLayout")
        self.syncResultLayout.setContentsMargins(0, 0, 0, 0)
        self.labelSyncFwd = QLabel(self.groupSync)
        self.labelSyncFwd.setObjectName(u"labelSyncFwd")

        self.syncResultLayout.addWidget(self.labelSyncFwd, 0, 0, 1, 1)

        self.valueSyncFwd = QLabel(self.groupSync)
        self.valueSyncFwd.setObjectName(u"valueSyncFwd")
        self.valueSyncFwd.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)
        self.valueSyncFwd.setWordWrap(True)

        self.syncResultLayout.addWidget(self.valueSyncFwd, 0, 1, 1, 1)

        self.labelSyncBwd = QLabel(self.groupSync)
        self.labelSyncBwd.setObjectName(u"labelSyncBwd")

        self.syncResultLayout.addWidget(self.labelSyncBwd, 1, 0, 1, 1)

        self.valueSyncBwd = QLabel(self.groupSync)
        self.valueSyncBwd.setObjectName(u"valueSyncBwd")
        self.valueSyncBwd.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)
        self.valueSyncBwd.setWordWrap(True)

        self.syncResultLayout.addWidget(self.valueSyncBwd, 1, 1, 1, 1)

        self.labelSyncOffset = QLabel(self.groupSync)
        self.labelSyncOffset.setObjectName(u"labelSyncOffset")

        self.syncResultLayout.addWidget(self.labelSyncOffset, 2, 0, 1, 1)

        self.valueSyncOffset = QLabel(self.groupSync)
        self.valueSyncOffset.setObjectName(u"valueSyncOffset")
        self.valueSyncOffset.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)
        self.valueSyncOffset.setWordWrap(True)

        self.syncResultLayout.addWidget(self.valueSyncOffset, 2, 1, 1, 1)


        self.syncLayout.addLayout(self.syncResultLayout)

        self.syncPlot = CalibrationPlot(self.groupSync)
        self.syncPlot.setObjectName(u"syncPlot")
        self.syncPlot.setMinimumSize(QSize(0, 150))

        self.syncLayout.addWidget(self.syncPlot)


        self.contentLayout.addWidget(self.groupSync)

        self.groupLength = QGroupBox(self.contentCalibration)
        self.groupLength.setObjectName(u"groupLength")
        self.lengthLayout = QVBoxLayout(self.groupLength)
        self.lengthLayout.setSpacing(4)
        self.lengthLayout.setObjectName(u"lengthLayout")
        self.lengthLayout.setContentsMargins(4, 4, 4, 4)
        self.valueLengthHint = QLabel(self.groupLength)
        self.valueLengthHint.setObjectName(u"valueLengthHint")
        self.valueLengthHint.setWordWrap(True)

        self.lengthLayout.addWidget(self.valueLengthHint)

        self.lengthInputLayout = QGridLayout()
        self.lengthInputLayout.setSpacing(4)
        self.lengthInputLayout.setObjectName(u"lengthInputLayout")
        self.lengthInputLayout.setContentsMargins(0, 0, 0, 0)
        self.labelLengthStart = QLabel(self.groupLength)
        self.labelLengthStart.setObjectName(u"labelLengthStart")

        self.lengthInputLayout.addWidget(self.labelLengthStart, 0, 0, 1, 1)

        self.spinLengthStart = QDoubleSpinBox(self.groupLength)
        self.spinLengthStart.setObjectName(u"spinLengthStart")
        self.spinLengthStart.setKeyboardTracking(False)
        self.spinLengthStart.setDecimals(1)
        self.spinLengthStart.setMinimum(0.000000000000000)
        self.spinLengthStart.setMaximum(25000.000000000000000)
        self.spinLengthStart.setSingleStep(10.000000000000000)
        self.spinLengthStart.setValue(11950.000000000000000)

        self.lengthInputLayout.addWidget(self.spinLengthStart, 0, 1, 1, 1)

        self.labelLengthEnd = QLabel(self.groupLength)
        self.labelLengthEnd.setObjectName(u"labelLengthEnd")

        self.lengthInputLayout.addWidget(self.labelLengthEnd, 1, 0, 1, 1)

        self.spinLengthEnd = QDoubleSpinBox(self.groupLength)
        self.spinLengthEnd.setObjectName(u"spinLengthEnd")
        self.spinLengthEnd.setKeyboardTracking(False)
        self.spinLengthEnd.setDecimals(1)
        self.spinLengthEnd.setMinimum(0.000000000000000)
        self.spinLengthEnd.setMaximum(25000.000000000000000)
        self.spinLengthEnd.setSingleStep(10.000000000000000)
        self.spinLengthEnd.setValue(12050.000000000000000)

        self.lengthInputLayout.addWidget(self.spinLengthEnd, 1, 1, 1, 1)

        self.labelLengthStep = QLabel(self.groupLength)
        self.labelLengthStep.setObjectName(u"labelLengthStep")

        self.lengthInputLayout.addWidget(self.labelLengthStep, 2, 0, 1, 1)

        self.spinLengthStep = QDoubleSpinBox(self.groupLength)
        self.spinLengthStep.setObjectName(u"spinLengthStep")
        self.spinLengthStep.setKeyboardTracking(False)
        self.spinLengthStep.setDecimals(1)
        self.spinLengthStep.setMinimum(29.199999999999999)
        self.spinLengthStep.setMaximum(200.000000000000000)
        self.spinLengthStep.setSingleStep(5.000000000000000)
        self.spinLengthStep.setValue(60.000000000000000)

        self.lengthInputLayout.addWidget(self.spinLengthStep, 2, 1, 1, 1)

        self.labelWorld = QLabel(self.groupLength)
        self.labelWorld.setObjectName(u"labelWorld")

        self.lengthInputLayout.addWidget(self.labelWorld, 3, 0, 1, 1)

        self.comboWorld = QComboBox(self.groupLength)
        self.comboWorld.setObjectName(u"comboWorld")

        self.lengthInputLayout.addWidget(self.comboWorld, 3, 1, 1, 1)


        self.lengthLayout.addLayout(self.lengthInputLayout)

        self.lengthButtons = QHBoxLayout()
        self.lengthButtons.setSpacing(6)
        self.lengthButtons.setObjectName(u"lengthButtons")
        self.lengthButtons.setContentsMargins(0, 0, 0, 0)
        self.buttonLengthStart = QPushButton(self.groupLength)
        self.buttonLengthStart.setObjectName(u"buttonLengthStart")

        self.lengthButtons.addWidget(self.buttonLengthStart)

        self.buttonLengthApply = QPushButton(self.groupLength)
        self.buttonLengthApply.setObjectName(u"buttonLengthApply")
        self.buttonLengthApply.setEnabled(False)

        self.lengthButtons.addWidget(self.buttonLengthApply)

        self.spacerLengthButtons = QSpacerItem(20, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.lengthButtons.addItem(self.spacerLengthButtons)


        self.lengthLayout.addLayout(self.lengthButtons)

        self.lengthResultLayout = QGridLayout()
        self.lengthResultLayout.setSpacing(4)
        self.lengthResultLayout.setObjectName(u"lengthResultLayout")
        self.lengthResultLayout.setContentsMargins(0, 0, 0, 0)
        self.labelPeriod = QLabel(self.groupLength)
        self.labelPeriod.setObjectName(u"labelPeriod")

        self.lengthResultLayout.addWidget(self.labelPeriod, 0, 0, 1, 1)

        self.valuePeriod = QLabel(self.groupLength)
        self.valuePeriod.setObjectName(u"valuePeriod")
        self.valuePeriod.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)
        self.valuePeriod.setWordWrap(True)

        self.lengthResultLayout.addWidget(self.valuePeriod, 0, 1, 1, 1)

        self.labelScale = QLabel(self.groupLength)
        self.labelScale.setObjectName(u"labelScale")

        self.lengthResultLayout.addWidget(self.labelScale, 1, 0, 1, 1)

        self.valueScale = QLabel(self.groupLength)
        self.valueScale.setObjectName(u"valueScale")
        self.valueScale.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)
        self.valueScale.setWordWrap(True)

        self.lengthResultLayout.addWidget(self.valueScale, 1, 1, 1, 1)

        self.labelFringes = QLabel(self.groupLength)
        self.labelFringes.setObjectName(u"labelFringes")

        self.lengthResultLayout.addWidget(self.labelFringes, 2, 0, 1, 1)

        self.valueFringes = QLabel(self.groupLength)
        self.valueFringes.setObjectName(u"valueFringes")
        self.valueFringes.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)
        self.valueFringes.setWordWrap(True)

        self.lengthResultLayout.addWidget(self.valueFringes, 2, 1, 1, 1)

        self.labelUniformity = QLabel(self.groupLength)
        self.labelUniformity.setObjectName(u"labelUniformity")

        self.lengthResultLayout.addWidget(self.labelUniformity, 3, 0, 1, 1)

        self.valueUniformity = QLabel(self.groupLength)
        self.valueUniformity.setObjectName(u"valueUniformity")
        self.valueUniformity.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)
        self.valueUniformity.setWordWrap(True)

        self.lengthResultLayout.addWidget(self.valueUniformity, 3, 1, 1, 1)


        self.lengthLayout.addLayout(self.lengthResultLayout)

        self.lengthPlot = CalibrationPlot(self.groupLength)
        self.lengthPlot.setObjectName(u"lengthPlot")
        self.lengthPlot.setMinimumSize(QSize(0, 150))

        self.lengthLayout.addWidget(self.lengthPlot)


        self.contentLayout.addWidget(self.groupLength)

        self.spacerContent = QSpacerItem(20, 20, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.contentLayout.addItem(self.spacerContent)

        self.scrollCalibration.setWidget(self.contentCalibration)

        self.verticalLayout.addWidget(self.scrollCalibration)

        self.runLayout = QHBoxLayout()
        self.runLayout.setSpacing(6)
        self.runLayout.setObjectName(u"runLayout")
        self.runLayout.setContentsMargins(0, 0, 0, 0)
        self.progressCalibration = QProgressBar(CalibrationTab)
        self.progressCalibration.setObjectName(u"progressCalibration")
        self.progressCalibration.setMinimum(0)
        self.progressCalibration.setMaximum(100)
        self.progressCalibration.setValue(0)

        self.runLayout.addWidget(self.progressCalibration)

        self.buttonCalibrationAbort = QPushButton(CalibrationTab)
        self.buttonCalibrationAbort.setObjectName(u"buttonCalibrationAbort")
        self.buttonCalibrationAbort.setEnabled(False)

        self.runLayout.addWidget(self.buttonCalibrationAbort)


        self.verticalLayout.addLayout(self.runLayout)

        self.valueCalibrationStatus = QLabel(CalibrationTab)
        self.valueCalibrationStatus.setObjectName(u"valueCalibrationStatus")
        self.valueCalibrationStatus.setWordWrap(True)

        self.verticalLayout.addWidget(self.valueCalibrationStatus)


        self.retranslateUi(CalibrationTab)

        QMetaObject.connectSlotsByName(CalibrationTab)
    # setupUi

    def retranslateUi(self, CalibrationTab):
        self.groupActive.setTitle(QCoreApplication.translate("CalibrationTab", u"Aktive Kalibrierung", None))
        self.labelActiveSync.setText(QCoreApplication.translate("CalibrationTab", u"Sync-Offset", None))
        self.labelActiveScale.setText(QCoreApplication.translate("CalibrationTab", u"L\u00e4ngenskala", None))
        self.labelActiveDate.setText(QCoreApplication.translate("CalibrationTab", u"Stand", None))
#if QT_CONFIG(tooltip)
        self.buttonReset.setToolTip(QCoreApplication.translate("CalibrationTab", u"Sync-Offset 0 und L\u00e4ngenskala 1 (nominal) setzen", None))
#endif // QT_CONFIG(tooltip)
        self.buttonReset.setText(QCoreApplication.translate("CalibrationTab", u"Zur\u00fccksetzen", None))
        self.groupSync.setTitle(QCoreApplication.translate("CalibrationTab", u"Sync-Offset (Zeitstempel)", None))
#if QT_CONFIG(tooltip)
        self.buttonSyncStart.setToolTip(QCoreApplication.translate("CalibrationTab", u"A-Scan vorw\u00e4rts und r\u00fcckw\u00e4rts \u00fcber denselben Bereich", None))
#endif // QT_CONFIG(tooltip)
        self.buttonSyncStart.setText(QCoreApplication.translate("CalibrationTab", u"Messung starten", None))
#if QT_CONFIG(tooltip)
        self.buttonSyncApply.setToolTip(QCoreApplication.translate("CalibrationTab", u"Offset speichern; gilt f\u00fcr alle folgenden Zeitstempel-Scans", None))
#endif // QT_CONFIG(tooltip)
        self.buttonSyncApply.setText(QCoreApplication.translate("CalibrationTab", u"\u00dcbernehmen", None))
        self.labelSyncFwd.setText(QCoreApplication.translate("CalibrationTab", u"Peak vorw\u00e4rts", None))
        self.labelSyncBwd.setText(QCoreApplication.translate("CalibrationTab", u"Peak r\u00fcckw\u00e4rts", None))
        self.labelSyncOffset.setText(QCoreApplication.translate("CalibrationTab", u"Sync-Offset", None))
        self.groupLength.setTitle(QCoreApplication.translate("CalibrationTab", u"L\u00e4ngenskala ({wavelength:.0f}-nm-Laser)", None))
        self.labelLengthStart.setText(QCoreApplication.translate("CalibrationTab", u"Start", None))
        self.spinLengthStart.setSuffix(QCoreApplication.translate("CalibrationTab", u" \u00b5m", None))
        self.labelLengthEnd.setText(QCoreApplication.translate("CalibrationTab", u"Ende", None))
        self.spinLengthEnd.setSuffix(QCoreApplication.translate("CalibrationTab", u" \u00b5m", None))
        self.labelLengthStep.setText(QCoreApplication.translate("CalibrationTab", u"Schrittweite", None))
#if QT_CONFIG(tooltip)
        self.spinLengthStep.setToolTip(QCoreApplication.translate("CalibrationTab", u"Muss deutlich kleiner als \u03bb/4 sein, damit jede Fringe abgetastet wird", None))
#endif // QT_CONFIG(tooltip)
        self.spinLengthStep.setSuffix(QCoreApplication.translate("CalibrationTab", u" nm", None))
        self.labelWorld.setText(QCoreApplication.translate("CalibrationTab", u"Simulationswelt", None))
#if QT_CONFIG(tooltip)
        self.comboWorld.setToolTip(QCoreApplication.translate("CalibrationTab", u"Nur Simulation: simulierte Lichtquelle umschalten", None))
#endif // QT_CONFIG(tooltip)
#if QT_CONFIG(tooltip)
        self.buttonLengthStart.setToolTip(QCoreApplication.translate("CalibrationTab", u"A-Scan mit dem Laser \u00fcber den gew\u00e4hlten Bereich", None))
#endif // QT_CONFIG(tooltip)
        self.buttonLengthStart.setText(QCoreApplication.translate("CalibrationTab", u"Messung starten", None))
#if QT_CONFIG(tooltip)
        self.buttonLengthApply.setToolTip(QCoreApplication.translate("CalibrationTab", u"Skalenfaktor speichern; er wird auf die Positionen aller folgenden Scans angewendet", None))
#endif // QT_CONFIG(tooltip)
        self.buttonLengthApply.setText(QCoreApplication.translate("CalibrationTab", u"\u00dcbernehmen", None))
        self.labelPeriod.setText(QCoreApplication.translate("CalibrationTab", u"Fringe-Periode", None))
        self.labelScale.setText(QCoreApplication.translate("CalibrationTab", u"L\u00e4ngenskala", None))
        self.labelFringes.setText(QCoreApplication.translate("CalibrationTab", u"Fringes", None))
        self.labelUniformity.setText(QCoreApplication.translate("CalibrationTab", u"Gleichm\u00e4\u00dfigkeit", None))
        self.buttonCalibrationAbort.setText(QCoreApplication.translate("CalibrationTab", u"Abbrechen", None))
        pass
    # retranslateUi

