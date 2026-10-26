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
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDoubleSpinBox,
    QFrame, QGridLayout, QGroupBox, QLabel,
    QProgressBar, QPushButton, QSizePolicy, QWidget)

class Ui_ScanPanel(object):
    def setupUi(self, ScanPanel):
        if not ScanPanel.objectName():
            ScanPanel.setObjectName(u"ScanPanel")
        ScanPanel.resize(320, 760)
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

        self.labelMethod = QLabel(ScanPanel)
        self.labelMethod.setObjectName(u"labelMethod")

        self.gridLayout.addWidget(self.labelMethod, 1, 0, 1, 1)

        self.comboMethod = QComboBox(ScanPanel)
        self.comboMethod.setObjectName(u"comboMethod")

        self.gridLayout.addWidget(self.comboMethod, 1, 1, 1, 3)

        self.labelStart = QLabel(ScanPanel)
        self.labelStart.setObjectName(u"labelStart")

        self.gridLayout.addWidget(self.labelStart, 2, 0, 1, 1)

        self.spinStart = QDoubleSpinBox(ScanPanel)
        self.spinStart.setObjectName(u"spinStart")
        self.spinStart.setMinimum(0.000000000000000)
        self.spinStart.setMaximum(25000.000000000000000)
        self.spinStart.setValue(1000.000000000000000)
        self.spinStart.setDecimals(2)
        self.spinStart.setSingleStep(1.000000000000000)
        self.spinStart.setKeyboardTracking(False)

        self.gridLayout.addWidget(self.spinStart, 2, 1, 1, 3)

        self.buttonStartFromStage = QPushButton(ScanPanel)
        self.buttonStartFromStage.setObjectName(u"buttonStartFromStage")

        self.gridLayout.addWidget(self.buttonStartFromStage, 3, 0, 1, 4)

        self.comboEndMode = QComboBox(ScanPanel)
        self.comboEndMode.setObjectName(u"comboEndMode")

        self.gridLayout.addWidget(self.comboEndMode, 4, 0, 1, 1)

        self.spinEnd = QDoubleSpinBox(ScanPanel)
        self.spinEnd.setObjectName(u"spinEnd")
        self.spinEnd.setMinimum(0.000000000000000)
        self.spinEnd.setMaximum(25000.000000000000000)
        self.spinEnd.setValue(1020.000000000000000)
        self.spinEnd.setDecimals(2)
        self.spinEnd.setSingleStep(1.000000000000000)
        self.spinEnd.setKeyboardTracking(False)

        self.gridLayout.addWidget(self.spinEnd, 4, 1, 1, 3)

        self.labelDirection = QLabel(ScanPanel)
        self.labelDirection.setObjectName(u"labelDirection")

        self.gridLayout.addWidget(self.labelDirection, 5, 0, 1, 1)

        self.comboDirection = QComboBox(ScanPanel)
        self.comboDirection.setObjectName(u"comboDirection")

        self.gridLayout.addWidget(self.comboDirection, 5, 1, 1, 3)

        self.labelStep = QLabel(ScanPanel)
        self.labelStep.setObjectName(u"labelStep")

        self.gridLayout.addWidget(self.labelStep, 6, 0, 1, 1)

        self.spinStep = QDoubleSpinBox(ScanPanel)
        self.spinStep.setObjectName(u"spinStep")
        self.spinStep.setMinimum(29.149999999999999)
        self.spinStep.setMaximum(5000.000000000000000)
        self.spinStep.setValue(87.450000000000003)
        self.spinStep.setDecimals(2)
        self.spinStep.setSingleStep(29.149999999999999)
        self.spinStep.setKeyboardTracking(False)

        self.gridLayout.addWidget(self.spinStep, 6, 1, 1, 3)

        self.valueStepInfo = QLabel(ScanPanel)
        self.valueStepInfo.setObjectName(u"valueStepInfo")
        self.valueStepInfo.setAlignment(Qt.AlignRight|Qt.AlignVCenter)

        self.gridLayout.addWidget(self.valueStepInfo, 7, 0, 1, 4)

        self.labelExposure = QLabel(ScanPanel)
        self.labelExposure.setObjectName(u"labelExposure")

        self.gridLayout.addWidget(self.labelExposure, 8, 0, 1, 1)

        self.spinExposure = QDoubleSpinBox(ScanPanel)
        self.spinExposure.setObjectName(u"spinExposure")
        self.spinExposure.setMinimum(0.030000000000000)
        self.spinExposure.setMaximum(1000.000000000000000)
        self.spinExposure.setValue(0.500000000000000)
        self.spinExposure.setDecimals(2)
        self.spinExposure.setSingleStep(0.100000000000000)
        self.spinExposure.setKeyboardTracking(False)

        self.gridLayout.addWidget(self.spinExposure, 8, 1, 1, 3)

        self.labelWavelength = QLabel(ScanPanel)
        self.labelWavelength.setObjectName(u"labelWavelength")

        self.gridLayout.addWidget(self.labelWavelength, 9, 0, 1, 1)

        self.spinWavelength = QDoubleSpinBox(ScanPanel)
        self.spinWavelength.setObjectName(u"spinWavelength")
        self.spinWavelength.setMinimum(400.000000000000000)
        self.spinWavelength.setMaximum(900.000000000000000)
        self.spinWavelength.setValue(600.000000000000000)
        self.spinWavelength.setDecimals(0)
        self.spinWavelength.setSingleStep(10.000000000000000)
        self.spinWavelength.setKeyboardTracking(False)

        self.gridLayout.addWidget(self.spinWavelength, 9, 1, 1, 3)

        self.labelPrerun = QLabel(ScanPanel)
        self.labelPrerun.setObjectName(u"labelPrerun")

        self.gridLayout.addWidget(self.labelPrerun, 10, 0, 1, 1)

        self.spinPrerun = QDoubleSpinBox(ScanPanel)
        self.spinPrerun.setObjectName(u"spinPrerun")
        self.spinPrerun.setMinimum(0.000000000000000)
        self.spinPrerun.setMaximum(500.000000000000000)
        self.spinPrerun.setValue(5.000000000000000)
        self.spinPrerun.setDecimals(1)
        self.spinPrerun.setSingleStep(1.000000000000000)
        self.spinPrerun.setKeyboardTracking(False)

        self.gridLayout.addWidget(self.spinPrerun, 10, 1, 1, 3)

        self.labelEnvelope = QLabel(ScanPanel)
        self.labelEnvelope.setObjectName(u"labelEnvelope")

        self.gridLayout.addWidget(self.labelEnvelope, 11, 0, 1, 1)

        self.comboEnvelope = QComboBox(ScanPanel)
        self.comboEnvelope.setObjectName(u"comboEnvelope")

        self.gridLayout.addWidget(self.comboEnvelope, 11, 1, 1, 3)

        self.checkSaveRaw = QCheckBox(ScanPanel)
        self.checkSaveRaw.setObjectName(u"checkSaveRaw")

        self.gridLayout.addWidget(self.checkSaveRaw, 12, 0, 1, 4)

        self.valueSource = QLabel(ScanPanel)
        self.valueSource.setObjectName(u"valueSource")
        self.valueSource.setWordWrap(True)

        self.gridLayout.addWidget(self.valueSource, 13, 0, 1, 4)

        self.lineSummary = QFrame(ScanPanel)
        self.lineSummary.setObjectName(u"lineSummary")
        self.lineSummary.setFrameShape(QFrame.HLine)

        self.gridLayout.addWidget(self.lineSummary, 14, 0, 1, 4)

        self.labelPlanVelocity = QLabel(ScanPanel)
        self.labelPlanVelocity.setObjectName(u"labelPlanVelocity")

        self.gridLayout.addWidget(self.labelPlanVelocity, 15, 0, 1, 2)

        self.valuePlanVelocity = QLabel(ScanPanel)
        self.valuePlanVelocity.setObjectName(u"valuePlanVelocity")
        self.valuePlanVelocity.setAlignment(Qt.AlignRight|Qt.AlignVCenter)

        self.gridLayout.addWidget(self.valuePlanVelocity, 15, 2, 1, 2)

        self.labelPlanFps = QLabel(ScanPanel)
        self.labelPlanFps.setObjectName(u"labelPlanFps")

        self.gridLayout.addWidget(self.labelPlanFps, 16, 0, 1, 2)

        self.valuePlanFps = QLabel(ScanPanel)
        self.valuePlanFps.setObjectName(u"valuePlanFps")
        self.valuePlanFps.setAlignment(Qt.AlignRight|Qt.AlignVCenter)

        self.gridLayout.addWidget(self.valuePlanFps, 16, 2, 1, 2)

        self.labelPlanFrames = QLabel(ScanPanel)
        self.labelPlanFrames.setObjectName(u"labelPlanFrames")

        self.gridLayout.addWidget(self.labelPlanFrames, 17, 0, 1, 2)

        self.valuePlanFrames = QLabel(ScanPanel)
        self.valuePlanFrames.setObjectName(u"valuePlanFrames")
        self.valuePlanFrames.setAlignment(Qt.AlignRight|Qt.AlignVCenter)

        self.gridLayout.addWidget(self.valuePlanFrames, 17, 2, 1, 2)

        self.labelPlanDuration = QLabel(ScanPanel)
        self.labelPlanDuration.setObjectName(u"labelPlanDuration")

        self.gridLayout.addWidget(self.labelPlanDuration, 18, 0, 1, 2)

        self.valuePlanDuration = QLabel(ScanPanel)
        self.valuePlanDuration.setObjectName(u"valuePlanDuration")
        self.valuePlanDuration.setAlignment(Qt.AlignRight|Qt.AlignVCenter)

        self.gridLayout.addWidget(self.valuePlanDuration, 18, 2, 1, 2)

        self.labelPlanSize = QLabel(ScanPanel)
        self.labelPlanSize.setObjectName(u"labelPlanSize")

        self.gridLayout.addWidget(self.labelPlanSize, 19, 0, 1, 2)

        self.valuePlanSize = QLabel(ScanPanel)
        self.valuePlanSize.setObjectName(u"valuePlanSize")
        self.valuePlanSize.setAlignment(Qt.AlignRight|Qt.AlignVCenter)

        self.gridLayout.addWidget(self.valuePlanSize, 19, 2, 1, 2)

        self.labelPlanPhase = QLabel(ScanPanel)
        self.labelPlanPhase.setObjectName(u"labelPlanPhase")

        self.gridLayout.addWidget(self.labelPlanPhase, 20, 0, 1, 2)

        self.valuePlanPhase = QLabel(ScanPanel)
        self.valuePlanPhase.setObjectName(u"valuePlanPhase")
        self.valuePlanPhase.setAlignment(Qt.AlignRight|Qt.AlignVCenter)

        self.gridLayout.addWidget(self.valuePlanPhase, 20, 2, 1, 2)

        self.labelPlanContrast = QLabel(ScanPanel)
        self.labelPlanContrast.setObjectName(u"labelPlanContrast")

        self.gridLayout.addWidget(self.labelPlanContrast, 21, 0, 1, 2)

        self.valuePlanContrast = QLabel(ScanPanel)
        self.valuePlanContrast.setObjectName(u"valuePlanContrast")
        self.valuePlanContrast.setAlignment(Qt.AlignRight|Qt.AlignVCenter)

        self.gridLayout.addWidget(self.valuePlanContrast, 21, 2, 1, 2)

        self.valueMessages = QLabel(ScanPanel)
        self.valueMessages.setObjectName(u"valueMessages")
        self.valueMessages.setWordWrap(True)
        self.valueMessages.setTextFormat(Qt.RichText)

        self.gridLayout.addWidget(self.valueMessages, 22, 0, 1, 4)

        self.buttonStart = QPushButton(ScanPanel)
        self.buttonStart.setObjectName(u"buttonStart")

        self.gridLayout.addWidget(self.buttonStart, 23, 0, 1, 2)

        self.buttonAbort = QPushButton(ScanPanel)
        self.buttonAbort.setObjectName(u"buttonAbort")

        self.gridLayout.addWidget(self.buttonAbort, 23, 2, 1, 2)

        self.progressScan = QProgressBar(ScanPanel)
        self.progressScan.setObjectName(u"progressScan")
        self.progressScan.setValue(0)
        self.progressScan.setTextVisible(True)

        self.gridLayout.addWidget(self.progressScan, 24, 0, 1, 4)

        self.valueStatus = QLabel(ScanPanel)
        self.valueStatus.setObjectName(u"valueStatus")
        self.valueStatus.setWordWrap(True)

        self.gridLayout.addWidget(self.valueStatus, 25, 0, 1, 4)

        self.buttonTriggerTest = QPushButton(ScanPanel)
        self.buttonTriggerTest.setObjectName(u"buttonTriggerTest")

        self.gridLayout.addWidget(self.buttonTriggerTest, 26, 0, 1, 4)

        self.valueTriggerTest = QLabel(ScanPanel)
        self.valueTriggerTest.setObjectName(u"valueTriggerTest")
        self.valueTriggerTest.setWordWrap(True)

        self.gridLayout.addWidget(self.valueTriggerTest, 27, 0, 1, 4)


        self.retranslateUi(ScanPanel)

        QMetaObject.connectSlotsByName(ScanPanel)
    # setupUi

    def retranslateUi(self, ScanPanel):
        pass
    # retranslateUi

