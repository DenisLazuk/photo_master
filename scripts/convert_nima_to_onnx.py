"""Build a NIMA aesthetic ONNX model compatible with photo_master.

This downloads the pre-trained MobileNet aesthetic weights from
idealo/image-quality-assessment (trained on the AVA dataset) and exports an
ONNX model whose input is an NHWC RGB tensor normalised to [0, 1]. The
MobileNet [-1, 1] preprocessing is baked into the graph as a Rescaling layer,
so photo_master can feed plain [0, 1] pixels.

This script needs heavy build-time dependencies that the runtime pipeline does
NOT require. Install them in a SEPARATE virtual environment to avoid clashing
with the pipeline's numpy/onnxruntime versions:

    python -m venv .venv-convert
    .venv-convert\\Scripts\\activate      # Windows
    pip install "tensorflow-cpu==2.15.*" tf2onnx onnx "numpy<2"
    python scripts/convert_nima_to_onnx.py

Output: models/nima_aesthetic.onnx
Then set in .env:  AESTHETIC_MODEL_PATH=models/nima_aesthetic.onnx
"""

from __future__ import annotations

import urllib.request
from pathlib import Path

WEIGHTS_URL = (
    "https://github.com/idealo/image-quality-assessment/raw/master/"
    "models/MobileNet/weights_mobilenet_aesthetic_0.07.hdf5"
)
WEIGHTS_PATH = Path("models/weights_mobilenet_aesthetic_0.07.hdf5")
OUTPUT_PATH = Path("models/nima_aesthetic.onnx")
INPUT_SIZE = 224


def download_weights() -> None:
    WEIGHTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    if WEIGHTS_PATH.is_file():
        print(f"weights already present: {WEIGHTS_PATH}")
        return
    print(f"downloading weights -> {WEIGHTS_PATH}")
    urllib.request.urlretrieve(WEIGHTS_URL, WEIGHTS_PATH)


def build_model():
    import tensorflow as tf
    from tensorflow.keras.applications.mobilenet import MobileNet
    from tensorflow.keras.layers import Dense, Dropout, Input, Rescaling
    from tensorflow.keras.models import Model

    # Reconstruct the exact idealo architecture so load_weights matches.
    base = MobileNet(
        input_shape=(INPUT_SIZE, INPUT_SIZE, 3),
        include_top=False,
        pooling="avg",
        weights=None,
    )
    x = Dropout(0.75)(base.output)
    x = Dense(10, activation="softmax")(x)
    nima = Model(base.input, x)
    nima.load_weights(str(WEIGHTS_PATH))

    # Wrap with a [0,1] -> [-1,1] rescaling so the ONNX accepts plain pixels.
    pixels = Input(shape=(INPUT_SIZE, INPUT_SIZE, 3), name="input")
    scaled = Rescaling(scale=2.0, offset=-1.0)(pixels)
    out = nima(scaled)
    return tf.keras.Model(pixels, out)


def main() -> None:
    import tensorflow as tf
    import tf2onnx

    download_weights()
    model = build_model()
    spec = (tf.TensorSpec((1, INPUT_SIZE, INPUT_SIZE, 3), tf.float32, name="input"),)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    tf2onnx.convert.from_keras(
        model, input_signature=spec, opset=13, output_path=str(OUTPUT_PATH)
    )
    print(f"wrote {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
