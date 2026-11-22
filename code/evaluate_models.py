r"""
evaluate_models.py
==================
Evaluasi model GRU pretrained dan model hasil fine tuning pada data TEST yang sama
(Subbab 3.3.6): accuracy, precision, recall, F1 (weighted average, Pers. 2.21),
metrik per kelas, confusion matrix, dan akurasi per pasien.

Data test dibaca dari records.csv apa adanya (tanpa augmentasi). Hasil hanya dilaporkan;
tidak dipakai untuk memilih model atau hyperparameter.

    python code\evaluate_models.py --ft model\finetune\FT_20261120_101500\gru_ft.keras

Keluaran: <folder run>/evaluation/ (atau --out):
    evaluation.json            semua metrik kedua model
    metrics_summary.csv        satu baris per model
    per_class.csv              precision/recall/F1/support per kelas per model
    per_patient.csv            akurasi per pasien per model
    predictions.csv            prediksi per record (untuk ditelusuri)
"""

import argparse
import csv
import json
import os
import sys
from datetime import datetime

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dataset_builder as db  # noqa: E402
from gesture_pipeline import GESTURE_LABELS  # noqa: E402
from model_metrics import classification_metrics, per_group_accuracy  # noqa: E402

BASELINE_MODEL = "model/GRU/311025_GRU_3.keras"


def predict(model, x, batch=256):
    p = model.predict(np.asarray(x, np.float32).reshape(-1, 1, 76), batch_size=batch, verbose=0)
    return p


def evaluate_predictions(name, path, probs, y, info_rows):
    pred = probs.argmax(axis=1)
    m = classification_metrics(y, pred)
    m["model"] = name
    m["model_path"] = path
    m["per_patient"] = per_group_accuracy(y, pred, [r["participant"] for r in info_rows])
    return m, pred


def write_outputs(out, results, y, info_rows, preds, probs_by_model, split):
    os.makedirs(out, exist_ok=True)
    doc = {"created_at": datetime.now().isoformat(timespec="seconds"), "split": split,
           "test_patients": split["groups"]["test"], "n_test_records": int(len(y)),
           "note": "Data test tidak dipakai untuk memilih model atau hyperparameter.",
           "models": results}
    with open(os.path.join(out, "evaluation.json"), "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=2, ensure_ascii=False)
    with open(os.path.join(out, "metrics_summary.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["model", "n", "accuracy", "precision_weighted", "recall_weighted", "f1_weighted", "model_path"])
        for m in results:
            w.writerow([m["model"], m["n"], f"{m['accuracy']:.4f}", f"{m['precision_weighted']:.4f}",
                        f"{m['recall_weighted']:.4f}", f"{m['f1_weighted']:.4f}", m["model_path"]])
    with open(os.path.join(out, "per_class.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["model", "kelas", "precision", "recall", "f1", "support"])
        for m in results:
            for lab, v in m["per_class"].items():
                w.writerow([m["model"], lab, f"{v['precision']:.4f}", f"{v['recall']:.4f}", f"{v['f1']:.4f}",
                            v["support"]])
    with open(os.path.join(out, "per_patient.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["model", "participant", "n", "accuracy"])
        for m in results:
            for p, v in m["per_patient"].items():
                w.writerow([m["model"], p, v["n"], f"{v['accuracy']:.4f}"])
    with open(os.path.join(out, "predictions.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        names = [m["model"] for m in results]
        w.writerow(["participant", "attempt_id", "sample_idx", "gesture", "label"]
                   + [f"pred_{n}" for n in names] + [f"conf_{n}" for n in names])
        for i, r in enumerate(info_rows):
            w.writerow([r["participant"], r["attempt_id"], r["sample_idx"], r["gesture"], y[i]]
                       + [GESTURE_LABELS[preds[n][i]] for n in names]
                       + [f"{probs_by_model[n][i].max():.4f}" for n in names])
    return doc


def main(argv=None, log=print):
    p = argparse.ArgumentParser(description="Evaluasi baseline vs fine tuning pada data test")
    p.add_argument("--baseline", default=BASELINE_MODEL)
    p.add_argument("--ft", required=True, help="model hasil fine tuning (.keras)")
    p.add_argument("--dataset", default="data/dataset")
    p.add_argument("--out", default=None)
    a = p.parse_args(argv)

    try:
        import keras
    except ImportError:
        raise SystemExit("TensorFlow/Keras belum terpasang di Python ini. Pakai Python/venv yang sama dengan game.")

    # Pakai pembagian pasien yang dipakai SAAT model dilatih (run_config.json di samping model).
    # Bila split.json diubah setelah training, data test sekarang bisa berisi pasien training.
    current = db.load_split(a.dataset)
    run_cfg_path = os.path.join(os.path.dirname(os.path.abspath(a.ft)), "run_config.json")
    run_split = None
    if os.path.exists(run_cfg_path):
        with open(run_cfg_path, encoding="utf-8") as f:
            run_split = json.load(f).get("split")
    split = run_split or current
    if not split:
        raise SystemExit("split.json belum ada.")
    split = dict(split, source="run_config.json" if run_split else "split.json")
    if run_split and current and current.get("groups") != run_split.get("groups"):
        log("[PERINGATAN] split.json sekarang berbeda dari split saat training; evaluasi memakai split saat "
            "training agar pasien test tetap tidak pernah dilihat model.")
    train_val = set(split["groups"]["train"]) | set(split["groups"]["val"])
    leak = train_val & set(split["groups"]["test"])
    if leak:
        raise SystemExit(f"Pasien test juga ada di train/val: {sorted(leak)}")
    records = db.load_records(a.dataset)
    _, x, y, info_rows = db.arrays_for(records, split["groups"]["test"])
    if len(y) == 0:
        raise SystemExit("Data test kosong.")
    log(f"[INFO] test: {len(split['groups']['test'])} pasien ({', '.join(split['groups']['test'])}), {len(y)} record")
    results, preds, probs_by = [], {}, {}
    for name, path in (("pretrained", a.baseline), ("fine_tuning", a.ft)):
        model = keras.models.load_model(path)
        probs = predict(model, x)
        m, pred = evaluate_predictions(name, path, probs, y, info_rows)
        results.append(m)
        preds[name], probs_by[name] = pred, probs
        log(f"[{name}] accuracy {m['accuracy']:.4f}  precision {m['precision_weighted']:.4f}  "
            f"recall {m['recall_weighted']:.4f}  F1 {m['f1_weighted']:.4f}")
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.ft)), "evaluation")
    write_outputs(out, results, y, info_rows, preds, probs_by, split)
    log(f"[SELESAI] Hasil evaluasi: {out}")
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)
    main()
