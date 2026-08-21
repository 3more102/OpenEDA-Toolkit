# Run database and regression gates

OpenEDA v1.9 adds a dependency-free SQLite QoR database for reproducible run history.

```bash
openeda runs record build/runs.sqlite build/report.json --label baseline
openeda runs list build/runs.sqlite
openeda runs show build/runs.sqlite 1
openeda runs compare build/runs.sqlite 1 2 --thresholds regression.json
```

A project can record itself automatically:

```json
{
  "run_database": {
    "path": "build/runs.sqlite",
    "label": "candidate",
    "baseline_id": 1,
    "regression": {
      "area_percent": 5,
      "power_percent": 5,
      "wns_ns": 0.05,
      "wirelength_percent": 10
    },
    "fail_on_regression": true
  }
}
```

Regression gates compare only metrics present in both runs. Missing metrics are not invented.
