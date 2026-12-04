from PyQt5.QtCore import Qt, QRectF, QTimer, pyqtSignal
from PyQt5.QtWidgets import (
    QLabel,
    QWidget,
    QHBoxLayout,
    QPushButton,
    QSpinBox,
    QDoubleSpinBox,
)

import numpy as np
import pyqtgraph as pg

from stytra.calibration import CircleCalibrator, CalibrationException
from stytra.calibration.prey import PreyAlignmentPattern
from PyQt5.QtWidgets import QVBoxLayout, QMessageBox

import cv2
import logging
from queue import Empty


class ProjectorViewer(pg.GraphicsLayoutWidget):
    """Widget that displays the whole projector screen and allows
     configuring the stimulus display window

    Parameters
    ----------

    Returns
    -------

    """

    sig_dim_changed = pyqtSignal(tuple)
    sig_roi_changed = pyqtSignal(tuple, tuple)

    def __init__(self, *args, display_size=(1280, 800), display, **kwargs):
        super().__init__(*args, **kwargs)

        self.display = display
        self.display_size = display_size

        self.view_box = pg.ViewBox(invertY=True, lockAspect=1, enableMouse=False)
        self.addItem(self.view_box)

        self.roi_box = pg.ROI(
            maxBounds=QRectF(0, 0, display_size[0], display_size[1]),
            size=display.size,
            pos=display.pos,
        )

        self.roi_box.addScaleHandle([0, 0], [1, 1])
        self.roi_box.addScaleHandle([1, 1], [0, 0])
        self.roi_box.sigRegionChanged.connect(self.set_param_val)
        self.display.sig_param_changed.connect(self.set_roi)
        self.view_box.addItem(self.roi_box)
        self.view_box.setRange(
            QRectF(0, 0, display_size[0], display_size[1]),
            update=True,
            disableAutoRange=True,
        )
        self.view_box.addItem(
            pg.ROI(
                pos=(1, 1),
                size=(display_size[0] - 1, display_size[1] - 1),
                movable=False,
                pen=(80, 80, 80),
            )
        )

        self.calibration_points = pg.ScatterPlotItem(pen=(255, 0, 0), brush=None)
        self.calibration_frame = pg.PlotCurveItem(
            brush=(120, 10, 10), pen=(200, 10, 10), fill_level=1
        )

        self.camera_image = pg.ImageItem()

        self.view_box.addItem(self.calibration_frame)
        self.view_box.addItem(self.camera_image)
        self.view_box.addItem(self.calibration_points)

        self.setting_param_val = False

        self.set_param_val()

    def set_roi(self):
        """ """
        if not self.setting_param_val:
            self.set_roi_values(self.display.pos, self.display.size)

    def set_roi_values(self, pos, size):
        """Set ROI from numeric controls and sync display parameters."""
        blocked = self.roi_box.blockSignals(True)
        self.roi_box.setPos(pos)
        self.roi_box.setSize(size)
        self.roi_box.blockSignals(blocked)
        self.set_param_val()

    def set_param_val(self):
        """ """
        self.setting_param_val = True
        pos = tuple([int(p) for p in self.roi_box.pos()])
        size = tuple([int(p) for p in self.roi_box.size()])
        self.display.size = size
        self.sig_dim_changed.emit(size)

        self.display.pos = pos
        self.sig_roi_changed.emit(pos, size)
        self.setting_param_val = False

    def display_calibration_pattern(
        self, calibrator, camera_resolution=(480, 640), image=None
    ):
        """

        Parameters
        ----------
        calibrator :

        camera_resolution :
             (Default value = (480)
        640) :

        image :
             (Default value = None)

        Returns
        -------

        """
        cw = camera_resolution[0]
        ch = camera_resolution[1]
        points_cam = np.array([[0, 0], [0, cw], [ch, cw], [ch, 0], [0, 0]])
        x0, y0 = self.roi_box.pos()

        try:
            points_calib = np.pad(
                calibrator.points, ((0, 0), (0, 1)), mode="constant", constant_values=1
            )
            self.calibration_points.setData(
                x=points_calib[:, 0] + x0, y=points_calib[:, 1] + y0
            )
        except ValueError:
            pass

        try:
            if calibrator.cam_to_proj is not None:
                points_cam = np.pad(
                    points_cam, ((0, 0), (0, 1)), mode="constant", constant_values=1
                )
                points_proj = points_cam @ np.array(calibrator.cam_to_proj).T

                self.calibration_frame.setData(
                    x=points_proj[:, 0] + x0, y=points_proj[:, 1] + y0
                )

            if image is not None and calibrator.cam_to_proj is not None:
                tr_im = cv2.warpAffine(
                    image,
                    np.array(calibrator.cam_to_proj).astype(np.float64),
                    dsize=tuple([int(p) for p in self.roi_box.size()]),
                )
                self.camera_image.setImage(tr_im)
                self.camera_image.setRect(
                    QRectF(
                        self.roi_box.pos().x(),
                        self.roi_box.pos().y(),
                        self.roi_box.size().x(),
                        self.roi_box.size().y(),
                    )
                )

        except ValueError:
            pass

    def display_stimulus(self, calibrator, camera_resolution=(480, 640), image=None):
        cw = camera_resolution[0]
        ch = camera_resolution[1]
        points_cam = np.array([[0, 0], [0, cw], [ch, cw], [ch, 0], [0, 0]])
        x0, y0 = self.roi_box.pos()

        try:
            points_calib = np.pad(
                calibrator.points, ((0, 0), (0, 1)), mode="constant", constant_values=1
            )
            self.calibration_points.setData(
                x=points_calib[:, 0] + x0, y=points_calib[:, 1] + y0
            )
        except ValueError:
            pass

        try:
            if calibrator.cam_to_proj is not None:
                points_cam = np.pad(
                    points_cam, ((0, 0), (0, 1)), mode="constant", constant_values=1
                )
                points_proj = points_cam @ np.array(calibrator.cam_to_proj).T

                self.calibration_frame.setData(
                    x=points_proj[:, 0] + x0, y=points_proj[:, 1] + y0
                )

            if image is not None and calibrator.cam_to_proj is not None:
                tr_im = cv2.warpAffine(
                    image,
                    np.array(calibrator.cam_to_proj).astype(np.float64),
                    dsize=tuple([int(p) for p in self.roi_box.size()]),
                )
                self.camera_image.setImage(tr_im)
                self.camera_image.setRect(
                    QRectF(
                        self.roi_box.pos().x(),
                        self.roi_box.pos().y(),
                        self.roi_box.size().x(),
                        self.roi_box.size().y(),
                    )
                )

        except ValueError:
            pass


class ProjectorAndCalibrationWidget(QWidget):
    """ """

    sig_calibrating = pyqtSignal()

    def __init__(self, experiment, **kwargs):
        """Instantiate the widget that controls the display on the projector

        :param experiment: Experiment class with calibrator and display window
        """
        super().__init__(**kwargs)
        self.experiment = experiment
        self.calibrator = experiment.calibrator
        self.container_layout = QVBoxLayout()
        self.container_layout.setContentsMargins(0, 0, 0, 0)

        self.widget_proj_viewer = ProjectorViewer(display=experiment.window_display)
        self.container_layout.addWidget(self.widget_proj_viewer)


        self.updating_roi_controls = False
        self.layout_roi_controls = QHBoxLayout()

        display_width, display_height = self.widget_proj_viewer.display_size
        self.roi_x_offset_spin = self.make_roi_spin(0, display_width - 1)
        self.roi_y_offset_spin = self.make_roi_spin(0, display_height - 1)
        self.roi_x_size_spin = self.make_roi_spin(1, display_width)
        self.roi_y_size_spin = self.make_roi_spin(1, display_height)
        self.roi_controls = (
            self.roi_x_offset_spin,
            self.roi_y_offset_spin,
            self.roi_x_size_spin,
            self.roi_y_size_spin,
        )

        self.add_roi_control("X offset", self.roi_x_offset_spin)
        self.add_roi_control("Y offset", self.roi_y_offset_spin)
        self.add_roi_control("X size", self.roi_x_size_spin)
        self.add_roi_control("Y size", self.roi_y_size_spin)
        self.layout_roi_controls.addStretch()
        self.layout_roi_controls.setContentsMargins(12, 0, 12, 6)
        self.container_layout.addLayout(self.layout_roi_controls)

        for spin in self.roi_controls:
            spin.valueChanged.connect(self.set_roi_from_controls)

        self.widget_proj_viewer.sig_roi_changed.connect(self.update_roi_controls)
        self.update_roi_controls(
            experiment.window_display.pos, experiment.window_display.size
        )

        self.fov_buttons = {}
        self.fov_controls = QWidget()
        fov_layout = QVBoxLayout(self.fov_controls)
        fov_layout.setContentsMargins(12, 0, 12, 0)
        actions = QHBoxLayout()
        measures = QHBoxLayout()
        fov_layout.addLayout(actions)
        fov_layout.addLayout(measures)
        self.container_layout.addWidget(self.fov_controls)
        self.measurements = []
        for label, minimum in (("Top", 0), ("Bottom", 0), ("Height", 0), ("Top shift", -9999)):
            spin = QDoubleSpinBox()
            spin.setRange(minimum, 9999)
            spin.setSuffix(" mm")
            measures.addWidget(QLabel(label))
            measures.addWidget(spin)
            self.measurements.append(spin)
        self.measurements[-1].setToolTip(
            "Top midpoint relative to bottom midpoint; right is positive."
        )
        measures.addStretch()
        for mode, label in (("original", "Show Original FOV"), ("corrected", "Show Corrected FOV")):
            button = QPushButton(label)
            button.setCheckable(True)
            self.fov_buttons[mode] = button
            button.toggled.connect(lambda checked, m=mode: self.toggle_fov(m, checked))
            actions.addWidget(button)
            if mode == "original":
                self.calibrate_fov_button = QPushButton("Calibrate")
                self.calibrate_fov_button.clicked.connect(self.apply_fov)
                actions.addWidget(self.calibrate_fov_button)
        self.fov_status = QLabel()
        fov_layout.addWidget(self.fov_status)
        actions.addStretch()
        saved = experiment.display_config.get("fov_calibration")
        if saved:
            for spin, value in zip(self.measurements, saved["measurements"]):
                spin.setValue(value)
        self.refresh_fov_status()
        self.widget_proj_viewer.sig_roi_changed.connect(self.update_projection)
        self.button_show_looms = QPushButton("Show loom positions", self)
        self.button_show_looms.setCheckable(True)
        self.loom_alignment_available = experiment.arguments.get("tracking", {}).get("embedded", True)
        self.button_show_looms.setVisible(self.loom_alignment_available)
        self.button_show_looms.setToolTip(
            "Show the maximum loom positions for embedded setup alignment."
        )
        self.button_show_looms.toggled.connect(self.toggle_loom_alignment)
        self.button_show_prey = QPushButton("Show Prey", self)
        self.button_show_prey.setCheckable(True)
        self.button_show_prey.setVisible(self.loom_alignment_available)
        self.button_show_prey.toggled.connect(self.toggle_prey_alignment)
        self.prey_preview_timer = QTimer(self)
        self.prey_preview_timer.timeout.connect(self.refresh_prey_alignment)
        runner = self.experiment.protocol_runner
        runner.sig_protocol_started.connect(lambda: self.enable_setup(False))
        runner.sig_protocol_finished.connect(lambda: self.enable_setup(True))
        runner.sig_protocol_interrupted.connect(lambda: self.enable_setup(True))

        self.spin_idle_background = QSpinBox()
        self.spin_idle_background.setRange(0, 255)
        self.spin_idle_background.setPrefix("Idle BG: ")
        self.spin_idle_background.setToolTip(
            "Set idle background brightness; zero is black."
        )
        self.spin_idle_background.setValue(
            self.experiment.display_config.get("idle_background_level", 255)
        )
        self.spin_idle_background.setKeyboardTracking(False)
        self.spin_idle_background.valueChanged.connect(self.set_idle_background_level)

        if isinstance(experiment.calibrator, CircleCalibrator):
            self.layout_calibrate = QHBoxLayout()
            self.button_show_calib = QPushButton("Show camera markers")
            self.button_show_calib.clicked.connect(self.toggle_calibration)
            self.layout_calibrate.addWidget(self.button_show_calib)
            self.button_calibrate = QPushButton("Calibrate camera")
            self.button_calibrate.clicked.connect(self.calibrate)
            self.layout_calibrate.addWidget(self.button_calibrate)
            self.layout_calibrate.addStretch()
            self.layout_calibrate.setContentsMargins(12, 0, 12, 12)
            self.container_layout.addLayout(self.layout_calibrate)

        actions.addWidget(self.button_show_looms)
        actions.addWidget(self.button_show_prey)
        actions.addWidget(self.spin_idle_background)
        self.setLayout(self.container_layout)

    def make_roi_spin(self, minimum, maximum):
        spin = QSpinBox()
        spin.setRange(minimum, maximum)
        spin.setSingleStep(1)
        spin.setKeyboardTracking(False)
        spin.setSuffix(" px")
        spin.setMaximumWidth(90)
        return spin

    def add_roi_control(self, label, spin):
        self.layout_roi_controls.addWidget(QLabel(label))
        self.layout_roi_controls.addWidget(spin)

    def update_roi_controls(self, pos, size):
        self.updating_roi_controls = True
        values = tuple([int(p) for p in pos]) + tuple([int(p) for p in size])
        for spin, value in zip(self.roi_controls, values):
            spin.setValue(value)
        self.updating_roi_controls = False

    def set_roi_from_controls(self, _=None):
        if self.updating_roi_controls:
            return

        display_width, display_height = self.widget_proj_viewer.display_size
        x_offset = self.roi_x_offset_spin.value()
        y_offset = self.roi_y_offset_spin.value()
        x_size = min(self.roi_x_size_spin.value(), display_width - x_offset)
        y_size = min(self.roi_y_size_spin.value(), display_height - y_offset)

        self.widget_proj_viewer.set_roi_values(
            (x_offset, y_offset), (x_size, y_size)
        )

    def update_projection(self, pos, size):
        try:
            self.experiment.update_fov()
        except ValueError as exc:
            calibration = self.experiment.display_config["fov_calibration"]
            self.widget_proj_viewer.set_roi_values(calibration["pos"], calibration["size"])
            self.fov_status.setText(str(exc))
            return
        self.refresh_fov_status()
        self.experiment.window_display.widget_display.update()

    def refresh_fov_status(self):
        fov = self.calibrator.fov
        self.fov_buttons["corrected"].setEnabled(fov is not None)
        self.fov_status.setVisible(fov is not None)
        if fov:
            w, h = fov.size
            self.fov_status.setText(
                "{:.2f} × {:.2f} mm  ({:.5f} mm/px)".format(
                    w * fov.mm_px, h * fov.mm_px, fov.mm_px
                )
            )

    def apply_fov(self):
        self.fov_status.show()
        values = [spin.value() for spin in self.measurements]
        if min(values[:3]) <= 0:
            self.fov_status.setText("Enter positive top width, bottom width and height.")
            return
        display = self.experiment.window_display
        calibration = dict(measurements=values, pos=list(display.pos), size=list(display.size))
        try:
            self.experiment.update_fov(calibration)
        except ValueError as exc:
            self.fov_status.setText(str(exc))
            return
        self.refresh_fov_status()
        display.widget_display.update()
        if not self.experiment.save_display_setup():
            self.fov_status.setText("Calibration active. Could not save device settings.")

    def clear_fov(self):
        for button in self.fov_buttons.values():
            button.setChecked(False)

    def _get_calibration_frame(self):
        try:
            # arrayqueues exposes non-blocking reads through ``block=False``.
            _, frame = self.experiment.frame_dispatcher.gui_queue.get(block=False)
            return frame
        except Empty:
            return getattr(self.experiment.window_main.camera_display, "current_image", None)

    def toggle_calibration(self):
        """ """
        self.button_show_looms.setChecked(False)
        self.button_show_prey.setChecked(False)
        self.clear_fov()
        if isinstance(self.calibrator, CircleCalibrator):
            frame = self._get_calibration_frame()
            if frame is None:
                logging.warning("Cannot calibrate before a camera frame is available")
                return
            self.widget_proj_viewer.display_calibration_pattern(
                self.calibrator, frame.shape, frame
            )
        self.set_calibration_enabled(not self.calibrator.enabled)

    def set_calibration_enabled(self, enabled):
        self.calibrator.enabled = bool(enabled)
        if enabled:
            self.button_show_calib.setText("Hide camera markers")
        else:
            self.button_show_calib.setText("Show camera markers")
        self.sig_calibrating.emit()
        self.experiment.window_display.widget_display.update()

    def toggle_fov(self, mode, enabled):
        if enabled:
            self.button_show_looms.setChecked(False)
            self.button_show_prey.setChecked(False)
            if self.calibrator.enabled:
                self.set_calibration_enabled(False)
            for other, button in self.fov_buttons.items():
                if other != mode:
                    button.setChecked(False)
        self.experiment.window_display.widget_display.set_fov_calibration(mode if enabled else None)
        preview = getattr(self.experiment.window_main, "stimulus_display", None)
        if preview is not None:
            preview.widget_display.set_fov_calibration(mode if enabled else None)

    def enable_setup(self, enabled):
        self.button_show_looms.setChecked(False)
        self.button_show_prey.setChecked(False)
        self.clear_fov()
        if self.calibrator.enabled:
            self.set_calibration_enabled(False)
        self.button_show_looms.setEnabled(enabled and self.loom_alignment_available)
        self.button_show_prey.setEnabled(enabled and self.loom_alignment_available)
        for widget in (self.calibrate_fov_button,
                       self.fov_buttons["original"], *self.measurements,
                       self.widget_proj_viewer, *self.roi_controls):
            widget.setEnabled(enabled)
        self.fov_buttons["corrected"].setEnabled(enabled and self.calibrator.fov is not None)
        if isinstance(self.calibrator, CircleCalibrator):
            self.button_show_calib.setEnabled(enabled)
            self.button_calibrate.setEnabled(enabled)

    def toggle_loom_alignment(self, enabled):
        """Display static loom silhouettes without starting stimuli or triggers."""
        if enabled:
            runner = self.experiment.protocol_runner
            if runner.running or not self.loom_alignment_available:
                self.button_show_looms.setChecked(False)
                return
            self.button_show_prey.setChecked(False)
            self.clear_fov()
            if self.calibrator.enabled:
                self.set_calibration_enabled(False)

        self.button_show_looms.setText(
            "Hide loom positions" if enabled else "Show loom positions"
        )
        for display in self.alignment_displays():
            display.set_loom_alignment(enabled)

    def alignment_displays(self):
        yield self.experiment.window_display.widget_display
        main_window = getattr(self.experiment, "window_main", None)
        preview = getattr(main_window, "stimulus_display", None)
        if preview is not None:
            yield preview.widget_display

    def toggle_prey_alignment(self, enabled):
        if enabled:
            if self.experiment.protocol_runner.running or not self.loom_alignment_available:
                self.button_show_prey.setChecked(False)
                return
            self.button_show_looms.setChecked(False)
            self.clear_fov()
            if self.calibrator.enabled:
                self.set_calibration_enabled(False)

        pattern = PreyAlignmentPattern() if enabled else None
        self.button_show_prey.setText("Hide Prey" if enabled else "Show Prey")
        for display in self.alignment_displays():
            display.set_alignment_pattern(pattern)
        if enabled:
            self.prey_preview_timer.start(16)
        else:
            self.prey_preview_timer.stop()

    def refresh_prey_alignment(self):
        for display in self.alignment_displays():
            display.update()

    def set_idle_background_level(self, level):
        """Set idle projector brightness and persist the choice."""
        self.experiment.display_config["idle_background_level"] = level
        self.experiment.window_display.widget_display.set_idle_background(level)

        # Keep the optional stimulus preview consistent with the projector.
        main_window = getattr(self.experiment, "window_main", None)
        stimulus_display = getattr(main_window, "stimulus_display", None)
        if stimulus_display is not None:
            stimulus_display.widget_display.set_idle_background(level)

        self.experiment.save_display_setup()

    def calibrate(self):
        """ """
        frame = self._get_calibration_frame()
        if frame is None:
            logging.warning("Cannot calibrate before a camera frame is available")
            return

        try:
            self.calibrator.find_transform_matrix(frame)
            self.calibrator.camera_fov = self.experiment.camera_fov_key()
        except CalibrationException as calibration_exception:
            exception_message = str(calibration_exception)

            # Log the exception
            logging.exception(exception_message)

            # Display an error window to inform the user
            error_box = QMessageBox()
            error_box.setIcon(QMessageBox.Critical)
            error_box.setText(exception_message)
            error_box.setWindowTitle("CalibrationException")

            # Block until user interacts
            error_box.exec_()

            return

        self.widget_proj_viewer.display_calibration_pattern(
            self.calibrator, frame.shape, frame
        )
