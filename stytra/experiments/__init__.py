import datetime
import json
import os
import traceback
import numpy as np
import flammkuchen as fl
import logging
import tempfile
import sys
import types
import imageio
from importlib.metadata import PackageNotFoundError, version as distribution_version
from pathlib import Path

from PyQt5.QtCore import QObject, QTimer, pyqtSignal, QByteArray

from stytra.calibration import CrossCalibrator
from stytra.calibration.fov import CorrectedFOV
from stytra.collectors import DataCollector
from stytra.stimulation import ProtocolRunner
from stytra.metadata import AnimalMetadata, GeneralMetadata
from stytra.stimulation.stimulus_display import StimulusDisplayWindow
from stytra.gui.container_windows import (
    ExperimentWindow,
    VisualExperimentWindow,
    DynamicStimExperimentWindow,
)
try:
    import av
except ImportError:
    pass

from lightparam import Parametrized, Param


def imports():
    for name, val in globals().items():
        if isinstance(val, types.ModuleType) and hasattr(val, "__version__"):
            yield val.__name__ + ":" + str(val.__version__)


class Experiment(QObject):
    """General class that runs an experiment.

    Parameters
    ----------
    app : QApplication()
        Application to run the Experiment QObject.
    protocol : object of :class:`Protocol <stytra.stimulation.Protocol>`
        list of protocols that can be run in this experiment session.
    directory : str
        (optional) Directory where metadata will be saved. If None, nothing
        will be
        saved (default: None).
    metadata_general: :class:`GeneralMetadata <stytra.metadata.GeneralMetadata>` object
        (optional) Class for saving general metadata about the experiment. I
        If not passed, a default GeneralMetadata object will be set.
    metadata_animal: :class:`AnimalMetadata <stytra.metadata.AnimalMetadata>` object
        (optional) Class for saving animal metadata about the experiment.
        If not passed, a default AnimalMetadata object will be set.
    calibrator : :class:`Calibrator <stytra.calibration.Calibrator>` object
        (optional) Calibrator object to calibrate the stimulus display. If
        not set, a CrossCalibrator will be used.
    asset_directory : str
        (optional) Path where asset files such as movies or images to be
        displayed can be found.
    display: dict
        (optional) Dictionary with specifications for the display. Possible
        key values are
        full_screen: bool (False)
        window_size: Tuple(Int, Int)
        framerate: target framerate, if 0, it is the highest possilbe
        gl_display : bool (False)
    rec_stim_framerate : int
        (optional) Set to record a movie of the displayed visual stimulus. It
        specifies every how many frames one will be saved (set to 1 to
        record) all displayed frames. The final movie will be saved in the
        directory in an .h5 file.
    offline : bool
        if stytra is used in offline analysis, stimulus is not displayed
    log_format : str
        one of "csv", "feather", "hdf5" (pytables-based) or "json"
    """

    sig_data_saved = pyqtSignal()

    def __init__(
        self,
        app=None,
        protocol=None,
        dir_save=None,
        dir_assets="",
        instance_number=-1,
        database=None,
        metadata_general=None,
        metadata_animal=None,
        loop_protocol=False,
        arduino_config=None,
        log_format="csv",
        offline=False,
        **kwargs
    ):
        self.arguments = locals()
        super().__init__()

        self.app = app
        self.protocol = protocol
        self.instance_number = instance_number

        self.arduino_config = arduino_config
        self.offline = offline

        self.asset_dir = dir_assets

        if dir_save is None:
            dir_save = tempfile.gettempdir()
        self.base_dir = dir_save
        self.database = database
        self.use_db = True if database else False
        self.log_format = log_format
        self.loop_protocol = loop_protocol

        self.dc = DataCollector(
            folder_path=self.base_dir, instance_number=instance_number
        )

        self.window_main = None
        self.arduino_board = None

        self.logger = logging.getLogger()
        self.logger.setLevel("INFO")

        # We will collect data only of a directory for saving is specified:
        # Conditional, in case metadata are generated and passed from the
        # configuration file:
        if metadata_general is None:
            self.metadata = GeneralMetadata(tree=self.dc)
        else:
            self.metadata = metadata_general(tree=self.dc)

        if metadata_animal is None:
            self.metadata_animal = AnimalMetadata(tree=self.dc)
        else:
            self.metadata_animal = metadata_animal(tree=self.dc)

        # This is done to save GUI configuration:
        self.gui_params = Parametrized(
            "gui", tree=self.dc, params=dict(geometry=Param(""), window_state=Param(""))
        )

        self.dc.add(self.protocol)

        self.protocol_runner = ProtocolRunner(experiment=self)

        # assign signals from protocol_runner to be used externally:
        self.sig_protocol_finished = self.protocol_runner.sig_protocol_finished
        self.sig_protocol_started = self.protocol_runner.sig_protocol_started

        self.protocol_runner.sig_protocol_finished.connect(self.end_protocol)

        self.i_run = 0
        self.current_timestamp = datetime.datetime.now()

        self.gui_timer = QTimer()
        self.gui_timer.setSingleShot(False)

        self.t0 = datetime.datetime.now()

        self.animal_id = None
        self.session_id = None

    @property
    def folder_name(self):
        foldername = os.path.join(
            self.base_dir, self.protocol.__class__.name, self.animal_id
        )
        if not os.path.isdir(foldername):
            os.makedirs(foldername)
        return foldername

    def filename_prefix(self):
        return self.session_id + "_"

    def filename_base(self):
        # Save clean json file as timestamped Ymd_HMS_metadata.h5 files:
        return os.path.join(self.folder_name, self.filename_prefix())

    def save_log(self, log, name, category="tracking"):
        logname = log.save(self.filename_base() + name, self.log_format)

        self.dc.add_static_data(logname, category + "/" + name)

    def initialize_plots(self):
        pass

    def set_id(self):
        self.animal_id = (
            self.current_timestamp.strftime("%y%m%d")
            + "_f"
            + str(self.metadata_animal.id)
        )
        self.session_id = self.current_timestamp.strftime("%H%M%S")

    def reset(self):
        self.t0 = datetime.datetime.now()
        if self.protocol_runner.dynamic_log is not None:
            self.protocol_runner.dynamic_log.reset()

        self.protocol_runner.framerate_acc.reset()

    def save_display_setup(self):
        """Save device-wide projector settings alongside the other setup options."""
        if self.instance_number >= 0:
            filename = "stytra_setup_config_{}.json".format(self.instance_number)
        else:
            filename = "stytra_setup_config.json"

        setup_path = Path.home() / filename
        if setup_path.is_file():
            try:
                with open(str(setup_path), "r") as f:
                    config = json.load(f)
            except (OSError, ValueError) as exc:
                self.logger.warning(
                    "Could not update %s: %s", str(setup_path), str(exc)
                )
                return False
        else:
            config = {}

        display_config = config.get("display", {})
        if not isinstance(display_config, dict):
            display_config = {}
        display_config.pop("idle_background_bright", None)
        config["display"] = display_config
        display_config["idle_background_level"] = self.display_config.get(
            "idle_background_level", 255
        )
        if "fov_calibration" in self.display_config:
            display_config["fov_calibration"] = self.display_config["fov_calibration"]

        temp_path = Path(str(setup_path) + ".tmp")
        try:
            with open(str(temp_path), "w") as f:
                json.dump(config, f, indent=2)
            os.replace(str(temp_path), str(setup_path))
        except OSError as exc:
            self.logger.warning(
                "Could not update %s: %s", str(setup_path), str(exc)
            )
            try:
                if temp_path.exists():
                    temp_path.unlink()
            except OSError:
                pass
            return False

        return True

    def start_experiment(self):
        """Start the experiment creating GUI and initialising metadata.

        Parameters
        ----------

        Returns
        -------

        """
        self.gui_timer.start(1000 // 60)

        self.restore_parameters()
        self.set_id()

        if self.arduino_config is not None:
            from stytra.hardware.external_pyfirmata import PyfirmataConnection

            self.arduino_board = PyfirmataConnection(
                com_port=self.arduino_config["com_port"],
                layout=self.arduino_config["layout"],
            )

        self.make_window()
        self.protocol_runner.update_protocol()

    def restore_parameters(self):
        self.dc.restore_from_saved()

    def restore_window_state(self):
        if self.gui_params.window_state:
            self.window_main.restoreState(
                QByteArray.fromHex(bytes(self.gui_params.window_state, "ascii"))
            )
            self.window_main.restoreGeometry(
                QByteArray.fromHex(bytes(self.gui_params.geometry, "ascii"))
            )

    def make_window(self):
        """Make experiment GUI, defined in children depending on experiments."""
        self.window_main = ExperimentWindow(self)

        self.window_main.construct_ui()
        self.window_main.show()

    def start_protocol(self):
        """Start the protocol from the ProtocolRunner.

        Parameters
        ----------

        Returns
        -------

        """
        self.reset()
        self.protocol_runner.start()

    def save_data(self):
        """Called at the end of the experiment to save all logs."""
        if self.base_dir is not None:
            if self.dc is not None:
                self.dc.add_static_data(self.protocol_runner.log, name="stimulus/log")
                self.dc.add_static_data(self.t0, name="general/t_protocol_start")
                self.dc.add_static_data(
                    self.protocol_runner.t_end, name="general/t_protocol_end"
                )
                self.dc.add_static_data(self.animal_id, name="general/fish_id")
                self.dc.add_static_data(self.session_id, name="general/session_id")

                if self.database is not None and self.use_db:
                    db_id = self.database.insert_experiment_data(
                        self.dc.get_clean_dict(
                            eliminate_df=True, convert_datetime=False
                        )
                    )
                else:
                    db_id = -1
                self.dc.add_static_data(db_id, name="general/db_index")

                # Clean up arguments dict:
                try:
                    kwargs = self.arguments.pop("kwargs")
                    self.arguments.update(kwargs)
                except KeyError:
                    pass

                # Get program name and version and save to the data_log:
                stytra_version = None

                try:
                    stytra_version = distribution_version("stytra")
                except PackageNotFoundError:
                    self.logger.info("Could not find stytra version")

                self.dc.add_static_data(
                    dict(
                        name=sys.argv[0],
                        arguments=self.arguments,
                        version=stytra_version,
                        dependencies=list(imports()),
                    ),
                    name="general/program_version",
                )

                self.dc.save(self.filename_base() + "metadata.json")  # save data_log
                self.logger.info(
                    "Saved log files under {}".format(self.filename_base())
                )

            if self.protocol_runner.dynamic_log is not None:
                self.save_log(
                    self.protocol_runner.dynamic_log, "stimulus_log", "stimulus"
                )

            self.sig_data_saved.emit()

    def end_protocol(self, save=True):
        """Function called at Protocol end. Reset Protocol and save
        data_log.

        Parameters
        ----------
        save : bool
             Specify whether to save experiment data (Default value = True).

        Returns
        -------

        """

        self.protocol_runner.stop()
        self.set_id()

        if save:
            self.save_data()

        self.i_run += 1
        self.current_timestamp = datetime.datetime.now()

        self.reset()
        if self.loop_protocol and self.protocol_runner.completed:
            self.protocol_runner.reset()
            self.start_protocol()
        else:
            self.protocol_runner.reset()

    def wrap_up(self, *args, **kwargs):
        """Clean up things before closing gui. Called by close button.

        Parameters
        ----------
        *args :

        **kwargs :


        Returns
        -------

        """
        if hasattr(self.protocol, "close"):
            self.protocol.close()

        if self.protocol_runner is not None:
            self.protocol_runner.timer.stop()
            if (
                self.protocol_runner.protocol is not None
                and self.protocol_runner.running
            ):
                self.end_protocol(save=False)

        if self.arduino_board is not None:
            self.arduino_board.close()

        st = self.window_main.saveState()
        geom = self.window_main.saveGeometry()
        self.gui_params.window_state = bytes(st.toHex()).decode("ascii")
        self.gui_params.geometry = bytes(geom.toHex()).decode("ascii")
        self.dc.save_config_file()
        self.app.closeAllWindows()

    def excepthook(self, exctype, value, tb):
        """

        Parameters
        ----------
        exctype :

        value :

        tb :


        Returns
        -------

        """
        traceback.print_tb(tb)
        print("{0}: {1}".format(exctype, value))


class VisualExperiment(Experiment):
    """General class that runs an experiment.

    Parameters
    ----------
    calibrator : :class:`Calibrator <stytra.calibration.Calibrator>` object
        (optional) Calibrator object to calibrate the stimulus display. If
        not set, a CrossCalibrator will be used.
    display_config: dict
        (optional) Dictionary with specifications for the display. Possible
        key values are "full_screen" and "window_size".
        gl_display : bool (False)
    rec_stim_framerate : int
        (optional) Set to record a movie of the displayed visual stimulus. It
        specifies every how many frames one will be saved (set to 1 to
        record) all displayed frames. The final movie will be saved in the
        directory in an .h5 file.
    offline : bool
        if stytra is used in offline analysis, stimulus is not displayed
    """

    sig_data_saved = pyqtSignal()

    def __init__(
        self,
        *args,
        calibrator=None,
        stim_plot=False,
        monitor_traces=None,
        stim_movie_format="h5",
        record_stim_framerate=None,
        display=None,
        **kwargs
    ):
        """ """
        if calibrator is None:
            self.calibrator = CrossCalibrator()
        else:
            self.calibrator = calibrator
        self.stim_movie_format = stim_movie_format
        self.stim_plot = stim_plot
        self.monitor_traces = monitor_traces

        super().__init__(*args, **kwargs)
        if monitor_traces is not None:
            self.protocol_runner.dynamic_log.plot_columns = monitor_traces.get("stimulus", [])
        self.dc.add(self.calibrator)

        if display is None:
            self.display_config = dict(
                full_screen=False,
                gl=True,
            )
        else:
            self.display_config = dict(display)
            target_fps = self.display_config.get("framerate", 0)
            if target_fps > 0:
                self.protocol_runner.target_dt = 1000 // target_fps
        self.display_config.pop("idle_background_bright", None)
        arena_profile = self.display_config.setdefault("arena_profile", "full_field")
        if arena_profile not in ("2p", "fs", "full_field"):
            raise ValueError("arena_profile must be '2p', 'fs' or 'full_field'")
        if not self.offline:
            self.window_display = StimulusDisplayWindow(
                self.protocol_runner,
                self.calibrator,
                gl=self.display_config.get("gl", True),
                record_stim_framerate=record_stim_framerate,
                arena_profile=arena_profile,
                idle_background_level=self.display_config.get("idle_background_level", 255),
            )

        self.display_framerate_acc = None
        self.protocol_runner.framerate_acc.goal_framerate = self.display_config.get(
            "min_framerate", None
        )

    def start_experiment(self):
        """Start the experiment creating GUI and initialising metadata.

        Parameters
        ----------

        Returns
        -------

        """
        super().start_experiment()

        if not self.calibrator.fov and self.display_config.get("window_size") is not None:
            self.window_display.size = self.display_config["window_size"]
            self.window_display.set_dims()

        self.show_stimulus_screen(self.display_config.get("full_screen", False))

    def restore_parameters(self):
        super().restore_parameters()
        calibration = self.display_config.get("fov_calibration")
        if calibration and not self.offline:
            self.window_display.pos = tuple(calibration["pos"])
            self.window_display.size = tuple(calibration["size"])
            self.update_fov()

    def update_fov(self, calibration=None):
        display = self.window_display
        if calibration is None:
            calibration = self.display_config.get("fov_calibration")
        if calibration:
            fov = CorrectedFOV(calibration, display.pos, display.size)
            self.display_config["fov_calibration"] = calibration
            self.calibrator.fov = fov
            self.calibrator.mm_px = fov.mm_px
            if self.calibrator.camera_fov != self.camera_fov_key():
                self.calibrator.cam_to_proj = None
                self.calibrator.proj_to_cam = None
            self.dc.add_static_data(calibration, "stimulus/fov_calibration")
        else:
            self.calibrator.set_pixel_scale(*display.size)

    def camera_fov_key(self):
        return json.dumps([self.display_config.get("fov_calibration"),
                           list(self.window_display.pos), list(self.window_display.size)],
                          sort_keys=True)

    def restore_window_state(self):
        if self.gui_params.window_state:
            self.window_main.restoreState(
                QByteArray.fromHex(bytes(self.gui_params.window_state, "ascii"))
            )
            self.window_main.restoreGeometry(
                QByteArray.fromHex(bytes(self.gui_params.geometry, "ascii"))
            )

    def make_window(self):
        """Make experiment GUI, defined in children depending on experiments."""
        if self.stim_plot or self.monitor_traces is not None:
            self.window_main = DynamicStimExperimentWindow(self)
            self.window_main.stream_plot.add_stream(self.protocol_runner.dynamic_log)
            self.protocol_runner.sig_protocol_updated.connect(self.window_main.stream_plot.refresh_streams)
            self.gui_timer.start(1000 // 60)
        else:
            self.window_main = VisualExperimentWindow(self)

        self.window_main.construct_ui()
        self.window_main.show()

    def start_protocol(self):
        """Start the protocol from the ProtocolRunner. Before that, send a
        a notification and if required communicate with the microscope to
        synchronize and read configuration.

        Parameters
        ----------

        Returns
        -------

        """
        self.window_display.widget_display.reset()
        super().start_protocol()

    def save_data(self):
        if self.base_dir is not None:
            if self.dc is not None:
                # save the stimulus movie if it is generated
                movie, movie_times = self.window_display.widget_display.get_movie()
                if movie is not None:
                    if self.stim_movie_format == "h5":
                        movie_dict = dict(
                            movie=np.stack(movie, 0), movie_times=movie_times
                        )
                        fl.save(
                            self.filename_base() + "stim_movie.h5",
                            movie_dict,
                            compression="blosc",
                        )
                    elif self.stim_movie_format == "mp4":
                        imageio.mimwrite(
                            self.filename_base() + "stim_movie.mp4",
                            movie,
                            fps=30,
                            quality=None,
                            ffmpeg_params=[
                                "-pix_fmt",
                                "yuv420p",
                                "-profile:v",
                                "baseline",
                                "-level",
                                "3",
                            ],
                        )
                    else:
                        raise Exception(
                            "Tried to write the stimulus video into an unsupported format"
                        )
        super().save_data()

    def show_stimulus_screen(self, full_screen=False):
        """Open window to display the visual stimulus and make it full-screen
        if necessary.

        Parameters
        ----------
        full_screen :
             (Default value = True)

        Returns
        -------

        """
        if self.offline:
            return None
        self.window_display.show()
        if full_screen:
            try:
                self.window_display.windowHandle().setScreen(self.app.screens()[1])
                self.window_display.showFullScreen()
            except IndexError:
                print("Second screen not available")
