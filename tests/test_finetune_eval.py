"""
Uji bagian fine tuning dan evaluasi yang tidak membutuhkan TensorFlow asli:
augmentasi, metrik (Pers. 2.17-2.21), penulisan hasil evaluasi, dan alur train()
dengan modul keras/tensorflow TIRUAN (memastikan pembekuan lapisan, data test tidak
dimuat, dan run_config.json lengkap). Pelatihan sungguhan harus dijalankan di komputer
peneliti.
"""
import csv
import json
import os
import shutil
import sys
import tempfile
import types
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "code"))
import dataset_builder as db  # noqa: E402
import evaluate_models as ev  # noqa: E402
import finetune_gru as ft  # noqa: E402
from gesture_pipeline import engineer_features  # noqa: E402
from model_metrics import classification_metrics, confusion_matrix, per_group_accuracy  # noqa: E402
from synthetic_data import hand_landmarks, make_stage1  # noqa: E402


class TestAugment(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(0)
        self.lm = np.stack([hand_landmarks(g, rng) for g in ("palm", "fist", "grabbing", "thumb_index")] * 50)

    def test_shape_and_wrist_jitter_only(self):
        out = ft.augment_landmarks(self.lm, np.random.default_rng(1))
        self.assertEqual(out.shape, self.lm.shape)
        d = out[:, 0, :] - self.lm[:, 0, :]               # wrist hanya kena jitter
        self.assertLess(abs(d.std() - 0.005), 0.0015)

    def test_rotation_within_15_degrees(self):
        out = ft.augment_landmarks(self.lm, np.random.default_rng(2), jitter_sigma=0.0, scale_range=0.0)
        v0 = self.lm[:, 9, :2] - self.lm[:, 0, :2]
        v1 = out[:, 9, :2] - out[:, 0, :2]
        ang = np.degrees(np.arctan2(v1[:, 1], v1[:, 0]) - np.arctan2(v0[:, 1], v0[:, 0]))
        ang = (ang + 180) % 360 - 180
        self.assertLessEqual(np.abs(ang).max(), 15.0 + 1e-6)
        self.assertGreater(np.abs(ang).max(), 10.0)
        np.testing.assert_allclose(out[:, :, 2], self.lm[:, :, 2])      # z tidak diputar

    def test_scaling_cancelled_by_normalisation(self):
        """Temuan metodologis: scaling seragam terhadap wrist hilang setelah Pers. 2.1-2.3."""
        out = ft.augment_landmarks(self.lm[:5], np.random.default_rng(3), jitter_sigma=0.0, rotation_deg=0.0)
        for a, b in zip(self.lm[:5], out):
            np.testing.assert_allclose(engineer_features(a), engineer_features(b), atol=1e-9)

    def test_mirror_features(self):
        """Cermin: x fitur dinegasikan, y/z dan 13 sudut tidak berubah; cermin dua kali = asli."""
        m = ft.mirror_landmarks(self.lm)
        np.testing.assert_allclose(ft.mirror_landmarks(m), self.lm, atol=1e-12)
        np.testing.assert_allclose(m[:, 0, :], self.lm[:, 0, :])           # wrist tetap
        np.testing.assert_allclose(m[:, :, 1:], self.lm[:, :, 1:])         # y, z tetap
        for a, b in zip(self.lm[:8], m[:8]):
            fa, fb = engineer_features(a), engineer_features(b)
            coords_a, coords_b = fa[:63].reshape(21, 3), fb[:63].reshape(21, 3)
            np.testing.assert_allclose(coords_b[:, 0], -coords_a[:, 0], atol=1e-9)
            np.testing.assert_allclose(coords_b[:, 1:], coords_a[:, 1:], atol=1e-9)
            np.testing.assert_allclose(fb[63:], fa[63:], atol=1e-9)
        self.assertEqual(self.lm.shape, (200, 21, 3))                      # input tidak diubah
        np.testing.assert_allclose(self.lm[0, 0], ft.mirror_landmarks(self.lm)[0, 0])

    def test_add_mirrored_doubles_and_keeps_labels(self):
        x = ft.features_from_landmarks(self.lm)
        y = np.arange(len(x)) % 4
        lm2, x2, y2 = ft.add_mirrored(self.lm, x, y)
        self.assertEqual((len(lm2), len(x2), len(y2)), (2 * len(x),) * 3)
        np.testing.assert_array_equal(y2[:len(y)], y)
        np.testing.assert_array_equal(y2[len(y):], y)
        np.testing.assert_allclose(x2[:len(x)], x)

    def test_modes(self):
        x = ft.features_from_landmarks(self.lm)
        y = np.arange(len(x)) % 4
        rng = np.random.default_rng(0)
        xr, yr = ft.build_training_set(self.lm, x, y, rng, "replace", 1)
        xa, ya = ft.build_training_set(self.lm, x, y, rng, "append", 2)
        self.assertEqual(len(xr), len(x))
        self.assertFalse(np.allclose(xr, x))
        self.assertEqual(len(xa), 3 * len(x))
        np.testing.assert_array_equal(ya[:len(y)], y)
        with self.assertRaises(ValueError):
            ft.build_training_set(self.lm, x, y, rng, "salah")


class TestMetrics(unittest.TestCase):
    def test_known_example(self):
        y = [0, 0, 0, 0, 1, 1, 2, 2, 3, 3]
        p = [0, 0, 0, 1, 1, 1, 2, 3, 3, 3]
        m = classification_metrics(y, p)
        self.assertAlmostEqual(m["accuracy"], 0.8)
        self.assertEqual(m["confusion_matrix"][0], [3, 1, 0, 0])
        self.assertAlmostEqual(m["per_class"]["palm"]["precision"], 1.0)
        self.assertAlmostEqual(m["per_class"]["palm"]["recall"], 0.75)
        self.assertAlmostEqual(m["per_class"]["fist"]["precision"], 2 / 3)
        # weighted recall = accuracy
        self.assertAlmostEqual(m["recall_weighted"], 0.8)
        wp = (4 * 1.0 + 2 * (2 / 3) + 2 * 1.0 + 2 * (2 / 3)) / 10
        self.assertAlmostEqual(m["precision_weighted"], wp)

    def test_against_sklearn_if_available(self):
        try:
            from sklearn.metrics import precision_recall_fscore_support, accuracy_score
        except ImportError:
            self.skipTest("sklearn tidak terpasang")
        rng = np.random.default_rng(5)
        y = rng.integers(0, 4, 500)
        p = np.where(rng.random(500) < 0.7, y, rng.integers(0, 4, 500))
        p[p == 3] = 2                                   # kelas 3 tidak pernah diprediksi
        m = classification_metrics(y, p)
        pr, rc, f1, _ = precision_recall_fscore_support(y, p, average="weighted", zero_division=0, labels=[0, 1, 2, 3])
        self.assertAlmostEqual(m["accuracy"], accuracy_score(y, p))
        self.assertAlmostEqual(m["precision_weighted"], pr)
        self.assertAlmostEqual(m["recall_weighted"], rc)
        self.assertAlmostEqual(m["f1_weighted"], f1)

    def test_per_patient(self):
        r = per_group_accuracy([0, 1, 2, 3], [0, 1, 0, 0], ["P01", "P01", "P02", "P02"])
        self.assertEqual(r, {"P01": {"n": 2, "accuracy": 1.0}, "P02": {"n": 2, "accuracy": 0.0}})
        self.assertEqual(confusion_matrix([3], [0]).sum(), 1)


# ----------------------------------------------------------------------------
# keras / tensorflow tiruan
# ----------------------------------------------------------------------------
class _W:
    def __init__(self, shape):
        self.shape = shape


class _Layer:
    def __init__(self, cls, name, units=None, n=0):
        self.__class__ = type(cls, (_Layer,), {})
        self.name, self.units, self.trainable, self._n = name, units, True, n

    def count_params(self):
        return self._n


class _Model:
    def __init__(self):
        self.layers = [_Layer("GRU", "gru_234", 128, 79104), _Layer("Dropout", "d1"),
                       _Layer("GRU", "gru_235", 64, 37248), _Layer("Dropout", "d2"),
                       _Layer("GRU", "gru_236", 32, 9408), _Layer("Dropout", "d3"),
                       _Layer("Dense", "dense_388", 64, 2112), _Layer("Dropout", "d4"),
                       _Layer("Dense", "dense_389", 32, 2080), _Layer("Dropout", "d5"),
                       _Layer("Dense", "dense_390", 4, 132)]
        self.input_shape, self.output_shape = (None, 1, 76), (None, 4)
        self.fit_args = None

    @property
    def trainable_weights(self):
        return [_W((l._n,)) for l in self.layers if l.trainable and l._n]

    @property
    def non_trainable_weights(self):
        return [_W((l._n,)) for l in self.layers if not l.trainable and l._n]

    def compile(self, **kw):
        self.compiled = kw

    def evaluate(self, x, y, verbose=0):
        return [1.0, 0.5]

    def fit(self, x, y, validation_data, epochs, batch_size, shuffle, verbose, callbacks):
        self.fit_args = {"x": x.shape, "y": y.shape, "val": validation_data[0].shape}
        hist = {"val_accuracy": [0.6, 0.8, 0.7]}
        for cb in callbacks:
            if hasattr(cb, "on_epoch_end"):
                cb.on_epoch_end(0, {"loss": 1, "accuracy": 0.5, "val_loss": 1, "val_accuracy": 0.6})
            if getattr(cb, "path", None):
                open(cb.path, "w").close()
        return types.SimpleNamespace(history=hist)

    def predict(self, x, batch_size=256, verbose=0):
        n = x.shape[0]
        p = np.full((n, 4), 0.1)
        p[np.arange(n), np.arange(n) % 4] = 0.7
        return p


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def fake_keras(model):
    k = types.ModuleType("keras")
    k.__version__ = "fake"
    k.models = types.SimpleNamespace(load_model=lambda path: model)
    k.optimizers = types.SimpleNamespace(Adam=lambda learning_rate: ("Adam", learning_rate))
    k.utils = types.SimpleNamespace(set_random_seed=lambda s: None,
                                    to_categorical=lambda y, n: np.eye(n)[np.asarray(y, int)])

    class Callback:
        pass

    class _CB(Callback):
        def __init__(self, path=None, **kw):
            self.path = path

    k.callbacks = types.SimpleNamespace(Callback=Callback, ModelCheckpoint=lambda p, **kw: _CB(p),
                                        EarlyStopping=lambda **kw: _CB(), CSVLogger=lambda p: _CB(p))
    tf = types.ModuleType("tensorflow")
    tf.__version__ = "fake"
    tf.random = types.SimpleNamespace(set_seed=lambda s: None)
    return k, tf


class TestTrainFlow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        s1 = os.path.join(cls.tmp, "stage1")
        make_stage1(s1, [f"P{i:02d}" for i in range(1, 6)], seed=2)
        cls.ds = os.path.join(cls.tmp, "dataset")
        info = db.build_dataset(s1, cls.ds)
        db.save_split(cls.ds, {"method": "manual", "groups": {"train": ["P01", "P02", "P03"], "val": ["P04"],
                                                               "test": ["P05"]}}, info["participants"])
        cls.src = os.path.join(cls.tmp, "src.keras")
        with open(cls.src, "wb") as f:
            f.write(b"model")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def run_with_fakes(self, fn):
        model = _Model()
        k, tf = fake_keras(model)
        saved = {m: sys.modules.get(m) for m in ("keras", "tensorflow")}
        sys.modules["keras"], sys.modules["tensorflow"] = k, tf
        loaded = []
        orig = db.arrays_for

        def spy(records, parts):
            loaded.append(tuple(parts))
            return orig(records, parts)

        db.arrays_for = spy
        try:
            return fn(), model, loaded
        finally:
            db.arrays_for = orig
            for m, v in saved.items():
                if v is None:
                    sys.modules.pop(m, None)
                else:
                    sys.modules[m] = v

    def test_train_freezes_and_never_loads_test(self):
        args = ft.parse_args(["--source", self.src, "--dataset", self.ds, "--out", os.path.join(self.tmp, "ft"),
                              "--no-mirror"])
        out, model, loaded = self.run_with_fakes(lambda: ft.train(args, log=lambda *a: None))
        self.assertNotIn(("P05",), loaded)                       # data test tidak dimuat
        self.assertEqual(sorted(loaded), sorted([("P01", "P02", "P03"), ("P04",)]))
        frozen = [l.name for l in model.layers if not l.trainable]
        self.assertEqual(frozen, ["gru_234", "gru_235"])          # GRU 128 dan 64
        self.assertTrue(all(l.trainable for l in model.layers if l.name in ("gru_236", "dense_390")))
        cfg = load_json(os.path.join(out, "run_config.json"))
        self.assertFalse(cfg["data"]["test_used"])
        self.assertEqual(cfg["result"]["best_epoch"], 2)
        self.assertEqual(cfg["augmentation"]["mode"], "replace")
        self.assertEqual(model.fit_args["x"][1:], (1, 76))
        self.assertEqual(model.fit_args["x"][0], cfg["data"]["train_records"])   # replace: jumlah tetap

    def test_mirror_default_on_train_only(self):
        args = ft.parse_args(["--source", self.src, "--dataset", self.ds, "--out", os.path.join(self.tmp, "ft_m")])
        self.assertTrue(args.mirror)
        out, model, loaded = self.run_with_fakes(lambda: ft.train(args, log=lambda *a: None))
        cfg = load_json(os.path.join(out, "run_config.json"))
        self.assertTrue(cfg["augmentation"]["mirror"])
        self.assertEqual(cfg["augmentation"]["applied_to"], "train saja")
        self.assertEqual(model.fit_args["x"][0], 2 * cfg["data"]["train_records"])   # train: asli + cermin
        self.assertEqual(model.fit_args["val"][0], cfg["data"]["val_records"])       # val tidak diaugmentasi
        self.assertNotIn(("P05",), loaded)                                           # test tidak dimuat
        self.assertFalse(cfg["data"]["test_used"])

    def test_no_mirror_flag(self):
        args = ft.parse_args(["--source", self.src, "--dataset", self.ds, "--no-mirror"])
        self.assertFalse(args.mirror)

    def test_evaluate_writes_outputs(self):
        ftp = os.path.join(self.tmp, "ft_model.keras")
        open(ftp, "wb").close()
        out_dir = os.path.join(self.tmp, "eval")
        out, _, loaded = self.run_with_fakes(lambda: ev.main(["--baseline", self.src, "--ft", ftp, "--dataset", self.ds,
                                                              "--out", out_dir], log=lambda *a: None))
        self.assertEqual(loaded, [("P05",)])
        doc = load_json(os.path.join(out, "evaluation.json"))
        self.assertEqual([m["model"] for m in doc["models"]], ["pretrained", "fine_tuning"])
        self.assertEqual(list(doc["models"][0]["per_patient"]), ["P05"])
        rows = load_csv(os.path.join(out, "predictions.csv"))
        self.assertEqual(len(rows), doc["n_test_records"])
        self.assertEqual(doc["split"]["source"], "split.json")

    def test_evaluate_uses_split_from_training_run(self):
        """split.json diubah setelah training -> evaluasi tetap memakai test dari run_config.json."""
        run = os.path.join(self.tmp, "run_x")
        os.makedirs(run)
        ftp = os.path.join(run, "gru_ft.keras")
        open(ftp, "wb").close()
        trained = {"groups": {"train": ["P01", "P02", "P05"], "val": ["P04"], "test": ["P03"]}}
        with open(os.path.join(run, "run_config.json"), "w", encoding="utf-8") as f:
            json.dump({"split": trained}, f)
        logs = []
        out, _, loaded = self.run_with_fakes(lambda: ev.main(["--baseline", self.src, "--ft", ftp, "--dataset", self.ds],
                                                             log=logs.append))
        self.assertEqual(loaded, [("P03",)])                       # bukan P05 dari split.json
        self.assertTrue(any("PERINGATAN" in l for l in logs))
        self.assertEqual(load_json(os.path.join(out, "evaluation.json"))["split"]["source"], "run_config.json")


if __name__ == "__main__":
    unittest.main()
