"""Inferensi TFLite lokal untuk cek kesegaran buah/sayur, jenis makanan, dan estimasi kalori."""

from __future__ import annotations

import csv
import io
import json
import re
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
    "makanan": ("makanan_habisin.tflite", "label_makanan_habisin.txt"),
    "makanan_habisin": ("makanan_habisin.tflite", "label_makanan_habisin.txt"),
    "makanan_indo": ("makanan_indo.tflite", "label_makanan_indo.txt"),
}
KALORI_MODEL_FILE = "kalori.tflite"
KALORI_META_FILE = "kalori_meta.json"
KALORI_CSV_FILE = "tabel_kalori_gabungan.csv"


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


@dataclass
class _LoadedKaloriModel:
    interpreter: object
    outputs: list[str]
    target_scale: list[float]
    unit: str
    input_index: int
    output_index: int
    lock: threading.Lock


_MODELS: dict[str, _LoadedModel] = {}
_KALORI_MODEL: _LoadedKaloriModel | None = None
_KALORI_TABLE: dict[str, dict[str, float]] | None = None
_LOAD_LOCK = threading.Lock()


def _normalize_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


def _read_labels(path: Path) -> list[str]:
    if not path.is_file():
        raise FileNotFoundError(f"Berkas label tidak ditemukan: {path.name}")
    labels = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not labels:
        raise ValueError(f"Berkas label kosong: {path.name}")
    return labels


def get_model(jenis: str) -> _LoadedModel:
    """Muat model klasifikasi TFLite sekali saja (singleton per jenis) dengan thread-safety."""
    if jenis not in MODEL_FILES:
        raise ValueError("Jenis harus 'buah', 'makanan', atau 'makanan_indo'")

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


def get_kalori_model() -> _LoadedKaloriModel:
    """Muat model regresi kalori sekali saja dengan thread-safety."""
    global _KALORI_MODEL
    if _KALORI_MODEL is not None:
        return _KALORI_MODEL

    with _LOAD_LOCK:
        if _KALORI_MODEL is not None:
            return _KALORI_MODEL

        from ai_edge_litert.interpreter import Interpreter

        model_path = ML_DIR / KALORI_MODEL_FILE
        meta_path = ML_DIR / KALORI_META_FILE
        if not model_path.is_file():
            raise FileNotFoundError(f"Berkas model tidak ditemukan: {KALORI_MODEL_FILE}")
        if not meta_path.is_file():
            raise FileNotFoundError(f"Berkas metadata tidak ditemukan: {KALORI_META_FILE}")

        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        outputs = [str(x) for x in meta.get("outputs", ["calories", "protein", "fat", "carbs"])]
        target_scale = [float(x) for x in meta.get("target_scale", [500.0, 50.0, 50.0, 100.0])]
        unit = str(meta.get("unit", "per 100g"))

        interpreter = Interpreter(model_path=str(model_path))
        interpreter.allocate_tensors()
        input_details = interpreter.get_input_details()
        output_details = interpreter.get_output_details()
        output_size = int(np.prod(output_details[0]["shape"]))
        if output_size != len(outputs) or len(target_scale) != len(outputs):
            raise RuntimeError(
                f"Jumlah output model kalori ({output_size}) tidak cocok dengan metadata ({len(outputs)})"
            )

        _KALORI_MODEL = _LoadedKaloriModel(
            interpreter=interpreter,
            outputs=outputs,
            target_scale=target_scale,
            unit=unit,
            input_index=int(input_details[0]["index"]),
            output_index=int(output_details[0]["index"]),
            lock=threading.Lock(),
        )
        return _KALORI_MODEL


def get_kalori_table() -> dict[str, dict[str, float]]:
    """Muat tabel lookup kalori CSV sekali saja ke memori."""
    global _KALORI_TABLE
    if _KALORI_TABLE is not None:
        return _KALORI_TABLE

    with _LOAD_LOCK:
        if _KALORI_TABLE is not None:
            return _KALORI_TABLE

        csv_path = ML_DIR / KALORI_CSV_FILE
        table: dict[str, dict[str, float]] = {}
        if csv_path.is_file():
            with csv_path.open("r", encoding="utf-8", errors="ignore", newline="") as handle:
                reader = csv.DictReader(handle)
                for row in reader:
                    key = _normalize_key(row.get("key", ""))
                    if not key or key in table:
                        continue
                    try:
                        table[key] = {
                            "calories": round(max(0.0, float(row.get("calories") or 0.0)), 1),
                            "protein": round(max(0.0, float(row.get("protein") or 0.0)), 1),
                            "fat": round(max(0.0, float(row.get("fat") or 0.0)), 1),
                            "carbs": round(max(0.0, float(row.get("carbs") or 0.0)), 1),
                        }
                    except ValueError:
                        continue
        _KALORI_TABLE = table
        return _KALORI_TABLE


def lookup_nutrition(label: str) -> dict | None:
    """Cari nutrisi per 100g dari tabel kalori CSV berdasarkan nama makanan."""
    key = _normalize_key(label)
    if not key:
        return None
    row = get_kalori_table().get(key)
    if not row:
        return None
    return {**row, "satuan": "per 100g", "sumber": "tabel_kalori"}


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


def estimate_calories(raw_bytes: bytes, tensor: np.ndarray | None = None) -> dict:
    """Estimasi kalori, protein, lemak, dan karbohidrat per 100g langsung dari foto."""
    model = get_kalori_model()
    data = tensor if tensor is not None else preprocess_image(raw_bytes)

    with model.lock:
        model.interpreter.set_tensor(model.input_index, data)
        model.interpreter.invoke()
        output = model.interpreter.get_tensor(model.output_index)

    raw_values = np.asarray(output, dtype=np.float64).reshape(-1)
    if raw_values.size != len(model.outputs):
        raise RuntimeError("Ukuran output model kalori tidak cocok dengan metadata")

    result: dict = {}
    for name, value, scale in zip(model.outputs, raw_values, model.target_scale):
        result[name] = round(max(0.0, float(value) * scale), 1)
    result["satuan"] = model.unit
    result["sumber"] = "model_foto"
    return result


def build_message(jenis: str, label: str, yakin: bool, nutrisi: dict | None = None) -> str:
    """Susun pesan ramah pengguna tanpa klaim 'aman dimakan'."""
    if jenis == "kalori" and nutrisi:
        return (
            f"Perkiraan nutrisi ({nutrisi.get('satuan', 'per 100g')}): "
            f"{nutrisi.get('calories', 0)} kkal, protein {nutrisi.get('protein', 0)} g, "
            f"lemak {nutrisi.get('fat', 0)} g, karbohidrat {nutrisi.get('carbs', 0)} g. "
            "Hasil hanya perkiraan visual, bukan pengganti label gizi."
        )

    catatan = "Hasil ini hanya saran; penjual tetap dapat mengubah kategori."
    if not yakin:
        return f"Keyakinan rendah. Silakan foto ulang atau isi manual. {catatan}"

    if jenis == "buah":
        tampilan = "Tampak segar" if label.lower() == "segar" else "Tampak kurang segar"
        return f"{tampilan}. {catatan}"

    return f"Terdeteksi kemungkinan {label}. {catatan}"


def _run_classifier(jenis: str, tensor: np.ndarray) -> tuple[str, float]:
    """Jalankan satu model klasifikasi dan kembalikan (label_terbaik, keyakinan_persen)."""
    model = get_model(jenis)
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
    return label, keyakinan


def classify_photo(jenis: str, raw_bytes: bytes) -> dict:
    """Jalankan inferensi foto secara thread-safe untuk buah, makanan, makanan_indo, atau kalori."""
    tensor = preprocess_image(raw_bytes)

    if jenis == "kalori":
        nutrisi = estimate_calories(raw_bytes, tensor=tensor)
        return {
            "jenis": "kalori",
            "label": "Estimasi nutrisi",
            "keyakinan": 0.0,
            "yakin": True,
            "pesan": build_message("kalori", "Estimasi nutrisi", True, nutrisi),
            "nutrisi": nutrisi,
        }

    label, keyakinan = _run_classifier(jenis, tensor)

    # Untuk mode 'makanan', bandingkan model utama makanan_habisin (692 menu) dengan
    # makanan_indo (109 menu) lalu pilih prediksi dengan keyakinan tertinggi.
    if jenis == "makanan":
        try:
            indo_label, indo_keyakinan = _run_classifier("makanan_indo", tensor)
            if indo_keyakinan > keyakinan:
                label, keyakinan = indo_label, indo_keyakinan
        except Exception:
            pass

    yakin = keyakinan >= CONFIDENCE_THRESHOLD

    nutrisi = None
    if jenis in {"makanan", "makanan_habisin", "makanan_indo"}:
        try:
            nutrisi = lookup_nutrition(label) or estimate_calories(raw_bytes, tensor=tensor)
        except Exception:
            nutrisi = None

    return {
        "jenis": jenis,
        "label": label,
        "keyakinan": keyakinan,
        "yakin": yakin,
        "pesan": build_message(jenis, label, yakin, nutrisi),
        "nutrisi": nutrisi,
    }
