from collections import namedtuple
from datetime import datetime
from types import SimpleNamespace

from PyQt5.QtWidgets import QCheckBox

from stytra.collectors.accumulators import DataFrameAccumulator
from stytra.gui.multiscope import MultiStreamPlot


def test_monitor_selection_survives_refresh(qtbot):
    exp = SimpleNamespace(t0=datetime.now())
    plot = MultiStreamPlot(experiment=exp)
    qtbot.addWidget(plot)
    acc = DataFrameAccumulator(experiment=exp, monitored_headers=["gate_on"], fps_calc_points=2)
    row = namedtuple("Sample", "gate_on condition")
    acc.stored_data = [row(False, 1), row(True, 2)]
    acc.times = [0.0, 0.1]
    plot.add_stream(acc)
    assert plot.selected_columns == [["gate_on"]]
    plot.update()
    assert len(plot.stream_items[0].curve.getData()[1]) == 2

    plot.show_select()
    qtbot.addWidget(plot.wnd_config)
    boxes = {c.text(): c for c in plot.wnd_config.findChildren(QCheckBox)}
    boxes["gate_on"].setChecked(False)
    assert plot.selected_columns == [[]]
    boxes["condition"].setChecked(True)
    plot.remove_streams()
    plot.add_stream(acc)
    assert plot.selected_columns == [["condition"]]
    assert list(acc.get_dataframe().columns) == ["gate_on", "condition", "t"]
