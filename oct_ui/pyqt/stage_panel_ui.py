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
        StagePanel.resize(359, 445)
        self.gridLayout = QGridLayout(StagePanel)
        self.gridLayout.setObjectName(u"gridLayout")
        self.gridLayout.setHorizontalSpacing(4)
        self.gridLayout.setVerticalSpacing(8)
        self.valuePosition = QLabel(StagePanel)
        self.valuePosition.setObjectName(u"valuePosition")
        self.valuePosition.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.gridLayout.addWidget(self.valuePosition, 0, 0, 1, 4)

        self.valueHomeState = QLabel(StagePanel)
        self.valueHomeState.setObjectName(u"valueHomeState")
        self.valueHomeState.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.gridLayout.addWidget(self.valueHomeState, 1, 0, 1, 4)

        self.buttonHome = QPushButton(StagePanel)
        self.buttonHome.setObjectName(u"buttonHome")

        self.gridLayout.addWidget(self.buttonHome, 2, 0, 1, 2)

        self.labelTarget = QLabel(StagePanel)
        self.labelTarget.setObjectName(u"labelTarget")

        self.gridLayout.addWidget(self.labelTarget, 3, 0, 1, 1)

        self.labelJogStep = QLabel(StagePanel)
        self.labelJogStep.setObjectName(u"labelJogStep")

        self.gridLayout.addWidget(self.labelJogStep, 4, 0, 1, 1)

        self.spinJogStep = QDoubleSpinBox(StagePanel)
        self.spinJogStep.setObjectName(u"spinJogStep")
        self.spinJogStep.setKeyboardTracking(False)
        self.spinJogStep.setDecimals(2)
        self.spinJogStep.setMinimum(0.030000000000000)
        self.spinJogStep.setMaximum(5000.000000000000000)
        self.spinJogStep.setSingleStep(10.000000000000000)
        self.spinJogStep.setValue(50.000000000000000)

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

        self.lineMarks = QFrame(StagePanel)
        self.lineMarks.setObjectName(u"lineMarks")
        self.lineMarks.setFrameShape(QFrame.Shape.HLine)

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

        self.spinTarget = QDoubleSpinBox(StagePanel)
        self.spinTarget.setObjectName(u"spinTarget")
        self.spinTarget.setKeyboardTracking(False)
        self.spinTarget.setDecimals(2)
        self.spinTarget.setMinimum(0.000000000000000)
        self.spinTarget.setMaximum(25000.000000000000000)
        self.spinTarget.setSingleStep(1.000000000000000)
        self.spinTarget.setValue(0.000000000000000)

        self.gridLayout.addWidget(self.spinTarget, 3, 1, 1, 1)

        self.buttonGoTo = QPushButton(StagePanel)
        self.buttonGoTo.setObjectName(u"buttonGoTo")

        self.gridLayout.addWidget(self.buttonGoTo, 3, 2, 1, 2)

        self.spinVelocity = QDoubleSpinBox(StagePanel)
        self.spinVelocity.setObjectName(u"spinVelocity")
        self.spinVelocity.setKeyboardTracking(False)
        self.spinVelocity.setDecimals(0)
        self.spinVelocity.setMinimum(1.000000000000000)
        self.spinVelocity.setMaximum(2600.000000000000000)
        self.spinVelocity.setSingleStep(100.000000000000000)
        self.spinVelocity.setValue(1000.000000000000000)

        self.gridLayout.addWidget(self.spinVelocity, 6, 1, 1, 3)

        self.buttonStop = QPushButton(StagePanel)
        self.buttonStop.setObjectName(u"buttonStop")

        self.gridLayout.addWidget(self.buttonStop, 2, 2, 1, 2)


        self.retranslateUi(StagePanel)

        QMetaObject.connectSlotsByName(StagePanel)
    # setupUi

    def retranslateUi(self, StagePanel):
        StagePanel.setTitle(QCoreApplication.translate("StagePanel", u"Stage", None))
#if QT_CONFIG(tooltip)
        self.buttonHome.setToolTip(QCoreApplication.translate("StagePanel", u"Referenzfahrt (Home) starten", None))
#endif // QT_CONFIG(tooltip)
        self.buttonHome.setText(QCoreApplication.translate("StagePanel", u"Referenzfahrt", None))
        self.labelTarget.setText(QCoreApplication.translate("StagePanel", u"Ziel", None))
        self.labelJogStep.setText(QCoreApplication.translate("StagePanel", u"Schritt", None))
        self.spinJogStep.setSuffix(QCoreApplication.translate("StagePanel", u" \u00b5m", None))
#if QT_CONFIG(tooltip)
        self.buttonJogMinus.setToolTip(QCoreApplication.translate("StagePanel", u"Einen Schritt in negative Richtung", None))
#endif // QT_CONFIG(tooltip)
        self.buttonJogMinus.setText(QCoreApplication.translate("StagePanel", u"\u2212", None))
#if QT_CONFIG(tooltip)
        self.buttonJogPlus.setToolTip(QCoreApplication.translate("StagePanel", u"Einen Schritt in positive Richtung", None))
#endif // QT_CONFIG(tooltip)
        self.buttonJogPlus.setText(QCoreApplication.translate("StagePanel", u"+", None))
#if QT_CONFIG(tooltip)
        self.labelJogContinuous.setToolTip(QCoreApplication.translate("StagePanel", u"Taste gedr\u00fcckt halten", None))
#endif // QT_CONFIG(tooltip)
        self.labelJogContinuous.setText(QCoreApplication.translate("StagePanel", u"Dauerlauf", None))
#if QT_CONFIG(tooltip)
        self.buttonJogContMinus.setToolTip(QCoreApplication.translate("StagePanel", u"F\u00e4hrt in negative Richtung, solange die Taste gedr\u00fcckt ist", None))
#endif // QT_CONFIG(tooltip)
        self.buttonJogContMinus.setText(QCoreApplication.translate("StagePanel", u"\u25c0\u25c0", None))
#if QT_CONFIG(tooltip)
        self.buttonJogContPlus.setToolTip(QCoreApplication.translate("StagePanel", u"F\u00e4hrt in positive Richtung, solange die Taste gedr\u00fcckt ist", None))
#endif // QT_CONFIG(tooltip)
        self.buttonJogContPlus.setText(QCoreApplication.translate("StagePanel", u"\u25b6\u25b6", None))
        self.labelVelocity.setText(QCoreApplication.translate("StagePanel", u"Geschwindigkeit", None))
        self.labelMarks.setText(QCoreApplication.translate("StagePanel", u"Marken", None))
#if QT_CONFIG(tooltip)
        self.listMarks.setToolTip(QCoreApplication.translate("StagePanel", u"Gespeicherte Positionen; Doppelklick f\u00e4hrt zur Marke", None))
#endif // QT_CONFIG(tooltip)
#if QT_CONFIG(tooltip)
        self.editMarkName.setToolTip(QCoreApplication.translate("StagePanel", u"Name der neuen Marke; Enter speichert die aktuelle Position als Marke", None))
#endif // QT_CONFIG(tooltip)
        self.editMarkName.setPlaceholderText(QCoreApplication.translate("StagePanel", u"Name der Marke", None))
#if QT_CONFIG(tooltip)
        self.buttonMarkAdd.setToolTip(QCoreApplication.translate("StagePanel", u"Aktuelle Position als Marke speichern", None))
#endif // QT_CONFIG(tooltip)
        self.buttonMarkAdd.setText(QCoreApplication.translate("StagePanel", u"Marke setzen", None))
        self.buttonMarkGoto.setText(QCoreApplication.translate("StagePanel", u"Anfahren", None))
        self.buttonMarkDelete.setText(QCoreApplication.translate("StagePanel", u"L\u00f6schen", None))
#if QT_CONFIG(tooltip)
        self.spinTarget.setToolTip(QCoreApplication.translate("StagePanel", u"Zielposition; Enter f\u00e4hrt dorthin", None))
#endif // QT_CONFIG(tooltip)
        self.spinTarget.setSuffix(QCoreApplication.translate("StagePanel", u" \u00b5m", None))
#if QT_CONFIG(tooltip)
        self.buttonGoTo.setToolTip(QCoreApplication.translate("StagePanel", u"Zur Zielposition fahren", None))
#endif // QT_CONFIG(tooltip)
        self.buttonGoTo.setText(QCoreApplication.translate("StagePanel", u"Fahren", None))
#if QT_CONFIG(tooltip)
        self.spinVelocity.setToolTip(QCoreApplication.translate("StagePanel", u"Geschwindigkeit f\u00fcr Dauerlauf und Messungen. Zielfahrten (Zielfeld, Marken, Schritte) laufen immer mit der schnellen Positioniergeschwindigkeit.", None))
#endif // QT_CONFIG(tooltip)
        self.spinVelocity.setSuffix(QCoreApplication.translate("StagePanel", u" \u00b5m/s", None))
#if QT_CONFIG(tooltip)
        self.buttonStop.setToolTip(QCoreApplication.translate("StagePanel", u"Bewegung stoppen", None))
#endif // QT_CONFIG(tooltip)
        self.buttonStop.setText(QCoreApplication.translate("StagePanel", u"Stopp", None))
    # retranslateUi

