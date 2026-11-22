r"""
finetune_gru.py
===============
Fine tuning model GRU pretrained (Ulfa, 2026) dengan data pasien stroke (Subbab 3.3.5).

  - Model sumber: model/GRU/311025_GRU_3.keras (GRU 128 -> GRU 64 -> GRU 32 -> Dense 64 -> Dense 32
    -> Dense 4 softmax, dengan Dropout). Dua GRU awal (128, 64) DIBEKUKAN; GRU 32 dan semua
    Dense dilatih. Lapisan dibekukan berdasarkan urutan lapisan GRU di model, lalu diverifikasi.
  - Data: data/dataset/records.csv + split.json. HANYA kelompok train dan val yang dimuat;
    data test tidak pernah dibaca oleh skrip ini (tidak dipakai untuk memilih model).
  - Augmentasi (Subbab 2.6.3, nilai Ulfa 2026) HANYA pada data train, diterapkan pada
    landmark mentah SEBELUM normalisasi, lalu 76 fitur dihitung ulang dengan
    gesture_pipeline.engineer_features: jitter (noise Gaussian, sigma 0,005), scaling
    (faktor acak 0,85-1,15 terhadap wrist), rotasi 2D (sudut acak -15..15 derajat pada bidang
    x-y terhadap wrist).
  - Augmentasi cermin kiri-kanan (hanya train, default aktif, matikan dengan --no-mirror): setiap
    record train ditambah versi cerminnya (x dicerminkan terhadap wrist, label tetap), lalu 76
    fitur dihitung ulang. Dipakai karena sisi paretik pasien bercampur (kiri dan kanan) dan
    jumlah pasien kecil. Cermin tangan menjadi tangan sisi lain pada tampilan yang sama; ini
    pendekatan, bukan pengganti data pasien sisi tersebut. Sudut jari tidak berubah.
  - Pemilihan model: akurasi validasi terbaik (ModelCheckpoint, Subbab 3.3.5).

Keputusan implementasi (tidak disebut proposal, dicatat di run_config.json):
  - mode augmentasi default "replace": setiap record train diganti satu versi teraugmentasi
    (mengikuti Sulistio, 2025). Pilihan lain "append" (asli + salinan teraugmentasi).
  - Adam lr 1e-4, batch 32, maks 100 epoch, early stopping patience 20 pada val_accuracy
    (restore bobot terbaik), seed 42.
  Catatan metodologis: scaling seragam terhadap wrist hampir tidak berpengaruh setelah
  normalisasi Pers. 2.1-2.3 (dibagi jarak maksimum), kecuali melalui interaksinya dengan jitter.

Jalankan dari folder akar proyek (atau lewat aplikasi data):
    python code\finetune_gru.py
    python code\finetune_gru.py --epochs 150 --lr 5e-5 --aug-mode append --aug-copies 2
"""

import argparse
import csv
import hashlib
import json
import os
import platform
import sys
from datetime import datetime

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dataset_builder as db  # noqa: E402
from gesture_pipeline import GESTURE_LABELS, engineer_features  # noqa: E402

SOURCE_MODEL = "model/GRU/311025_GRU_3.keras"
DATASET_DIR = "data/dataset"
OUT_ROOT = "model/finetune"
AUG = {"jitter_sigma": 0.005, "scale_range": 0.15, "rotation_deg": 15.0}
DEFAULTS = {"lr": 1e-4, "batch_size": 32, "epochs": 100, "patience": 20, "seed": 42,
            "aug_mode": "replace", "aug_copies": 1, "freeze_gru": 2, "mirror": True}


# ----------------------------------------------------------------------------
# Augmentasi (numpy, dapat diuji tanpa TensorFlow)
# ----------------------------------------------------------------------------
def augment_landmarks(lm, rng, jitter_sigma=AUG["jitter_sigma"], scale_range=AUG["scale_range"],
                      rotation_deg=AUG["rotation_deg"]):
    """
    lm: (N, 21, 3) landmark mentah MediaPipe. Urutan: scaling -> rotasi 2D -> jitter.
    Scaling dan rotasi terhadap wrist (landmark 0). Mengembalikan array baru.
    """
    lm = np.asarray(lm, dtype=float)
    n = lm.shape[0]
    wrist = lm[:, :1, :]
    rel = lm - wrist
    s = rng.uniform(1 - scale_range, 1 + scale_range, size=(n, 1, 1))
    rel = rel * s
    th = np.deg2rad(rng.uniform(-rotation_deg, rotation_deg, size=n))
    c, si = np.cos(th)[:, None], np.sin(th)[:, None]
    x, y = rel[:, :, 0].copy(), rel[:, :, 1].copy()
    rel[:, :, 0] = c * x - si * y
    rel[:, :, 1] = si * x + c * y
    out = rel + wrist
    out = out + rng.normal(0.0, jitter_sigma, size=out.shape)
    return out


def mirror_landmarks(lm):
    """Cerminkan landmark kiri-kanan: x -> 2*x_wrist - x. y dan z tetap. Mengembalikan array baru."""
    lm = np.array(lm, dtype=float)
    lm[:, :, 0] = 2.0 * lm[:, :1, 0] - lm[:, :, 0]
    return lm


def features_from_landmarks(lm):
    return np.stack([engineer_features(h) for h in lm]).astype(np.float32)


def build_training_set(lm, x, y, rng, mode="replace", copies=1):
    """Data train teraugmentasi. mode 'replace' = hanya versi teraugmentasi; 'append' = asli + salinan."""
    if mode not in ("replace", "append", "none"):
        raise ValueError("aug_mode harus replace, append, atau none")
    if mode == "none":
        return x, y
    xs, ys = ([x], [y]) if mode == "append" else ([], [])
    for _ in range(max(1, copies)):
        xs.append(features_from_landmarks(augment_landmarks(lm, rng)))
        ys.append(y)
    return np.concatenate(xs), np.concatenate(ys)


def add_mirrored(lm, x, y):
    """Gabungkan data asli dengan versi cerminnya (label sama). Hanya untuk data train."""
    lm_m = mirror_landmarks(lm)
    return (np.concatenate([lm, lm_m]), np.concatenate([x, features_from_landmarks(lm_m)]),
            np.concatenate([y, y]))


def sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ----------------------------------------------------------------------------
# Model (TensorFlow / Keras)
# ----------------------------------------------------------------------------
def freeze_first_gru(model, n_freeze=2):
    """Bekukan n lapisan GRU pertama. Mengembalikan ringkasan lapisan (nama, kelas, unit, trainable)."""
    grus = [l for l in model.layers if l.__class__.__name__ == "GRU"]
    if len(grus) < n_freeze + 1:
        raise ValueError(f"Model hanya punya {len(grus)} lapisan GRU; tidak bisa membekukan {n_freeze}")
    for l in model.layers:
        l.trainable = True
    for l in grus[:n_freeze]:
        l.trainable = False
    return [{"name": l.name, "class": l.__class__.__name__, "units": getattr(l, "units", None),
             "trainable": bool(l.trainable), "params": int(l.count_params())} for l in model.layers]


def train(args, log=print):
    try:
        import tensorflow as tf
        import keras
    except ImportError:
        raise SystemExit("TensorFlow/Keras belum terpasang di Python ini. Pakai Python/venv yang sama dengan "
                         "game (yang bisa memuat model .keras).")

    ds_dir = args.dataset
    split = db.load_split(ds_dir)
    if not split:
        raise SystemExit("split.json belum ada. Bangun dataset dan simpan pembagian pasien dulu.")
    records = db.load_records(ds_dir)
    problems = db.validate_split(split, sorted({r["participant"] for r in records}))
    if problems:
        raise SystemExit("split.json tidak valid: " + "; ".join(problems))
    g = split["groups"]
    lm_tr, x_tr, y_tr, _ = db.arrays_for(records, g["train"])
    _, x_va, y_va, _ = db.arrays_for(records, g["val"])          # test sengaja TIDAK dimuat
    if len(x_tr) == 0 or len(x_va) == 0:
        raise SystemExit("Data train atau val kosong.")

    np.random.seed(args.seed)
    tf.random.set_seed(args.seed)
    keras.utils.set_random_seed(args.seed)
    rng = np.random.default_rng(args.seed)
    use_mirror = bool(getattr(args, "mirror", DEFAULTS["mirror"]))
    n_train_orig = len(x_tr)
    if use_mirror:                                   # hanya train; val tidak diubah
        lm_tr, x_tr, y_tr = add_mirrored(lm_tr, x_tr, y_tr)
    x_fit, y_fit = build_training_set(lm_tr, x_tr, y_tr, rng, args.aug_mode, args.aug_copies)

    run_id = datetime.now().strftime("FT_%Y%m%d_%H%M%S")
    out = os.path.join(args.out, run_id)
    os.makedirs(out)
    log(f"[INFO] Run {run_id} -> {out}")
    log(f"[INFO] train: {len(g['train'])} pasien, {n_train_orig} record asli"
        f"{' + cermin' if use_mirror else ''} -> {len(x_fit)} record latih "
        f"(augmentasi {args.aug_mode}); val: {len(g['val'])} pasien, {len(x_va)} record")

    model = keras.models.load_model(args.source)
    if tuple(model.input_shape[1:]) != (1, 76) or model.output_shape[-1] != len(GESTURE_LABELS):
        raise SystemExit(f"Bentuk model tidak sesuai: {model.input_shape} -> {model.output_shape}")
    layers = freeze_first_gru(model, args.freeze_gru)
    model.compile(optimizer=keras.optimizers.Adam(learning_rate=args.lr),
                  loss="categorical_crossentropy", metrics=["accuracy"])
    n_train = int(sum(np.prod(w.shape) for w in model.trainable_weights))
    n_frozen = int(sum(np.prod(w.shape) for w in model.non_trainable_weights))
    for L in layers:
        log(f"   {L['class']:8s} {L['name']:20s} unit={L['units']}  {'DILATIH' if L['trainable'] else 'beku'}")
    log(f"[INFO] parameter dilatih {n_train}, dibekukan {n_frozen}")

    # akurasi validasi model sumber sebelum fine tuning (titik awal kurva)
    base_val = model.evaluate(x_va.reshape(-1, 1, 76), keras.utils.to_categorical(y_va, 4), verbose=0)
    log(f"[INFO] val sebelum fine tuning: loss {base_val[0]:.4f}, accuracy {base_val[1]:.4f}")

    best_path = os.path.join(out, "gru_ft.keras")
    hist_path = os.path.join(out, "history.csv")

    class LogCb(keras.callbacks.Callback):
        def on_epoch_end(self, epoch, logs=None):
            logs = logs or {}
            log(f"epoch {epoch + 1:3d}  loss {logs.get('loss', 0):.4f}  acc {logs.get('accuracy', 0):.4f}  "
                f"val_loss {logs.get('val_loss', 0):.4f}  val_acc {logs.get('val_accuracy', 0):.4f}")

    cbs = [
        keras.callbacks.ModelCheckpoint(best_path, monitor="val_accuracy", mode="max", save_best_only=True),
        keras.callbacks.EarlyStopping(monitor="val_accuracy", mode="max", patience=args.patience,
                                      restore_best_weights=True),
        keras.callbacks.CSVLogger(hist_path),
        LogCb(),
    ]
    hist = model.fit(x_fit.reshape(-1, 1, 76), keras.utils.to_categorical(y_fit, 4),
                     validation_data=(x_va.reshape(-1, 1, 76), keras.utils.to_categorical(y_va, 4)),
                     epochs=args.epochs, batch_size=args.batch_size, shuffle=True, verbose=0, callbacks=cbs)
    va = hist.history["val_accuracy"]
    best_epoch = int(np.argmax(va)) + 1

    cfg = {
        "run_id": run_id,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "source_model": args.source, "source_model_sha1": sha1(args.source),
        "dataset_dir": ds_dir, "dataset_info": _read_json(os.path.join(ds_dir, "dataset_info.json"),
                                                          keep=("dataset_version", "created_at", "n_records")),
        "split": split,
        "data": {"train_patients": len(g["train"]), "train_records": int(n_train_orig),
                 "train_records_after_aug": int(len(x_fit)), "val_patients": len(g["val"]),
                 "val_records": int(len(x_va)), "test_used": False},
        "augmentation": dict(AUG, mode=args.aug_mode, copies=args.aug_copies, applied_to="train saja", mirror=use_mirror,
                             order="scaling -> rotasi 2D (x-y) -> jitter, terhadap wrist, sebelum normalisasi"),
        "hyperparameters": {"optimizer": "Adam", "lr": args.lr, "batch_size": args.batch_size,
                            "max_epochs": args.epochs, "early_stopping_patience": args.patience,
                            "monitor": "val_accuracy", "seed": args.seed},
        "freeze": {"n_gru_frozen": args.freeze_gru, "layers": layers, "trainable_params": n_train,
                   "frozen_params": n_frozen},
        "result": {"epochs_run": len(va), "best_epoch": best_epoch, "best_val_accuracy": float(max(va)),
                   "val_accuracy_before": float(base_val[1]), "val_loss_before": float(base_val[0])},
        "environment": {"python": platform.python_version(), "tensorflow": tf.__version__,
                        "keras": keras.__version__, "platform": platform.platform()},
    }
    with open(os.path.join(out, "run_config.json"), "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    log(f"[SELESAI] epoch terbaik {best_epoch}, val_accuracy {max(va):.4f}. Model: {best_path}")
    log("[INFO] Evaluasi pada data test: jalankan evaluate_models.py (atau tombol Evaluasi di aplikasi).")
    return out


def _read_json(path, keep=None):
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    return {k: d.get(k) for k in keep} if keep else d


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Fine tuning GRU (Subbab 3.3.5)")
    p.add_argument("--source", default=SOURCE_MODEL)
    p.add_argument("--dataset", default=DATASET_DIR)
    p.add_argument("--out", default=OUT_ROOT)
    p.add_argument("--lr", type=float, default=DEFAULTS["lr"])
    p.add_argument("--batch-size", type=int, default=DEFAULTS["batch_size"])
    p.add_argument("--epochs", type=int, default=DEFAULTS["epochs"])
    p.add_argument("--patience", type=int, default=DEFAULTS["patience"])
    p.add_argument("--seed", type=int, default=DEFAULTS["seed"])
    p.add_argument("--aug-mode", default=DEFAULTS["aug_mode"], choices=["replace", "append", "none"])
    p.add_argument("--aug-copies", type=int, default=DEFAULTS["aug_copies"])
    p.add_argument("--freeze-gru", type=int, default=DEFAULTS["freeze_gru"])
    p.add_argument("--no-mirror", dest="mirror", action="store_false",
                   help="matikan augmentasi cermin kiri-kanan pada data train")
    p.set_defaults(mirror=DEFAULTS["mirror"])
    return p.parse_args(argv)


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)
    train(parse_args())
