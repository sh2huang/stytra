"""Protocol-independent setup pattern matching the maximum E10 looms."""

import numpy as np
from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QBrush, QColor, QPainter, QPainterPath


# Physical setup and projector calibration
ARENA_RADIUS_MM = 18.0
ARENA_HEIGHT_MM = 12.0
PROJECTION_DIAMETER_MM = 76.0
PROJECTION_RADIUS_MM = PROJECTION_DIAMETER_MM / 2.0
FLOOR_PROJECTOR_MM_PER_FLOOR_MM = 1.0
WALL_PROJECTOR_RADIUS_AT_Z0_MM = PROJECTION_RADIUS_MM
WALL_MM_PER_PROJECTOR_MM = 1.0
PROJECTOR_AZIMUTH_SIGN = 1.0
PROJECTOR_AZIMUTH_OFFSET_RAD = np.pi

# Reference geometry shared by the static alignment pattern and final protocol.
E10_LOOM_END_DEG = 60.0
E10_UPPER_EDGE_STRETCH_DEG = 3.0
E10_ANIMAL_HEIGHT_MM = 2.0
E10_CENTER_ELEVATION_DEG = -15.0
E10_FISH_THETA_RAD = np.pi / 2.0

# Retain the previous calibration names for existing callers.
E10_ARENA_HEIGHT_MM = ARENA_HEIGHT_MM
E10_UPPER_ELEVATION_DEG = E10_LOOM_END_DEG / 2.0 + E10_UPPER_EDGE_STRETCH_DEG


def floor_radius_to_projector_radius(floor_radius_mm):
    return float(floor_radius_mm) * FLOOR_PROJECTOR_MM_PER_FLOOR_MM


def wall_height_to_projector_radius(wall_height_mm):
    return WALL_PROJECTOR_RADIUS_AT_Z0_MM - (
        float(wall_height_mm) / WALL_MM_PER_PROJECTOR_MM
    )


def arena_azimuth_to_projector_angle(arena_azimuth_rad):
    return PROJECTOR_AZIMUTH_OFFSET_RAD + PROJECTOR_AZIMUTH_SIGN * float(arena_azimuth_rad)


def projection_calibration_metadata(end_angle):
    """Record the calibration used for each stimulus in the static stimulus log."""
    return dict(
        arena_radius_mm=ARENA_RADIUS_MM,
        projection_diameter_mm=PROJECTION_DIAMETER_MM,
        floor_projector_mm_per_floor_mm=FLOOR_PROJECTOR_MM_PER_FLOOR_MM,
        wall_projector_radius_at_z0_mm=WALL_PROJECTOR_RADIUS_AT_Z0_MM,
        wall_mm_per_projector_mm=WALL_MM_PER_PROJECTOR_MM,
        projector_azimuth_sign=PROJECTOR_AZIMUTH_SIGN,
        projector_azimuth_offset_rad=PROJECTOR_AZIMUTH_OFFSET_RAD,
        upper_edge_stretch_deg=(
            E10_UPPER_EDGE_STRETCH_DEG if end_angle == E10_LOOM_END_DEG else 0.0
        ),
    )


def paint_arena_background(p, w, h, mm_px, floor_radius, wall_inner, wall_outer, color):
    """Draw the valid floor disk and wall annulus on black."""
    p.setPen(Qt.NoPen)
    p.setRenderHint(QPainter.Antialiasing, False)
    p.setBrush(QBrush(QColor(0, 0, 0)))
    p.drawRect(QRectF(-1.0, -1.0, float(w) + 2.0, float(h) + 2.0))
    path = QPainterPath()
    path.setFillRule(Qt.OddEvenFill)
    center = QPointF(float(w) / 2.0, float(h) / 2.0)
    for radius in (floor_radius, wall_inner, wall_outer):
        radius_px = radius / mm_px
        path.addEllipse(center, radius_px, radius_px)
    p.setBrush(QBrush(QColor(*color)))
    p.drawPath(path)


class LoomAlignmentPattern:
    """Four static maximum looms using the shared E10 calibration parameters."""

    angles_deg = (-105.0, -40.0, 40.0, 105.0)
    full_angle_deg = E10_LOOM_END_DEG
    animal_height_mm = E10_ANIMAL_HEIGHT_MM
    arena_radius_mm = ARENA_RADIUS_MM
    arena_height_mm = ARENA_HEIGHT_MM
    center_elevation_deg = E10_CENTER_ELEVATION_DEG
    fish_theta = E10_FISH_THETA_RAD
    projector_radius_mm = PROJECTION_RADIUS_MM

    @staticmethod
    def ring_sector(w, h, mm_px, center, beta, inner_radius, outer_radius):
        """Map an annular sector to pixels using the current calibrated scale."""
        angles = np.linspace(center - beta, center + beta, 181)
        cx, cy = float(w) / 2.0, float(h) / 2.0
        scale = max(float(mm_px), 1e-12)
        path = QPainterPath()
        path.moveTo(
            QPointF(
                cx + outer_radius * np.cos(angles[0]) / scale,
                cy + outer_radius * np.sin(angles[0]) / scale,
            )
        )
        for radius, edge_angles in (
            (outer_radius, angles[1:]),
            (inner_radius, angles[::-1]),
        ):
            for angle in edge_angles:
                path.lineTo(
                    QPointF(
                        cx + radius * np.cos(angle) / scale,
                        cy + radius * np.sin(angle) / scale,
                    )
                )
        path.closeSubpath()
        return path

    def paint(self, p, w, h, mm_px):
        """Draw the masked background and maximum loom footprints."""
        beta = np.deg2rad(self.full_angle_deg) / 2.0
        center_elevation = np.deg2rad(self.center_elevation_deg)
        lower = center_elevation - beta
        upper = center_elevation + beta
        floor_entry = -np.arctan2(self.animal_height_mm, self.arena_radius_mm)
        wall_upper_angle = (
            upper + np.deg2rad(E10_UPPER_EDGE_STRETCH_DEG)
            if upper > floor_entry and self.full_angle_deg == E10_LOOM_END_DEG else upper
        )
        wall_lower = np.clip(self.animal_height_mm + self.arena_radius_mm * np.tan(lower), 0, self.arena_height_mm)
        wall_upper = np.clip(self.animal_height_mm + self.arena_radius_mm * np.tan(wall_upper_angle), 0, self.arena_height_mm)
        wall_inner = wall_height_to_projector_radius(wall_upper)
        wall_outer = wall_height_to_projector_radius(wall_lower)
        floor_inner = (
            self.animal_height_mm / np.tan(-lower)
            if lower < floor_entry else self.arena_radius_mm
        )
        floor_outer = (
            self.animal_height_mm / np.tan(-upper)
            if upper < floor_entry else self.arena_radius_mm
        )

        paint_arena_background(
            p, w, h, mm_px, floor_radius_to_projector_radius(self.arena_radius_mm),
            wall_height_to_projector_radius(self.arena_height_mm),
            wall_height_to_projector_radius(0.0), (255, 255, 255),
        )
        p.setBrush(QBrush(QColor(0, 0, 0)))
        for angle in self.angles_deg:
            center = arena_azimuth_to_projector_angle(
                self.fish_theta + np.deg2rad(angle)
            )
            p.drawPath(self.ring_sector(w, h, mm_px, center, beta, wall_inner, wall_outer))
            if floor_inner < floor_outer:
                p.drawPath(
                    self.ring_sector(
                        w, h, mm_px, center, beta,
                        floor_radius_to_projector_radius(floor_inner),
                        floor_radius_to_projector_radius(floor_outer),
                    )
                )
