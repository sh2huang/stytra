"""Background shown while no stimulus protocol is running."""

from PyQt5.QtCore import QRectF, Qt

from stytra.calibration.loom import paint_background


def paint_idle_background(p, w, h, mm_px, color):
    """Illuminate the calibrated arena surfaces at the selected idle level."""
    if mm_px is None or mm_px <= 0:
        p.fillRect(QRectF(0.0, 0.0, float(w), float(h)), Qt.black)
        return
    paint_background(p, w, h, mm_px, color=color)
