"""Run with python -m ml.evaluation.evaluate from the repository root."""
import argparse
import json

import sklearn
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support

from backend.app.services.anomalies import MODEL_VERSION, fit_baseline, score_sessions
from backend.app.services.findings import evaluate_findings
from .scenarios import DATASET, generate


def metrics(expected, predicted):
    matrix = confusion_matrix(expected, predicted, labels=[False, True])
    tn, fp, _, _ = matrix.ravel()
    precision, recall, f1, _ = precision_recall_fscore_support(
        expected, predicted, average="binary", zero_division=0,
    )
    return dict(
        precision=float(precision), recall=float(recall), f1=float(f1),
        false_positive_rate=float(fp / (fp + tn)), confusion_matrix=matrix.tolist(),
    )


def evaluate(seed: int) -> dict:
    scenarios = generate(seed)
    held_out = scenarios[80:]
    cutoff = held_out[0].behavior.started_at
    baseline = [row.behavior for row in scenarios[:80] if row.behavior.ended_at < cutoff]
    model = fit_baseline(baseline)
    if model is None:
        raise ValueError("Insufficient historical data in evaluation fixture")
    scores = score_sessions(model, [row.behavior for row in held_out])
    findings = evaluate_findings(DATASET, [event for row in held_out for event in row.events])
    flagged_events = {event_id for item in findings.items for event_id in item.evidence_event_ids}
    expected = [row.pattern != "ordinary" for row in held_out]
    ai = [item.score > 0 for item in scores]
    rules = [any(event.id in flagged_events for event in row.events) for row in held_out]

    return dict(
        scope="Independent labeled synthetic scenarios. Real-world accuracy is unmeasured.",
        seed=seed, sklearn_version=sklearn.__version__, model_version=MODEL_VERSION,
        model_configuration=model.get_params(), training_cutoff=cutoff.isoformat(),
        training_samples=len(baseline), evaluated_samples=len(held_out),
        matrix_order="[[true negatives, false positives], [false negatives, true positives]]",
        isolation_forest=metrics(expected, ai), rules_f01_f02_f03=metrics(expected, rules),
        by_pattern={
            name: dict(
                total=sum(row.pattern == name for row in held_out),
                ai_flags=sum(row.pattern == name and flag for row, flag in zip(held_out, ai, strict=True)),
                rule_flags=sum(row.pattern == name and flag for row, flag in zip(held_out, rules, strict=True)),
            )
            for name in ("ordinary", "burst", "short_failure_sequence")
        },
    )


def print_report(result: dict) -> None:
    print("CyberBee | Session anomaly evaluation")
    print(f"{result['model_version']} | scikit-learn {result['sklearn_version']} | seed {result['seed']}")
    print(f"Training: {result['training_samples']} sessions | Held out: {result['evaluated_samples']} sessions")
    print(f"Training cutoff: {result['training_cutoff']}")
    print(result["scope"])

    methods = (
        ("Isolation Forest", result["isolation_forest"]),
        ("Rules F-01 to F-03", result["rules_f01_f02_f03"]),
    )
    print("\nDetection metrics")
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

    print("\nFlags by scenario")
    print(f"{'Scenario':<26} {'Sessions':>8} {'AI flags':>9} {'Rule flags':>11}")
    for pattern, counts in result["by_pattern"].items():
        label = pattern.replace("_", " ").capitalize()
        print(f"{label:<26} {counts['total']:>8} {counts['ai_flags']:>9} {counts['rule_flags']:>11}")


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
