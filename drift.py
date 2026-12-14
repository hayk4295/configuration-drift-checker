"""Compare a baseline with observed JSON or TOML settings, without modifying either."""
from __future__ import annotations

import argparse
from datetime import date, datetime, time
import json
import math
from pathlib import Path
import re
import sys
import tomllib

MAX_BYTES = 2 * 1024 * 1024
MISSING = object()
SENSITIVE = re.compile(r"password|passwd|secret|token|api[_.-]?key|private[_.-]?key|authorization|credentials", re.I)


def unique_object(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("Duplicate JSON object key")
        out[key] = value
    return out


def reject_constant(value):
    raise ValueError(f"Non-finite numeric constant {value} is not supported")


def validate(value, depth=0):
    if depth > 80:
        raise ValueError("Configuration is nested too deeply")
    if isinstance(value, dict):
        for k, v in value.items():
            k.encode("utf-8")  # Reject isolated Unicode surrogates.
            validate(v, depth + 1)
    elif isinstance(value, list):
        for v in value:
            validate(v, depth + 1)
    elif isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Non-finite numeric value is not supported")
    elif isinstance(value, str):
        value.encode("utf-8")


def load_config(path: Path):
    with path.open("rb") as handle:
        raw = handle.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError(f"Config exceeds the 2 MiB limit: {path}")
    if path.suffix.lower() == ".toml":
        data = tomllib.loads(raw.decode("utf-8"))
    elif path.suffix.lower() == ".json":
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object, parse_constant=reject_constant)
    else:
        raise ValueError("Configuration files must use .json or .toml")
    if not isinstance(data, dict):
        raise ValueError("The top-level configuration must be an object")
    validate(data)
    return data


def pointer(parts):
    return "".join("/" + x.replace("~", "~0").replace("/", "~1") for x in parts)


def parse_pointer(value):
    if not value.startswith("/") or re.search(r"~(?![01])", value):
        raise ValueError("Ignore rules must be JSON pointers such as /runtime/generated_at")
    return tuple(x.replace("~1", "/").replace("~0", "~") for x in value.split("/")[1:])


def prune(value, ignored, path=()):
    if isinstance(value, dict):
        return {key: prune(child, ignored, path + (key,))
                for key, child in value.items() if path + (key,) not in ignored}
    return value  # Arrays are intentionally compared as complete values.


def identical(left, right):
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(identical(v, right[k]) for k, v in left.items())
    if isinstance(left, list):
        return len(left) == len(right) and all(identical(x, y) for x, y in zip(left, right))
    return left == right


def safe_display(value, sensitive=False):
    if sensitive:
        return "[REDACTED]"
    if isinstance(value, dict):
        return {key: safe_display(item, bool(SENSITIVE.search(key))) for key, item in value.items()}
    if isinstance(value, list):
        return [safe_display(item) for item in value]
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    return value


def compare(baseline, observed, ignored=(), show_values=False):
    ignored = set(ignored)
    rows = []
    def walk(left, right, parts):
        if left is not MISSING and right is not MISSING and identical(left, right):
            return
        if isinstance(left, dict) and isinstance(right, dict):
            for key in sorted(left.keys() | right.keys()):
                walk(left.get(key, MISSING), right.get(key, MISSING), parts + (key,))
            return
        kind = "added" if left is MISSING else "missing" if right is MISSING else (
            "type_changed" if type(left) is not type(right) else "changed")
        row = {"path": pointer(parts), "status": kind}
        if show_values:
            redact = any(SENSITIVE.search(part) for part in parts)
            if left is not MISSING:
                row["baseline"] = safe_display(left, redact)
            if right is not MISSING:
                row["observed"] = safe_display(right, redact)
        rows.append(row)

    walk(prune(baseline, ignored), prune(observed, ignored), ())
    return {"in_sync": not rows, "changes": rows, "change_count": len(rows)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("observed", type=Path)
    parser.add_argument("--ignore", action="append", default=[], metavar="JSON_POINTER")
    parser.add_argument("--show-values", action="store_true")
    args = parser.parse_args(argv)
    try:
        base, current = (load_config(path) for path in (args.baseline, args.observed))
        report = compare(base, current, (parse_pointer(x) for x in args.ignore), args.show_values)
    except (ValueError, OSError, RecursionError) as exc:
        print(f"configuration-drift: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0 if report["in_sync"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
