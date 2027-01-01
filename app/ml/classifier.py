"""Inferensi TFLite lokal untuk cek kesegaran buah/sayur dan jenis makanan."""

from __future__ import annotations

import io
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

ML_DIR = Path(__file__).resolve().parent
INPUT_SIZE = (224, 224)
CONFIDENCE_THRESHOLD = 70.0

MODEL_FILES: dict[str, tuple[str, str]] = {
    "buah": ("segar.tflite", "label_segar.txt"),
    "makanan": ("makanan.tflite", "label_makanan.txt"),
}


class InvalidImageError(ValueError):
    """Dilempar saat berkas gambar tidak dapat dibaca atau rusak."""


@dataclass
class _LoadedModel:
    interpreter: object
    labels: list[str]
    input_index: int
    output_index: int
    output_size: int
    lock: threading.Lock


_MODELS: dict[str, _LoadedModel] = {}
_LOAD_LOCK = threading.Lock()


def _read_labels(path: Path) -> list[str]:
    if not path.is_file():
        raise FileNotFoundError(f"Berkas label tidak ditemukan: {path.name}")
    labels = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not labels:
        raise ValueError(f"Berkas label kosong: {path.name}")
    return labels


def get_model(jenis: str) -> _LoadedModel:
    """Muat model TFLite sekali saja (singleton per jenis) dengan thread-safety."""
    if jenis not in MODEL_FILES:
        raise ValueError("Jenis harus 'buah' atau 'makanan'")

    cached = _MODELS.get(jenis)
    if cached is not None:
        return cached

    with _LOAD_LOCK:
        cached = _MODELS.get(jenis)
        if cached is not None:
            return cached

        from ai_edge_litert.interpreter import Interpreter

        model_name, label_name = MODEL_FILES[jenis]
        model_path = ML_DIR / model_name
        label_path = ML_DIR / label_name
        if not model_path.is_file():
            raise FileNotFoundError(f"Berkas model tidak ditemukan: {model_name}")

        labels = _read_labels(label_path)
        interpreter = Interpreter(model_path=str(model_path))
        interpreter.allocate_tensors()

        input_details = interpreter.get_input_details()
        output_details = interpreter.get_output_details()
        output_shape = output_details[0]["shape"]
        output_size = int(np.prod(output_shape))
        if output_size != len(labels):
            raise RuntimeError(
                f"Jumlah output model {jenis} ({output_size}) tidak sama dengan jumlah label ({len(labels)})"
            )

        entry = _LoadedModel(
            interpreter=interpreter,
            labels=labels,
            input_index=int(input_details[0]["index"]),
            output_index=int(output_details[0]["index"]),
            output_size=output_size,
            lock=threading.Lock(),
        )
        _MODELS[jenis] = entry
        return entry


def preprocess_image(raw_bytes: bytes) -> np.ndarray:
    """Perbaiki orientasi EXIF, konversi RGB, resize 224x224 tanpa crop, float32 0-255 tanpa normalisasi."""
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img = ImageOps.exif_transpose(img)
            img = img.convert("RGB")
            img = img.resize(INPUT_SIZE)
            arr = np.asarray(img, dtype=np.float32)
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise InvalidImageError("File gambar rusak atau tidak dapat dibaca") from exc

    return np.expand_dims(arr, axis=0)


def build_message(jenis: str, label: str, yakin: bool) -> str:
    """Susun pesan ramah pengguna tanpa klaim 'aman dimakan'."""
    catatan = "Hasil ini hanya saran; penjual tetap dapat mengubah kategori."
    if not yakin:
        return f"Keyakinan rendah. Silakan foto ulang atau isi manual. {catatan}"

    if jenis == "buah":
        tampilan = "Tampak segar" if label.lower() == "segar" else "Tampak kurang segar"
        return f"{tampilan}. {catatan}"

    return f"Terdeteksi kemungkinan {label}. {catatan}"


def classify_photo(jenis: str, raw_bytes: bytes) -> dict:
    """Jalankan inferensi foto secara thread-safe dan kembalikan hasil klasifikasi."""
    model = get_model(jenis)
    tensor = preprocess_image(raw_bytes)

    with model.lock:
        model.interpreter.set_tensor(model.input_index, tensor)
        model.interpreter.invoke()
        output = model.interpreter.get_tensor(model.output_index)

    probs = np.asarray(output, dtype=np.float64).reshape(-1)
    if probs.size != len(model.labels):
        raise RuntimeError("Ukuran output model tidak cocok dengan daftar label")

    best_idx = int(np.argmax(probs))
    label = model.labels[best_idx]
    score = float(probs[best_idx])
    keyakinan = round(max(0.0, min(100.0, score * 100.0)), 1)
    yakin = keyakinan >= CONFIDENCE_THRESHOLD

    return {
        "jenis": jenis,
        "label": label,
        "keyakinan": keyakinan,
        "yakin": yakin,
        "pesan": build_message(jenis, label, yakin),
    }
