"""Local sentence encoder. Only the setup script downloads weights."""

from hashlib import sha256
from pathlib import Path
from threading import Lock

REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
ROOT = Path(__file__).resolve().parents[2] / ".local/minilm"
ASSETS = {
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    "model.onnx": "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
}


def verified(path, expected):
    data = path.read_bytes()
    if sha256(data).hexdigest() != expected:
        raise ValueError(f"Invalid model asset {path.name}")
    return data


class MiniLM:
    """One CPU session per process. Never cache queries or tenant vectors."""

    def __init__(self, root=ROOT):
        self.root = root
        self.lock = Lock()
        self.session = None

    def _load(self):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        ort.disable_telemetry_events()
        tokenizer = Tokenizer.from_str(
            verified(self.root / "tokenizer.json", ASSETS["tokenizer.json"]).decode()
        )
        tokenizer.enable_truncation(max_length=256)
        tokenizer.no_padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        options.enable_cpu_mem_arena = False
        self.tokenizer = tokenizer
        self.session = ort.InferenceSession(
            verified(self.root / "model.onnx", ASSETS["model.onnx"]),
            sess_options=options,
            providers=["CPUExecutionProvider"],
        )

    def similarities(self, query: str, descriptions: list[str]) -> list[float]:
        with self.lock:
            if self.session is None:
                self._load()
            # Dynamic quantization depends on the batch. Isolate each sentence so that
            # approving another workflow cannot change an existing pair's similarity.
            query_vector = self._embed(query)
            return [float(self._embed(text) @ query_vector) for text in descriptions]

    def _embed(self, text):
        import numpy as np

        ids = np.asarray([self.tokenizer.encode(text).ids], dtype=np.int64)
        states = self.session.run(
            None,
            {
                "input_ids": ids,
                "attention_mask": np.ones_like(ids),
                "token_type_ids": np.zeros_like(ids),
            },
        )[0]
        # No padding in a single sentence. Mean pool over the attended tokens.
        pooled = states[0].mean(axis=0)
        return pooled / max(np.linalg.norm(pooled), 1e-12)


encoder = MiniLM()
