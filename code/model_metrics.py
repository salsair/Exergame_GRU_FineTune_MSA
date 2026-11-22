"""
model_metrics.py
================
Metrik klasifikasi Subbab 2.12 / 3.3.6 proposal, tanpa dependensi selain numpy:
  - confusion matrix (baris = kelas aktual, kolom = kelas prediksi),
  - accuracy (Pers. 2.17),
  - precision, recall, F1 per kelas (Pers. 2.18-2.20),
  - weighted average berdasarkan support (Pers. 2.21),
  - akurasi per pasien (analisis variasi antarpartisipan, Subbab 3.3.6).
Kelas tanpa prediksi -> precision 0 (konvensi zero_division=0).
"""

import numpy as np

from gesture_pipeline import GESTURE_LABELS


def confusion_matrix(y_true, y_pred, n_classes=len(GESTURE_LABELS)):
    cm = np.zeros((n_classes, n_classes), dtype=int)
    for t, p in zip(np.asarray(y_true, int), np.asarray(y_pred, int)):
        cm[t, p] += 1
    return cm


def classification_metrics(y_true, y_pred, labels=GESTURE_LABELS):
    cm = confusion_matrix(y_true, y_pred, len(labels))
    total = cm.sum()
    tp = np.diag(cm).astype(float)
    pred_n = cm.sum(axis=0).astype(float)
    true_n = cm.sum(axis=1).astype(float)
    precision = np.divide(tp, pred_n, out=np.zeros_like(tp), where=pred_n > 0)
    recall = np.divide(tp, true_n, out=np.zeros_like(tp), where=true_n > 0)
    denom = precision + recall
    f1 = np.divide(2 * precision * recall, denom, out=np.zeros_like(tp), where=denom > 0)
    support = true_n
    w = support / support.sum() if support.sum() > 0 else support
    per_class = {lab: {"precision": float(precision[i]), "recall": float(recall[i]), "f1": float(f1[i]),
                       "support": int(support[i])} for i, lab in enumerate(labels)}
    return {
        "n": int(total),
        "accuracy": float(tp.sum() / total) if total else 0.0,
        "precision_weighted": float((w * precision).sum()),
        "recall_weighted": float((w * recall).sum()),
        "f1_weighted": float((w * f1).sum()),
        "per_class": per_class,
        "confusion_matrix": cm.tolist(),
        "labels": list(labels),
    }


def per_group_accuracy(y_true, y_pred, groups):
    """Akurasi dan jumlah sampel per grup (mis. kode pasien)."""
    y_true, y_pred, groups = np.asarray(y_true), np.asarray(y_pred), np.asarray(groups)
    out = {}
    for g in sorted(set(groups.tolist())):
        m = groups == g
        out[str(g)] = {"n": int(m.sum()), "accuracy": float((y_true[m] == y_pred[m]).mean())}
    return out
