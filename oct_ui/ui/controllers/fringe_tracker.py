"""Fringe-contrast tracker ("fringe finder"): temporal std of a small pixel region."""

from __future__ import annotations

import threading
from collections import deque
from collections.abc import Callable

import numpy as np

from oct_ui.core.models import Roi

_TRACE_RESOLUTION_S = 1e-3  # capacity of the trace ring buffer: one point per millisecond
_MAX_POINTS = 200_000

ZSource = float | Callable[[], float | None] | None


class FringeTracker:
    """Collects the mean of a small region around the picked pixel per frame and reports the
    standard deviation over the last ``window`` frames (the fringe contrast), together with the
    stage position at that time. Independent of the fringe phase, so it also works when the
    display rate undersamples the fringes.

    Meant to be fed from the camera thread for *every* frame, so the per-frame work is tiny:
    only the (2 * half_size + 1)^2 region around the pixel is sliced (the frame is never
    copied) and appended to a short window. The std, the stage position lookup and the trace
    point are computed at most once per ``min_interval_s``.

    Thread-safe: the GUI thread reads :attr:`last_value`, :attr:`last_contrast` and
    :meth:`trace` while the camera thread feeds frames. The trace lives in a preallocated ring
    buffer, so reading it is a cheap array slice.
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
        self._capacity = int(min(max(history_s / _TRACE_RESOLUTION_S, 16), _MAX_POINTS))
        self._buf = np.empty((self._capacity, 3))  # columns: t_s, contrast, z_um
        self._head = 0  # next write index
        self._count = 0
        self._last_trace_t = -np.inf
        self.last_value: float | None = None
        self.last_contrast: float | None = None
        #: counts the frames fed since creation (lets pollers skip unchanged state)
        self.version = 0

    def reset(self) -> None:
        with self._lock:
            self._values.clear()
            self._head = self._count = 0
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
        z_um: ZSource,
    ) -> float | None:
        """Add one frame; returns the current contrast (None while too few samples).

        ``z_um`` is the stage position or a callable returning it; the callable is only
        invoked when a trace point is stored (not for every frame)."""
        if pixel is None:
            return None
        value = self.region_mean(image, roi, pixel)
        if value is None:
            return None
        return self.add_value(t_s, value, z_um)

    def add_value(self, t_s: float, value: float, z_um: ZSource = None) -> float | None:
        """Like :meth:`add_frame` for an already extracted region mean."""
        with self._lock:
            self.last_value = value
            self.version += 1
            self._values.append(value)
            if len(self._values) < max(4, self.window // 2):
                return None
            if t_s - self._last_trace_t < self.min_interval_s:
                return self.last_contrast
            self._last_trace_t = t_s
            contrast = float(np.std(self._values))
            self.last_contrast = contrast
        z = z_um() if callable(z_um) else z_um  # outside the lock: may read the stage worker
        with self._lock:
            row = self._buf[self._head]
            row[0], row[1], row[2] = t_s, contrast, np.nan if z is None else z
            self._head = (self._head + 1) % self._capacity
            self._count = min(self._count + 1, self._capacity)
        return contrast

    def trace(
        self, now_s: float, window_s: float | None = None
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """``(t_rel_s, contrast, z_um)`` with time relative to ``now_s``; ``window_s`` keeps
        only the last seconds (so the position axis does not span the whole history)."""
        span = self.history_s if window_s is None else min(window_s, self.history_s)
        with self._lock:
            n, head = self._count, self._head
            if n == 0:
                empty = np.empty(0)
                return empty, empty, empty
            if self.min_interval_s > 0:  # points are spaced: only the newest rows can matter
                n = min(n, int(span / self.min_interval_s) + 2)
            if head >= n:
                arr = self._buf[head - n : head].copy()
            else:
                arr = np.concatenate((self._buf[self._capacity - (n - head) :], self._buf[:head]))
        arr = arr[np.searchsorted(arr[:, 0], now_s - span, side="left") :]
        return arr[:, 0] - now_s, arr[:, 1], arr[:, 2]
