"""Multilingual sentence embeddings (English, Sinhala, Tamil) on CPU through ONNX Runtime."""

from __future__ import annotations

import logging
from pathlib import Path
from threading import Lock

import numpy as np

logger = logging.getLogger(__name__)

REPO = "Xenova/multilingual-e5-small"
REVISION = "761b726dd34fb83930e26aab4e9ac3899aa1fa78"
FILES = ("onnx/model_quantized.onnx", "tokenizer.json")
DIMENSIONS = 384


def fetch(directory: Path) -> Path:
    """Download the model once. The revision is pinned so vectors stay comparable."""
    if not all((directory / name).exists() for name in FILES):
        from huggingface_hub import hf_hub_download

        logger.info("downloading %s to %s", REPO, directory)
        for name in FILES:
            hf_hub_download(REPO, name, revision=REVISION, local_dir=directory)
    return directory


class Encoder:
    def __init__(self, directory: Path, threads: int = 2, max_tokens: int = 96) -> None:
        import onnxruntime as ort
        from tokenizers import Tokenizer

        fetch(directory)
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        self._session = ort.InferenceSession(
            str(directory / FILES[0]), options, providers=["CPUExecutionProvider"]
        )
        self._tokenizer = Tokenizer.from_file(str(directory / FILES[1]))
        self._tokenizer.enable_truncation(max_tokens)
        self._tokenizer.enable_padding()
        self._inputs = {i.name for i in self._session.get_inputs()}
        self._lock = Lock()  # the tokenizer's padding state is shared

    def encode(self, texts: list[str], batch_size: int = 32) -> np.ndarray:
        """Unit-length vectors. E5 expects a prefix; 'query: ' is its symmetric form."""
        if not texts:
            return np.zeros((0, DIMENSIONS), dtype="float32")
        # Similar lengths together: less padding, same output order.
        order = np.argsort([len(t) for t in texts])
        out = np.zeros((len(texts), DIMENSIONS), dtype="float32")
        for start in range(0, len(texts), batch_size):
            rows = order[start : start + batch_size]
            with self._lock:
                encoded = self._tokenizer.encode_batch([f"query: {texts[i]}" for i in rows])
            ids = np.array([e.ids for e in encoded], dtype="int64")
            mask = np.array([e.attention_mask for e in encoded], dtype="int64")
            feed = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
            hidden = self._session.run(None, {k: v for k, v in feed.items() if k in self._inputs})[0]
            weights = mask[..., None].astype("float32")
            pooled = (hidden * weights).sum(axis=1) / weights.sum(axis=1)
            out[rows] = pooled / np.linalg.norm(pooled, axis=1, keepdims=True)
        return out
