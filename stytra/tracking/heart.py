from collections import namedtuple

from lightparam import Param

from stytra.tracking.pipelines import ImageToDataNode, NodeOutput


class HeartTrackingMethod(ImageToDataNode):
    def __init__(self, **kwargs):
        super().__init__(name="heart", **kwargs)
        self.monitored_headers = ["heart_mean_intensity"]
        self._output_type = namedtuple("HeartTracking", self.monitored_headers)

    def _process(self, im, roi_bounds: Param((0.45, 0.45, 0.55, 0.55), gui=False)):
        height, width = im.shape[:2]
        left, top, right, bottom = roi_bounds
        x0, x1 = (max(0, round(x * width)) for x in (left, right))
        y0, y1 = (max(0, round(y * height)) for y in (top, bottom))
        roi = im[y0:y1, x0:x1]
        mean = float(roi.mean()) if roi.size else float("nan")
        return NodeOutput([], self._output_type(mean))
