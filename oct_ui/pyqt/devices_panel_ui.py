# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'devices_panel.ui'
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
from PySide6.QtWidgets import (QApplication, QGridLayout, QGroupBox, QLabel,
    QPushButton, QSizePolicy, QWidget)

from oct_ui.ui.widgets.status_led import StatusLed

class Ui_DevicesPanel(object):
    def setupUi(self, DevicesPanel):
        if not DevicesPanel.objectName():
            DevicesPanel.setObjectName(u"DevicesPanel")
        DevicesPanel.resize(300, 80)
        self.gridLayout = QGridLayout(DevicesPanel)
        self.gridLayout.setSpacing(6)
        self.gridLayout.setObjectName(u"gridLayout")
        self.ledCamera = StatusLed(DevicesPanel)
        self.ledCamera.setObjectName(u"ledCamera")

        self.gridLayout.addWidget(self.ledCamera, 0, 0, 1, 1)

        self.labelCamera = QLabel(DevicesPanel)
        self.labelCamera.setObjectName(u"labelCamera")

        self.gridLayout.addWidget(self.labelCamera, 0, 1, 1, 1)

        self.buttonCameraConnect = QPushButton(DevicesPanel)
        self.buttonCameraConnect.setObjectName(u"buttonCameraConnect")

        self.gridLayout.addWidget(self.buttonCameraConnect, 0, 2, 1, 1)

        self.valueCameraState = QLabel(DevicesPanel)
        self.valueCameraState.setObjectName(u"valueCameraState")

        self.gridLayout.addWidget(self.valueCameraState, 1, 1, 1, 2)

        self.ledStage = StatusLed(DevicesPanel)
        self.ledStage.setObjectName(u"ledStage")

        self.gridLayout.addWidget(self.ledStage, 2, 0, 1, 1)

        self.labelStage = QLabel(DevicesPanel)
        self.labelStage.setObjectName(u"labelStage")

        self.gridLayout.addWidget(self.labelStage, 2, 1, 1, 1)

        self.buttonStageConnect = QPushButton(DevicesPanel)
        self.buttonStageConnect.setObjectName(u"buttonStageConnect")

        self.gridLayout.addWidget(self.buttonStageConnect, 2, 2, 1, 1)

        self.valueStageState = QLabel(DevicesPanel)
        self.valueStageState.setObjectName(u"valueStageState")

        self.gridLayout.addWidget(self.valueStageState, 3, 1, 1, 2)


        self.retranslateUi(DevicesPanel)

        QMetaObject.connectSlotsByName(DevicesPanel)
    # setupUi

    def retranslateUi(self, DevicesPanel):
        DevicesPanel.setTitle(QCoreApplication.translate("DevicesPanel", u"Ger\u00e4te", None))
        self.labelCamera.setText(QCoreApplication.translate("DevicesPanel", u"Kamera", None))
        self.buttonCameraConnect.setText(QCoreApplication.translate("DevicesPanel", u"Verbinden", None))
#if QT_CONFIG(tooltip)
        self.buttonCameraConnect.setToolTip(QCoreApplication.translate("DevicesPanel", u"Kamera verbinden oder trennen", None))
#endif // QT_CONFIG(tooltip)
        self.labelStage.setText(QCoreApplication.translate("DevicesPanel", u"Stage", None))
        self.buttonStageConnect.setText(QCoreApplication.translate("DevicesPanel", u"Verbinden", None))
#if QT_CONFIG(tooltip)
        self.buttonStageConnect.setToolTip(QCoreApplication.translate("DevicesPanel", u"Stage verbinden oder trennen", None))
#endif // QT_CONFIG(tooltip)
    # retranslateUi

