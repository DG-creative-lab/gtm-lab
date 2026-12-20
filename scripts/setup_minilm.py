"""Fetch the pinned, public MiniLM assets during setup. No provider credentials."""

from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory

from gtm_lab.adapters.minilm import ASSETS, REVISION, ROOT, verified

BASE = f"https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/{REVISION}/"


def install():
    ROOT.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=ROOT) as folder:
        for name, stamp in ASSETS.items():
            target = ROOT / name
            try:
                verified(target, stamp)
            except (FileNotFoundError, ValueError):
                source = "onnx/model_quint8_avx2.onnx" if name == "model.onnx" else name
                temp = Path(folder) / name
                run(
                    [
                        "curl",
                        "-q",
                        "-fsSL",
                        "--proto",
                        "=https",
                        "--max-time",
                        "120",
                        "--retry",
                        "2",
                        "-o",
                        str(temp),
                        BASE + source,
                    ],
                    check=True,
                )
                verified(temp, stamp)
                temp.replace(target)
            print("Verified", name)


if __name__ == "__main__":
    install()
