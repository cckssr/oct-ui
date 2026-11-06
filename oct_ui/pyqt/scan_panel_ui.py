# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'scan_panel.ui'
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
from PySide6.QtWidgets import (QAbstractSpinBox, QApplication, QCheckBox, QComboBox,
    QDoubleSpinBox, QFrame, QGridLayout, QGroupBox,
    QLabel, QProgressBar, QPushButton, QSizePolicy,
    QWidget)

class Ui_ScanPanel(object):
    def setupUi(self, ScanPanel):
        if not ScanPanel.objectName():
            ScanPanel.setObjectName(u"ScanPanel")
        ScanPanel.resize(320, 701)
        self.gridLayout = QGridLayout(ScanPanel)
        self.gridLayout.setSpacing(4)
        self.gridLayout.setObjectName(u"gridLayout")
        self.gridLayout.setContentsMargins(6, 6, 6, 6)
        self.labelMode = QLabel(ScanPanel)
        self.labelMode.setObjectName(u"labelMode")

        self.gridLayout.addWidget(self.labelMode, 0, 0, 1, 1)

        self.comboMode = QComboBox(ScanPanel)
        self.comboMode.setObjectName(u"comboMode")

        self.gridLayout.addWidget(self.comboMode, 0, 1, 1, 3)

        self.labelSource = QLabel(ScanPanel)
        self.labelSource.setObjectName(u"labelSource")

        self.gridLayout.addWidget(self.labelSource, 1, 0, 1, 1)

        self.comboSource = QComboBox(ScanPanel)
        self.comboSource.setObjectName(u"comboSource")

        self.gridLayout.addWidget(self.comboSource, 1, 1, 1, 3)

        self.labelMethod = QLabel(ScanPanel)
        self.labelMethod.setObjectName(u"labelMethod")

        self.gridLayout.addWidget(self.labelMethod, 2, 0, 1, 1)

        self.comboMethod = QComboBox(ScanPanel)
        self.comboMethod.setObjectName(u"comboMethod")

        self.gridLayout.addWidget(self.comboMethod, 2, 1, 1, 3)

        self.labelStart = QLabel(ScanPanel)
        self.labelStart.setObjectName(u"labelStart")

        self.gridLayout.addWidget(self.labelStart, 3, 0, 1, 1)

        self.spinStart = QDoubleSpinBox(ScanPanel)
        self.spinStart.setObjectName(u"spinStart")
        self.spinStart.setKeyboardTracking(False)
        self.spinStart.setDecimals(2)
        self.spinStart.setMinimum(0.000000000000000)
        self.spinStart.setMaximum(25000.000000000000000)
        self.spinStart.setSingleStep(1.000000000000000)
        self.spinStart.setValue(1000.000000000000000)

        self.gridLayout.addWidget(self.spinStart, 3, 1, 1, 3)

        self.buttonStartFromStage = QPushButton(ScanPanel)
        self.buttonStartFromStage.setObjectName(u"buttonStartFromStage")

        self.gridLayout.addWidget(self.buttonStartFromStage, 4, 0, 1, 4)

        self.comboEndMode = QComboBox(ScanPanel)
        self.comboEndMode.setObjectName(u"comboEndMode")

        self.gridLayout.addWidget(self.comboEndMode, 5, 0, 1, 1)

        self.spinEnd = QDoubleSpinBox(ScanPanel)
        self.spinEnd.setObjectName(u"spinEnd")
        self.spinEnd.setKeyboardTracking(False)
        self.spinEnd.setDecimals(2)
        self.spinEnd.setMinimum(0.000000000000000)
        self.spinEnd.setMaximum(25000.000000000000000)
        self.spinEnd.setSingleStep(1.000000000000000)
        self.spinEnd.setValue(1020.000000000000000)

        self.gridLayout.addWidget(self.spinEnd, 5, 1, 1, 3)

        self.labelDirection = QLabel(ScanPanel)
        self.labelDirection.setObjectName(u"labelDirection")

        self.gridLayout.addWidget(self.labelDirection, 6, 0, 1, 1)

        self.valueDirection = QLabel(ScanPanel)
        self.valueDirection.setObjectName(u"valueDirection")

        self.gridLayout.addWidget(self.valueDirection, 6, 1, 1, 3)

        self.labelStep = QLabel(ScanPanel)
        self.labelStep.setObjectName(u"labelStep")

        self.gridLayout.addWidget(self.labelStep, 7, 0, 1, 1)

        self.spinStep = QDoubleSpinBox(ScanPanel)
        self.spinStep.setObjectName(u"spinStep")
        self.spinStep.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus)
        self.spinStep.setKeyboardTracking(False)
        self.spinStep.setDecimals(2)
        self.spinStep.setMinimum(29.149999999999999)
        self.spinStep.setMaximum(5000.000000000000000)
        self.spinStep.setSingleStep(29.149999999999999)
        self.spinStep.setValue(87.450000000000003)

        self.gridLayout.addWidget(self.spinStep, 7, 1, 1, 3)

        self.valueStepInfo = QLabel(ScanPanel)
        self.valueStepInfo.setObjectName(u"valueStepInfo")
        self.valueStepInfo.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.gridLayout.addWidget(self.valueStepInfo, 8, 0, 1, 4)

        self.labelExposure = QLabel(ScanPanel)
        self.labelExposure.setObjectName(u"labelExposure")

        self.gridLayout.addWidget(self.labelExposure, 9, 0, 1, 1)

        self.spinExposure = QDoubleSpinBox(ScanPanel)
        self.spinExposure.setObjectName(u"spinExposure")
        self.spinExposure.setKeyboardTracking(False)
        self.spinExposure.setDecimals(2)
        self.spinExposure.setMinimum(0.030000000000000)
        self.spinExposure.setMaximum(1000.000000000000000)
        self.spinExposure.setSingleStep(0.100000000000000)
        self.spinExposure.setValue(0.500000000000000)

        self.gridLayout.addWidget(self.spinExposure, 9, 1, 1, 3)

        self.labelWavelength = QLabel(ScanPanel)
        self.labelWavelength.setObjectName(u"labelWavelength")

        self.gridLayout.addWidget(self.labelWavelength, 10, 0, 1, 1)

        self.spinWavelength = QDoubleSpinBox(ScanPanel)
        self.spinWavelength.setObjectName(u"spinWavelength")
        self.spinWavelength.setKeyboardTracking(False)
        self.spinWavelength.setDecimals(0)
        self.spinWavelength.setMinimum(400.000000000000000)
        self.spinWavelength.setMaximum(900.000000000000000)
        self.spinWavelength.setSingleStep(10.000000000000000)
        self.spinWavelength.setValue(600.000000000000000)

        self.gridLayout.addWidget(self.spinWavelength, 10, 1, 1, 3)

        self.labelPrerun = QLabel(ScanPanel)
        self.labelPrerun.setObjectName(u"labelPrerun")

        self.gridLayout.addWidget(self.labelPrerun, 11, 0, 1, 1)

        self.spinPrerun = QDoubleSpinBox(ScanPanel)
        self.spinPrerun.setObjectName(u"spinPrerun")
        self.spinPrerun.setKeyboardTracking(False)
        self.spinPrerun.setDecimals(1)
        self.spinPrerun.setMinimum(0.000000000000000)
        self.spinPrerun.setMaximum(500.000000000000000)
        self.spinPrerun.setSingleStep(1.000000000000000)
        self.spinPrerun.setValue(5.000000000000000)

        self.gridLayout.addWidget(self.spinPrerun, 11, 1, 1, 3)

        self.labelEnvelope = QLabel(ScanPanel)
        self.labelEnvelope.setObjectName(u"labelEnvelope")

        self.gridLayout.addWidget(self.labelEnvelope, 12, 0, 1, 1)

        self.comboEnvelope = QComboBox(ScanPanel)
        self.comboEnvelope.setObjectName(u"comboEnvelope")

        self.gridLayout.addWidget(self.comboEnvelope, 12, 1, 1, 3)

        self.checkSaveRaw = QCheckBox(ScanPanel)
        self.checkSaveRaw.setObjectName(u"checkSaveRaw")

        self.gridLayout.addWidget(self.checkSaveRaw, 13, 0, 1, 4)

        self.valueSource = QLabel(ScanPanel)
        self.valueSource.setObjectName(u"valueSource")
        self.valueSource.setWordWrap(True)

        self.gridLayout.addWidget(self.valueSource, 14, 0, 1, 4)

        self.lineSummary = QFrame(ScanPanel)
        self.lineSummary.setObjectName(u"lineSummary")
        self.lineSummary.setMinimumSize(QSize(0, 12))
        self.lineSummary.setFrameShape(QFrame.Shape.HLine)

        self.gridLayout.addWidget(self.lineSummary, 15, 0, 1, 4)

        self.labelPlanVelocity = QLabel(ScanPanel)
        self.labelPlanVelocity.setObjectName(u"labelPlanVelocity")

        self.gridLayout.addWidget(self.labelPlanVelocity, 16, 0, 1, 2)

        self.valuePlanVelocity = QLabel(ScanPanel)
        self.valuePlanVelocity.setObjectName(u"valuePlanVelocity")
        self.valuePlanVelocity.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.gridLayout.addWidget(self.valuePlanVelocity, 16, 2, 1, 2)

        self.labelPlanFps = QLabel(ScanPanel)
        self.labelPlanFps.setObjectName(u"labelPlanFps")

        self.gridLayout.addWidget(self.labelPlanFps, 17, 0, 1, 2)

        self.valuePlanFps = QLabel(ScanPanel)
        self.valuePlanFps.setObjectName(u"valuePlanFps")
        self.valuePlanFps.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.gridLayout.addWidget(self.valuePlanFps, 17, 2, 1, 2)

        self.labelPlanFrames = QLabel(ScanPanel)
        self.labelPlanFrames.setObjectName(u"labelPlanFrames")

        self.gridLayout.addWidget(self.labelPlanFrames, 18, 0, 1, 2)

        self.valuePlanFrames = QLabel(ScanPanel)
        self.valuePlanFrames.setObjectName(u"valuePlanFrames")
        self.valuePlanFrames.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.gridLayout.addWidget(self.valuePlanFrames, 18, 2, 1, 2)

        self.labelPlanDuration = QLabel(ScanPanel)
        self.labelPlanDuration.setObjectName(u"labelPlanDuration")

        self.gridLayout.addWidget(self.labelPlanDuration, 19, 0, 1, 2)

        self.valuePlanDuration = QLabel(ScanPanel)
        self.valuePlanDuration.setObjectName(u"valuePlanDuration")
        self.valuePlanDuration.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.gridLayout.addWidget(self.valuePlanDuration, 19, 2, 1, 2)

        self.labelPlanSize = QLabel(ScanPanel)
        self.labelPlanSize.setObjectName(u"labelPlanSize")

        self.gridLayout.addWidget(self.labelPlanSize, 20, 0, 1, 2)

        self.valuePlanSize = QLabel(ScanPanel)
        self.valuePlanSize.setObjectName(u"valuePlanSize")
        self.valuePlanSize.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.gridLayout.addWidget(self.valuePlanSize, 20, 2, 1, 2)

        self.labelPlanPhase = QLabel(ScanPanel)
        self.labelPlanPhase.setObjectName(u"labelPlanPhase")

        self.gridLayout.addWidget(self.labelPlanPhase, 21, 0, 1, 2)

        self.valuePlanPhase = QLabel(ScanPanel)
        self.valuePlanPhase.setObjectName(u"valuePlanPhase")
        self.valuePlanPhase.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.gridLayout.addWidget(self.valuePlanPhase, 21, 2, 1, 2)

        self.labelPlanContrast = QLabel(ScanPanel)
        self.labelPlanContrast.setObjectName(u"labelPlanContrast")

        self.gridLayout.addWidget(self.labelPlanContrast, 22, 0, 1, 2)

        self.valuePlanContrast = QLabel(ScanPanel)
        self.valuePlanContrast.setObjectName(u"valuePlanContrast")
        self.valuePlanContrast.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignTrailing|Qt.AlignmentFlag.AlignVCenter)

        self.gridLayout.addWidget(self.valuePlanContrast, 22, 2, 1, 2)

        self.valueMessages = QLabel(ScanPanel)
        self.valueMessages.setObjectName(u"valueMessages")
        self.valueMessages.setTextFormat(Qt.TextFormat.RichText)
        self.valueMessages.setWordWrap(True)

        self.gridLayout.addWidget(self.valueMessages, 23, 0, 1, 4)

        self.buttonStart = QPushButton(ScanPanel)
        self.buttonStart.setObjectName(u"buttonStart")

        self.gridLayout.addWidget(self.buttonStart, 24, 0, 1, 2)

        self.buttonAbort = QPushButton(ScanPanel)
        self.buttonAbort.setObjectName(u"buttonAbort")

        self.gridLayout.addWidget(self.buttonAbort, 24, 2, 1, 2)

        self.progressScan = QProgressBar(ScanPanel)
        self.progressScan.setObjectName(u"progressScan")
        self.progressScan.setValue(0)
        self.progressScan.setTextVisible(True)

        self.gridLayout.addWidget(self.progressScan, 25, 0, 1, 4)

        self.valueStatus = QLabel(ScanPanel)
        self.valueStatus.setObjectName(u"valueStatus")
        self.valueStatus.setWordWrap(True)

        self.gridLayout.addWidget(self.valueStatus, 26, 0, 1, 4)

        self.buttonTriggerTest = QPushButton(ScanPanel)
        self.buttonTriggerTest.setObjectName(u"buttonTriggerTest")

        self.gridLayout.addWidget(self.buttonTriggerTest, 27, 0, 1, 4)

        self.valueTriggerTest = QLabel(ScanPanel)
        self.valueTriggerTest.setObjectName(u"valueTriggerTest")
        self.valueTriggerTest.setWordWrap(True)

        self.gridLayout.addWidget(self.valueTriggerTest, 28, 0, 1, 4)


        self.retranslateUi(ScanPanel)

        QMetaObject.connectSlotsByName(ScanPanel)
    # setupUi

    def retranslateUi(self, ScanPanel):
        ScanPanel.setTitle(QCoreApplication.translate("ScanPanel", u"Scan", None))
        self.labelMode.setText(QCoreApplication.translate("ScanPanel", u"Modus", None))
        self.labelSource.setText(QCoreApplication.translate("ScanPanel", u"Signalquelle", None))
#if QT_CONFIG(tooltip)
        self.comboSource.setToolTip(QCoreApplication.translate("ScanPanel", u"Woher das Signal kommt: gew\u00e4hltes Pixel bzw. Streifen (Livebild), die markierte ROI oder das ganze Bild. Bei ROI und ganzem Bild wird \u00fcber die Fl\u00e4che gemittelt; beim B-Scan liegt die Streifenrichtung wie im Livebild gew\u00e4hlt", None))
#endif // QT_CONFIG(tooltip)
        self.labelMethod.setText(QCoreApplication.translate("ScanPanel", u"Korrelation", None))
#if QT_CONFIG(tooltip)
        self.comboMethod.setToolTip(QCoreApplication.translate("ScanPanel", u"Zuordnung der Bilder zur Stage-Position: Zeitstempel (Kamera- und Stage-Zeit), Hardware-Trigger (KDC101-Pulse l\u00f6sen die Kamera aus) oder Nominal (wie die Original-Software)", None))
#endif // QT_CONFIG(tooltip)
        self.labelStart.setText(QCoreApplication.translate("ScanPanel", u"Start", None))
#if QT_CONFIG(tooltip)
        self.spinStart.setToolTip(QCoreApplication.translate("ScanPanel", u"Stage-Position, an der der Scan beginnt. Liegt das Ende unter dem Start, f\u00e4hrt der Scan r\u00fcckw\u00e4rts.", None))
#endif // QT_CONFIG(tooltip)
        self.spinStart.setSuffix(QCoreApplication.translate("ScanPanel", u" \u00b5m", None))
#if QT_CONFIG(tooltip)
        self.buttonStartFromStage.setToolTip(QCoreApplication.translate("ScanPanel", u"Aktuelle Stage-Position als Start eintragen", None))
#endif // QT_CONFIG(tooltip)
        self.buttonStartFromStage.setText(QCoreApplication.translate("ScanPanel", u"Aktuelle Position \u00fcbernehmen", None))
#if QT_CONFIG(tooltip)
        self.comboEndMode.setToolTip(QCoreApplication.translate("ScanPanel", u"Ende als Stage-Position angeben oder als Tiefe ab Start (negative Tiefe: r\u00fcckw\u00e4rts)", None))
#endif // QT_CONFIG(tooltip)
        self.spinEnd.setSuffix(QCoreApplication.translate("ScanPanel", u" \u00b5m", None))
#if QT_CONFIG(tooltip)
        self.spinEnd.setToolTip(QCoreApplication.translate("ScanPanel", u"Stage-Position, an der der Scan endet (oder die Tiefe ab Start)", None))
#endif // QT_CONFIG(tooltip)
        self.labelDirection.setText(QCoreApplication.translate("ScanPanel", u"Richtung", None))
#if QT_CONFIG(tooltip)
        self.valueDirection.setToolTip(QCoreApplication.translate("ScanPanel", u"Ergibt sich aus Start und Ende: liegt das Ende unter dem Start, f\u00e4hrt der Scan r\u00fcckw\u00e4rts", None))
#endif // QT_CONFIG(tooltip)
        self.labelStep.setText(QCoreApplication.translate("ScanPanel", u"Schrittweite", None))
#if QT_CONFIG(tooltip)
        self.spinStep.setToolTip(QCoreApplication.translate("ScanPanel", u"Abstand der Bilder in Stage-Verschiebung; beim Hardware-Trigger ein ganzzahliges Vielfaches von 29,15 nm", None))
#endif // QT_CONFIG(tooltip)
        self.spinStep.setSuffix(QCoreApplication.translate("ScanPanel", u" nm", None))
        self.labelExposure.setText(QCoreApplication.translate("ScanPanel", u"Belichtung", None))
        self.spinExposure.setSuffix(QCoreApplication.translate("ScanPanel", u" ms", None))
        self.labelWavelength.setText(QCoreApplication.translate("ScanPanel", u"Mittenwellenl\u00e4nge", None))
        self.spinWavelength.setSuffix(QCoreApplication.translate("ScanPanel", u" nm", None))
        self.labelPrerun.setText(QCoreApplication.translate("ScanPanel", u"Vor-/Nachlauf", None))
#if QT_CONFIG(tooltip)
        self.spinPrerun.setToolTip(QCoreApplication.translate("ScanPanel", u"Zus\u00e4tzlicher Verfahrweg vor dem Start und nach dem Ende in Scanrichtung (Beschleunigung, Spiel)", None))
#endif // QT_CONFIG(tooltip)
        self.spinPrerun.setSuffix(QCoreApplication.translate("ScanPanel", u" \u00b5m", None))
        self.labelEnvelope.setText(QCoreApplication.translate("ScanPanel", u"Envelope", None))
#if QT_CONFIG(tooltip)
        self.checkSaveRaw.setToolTip(QCoreApplication.translate("ScanPanel", u"Alle Kamerabilder in der Datei speichern (gro\u00dfe Dateien); sonst nur das reduzierte Signal", None))
#endif // QT_CONFIG(tooltip)
        self.checkSaveRaw.setText(QCoreApplication.translate("ScanPanel", u"Rohbilder speichern", None))
        self.labelPlanVelocity.setText(QCoreApplication.translate("ScanPanel", u"Geschwindigkeit", None))
        self.labelPlanFps.setText(QCoreApplication.translate("ScanPanel", u"Bildrate", None))
        self.labelPlanFrames.setText(QCoreApplication.translate("ScanPanel", u"Bilder", None))
        self.labelPlanDuration.setText(QCoreApplication.translate("ScanPanel", u"Dauer", None))
        self.labelPlanSize.setText(QCoreApplication.translate("ScanPanel", u"Datenmenge", None))
        self.labelPlanPhase.setText(QCoreApplication.translate("ScanPanel", u"Phasenschritt", None))
        self.labelPlanContrast.setText(QCoreApplication.translate("ScanPanel", u"Kontrastfaktor", None))
        self.buttonStart.setText(QCoreApplication.translate("ScanPanel", u"Start", None))
        self.buttonAbort.setText(QCoreApplication.translate("ScanPanel", u"Abbrechen", None))
#if QT_CONFIG(tooltip)
        self.buttonTriggerTest.setToolTip(QCoreApplication.translate("ScanPanel", u"F\u00e4hrt die Stage \u00fcber eine kurze Strecke und z\u00e4hlt, wie viele Kamerabilder zu den erwarteten Trigger-Pulsen ankommen (pr\u00fcft das Kabel)", None))
#endif // QT_CONFIG(tooltip)
        self.buttonTriggerTest.setText(QCoreApplication.translate("ScanPanel", u"Trigger-Test", None))
    # retranslateUi

