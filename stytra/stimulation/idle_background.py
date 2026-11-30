"""Setup-specific background shown while no stimulus protocol is running."""

from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QColor

from stytra.calibration.loom import paint_background as paint_2p_background


def paint_idle_background(p, w, h, mm_px, color, arena_profile="full_field"):
    """Use the selected arena profile; FS currently uses a full-field background."""
    if arena_profile == "2p":
        if mm_px is None or mm_px <= 0:
            p.fillRect(QRectF(0.0, 0.0, float(w), float(h)), Qt.black)
        else:
            paint_2p_background(p, w, h, mm_px, color=color)
    else:
        p.fillRect(QRectF(0.0, 0.0, float(w), float(h)), QColor(*color))
