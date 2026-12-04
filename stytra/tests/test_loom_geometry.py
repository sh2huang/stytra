"""Regression tests for the E10 angular geometry (no projector needed)."""

import numpy as np
import pytest
from PyQt5.QtGui import QImage, QPainter

from stytra.calibration.loom import (
    AngularSquareRenderer,
    floor_radius_corrected,
    wall_height_corrected,
)


def test_legacy_square():
    renderer = AngularSquareRenderer(1.0)
    geometry = renderer.geometry(60.0)
    assert geometry["half_angle_rad"] == pytest.approx(np.pi / 6)
    assert geometry["elevation_size_deg"] == 60.0
    assert geometry["wall_angle_deg"] == pytest.approx(63.0)
    assert geometry["floor_projector_inner_radius_mm"] == pytest.approx(2.0)
    assert geometry["floor_projector_outer_radius_mm"] == 18.0
    assert geometry["requested_wall_upper_height_mm"] == pytest.approx(
        2.0 + 18.0 * np.tan(np.deg2rad(18.0))
    )


def test_refracted_rectangular_floor():
    renderer = AngularSquareRenderer(
        1.0, center_elevation_deg=-45.0, end_elevation_angle=40.0,
        refraction_correction=True, arena_height=9.5,
    )
    assert renderer.elevation_size(1.0) == 1.0
    assert renderer.elevation_size(30.5) == pytest.approx(20.5)
    geometry = renderer.geometry(60.0)
    assert geometry["azimuth_size_deg"] == 60.0
    assert geometry["elevation_size_deg"] == 40.0
    assert geometry["floor_projector_inner_radius_mm"] == pytest.approx(1.3269, abs=0.003)
    assert geometry["floor_projector_outer_radius_mm"] == pytest.approx(5.545, abs=0.003)
    assert geometry["wall_projector_inner_radius_mm"] == geometry["wall_projector_outer_radius_mm"]
    assert renderer.projected_area(geometry) == pytest.approx(
        np.pi / 6 * (
            geometry["floor_projector_outer_radius_mm"] ** 2
            - geometry["floor_projector_inner_radius_mm"] ** 2
        )
    )
    inner = renderer.geometry(54.0, 34.0)
    assert inner["elevation_size_deg"] == 34.0
    assert renderer.projected_area(inner) < renderer.projected_area(geometry)
    areas = [renderer.projected_area(renderer.geometry(x)) for x in np.linspace(1, 60, 100)]
    assert np.all(np.diff(areas) > 0)


def test_refracted_side_and_seam():
    renderer = AngularSquareRenderer(
        1.0, end_angle=20.0, center_elevation_deg=10.0,
        refraction_correction=True, arena_height=9.5,
    )
    geometry = renderer.geometry(20.0)
    assert not geometry["floor_is_visible"]
    assert geometry["wall_lower_height_mm"] == pytest.approx(2.0)
    assert geometry["wall_upper_height_mm"] == pytest.approx(
        wall_height_corrected(np.deg2rad(20.0), 2.0)
    )
    assert geometry["wall_upper_height_mm"] == pytest.approx(8.60, abs=0.03)
    assert renderer.projection_calibration["upper_edge_stretch_deg"] == 0.0
    assert floor_radius_corrected(np.deg2rad(-45), 2.0) > 2.0
    crossing = AngularSquareRenderer(1.0, refraction_correction=True).geometry(60.0)
    assert crossing["floor_is_visible"]
    assert crossing["floor_projector_outer_radius_mm"] == 18.0
    assert crossing["wall_lower_height_mm"] == 0.0


@pytest.mark.parametrize("floor_only,wall_background,wall_stimulus", [
    (False, 255, 128),
    (True, 0, 0),
])
def test_floor_only_mask(floor_only, wall_background, wall_stimulus):
    renderer = AngularSquareRenderer(1.0, floor_only=floor_only)
    geometry = renderer.geometry(60.0)
    image = QImage(96, 96, QImage.Format_RGB32)
    painter = QPainter(image)
    renderer.paint_background(painter, 96, 96, 1.0)
    renderer.paint_square(painter, 96, 96, 1.0, [0.0], geometry, (128, 128, 128))
    painter.end()

    assert image.pixelColor(48, 48).red() == 255
    assert image.pixelColor(58, 48).red() == 128
    assert image.pixelColor(70, 48).red() == 0
    assert image.pixelColor(48, 84).red() == wall_background
    assert image.pixelColor(84, 48).red() == wall_stimulus

    floor_area = geometry["half_angle_rad"] * (
        geometry["floor_projector_outer_radius_mm"] ** 2
        - geometry["floor_projector_inner_radius_mm"] ** 2
    )
    if floor_only:
        assert renderer.projected_area(geometry) == pytest.approx(floor_area)
    else:
        assert renderer.projected_area(geometry) > floor_area
