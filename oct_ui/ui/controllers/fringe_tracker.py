"""Fringe-contrast tracker ("fringe finder"): temporal std of a small pixel region."""

from __future__ import annotations

import threading
from collections import deque

import numpy as np

from oct_ui.core.models import Roi


class FringeTracker:
    """Collects the mean of a small region around the picked pixel per frame and reports the
    standard deviation over the last ``window`` frames (the fringe contrast), together with the
    stage position at that time. Independent of the fringe phase, so it also works when the
    display rate undersamples the fringes.

    Thread-safe: with a small ROI the camera thread feeds every frame while the GUI thread
    reads the trace. ``min_interval_s`` thins the stored trace (and the std computation) to
    at most one point per interval so that kilohertz frame rates stay cheap.
    """

    def __init__(
        self,
        window: int = 32,
        history_s: float = 60.0,
        half_size: int = 2,
        min_interval_s: float = 0.0,
    ) -> None:
        self.window = window
        self.history_s = history_s
        self.half_size = half_size
        self.min_interval_s = min_interval_s
        self._lock = threading.Lock()
        self._values: deque[float] = deque(maxlen=window)
        self._trace: deque[tuple[float, float, float]] = deque()  # (t_s, contrast, z_um)
        self._last_trace_t = -np.inf
        self.last_value: float | None = None
        self.last_contrast: float | None = None

    def reset(self) -> None:
        with self._lock:
            self._values.clear()
            self._trace.clear()
            self._last_trace_t = -np.inf
            self.last_value = self.last_contrast = None

    def region_mean(self, image: np.ndarray, roi: Roi, pixel: tuple[int, int]) -> float | None:
        x, y = pixel
        if not roi.contains(x, y):
            return None
        h = self.half_size
        x0, x1 = max(x - h, roi.x0) - roi.x0, min(x + h, roi.x1) - roi.x0 + 1
        y0, y1 = max(y - h, roi.y0) - roi.y0, min(y + h, roi.y1) - roi.y0 + 1
        return float(image[y0:y1, x0:x1].mean())

    def add_frame(
        self,
        t_s: float,
        image: np.ndarray,
        roi: Roi,
        pixel: tuple[int, int] | None,
        z_um: float | None,
    ) -> float | None:
        """Add one frame; returns the current contrast (None while too few samples)."""
        if pixel is None:
            return None
        value = self.region_mean(image, roi, pixel)
        if value is None:
            return None
        with self._lock:
            self.last_value = value
            self._values.append(value)
            if len(self._values) < max(4, self.window // 2):
                return None
            if t_s - self._last_trace_t < self.min_interval_s:
                return self.last_contrast
            self._last_trace_t = t_s
            contrast = float(np.std(self._values))
            self.last_contrast = contrast
            self._trace.append((t_s, contrast, np.nan if z_um is None else z_um))
            while self._trace and t_s - self._trace[0][0] > self.history_s:
                self._trace.popleft()
            return contrast

    def trace(
        self, now_s: float, window_s: float | None = None
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """``(t_rel_s, contrast, z_um)`` with time relative to ``now_s``; ``window_s`` keeps
        only the last seconds (so the position axis does not span the whole history)."""
        with self._lock:
            arr = np.asarray(self._trace) if self._trace else None
        if arr is None:
            empty = np.empty(0)
            return empty, empty, empty
        if window_s is not None:
            arr = arr[arr[:, 0] >= now_s - window_s]
        return arr[:, 0] - now_s, arr[:, 1], arr[:, 2]
