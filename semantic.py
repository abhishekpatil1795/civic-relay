"""Optional offline sentence encoder. Download weights explicitly before use."""

import hashlib
import os
import shutil
import urllib.request
from functools import lru_cache
from pathlib import Path

import model

ROOT = Path(os.getenv("MODEL_DIR", "weights"))
REPO = "https://huggingface.co/Xenova/paraphrase-multilingual-MiniLM-L12-v2/resolve/2c4055b12046f11709e9df2c122e59ffbdc2f900/"
FILES = {
    "onnx/model_quantized.onnx": "66fc00f5f29afcaff34092e1bdd20008ca3918265a82fb9695a551e510cc4ebc",
    "tokenizer.json": "b60b6b43406a48bf3638526314f3d232d97058bc93472ff2de930d43686fa441",
}
# Independent of the evaluation set. The original seed bank has no Other class.
EXAMPLES = {
    "Water": [
        "Drinking water supply is interrupted or dirty",
        "Water pipe burst and a tap is leaking",
        "नल में पानी नहीं आता",
        "पाणीपुरवठा बंद आहे",
    ],
    "Roads": [
        "A large pothole damaged the road",
        "Broken footpath or tree obstructing traffic",
        "सड़क पर गड्ढे हैं",
        "झाड पडून रस्ता बंद आहे",
    ],
    "Waste": [
        "Garbage has not been collected from the rubbish bin",
        "Blocked sewer or overflowing drain",
        "कचरा और गंदगी की सफाई",
        "गटार तुंबले आहे",
    ],
    "Power": [
        "Power outage and electricity supply failure",
        "Street lights or dangerous electric wires",
        "बिजली चली गई है",
        "पथदिवा बंद आहे",
    ],
    "Other": [
        "Public garden, park or playground maintenance",
        "Stray animals, traffic noise or illegal construction",
        "Public transport, medical or administrative complaint",
        "आवारा कुत्ते और शोर",
        "उद्यानाची दुरुस्ती",
    ],
}


def verify(path, expected):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError(f"Incorrect checksum for {path.name}")


def download():
    ROOT.mkdir(exist_ok=True, parents=True)
    for name, expected in FILES.items():
        path = ROOT / Path(name).name
        tmp = path.with_suffix(".part")
        with (
            urllib.request.urlopen(REPO + name, timeout=90) as source,
            tmp.open("wb") as target,
        ):
            shutil.copyfileobj(source, target)
        verify(tmp, expected)
        tmp.replace(path)


@lru_cache(maxsize=1)
def encoder():
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer

    for name, expected in FILES.items():
        verify(ROOT / Path(name).name, expected)
    tokenizer = Tokenizer.from_file(str(ROOT / "tokenizer.json"))
    tokenizer.no_padding()
    tokenizer.enable_truncation(max_length=128)
    config = ort.SessionOptions()
    config.intra_op_num_threads = 1
    config.inter_op_num_threads = 1
    session = ort.InferenceSession(
        str(ROOT / "model_quantized.onnx"),
        sess_options=config,
        providers=["CPUExecutionProvider"],
    )

    def encode(text):
        t = tokenizer.encode(text)
        inputs = {
            k: np.asarray([values], dtype=np.int64)
            for k, values in (
                ("input_ids", t.ids),
                ("attention_mask", t.attention_mask),
                ("token_type_ids", t.type_ids),
            )
        }
        pooled = session.run(None, inputs)[0][0].mean(axis=0)
        return pooled / max(np.linalg.norm(pooled), 1e-9)

    anchors = {
        name: np.stack([encode(x) for x in examples])
        for name, examples in EXAMPLES.items()
    }
    return encode, anchors


def scores(text):
    encode, anchors = encoder()
    query = encode(text)
    return {label: float((matrix @ query).max()) for label, matrix in anchors.items()}


def classify(text):
    out = model.classify(text)
    ranked = sorted(scores(text).items(), key=lambda pair: pair[1], reverse=True)
    label, best = ranked[0]
    out["category"] = label if best >= 0.30 else "Other"
    out["confidence"] = round(max(0.0, min(best, 4 * (best - ranked[1][1]))), 3)
    return out


if __name__ == "__main__":
    download()
