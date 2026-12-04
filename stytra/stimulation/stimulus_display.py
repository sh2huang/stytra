from datetime import datetime

import numpy as np
import qimage2ndarray
from PyQt5.QtCore import QPointF, QRectF, Qt, QSize
from PyQt5.QtGui import QPainter, QBrush, QColor, QPen, QImage
from PyQt5.QtWidgets import (
    QOpenGLWidget,
    QWidget,
    QDockWidget,
    QPushButton,
    QVBoxLayout,
    QSizePolicy,
)

from lightparam.param_qt import ParametrizedWidget, Param
from stytra.calibration.loom import LoomAlignmentPattern
from stytra.stimulation.idle_background import paint_idle_background


class StimulusDisplayWindow(ParametrizedWidget):
    """Display window for a visual simulation protocol,
    with a display area that can be controlled and changed from a
    ProtocolControlWindow.

    The display area (either a QWidget or a QOpenGLWidget, see below)
    is where the paint() method of  the current Stimulus will draw
    the current image. The paint() method is called in the paintEvent() of
    the QWidget.

    Stimuli sequence and its timing is handled via a linked ProtocolRunner
    object.

    Information about real dimensions of the display comes from a
    calibrator object.

    If required, a movie of the displayed stimulus can be acquired and saved.

    Parameters
    ----------

    Returns
    -------

    """

    def __init__(
        self,
        protocol_runner,
        calibrator,
        record_stim_framerate=None,
        gl=False,
        arena_profile="full_field",
        idle_background_level=255,
        **kwargs
    ):
        """
        :param protocol_runner: ProtocolRunner object that handles the stim
        sequence.
        :param calibrator: Calibrator object
        :param record_stim_framerate: either None or the framerate at which
         the stimulus is to be recorded
        """
        super().__init__(
            name="stimulus/display_params", tree=protocol_runner.experiment.dc, **kwargs
        )
        self.setWindowTitle("Stytra stimulus display")

        # QOpenGLWidget is faster in painting complicated stimuli (but slower
        # with easy ones!) but does not allow stimulus recording. Therefore,
        # parent class for the StimDisplay window is created at runtime:

        if record_stim_framerate is not None or not gl:
            QWidgetClass = QWidget
        else:
            QWidgetClass = QOpenGLWidget

        StimDisplay = type("StimDisplay", (StimDisplayWidget, QWidgetClass), {})
        self.widget_display = StimDisplay(
            self,
            calibrator=calibrator,
            protocol_runner=protocol_runner,
            record_stim_framerate=record_stim_framerate,
            arena_profile=arena_profile,
        )
        self.widget_display.setMaximumSize(2000, 2000)
        self.widget_display.set_idle_background(idle_background_level)

        self.pos = Param((0, 0))
        self.size = Param((400, 400))

        self.setStyleSheet("background-color:black;")
        self.sig_param_changed.connect(self.set_dims)
        self.set_dims()

    def set_dims(self):
        """Set monitor dimensions when changed from the control GUI."""
        self.widget_display.setGeometry(*(tuple(self.pos) + tuple(self.size)))


class StimulusDisplayOnMainWindow(QWidget):
    """Widget for stimulus display on the main GUI window."""

    def __init__(self, experiment, **kwargs):

        super().__init__(**kwargs)
        self.experiment = experiment
        self.container_layout = QVBoxLayout()
        self.container_layout.setContentsMargins(0, 0, 0, 0)

        StimDisplay = type("StimDisplay", (StimDisplayWidgetConditional, QWidget), {})
        self.widget_display = StimDisplay(
            self,
            calibrator=self.experiment.calibrator,
            protocol_runner=self.experiment.protocol_runner,
            record_stim_framerate=None,
            arena_profile=self.experiment.display_config.get("arena_profile", "full_field"),
        )
        self.widget_display.idle_background_color = (
            self.experiment.window_display.widget_display.idle_background_color
        )

        self.layout_inner = QVBoxLayout()
        self.layout_inner.addWidget(self.widget_display)
        self.button_show_display = QPushButton(
            "Show stimulus (showing stimulus may impair performance)"
        )
        self.widget_display.display_state = False
        self.button_show_display.clicked.connect(self.change_button)
        self.layout_inner.addWidget(self.button_show_display)

        self.layout_inner.setContentsMargins(12, 0, 12, 12)
        self.container_layout.addLayout(self.layout_inner)
        self.setLayout(self.container_layout)
        self.container_layout.setAlignment(Qt.AlignHCenter | Qt.AlignVCenter)

        self.widget_display.sizeHint = lambda: QSize(100, 100)
        sizePolicy = QSizePolicy(
            QSizePolicy.MinimumExpanding, QSizePolicy.MinimumExpanding
        )
        self.widget_display.setSizePolicy(sizePolicy)

        self.widget_display.setMaximumSize(500, 500)

    def change_button(self):
        """ """
        if self.widget_display.display_state:
            self.button_show_display.setText("Show stimulus (may impair performance!)")
            self.button_show_display.setStyleSheet("background-color: None")
            self.widget_display.display_state = False
        else:
            self.button_show_display.setText("Pause (pause not to impair performance!)")
            self.button_show_display.setStyleSheet("background-color: rgb(170, 30, 0)")
            self.widget_display.display_state = True


class StimDisplayWidget:
    """Widget for the actual display area contained inside the
    StimulusDisplayWindow.

    Parameters
    ----------

    Returns
    -------

    """

    def __init__(self, *args, protocol_runner, calibrator, record_stim_framerate,
                 arena_profile="full_field"):
        """
        Check ProtocolControlWindow __init__ documentation for description
        of arguments.
        """
        super().__init__(*args)

        self.calibrator = calibrator
        self.arena_profile = arena_profile
        self.protocol_runner = protocol_runner
        self.record_stim_framerate = record_stim_framerate

        self.img = None
        self.calibrating = False
        self.fov_mode = None
        self.frame_buffer = QImage()
        self.alignment_pattern = None
        self.idle_background_color = (0, 0, 0)
        self.dims = None

        # storing of displayed frames
        self.k = 0
        if record_stim_framerate is None:
            self.stored_frames = None
        else:
            self.stored_frames = []

        # Connect protocol_runner timer to stimulus updating function:
        self.protocol_runner.sig_timestep.connect(self.display_stimulus)
        # Ensure the projector is repainted immediately after a normal finish
        # or a manual stop, so it returns to the selected idle background.
        self.protocol_runner.sig_protocol_finished.connect(self.update)
        self.protocol_runner.sig_protocol_interrupted.connect(self.update)

        self.k = 0
        self.starting_time = None
        self.last_time = self.starting_time

        self.movie = []
        self.movie_timestamps = []

    def paintEvent(self, QPaintEvent):
        p = QPainter(self)
        w, h = self.width(), self.height()
        fov = self.calibrator.fov if self.calibrator is not None else None
        if self.fov_mode == "original":
            self.paint_fov_calibration_pattern(p, h, w)
        elif fov is None:
            self.paint_scene(p, w, h)
        else:
            # Project the completed frame: individual stimuli may reset their painter.
            cw, ch = fov.size
            if self.frame_buffer.size() != QSize(cw, ch):
                self.frame_buffer = QImage(cw, ch, QImage.Format_RGB32)
            self.frame_buffer.fill(Qt.black)
            scene = QPainter(self.frame_buffer)
            self.paint_scene(scene, cw, ch)
            scene.end()
            p.fillRect(self.rect(), Qt.black)
            scale = min(w / cw, h / ch)
            p.translate((w - cw * scale) / 2, (h - ch * scale) / 2)
            p.scale(scale, scale)
            p.setWorldTransform(fov.transform, True)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(QPointF(0, 0), self.frame_buffer)
        p.end()

    def paint_scene(self, p, w, h):
        p.setBrush(QBrush(QColor(0, 0, 0)))
        if self.protocol_runner is not None:
            if self.protocol_runner.running:
                try:
                    self.protocol_runner.current_stimulus.paint(p, w, h)
                except AttributeError:
                    pass
            else:
                p.save()
                paint_idle_background(
                    p, w, h,
                    self.calibrator.mm_px if self.calibrator is not None else None,
                    self.idle_background_color,
                    self.arena_profile,
                )
                p.restore()
                p.setRenderHint(QPainter.SmoothPixmapTransform, 1)
                if self.img is not None:
                    p.drawImage(QPointF(0.0, 0.0), self.img)

        if self.calibrator is not None:
            if self.calibrator.enabled:
                self.calibrator.paint_calibration_pattern(p, h, w)

        if self.fov_mode == "corrected":
            self.paint_fov_calibration_pattern(p, h, w)

        self.paint_alignment(p, w, h)

    def set_loom_alignment(self, enabled):
        """Show the static loom alignment pattern while idle."""
        pattern = None
        if enabled:
            protocol = self.protocol_runner.protocol
            if getattr(protocol, "floor_only", False):
                pattern = LoomAlignmentPattern(
                    start_angle=protocol.start_angle,
                    end_angle=protocol.end_angle,
                    start_elevation_angle=protocol.start_elevation_angle,
                    end_elevation_angle=protocol.end_elevation_angle,
                    center_elevation_deg=protocol.center_elevation_deg,
                    animal_height=protocol.animal_height,
                    arena_height=protocol.arena_height,
                    fish_theta=protocol.fish_theta,
                    refraction_correction=protocol.refraction_correction,
                    floor_only=True,
                )
            else:
                pattern = LoomAlignmentPattern()
        self.set_alignment_pattern(pattern)

    def set_alignment_pattern(self, pattern):
        self.alignment_pattern = pattern
        self.update()

    def paint_alignment(self, p, w, h):
        if self.alignment_pattern is not None and not self.protocol_runner.running:
            p.save()
            self.alignment_pattern.paint(p, w, h, self.calibrator.mm_px)
            p.restore()

    def set_fov_calibration(self, mode):
        self.fov_mode = mode
        self.update()

    def set_idle_background(self, level=255):
        """Set the background brightness shown while no protocol is running."""
        self.idle_background_color = (level, level, level)
        self.update()

    def paint_fov_calibration_pattern(self, p, h, w):
        """Draw a field-of-view frame and center marker on the stimulus window."""
        cx = float(w) / 2.0
        cy = float(h) / 2.0
        line_width = 5.0
        inset = line_width / 2.0

        p.save()
        p.setRenderHint(QPainter.Antialiasing, False)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(QColor(0, 0, 0)))
        p.drawRect(QRectF(0.0, 0.0, float(w), float(h)))

        p.setBrush(QBrush(QColor(0, 0, 0, 0)))
        p.setPen(QPen(QColor(255, 255, 255), line_width))
        p.drawRect(QRectF(inset, inset, float(w) - line_width, float(h) - line_width))
        p.drawLine(QPointF(cx, 0.0), QPointF(cx, float(h)))
        p.drawLine(QPointF(0.0, cy), QPointF(float(w), cy))

        p.setPen(QPen(QColor(255, 255, 255), line_width))
        p.drawLine(QPointF(cx - 20.0, cy), QPointF(cx + 20.0, cy))
        p.drawLine(QPointF(cx, cy - 20.0), QPointF(cx, cy + 20.0))

        info_lines = [
            "size: {} x {} px".format(w, h),
            "center: ({:.1f}, {:.1f}) px".format(cx, cy),
        ]
        if self.fov_mode == "corrected":
            mm_px = self.calibrator.mm_px
            info_lines.append("{:.2f} x {:.2f} mm".format(w * mm_px, h * mm_px))
        font_metrics = p.fontMetrics()
        text_width = max(font_metrics.width(line) for line in info_lines)
        line_height = font_metrics.height()
        box_rect = QRectF(8.0, 8.0, float(text_width + 16), float(line_height * len(info_lines) + 12))

        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(QColor(0, 0, 0, 180)))
        p.drawRect(box_rect)

        p.setPen(QPen(QColor(255, 255, 255), 1))
        for i, line in enumerate(info_lines):
            y = 8.0 + 8.0 + float(font_metrics.ascent()) + i * line_height
            p.drawText(QPointF(16.0, y), line)

        p.restore()

    def display_stimulus(self):
        """Function called by the protocol_runner timestep timer that update
        the displayed image and, if required, grab a picture of the current
        widget state for recording the stimulus movie."""
        self.update()
        current_time = datetime.now()

        # Grab frame if recording is enabled.
        if self.starting_time is None:
            self.starting_time = current_time

        if self.record_stim_framerate:
            now = datetime.now()
            # Only one every self.record_stim_every frames will be captured.
            if (
                self.last_time is None
                or (now - self.last_time).total_seconds()
                >= 1 / self.record_stim_framerate
            ):
                #
                # QImage from QPixmap taken with QWidget.grab():
                img = self.grab().toImage()
                arr = qimage2ndarray.rgb_view(img)  # Convert to np array
                self.movie.append(arr.copy())
                self.movie_timestamps.append(
                    (current_time - self.starting_time).total_seconds()
                )

                self.last_time = current_time

    def get_movie(self):
        """Finalize stimulus movie.
        :return: a channel x time x N x M  array with stimulus movie

        Parameters
        ----------

        Returns
        -------

        """
        if self.record_stim_framerate is not None:
            movie_arr = self.movie

            movie_timestamps = np.array(self.movie_timestamps)
            return movie_arr, movie_timestamps

        else:
            return None, None

    def reset(self):
        """Resets the movie recorder

        Returns
        -------

        """
        self.movie = []
        self.movie_timestamps = []
        self.starting_time = None


class StimDisplayWidgetConditional(StimDisplayWidget):
    def __init__(self, *args, protocol_runner, calibrator, record_stim_framerate,
                 arena_profile="full_field"):
        super().__init__(
            *args,
            protocol_runner=protocol_runner,
            calibrator=calibrator,
            record_stim_framerate=record_stim_framerate,
            arena_profile=arena_profile,
        )
        self.button_show_state = True

    def display_stimulus(self):

        if self.display_state:
            self.update()
        current_time = datetime.now()

        # Grab frame if recording is enabled.
        if self.starting_time is None:
            self.starting_time = current_time

        if self.record_stim_framerate:
            now = datetime.now()
            # Only one every self.record_stim_every frames will be captured.
            if (
                self.last_time is None
                or (now - self.last_time).total_seconds()
                >= 1 / self.record_stim_framerate
            ):
                #
                # QImage from QPixmap taken with QWidget.grab():
                img = self.grab().toImage()
                arr = qimage2ndarray.rgb_view(img)  # Convert to np array
                self.movie.append(arr.copy())
                self.movie_timestamps.append(
                    (current_time - self.starting_time).total_seconds()
                )

                self.last_time = current_time

    def paintEvent(self, event):
        if self.display_state:
            super().paintEvent(event)
