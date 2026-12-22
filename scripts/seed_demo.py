"""Create a demo notebook for the stakeholder demo (manual check M-01). Uses NotebookService only.

Five projects (UC-04), every status, multi-parent merges, archived experiments, notes, tables, attachments:
  * "Leaf disease classification"          exp_0001 … exp_0015 (exp_0009 archived with a child: bubbling demo)
  * "Stock forecasting"                    exp_0001 … exp_0008
  * "Sentiment analysis (product reviews)" exp_0001 … exp_0009
  * "Customer churn prediction"            exp_0001 … exp_0007
  * "Speech commands (paused)"             exp_0001 … exp_0003, the project itself is archived

Usage:  .venv/bin/python scripts/seed_demo.py [folder]      (default: demo_notebook)
The folder must not already contain projects.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.domain import NotebookService  # noqa: E402


def loss_curve_svg(final: float) -> bytes:
    """A small hand-made SVG chart so the demo has an image attachment."""
    points = " ".join(f"{20 + i * 9:.0f},{180 - 150 * (final + (1 - final) * math.exp(-i / 6)):.1f}" for i in range(30))
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="320" height="200" viewBox="0 0 320 200">
<rect width="320" height="200" fill="white"/>
<line x1="20" y1="180" x2="300" y2="180" stroke="#555"/><line x1="20" y1="20" x2="20" y2="180" stroke="#555"/>
<polyline fill="none" stroke="#1565C0" stroke-width="2.5" points="{points}"/>
<text x="160" y="196" font-size="11" text-anchor="middle" font-family="sans-serif">epoch</text>
<text x="30" y="16" font-size="11" font-family="sans-serif">training loss</text>
</svg>""".encode()


def bar_chart_svg(title: str, bars: dict[str, float]) -> bytes:
    """A small horizontal bar chart (e.g. per-class F1 or feature importance) as an SVG attachment."""
    top = max(bars.values()) or 1.0
    rows = []
    for i, (label, value) in enumerate(bars.items()):
        y = 30 + i * 26
        width = 200 * value / top
        rows.append(
            f'<text x="110" y="{y + 14}" font-size="11" text-anchor="end" font-family="sans-serif">{label}</text>'
            f'<rect x="116" y="{y}" width="{width:.1f}" height="18" fill="#2E7D32"/>'
            f'<text x="{120 + width:.1f}" y="{y + 14}" font-size="11" font-family="sans-serif">{value:g}</text>'
        )
    height = 40 + 26 * len(bars)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="360" height="{height}" viewBox="0 0 360 {height}">'
        f'<rect width="360" height="{height}" fill="white"/>'
        f'<text x="10" y="18" font-size="12" font-weight="bold" font-family="sans-serif">{title}</text>'
        + "".join(rows) + "</svg>"
    ).encode()


class ProjectSeeder:
    """Binds the service to one project so the seeding code below stays short."""

    def __init__(self, svc: NotebookService, project_id: str) -> None:
        self.svc, self.pid = svc, project_id

    def __getattr__(self, name: str):
        method = getattr(self.svc, name)
        return lambda *args, **kwargs: method(self.pid, *args, **kwargs)

    def finish(self, nid: str, template: str, metrics: dict[str, float], notes: str = "") -> None:
        self.start_experiment(nid)
        self.set_result_template(nid, template)
        for name, value in metrics.items():
            self.record_metric(nid, name, value)
        if notes:
            self.set_result_notes(nid, notes)
        self.complete_experiment(nid)


def seed_leaf(svc: NotebookService) -> str:
    project = svc.create_project(
        "Leaf disease classification",
        "Classify plant-leaf photos into **38 disease classes** (PlantVillage, 54k images, 80/20 split).\n\n"
        "Goal: macro-F1 $\\geq 0.95$ on the held-out split.",
    )
    p = ProjectSeeder(svc, project.project_id)

    base = p.create_experiment(
        "Baseline CNN", {"model": "cnn", "lr": "0.01", "optimizer": "sgd", "batch_size": "64", "epochs": "20"}
    ).node_id
    p.set_notes(base, (
        "# Baseline CNN on PlantVillage\n\n"
        "Three conv blocks, cross-entropy loss\n\n"
        "$$L = -\\sum_{i} y_i \\log \\hat{y}_i$$\n\n"
        "Learning-rate schedule: $\\eta_t = \\eta_0 \\cdot 0.95^{t}$."
    ))
    p.finish(base, "Classification", {"accuracy": 0.87, "precision": 0.86, "recall": 0.85, "f1": 0.855},
             "Solid baseline; overfits after epoch 15.")
    p.add_attachment(base, "loss_curve.svg", loss_curve_svg(0.35))

    adam = p.branch_experiment(base, "CNN + Adam").node_id
    p.set_parameter(adam, "optimizer", "adam")
    p.set_parameter(adam, "lr", "0.001")
    p.finish(adam, "Classification", {"accuracy": 0.91, "precision": 0.9, "recall": 0.9, "f1": 0.9})

    small_lr = p.branch_experiment(base, "CNN small lr", ["model", "optimizer", "batch_size", "epochs"]).node_id
    p.set_parameter(small_lr, "lr", "0.001")
    p.finish(small_lr, "Classification", {"accuracy": 0.89, "f1": 0.88})

    vit = p.create_experiment("ViT-Small baseline", {"model": "vit-s", "lr": "0.0003", "optimizer": "adamw", "patch": "4"}).node_id
    p.start_experiment(vit)
    p.set_result_template(vit, "Classification")
    p.record_metric(vit, "accuracy", 0.93)
    p.record_metric(vit, "f1", 0.925)
    p.set_result_table(vit, "| class | precision | recall |\n|---|---|---|\n| healthy | 0.97 | 0.98 |\n"
                            "| early blight | 0.90 | 0.91 |\n| late blight | 0.88 | 0.86 |")
    p.complete_experiment(vit)

    ensemble = p.create_experiment(
        "CNN–ViT ensemble", {"members": "[cnn-adam, vit-s]", "weighting": "soft-vote"}, [adam, vit]
    ).node_id
    p.start_experiment(ensemble)
    p.set_result_template(ensemble, "Classification")
    p.record_metric(ensemble, "accuracy", 0.95)

    planned = p.branch_experiment(adam, "CNN + Adam + augmentation", ["model", "optimizer", "lr", "epochs"]).node_id
    p.set_parameter(planned, "augment", "[flip, crop, cutout]")

    tiny_lr = p.branch_experiment(small_lr, "CNN lr 1e-4").node_id
    p.set_parameter(tiny_lr, "lr", "0.0001")
    p.start_experiment(tiny_lr)
    p.record_metric(tiny_lr, "train_loss", 2.3)
    p.abandon_experiment(tiny_lr)
    p.set_result_notes(tiny_lr, "Loss did not decrease after 5 epochs; stopped.")

    pilot = p.create_experiment("Pilot run (old data split)", {"model": "mlp", "lr": "0.1"}).node_id
    p.finish(pilot, "Classification", {"accuracy": 0.61})
    p.archive_experiment(pilot)

    # Archive demo (INV-14, manual check M-07): exp_0009 is valid but excluded from the comparison, so it is archived;
    # its child exp_0010 is drawn under exp_0002 unless "Show archived" is on.
    smoothing = p.branch_experiment(adam, "CNN + Adam + label smoothing").node_id
    p.set_parameter(smoothing, "label_smoothing", "0.1")
    p.finish(smoothing, "Classification", {"accuracy": 0.905, "f1": 0.9},
             "Valid run, but not part of the ablation table: archived.")
    mixup = p.branch_experiment(smoothing, "CNN + Adam + smoothing + mixup").node_id
    p.set_parameter(mixup, "mixup_alpha", "0.2")
    p.archive_experiment(smoothing)

    effnet = p.create_experiment(
        "EfficientNet-B0 transfer",
        {"model": "efficientnet-b0", "pretrained": "imagenet", "lr": "0.0005", "optimizer": "adamw", "epochs": "15"},
    ).node_id
    p.set_notes(effnet, "Frozen backbone for 3 epochs, then unfrozen.\n\nInput size $224 \\times 224$, "
                        "mixed precision.")
    p.finish(effnet, "Classification", {"accuracy": 0.94, "precision": 0.93, "recall": 0.94, "f1": 0.935},
             "Best single model so far; confusions are mostly early vs. late blight.")
    p.add_attachment(effnet, "per_class_f1.svg", bar_chart_svg("F1 per class (top 5)", {
        "healthy": 0.99, "rust": 0.97, "scab": 0.95, "early blight": 0.9, "late blight": 0.88}))
    p.add_attachment(effnet, "loss_curve.svg", loss_curve_svg(0.15))

    finetune = p.branch_experiment(effnet, "EfficientNet-B0 full fine-tune").node_id
    p.set_parameter(finetune, "lr", "0.0001")
    p.set_parameter(finetune, "unfreeze", "all")
    p.start_experiment(finetune)
    p.set_result_template(finetune, "Classification")
    p.record_metric(finetune, "accuracy", 0.955)
    p.record_metric(finetune, "precision", 0.95)

    p.create_experiment("EfficientNet + ViT ensemble", {"weighting": "[0.6, 0.4]", "tta": "true"}, [effnet, vit])

    mobile = p.create_experiment(
        "MobileNetV3 for field devices", {"model": "mobilenet-v3-small", "lr": "0.001", "optimizer": "adam", "epochs": "25"}
    ).node_id
    p.finish(mobile, "Classification", {"accuracy": 0.89, "f1": 0.88, "inference_time": 0.012},
             "12 ms per image on a Pixel 6: fast enough for the field app.")

    int8 = p.branch_experiment(mobile, "MobileNetV3 int8 quantised").node_id
    p.set_parameter(int8, "quantisation", "int8")
    p.start_experiment(int8)
    p.record_metric(int8, "accuracy", 0.71)
    p.record_metric(int8, "inference_time", 0.004)
    p.abandon_experiment(int8)
    p.set_result_notes(int8, "Post-training quantisation lost 18 points of accuracy; try quantisation-aware training.")
    return project.project_id


def seed_stock(svc: NotebookService) -> str:
    project = svc.create_project(
        "Stock forecasting",
        "Forecast the next-day close of 20 S&P 500 stocks (2015–2024, daily). Metric: RMSE on 2024.",
    )
    p = ProjectSeeder(svc, project.project_id)
    arima = p.create_experiment("ARIMA baseline", {"model": "arima", "order": "[5, 1, 0]", "horizon": "1"}).node_id
    p.finish(arima, "Regression", {"mae": 2.41, "mse": 11.2, "rmse": 3.35, "r2": 0.71})
    lstm = p.create_experiment("LSTM 60-day window", {"model": "lstm", "window": "60", "hidden": "128", "lr": "0.001"},
                               [arima]).node_id
    p.finish(lstm, "Regression", {"mae": 2.05, "mse": 8.9, "rmse": 2.98, "r2": 0.77}, "Beats ARIMA on 15 of 20 tickers.")
    volume = p.branch_experiment(lstm, "LSTM + volume features").node_id
    p.set_parameter(volume, "features", "[close, volume, rsi]")
    p.start_experiment(volume)
    p.set_result_template(volume, "Regression")
    transformer = p.branch_experiment(lstm, "Temporal Fusion Transformer", ["window", "lr"]).node_id
    p.set_parameter(transformer, "model", "tft")

    xgb = p.create_experiment(
        "XGBoost on lag features", {"model": "xgboost", "lags": "[1, 2, 3, 5, 10, 20]", "max_depth": "6", "n_estimators": "500"}
    ).node_id
    p.finish(xgb, "Regression", {"mae": 2.12, "mse": 9.4, "rmse": 3.07, "r2": 0.75})
    p.add_attachment(xgb, "feature_importance.svg", bar_chart_svg("Gain importance", {
        "lag_1": 0.41, "lag_2": 0.18, "rsi_14": 0.12, "volume": 0.09, "lag_5": 0.07}))

    stacking = p.create_experiment("LSTM + XGBoost stacking", {"meta_model": "ridge", "alpha": "1.0"}, [lstm, xgb]).node_id
    p.start_experiment(stacking)
    p.set_result_template(stacking, "Regression")
    p.record_metric(stacking, "rmse", 2.81)
    p.set_notes(stacking, "Meta-model on out-of-fold predictions:\n\n$$\\hat y = w_1 \\hat y_{lstm} + w_2 \\hat y_{xgb} + b$$")

    prophet = p.create_experiment("Prophet baseline", {"model": "prophet", "seasonality": "weekly"}, [arima]).node_id
    p.abandon_experiment(prophet)
    p.set_result_notes(prophet, "Dropped before running: daily stock data has no useful weekly seasonality.")

    dropout = p.branch_experiment(lstm, "LSTM dropout 0.3").node_id
    p.set_parameter(dropout, "dropout", "0.3")
    p.finish(dropout, "Regression", {"mae": 2.09, "mse": 9.1, "rmse": 3.02, "r2": 0.76},
             "No gain over exp_0002; kept for the record.")
    return project.project_id


def seed_sentiment(svc: NotebookService) -> str:
    project = svc.create_project(
        "Sentiment analysis (product reviews)",
        "Three-class sentiment (negative / neutral / positive) on 120k product reviews.\n\n"
        "| split | reviews |\n|---|---|\n| train | 96k |\n| test | 24k |",
    )
    p = ProjectSeeder(svc, project.project_id)
    tfidf = p.create_experiment("TF-IDF + logistic regression", {"vectoriser": "tfidf", "ngram": "[1, 2]", "C": "1.0"}).node_id
    p.finish(tfidf, "Classification", {"accuracy": 0.86, "precision": 0.85, "recall": 0.86, "f1": 0.855})

    svm = p.branch_experiment(tfidf, "TF-IDF + linear SVM", ["vectoriser", "ngram"]).node_id
    p.set_parameter(svm, "model", "linear-svm")
    p.set_parameter(svm, "C", "0.5")
    p.finish(svm, "Classification", {"accuracy": 0.88, "precision": 0.87, "recall": 0.88, "f1": 0.875})

    bert = p.create_experiment(
        "DistilBERT fine-tune", {"model": "distilbert-base", "lr": "0.00003", "batch_size": "32", "epochs": "3", "max_len": "256"}
    ).node_id
    p.set_notes(bert, "Cross-entropy with label smoothing $\\varepsilon = 0.1$:\n\n"
                      "$$L = -\\sum_{c} \\big((1-\\varepsilon) y_c + \\tfrac{\\varepsilon}{3}\\big) \\log p_c$$")
    p.start_experiment(bert)
    p.set_result_template(bert, "Classification")
    for name, value in {"accuracy": 0.93, "precision": 0.92, "recall": 0.93, "f1": 0.925}.items():
        p.record_metric(bert, name, value)
    p.set_result_table(bert, "| class | precision | recall | f1 |\n|---|---|---|---|\n| negative | 0.94 | 0.95 | 0.945 |\n"
                             "| neutral | 0.84 | 0.81 | 0.825 |\n| positive | 0.97 | 0.97 | 0.97 |")
    p.complete_experiment(bert)

    bert_lr = p.branch_experiment(bert, "DistilBERT lr 5e-5").node_id
    p.set_parameter(bert_lr, "lr", "0.00005")
    p.finish(bert_lr, "Classification", {"accuracy": 0.935, "precision": 0.93, "recall": 0.935, "f1": 0.93})

    roberta = p.branch_experiment(bert, "RoBERTa-base", ["lr", "batch_size", "epochs", "max_len"]).node_id
    p.set_parameter(roberta, "model", "roberta-base")
    p.start_experiment(roberta)
    p.set_result_template(roberta, "Classification")
    p.record_metric(roberta, "accuracy", 0.94)

    p.create_experiment("DistilBERT + SVM ensemble", {"weighting": "soft-vote"}, [svm, bert_lr])

    large = p.branch_experiment(bert, "BERT-large").node_id
    p.set_parameter(large, "model", "bert-large")
    p.start_experiment(large)
    p.abandon_experiment(large)
    p.set_result_notes(large, "Out of GPU memory at batch size 32 (16 GB card).")

    char_cnn = p.create_experiment("Char-CNN", {"model": "char-cnn", "alphabet": "70", "lr": "0.001"}).node_id
    p.finish(char_cnn, "Classification", {"accuracy": 0.81, "f1": 0.8},
             "Valid, but too weak to include in the comparison table.")
    attention = p.branch_experiment(char_cnn, "Char-CNN + attention").node_id
    p.set_parameter(attention, "attention", "additive")
    p.archive_experiment(char_cnn)  # its PLANNED child is drawn as a root (bubbling)
    return project.project_id


def seed_churn(svc: NotebookService) -> str:
    project = svc.create_project(
        "Customer churn prediction",
        "Predict which telecom customers cancel within 90 days (7,043 customers, 26.5 % churn). "
        "Recall matters most: a missed churner costs more than a retention offer.",
    )
    p = ProjectSeeder(svc, project.project_id)
    logreg = p.create_experiment("Logistic regression baseline", {"model": "logreg", "C": "1.0", "class_weight": "none"}).node_id
    p.finish(logreg, "Classification",
             {"accuracy": 0.79, "precision": 0.66, "recall": 0.52, "f1": 0.58, "roc_auc": 0.83})

    forest = p.branch_experiment(logreg, "Random forest 300 trees", []).node_id
    for key, value in {"model": "random-forest", "n_estimators": "300", "max_depth": "12"}.items():
        p.set_parameter(forest, key, value)
    p.finish(forest, "Classification", {"accuracy": 0.8, "precision": 0.67, "recall": 0.5, "f1": 0.57, "roc_auc": 0.85})

    xgb = p.create_experiment("XGBoost depth 6", {"model": "xgboost", "max_depth": "6", "eta": "0.05", "n_estimators": "800"}).node_id
    p.finish(xgb, "Classification", {"accuracy": 0.81, "precision": 0.68, "recall": 0.55, "f1": 0.61, "roc_auc": 0.87})
    p.add_attachment(xgb, "shap_top_features.svg", bar_chart_svg("Mean |SHAP|", {
        "contract": 0.62, "tenure": 0.48, "monthly_charges": 0.31, "fiber_optic": 0.22, "tech_support": 0.15}))

    smote = p.branch_experiment(xgb, "XGBoost + SMOTE").node_id
    p.set_parameter(smote, "resampling", "smote")
    p.finish(smote, "Classification", {"accuracy": 0.78, "precision": 0.57, "recall": 0.74, "f1": 0.64, "roc_auc": 0.87},
             "Recall +19 points for -11 points precision: worth it for the retention team.")

    tuned = p.branch_experiment(smote, "XGBoost + SMOTE, Optuna tuning").node_id
    p.set_parameter(tuned, "trials", "200")
    p.start_experiment(tuned)
    p.set_result_template(tuned, "Classification")
    p.record_metric(tuned, "recall", 0.76)
    p.record_metric(tuned, "roc_auc", 0.88)

    p.create_experiment("Stacked RF + XGBoost", {"meta_model": "logreg", "cv_folds": "5"}, [forest, smote])

    threshold = p.branch_experiment(smote, "Decision threshold 0.35").node_id
    p.set_parameter(threshold, "threshold", "0.35")
    return project.project_id


def seed_speech(svc: NotebookService) -> str:
    project = svc.create_project(
        "Speech commands (paused)",
        "Keyword spotting (35 words) on Google Speech Commands v2. Paused until the new microphone data arrives.",
    )
    p = ProjectSeeder(svc, project.project_id)
    cnn = p.create_experiment("CNN on MFCC", {"features": "mfcc-40", "model": "cnn", "lr": "0.001", "epochs": "30"}).node_id
    p.finish(cnn, "Training run", {"train_loss": 0.21, "val_loss": 0.34, "epochs": 30, "runtime_s": 1840})
    crnn = p.branch_experiment(cnn, "CRNN").node_id
    p.set_parameter(crnn, "model", "crnn")
    p.finish(crnn, "Training run", {"train_loss": 0.15, "val_loss": 0.27, "epochs": 30, "runtime_s": 2610})
    p.branch_experiment(crnn, "CRNN + SpecAugment").node_id
    svc.archive_project(project.project_id)
    return project.project_id


def main() -> None:
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else "demo_notebook")
    svc = NotebookService.open(folder)
    if svc.list_projects(include_archived=True):
        sys.exit(f"{folder} already contains projects; choose an empty folder.")
    for project_id in (seed_leaf(svc), seed_stock(svc), seed_sentiment(svc), seed_churn(svc), seed_speech(svc)):
        count = len(svc.list_experiments(project_id, include_archived=True))
        project = svc.get_project(project_id)
        print(f"{project.name}: {count} experiments" + (" (archived project)" if project.archived else ""))
    print(f"Demo notebook created in {folder.resolve()}.")


if __name__ == "__main__":
    main()
