"""Aesthetic scoring with a NIMA-style ONNX model (CPU).

NIMA predicts a distribution over scores 1..10; the mean is the aesthetic
score. The step is optional: if no model path is configured the scorer is
disabled and the pipeline skips it.

A compatible model is expected to take a float32 NCHW RGB tensor of shape
[1, 3, 224, 224] normalised to [0, 1] and output a 10-way probability vector.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

_INPUT_SIZE = 224


class AestheticScorer:
    def __init__(self, model_path: str) -> None:
        import onnxruntime as ort  # imported lazily; heavy dependency

        self._session = ort.InferenceSession(
            model_path, providers=["CPUExecutionProvider"]
        )
        self._input_name = self._session.get_inputs()[0].name

    @classmethod
    def maybe_create(cls, model_path: str) -> "AestheticScorer | None":
        if not model_path or not Path(model_path).is_file():
            return None
        return cls(model_path)

    def _preprocess(self, image: Image.Image) -> np.ndarray:
        img = image.convert("RGB").resize((_INPUT_SIZE, _INPUT_SIZE))
        arr = np.asarray(img, dtype=np.float32) / 255.0
        arr = np.transpose(arr, (2, 0, 1))  # HWC -> CHW
        return arr[np.newaxis, :, :, :]  # add batch dim

    def score(self, image: Image.Image) -> float:
        tensor = self._preprocess(image)
        outputs = self._session.run(None, {self._input_name: tensor})
        probs = np.asarray(outputs[0]).reshape(-1)
        buckets = np.arange(1, probs.size + 1, dtype=np.float32)
        return float(np.dot(probs, buckets))
