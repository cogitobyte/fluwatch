"""The three models and the scoring function, shared by training and evaluation.
(Notebook Cell 3.)
"""
import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, precision_recall_fscore_support, recall_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from . import config as C


def preprocess(scale=True):
    num = StandardScaler() if scale else "passthrough"
    return ColumnTransformer([
        ("num", num, C.FEATURE_COLS),
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), C.CAT_COLS),
    ])


def make_models():
    return {
        "Logistic regression": Pipeline([("prep", preprocess()),
            ("clf", LogisticRegression(max_iter=3000, class_weight="balanced"))]),
        "Random forest": Pipeline([("prep", preprocess(scale=False)),
            ("clf", RandomForestClassifier(n_estimators=300, min_samples_leaf=5,
                    class_weight="balanced_subsample", n_jobs=-1, random_state=C.RANDOM_STATE))]),
        "Gradient boosting": Pipeline([("prep", preprocess(scale=False)),
            ("clf", HistGradientBoostingClassifier(class_weight="balanced", random_state=C.RANDOM_STATE))]),
    }


BEST_MODEL = "Gradient boosting"   # chosen in the research notebook (best macro-F1 and turning points)


def score(y_true, y_pred, label_now):
    """Macro-F1, High recall, turning points caught (jumps into High) and false High alarms."""
    y_true, y_pred, label_now = map(np.asarray, (y_true, y_pred, label_now))
    turn = (label_now != "High") & (y_true == "High")
    return {
        "macro_F1": round(float(f1_score(y_true, y_pred, average="macro")), 3),
        "High_recall": round(float(recall_score(y_true, y_pred, labels=["High"], average="macro", zero_division=0)), 3),
        "turns_caught": int((y_pred[turn] == "High").sum()),
        "turns_total": int(turn.sum()),
        "false_alarms": int(((y_pred == "High") & (y_true != "High")).sum()),
    }


def score_detailed(y_true, y_pred, label_now):
    """score() plus precision, recall and F1 for EACH band (Phase 1 reports these per alert class)."""
    out = score(y_true, y_pred, label_now)
    p, r, f, n = precision_recall_fscore_support(np.asarray(y_true), np.asarray(y_pred),
                                                 labels=C.BANDS, zero_division=0)
    for i, b in enumerate(C.BANDS):
        out[f"P_{b}"], out[f"R_{b}"], out[f"F1_{b}"] = round(float(p[i]), 3), round(float(r[i]), 3), round(float(f[i]), 3)
    out["n_rows"] = int(len(np.asarray(y_true)))
    return out


def train_rows(d, h, before_season):
    """Training rows: seasons before `before_season`, minus rows whose target falls inside it."""
    return d[(d["season"] < before_season) & (d[f"target_season_h{h}"] < before_season)]
