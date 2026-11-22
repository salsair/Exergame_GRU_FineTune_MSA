r"""
diag_gesture.py
===============
Diagnosis prediksi model per gestur pada pengaturan kamera tertentu, tanpa game.
Dipakai untuk menyelidiki thumb_index <-> grabbing yang tertukar.

Hipotesis yang diuji:
  H1 (T3, rasio aspek): uji label 27 Oktober memakai kamera baseline (cv2.VideoCapture
      default, umumnya 640x480 = 4:3). Game baru membuka kamera 1280x720 (16:9).
      Koordinat MediaPipe dinormalisasi terhadap lebar dan tinggi citra, sehingga
      bentuk tangan dalam fitur ikut "teregang" dan prediksi bisa berubah.
  H2 (T2, sisi tangan): fitur tidak invarian kiri/kanan; tangan berbeda bisa terbaca beda.

Jalankan dari folder akar proyek, dengan tangan yang SAMA, lalu bandingkan:
    python code\diag_gesture.py --mode baseline              (seperti game Ulfa)
    python code\diag_gesture.py --mode 720p                  (seperti game & akuisisi baru)
    python code\diag_gesture.py --mode 720p --camera 1       (C922 bila di indeks 1)

Untuk tiap gestur: bentuk gestur, tekan SPASI, tahan 3 detik. ESC = keluar.
Hasil: tabel di cmd dan CSV di data\diag\.
"""

import argparse
import csv
import os
import sys
import time
from datetime import datetime

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gesture_pipeline import (GESTURE_LABELS, CAMERA_CONFIG, create_hands, engineer_features,  # noqa: E402
                              extract_landmarks, open_camera)
from settings import MODEL_PATH  # noqa: E402

RECORD_S = 3.0


def open_cam(mode, index):
    if mode == "baseline":
        cap = cv2.VideoCapture(index)          # persis baseline camera.py: backend & resolusi default
        if not cap.isOpened():
            return None, None
        return cap, {"width": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
                     "height": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)), "backend": cap.getBackendName()}
    if mode == "480p":
        cfg = dict(CAMERA_CONFIG, width=640, height=480)
        return open_camera(index, cfg)
    return open_camera(index, CAMERA_CONFIG)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["baseline", "480p", "720p"], default="720p")
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--model", default=MODEL_PATH)
    args = ap.parse_args(argv)

    from camera import load_gesture_model
    model = load_gesture_model(args.model)
    hands = create_hands()
    cap, actual = open_cam(args.mode, args.camera)
    if cap is None:
        print(f"[ERROR] Kamera {args.camera} tidak bisa dibuka")
        return 1
    print(f"[INFO] mode={args.mode} kamera={args.camera} {actual}")

    rows, summary = [], []
    win = "diag_gesture (ESC keluar)"
    for gesture in GESTURE_LABELS:
        recording, t0, preds = False, None, []
        while True:
            ok, frame = cap.read()
            if not ok:
                continue
            t = time.perf_counter()
            res = hands.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            lm, hand_label, _ = extract_landmarks(res)
            probs = None
            if lm is not None:
                x = engineer_features(lm).astype(np.float32).reshape(1, 1, -1)
                probs = np.asarray(model(x, training=False))[0]
            view = cv2.flip(frame, 1)
            h, w = view.shape[:2]
            msg = f"Tunjukkan {gesture.upper()} lalu SPASI" if not recording else f"MEREKAM {gesture} {t - t0:.1f}s"
            cv2.putText(view, msg, (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 255, 255), 2)
            cv2.putText(view, f"{w}x{h} {args.mode}", (20, h - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            if probs is not None:
                for i, name in enumerate(GESTURE_LABELS):
                    cv2.putText(view, f"{name:12s} {probs[i]:.2f}", (20, 90 + 32 * i),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0) if i == int(np.argmax(probs)) else (220, 220, 220), 2)
            cv2.imshow(win, view)
            key = cv2.waitKey(1) & 0xFF
            if key == 27:
                cap.release(); cv2.destroyAllWindows()
                return 0
            if key == 32 and not recording:
                recording, t0 = True, t
            if recording:
                if probs is not None:
                    preds.append(probs)
                    rows.append({"mode": args.mode, "width": w, "height": h, "shown": gesture,
                                 "handedness_raw": hand_label,
                                 **{f"p_{n}": round(float(probs[i]), 4) for i, n in enumerate(GESTURE_LABELS)},
                                 "pred": GESTURE_LABELS[int(np.argmax(probs))]})
                if t - t0 >= RECORD_S:
                    break
        P = np.array(preds) if preds else np.zeros((0, 4))
        counts = [int((P.argmax(1) == i).sum()) for i in range(4)] if len(P) else [0] * 4
        summary.append((gesture, len(P), counts))

    cap.release()
    cv2.destroyAllWindows()

    print(f"\n=== Hasil mode {args.mode} {actual} ===")
    print(f"{'ditunjukkan':12s} {'frame':>5s}  " + "  ".join(f"{n:>11s}" for n in GESTURE_LABELS))
    for gesture, n, counts in summary:
        pct = [f"{100 * c / n:10.0f}%" if n else "          -" for c in counts]
        print(f"{gesture:12s} {n:5d}  " + "  ".join(pct))
    hands_seen = sorted({r["handedness_raw"] for r in rows if r["handedness_raw"]})
    print(f"Label handedness MediaPipe (citra tidak di-flip): {hands_seen}")

    os.makedirs(os.path.join("data", "diag"), exist_ok=True)
    out = os.path.join("data", "diag", f"diag_{args.mode}_{datetime.now():%Y%m%d_%H%M%S}.csv")
    if rows:
        with open(out, "w", newline="", encoding="utf-8") as f:
            wr = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            wr.writeheader()
            wr.writerows(rows)
        print(f"[INFO] Disimpan: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
