"""Aesthetic scoring with a NIMA-style ONNX model (CPU).

NIMA predicts a distribution over scores 1..10; the mean is the aesthetic
score. The step is optional: if no model path is configured the scorer is
disabled and the pipeline skips it.

The scorer adapts to the model's declared input:
- channel layout NCHW ([1,3,H,W]) or NHWC ([1,H,W,3]) is auto-detected,
- spatial size is read from the model (falling back to 224),
- pixels are fed normalised to [0, 1]; any model-specific preprocessing (e.g.
  MobileNet's [-1, 1] scaling) is expected to be baked into the exported graph.

Use ``scripts/convert_nima_to_onnx.py`` to produce a compatible model.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

_DEFAULT_SIZE = 224


class AestheticScorer:
    def __init__(self, model_path: str) -> None:
        import onnxruntime as ort  # imported lazily; heavy dependency

        self._session = ort.InferenceSession(
            model_path, providers=["CPUExecutionProvider"]
        )
        inp = self._session.get_inputs()[0]
        self._input_name = inp.name
        self._nchw, self._size = self._interpret_shape(inp.shape)

    @staticmethod
    def _interpret_shape(shape: list) -> tuple[bool, int]:
        """Return (is_nchw, spatial_size) from an ONNX input shape."""
        # Replace dynamic dims (None or strings) with None for clarity.
        dims = [d if isinstance(d, int) else None for d in shape]
        if len(dims) == 4:
            # NCHW if channels (==3) sit on axis 1, NHWC if on axis 3.
            if dims[1] == 3:
                size = dims[2] or dims[3] or _DEFAULT_SIZE
                return True, size
            if dims[3] == 3:
                size = dims[1] or dims[2] or _DEFAULT_SIZE
                return False, size
        return False, _DEFAULT_SIZE

    @classmethod
    def maybe_create(cls, model_path: str) -> "AestheticScorer | None":
        if not model_path or not Path(model_path).is_file():
            return None
        return cls(model_path)

    def _preprocess(self, image: Image.Image) -> np.ndarray:
        img = image.convert("RGB").resize((self._size, self._size))
        arr = np.asarray(img, dtype=np.float32) / 255.0
        if self._nchw:
            arr = np.transpose(arr, (2, 0, 1))  # HWC -> CHW
        return arr[np.newaxis, ...]  # add batch dim

    def score(self, image: Image.Image) -> float:
        tensor = self._preprocess(image)
        outputs = self._session.run(None, {self._input_name: tensor})
        probs = np.asarray(outputs[0], dtype=np.float64).reshape(-1)
        buckets = np.arange(1, probs.size + 1, dtype=np.float64)
        return float(np.dot(probs, buckets))
