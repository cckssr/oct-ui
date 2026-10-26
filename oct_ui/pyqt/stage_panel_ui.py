# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'stage_panel.ui'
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
from PySide6.QtWidgets import (QApplication, QDoubleSpinBox, QFrame, QGridLayout,
    QGroupBox, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QPushButton, QSizePolicy, QToolButton,
    QWidget)

class Ui_StagePanel(object):
    def setupUi(self, StagePanel):
        if not StagePanel.objectName():
            StagePanel.setObjectName(u"StagePanel")
        StagePanel.resize(300, 420)
        self.gridLayout = QGridLayout(StagePanel)
        self.gridLayout.setSpacing(4)
        self.gridLayout.setObjectName(u"gridLayout")
        self.valuePosition = QLabel(StagePanel)
        self.valuePosition.setObjectName(u"valuePosition")
        self.valuePosition.setAlignment(Qt.AlignCenter)

        self.gridLayout.addWidget(self.valuePosition, 0, 0, 1, 4)

        self.valueHomeState = QLabel(StagePanel)
        self.valueHomeState.setObjectName(u"valueHomeState")
        self.valueHomeState.setAlignment(Qt.AlignCenter)

        self.gridLayout.addWidget(self.valueHomeState, 1, 0, 1, 4)

        self.buttonHome = QPushButton(StagePanel)
        self.buttonHome.setObjectName(u"buttonHome")

        self.gridLayout.addWidget(self.buttonHome, 2, 0, 1, 2)

        self.buttonStop = QPushButton(StagePanel)
        self.buttonStop.setObjectName(u"buttonStop")

        self.gridLayout.addWidget(self.buttonStop, 2, 2, 1, 2)

        self.labelTarget = QLabel(StagePanel)
        self.labelTarget.setObjectName(u"labelTarget")

        self.gridLayout.addWidget(self.labelTarget, 3, 0, 1, 1)

        self.spinTarget = QDoubleSpinBox(StagePanel)
        self.spinTarget.setObjectName(u"spinTarget")
        self.spinTarget.setMinimum(0.000000000000000)
        self.spinTarget.setMaximum(25000.000000000000000)
        self.spinTarget.setValue(0.000000000000000)
        self.spinTarget.setDecimals(2)
        self.spinTarget.setSingleStep(1.000000000000000)
        self.spinTarget.setKeyboardTracking(False)

        self.gridLayout.addWidget(self.spinTarget, 3, 1, 1, 2)

        self.buttonGoTo = QPushButton(StagePanel)
        self.buttonGoTo.setObjectName(u"buttonGoTo")

        self.gridLayout.addWidget(self.buttonGoTo, 3, 3, 1, 1)

        self.labelJogStep = QLabel(StagePanel)
        self.labelJogStep.setObjectName(u"labelJogStep")

        self.gridLayout.addWidget(self.labelJogStep, 4, 0, 1, 1)

        self.spinJogStep = QDoubleSpinBox(StagePanel)
        self.spinJogStep.setObjectName(u"spinJogStep")
        self.spinJogStep.setMinimum(0.030000000000000)
        self.spinJogStep.setMaximum(5000.000000000000000)
        self.spinJogStep.setValue(50.000000000000000)
        self.spinJogStep.setDecimals(2)
        self.spinJogStep.setSingleStep(10.000000000000000)
        self.spinJogStep.setKeyboardTracking(False)

        self.gridLayout.addWidget(self.spinJogStep, 4, 1, 1, 1)

        self.buttonJogMinus = QToolButton(StagePanel)
        self.buttonJogMinus.setObjectName(u"buttonJogMinus")

        self.gridLayout.addWidget(self.buttonJogMinus, 4, 2, 1, 1)

        self.buttonJogPlus = QToolButton(StagePanel)
        self.buttonJogPlus.setObjectName(u"buttonJogPlus")

        self.gridLayout.addWidget(self.buttonJogPlus, 4, 3, 1, 1)

        self.labelJogContinuous = QLabel(StagePanel)
        self.labelJogContinuous.setObjectName(u"labelJogContinuous")

        self.gridLayout.addWidget(self.labelJogContinuous, 5, 0, 1, 2)

        self.buttonJogContMinus = QToolButton(StagePanel)
        self.buttonJogContMinus.setObjectName(u"buttonJogContMinus")

        self.gridLayout.addWidget(self.buttonJogContMinus, 5, 2, 1, 1)

        self.buttonJogContPlus = QToolButton(StagePanel)
        self.buttonJogContPlus.setObjectName(u"buttonJogContPlus")

        self.gridLayout.addWidget(self.buttonJogContPlus, 5, 3, 1, 1)

        self.labelVelocity = QLabel(StagePanel)
        self.labelVelocity.setObjectName(u"labelVelocity")

        self.gridLayout.addWidget(self.labelVelocity, 6, 0, 1, 1)

        self.spinVelocity = QDoubleSpinBox(StagePanel)
        self.spinVelocity.setObjectName(u"spinVelocity")
        self.spinVelocity.setMinimum(1.000000000000000)
        self.spinVelocity.setMaximum(2600.000000000000000)
        self.spinVelocity.setValue(1000.000000000000000)
        self.spinVelocity.setDecimals(0)
        self.spinVelocity.setSingleStep(100.000000000000000)
        self.spinVelocity.setKeyboardTracking(False)

        self.gridLayout.addWidget(self.spinVelocity, 6, 1, 1, 3)

        self.lineMarks = QFrame(StagePanel)
        self.lineMarks.setObjectName(u"lineMarks")
        self.lineMarks.setFrameShape(QFrame.HLine)

        self.gridLayout.addWidget(self.lineMarks, 7, 0, 1, 4)

        self.labelMarks = QLabel(StagePanel)
        self.labelMarks.setObjectName(u"labelMarks")

        self.gridLayout.addWidget(self.labelMarks, 8, 0, 1, 4)

        self.listMarks = QListWidget(StagePanel)
        self.listMarks.setObjectName(u"listMarks")
        self.listMarks.setMaximumSize(QSize(16777215, 110))

        self.gridLayout.addWidget(self.listMarks, 9, 0, 1, 4)

        self.editMarkName = QLineEdit(StagePanel)
        self.editMarkName.setObjectName(u"editMarkName")

        self.gridLayout.addWidget(self.editMarkName, 10, 0, 1, 4)

        self.buttonMarkAdd = QPushButton(StagePanel)
        self.buttonMarkAdd.setObjectName(u"buttonMarkAdd")

        self.gridLayout.addWidget(self.buttonMarkAdd, 11, 0, 1, 1)

        self.buttonMarkGoto = QPushButton(StagePanel)
        self.buttonMarkGoto.setObjectName(u"buttonMarkGoto")

        self.gridLayout.addWidget(self.buttonMarkGoto, 11, 1, 1, 2)

        self.buttonMarkDelete = QPushButton(StagePanel)
        self.buttonMarkDelete.setObjectName(u"buttonMarkDelete")

        self.gridLayout.addWidget(self.buttonMarkDelete, 11, 3, 1, 1)


        self.retranslateUi(StagePanel)

        QMetaObject.connectSlotsByName(StagePanel)
    # setupUi

    def retranslateUi(self, StagePanel):
        pass
    # retranslateUi

