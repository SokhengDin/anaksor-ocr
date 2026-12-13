"""Page layout detection: header, footer, titles, figures, stamps, formulas, tables (RT-DETR-L)."""

from __future__ import annotations

import time

import cv2
import numpy as np

from .inputs import load_image
from .models import LAYOUT_DEFAULT, ModelSpec, load_into, load_spec, pick_device, resolve_weights
from .runtime import OnnxRunner, TorchRunner, choose_backend
from .runtime import check_meta as _check_meta

NEEDS_TORCH = (
    'page regions need the torch backend: pip install "anaksor-ocr[torch]" and use backend="torch" '
    '(or "auto"). The layout model has no ONNX graph.'
)


class LayoutDetector:
    """Regions of a page, as the layout model labels them.

        det = LayoutDetector()                 # bundled layout-pp-doclayout-plus-l
        det(image)                             # [{"label", "score", "box": [x0, y0, x1, y1]}, ...]

    Boxes are pixels of the image, sorted by descending score. threshold: minimum score
    (default the spec's, 0.5).
    """

    def __init__(
        self,
        model: str | ModelSpec = LAYOUT_DEFAULT,
        weights=None,
        device: str = "auto",
        download: bool = True,
        backend: str = "auto",
        threshold: float | None = None,
    ):
        self.spec = load_spec(model)
        if self.spec.kind != "layout":
            raise ValueError(f"{self.spec.name} is a {self.spec.kind} model, not a layout model")
        arch = self.spec.architecture
        self.labels = tuple(arch["labels"])
        self.image_size = int(arch.get("image_size", 800))
        self.threshold = float(self.spec.config.get("postprocess", {}).get("threshold", 0.5) if threshold is None else threshold)

        self.backend = choose_backend(backend, weights)
        if self.backend == "onnx" and weights is None and not self.spec.onnx_file:
            raise ValueError(NEEDS_TORCH)
        self.weights = resolve_weights(self.spec, weights, download=download, fmt=self.backend)
        if self.backend == "torch":
            from .nets import build_layout
            from .nets.rtdetr import checkpoint_names

            self.device = pick_device(device)
            self.model = build_layout(arch)
            load_into(self.model, self.weights, rename=checkpoint_names)
            self.model.to(self.device).eval()
            self._run = TorchRunner(self.model, self.device)
        else:
            self.model = None
            self._run = OnnxRunner(self.weights, device)
            self.device = self._run.device
            _check_meta(self._run.meta, "layout", self.weights, classes=len(self.labels))

    def preprocess(self, rgb: np.ndarray) -> np.ndarray:
        """RGB uint8 HxWx3 -> [1, 3, S, S] float32 in [0, 1] (cubic resize)."""
        s = self.image_size
        img = rgb if rgb.shape[:2] == (s, s) else cv2.resize(rgb, (s, s), interpolation=cv2.INTER_CUBIC)
        x = img.astype(np.float32) * np.float32(1.0 / 255.0)
        return np.ascontiguousarray(x.transpose(2, 0, 1)[None])

    def predict_raw(self, rgb: np.ndarray) -> np.ndarray:
        """Top-Q detections before filtering: rows [label id, score, x0, y0, x1, y1] (pixels)."""
        h, w = rgb.shape[:2]
        out = self._run(self.preprocess(rgb))[0].astype(np.float32)
        k = len(self.labels)
        logits, boxes = out[:, :k], out[:, k:]
        probs = (1.0 / (1.0 + np.exp(-logits))).reshape(-1)
        top = np.argsort(-probs, kind="stable")[: boxes.shape[0]]
        labels, boxes = top % k, boxes[top // k]
        xyxy = np.concatenate([boxes[:, :2] - 0.5 * boxes[:, 2:], boxes[:, :2] + 0.5 * boxes[:, 2:]], axis=1)
        s = np.float32(self.image_size)
        scale = np.array([s / np.float32(h), s / np.float32(w)], dtype=np.float32)
        oh, ow = np.floor(np.array([s, s], dtype=np.float32) / scale + np.float32(0.5))
        xyxy = xyxy * np.array([ow, oh, ow, oh], dtype=np.float32)
        return np.concatenate([labels[:, None].astype(np.float32), probs[top][:, None], xyxy], axis=1)

    def postprocess(self, raw: np.ndarray, width: int, height: int, threshold: float | None = None) -> list[dict]:
        """Score filter, the page-sized "image" filter, clipping to the image."""
        thr = self.threshold if threshold is None else threshold
        boxes = raw[raw[:, 1] > thr]
        if len(boxes) > 1 and "image" in self.labels:
            image_id = self.labels.index("image")
            area_thr = 0.82 if width > height else 0.93
            x0, y0 = np.maximum(boxes[:, 2], 0), np.maximum(boxes[:, 3], 0)
            x1, y1 = np.minimum(boxes[:, 4], width), np.minimum(boxes[:, 5], height)
            huge = (boxes[:, 0] == image_id) & ((x1 - x0) * (y1 - y0) > area_thr * width * height)
            if not huge.all():
                boxes = boxes[~huge]
        out = []
        for cls, score, x0, y0, x1, y1 in boxes.tolist():
            x0, y0, x1, y1 = max(0.0, x0), max(0.0, y0), min(float(width), x1), min(float(height), y1)
            if x1 > x0 and y1 > y0:
                out.append({"label": self.labels[int(cls)], "score": float(score), "box": [x0, y0, x1, y1]})
        return out

    def __call__(self, image, threshold: float | None = None) -> list[dict]:
        rgb = image if _is_rgb_array(image) else np.asarray(load_image(image))
        t0 = time.time()
        regions = self.postprocess(self.predict_raw(rgb), rgb.shape[1], rgb.shape[0], threshold)
        self.last_time = time.time() - t0
        return regions


def _is_rgb_array(a) -> bool:
    return isinstance(a, np.ndarray) and a.ndim == 3 and a.shape[2] == 3 and a.dtype == np.uint8
