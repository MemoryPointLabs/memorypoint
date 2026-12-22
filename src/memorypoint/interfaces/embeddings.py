"""CPU inference with the pinned, installed encoder. No remote model loader."""

from __future__ import annotations

import hashlib
import json
from collections import OrderedDict
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from functools import cache
from importlib.resources import files
from importlib.util import find_spec
from pathlib import Path
from threading import Condition, Lock
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np
    from numpy.typing import NDArray

    Vector = NDArray[np.float32]

QUERY_CACHE_SIZE = 256


@cache
def encoder_version() -> str:
    """Build index keys without loading the tokenizer, NumPy or ONNX runtime."""
    spec = files("memorypoint_embeddings").joinpath("encoder.json")
    return hashlib.sha256(spec.read_text(encoding="utf-8").encode()).hexdigest()[:24]


class Encoder:
    def __init__(self) -> None:
        import onnxruntime as ort  # type: ignore[import-untyped]
        from tokenizers import Tokenizer

        package = find_spec("memorypoint_embeddings")
        if package is None or not package.origin:
            raise RuntimeError("Missing required memorypoint-embeddings package")
        root = Path(package.origin).parent
        spec = json.loads((root / "encoder.json").read_text(encoding="utf-8"))
        self.query_prefix: str = spec["query"]
        self.passage_prefix: str = spec["passage"]
        self.tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=512)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        # Indexing and interactive lookups share the session. Release the
        # large intermediate tensors of an indexing batch after inference.
        options.enable_cpu_mem_arena = False
        options.inter_op_num_threads = 1
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        model = next(k for k in spec["files"] if k.endswith(".onnx"))
        self.session = ort.InferenceSession(
            str(root / Path(model).name), options, providers=["CPUExecutionProvider"]
        )
        self.inputs = {node.name for node in self.session.get_inputs()}

        self.turn = Condition()
        self.busy = False
        self.waiting_queries = 0
        self.queries: OrderedDict[bytes, Vector] = OrderedDict()

    @contextmanager
    def _inference(self, *, interactive: bool) -> Iterator[None]:
        """Share one tensor budget. Readers go before the next indexing batch."""
        with self.turn:
            if interactive:
                self.waiting_queries += 1
            while self.busy or (not interactive and self.waiting_queries):
                self.turn.wait()
            if interactive:
                self.waiting_queries -= 1
            self.busy = True
        try:
            yield
        finally:
            with self.turn:
                self.busy = False
                self.turn.notify_all()

    def query(self, text: str) -> Vector:
        """Reuse only model output, never raw queries or store-dependent answers."""
        key = hashlib.sha256(text.encode()).digest()
        with self._inference(interactive=True):
            if key in self.queries:
                self.queries.move_to_end(key)
                return self.queries[key]
            vector = self._encode([text], self.query_prefix).reshape(-1)
            vector.flags.writeable = False
            self.queries[key] = vector
            if len(self.queries) > QUERY_CACHE_SIZE:
                self.queries.popitem(last=False)
            return vector

    def encode(self, texts: Sequence[str]) -> Vector:
        """Embed one background batch of passages."""
        with self._inference(interactive=False):
            return self._encode(texts, self.passage_prefix)

    def _encode(self, texts: Sequence[str], prefix: str) -> Vector:
        import numpy as np

        encoded = [self.tokenizer.encode(prefix + t).ids for t in texts]
        shape = (len(encoded), max(map(len, encoded)))
        ids = np.zeros(shape, dtype=np.int64)
        mask = np.zeros_like(ids)
        for i, tokens in enumerate(encoded):
            ids[i, : len(tokens)] = tokens
            mask[i, : len(tokens)] = 1
        inputs = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in self.inputs:
            inputs["token_type_ids"] = np.zeros_like(ids)
        states = np.asarray(self.session.run(None, inputs)[0], dtype=np.float32)
        if states.ndim != 3 or states.shape[:2] != shape:
            raise ValueError(
                f"Encoder returned unexpected shape {states.shape} for inputs {shape}"
            )
        pooled: Vector = np.einsum("ijk,ij->ik", states, mask.astype(np.float32))
        norms = np.linalg.norm(pooled, axis=1, keepdims=True)
        if not np.all(np.isfinite(norms) & (norms > 0)):
            raise ValueError("Encoder returned invalid vector norms")
        pooled /= norms
        return pooled


_model: Encoder | None = None
_loading = Lock()


def encoder() -> Encoder:
    """One immutable session shared by queries and indexing threads per process."""
    global _model
    with _loading:
        if _model is None:
            _model = Encoder()
        return _model
