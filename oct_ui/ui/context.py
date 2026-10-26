"""Application context handed to tabs: config, shared state and controllers."""

from __future__ import annotations

from dataclasses import dataclass

from oct_ui.infrastructure.config import AppConfig
from oct_ui.ui.controllers.calibration_controller import CalibrationController
from oct_ui.ui.controllers.camera_controller import CameraController
from oct_ui.ui.controllers.connection_controller import ConnectionController
from oct_ui.ui.controllers.live_controller import LiveController
from oct_ui.ui.controllers.scan_controller import ScanController
from oct_ui.ui.controllers.stage_controller import StageController
from oct_ui.ui.session_state import SessionState


@dataclass
class AppContext:
    config: AppConfig
    session: SessionState
    camera: CameraController
    stage: StageController
    connection: ConnectionController
    live: LiveController
    scan: ScanController
    calibration: CalibrationController
