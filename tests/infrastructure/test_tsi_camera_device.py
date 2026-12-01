from __future__ import annotations

import numpy as np

from oct_ui.infrastructure.devices.tsi_camera_device import TsiCameraDevice


def _device(is_color: bool) -> TsiCameraDevice:
    device = TsiCameraDevice()
    device._is_color = is_color
    return device


def test_a_mono_frame_passes_through_unchanged():
    image = np.arange(12, dtype=np.uint16).reshape(3, 4)
    assert _device(False)._to_mono(image) is image


def test_a_bayer_mosaic_becomes_a_mono_image_of_the_same_shape():
    mosaic = np.zeros((6, 8), dtype=np.uint16)
    mosaic[0::2, 0::2], mosaic[0::2, 1::2] = 100, 300
    mosaic[1::2, 0::2], mosaic[1::2, 1::2] = 300, 500
    mono = _device(True)._to_mono(mosaic)
    assert mono.shape == mosaic.shape and np.all(mono[:-1, :-1] == 300)


def test_an_rgb_frame_from_a_demosaicing_driver_is_averaged_to_mono():
    rgb = np.empty((4, 5, 3), dtype=np.uint16)
    rgb[..., 0], rgb[..., 1], rgb[..., 2] = 100, 300, 500
    mono = _device(True)._to_mono(rgb)
    assert mono.shape == (4, 5) and mono.dtype == np.uint16 and np.all(mono == 300)


def test_frames_the_driver_already_made_mono_are_left_alone():
    device = _device(True)
    device._driver_mono = True
    image = np.arange(12, dtype=np.uint16).reshape(3, 4)
    assert device._to_mono(image) is image
