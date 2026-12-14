# Configuration Drift Checker

Compare baseline and observed JSON/TOML files. Reports added, missing, changed, and type-changed settings using unambiguous JSON Pointer paths. Nothing is modified or sent anywhere.

Python 3.11+, standard library only.

## Reproduce the example

```text
python drift.py baseline.toml observed.json --ignore /runtime/generated_at
```

Expected: `/app/canary` is added and `/http/timeout_seconds` is changed. The command exits with **1**, which means drift was found. **0** means matching; **2** means invalid input or a read failure.

Object key order doesn't matter; array order does. Ignore options take exact object-key pointers; arrays are compared as whole values. For example, a key named `a/b` can be excluded as `/a~1b`. Values are omitted unless `--show-values` is requested. Common credential key names are masked even with that flag, but keyword masking does **not** replace reviewing outputs before sharing.

## Exercise

Make a copy of the observed example. Set `"timeout_seconds": 20` and remove the canary key, then rerun with your copy. You should see zero changes and exit code 0. Next change timeout to the string `"20"` and verify it is reported as a type change.

```text
python -m unittest discover -v
```
