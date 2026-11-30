"""Protocol-independent setup pattern matching the maximum E10 looms."""

import numpy as np
from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QBrush, QColor, QPainter, QPainterPath


E10_LOOM_END_DEG = 60.0
E10_UPPER_ELEVATION_DEG = 33.0
E10_ARENA_HEIGHT_MM = 12.0
E10_ANIMAL_HEIGHT_MM = 2.0
E10_CENTER_ELEVATION_DEG = -15.0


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
    arena_radius_mm = 18.0
    arena_height_mm = E10_ARENA_HEIGHT_MM
    center_elevation_deg = E10_CENTER_ELEVATION_DEG
    projector_radius_mm = 38.0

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
            center_elevation + np.deg2rad(E10_UPPER_ELEVATION_DEG)
            if upper > floor_entry else upper
        )
        wall_lower = np.clip(self.animal_height_mm + self.arena_radius_mm * np.tan(lower), 0, self.arena_height_mm)
        wall_upper = np.clip(self.animal_height_mm + self.arena_radius_mm * np.tan(wall_upper_angle), 0, self.arena_height_mm)
        wall_inner = self.projector_radius_mm - wall_upper
        wall_outer = self.projector_radius_mm - wall_lower
        floor_inner = (
            self.animal_height_mm / np.tan(-lower)
            if lower < floor_entry else self.arena_radius_mm
        )
        floor_outer = (
            self.animal_height_mm / np.tan(-upper)
            if upper < floor_entry else self.arena_radius_mm
        )

        paint_arena_background(
            p, w, h, mm_px, self.arena_radius_mm,
            self.projector_radius_mm - self.arena_height_mm,
            self.projector_radius_mm, (255, 255, 255),
        )
        p.setBrush(QBrush(QColor(0, 0, 0)))
        for angle in self.angles_deg:
            # E10 orientation: fish heading pi/2 plus projector offset pi.
            center = 1.5 * np.pi + np.deg2rad(angle)
            p.drawPath(self.ring_sector(w, h, mm_px, center, beta, wall_inner, wall_outer))
            if floor_inner < floor_outer:
                p.drawPath(
                    self.ring_sector(
                        w, h, mm_px, center, beta, floor_inner, floor_outer
                    )
                )
