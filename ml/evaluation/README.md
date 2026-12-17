# Supervised session classifier: evaluation and operation

## What is being measured

The production model is `session-rf-v1`, a deterministic scikit-learn
`RandomForestClassifier` trained only on explicitly labeled session examples.
Random Forest is a pragmatic model for this tabular feature set: it captures
nonlinear count/rate/outcome interactions, does not require feature scaling, and
supports class-weighted trees. The previous Isolation Forest is retained only
as an unsupervised comparator; the comparison uses the same held-out sessions.
F-01–F-03 are also measured on those same sessions.

The reproducible generator creates 300 sessions grouped into 30 chronological
campaign groups. Whole groups are assigned, in time order, to 180 training
sessions (18 groups), 60 validation sessions (6 groups), and 60 test sessions
(6 groups). Model fitting uses training labels only. Parameters and the
classifier's default class decision are fixed before evaluation; validation
metrics are reported without tuning, and test results are not used for model
selection or threshold tuning.

Scenarios include routine login failures, short failure sequences, legitimate
high-frequency successful logins, subtle failure patterns, 60–66-failure
sub-second bursts, and an exact 66-failures-in-60-ms test session. Synthetic
labels describe the generated scenario, not independently verified attack
ground truth. Precision, recall, F1, confusion matrix, false-positive rate,
class distributions, and sample counts measure only this fixture. They do not
establish real-world accuracy.

With seed `6219` and scikit-learn `1.7.2`, the held-out test contains 12
anomalous and 48 not-anomalous sessions. Random Forest scores precision 100%,
recall 100%, F1 1.000, and a 0% false-positive rate (confusion matrix
`[[48, 0], [0, 12]]`). The legacy Isolation Forest scores 44.4% precision,
33.3% recall, F1 0.381, and a 10.4% false-positive rate
(`[[43, 5], [8, 4]]`). Rules F-01–F-03 score 33.3% precision, 100% recall,
F1 0.500, and a 50% false-positive rate (`[[24, 24], [0, 12]]`).
These findings are joined to sessions through their evidence event IDs; a
finding can therefore flag more than its originating synthetic session when
its evidence window spans multiple sessions. The 66-failure/60-ms scenario
was detected by all three methods. These synthetic metrics must not be
presented as real-traffic accuracy.

The legacy feature vector used `attempts * 60 / max(duration_seconds, 1)`,
making a 66-attempt, 60-ms session look like 3,960 attempts/minute rather than
66,000. A controlled reproduction still flagged the session with 60 routine
baseline rows, so this feature defect alone does not explain the reported
demonstration result. Adding 10 similar bursts to that baseline caused the
same target to fall inside Isolation Forest's 5%-contamination decision
boundary and be labeled normal. This reproduces the model's baseline
distribution sensitivity, but the original demonstration's training rows are
unavailable, so the exact cause of that individual result remains unverified.

The UI deliberately does not show `predict_proba`: the model has not been
calibrated against representative operational data. A predicted anomaly is a
triage signal, not a confirmed attack.

## Train the application model

The migration adds `session_behavior_labels`, keyed by dataset and session.
Use the Sessions view's **Analyze with AI** panel to set one of `anomalous`,
`not_anomalous`, or `unlabeled`, then save. The same operation is available via
`PUT /api/v1/datasets/{dataset_id}/anomalies/labels`. Operator labels are
annotations; they should not be called verified unless separately reviewed.
The seed inserts examples with `label_source=synthetic_fixture`, which the model
uses for the demo but the docs do not represent as ground truth. Predictions
are separate and never become labels. At least five training labels per class
are required.

Example Windows PowerShell commands, run in the VS Code terminal from the
repository root after setting up and starting Compose:

```powershell
# Apply the migration and idempotently ensure the labeled synthetic demo data.
docker compose up -d --build --wait --wait-timeout 120
docker compose exec -T backend python -m backend.app.seed

# Authenticate using the local operator password created by scripts/setup.py.
$api = "http://localhost:8000/api/v1"
$origin = "http://localhost:8000"
$datasetId = "5d5c596f-e689-47c6-961a-c23471f7da41"
$password = Read-Host "Operator password"
$web = New-Object Microsoft.PowerShell.Commands.WebRequestSession
Invoke-RestMethod -Uri "$api/auth/login" -Method Post -WebSession $web `
  -Headers @{ Origin = $origin } -ContentType "application/json" `
  -Body (@{ username = "operator"; password = $password } | ConvertTo-Json)

# Train on labeled sessions and classify unlabeled sessions.
Invoke-RestMethod -Uri "$api/datasets/$datasetId/anomalies/train" -Method Post `
  -WebSession $web -Headers @{ Origin = $origin }
do {
  Start-Sleep -Seconds 1
  $analysis = Invoke-RestMethod -Uri "$api/datasets/$datasetId/anomalies" -WebSession $web
} while ($analysis.status -eq "training")
$analysis | ConvertTo-Json -Depth 8

# Inspect explicit label counts and provenance directly in PostgreSQL.
docker compose exec -T db psql -U cyberbee -d cyberbee -c `
  "SELECT label, label_source, count(*) FROM session_behavior_labels WHERE dataset_id = '$datasetId' GROUP BY label, label_source ORDER BY label, label_source;"

# Reproducibly evaluate and compare RF, the old Isolation Forest, and rules.
docker compose exec -T backend python -m ml.evaluation.evaluate --seed 6219
docker compose exec -T backend python -m ml.evaluation.evaluate --seed 6219 --json
```

To add a reviewed annotation from PowerShell, select the existing session in
the session UI or supply its exact session key:

```powershell
$labelBody = @{ session_key = "behavior-demo-64"; label = "anomalous" } | ConvertTo-Json
Invoke-RestMethod -Uri "$api/datasets/$datasetId/anomalies/labels" -Method Put `
  -WebSession $web -Headers @{ Origin = $origin } -ContentType "application/json" `
  -Body $labelBody
```

Changing or removing a label requires an explicit update to `unlabeled` or the
corrected class. Inference results do not alter this table. Per-session
assessment trains from labeled sessions in the same dataset that ended before
the target's first event and excludes the target itself.

## Inspecting/evaluating changes

`docker compose exec -T backend python -m pytest -q backend/tests/test_anomalies.py backend/tests/test_session_assessment.py backend/tests/test_foundation.py`

`docker compose exec -T frontend npm test`

The benchmark output includes validation metrics and final held-out test
metrics with class counts and confusion matrices. Record the generated output
when reporting a change; do not copy synthetic fixture numbers into claims
about production traffic.
