# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'main_window.ui'
##
## Created by: Qt User Interface Compiler version 6.12.0
##
## WARNING! All changes made in this file will be lost when recompiling UI file!
################################################################################

from PySide6.QtCore import (QCoreApplication, QDate, QDateTime, QLocale,
    QMetaObject, QObject, QPoint, QRect,
    QSize, QTime, QUrl, Qt)
from PySide6.QtGui import (QAction, QBrush, QColor, QConicalGradient,
    QCursor, QFont, QFontDatabase, QGradient,
    QIcon, QImage, QKeySequence, QLinearGradient,
    QPainter, QPalette, QPixmap, QRadialGradient,
    QTransform)
from PySide6.QtWidgets import (QApplication, QDockWidget, QFrame, QMainWindow,
    QPlainTextEdit, QScrollArea, QSizePolicy, QSpacerItem,
    QStatusBar, QTabWidget, QToolBar, QVBoxLayout,
    QWidget)

from oct_ui.ui.widgets.camera_panel import CameraPanel
from oct_ui.ui.widgets.devices_panel import DevicesPanel
from oct_ui.ui.widgets.scan_panel import ScanPanel
from oct_ui.ui.widgets.stage_panel import StagePanel

class Ui_MainWindow(object):
    def setupUi(self, MainWindow):
        if not MainWindow.objectName():
            MainWindow.setObjectName(u"MainWindow")
        MainWindow.resize(1127, 683)
        self.actionConnect = QAction(MainWindow)
        self.actionConnect.setObjectName(u"actionConnect")
        self.actionConnect.setCheckable(False)
        self.actionDisconnect = QAction(MainWindow)
        self.actionDisconnect.setObjectName(u"actionDisconnect")
        self.actionDisconnect.setCheckable(False)
        self.actionSimulation = QAction(MainWindow)
        self.actionSimulation.setObjectName(u"actionSimulation")
        self.actionSimulation.setCheckable(True)
        self.actionDataFolder = QAction(MainWindow)
        self.actionDataFolder.setObjectName(u"actionDataFolder")
        self.actionDataFolder.setCheckable(False)
        self.actionPresetLoad = QAction(MainWindow)
        self.actionPresetLoad.setObjectName(u"actionPresetLoad")
        self.actionPresetLoad.setCheckable(False)
        self.actionToggleControls = QAction(MainWindow)
        self.actionToggleControls.setObjectName(u"actionToggleControls")
        self.actionToggleControls.setCheckable(True)
        self.actionToggleControls.setChecked(True)
        self.actionToggleScan = QAction(MainWindow)
        self.actionToggleScan.setObjectName(u"actionToggleScan")
        self.actionToggleScan.setCheckable(True)
        self.actionToggleScan.setChecked(True)
        self.actionToggleLog = QAction(MainWindow)
        self.actionToggleLog.setObjectName(u"actionToggleLog")
        self.actionToggleLog.setCheckable(True)
        self.actionToggleLog.setChecked(True)
        self.actionSwitchProfile = QAction(MainWindow)
        self.actionSwitchProfile.setObjectName(u"actionSwitchProfile")
        self.actionFullScreen = QAction(MainWindow)
        self.actionFullScreen.setObjectName(u"actionFullScreen")
        self.actionFullScreen.setCheckable(True)
        self.actionShortcutHelp = QAction(MainWindow)
        self.actionShortcutHelp.setObjectName(u"actionShortcutHelp")
        self.actionShortcutHelp.setCheckable(False)
        self.actionPresetSave = QAction(MainWindow)
        self.actionPresetSave.setObjectName(u"actionPresetSave")
        self.actionPresetSave.setCheckable(False)
        self.centralwidget = QWidget(MainWindow)
        self.centralwidget.setObjectName(u"centralwidget")
        self.centralLayout = QVBoxLayout(self.centralwidget)
        self.centralLayout.setObjectName(u"centralLayout")
        self.centralLayout.setContentsMargins(0, 0, 0, 0)
        self.tabWidget = QTabWidget(self.centralwidget)
        self.tabWidget.setObjectName(u"tabWidget")

        self.centralLayout.addWidget(self.tabWidget)

        MainWindow.setCentralWidget(self.centralwidget)
        self.toolBar = QToolBar(MainWindow)
        self.toolBar.setObjectName(u"toolBar")
        self.toolBar.setMovable(False)
        MainWindow.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.toolBar)
        self.dockControls = QDockWidget(MainWindow)
        self.dockControls.setObjectName(u"dockControls")
        self.dockControls.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable|QDockWidget.DockWidgetFeature.DockWidgetFloatable|QDockWidget.DockWidgetFeature.DockWidgetMovable)
        self.dockControls.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea|Qt.DockWidgetArea.RightDockWidgetArea)
        self.dockContents = QWidget()
        self.dockContents.setObjectName(u"dockContents")
        self.dockLayout = QVBoxLayout(self.dockContents)
        self.dockLayout.setObjectName(u"dockLayout")
        self.dockLayout.setContentsMargins(0, 0, 0, 0)
        self.scrollControls = QScrollArea(self.dockContents)
        self.scrollControls.setObjectName(u"scrollControls")
        self.scrollControls.setFrameShape(QFrame.Shape.NoFrame)
        self.scrollControls.setWidgetResizable(True)
        self.contentControls = QWidget()
        self.contentControls.setObjectName(u"contentControls")
        self.contentControls.setGeometry(QRect(0, 0, 394, 610))
        self.contentControls.setMinimumSize(QSize(340, 0))
        self.controlsLayout = QVBoxLayout(self.contentControls)
        self.controlsLayout.setSpacing(6)
        self.controlsLayout.setObjectName(u"controlsLayout")
        self.controlsLayout.setContentsMargins(4, 4, 4, 4)
        self.devicesPanel = DevicesPanel(self.contentControls)
        self.devicesPanel.setObjectName(u"devicesPanel")

        self.controlsLayout.addWidget(self.devicesPanel)

        self.cameraPanel = CameraPanel(self.contentControls)
        self.cameraPanel.setObjectName(u"cameraPanel")

        self.controlsLayout.addWidget(self.cameraPanel)

        self.stagePanel = StagePanel(self.contentControls)
        self.stagePanel.setObjectName(u"stagePanel")

        self.controlsLayout.addWidget(self.stagePanel)

        self.spacerControls = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.controlsLayout.addItem(self.spacerControls)

        self.scrollControls.setWidget(self.contentControls)

        self.dockLayout.addWidget(self.scrollControls)

        self.dockControls.setWidget(self.dockContents)
        MainWindow.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.dockControls)
        self.dockScan = QDockWidget(MainWindow)
        self.dockScan.setObjectName(u"dockScan")
        self.dockScan.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable|QDockWidget.DockWidgetFeature.DockWidgetFloatable|QDockWidget.DockWidgetFeature.DockWidgetMovable)
        self.dockScan.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea|Qt.DockWidgetArea.RightDockWidgetArea)
        self.dockScanContents = QWidget()
        self.dockScanContents.setObjectName(u"dockScanContents")
        self.dockScanLayout = QVBoxLayout(self.dockScanContents)
        self.dockScanLayout.setObjectName(u"dockScanLayout")
        self.dockScanLayout.setContentsMargins(0, 0, 0, 0)
        self.scrollScan = QScrollArea(self.dockScanContents)
        self.scrollScan.setObjectName(u"scrollScan")
        self.scrollScan.setFrameShape(QFrame.Shape.NoFrame)
        self.scrollScan.setWidgetResizable(True)
        self.contentScan = QWidget()
        self.contentScan.setObjectName(u"contentScan")
        self.contentScan.setGeometry(QRect(0, 0, 358, 610))
        self.contentScan.setMinimumSize(QSize(330, 0))
        self.scanLayout = QVBoxLayout(self.contentScan)
        self.scanLayout.setSpacing(6)
        self.scanLayout.setObjectName(u"scanLayout")
        self.scanLayout.setContentsMargins(4, 4, 4, 4)
        self.scanPanel = ScanPanel(self.contentScan)
        self.scanPanel.setObjectName(u"scanPanel")

        self.scanLayout.addWidget(self.scanPanel)

        self.spacerScan = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.scanLayout.addItem(self.spacerScan)

        self.scrollScan.setWidget(self.contentScan)

        self.dockScanLayout.addWidget(self.scrollScan)

        self.dockScan.setWidget(self.dockScanContents)
        MainWindow.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dockScan)
        self.dockLog = QDockWidget(MainWindow)
        self.dockLog.setObjectName(u"dockLog")
        self.dockLog.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.dockLog.setAllowedAreas(Qt.DockWidgetArea.BottomDockWidgetArea)
        self.dockLogContents = QWidget()
        self.dockLogContents.setObjectName(u"dockLogContents")
        self.dockLogLayout = QVBoxLayout(self.dockLogContents)
        self.dockLogLayout.setObjectName(u"dockLogLayout")
        self.dockLogLayout.setContentsMargins(0, 0, 0, 0)
        self.editLog = QPlainTextEdit(self.dockLogContents)
        self.editLog.setObjectName(u"editLog")
        self.editLog.setMinimumSize(QSize(0, 60))
        self.editLog.setReadOnly(True)
        self.editLog.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)

        self.dockLogLayout.addWidget(self.editLog)

        self.dockLog.setWidget(self.dockLogContents)
        MainWindow.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.dockLog)
        self.statusbar = QStatusBar(MainWindow)
        self.statusbar.setObjectName(u"statusbar")
        MainWindow.setStatusBar(self.statusbar)

        self.toolBar.addAction(self.actionConnect)
        self.toolBar.addAction(self.actionDisconnect)
        self.toolBar.addSeparator()
        self.toolBar.addAction(self.actionSimulation)
        self.toolBar.addSeparator()
        self.toolBar.addAction(self.actionDataFolder)
        self.toolBar.addSeparator()
        self.toolBar.addAction(self.actionPresetLoad)
        self.toolBar.addAction(self.actionPresetSave)
        self.toolBar.addSeparator()
        self.toolBar.addAction(self.actionToggleControls)
        self.toolBar.addAction(self.actionToggleScan)
        self.toolBar.addAction(self.actionToggleLog)
        self.toolBar.addAction(self.actionFullScreen)
        self.toolBar.addSeparator()
        self.toolBar.addAction(self.actionShortcutHelp)
        self.toolBar.addSeparator()
        self.toolBar.addAction(self.actionSwitchProfile)

        self.retranslateUi(MainWindow)

        QMetaObject.connectSlotsByName(MainWindow)
    # setupUi

    def retranslateUi(self, MainWindow):
        self.actionConnect.setText(QCoreApplication.translate("MainWindow", u"Verbinden", None))
#if QT_CONFIG(tooltip)
        self.actionConnect.setToolTip(QCoreApplication.translate("MainWindow", u"Kamera und Stage verbinden", None))
#endif // QT_CONFIG(tooltip)
        self.actionDisconnect.setText(QCoreApplication.translate("MainWindow", u"Trennen", None))
#if QT_CONFIG(tooltip)
        self.actionDisconnect.setToolTip(QCoreApplication.translate("MainWindow", u"Alle Ger\u00e4te trennen", None))
#endif // QT_CONFIG(tooltip)
        self.actionSimulation.setText(QCoreApplication.translate("MainWindow", u"Simulation", None))
#if QT_CONFIG(tooltip)
        self.actionSimulation.setToolTip(QCoreApplication.translate("MainWindow", u"Simulierte Kamera und Stage statt echter Hardware verwenden", None))
#endif // QT_CONFIG(tooltip)
        self.actionDataFolder.setText(QCoreApplication.translate("MainWindow", u"Datenordner \u2026", None))
#if QT_CONFIG(tooltip)
        self.actionDataFolder.setToolTip(QCoreApplication.translate("MainWindow", u"Ordner f\u00fcr Messdaten w\u00e4hlen", None))
#endif // QT_CONFIG(tooltip)
        self.actionPresetLoad.setText(QCoreApplication.translate("MainWindow", u"Preset laden \u2026", None))
#if QT_CONFIG(tooltip)
        self.actionPresetLoad.setToolTip(QCoreApplication.translate("MainWindow", u"Scan-Einstellungen aus einer JSON-Datei laden", None))
#endif // QT_CONFIG(tooltip)
        self.actionToggleControls.setText(QCoreApplication.translate("MainWindow", u"Steuerung", None))
#if QT_CONFIG(tooltip)
        self.actionToggleControls.setToolTip(QCoreApplication.translate("MainWindow", u"Seitenleiste mit Ger\u00e4ten, Kamera und Stage ein- oder ausblenden", None))
#endif // QT_CONFIG(tooltip)
        self.actionToggleScan.setText(QCoreApplication.translate("MainWindow", u"Scan-Panel", None))
#if QT_CONFIG(tooltip)
        self.actionToggleScan.setToolTip(QCoreApplication.translate("MainWindow", u"Scan-Einrichtung ein- oder ausblenden, z. B. um mehr Platz f\u00fcr das Bild zu haben", None))
#endif // QT_CONFIG(tooltip)
        self.actionToggleLog.setText(QCoreApplication.translate("MainWindow", u"Protokoll", None))
#if QT_CONFIG(tooltip)
        self.actionToggleLog.setToolTip(QCoreApplication.translate("MainWindow", u"Protokoll mit Meldungen und Fehlern unten ein- oder ausblenden", None))
#endif // QT_CONFIG(tooltip)
        self.actionSwitchProfile.setText(QCoreApplication.translate("MainWindow", u"Modus wechseln", None))
#if QT_CONFIG(tooltip)
        self.actionSwitchProfile.setToolTip(QCoreApplication.translate("MainWindow", u"Zwischen Praktikumsmodus und Expertenmodus wechseln (die Ger\u00e4te werden neu verbunden)", None))
#endif // QT_CONFIG(tooltip)
        self.actionFullScreen.setText(QCoreApplication.translate("MainWindow", u"Vollbild", None))
#if QT_CONFIG(tooltip)
        self.actionFullScreen.setToolTip(QCoreApplication.translate("MainWindow", u"Zwischen Vollbild und Fenster wechseln", None))
#endif // QT_CONFIG(tooltip)
        self.actionShortcutHelp.setText(QCoreApplication.translate("MainWindow", u"Tastenk\u00fcrzel", None))
#if QT_CONFIG(tooltip)
        self.actionShortcutHelp.setToolTip(QCoreApplication.translate("MainWindow", u"\u00dcbersicht aller Tastenk\u00fcrzel anzeigen", None))
#endif // QT_CONFIG(tooltip)
        self.actionPresetSave.setText(QCoreApplication.translate("MainWindow", u"Preset speichern \u2026", None))
#if QT_CONFIG(tooltip)
        self.actionPresetSave.setToolTip(QCoreApplication.translate("MainWindow", u"Aktuelle Scan-Einstellungen als JSON-Datei speichern", None))
#endif // QT_CONFIG(tooltip)
        self.dockControls.setWindowTitle(QCoreApplication.translate("MainWindow", u"Steuerung", None))
        self.dockScan.setWindowTitle(QCoreApplication.translate("MainWindow", u"Scan-Einrichtung", None))
        self.dockLog.setWindowTitle(QCoreApplication.translate("MainWindow", u"Protokoll", None))
        pass
    # retranslateUi

