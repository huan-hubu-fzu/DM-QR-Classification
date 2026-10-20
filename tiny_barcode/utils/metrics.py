from __future__ import annotations

from typing import Dict, List

import numpy as np


def confusion_matrix_np(y_true, y_pred, num_classes: int) -> np.ndarray:
    y_true = np.asarray(y_true, dtype=np.int64)
    y_pred = np.asarray(y_pred, dtype=np.int64)
    cm = np.zeros((num_classes, num_classes), dtype=np.int64)
    for t, p in zip(y_true, y_pred):
        if 0 <= t < num_classes and 0 <= p < num_classes:
            cm[t, p] += 1
    return cm


def classification_metrics(y_true, y_pred, num_classes: int = 2) -> Dict[str, float | List[List[int]]]:
    """Return Accuracy, BalancedAcc, macro Precision/Recall/F1 and confusion matrix.

    Values are in percentage form, e.g. 99.75 means 99.75%.
    """
    cm = confusion_matrix_np(y_true, y_pred, num_classes)
    total = cm.sum()
    acc = np.trace(cm) / max(total, 1)

    recalls = []
    precisions = []
    f1s = []
    for c in range(num_classes):
        tp = cm[c, c]
        fn = cm[c, :].sum() - tp
        fp = cm[:, c].sum() - tp
        recall = tp / max(tp + fn, 1)
        precision = tp / max(tp + fp, 1)
        f1 = 2 * precision * recall / max(precision + recall, 1e-12)
        recalls.append(recall)
        precisions.append(precision)
        f1s.append(f1)

    return {
        'accuracy': float(acc * 100.0),
        'balanced_acc': float(np.mean(recalls) * 100.0),
        'precision': float(np.mean(precisions) * 100.0),
        'recall': float(np.mean(recalls) * 100.0),
        'f1': float(np.mean(f1s) * 100.0),
        'confusion_matrix': cm.tolist(),
    }


def format_metrics(prefix: str, metrics: Dict[str, float | List[List[int]]]) -> str:
    return (
        f"{prefix} Accuracy: {metrics['accuracy']:.4f}% | "
        f"BalancedAcc: {metrics['balanced_acc']:.4f}% | "
        f"Precision: {metrics['precision']:.4f}% | "
        f"Recall: {metrics['recall']:.4f}% | "
        f"F1: {metrics['f1']:.4f}%"
    )
