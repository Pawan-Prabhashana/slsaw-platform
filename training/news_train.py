"""Train and evaluate the headline models.

    python -m training.news_train

Three data files, all in data/labels:

* headlines.csv    621 headlines in English, Sinhala and Tamil, labelled by a large language
                   model in one pass. Not yet checked by a person: treat the scores as agreement
                   with that labeller.
* weak_topics.csv  headlines whose topic comes from the publisher's own section tag.
* story_pairs.csv  headline pairs marked as same story or not (same labeller).
"""

from __future__ import annotations

import json
import os
import warnings
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.model_selection import StratifiedKFold

from slsaw.ml.encoder import REPO, REVISION, Encoder
from training.common import MODELS, REPORTS, ROOT

warnings.filterwarnings("ignore", category=FutureWarning, module="sklearn")

LABELS = ROOT / "data" / "labels"
# Questions about nothing in particular. Their average is what "being a question" looks like.
GENERIC_QUERIES = {
    "en": [
        "What is happening in the country?",
        "latest news today",
        "How are things going?",
        "Is there any update?",
        "who is responsible for this",
        "company results",
        "prices this month",
        "where is it",
        "what should I do",
        "next week",
    ],
    "si": [
        "අද පුවත්",
        "මොකද වෙන්නේ",
        "මේ සතියේ තත්ත්වය",
        "මිල කීයද",
        "කවුද",
        "කොහෙද",
        "රජයේ තීරණය",
        "ලබන මාසය",
    ],
    "ta": [
        "இன்றைய செய்திகள்",
        "என்ன நடக்கிறது",
        "இந்த வாரம்",
        "விலை என்ன",
        "யார்",
        "எங்கே",
        "அரசின் முடிவு",
        "அடுத்த மாதம்",
    ],
}
SCALE = 5.0  # unit vectors are small; scaling keeps the regularisation in a useful range
WEAK_WEIGHT = 0.3
C = {"topic": 1.0, "outlook": 10.0}


def language_means(vectors: np.ndarray, languages: np.ndarray) -> dict[str, np.ndarray]:
    return {lang: vectors[languages == lang].mean(axis=0) for lang in ("en", "si", "ta")}


def align(vectors: np.ndarray, languages: np.ndarray, means: dict[str, np.ndarray]) -> np.ndarray:
    out = vectors - np.stack([means[lang] for lang in languages])
    return out / np.linalg.norm(out, axis=1, keepdims=True)


def fit(x: np.ndarray, y: np.ndarray, weights: np.ndarray, c: float) -> LogisticRegression:
    model = LogisticRegression(C=c, max_iter=5000, class_weight="balanced")
    return model.fit(x * SCALE, y, sample_weight=weights)


def cross_validate(gold, x, weak_x, weak_y, target: str) -> np.ndarray:
    y = gold[target].to_numpy()
    predicted = np.empty(len(gold), dtype=object)
    for train, test in StratifiedKFold(5, shuffle=True, random_state=1).split(x, y):
        xs, ys, ws = x[train], y[train], np.ones(len(train))
        if target == "topic":
            xs, ys = np.vstack([xs, weak_x]), np.concatenate([ys, weak_y])
            ws = np.concatenate([ws, np.full(len(weak_y), WEAK_WEIGHT)])
        predicted[test] = fit(xs, ys, ws, C[target]).predict(x[test] * SCALE)
    return predicted


def tfidf_baseline(gold, weak, target: str) -> np.ndarray:
    y, predicted = gold[target].to_numpy(), np.empty(len(gold), dtype=object)
    titles = gold["title"].to_numpy()
    for train, test in StratifiedKFold(5, shuffle=True, random_state=1).split(titles, y):
        text, label = list(titles[train]), list(y[train])
        if target == "topic":
            text, label = text + list(weak["title"]), label + list(weak["topic"])
        vectoriser = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True, min_df=2)
        model = LogisticRegression(C=10, max_iter=5000, class_weight="balanced")
        model.fit(vectoriser.fit_transform(text), label)
        predicted[test] = model.predict(vectoriser.transform(titles[test]))
    return predicted


def scores(gold, target: str, predicted) -> dict:
    y = gold[target].to_numpy()
    return {
        "accuracy": round(float(accuracy_score(y, predicted)), 3),
        "macro_f1": round(float(f1_score(y, predicted, average="macro")), 3),
        "accuracy_by_language": {
            lang: round(float(accuracy_score(y[mask], predicted[mask])), 3)
            for lang in ("en", "si", "ta")
            for mask in [(gold["language"] == lang).to_numpy()]
        },
    }


def story_thresholds(encoder: Encoder, means) -> dict:
    pairs = pd.read_csv(LABELS / "story_pairs.csv")
    a = align(encoder.encode(pairs["title_a"].tolist()), pairs["language_a"].to_numpy(), means)
    b = align(encoder.encode(pairs["title_b"].tolist()), pairs["language_b"].to_numpy(), means)
    similarity = (a * b).sum(axis=1)
    same = pairs["same_story"].to_numpy().astype(bool)
    cross = (pairs["language_a"] != pairs["language_b"]).to_numpy()
    out = {}
    for name, mask in (("same_language", ~cross), ("cross_language", cross)):
        grid = np.arange(0.35, 0.80, 0.01)
        rows = []
        for cut in grid:
            hit = similarity[mask] >= cut
            tp = (hit & same[mask]).sum()
            precision, recall = tp / max(hit.sum(), 1), tp / same[mask].sum()
            # F0.5: wrongly merging two stories is worse than showing one twice.
            f = 1.25 * precision * recall / max(0.25 * precision + recall, 1e-9)
            rows.append((f, cut, precision, recall))
        _, cut, precision, recall = max(rows)
        out[name] = {
            "pairs": int(mask.sum()),
            "threshold": round(float(cut), 2),
            "precision": round(float(precision), 3),
            "recall": round(float(recall), 3),
        }
    return out


def main() -> None:
    encoder = Encoder(Path(os.environ.get("SLSAW_ENCODER_DIR", ROOT / "models" / "encoder")))
    gold = pd.read_csv(LABELS / "headlines.csv")
    weak = pd.read_csv(LABELS / "weak_topics.csv")
    gold_raw, weak_raw = encoder.encode(gold["title"].tolist()), encoder.encode(weak["title"].tolist())
    languages = np.concatenate([gold["language"], weak["language"]])
    means = language_means(np.vstack([gold_raw, weak_raw]), languages)
    # Classifiers use vectors centred on one overall mean. Per-language centring is only for
    # matching stories: it cost four points of topic accuracy when tried here.
    centre = np.vstack([gold_raw, weak_raw]).mean(axis=0)
    x, weak_x = gold_raw - centre, weak_raw - centre
    weak_y = weak["topic"].to_numpy()

    trained = datetime.now(UTC).isoformat(timespec="seconds")
    report = {
        "version": "news-1.0",
        "trained_at": trained,
        "encoder": f"{REPO}@{REVISION[:8]}",
        "gold": len(gold),
        "weak": len(weak),
    }
    arrays: dict[str, np.ndarray] = {
        "version": np.array("news-1.0"),
        "centre": centre.astype("float32"),
    }
    for target in ("topic", "outlook"):
        predicted = cross_validate(gold, x, weak_x, weak_y, target)
        report[target] = {
            "model": scores(gold, target, predicted),
            "tfidf_baseline": scores(gold, target, tfidf_baseline(gold, weak, target)),
            "per_class": {
                k: {"f1": round(v["f1-score"], 3), "support": int(v["support"])}
                for k, v in classification_report(
                    gold[target], predicted, output_dict=True, zero_division=0
                ).items()
                if isinstance(v, dict) and "avg" not in k
            },
        }
        xs, ys, ws = x, gold[target].to_numpy(), np.ones(len(gold))
        if target == "topic":
            xs, ys = np.vstack([xs, weak_x]), np.concatenate([ys, weak_y])
            ws = np.concatenate([ws, np.full(len(weak_y), WEAK_WEIGHT)])
        final = fit(xs, ys, ws, C[target])
        arrays[f"{target}_coef"] = (final.coef_ * SCALE).astype("float32")
        arrays[f"{target}_intercept"] = final.intercept_.astype("float32")
        arrays[f"{target}_classes"] = np.array([str(c) for c in final.classes_])
    for lang, mean in means.items():
        arrays[f"mean_{lang}"] = mean.astype("float32")
        arrays[f"mean_query_{lang}"] = encoder.encode(GENERIC_QUERIES[lang]).mean(axis=0)
    report["stories"] = story_thresholds(encoder, means)

    (MODELS / "news").mkdir(parents=True, exist_ok=True)
    np.savez_compressed(MODELS / "news" / "heads.npz", **arrays)
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "news_metrics.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
