"""Project circulating prey onto the calibrated E10 side wall."""

from time import monotonic

import numpy as np
from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QBrush, QColor, QPainter, QPainterPath

from stytra.calibration.loom import (
    BG, BLACK, E10_ANIMAL_HEIGHT_MM, E10_FISH_THETA_RAD,
    arena_azimuth_to_projector_angle, wall_height_corrected,
    wall_height_to_projector_radius,
)


E10_PREY_POSITIONS_DEG = (-20, -40, -60)
E10_PREY_ELEVATION_DEG = 18.0
E10_PREY_SIZE_DEG = (4.0, 2.0)
E10_PREY_TRAJECTORY_DEG = (8.0, 4.0)
E10_PREY_FREQUENCY_HZ = 2.0


class CirculatingPreyRenderer:
    def __init__(self, animal_height=E10_ANIMAL_HEIGHT_MM,
                 fish_theta=E10_FISH_THETA_RAD, prey_size_deg=E10_PREY_SIZE_DEG,
                 trajectory_size_deg=E10_PREY_TRAJECTORY_DEG,
                 frequency_hz=E10_PREY_FREQUENCY_HZ):
        self.animal_height = animal_height
        self.fish_theta = fish_theta
        self.trajectory_axes = np.asarray(trajectory_size_deg) / 2
        self.frequency_hz = frequency_hz
        angles = np.linspace(0, 2 * np.pi, 64, endpoint=False)
        self.ellipse_x = prey_size_deg[0] / 2 * np.cos(angles)
        self.ellipse_y = prey_size_deg[1] / 2 * np.sin(angles)

    def geometry(self, center_azimuth_deg, center_elevation_deg, elapsed):
        phase = 2 * np.pi * self.frequency_hz * float(elapsed)
        c, s = np.cos(phase), np.sin(phase)
        a, b = self.trajectory_axes
        azimuth = center_azimuth_deg + a * c
        elevation = center_elevation_deg + b * s
        # Positive elevation is up, so increasing phase is counterclockwise.
        angle = np.arctan2(b * c, -a * s)
        ca, sa = np.cos(angle), np.sin(angle)
        az = azimuth + ca * self.ellipse_x - sa * self.ellipse_y
        el = elevation + sa * self.ellipse_x + ca * self.ellipse_y
        z = wall_height_corrected(np.deg2rad(el), self.animal_height)
        radius = np.array([wall_height_to_projector_radius(value) for value in z])
        phi = np.array([arena_azimuth_to_projector_angle(value)
                        for value in self.fish_theta + np.deg2rad(az)])
        pose = phase, azimuth, elevation, float(np.rad2deg(angle))
        points = radius * np.cos(phi), radius * np.sin(phi)
        return pose, points

    @staticmethod
    def paint(p, w, h, mm_px, points, color):
        x_mm, y_mm = points
        x = w / 2 + x_mm / mm_px
        y = h / 2 + y_mm / mm_px
        path = QPainterPath(QPointF(float(x[0]), float(y[0])))
        for xi, yi in zip(x[1:], y[1:]):
            path.lineTo(QPointF(float(xi), float(yi)))
        path.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setRenderHint(QPainter.Antialiasing, False)
        p.setBrush(QBrush(QColor(*color)))
        p.drawPath(path)


class PreyAlignmentPattern:
    def __init__(self):
        self.renderer = CirculatingPreyRenderer()
        self.started_at = monotonic()

    def paint(self, p, w, h, mm_px):
        elapsed = monotonic() - self.started_at
        p.fillRect(QRectF(0, 0, w, h), QColor(*BLACK))
        for azimuth in E10_PREY_POSITIONS_DEG:
            _, points = self.renderer.geometry(azimuth, E10_PREY_ELEVATION_DEG, elapsed)
            self.renderer.paint(p, w, h, mm_px, points, BG)
