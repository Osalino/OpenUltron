"""Reomo edition: speech recognition on an NVIDIA card, with nothing extra to install.

faster-whisper needs NVIDIA's cuBLAS 12, which most PCs don't have, so it ran on the
processor. Ollama brings those files with it, so this points at Ollama's copy.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

log = logging.getLogger(__name__)
_ready: bool | None = None


def light_import() -> None:
    """Import ctranslate2 without PyTorch and Transformers. It loads both for converting
    models, which Ultron never does, and they take ten seconds or more."""
    if "ctranslate2" in sys.modules:
        return
    hide = "torch" not in sys.modules
    if hide:
        sys.modules["torch"] = None  # type: ignore[assignment] -- "not installed"
    try:
        import ctranslate2  # noqa: F401
    finally:
        if hide:
            sys.modules.pop("torch", None)


def cuda_folder() -> Path | None:
    places = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama",
        Path(os.environ.get("ProgramFiles", "")) / "Ollama",
    ]
    for place in places:
        folder = place / "lib" / "ollama" / "cuda_v12"
        if (folder / "cublas64_12.dll").is_file():
            return folder
    return None


def enable() -> bool:
    """True when speech can use the graphics card. Safe to call more than once."""
    global _ready
    if _ready is None:
        _ready = False
        try:
            light_import()
            import ctranslate2

            if sys.platform == "win32" and (folder := cuda_folder()):
                os.add_dll_directory(str(folder))
                os.environ["PATH"] = f"{folder}{os.pathsep}{os.environ['PATH']}"
                _ready = ctranslate2.get_cuda_device_count() > 0
        except Exception:
            log.warning("Speech stays on the processor", exc_info=True)
    return _ready


def on_card(model) -> bool:  # noqa: ANN001
    return getattr(getattr(model, "model", None), "device", "cpu") == "cuda"


def load(size: str, spare: str, threads: int = 0):  # noqa: ANN201
    """`size` on the graphics card, or `spare` on the processor if that can't work."""
    import numpy as np

    light_import()
    from faster_whisper import WhisperModel

    if enable():
        try:
            model = WhisperModel(size, device="cuda", compute_type="float16")
            # Missing files only show when it runs, and the first run is the slow one.
            list(model.transcribe(np.zeros(16000, np.float32), language="en")[0])
            log.info("Speech model %s is on the graphics card", size)
            return model
        except Exception as exc:
            log.warning("Speech on the graphics card failed (%s); using %s", exc, spare)
    return WhisperModel(spare, device="cpu", compute_type="int8", cpu_threads=threads)
