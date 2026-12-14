import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from drift import compare, load_config, parse_pointer

ROOT = Path(__file__).resolve().parent


class DriftTests(unittest.TestCase):
    def test_nested_difference_types_and_ordered_arrays(self):
        left = {"a":{"types":1,"order":[1,2],"drop":"x"}}
        right = {"a":{"types":True,"order":[2,1],"new":None}}
        rows = compare(left,right)["changes"]
        self.assertEqual([(r["path"],r["status"]) for r in rows],
                         [("/a/drop","missing"),("/a/new","added"),("/a/order","changed"),("/a/types","type_changed")])

    def test_pointer_escaping_and_ignore(self):
        left = {"a/b":{"~z":1,"keep":1}}
        right = {"a/b":{"~z":8,"keep":2}}
        delta = compare(left,right,[parse_pointer("/a~1b/~0z")])
        self.assertEqual([r["path"] for r in delta["changes"]], ["/a~1b/keep"])
        with self.assertRaises(ValueError):
            parse_pointer("/a~2b")

    def test_ignores_object_subtree_and_preserves_empty_key(self):
        self.assertTrue(compare({"":1},{"":99},[parse_pointer("/")])["in_sync"])
        self.assertTrue(compare({"app":{"timestamp":1}},{"app":{"timestamp":2}},
                                [parse_pointer("/app")])["in_sync"])

    def test_values_absent_by_default_and_sensitive_values_remain_hidden(self):
        left = {"apiKey":"example-old","list":[{"password":"example-password"}]}
        right = {"apiKey":"example-new","list":[]}
        self.assertNotIn("baseline", compare(left,right)["changes"][0])
        text = json.dumps(compare(left,right,show_values=True))
        self.assertIn("[REDACTED]", text)
        self.assertNotIn("example-", text)

    def test_rejects_duplicate_json_key(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text('{"a":0,"a":1}',encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"Duplicate"):
                load_config(path)

    def test_cli_fixture_and_exit_status(self):
        example = ROOT
        command = [sys.executable, str(ROOT / "drift.py"), str(example / "baseline.toml")]
        drift = subprocess.run(command + [str(example / "observed.json"), "--ignore",
                               "/runtime/generated_at"], capture_output=True, text=True, timeout=10)
        self.assertEqual(drift.returncode, 1, drift.stderr)
        self.assertEqual(json.loads(drift.stdout)["change_count"], 2)
        same = subprocess.run(command + [str(example / "baseline.toml")], capture_output=True, text=True, timeout=10)
        self.assertEqual(same.returncode, 0, same.stderr)
        bad = subprocess.run(command + [str(example / "no-file.toml")], capture_output=True, text=True, timeout=10)
        self.assertEqual(bad.returncode, 2)
