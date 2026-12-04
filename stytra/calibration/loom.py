"""Shared angular-square geometry, rendering and static E10 alignment pattern."""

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

E10_FRONT_AZIMUTH_DEG = 40
E10_REAR_AZIMUTH_DEG = 105

BG = (255, 255, 255)
BLACK = (0, 0, 0)

# Falcon 351008: inner dimensions and plastic thickness in mm.
# Film is optically coupled to the outside of the plastic. Treat the
# liquid as water; the existing projector calibration defines film bounds.
DISH_INNER_RADIUS_MM = 17.5
DISH_FLOOR_THICKNESS_MM = 1.01
DISH_WALL_THICKNESS_MM = 0.76
WATER_REFRACTIVE_INDEX = 1.333
PLASTIC_REFRACTIVE_INDEX = 1.55


def floor_radius_corrected(elevation_rad, animal_height):
    """External floor-film radius for a downward ray traced from the eye."""
    if elevation_rad >= 0.0:
        return np.inf
    plastic_angle = np.arcsin(
        WATER_REFRACTIVE_INDEX / PLASTIC_REFRACTIVE_INDEX * np.cos(elevation_rad)
    )
    return (
        animal_height / np.tan(-elevation_rad)
        + DISH_FLOOR_THICKNESS_MM * np.tan(plastic_angle)
    )


def wall_height_corrected(elevation_rad, animal_height):
    """External side-film height, measured from the inner floor plane."""
    plastic_angle = np.arcsin(
        WATER_REFRACTIVE_INDEX / PLASTIC_REFRACTIVE_INDEX * np.sin(elevation_rad)
    )
    return (
        animal_height + DISH_INNER_RADIUS_MM * np.tan(elevation_rad)
        + DISH_WALL_THICKNESS_MM * np.tan(plastic_angle)
    )


def _boundary_angle(mapping, target, low, high):
    """Invert a monotonically increasing radial/height mapping (radians)."""
    for _ in range(48):
        mid = (low + high) / 2.0
        if mapping(mid) < target:
            low = mid
        else:
            high = mid
    return (low + high) / 2.0


def floor_radius_to_projector_radius(floor_radius_mm):
    return float(floor_radius_mm) * FLOOR_PROJECTOR_MM_PER_FLOOR_MM


def wall_height_to_projector_radius(wall_height_mm):
    return WALL_PROJECTOR_RADIUS_AT_Z0_MM - (
        float(wall_height_mm) / WALL_MM_PER_PROJECTOR_MM
    )


def arena_azimuth_to_projector_angle(arena_azimuth_rad):
    return PROJECTOR_AZIMUTH_OFFSET_RAD + PROJECTOR_AZIMUTH_SIGN * float(arena_azimuth_rad)


def projection_calibration_metadata(end_angle, refraction_correction=False, square=True):
    """Record the calibration used for each stimulus in the static stimulus log."""
    metadata = dict(
        arena_radius_mm=ARENA_RADIUS_MM,
        projection_diameter_mm=PROJECTION_DIAMETER_MM,
        floor_projector_mm_per_floor_mm=FLOOR_PROJECTOR_MM_PER_FLOOR_MM,
        wall_projector_radius_at_z0_mm=WALL_PROJECTOR_RADIUS_AT_Z0_MM,
        wall_mm_per_projector_mm=WALL_MM_PER_PROJECTOR_MM,
        projector_azimuth_sign=PROJECTOR_AZIMUTH_SIGN,
        projector_azimuth_offset_rad=PROJECTOR_AZIMUTH_OFFSET_RAD,
        upper_edge_stretch_deg=(
            E10_UPPER_EDGE_STRETCH_DEG
            if end_angle == E10_LOOM_END_DEG and square and not refraction_correction
            else 0.0
        ),
        refraction_correction=bool(refraction_correction),
    )
    if refraction_correction:
        metadata.update(
            dish_inner_radius_mm=DISH_INNER_RADIUS_MM,
            dish_floor_thickness_mm=DISH_FLOOR_THICKNESS_MM,
            dish_wall_thickness_mm=DISH_WALL_THICKNESS_MM,
            water_refractive_index=WATER_REFRACTIVE_INDEX,
            plastic_refractive_index=PLASTIC_REFRACTIVE_INDEX,
            wall_height_origin="inner_floor",
        )
    return metadata


def paint_arena_background(p, w, h, mm_px, floor_radius, wall_inner, wall_outer,
                           color, *, floor_only=False):
    """Draw the floor disk and optional wall annulus on black."""
    p.setPen(Qt.NoPen)
    p.setRenderHint(QPainter.Antialiasing, False)
    p.setBrush(QBrush(QColor(0, 0, 0)))
    p.drawRect(QRectF(-1.0, -1.0, float(w) + 2.0, float(h) + 2.0))
    path = QPainterPath()
    path.setFillRule(Qt.OddEvenFill)
    center = QPointF(float(w) / 2.0, float(h) / 2.0)
    radii = (floor_radius,) if floor_only else (floor_radius, wall_inner, wall_outer)
    for radius in radii:
        radius_px = radius / mm_px
        path.addEllipse(center, radius_px, radius_px)
    p.setBrush(QBrush(QColor(*color)))
    p.drawPath(path)


def paint_background(p, w, h, mm_px, arena_height=ARENA_HEIGHT_MM, color=BG,
                     *, floor_only=False):
    """Illuminate the calibrated floor and optionally the wall."""
    paint_arena_background(
        p, w, h, mm_px, floor_radius_to_projector_radius(ARENA_RADIUS_MM),
        wall_height_to_projector_radius(arena_height),
        wall_height_to_projector_radius(0.0), color, floor_only=floor_only,
    )


def create_ring_sector_path(
    display_width_px,
    display_height_px,
    millimeters_per_pixel,
    center_direction_rad,
    half_horizontal_angle_rad,
    inner_radius_mm,
    outer_radius_mm,
    number_of_edge_points=181,
):
    """Create an annular sector in projector coordinates."""
    inner_radius_mm = float(inner_radius_mm)
    outer_radius_mm = float(outer_radius_mm)
    half_horizontal_angle_rad = float(half_horizontal_angle_rad)

    if outer_radius_mm <= inner_radius_mm or half_horizontal_angle_rad <= 0.0:
        return QPainterPath()

    center_x_px = float(display_width_px) / 2.0
    center_y_px = float(display_height_px) / 2.0
    mm_px = max(float(millimeters_per_pixel), 1e-12)

    edge_angles_rad = np.linspace(
        float(center_direction_rad) - half_horizontal_angle_rad,
        float(center_direction_rad) + half_horizontal_angle_rad,
        int(number_of_edge_points),
    )

    path = QPainterPath(
        QPointF(
            center_x_px + outer_radius_mm * np.cos(edge_angles_rad[0]) / mm_px,
            center_y_px + outer_radius_mm * np.sin(edge_angles_rad[0]) / mm_px,
        )
    )

    for edge_angle_rad in edge_angles_rad[1:]:
        path.lineTo(
            QPointF(
                center_x_px + outer_radius_mm * np.cos(edge_angle_rad) / mm_px,
                center_y_px + outer_radius_mm * np.sin(edge_angle_rad) / mm_px,
            )
        )

    for edge_angle_rad in edge_angles_rad[::-1]:
        path.lineTo(
            QPointF(
                center_x_px + inner_radius_mm * np.cos(edge_angle_rad) / mm_px,
                center_y_px + inner_radius_mm * np.sin(edge_angle_rad) / mm_px,
            )
        )

    path.closeSubpath()
    return path


class AngularSquareRenderer:
    """Map angular rectangles without stimulus timing or triggers."""

    def __init__(self, start_angle, end_angle=E10_LOOM_END_DEG,
                 animal_height=E10_ANIMAL_HEIGHT_MM,
                 center_elevation_deg=E10_CENTER_ELEVATION_DEG,
                 arena_height=ARENA_HEIGHT_MM, fish_theta=E10_FISH_THETA_RAD,
                 start_elevation_angle=None, end_elevation_angle=None,
                 refraction_correction=False, floor_only=False):
        self.start_angle = float(start_angle)
        self.end_angle = float(end_angle)
        self.animal_height = float(animal_height)
        self.center_elevation_deg = float(center_elevation_deg)
        self.arena_height = float(arena_height)
        self.fish_theta = float(fish_theta)
        self.start_elevation_angle = float(
            self.start_angle if start_elevation_angle is None else start_elevation_angle
        )
        self.end_elevation_angle = float(
            self.end_angle if end_elevation_angle is None else end_elevation_angle
        )
        self.refraction_correction = bool(refraction_correction)
        self.floor_only = bool(floor_only)
        if not 0.0 <= self.start_angle < self.end_angle < 180.0:
            raise ValueError("Require 0 <= start_angle < end_angle < 180")
        if not 0.0 <= self.start_elevation_angle < self.end_elevation_angle < 180.0:
            raise ValueError("Require increasing elevation sizes below 180 degrees")
        self.projection_calibration = projection_calibration_metadata(
            self.end_angle, self.refraction_correction,
            square=(
                self.start_angle == self.start_elevation_angle
                and self.end_angle == self.end_elevation_angle
            ),
        )
        self._floor_entry = (
            _boundary_angle(
                lambda e: floor_radius_corrected(e, self.animal_height),
                ARENA_RADIUS_MM, -np.pi / 2.0, 0.0,
            )
            if self.refraction_correction
            else -np.arctan2(self.animal_height, ARENA_RADIUS_MM)
        )

    def elevation_size(self, size_deg):
        """Elevation size at the same progress as the azimuth size."""
        if (self.start_angle == self.start_elevation_angle
                and self.end_angle == self.end_elevation_angle):
            return float(size_deg)
        progress = (float(size_deg) - self.start_angle) / (
            self.end_angle - self.start_angle
        )
        return self.start_elevation_angle + progress * (
            self.end_elevation_angle - self.start_elevation_angle
        )

    @property
    def floor_entry_elevation_deg(self):
        return float(np.rad2deg(self._floor_entry))

    @property
    def max_upper_elevation_deg(self):
        if self.refraction_correction:
            return float(np.rad2deg(_boundary_angle(
                lambda e: wall_height_corrected(e, self.animal_height),
                self.arena_height, 0.0, np.pi / 2.0,
            )))
        return np.rad2deg(np.arctan2(
            self.arena_height - self.animal_height, ARENA_RADIUS_MM,
        ))

    def wall_elevation_deg(self, half_angle_deg):
        """Stretch only the upper edge after it enters the wall."""
        stretch = self.projection_calibration["upper_edge_stretch_deg"]
        if stretch == 0.0:
            return half_angle_deg
        anchor = max(
            self.start_elevation_angle / 2.0,
            self.floor_entry_elevation_deg - self.center_elevation_deg,
        )
        if anchor >= self.end_elevation_angle / 2.0:
            return half_angle_deg
        excess = np.maximum(half_angle_deg - anchor, 0.0)
        gain = stretch / (self.end_elevation_angle / 2.0 - anchor)
        return half_angle_deg + excess * gain

    def geometry(self, size_deg, elevation_size_deg=None):
        """Map independent full azimuth/elevation sizes to projector coordinates."""
        elevation_size_deg = (
            self.elevation_size(size_deg)
            if elevation_size_deg is None else float(elevation_size_deg)
        )
        half_elevation_deg = elevation_size_deg / 2.0
        beta_az = np.deg2rad(float(size_deg) / 2.0)
        beta_el = np.deg2rad(half_elevation_deg)
        h_eye = self.animal_height
        arena_height = self.arena_height
        if not (0.0 < beta_az < np.pi / 2.0 and 0.0 < beta_el < np.pi / 2.0):
            raise ValueError("Angular half sizes must lie between 0 and pi/2")
        if not 0.0 < h_eye < arena_height:
            raise ValueError("animal_height_mm must lie inside the wall height")

        wall_half_deg = self.wall_elevation_deg(half_elevation_deg)
        center = np.deg2rad(self.center_elevation_deg)
        lower = center - beta_el
        upper = center + beta_el
        wall_upper = center + np.deg2rad(wall_half_deg)
        if not -np.pi / 2.0 < lower <= upper < np.pi / 2.0:
            raise ValueError("Stimulus elevations must lie between -90 and 90 degrees")
        if self.refraction_correction:
            requested_wall_lower_height_mm = wall_height_corrected(lower, h_eye)
            requested_wall_upper_height_mm = wall_height_corrected(wall_upper, h_eye)
        else:
            requested_wall_lower_height_mm = h_eye + ARENA_RADIUS_MM * np.tan(lower)
            requested_wall_upper_height_mm = h_eye + ARENA_RADIUS_MM * np.tan(wall_upper)

        wall_lower_height_mm = float(np.clip(requested_wall_lower_height_mm, 0.0, arena_height))
        wall_upper_height_mm = float(np.clip(requested_wall_upper_height_mm, 0.0, arena_height))

        # Treat floor and wall independently and clip to their calibrated
        # film bounds. Do not invent rays through the rounded floor/wall seam.
        if self.refraction_correction:
            floor_inner_radius_mm = min(
                floor_radius_corrected(lower, h_eye), ARENA_RADIUS_MM,
            )
            floor_outer_radius_mm = min(
                floor_radius_corrected(upper, h_eye), ARENA_RADIUS_MM,
            )
        else:
            floor_inner_radius_mm = (
                h_eye / np.tan(-lower) if lower < self._floor_entry else ARENA_RADIUS_MM
            )
            floor_outer_radius_mm = (
                h_eye / np.tan(-upper) if upper < self._floor_entry else ARENA_RADIUS_MM
            )
        floor_is_visible = floor_outer_radius_mm > floor_inner_radius_mm

        return {
            "half_angle_rad": float(beta_az),
            "azimuth_size_deg": float(size_deg),
            "elevation_size_deg": float(elevation_size_deg),
            "wall_angle_deg": wall_half_deg + half_elevation_deg,
            "requested_wall_lower_height_mm": float(requested_wall_lower_height_mm),
            "requested_wall_upper_height_mm": float(requested_wall_upper_height_mm),
            "wall_lower_height_mm": wall_lower_height_mm,
            "wall_upper_height_mm": wall_upper_height_mm,
            "floor_inner_radius_mm": float(floor_inner_radius_mm),
            "floor_projector_inner_radius_mm": floor_radius_to_projector_radius(floor_inner_radius_mm),
            "floor_projector_outer_radius_mm": floor_radius_to_projector_radius(floor_outer_radius_mm),
            "wall_projector_inner_radius_mm": wall_height_to_projector_radius(wall_upper_height_mm),
            "wall_projector_outer_radius_mm": wall_height_to_projector_radius(wall_lower_height_mm),
            "floor_is_visible": float(floor_is_visible),
            "wall_top_is_clipped": float(requested_wall_upper_height_mm > arena_height),
        }

    def projector_centers(self, angles_deg):
        return [
            arena_azimuth_to_projector_angle(
                self.fish_theta + np.deg2rad(float(angle))
            )
            for angle in angles_deg
        ]

    @staticmethod
    def regions(geometry, *, floor_only=False):
        """Return the same nonempty radial sectors for drawing and area."""
        surfaces = ("floor",) if floor_only else ("wall", "floor")
        for surface in surfaces:
            inner = geometry[surface + "_projector_inner_radius_mm"]
            outer = geometry[surface + "_projector_outer_radius_mm"]
            if outer > inner:
                yield inner, outer

    def paint_background(self, p, w, h, mm_px, color=BG):
        paint_background(
            p, w, h, mm_px, self.arena_height, color, floor_only=self.floor_only,
        )

    def paint_square(self, p, w, h, mm_px, centers, geometry, color=BLACK):
        """Draw square sectors over the existing background."""
        p.setPen(Qt.NoPen)
        p.setRenderHint(QPainter.Antialiasing, False)
        p.setBrush(QBrush(QColor(*color)))
        regions = tuple(self.regions(geometry, floor_only=self.floor_only))
        for center in centers:
            for inner, outer in regions:
                p.drawPath(create_ring_sector_path(
                    w, h, mm_px, center, geometry["half_angle_rad"], inner, outer,
                ))

    def projected_area(self, geometry):
        """Projected area of one square in calibrated projector mm squared."""
        return geometry["half_angle_rad"] * sum(
            outer ** 2 - inner ** 2
            for inner, outer in self.regions(geometry, floor_only=self.floor_only)
        )


class LoomAlignmentPattern:
    """Static maximum looms rendered by the same code as the experiment."""

    angles_deg = (-E10_REAR_AZIMUTH_DEG, -E10_FRONT_AZIMUTH_DEG,
                  E10_FRONT_AZIMUTH_DEG, E10_REAR_AZIMUTH_DEG)

    def __init__(self, start_angle=0.0, **renderer_kwargs):
        # The maximum footprint is independent of the expansion start size.
        self._renderer = AngularSquareRenderer(
            start_angle=start_angle, **renderer_kwargs
        )
        self._geometry = self._renderer.geometry(self._renderer.end_angle)
        self._centers = self._renderer.projector_centers(self.angles_deg)

    def paint(self, p, w, h, mm_px):
        self._renderer.paint_background(p, w, h, mm_px)
        self._renderer.paint_square(p, w, h, mm_px, self._centers, self._geometry)
