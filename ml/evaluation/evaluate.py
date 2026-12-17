"""Run with python -m ml.evaluation.evaluate from the repository root."""
import argparse
import json

import sklearn
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support

from backend.app.services.anomalies import (
    ISOLATION_FOREST_VERSION, MODEL_CONFIG, MODEL_VERSION,
    fit_baseline, fit_classifier, predict_sessions, score_sessions,
)
from backend.app.services.findings import evaluate_findings
from .scenarios import DATASET, chronological_group_split, generate


def metrics(expected, predicted):
    matrix = confusion_matrix(expected, predicted, labels=[False, True])
    tn, fp, _, _ = matrix.ravel()
    precision, recall, f1, _ = precision_recall_fscore_support(
        expected, predicted, average="binary", zero_division=0,
    )
    return dict(
        precision=float(precision), recall=float(recall), f1=float(f1),
        false_positive_rate=float(fp / (fp + tn)) if tn + fp else 0.0,
        confusion_matrix=matrix.tolist(),
    )


def class_distribution(rows):
    positives = sum(row.label == "anomalous" for row in rows)
    return {"anomalous": positives, "not_anomalous": len(rows) - positives}


def evaluate(seed: int) -> dict:
    scenarios = generate(seed)
    training, validation, test = chronological_group_split(scenarios)
    training_behaviors = [row.behavior for row in training]
    training_labels = {row.behavior.session_key: row.label for row in training}
    model, training_anomalies, training_normals = fit_classifier(training_behaviors, training_labels)
    if model is None:
        raise ValueError("Training split does not contain enough labels from each class")
    validation_predictions = predict_sessions(model, [row.behavior for row in validation])
    test_predictions = predict_sessions(model, [row.behavior for row in test])
    expected_validation = [row.label == "anomalous" for row in validation]
    expected_test = [row.label == "anomalous" for row in test]

    baseline = fit_baseline(training_behaviors)
    if baseline is None:
        raise ValueError("Insufficient variation in the training split for Isolation Forest")
    baseline_scores = score_sessions(baseline, [row.behavior for row in test])

    findings = evaluate_findings(DATASET, [event for row in test for event in row.events])
    event_sessions = {
        event.id: row.behavior.session_key
        for row in test
        for event in row.events
    }
    rule_flagged_sessions = {
        event_sessions[event_id]
        for item in findings.items
        for event_id in item.evidence_event_ids
        if event_id in event_sessions
    }
    rules = [row.behavior.session_key in rule_flagged_sessions for row in test]
    rf_test = [item.prediction == "anomalous" for item in test_predictions]
    isolation_forest = [item.score > 0 for item in baseline_scores]
    dedicated = next(row for row in test if row.pattern == "high_rate_66_failures_in_60ms")

    return dict(
        scope="Synthetic scenario labels are illustrative, not independently verified attack ground truth. Real-world accuracy is unmeasured.",
        seed=seed, sklearn_version=sklearn.__version__, model_version=MODEL_VERSION,
        isolation_forest_model_version=ISOLATION_FOREST_VERSION,
        model_configuration=MODEL_CONFIG,
        training_samples=len(training), validation_samples=len(validation), test_samples=len(test),
        training_class_distribution=class_distribution(training),
        validation_class_distribution=class_distribution(validation),
        test_class_distribution=class_distribution(test),
        training_label_counts={"anomalous": training_anomalies, "not_anomalous": training_normals},
        group_counts={
            "training": len({row.group_id for row in training}),
            "validation": len({row.group_id for row in validation}),
            "test": len({row.group_id for row in test}),
        },
        matrix_order="[[true negatives, false positives], [false negatives, true positives]]",
        validation=metrics(
            expected_validation,
            [item.prediction == "anomalous" for item in validation_predictions],
        ),
        supervised_random_forest=metrics(expected_test, rf_test),
        isolation_forest_baseline=metrics(expected_test, isolation_forest),
        rules_f01_f02_f03=metrics(expected_test, rules),
        dedicated_high_rate_case={
            "session_key": dedicated.behavior.session_key,
            "failed_attempts": dedicated.behavior.failed_attempts,
            "duration_seconds": dedicated.behavior.features.duration_seconds,
            "attempts_per_minute": dedicated.behavior.features.attempts_per_minute,
            "label": dedicated.label,
            "rule_flagged": dedicated.behavior.session_key in rule_flagged_sessions,
            "prediction": next(
                item.prediction for item in test_predictions
                if item.session_key == dedicated.behavior.session_key
            ),
        },
        by_pattern={
            name: dict(
                total=sum(row.pattern == name for row in test),
                expected_anomalous=sum(row.pattern == name and row.label == "anomalous" for row in test),
                model_flags=sum(row.pattern == name and flag for row, flag in zip(test, rf_test, strict=True)),
                isolation_forest_flags=sum(
                    row.pattern == name and flag for row, flag in zip(test, isolation_forest, strict=True)
                ),
                rule_flags=sum(row.pattern == name and flag for row, flag in zip(test, rules, strict=True)),
            )
            for name in (
                "routine", "legitimate_high_frequency", "high_rate_failure_burst",
                "high_rate_66_failures_in_60ms", "subtle_failure_pattern", "short_failure_sequence",
            )
        },
    )


def print_report(result: dict) -> None:
    print("CyberBee | Supervised session classification evaluation")
    print(f"{result['model_version']} | scikit-learn {result['sklearn_version']} | seed {result['seed']}")
    for split in ("training", "validation", "test"):
        counts = result[f"{split}_class_distribution"]
        print(
            f"{split.capitalize()}: {result[f'{split}_samples']} sessions across "
            f"{result['group_counts'][split]} groups | anomalous={counts['anomalous']}, "
            f"not anomalous={counts['not_anomalous']}"
        )
    print(result["scope"])

    methods = (
        ("Supervised Random Forest", result["supervised_random_forest"]),
        ("Isolation Forest baseline", result["isolation_forest_baseline"]),
        ("Rules F-01 to F-03", result["rules_f01_f02_f03"]),
    )
    print("\nHeld-out test metrics")
    print(f"{'Method':<20} {'Precision':>10} {'Recall':>10} {'F1':>10} {'False-positive rate':>20}")
    for name, scores in methods:
        print(
            f"{name:<20} {scores['precision']:>10.1%} {scores['recall']:>10.1%} "
            f"{scores['f1']:>10.3f} {scores['false_positive_rate']:>20.1%}"
        )

    print("\nConfusion matrix counts")
    print(f"{'Method':<20} {'True neg.':>10} {'False pos.':>10} {'False neg.':>10} {'True pos.':>10}")
    for name, scores in methods:
        (tn, fp), (fn, tp) = scores["confusion_matrix"]
        print(f"{name:<20} {tn:>10} {fp:>10} {fn:>10} {tp:>10}")

    print("\nDedicated 66-failure / 60-ms test")
    print(json.dumps(result["dedicated_high_rate_case"], sort_keys=True))

    print("\nTest results by scenario")
    print(f"{'Scenario':<34} {'N':>5} {'True +':>7} {'RF':>5} {'IF':>5} {'Rules':>6}")
    for pattern, counts in result["by_pattern"].items():
        label = pattern.replace("_", " ").capitalize()
        print(
            f"{label:<34} {counts['total']:>5} {counts['expected_anomalous']:>7} "
            f"{counts['model_flags']:>5} {counts['isolation_forest_flags']:>5} "
            f"{counts['rule_flags']:>6}"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=6219)
    parser.add_argument("--json", action="store_true", help="Output JSON with full model parameters")
    args = parser.parse_args()
    result = evaluate(args.seed)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print_report(result)
