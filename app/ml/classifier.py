"""Inferensi TFLite lokal untuk cek kesegaran buah/sayur, jenis makanan, dan estimasi kalori."""

from __future__ import annotations

import csv
import io
import json
import logging
import re
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

logger = logging.getLogger(__name__)

ML_DIR = Path(__file__).resolve().parent
INPUT_SIZE = (224, 224)
CONFIDENCE_THRESHOLD = 65.0

MODEL_FILES: dict[str, tuple[str, str]] = {
    "buah": ("segar.tflite", "label_segar.txt"),
    "makanan": ("makanan_habisin.tflite", "label_makanan_habisin.txt"),
    "makanan_habisin": ("makanan_habisin.tflite", "label_makanan_habisin.txt"),
    "makanan_indo": ("makanan_indo.tflite", "label_makanan_indo.txt"),
}
KALORI_MODEL_FILE = "kalori.tflite"
KALORI_META_FILE = "kalori_meta.json"
KALORI_CSV_FILE = "tabel_kalori_gabungan.csv"
YOLO_MODEL_FILE = "lauk_yolo.tflite"
YOLO_LABEL_FILE = "label_lauk_yolo.txt"
YOLO_INPUT_SIZE = (640, 640)
YOLO_CONF_THRESHOLD = 0.25
YOLO_IOU_THRESHOLD = 0.45
YOLO_MAX_ITEMS = 4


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


@dataclass
class _LoadedYoloModel:
    interpreter: object
    labels: list[str]
    input_index: int
    output_index: int
    input_size: tuple[int, int]
    channels_first: bool
    lock: threading.Lock


_MODELS: dict[str, _LoadedModel] = {}
_KALORI_MODEL: _LoadedKaloriModel | None = None
_KALORI_TABLE: dict[str, dict[str, float]] | None = None
_YOLO_MODEL: _LoadedYoloModel | None = None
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


def get_yolo_model() -> _LoadedYoloModel:
    """Muat model deteksi lauk YOLO11n TFLite sekali saja dengan thread-safety."""
    global _YOLO_MODEL
    if _YOLO_MODEL is not None:
        return _YOLO_MODEL

    with _LOAD_LOCK:
        if _YOLO_MODEL is not None:
            return _YOLO_MODEL

        from ai_edge_litert.interpreter import Interpreter

        model_path = ML_DIR / YOLO_MODEL_FILE
        label_path = ML_DIR / YOLO_LABEL_FILE
        if not model_path.is_file():
            raise FileNotFoundError(f"Berkas model tidak ditemukan: {YOLO_MODEL_FILE}")

        labels = _read_labels(label_path)
        interpreter = Interpreter(model_path=str(model_path))
        interpreter.allocate_tensors()
        input_details = interpreter.get_input_details()
        output_details = interpreter.get_output_details()
        in_shape = input_details[0]["shape"]
        channels_first = len(in_shape) == 4 and int(in_shape[1]) == 3 and int(in_shape[3]) != 3
        if channels_first:
            height, width = int(in_shape[2]), int(in_shape[3])
        elif len(in_shape) >= 3:
            height, width = int(in_shape[1]), int(in_shape[2])
        else:
            width, height = YOLO_INPUT_SIZE

        _YOLO_MODEL = _LoadedYoloModel(
            interpreter=interpreter,
            labels=labels,
            input_index=int(input_details[0]["index"]),
            output_index=int(output_details[0]["index"]),
            input_size=(width, height),
            channels_first=channels_first,
            lock=threading.Lock(),
        )
        return _YOLO_MODEL


def _display_label(label: str) -> str:
    """Sederhanakan nama varian tertentu untuk tampilan (mis. semua varian martabak -> Martabak)."""
    text = str(label or "").strip()
    if "martabak" in text.lower():
        return "Martabak"
    return text


def _format_lauk_name(raw: str) -> str:
    return _display_label(raw.replace("_", " ").strip().title())


def _nms(boxes: np.ndarray, scores: np.ndarray, iou_threshold: float) -> list[int]:
    """Non-Maximum Suppression sederhana berbasis NumPy."""
    if boxes.size == 0:
        return []
    x1, y1, x2, y2 = boxes[:, 0], boxes[:, 1], boxes[:, 2], boxes[:, 3]
    areas = np.maximum(0.0, x2 - x1) * np.maximum(0.0, y2 - y1)
    order = scores.argsort()[::-1]
    keep: list[int] = []
    while order.size > 0:
        i = int(order[0])
        keep.append(i)
        if order.size == 1:
            break
        xx1 = np.maximum(x1[i], x1[order[1:]])
        yy1 = np.maximum(y1[i], y1[order[1:]])
        xx2 = np.minimum(x2[i], x2[order[1:]])
        yy2 = np.minimum(y2[i], y2[order[1:]])
        inter = np.maximum(0.0, xx2 - xx1) * np.maximum(0.0, yy2 - yy1)
        union = areas[i] + areas[order[1:]] - inter + 1e-6
        iou = inter / union
        order = order[1:][iou <= iou_threshold]
    return keep


def _letterbox(img: Image.Image, target_size: tuple[int, int]) -> Image.Image:
    """Resize menjaga rasio asli + padding abu-abu (114, 114, 114) sesuai standar Ultralytics YOLO."""
    tw, th = target_size
    iw, ih = img.size
    if iw == 0 or ih == 0:
        return img.resize((tw, th), Image.Resampling.BILINEAR)
    scale = min(tw / iw, th / ih)
    nw, nh = max(1, round(iw * scale)), max(1, round(ih * scale))
    resized = img.resize((nw, nh), Image.Resampling.BILINEAR)
    canvas = Image.new("RGB", (tw, th), (114, 114, 114))
    canvas.paste(resized, ((tw - nw) // 2, (th - nh) // 2))
    return canvas


def detect_lauk_with_scores(raw_bytes: bytes) -> list[tuple[str, float]]:
    """Deteksi komponen lauk/isi di dalam satu piring memakai YOLO11s TFLite (beserta skor)."""
    model = get_yolo_model()
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img = ImageOps.exif_transpose(img).convert("RGB")
            img = _letterbox(img, model.input_size)
            arr = np.asarray(img, dtype=np.float32) / 255.0
            if model.channels_first:
                arr = np.transpose(arr, (2, 0, 1))
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise InvalidImageError("File gambar rusak atau tidak dapat dibaca") from exc

    tensor = np.expand_dims(arr, axis=0)
    with model.lock:
        model.interpreter.set_tensor(model.input_index, tensor)
        model.interpreter.invoke()
        output = model.interpreter.get_tensor(model.output_index)

    preds = np.squeeze(np.asarray(output, dtype=np.float32))
    if preds.ndim != 2:
        return []

    num_classes = len(model.labels)
    expected = 4 + num_classes
    if preds.shape[0] == expected:
        preds = preds.T
    elif preds.shape[1] != expected:
        return []

    boxes_xywh = preds[:, :4]
    class_scores = preds[:, 4:]
    # Hanya terapkan sigmoid bila output benar-benar logit mentah (negatif atau > 1.05),
    # bukan probabilitas float32 yang sedikit lewat 1.0 akibat pembulatan XNNPACK.
    if class_scores.size and (float(np.min(class_scores)) < -0.01 or float(np.max(class_scores)) > 1.05):
        class_scores = 1.0 / (1.0 + np.exp(-np.clip(class_scores, -20.0, 20.0)))
    class_ids = np.argmax(class_scores, axis=1)
    max_scores = class_scores[np.arange(class_scores.shape[0]), class_ids]

    valid_boxes = (boxes_xywh[:, 2] > 0.0) & (boxes_xywh[:, 3] > 0.0)
    per_class_max = np.max(class_scores, axis=0)
    top_ids = np.argsort(per_class_max)[::-1][:5]
    top_preview = [(model.labels[int(i)], round(float(per_class_max[int(i)]), 3)) for i in top_ids]
    logger.info("YOLO top5 scores: %s (threshold=%.2f)", top_preview, YOLO_CONF_THRESHOLD)
    mask = valid_boxes & (max_scores >= YOLO_CONF_THRESHOLD)
    if not np.any(mask):
        return []

    boxes_xywh = boxes_xywh[mask]
    scores = max_scores[mask]
    class_ids = class_ids[mask]

    cx, cy, w, h = boxes_xywh[:, 0], boxes_xywh[:, 1], boxes_xywh[:, 2], boxes_xywh[:, 3]
    boxes_xyxy = np.stack([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], axis=1)

    # Class-aware NMS: kotak dari kelas berbeda (mis. lauk di atas nasi) tidak saling menghapus.
    keep: list[int] = []
    for cid in np.unique(class_ids):
        cls_idx = np.where(class_ids == cid)[0]
        kept_local = _nms(boxes_xyxy[cls_idx], scores[cls_idx], YOLO_IOU_THRESHOLD)
        keep.extend(int(cls_idx[k]) for k in kept_local)

    found_scores: dict[str, float] = {}
    for idx in keep:
        cid = int(class_ids[idx])
        if 0 <= cid < num_classes:
            name = _format_lauk_name(model.labels[cid])
            score = float(scores[idx])
            if name not in found_scores or score > found_scores[name]:
                found_scores[name] = score

    return sorted(found_scores.items(), key=lambda item: item[1], reverse=True)[:YOLO_MAX_ITEMS]


def detect_lauk(raw_bytes: bytes) -> list[str]:
    """Deteksi daftar nama komponen lauk/isi piring."""
    return [name for name, _ in detect_lauk_with_scores(raw_bytes)]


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
    """Perbaiki orientasi EXIF, konversi RGB, resize 224x224 (BILINEAR, sesuai Keras), float32 0-255 tanpa normalisasi."""
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img = ImageOps.exif_transpose(img).convert("RGB")
            img = img.resize(INPUT_SIZE, Image.Resampling.BILINEAR)
            arr = np.asarray(img, dtype=np.float32)
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise InvalidImageError("File gambar rusak atau tidak dapat dibaca") from exc

    return np.expand_dims(arr, axis=0)


def preprocess_tta_images(raw_bytes: bytes) -> list[np.ndarray]:
    """Bangun 2 variasi gambar tanpa crop (sesuai spesifikasi Keras): full dan flip horizontal."""
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img = ImageOps.exif_transpose(img).convert("RGB")
            full = img.resize(INPUT_SIZE, Image.Resampling.BILINEAR)
            flipped = ImageOps.mirror(full)

            return [
                np.expand_dims(np.asarray(view, dtype=np.float32), axis=0)
                for view in (full, flipped)
            ]
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise InvalidImageError("File gambar rusak atau tidak dapat dibaca") from exc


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


def build_message(
    jenis: str,
    label: str,
    yakin: bool,
    nutrisi: dict | None = None,
    komponen: list[str] | None = None,
) -> str:
    """Susun pesan ramah pengguna tanpa klaim 'aman dimakan' dan tanpa simbol Markdown."""
    if jenis == "kalori" and nutrisi:
        return (
            f"Perkiraan nutrisi ({nutrisi.get('satuan', 'per 100g')}): "
            f"{nutrisi.get('calories', 0)} kkal, protein {nutrisi.get('protein', 0)} g, "
            f"lemak {nutrisi.get('fat', 0)} g, karbohidrat {nutrisi.get('carbs', 0)} g. "
            "Hasil hanya perkiraan visual, bukan pengganti label gizi."
        )

    catatan = "Hasil ini hanya perkiraan visual; silakan periksa kondisi makanan secara langsung."
    info_komponen = f" Isi piring terdeteksi: {', '.join(komponen)}." if komponen else ""
    if not yakin:
        if komponen:
            return f"Nama menu belum pasti, tetapi isi piring yang terlihat: {', '.join(komponen)}. {catatan}"
        return f"Keyakinan rendah. Silakan foto ulang atau isi manual. {catatan}"

    if jenis == "buah":
        tampilan = "Tampak segar" if label.lower() == "segar" else "Tampak kurang segar"
        return f"{tampilan}. {catatan}"

    return f"Terdeteksi kemungkinan {label}.{info_komponen} {catatan}"


def _run_classifier_probs(jenis: str, tensors: list[np.ndarray]) -> tuple[list[str], np.ndarray]:
    """Jalankan satu model pada beberapa tensor TTA dan kembalikan (labels, rata_rata_probabilitas)."""
    model = get_model(jenis)
    runs: list[np.ndarray] = []
    with model.lock:
        for tensor in tensors:
            model.interpreter.set_tensor(model.input_index, tensor)
            model.interpreter.invoke()
            output = model.interpreter.get_tensor(model.output_index)
            probs = np.asarray(output, dtype=np.float64).reshape(-1)
            if probs.size != len(model.labels):
                raise RuntimeError("Ukuran output model tidak cocok dengan daftar label")
            if probs.size and (float(np.min(probs)) < -0.01 or float(np.max(probs)) > 1.05):
                shifted = probs - np.max(probs)
                exp_vals = np.exp(shifted)
                probs = exp_vals / np.sum(exp_vals)
            runs.append(probs)
    return model.labels, np.mean(runs, axis=0)


def _merge_ensemble(
    primary_labels: list[str],
    primary_probs: np.ndarray,
    secondary_labels: list[str],
    secondary_probs: np.ndarray,
) -> tuple[str, float]:
    """Gabungkan dua model berdasarkan label ternormalisasi tanpa menurunkan skor model yang yakin.

    Jika label ada di kedua model, ambil skor tertinggi lalu tambah bonus konsensus kecil
    (15% dari skor yang lebih rendah, dibatasi maks. 1.0).
    """
    primary_map: dict[str, tuple[str, float]] = {}
    for label, prob in zip(primary_labels, primary_probs):
        key = _normalize_key(label)
        if key and (key not in primary_map or float(prob) > primary_map[key][1]):
            primary_map[key] = (label, float(prob))

    secondary_map: dict[str, tuple[str, float]] = {}
    for label, prob in zip(secondary_labels, secondary_probs):
        key = _normalize_key(label)
        if key and (key not in secondary_map or float(prob) > secondary_map[key][1]):
            secondary_map[key] = (label, float(prob))

    best_label = primary_labels[int(np.argmax(primary_probs))]
    best_score = -1.0
    for key in set(primary_map) | set(secondary_map):
        if key in primary_map and key in secondary_map:
            p1, p2 = primary_map[key][1], secondary_map[key][1]
            score = min(1.0, max(p1, p2) + 0.15 * min(p1, p2))
            display = primary_map[key][0]
        elif key in primary_map:
            score = primary_map[key][1]
            display = primary_map[key][0]
        else:
            score = secondary_map[key][1]
            display = secondary_map[key][0]

        if score > best_score:
            best_score = score
            best_label = display

    keyakinan = round(max(0.0, min(100.0, best_score * 100.0)), 1)
    return best_label, keyakinan


def classify_photo(jenis: str, raw_bytes: bytes) -> dict:
    """Jalankan inferensi foto thread-safe dengan LANCZOS + TTA + soft-voting ensemble."""
    if jenis == "kalori":
        tensor = preprocess_image(raw_bytes)
        nutrisi = estimate_calories(raw_bytes, tensor=tensor)
        return {
            "jenis": "kalori",
            "label": "Estimasi nutrisi",
            "keyakinan": 0.0,
            "yakin": True,
            "pesan": build_message("kalori", "Estimasi nutrisi", True, nutrisi),
            "nutrisi": nutrisi,
        }

    tta_tensors = preprocess_tta_images(raw_bytes)
    labels, probs = _run_classifier_probs(jenis, tta_tensors)

    if jenis == "makanan":
        try:
            indo_labels, indo_probs = _run_classifier_probs("makanan_indo", tta_tensors)
            label, keyakinan = _merge_ensemble(labels, probs, indo_labels, indo_probs)
        except Exception:
            best_idx = int(np.argmax(probs))
            label = labels[best_idx]
            keyakinan = round(max(0.0, min(100.0, float(probs[best_idx]) * 100.0)), 1)
    else:
        best_idx = int(np.argmax(probs))
        label = labels[best_idx]
        keyakinan = round(max(0.0, min(100.0, float(probs[best_idx]) * 100.0)), 1)

    yakin = keyakinan >= CONFIDENCE_THRESHOLD

    nutrisi = None
    komponen: list[str] = []
    if jenis in {"makanan", "makanan_habisin", "makanan_indo"}:
        yolo_hits: list[tuple[str, float]] = []
        try:
            yolo_hits = detect_lauk_with_scores(raw_bytes)
            komponen = [name for name, _ in yolo_hits]
        except Exception:
            logger.exception("Gagal menjalankan detect_lauk YOLO")
            komponen = []

        # Jika klasifikasi utama belum yakin (< 65%) tetapi YOLO sangat yakin (>= 55%),
        # pakai hasil YOLO sebagai label utama agar label, nutrisi, dan pencarian konsisten.
        if not yakin and yolo_hits and yolo_hits[0][1] >= 0.55:
            label = yolo_hits[0][0]
            keyakinan = round(yolo_hits[0][1] * 100.0, 1)
            yakin = keyakinan >= CONFIDENCE_THRESHOLD

        try:
            nutrisi = lookup_nutrition(label) or estimate_calories(raw_bytes, tensor=tta_tensors[0])
        except Exception:
            nutrisi = None

    display_label = _display_label(label)

    return {
        "jenis": jenis,
        "label": display_label,
        "keyakinan": keyakinan,
        "yakin": yakin,
        "pesan": build_message(jenis, display_label, yakin, nutrisi, komponen),
        "nutrisi": nutrisi,
        "komponen": komponen,
    }
