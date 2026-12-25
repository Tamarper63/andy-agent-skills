"""Tests of the scanners, the review ledger, its renderer and the answer contract of reviewing-code-security.

Every case builds its project folder in a temporary directory and calls the skill's own scripts by import.
No test uses the network: the OSV lookup is tested with a replaced urlopen. Fake secrets are assembled
from parts so that this file holds no contiguous key that a secret scanner or push protection would report.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

SKILL = Path(__file__).resolve().parents[1] / "skills" / "reviewing-code-security"
SCRIPTS = SKILL / "scripts"
sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPTS))
import check_answer  # noqa: E402
import check_security_review as csr  # noqa: E402
import find_security_sinks as fss  # noqa: E402
import list_dependencies as ld  # noqa: E402
import scan_secrets as ss  # noqa: E402

CONTRACT = SCRIPTS / "answer-contract.json"
AWS_KEY = "AKIA" + "Q7ZT3LMN5XWB2KDF"
AWS_SECRET = "wJ9rT2xLq8VbN4mZ7cHs" + "1KdP6fGy3UeA0oRiXtWn"
DB_PASSWORD = "Tr0ub4dor" + "-Prod-2026"
GH_TOKEN = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
URL_PASSWORD = "S3cretPassw0rd" + "99"
KEY_BODY = "MIIEvQIBADANBgkqhkiG9w0BAQEFAASC" + "BKcwggSjAgEAAoIBAQC7"


def quiet(function, *args):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return function(*args)


def captured(function, *args) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = function(*args)
    return code, out.getvalue(), err.getvalue()


def write(root: Path, files: dict[str, str]) -> None:
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


class TempCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.root = self.tmp / "project"
        self.root.mkdir()
        self.work = self.tmp / "work"
        self.work.mkdir()


# ---------------------------------------------------------------- sink rules and scan

BAD_PY = """import os, pickle, subprocess, yaml, hashlib, random, requests, jwt
from flask import request

def handler():
    name = request.args.get("name")
    cur.execute(f"SELECT * FROM users WHERE name = '{name}'")
    os.system("ping -c 1 " + name)
    subprocess.run(name, shell=True)
    result = eval(name)
    obj = pickle.loads(request.data)
    cfg = yaml.load(request.data)
    r = requests.get(request.args["url"])
    requests.get(url, verify=False)
    digest = hashlib.md5(name.encode()).hexdigest()
    token = "".join(random.choices(ALPHABET, k=32))
    claims = jwt.decode(t, options={"verify_signature": False})
    return send_file(os.path.join(BASE, request.args["file"]))

DEBUG = True
"""
BAD_JS = """const { exec } = require("child_process");
app.get("/x", (req, res) => {
  db.query(`SELECT * FROM users WHERE id = ${req.params.id}`);
  exec(`ping -c 1 ${req.query.host}`);
  el.innerHTML = req.query.bio;
  const f = new Function("a", req.body.code);
  const agent = new https.Agent({ rejectUnauthorized: false });
  const token = Math.random().toString(36);
});
app.use(cors());
"""
SAFE_PY = """import ast, subprocess, yaml, secrets
# result = eval(user_input)  -- a comment is not a sink
def handler(name):
    cur.execute("SELECT * FROM users WHERE name = %s", (name,))
    cur.execute("SELECT COUNT(*) FROM users WHERE name LIKE ?", (name,))
    subprocess.run(["ping", "-c", "1", name], check=True)
    cfg = yaml.safe_load(text)
    value = ast.literal_eval(text)
    model.eval()
    token = secrets.token_urlsafe(32)
    return requests.get("https://api.example.com/v1/items", timeout=5)
"""
SAFE_JS = """el.textContent = comment;
db.query("SELECT * FROM users WHERE id = $1", [id]);
const rows = await sql`SELECT * FROM users WHERE id = ${id}`;
execFile("ping", ["-c", "1", host], cb);
const m = /a(b)/.exec(text);
"""


class SinkRuleTests(unittest.TestCase):
    def test_rules_are_valid_and_every_example_holds(self) -> None:
        data = fss.load_rules(fss.DEFAULT_RULES)
        self.assertEqual(fss.rules_errors(data), [])

    def test_rules_document_is_current(self) -> None:
        data = fss.load_rules(fss.DEFAULT_RULES)
        self.assertEqual((SKILL / "references" / "sink-rules.md").read_text(encoding="utf-8"), fss.rules_markdown(data))
        self.assertEqual(quiet(fss.main, ["rules-doc", "--check"]), 0)

    def test_rule_cwes_are_in_the_verified_vocabulary(self) -> None:
        checklist = csr.load_checklist()
        for rule in fss.load_rules(fss.DEFAULT_RULES)["rules"]:
            if rule["kind"] == "sink":
                self.assertIn(rule["cwe"], checklist["cwe"], rule["id"])

    def test_broken_example_is_reported(self) -> None:
        data = fss.load_rules(fss.DEFAULT_RULES)
        data["rules"][0]["examples"]["no_match"].append(data["rules"][0]["examples"]["match"][0])
        self.assertTrue(any("matches its counter-example" in e for e in fss.rules_errors(data)))


class PatternSpeedTests(unittest.TestCase):
    """Every secret pattern and sink rule stays fast on long lines (embedded base64, hex, generated code):
    a scan reads files of up to 2 MB, and a pattern that backtracks on one long line would never finish."""

    LINES = {"key characters": "a" * 20000, "repeated secret word": "token" * 4000, "base64": "Ab3+/9xZ" * 5000,
             "hex": "0123456789abcdef" * 2500, "unterminated SQL string": '"' + "select a from " * 1500,
             "long identifier": "x_" * 20000 + " = 'abcd'"}

    def test_each_pattern_is_fast_on_long_lines(self) -> None:
        import time
        patterns = [("QUOTED_ASSIGNMENT", ss.QUOTED_ASSIGNMENT), ("CONFIG_ASSIGNMENT", ss.CONFIG_ASSIGNMENT),
                    ("ENTROPY_ASSIGNMENT", ss.ENTROPY_ASSIGNMENT)]
        patterns += [(rule["id"], re.compile(rule["pattern"])) for rule in fss.load_rules(fss.DEFAULT_RULES)["rules"]]
        for label, text in self.LINES.items():
            for name, pattern in patterns:
                start = time.perf_counter()
                list(pattern.finditer(text))
                self.assertLess(time.perf_counter() - start, 1.0, f"{name} on a line of {label}")


class SinkScanTests(TempCase):
    def scan(self, *extra: str) -> dict:
        output = self.work / "sinks.json"
        self.assertEqual(quiet(fss.main, ["scan", str(self.root), "--output", str(output), *extra]), 0)
        return json.loads(output.read_text(encoding="utf-8"))

    def test_known_bad_python_and_javascript_are_found(self) -> None:
        write(self.root, {"app.py": BAD_PY, "web/server.js": BAD_JS})
        rules = {h["rule"] for h in self.scan()["hits"] if h["kind"] == "sink"}
        for expected in ("py-sql-fstring", "py-shell-command", "py-dynamic-code", "py-unsafe-deserialization",
                         "py-yaml-unsafe-load", "py-http-request-input", "py-tls-verification-off", "py-weak-hash",
                         "py-insecure-random", "py-jwt-verification-off", "py-path-from-request", "py-debug-enabled",
                         "js-sql-template", "js-shell-command", "js-html-injection", "js-dynamic-code",
                         "js-tls-verification-off", "js-insecure-random", "any-cors-wildcard"):
            self.assertIn(expected, rules)

    def test_hit_shape_and_sources(self) -> None:
        write(self.root, {"app.py": BAD_PY})
        result = self.scan()
        hit = next(h for h in result["hits"] if h["rule"] == "py-sql-fstring")
        self.assertEqual(hit["id"], "sink:py-sql-fstring@app.py:6")
        self.assertEqual((hit["cwe"], hit["asvs"], hit["file"], hit["line"]), ("CWE-89", "V1.2.4", "app.py", 6))
        self.assertIn("cur.execute(f", hit["text"])
        self.assertTrue(any(h["kind"] == "source" and h["line"] == 5 for h in result["hits"]))
        self.assertEqual(result["format"], fss.FORMAT)

    def test_safe_forms_and_comments_are_not_candidates(self) -> None:
        write(self.root, {"safe.py": SAFE_PY, "safe.js": SAFE_JS})
        self.assertEqual([h["id"] for h in self.scan()["hits"] if h["kind"] == "sink"], [])

    def test_third_party_folders_are_skipped_and_listed(self) -> None:
        write(self.root, {"node_modules/lib/index.js": "eval(x)\n", "app.min.js": "eval(x)\n", "app.py": "x = 1\n"})
        result = self.scan()
        self.assertEqual(result["hits"], [])
        self.assertIn("node_modules/", [s["path"] for s in result["skipped"]])
        self.assertIn("app.min.js", [s["path"] for s in result["skipped"]])

    def test_change_inventory_limits_the_scan_and_marks_added_lines(self) -> None:
        write(self.root, {"app.py": BAD_PY, "other.py": "eval(x)\n"})
        change = {"format": "andy-agent-skills/change-inventory", "files": [
            {"path": "app.py", "status": "M", "binary": False, "added_lines": [6]},
            {"path": "gone.py", "status": "D", "binary": False, "added_lines": []}]}
        (self.work / "change.json").write_text(json.dumps(change), encoding="utf-8")
        result = self.scan("--changes", str(self.work / "change.json"))
        self.assertEqual({h["file"] for h in result["hits"]}, {"app.py"})
        flags = {h["line"]: h["added_line"] for h in result["hits"]}
        self.assertTrue(flags[6])
        self.assertFalse(flags[7])
        self.assertEqual(result["scope"]["mode"], "changes")

    @unittest.skipIf(os.name == "nt", "symbolic links need extra privileges on Windows")
    def test_change_inventory_paths_never_lead_out_of_the_root(self) -> None:
        # A change inventory comes from the reviewed material: a `..` path, an absolute path or a committed
        # symbolic link must not make either scanner read a file outside the root.
        outside = self.tmp / "outside"
        write(outside, {"leak.py": f'import os\nos.system(cmd)\nTOKEN = "{GH_TOKEN}"\n'})
        write(self.root, {"app.py": "print('ok')\n"})
        (self.root / "link.py").symlink_to(outside / "leak.py")
        (self.root / "linked").symlink_to(outside, target_is_directory=True)
        paths = ["../outside/leak.py", str(outside / "leak.py"), "link.py", "linked/leak.py", "app.py"]
        change = {"format": "andy-agent-skills/change-inventory",
                  "files": [{"path": p, "status": "M", "binary": False, "added_lines": [1, 2, 3]} for p in paths]}
        (self.work / "change.json").write_text(json.dumps(change), encoding="utf-8")
        sinks = self.scan("--changes", str(self.work / "change.json"))
        quiet(ss.main, [str(self.root), "--changes", str(self.work / "change.json"),
                        "--output", str(self.work / "changes-secrets.json")])
        secrets = json.loads((self.work / "changes-secrets.json").read_text(encoding="utf-8"))
        for result in (sinks, secrets):
            self.assertEqual(result["hits"], [])
            skipped = {s["path"]: s["reason"] for s in result["skipped"]}
            self.assertEqual(sorted(skipped), sorted(paths[:4]))
            self.assertIn("symbolic link", skipped["link.py"])
            self.assertIn("symbolic link", skipped["linked/leak.py"])
            self.assertIn("outside the root", skipped["../outside/leak.py"])
        # A secret hit that names a file outside the root is never read back.
        self.assertIsNone(ss.read_value(self.root, {"file": "../outside/leak.py", "value_line": 3, "column_start": 9,
                                                    "column_end": 9 + len(GH_TOKEN), "fingerprint": ""}, "00"))

    def test_unreadable_root_is_reported_as_not_run(self) -> None:
        code, _, err = captured(fss.main, ["scan", str(self.tmp / "missing")])
        self.assertEqual(code, 3)
        self.assertIn("did not run", err)


# ---------------------------------------------------------------- secrets

class SecretScanTests(TempCase):
    FILES = {
        "config/settings.py": f'AWS_ACCESS_KEY_ID = "{AWS_KEY}"\nAWS_SECRET_ACCESS_KEY = "{AWS_SECRET}"\n',
        "config/database.yaml": f"production:\n  password: {DB_PASSWORD}\n",
        "deploy.sh": f'export GITHUB_TOKEN="{GH_TOKEN}"\n',
        "client.py": f'requests.get("https://svc:{URL_PASSWORD}@api.example.com/x")\n',
        "keys/id_rsa": f"-----BEGIN RSA PRIVATE KEY-----\n{KEY_BODY}\n-----END RSA PRIVATE KEY-----\n",
    }
    VALUES = (AWS_KEY, AWS_SECRET, DB_PASSWORD, GH_TOKEN, URL_PASSWORD, KEY_BODY)

    def test_kinds_are_found_and_no_value_is_ever_written(self) -> None:
        write(self.root, self.FILES)
        output = self.work / "secrets.json"
        code, out, err = captured(ss.main, [str(self.root), "--output", str(output)])
        self.assertEqual(code, 0)
        code2, out2, err2 = captured(ss.main, [str(self.root)])  # JSON on stdout
        self.assertEqual(code2, 0)
        written = output.read_text(encoding="utf-8")
        for value in self.VALUES:
            for stream in (out, err, out2, err2, written):
                self.assertNotIn(value, stream)
        scan = json.loads(written)
        hits = scan["hits"]
        self.assertEqual({h["kind"] for h in hits}, {"aws-access-key-id", "aws-secret-access-key", "assigned-secret",
                                                     "github-token", "url-credentials", "private-key"})
        key = next(h for h in hits if h["kind"] == "aws-access-key-id")
        self.assertEqual(key["id"], "secret:aws-access-key-id@config/settings.py:1")
        self.assertNotIn("preview", key)
        self.assertEqual(key["length"], 20)
        self.assertEqual(key["fingerprint"], ss.fingerprint(AWS_KEY, scan["fingerprint_key"]))
        self.assertEqual(ss.read_value(self.root, key, scan["fingerprint_key"]), AWS_KEY)
        private = next(h for h in hits if h["kind"] == "private-key")
        self.assertEqual((private["line"], private["value_line"]), (1, 2))

    def test_placeholders_are_not_reported(self) -> None:
        write(self.root, {"settings.py": 'DB_PASSWORD = "${DB_PASSWORD}"\napi_key = "<your-api-key>"\n'
                                         'password = "changeme"\nSECRET_KEY = os.environ["SECRET_KEY"]\n'
                                         'password_field = "password_input"\nTOKEN_URL = "https://auth.example.com/token"\n',
                          ".env.example": "API_TOKEN=xxxxxxxxxxxx\n"})
        self.assertEqual(ss.scan(self.root, [], None)["hits"], [])

    def test_p6_17_no_part_of_the_value_and_no_unkeyed_hash_is_written(self) -> None:
        weak = "hunter" + "2x"
        write(self.root, {"settings.py": f'admin_password = "{weak}"\n'})
        scan = ss.scan(self.root, [], None)
        hit = scan["hits"][0]
        text = json.dumps(scan)
        self.assertNotIn(weak[:2] + "*", text)  # the old preview showed the first characters
        self.assertNotIn(hashlib.sha256(weak.encode()).hexdigest(), text)  # a dictionary guess cannot be confirmed
        self.assertTrue(hit["fingerprint"].startswith("hmac-sha256:"))
        self.assertEqual(ss.read_value(self.root, hit, scan["fingerprint_key"]), weak)
        self.assertIsNone(ss.read_value(self.root, hit, ss.new_key()))  # another key does not confirm the value
        again = ss.scan(self.root, [], None)
        self.assertNotEqual(again["hits"][0]["fingerprint"], hit["fingerprint"])  # a new key for each scan

    def test_a_changed_value_no_longer_reads_back(self) -> None:
        write(self.root, self.FILES)
        scan = ss.scan(self.root, [], None)
        hit = next(h for h in scan["hits"] if h["kind"] == "aws-access-key-id")
        self.assertEqual(ss.read_value(self.root, hit, scan["fingerprint_key"]), AWS_KEY)
        write(self.root, {"config/settings.py": 'AWS_ACCESS_KEY_ID = "AKIA' + "B" * 16 + '"\n'})
        self.assertIsNone(ss.read_value(self.root, hit, scan["fingerprint_key"]))


# ---------------------------------------------------------------- dependencies

class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class DependencyTests(TempCase):
    FILES = {
        "requirements.txt": "flask==3.0.3\nrequests>=2.0  # not pinned\n-r dev.txt\nPyYAML[extra]==5.3 ; python_version>'3'\n",
        "Pipfile.lock": json.dumps({"default": {"django": {"version": "==4.2.1"}}, "develop": {"pytest": {"version": "==8.0.0"}}}, indent=2),
        "poetry.lock": '[[package]]\nname = "jinja2"\nversion = "3.1.2"\n\n[package.dependencies]\nmarkupsafe = ">=2.0"\n\n[[package]]\nname = "markupsafe"\nversion = "2.1.3"\n',
        "web/package-lock.json": json.dumps({"lockfileVersion": 3, "packages": {
            "": {"name": "web", "version": "1.0.0"},
            "node_modules/lodash": {"version": "4.17.20"},
            "node_modules/@scope/pkg": {"version": "1.2.3", "dev": True},
            "node_modules/a/node_modules/b": {"version": "0.1.0"},
            "node_modules/local": {"link": True}}}, indent=2),
        "old/package-lock.json": json.dumps({"lockfileVersion": 1, "dependencies": {"x": {"version": "1.0.0"}}}),
        "ui/yarn.lock": '# yarn lockfile v1\n\n"@babel/core@^7.0.0", "@babel/core@^7.1.0":\n  version "7.22.5"\n\nleft-pad@^1.3.0:\n  version "1.3.0"\n',
        "berry/yarn.lock": "__metadata:\n  version: 6\n",
        "svc/go.sum": "golang.org/x/text v0.3.0 h1:abc=\ngolang.org/x/text v0.3.0/go.mod h1:def=\ngithub.com/pkg/errors v0.9.1/go.mod h1:ghi=\n",
    }

    def listing(self) -> dict:
        write(self.root, self.FILES)
        with mock.patch.object(ld.urllib.request, "urlopen", side_effect=AssertionError("network used without --osv")):
            return ld.scan(self.root, [], False, ld.OSV_ENDPOINT, 5)

    def test_every_format_is_parsed_without_network_by_default(self) -> None:
        result = self.listing()
        found = {(p["ecosystem"], p["name"], p["version"], p["file"]) for p in result["packages"]}
        for expected in [("PyPI", "flask", "3.0.3", "requirements.txt"), ("PyPI", "requests", None, "requirements.txt"),
                         ("PyPI", "PyYAML", "5.3", "requirements.txt"), ("PyPI", "django", "4.2.1", "Pipfile.lock"),
                         ("PyPI", "pytest", "8.0.0", "Pipfile.lock"), ("PyPI", "jinja2", "3.1.2", "poetry.lock"),
                         ("PyPI", "markupsafe", "2.1.3", "poetry.lock"), ("npm", "lodash", "4.17.20", "web/package-lock.json"),
                         ("npm", "@scope/pkg", "1.2.3", "web/package-lock.json"), ("npm", "b", "0.1.0", "web/package-lock.json"),
                         ("npm", "@babel/core", "7.22.5", "ui/yarn.lock"), ("npm", "left-pad", "1.3.0", "ui/yarn.lock"),
                         ("Go", "golang.org/x/text", "v0.3.0", "svc/go.sum")]:
            self.assertIn(expected, found)
        self.assertNotIn("github.com/pkg/errors", {p["name"] for p in result["packages"]})
        self.assertNotIn("local", {p["name"] for p in result["packages"]})
        self.assertTrue(any("old/package-lock.json" in n for n in result["notes"]))
        self.assertTrue(any("berry/yarn.lock" in n for n in result["notes"]))
        self.assertEqual({p["status"] for p in result["packages"]}, {"not-queried"})
        self.assertEqual(result["osv"]["status"], "not-run")
        lodash = next(p for p in result["packages"] if p["name"] == "lodash")
        self.assertEqual(lodash["line"], 8)
        self.assertEqual(lodash["id"], "dep:npm:lodash@4.17.20")

    def test_osv_results_are_attached_in_order(self) -> None:
        write(self.root, {"requirements.txt": "flask==3.0.3\nPyYAML==5.3\nrequests>=2\n"})
        sent = {}

        def fake(request, timeout):
            sent["body"] = json.loads(request.data.decode("utf-8"))
            sent["url"], sent["timeout"] = request.full_url, timeout
            return FakeResponse(json.dumps({"results": [{}, {"vulns": [{"id": "PYSEC-2021-142", "modified": "x"},
                                                                       {"id": "GHSA-8q59-q68h-6hv4", "modified": "y"}]}]}).encode())

        with mock.patch.object(ld.urllib.request, "urlopen", side_effect=fake):
            result = ld.scan(self.root, [], True, ld.OSV_ENDPOINT, 7)
        self.assertEqual(sent["url"], "https://api.osv.dev/v1/querybatch")
        self.assertEqual(sent["timeout"], 7)
        self.assertEqual(sent["body"]["queries"], [
            {"package": {"name": "flask", "ecosystem": "PyPI"}, "version": "3.0.3"},
            {"package": {"name": "PyYAML", "ecosystem": "PyPI"}, "version": "5.3"}])
        status = {p["name"]: (p["status"], p["vulns"]) for p in result["packages"]}
        self.assertEqual(status["flask"], ("no-osv-record", []))
        self.assertEqual(status["PyYAML"], ("osv-records", ["GHSA-8q59-q68h-6hv4", "PYSEC-2021-142"]))
        self.assertEqual(status["requests"], ("not-queried", []))
        self.assertEqual(result["osv"]["status"], "ok")

    def test_network_failure_marks_every_package_unavailable(self) -> None:
        write(self.root, {"requirements.txt": "flask==3.0.3\nPyYAML==5.3\n"})
        for failure in (urllib.error.URLError("no route"), TimeoutError("timed out"),
                        FakeResponse(b'{"results": []}'), FakeResponse(b"not json")):
            with self.subTest(failure=repr(failure)):
                side = (lambda *a, **k: failure) if isinstance(failure, FakeResponse) else failure
                with mock.patch.object(ld.urllib.request, "urlopen", side_effect=side):
                    result = ld.scan(self.root, [], True, ld.OSV_ENDPOINT, 1)
                self.assertEqual({p["status"] for p in result["packages"]}, {"UNAVAILABLE"})
                self.assertEqual(result["osv"]["status"], "UNAVAILABLE")
                self.assertTrue(result["osv"]["error"])
                if isinstance(failure, FakeResponse):
                    failure.seek(0)

    def test_cli_writes_the_list_and_refuses_a_plain_http_endpoint(self) -> None:
        write(self.root, {"requirements.txt": "flask==3.0.3\n"})
        output = self.work / "deps.json"
        self.assertEqual(quiet(ld.main, [str(self.root), "--output", str(output)]), 0)
        self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["summary"]["packages"], 1)
        self.assertEqual(quiet(ld.main, [str(self.root), "--osv", "--osv-endpoint", "http://osv.example"]), 2)


class ScanOutputTests(TempCase):
    """A scan output never replaces a file the scan read; a new file, even under the root, is allowed."""

    def setUp(self) -> None:
        super().setUp()
        write(self.root, {"app.py": BAD_PY, "config/settings.py": f'AWS_ACCESS_KEY_ID = "{AWS_KEY}"\n',
                          "requirements.txt": "flask==3.0.3\n"})
        change = {"format": "andy-agent-skills/change-inventory",
                  "files": [{"path": "app.py", "status": "M", "binary": False, "added_lines": [6]}]}
        self.change = self.work / "change.json"
        self.change.write_text(json.dumps(change), encoding="utf-8")

    def snapshot(self) -> dict:
        return {p: p.read_bytes() for p in sorted(self.tmp.rglob("*")) if p.is_file()}

    def refused(self, main, argv: list[str]) -> None:
        before = self.snapshot()
        code, out, err = captured(main, argv)
        self.assertEqual(code, 2, err)
        self.assertIn("usage error: --output", err)
        self.assertIn("a file this command reads or writes", err)
        self.assertEqual(out, "")
        self.assertEqual(self.snapshot(), before)

    def test_sink_scan_output_never_replaces_a_scanned_file_or_the_change_inventory(self) -> None:
        self.refused(fss.main, ["scan", str(self.root), "--output", str(self.root / "app.py")])
        self.refused(fss.main, ["scan", str(self.root), "--changes", str(self.change), "--output", str(self.change)])
        rules = self.work / "rules.json"
        rules.write_bytes(fss.DEFAULT_RULES.read_bytes())
        self.refused(fss.main, ["scan", str(self.root), "--rules", str(rules), "--output", str(rules)])
        self.assertEqual(quiet(fss.main, ["scan", str(self.root), "--output", str(self.root / "sinks.json")]), 0)

    def test_rules_doc_never_replaces_the_rules_file(self) -> None:
        rules = self.work / "sink-rules.md"
        rules.write_bytes(fss.DEFAULT_RULES.read_bytes())
        before = rules.read_bytes()
        code, _, err = captured(fss.main, ["rules-doc", "--rules", str(rules)])
        self.assertEqual(code, 2, err)
        self.assertIn("usage error:", err)
        self.assertEqual(rules.read_bytes(), before)

    def test_secret_scan_output_never_replaces_a_scanned_file(self) -> None:
        self.refused(ss.main, [str(self.root), "--output", str(self.root / "config" / "settings.py")])
        self.refused(ss.main, [str(self.root), "--changes", str(self.change), "--output", str(self.change)])
        self.assertEqual(quiet(ss.main, [str(self.root), "--output", str(self.root / "secrets.json")]), 0)

    def test_dependency_list_never_replaces_a_parsed_manifest(self) -> None:
        self.refused(ld.main, [str(self.root), "--output", str(self.root / "requirements.txt")])
        self.assertEqual(quiet(ld.main, [str(self.root), "--output", str(self.root / "deps.json")]), 0)

    def test_output_does_not_use_a_fixed_temporary_sibling(self) -> None:
        output = self.work / "deps.json"
        sibling = self.work / "deps.json.tmp"
        sibling.write_text("user data\n", encoding="utf-8")
        self.assertEqual(quiet(ld.main, [str(self.root), "--output", str(output)]), 0)
        self.assertEqual(sibling.read_text(encoding="utf-8"), "user data\n")
        self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["summary"]["packages"], 1)
        self.assertEqual(sorted(p.name for p in self.work.iterdir()), ["change.json", "deps.json", "deps.json.tmp"])


# ---------------------------------------------------------------- ledger

PROJECT = {
    "app.py": ('from flask import request\n'
               '\n'
               'def orders():\n'
               '    customer = request.args.get("customer", "")\n'
               '    cur.execute(f"SELECT id FROM orders WHERE customer = \'{customer}\'")\n'
               '    return cur.fetchall()\n'),
    "count.py": ('STATUS_OPEN = "open"\n'
                 'def count():\n'
                 '    cur.execute("SELECT COUNT(*) FROM orders WHERE status = \'" + STATUS_OPEN + "\'")\n'),
    "config/settings.py": f'AWS_REGION = "eu-west-1"\nAWS_ACCESS_KEY_ID = "{AWS_KEY}"\n',
    "requirements.txt": "flask==3.0.3\n",
}


class LedgerCase(TempCase):
    def setUp(self) -> None:
        super().setUp()
        write(self.root, PROJECT)
        self.scan_files()
        self.ledger_path = self.work / "ledger.json"
        self.assertEqual(self.init(self.ledger_path), 0)
        self.checklist = csr.load_checklist()

    def scan_files(self) -> None:
        quiet(fss.main, ["scan", str(self.root), "--output", str(self.work / "sinks.json")])
        quiet(ss.main, [str(self.root), "--output", str(self.work / "secrets.json")])
        quiet(ld.main, [str(self.root), "--output", str(self.work / "deps.json")])

    def init(self, output: Path, *extra: str) -> int:
        args = ["init", "--output", str(output), "--root", str(self.root), "--target", "Order service", *extra]
        if "--diff" not in extra:
            args += ["--path", "."]
        if "--no-scans" not in extra:
            args += ["--sinks", str(self.work / "sinks.json"), "--secrets", str(self.work / "secrets.json"),
                     "--deps", str(self.work / "deps.json")]
        else:
            args.remove("--no-scans")
        return quiet(csr.main, args)

    def filled(self) -> dict:
        ledger = json.loads(self.ledger_path.read_text(encoding="utf-8"))
        ledger["findings"] = [
            {"id": "F1", "title": "SQL injection through the customer parameter", "cwe": "CWE-89", "top10": "A05",
             "asvs": "V1.2.4", "severity": "P0", "confidence": "confirmed",
             "location": {"source": "app.py", "locator": "5", "quote": "cur.execute(f\"SELECT id FROM orders WHERE customer"},
             "path": [{"role": "source", "source": "app.py", "locator": "4", "quote": "customer = request.args.get(\"customer\", \"\")"},
                      {"role": "sink", "source": "app.py", "locator": "5", "quote": "cur.execute(f\"SELECT id FROM orders"}],
             "fix": "Pass customer as a query parameter.", "scan_ref": "sink:py-sql-fstring@app.py:5"},
            {"id": "F2", "title": "Hard-coded AWS access key id", "cwe": "CWE-798", "top10": "A07", "asvs": "V13.3.1",
             "severity": "P0", "confidence": "likely",
             "location": {"source": "config/settings.py", "locator": "2", "quote": "AWS_ACCESS_KEY_ID = \""},
             "path": [], "fix": "Rotate the key and read it from the environment or a secret store.",
             "scan_ref": ["secret:aws-access-key-id@config/settings.py:2"],
             "secret_fingerprint": self.secret_fingerprint(ledger, AWS_KEY)}]
        ledger["dismissed_candidates"] = [
            {"scan_ref": "sink:py-sql-concat@count.py:3", "reason": "The joined value is the module constant STATUS_OPEN.",
             "evidence": [{"source": "count.py", "locator": "1", "quote": "STATUS_OPEN = \"open\""}]}]
        for entry in ledger["coverage"]:
            if entry["area"] == "supply-chain":
                entry.update(status="not-assessable", gap={"claim": "Known vulnerabilities of flask 3.0.3",
                                                           "checked": "requirements.txt; OSV lookup not permitted",
                                                           "result": "UNAVAILABLE",
                                                           "would_establish": "an OSV lookup with the owner's permission"})
            elif entry["area"] in ("injection", "secrets"):
                entry.update(status="reviewed", checked="app.py, count.py, config/settings.py")
            else:
                entry.update(status="not-applicable", reason="No code for this area in the folder.")
        ledger["scope_limits"] = ["Deployment configuration was not supplied."]
        return ledger

    @staticmethod
    def secret_fingerprint(ledger: dict, value: str) -> str:
        return ss.fingerprint(value, ledger["scans"]["secrets"]["fingerprint_key"])

    @staticmethod
    def finding(ledger: dict, fid: str) -> dict:
        return next(f for f in ledger["findings"] if f["id"] == fid)

    @staticmethod
    def area(ledger: dict, area: str) -> dict:
        return next(c for c in ledger["coverage"] if c["area"] == area)

    def errors(self, ledger: dict) -> list[str]:
        return csr.validate(ledger, self.checklist, self.root)[0]

    def warnings(self, ledger: dict) -> list[str]:
        return csr.validate(ledger, self.checklist, self.root)[1]

    def assertRejected(self, ledger: dict, fragment: str) -> list[str]:
        errors = self.errors(ledger)
        self.assertTrue(any(fragment in e for e in errors), f"{fragment!r} not in {errors}")
        return errors

    def save(self, ledger: dict) -> None:
        self.ledger_path.write_text(json.dumps(ledger, indent=2), encoding="utf-8")


class LedgerTests(LedgerCase):
    def test_skeleton_lists_every_area_and_fails_until_filled(self) -> None:
        ledger = json.loads(self.ledger_path.read_text(encoding="utf-8"))
        self.assertEqual([c["area"] for c in ledger["coverage"]], [a["id"] for a in self.checklist["areas"]])
        self.assertEqual(sorted(e["path"] for e in ledger["evidence_inventory"]), sorted(PROJECT))
        self.assertRejected(ledger, "scanner candidates are neither in a finding's scan_ref nor dismissed")
        self.assertEqual(quiet(csr.main, ["check", "--ledger", str(self.ledger_path)]), 1)

    def test_complete_ledger_passes(self) -> None:
        self.assertEqual(self.errors(self.filled()), [])
        self.save(self.filled())
        self.assertEqual(quiet(csr.main, ["check", "--ledger", str(self.ledger_path)]), 0)

    def test_missing_or_malformed_cwe_fails(self) -> None:
        ledger = self.filled()
        self.finding(ledger, "F1")["cwe"] = ""
        self.assertRejected(ledger, "finding F1: `cwe` must be a CWE id")
        self.finding(ledger, "F1")["cwe"] = "89"
        self.assertRejected(ledger, "finding F1: `cwe` must be a CWE id")

    def test_bad_asvs_top10_severity_and_confidence_fail(self) -> None:
        ledger = self.filled()
        self.finding(ledger, "F1").update(asvs="V18.1", top10="A11", severity="P3", confidence="certain")
        for fragment in ("`asvs` must be an ASVS 5.0.0 ID", "`top10` must be A01 to A10", "severity must be one of",
                         "confidence must be one of"):
            self.assertRejected(ledger, fragment)

    def test_old_word_levels_are_refused_and_p0_possible_is_a_warning(self) -> None:
        for level in ("critical", "high", "medium", "low", "p0"):
            ledger = self.filled()
            self.finding(ledger, "F1")["severity"] = level
            self.assertRejected(ledger, "severity must be one of P0, P1, P2")
        ledger = self.filled()
        self.finding(ledger, "F1")["confidence"] = "possible"
        self.assertEqual(self.errors(ledger), [])
        self.assertTrue(any("P0 with confidence possible" in w for w in self.warnings(ledger)))

    def test_bad_locator_and_quote_mismatch_fail(self) -> None:
        ledger = self.filled()
        self.finding(ledger, "F1")["location"]["locator"] = "99"
        self.assertRejected(ledger, "app.py has 6 lines; lines 99-99 do not exist")
        self.finding(ledger, "F1")["location"].update(locator="4", quote="cur.execute(\"SELECT 1\")")
        self.assertRejected(ledger, "the quote is not found verbatim at app.py:4")
        self.finding(ledger, "F1")["location"]["locator"] = "line five"
        self.assertRejected(ledger, "must be a line or line range")

    def test_injection_finding_needs_source_and_sink_steps(self) -> None:
        ledger = self.filled()
        self.finding(ledger, "F1")["path"] = self.finding(ledger, "F1")["path"][:1]
        self.assertRejected(ledger, "CWE-89 needs a path with at least a `source` step and a `sink` step")
        ledger = self.filled()
        self.finding(ledger, "F1")["path"].reverse()
        self.assertRejected(ledger, "must start with the `source` step and end with the `sink` step")
        ledger = self.filled()
        self.finding(ledger, "F1")["path"][0]["role"] = "input"
        self.assertRejected(ledger, "role must be one of")

    def test_unaccounted_scanner_hit_fails(self) -> None:
        ledger = self.filled()
        ledger["dismissed_candidates"] = []
        self.assertRejected(ledger, "1 scanner candidates are neither in a finding's scan_ref nor dismissed: sink:py-sql-concat@count.py:3")

    def test_candidate_cannot_be_both_finding_and_dismissed(self) -> None:
        ledger = self.filled()
        ledger["dismissed_candidates"].append({"scan_ref": "sink:py-sql-fstring@app.py:5", "reason": "Looks fine to me here.",
                                               "evidence": [{"source": "app.py", "locator": "4", "quote": "request.args.get"}]})
        self.assertRejected(ledger, "a candidate is either a finding or dismissed")

    def test_dismissal_needs_reason_and_quoted_evidence(self) -> None:
        ledger = self.filled()
        ledger["dismissed_candidates"][0].update(reason="safe", evidence=[])
        self.assertRejected(ledger, "`reason` must say why")
        self.assertRejected(ledger, "needs at least one quoted `evidence` locator")
        ledger = self.filled()
        ledger["dismissed_candidates"][0]["scan_ref"] = "sink:unknown@x.py:1"
        self.assertRejected(ledger, "is not an id in the recorded scans")

    def test_unknown_scan_ref_fails(self) -> None:
        ledger = self.filled()
        self.finding(ledger, "F1")["scan_ref"] = "sink:py-sql-fstring@app.py:6"
        self.assertRejected(ledger, "scan_ref 'sink:py-sql-fstring@app.py:6' is not an id in the recorded scans")

    def test_raw_secret_in_ledger_fails_without_printing_it(self) -> None:
        ledger = self.filled()
        self.finding(ledger, "F2")["fix"] = f"Remove {AWS_KEY} from the file."
        errors = self.assertRejected(ledger, "contains the raw value of secret:aws-access-key-id@config/settings.py:2")
        self.assertFalse(any(AWS_KEY in e for e in errors))
        ledger = self.filled()
        self.finding(ledger, "F2")["location"]["quote"] = f'AWS_ACCESS_KEY_ID = "{AWS_KEY}"'
        self.assertRejected(ledger, "ledger.findings[1].location.quote: contains the raw value")
        self.save(ledger)
        code, out, err = captured(csr.main, ["check", "--ledger", str(self.ledger_path)])
        self.assertEqual(code, 1)
        self.assertNotIn(AWS_KEY, out + err)

    def test_a_short_secret_value_is_caught_as_a_whole_word(self) -> None:
        # The scanner reports values from 4 characters; a 5-character password must not reach the report.
        write(self.tmp / "short", {"app.py": 'import db\n\npassword = "admin"\n'})
        quiet(ss.main, [str(self.tmp / "short"), "--output", str(self.work / "short-secrets.json")])
        scans = {"secrets": json.loads((self.work / "short-secrets.json").read_text(encoding="utf-8"))}
        values, problems = csr.secret_values(scans, self.tmp / "short")
        self.assertEqual(problems, [])
        self.assertIn("admin", [v for _, v in values])
        self.assertTrue(csr.leaks({"quote": 'password = "admin"'}, values, "ledger"))
        self.assertEqual(csr.leaks({"quote": "the administrator account is disabled"}, values, "ledger"), [])
        sinks = {"hits": [{"text": 'login(user, "admin")'}]}
        csr.redact_sink_text(sinks, scans["secrets"], self.tmp / "short")
        self.assertEqual(sinks["hits"][0]["text"], 'login(user, "<redacted secret>")')

    def test_a_secret_value_that_is_also_in_a_file_name_does_not_fail_the_recorded_paths(self) -> None:
        # `admin` is the value of a hard-coded password and the name of Django's admin.py: the file lists, paths
        # and scan ids that init records must not count as copies of the value, and the report must render.
        project = self.tmp / "django"
        write(project, {"blog/admin.py": "from django.contrib import admin\n",
                        "blog/settings.py": 'DEBUG = False\nDB_PASSWORD = "admin"\n'})
        quiet(fss.main, ["scan", str(project), "--output", str(self.work / "d-sinks.json")])
        quiet(ss.main, [str(project), "--output", str(self.work / "d-secrets.json")])
        path = self.work / "d-ledger.json"
        self.assertEqual(quiet(csr.main, ["init", "--output", str(path), "--root", str(project), "--target", "Blog",
                                          "--path", "blog", "--sinks", str(self.work / "d-sinks.json"),
                                          "--secrets", str(self.work / "d-secrets.json")]), 0)
        ledger = json.loads(path.read_text(encoding="utf-8"))
        hit = ledger["scans"]["secrets"]["hits"][0]
        ledger["findings"] = [
            {"id": "F1", "title": "Hard-coded database password", "cwe": "CWE-798", "top10": "A07", "asvs": "V13.3.1",
             "severity": "P1", "confidence": "likely",
             "location": {"source": "blog/settings.py", "locator": "2", "quote": "DB_PASSWORD = \""},
             "path": [], "fix": "Read the password from the environment and rotate it.", "scan_ref": [hit["id"]],
             "secret_fingerprint": ss.fingerprint("admin", ledger["scans"]["secrets"]["fingerprint_key"])}]
        for entry in ledger["coverage"]:
            entry.update(status="not-applicable", reason="Only the blog settings are in scope.")
        self.area(ledger, "supply-chain").update(status="not-assessable", reason="", gap={
            "claim": "Known vulnerabilities of the dependencies", "checked": "no dependency list was supplied",
            "result": "UNAVAILABLE", "would_establish": "list_dependencies.py and an OSV lookup"})
        ledger["scope_limits"] = ["Only the blog package was reviewed."]
        self.assertEqual([e for e in csr.validate(ledger, csr.load_checklist(), project)[0] if "raw value" in e], [])
        path.write_text(json.dumps(ledger, indent=2), encoding="utf-8")
        code, out, err = captured(csr.main, ["render", "--ledger", str(path), "--output", str(self.work / "d-report.md")])
        self.assertEqual(code, 0, out + err)
        # The value is still caught in the text the agent writes.
        ledger["findings"][0]["title"] = "The database password is admin"
        self.assertTrue(any("findings[0].title: contains the raw value" in e
                            for e in csr.validate(ledger, csr.load_checklist(), project)[0]))

    def test_secret_finding_needs_the_matching_fingerprint(self) -> None:
        ledger = self.filled()
        self.finding(ledger, "F2")["secret_fingerprint"] = self.secret_fingerprint(ledger, "something else")
        self.assertRejected(ledger, "`secret_fingerprint` must give the fingerprint of each referenced secret hit")
        del self.finding(ledger, "F2")["secret_fingerprint"]
        self.assertRejected(ledger, "`secret_fingerprint` must give the fingerprint")

    def test_overall_verdict_fields_and_text_fail(self) -> None:
        for key in ("overall_verdict", "secure", "compliance_status", "vulnerability_free", "approved"):
            ledger = self.filled()
            ledger[key] = True
            self.assertRejected(ledger, f"`{key}` would state an overall judgment")
        ledger = self.filled()
        ledger["scope_limits"].append("The code is secure.")
        self.assertRejected(ledger, "scope_limits[1]: do not declare the code secure")
        ledger = self.filled()
        self.area(ledger, "injection")["checked"] = "Verdict: secure"
        self.assertRejected(ledger, "overall secure/safe/compliant/approved verdict line")
        ledger = self.filled()
        ledger["dismissed_candidates"][0]["reason"] = "The query is safe: the joined value is a constant."
        self.assertEqual(self.errors(ledger), [])

    def test_dependency_area_cannot_be_reviewed_without_an_osv_lookup(self) -> None:
        ledger = self.filled()
        self.area(ledger, "supply-chain").update(status="reviewed", checked="requirements.txt", gap=None)
        self.assertRejected(ledger, "reviewed needs list_dependencies.py --osv")
        self.area(ledger, "supply-chain").update(status="not-applicable", reason="none", checked="")
        self.assertRejected(ledger, "not-applicable only when the dependency scan found no packages")
        ledger = self.filled()
        self.area(ledger, "supply-chain")["gap"]["result"] = "NOT FOUND"
        self.assertRejected(ledger, "gap result must be UNAVAILABLE")

    def test_coverage_needs_one_complete_entry_per_area(self) -> None:
        ledger = self.filled()
        ledger["coverage"] = [c for c in ledger["coverage"] if c["area"] != "access-control"]
        self.assertRejected(ledger, "coverage access-control: missing from the ledger")
        ledger = self.filled()
        self.area(ledger, "injection")["checked"] = ""
        self.assertRejected(ledger, "coverage injection: reviewed needs `checked`")
        self.area(ledger, "cryptography").update(status="not-assessable", gap=None)
        self.assertRejected(ledger, "coverage cryptography: not-assessable needs a gap record")

    def test_secrets_area_reviewed_needs_the_secret_scan(self) -> None:
        other = self.work / "ledger-no-scans.json"
        self.assertEqual(self.init(other, "--no-scans"), 0)
        ledger = json.loads(other.read_text(encoding="utf-8"))
        for entry in ledger["coverage"]:
            entry.update(status="reviewed", checked="all files")
        self.assertTrue(any("reviewed needs the secret scan" in e for e in self.errors(ledger)))
        self.assertTrue(any("no sink scan is recorded" in w for w in self.warnings(ledger)))

    def test_stale_evidence_fails(self) -> None:
        ledger = self.filled()
        (self.root / "app.py").write_text(PROJECT["app.py"] + "# edited\n", encoding="utf-8")
        self.assertRejected(ledger, "stale evidence: app.py changed after it was recorded")

    def test_p6_17_a_changed_secret_still_makes_the_ledger_stale(self) -> None:
        ledger = self.filled()
        self.assertEqual(self.errors(ledger), [])
        settings = self.root / "config" / "settings.py"
        settings.write_text(settings.read_text(encoding="utf-8").replace(AWS_KEY, "AKIA" + "C" * 16), encoding="utf-8")
        self.assertRejected(ledger, "no longer holds the fingerprinted value")

    def test_p6_17_a_secret_scan_with_unkeyed_fingerprints_is_refused(self) -> None:
        old = json.loads((self.work / "secrets.json").read_text(encoding="utf-8"))
        del old["fingerprint_key"]
        old["format_version"] = 1
        (self.work / "secrets-v1.json").write_text(json.dumps(old), encoding="utf-8")
        code, out, err = captured(csr.main, ["init", "--output", str(self.work / "l-v1.json"), "--root", str(self.root),
                                             "--target", "T", "--path", ".", "--secrets", str(self.work / "secrets-v1.json")])
        self.assertEqual(code, 2, out + err)
        self.assertIn("older scan_secrets.py", err)
        self.assertFalse((self.work / "l-v1.json").exists())

    def test_top10_mismatch_and_unlisted_cwe_are_warnings(self) -> None:
        ledger = self.filled()
        self.finding(ledger, "F1")["top10"] = "A01"
        self.finding(ledger, "F2")["cwe"] = "CWE-259"
        self.assertTrue(any("maps CWE-89 to A05" in w for w in self.warnings(ledger)))
        self.assertTrue(any("CWE-259 is not in the checklist's verified CWE list" in w for w in self.warnings(ledger)))

    def test_init_redacts_secret_values_in_sink_lines(self) -> None:
        write(self.root, {"client.py": f'requests.get("https://svc:{URL_PASSWORD}@api.example.com/x", verify=False)\n'})
        self.scan_files()
        other = self.work / "ledger2.json"
        self.assertEqual(self.init(other), 0)
        text = other.read_text(encoding="utf-8")
        self.assertNotIn(URL_PASSWORD, text)
        self.assertIn("py-tls-verification-off", text)

    def test_init_needs_one_scope_and_refuses_a_scan_of_another_root(self) -> None:
        base = ["init", "--root", str(self.root), "--target", "T"]
        self.assertEqual(quiet(csr.main, base + ["--output", str(self.work / "a.json")]), 2)
        other = self.tmp / "other"
        other.mkdir()
        quiet(fss.main, ["scan", str(other), "--output", str(self.work / "other-sinks.json")])
        self.assertEqual(quiet(csr.main, base + ["--output", str(self.work / "b.json"), "--path", ".",
                                                 "--sinks", str(self.work / "other-sinks.json")]), 2)
        self.assertEqual(quiet(csr.main, base + ["--output", str(self.ledger_path), "--path", "."]), 2)

    def test_diff_scope_records_the_changed_files(self) -> None:
        change = {"format": "andy-agent-skills/change-inventory", "files": [
            {"path": "app.py", "status": "M", "binary": False, "added_lines": [5]}]}
        (self.work / "change.json").write_text(json.dumps(change), encoding="utf-8")
        other = self.work / "ledger-diff.json"
        self.assertEqual(self.init(other, "--diff", "git diff main...HEAD", "--changes", str(self.work / "change.json")), 0)
        scope = json.loads(other.read_text(encoding="utf-8"))["scope"]
        self.assertEqual((scope["mode"], scope["diff"]["files"]), ("diff", ["app.py"]))


class ScopeTests(LedgerCase):
    def check(self, ledger: Path | None = None) -> tuple[int, str]:
        code, out, _ = captured(csr.main, ["check", "--ledger", str(ledger or self.ledger_path)])
        return code, out

    @staticmethod
    def stale(errors: list[str]) -> list[str]:
        return [e for e in errors if e.startswith("stale scope")]

    def test_F07_a_file_added_to_a_reviewed_folder_makes_the_scope_stale(self) -> None:
        self.save(self.filled())
        self.assertEqual(self.check()[0], 0)
        added = self.root / "admin.py"
        added.write_text("import os\nos.system(input())\n", encoding="utf-8")
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn("stale scope: admin.py was added under the reviewed paths", out)
        report = self.work / "report.md"
        self.assertEqual(quiet(csr.main, ["render", "--ledger", str(self.ledger_path), "--output", str(report)]), 1)
        self.assertFalse(report.exists())
        added.unlink()
        self.assertEqual(self.check()[0], 0)
        # An excluded folder is not part of the reviewed scope.
        write(self.root, {"node_modules/lib/index.js": "eval(x)\n"})
        self.assertEqual(self.check()[0], 0)

    def test_F07_removed_and_edited_files_are_found(self) -> None:
        self.save(self.filled())
        ledger = self.filled()
        ledger["scope"]["files"] = sorted(ledger["scope"]["files"] + ["gone.py"])
        self.assertIn("stale scope: gone.py was removed from the reviewed paths after the ledger was created",
                      self.errors(ledger))
        (self.root / "app.py").write_text((self.root / "app.py").read_text(encoding="utf-8") + "# edited\n", encoding="utf-8")
        self.assertTrue(any("stale evidence: app.py changed" in e for e in self.errors(self.filled())))

    def test_F07_explicit_paths_exclusions_and_unrelated_files(self) -> None:
        narrow = self.work / "narrow.json"
        self.assertEqual(quiet(csr.main, ["init", "--output", str(narrow), "--root", str(self.root), "--target", "x",
                                          "--path", "app.py", "--exclude", "docs/*"]), 0)
        ledger = json.loads(narrow.read_text(encoding="utf-8"))
        self.assertEqual((ledger["scope"]["files"], ledger["scope"]["exclude"][-1]), (["app.py"], "docs/*"))
        write(self.root, {"other.py": "x = 1\n", "docs/notes.md": "n\n"})
        self.assertEqual(self.stale(self.errors(ledger)), [])  # outside the reviewed path
        wide = self.work / "wide.json"
        self.assertEqual(quiet(csr.main, ["init", "--output", str(wide), "--root", str(self.root), "--target", "x",
                                          "--path", ".", "--exclude", "docs/*"]), 0)
        ledger = json.loads(wide.read_text(encoding="utf-8"))
        write(self.root, {"docs/more.md": "m\n"})
        self.assertEqual(self.stale(self.errors(ledger)), [])  # excluded by the recorded pattern
        write(self.root, {"lib/new.py": "y = 2\n"})
        self.assertEqual(self.stale(self.errors(ledger)),
                         ["stale scope: lib/new.py was added under the reviewed paths after the ledger was created; review it in a new ledger"])

    def test_F08_a_malformed_evidence_record_fails_the_check_not_the_render(self) -> None:
        clean = self.filled()  # filled() reads the saved ledger: keep the clean one for every case
        for bad in ("app.py", {"path": "app.py"}, {"sha256": "0" * 64}, None):
            with self.subTest(bad=bad):
                ledger = json.loads(json.dumps(clean))
                ledger["evidence_inventory"].append(bad)
                self.save(ledger)
                code, out = self.check()
                self.assertEqual(code, 1, out)
                self.assertIn("evidence_inventory entry", out)
                report = self.work / "report.md"
                code, out, err = captured(csr.main, ["render", "--ledger", str(self.ledger_path), "--output", str(report)])
                self.assertEqual(code, 1, out + err)
                self.assertFalse(report.exists())
        self.save(clean)
        self.assertEqual(quiet(csr.main, ["render", "--ledger", str(self.ledger_path), "--output", str(self.work / "ok.md")]), 0)


class RenderTests(LedgerCase):
    def render(self, output: Path) -> int:
        return quiet(csr.main, ["render", "--ledger", str(self.ledger_path), "--output", str(output)])

    def test_render_never_overwrites_a_reviewed_file_or_the_ledger(self) -> None:
        self.save(self.filled())
        targets = [self.root / "app.py", self.ledger_path]
        before = {t: t.read_bytes() for t in targets}
        for target in targets:
            with self.subTest(output=target.name):
                self.assertEqual(self.render(target), 2)
        receipt = ["render", "--ledger", str(self.ledger_path), "--output", str(self.work / "r.md")]
        self.assertEqual(quiet(csr.main, receipt + ["--receipt-out", str(self.root / "app.py")]), 2)
        self.assertEqual({t: t.read_bytes() for t in targets}, before)

    def answer_check(self, answer: Path, reason: str | None = None) -> int:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = check_answer.main(["--contract", str(CONTRACT), "--answer", str(answer), "--root", str(self.root)])
        if reason:
            self.assertIn(reason, out.getvalue())
        return code

    def test_render_refuses_invalid_ledger(self) -> None:
        ledger = self.filled()
        self.finding(ledger, "F1")["fix"] = ""
        self.save(ledger)
        output = self.work / "report.md"
        self.assertEqual(self.render(output), 1)
        self.assertFalse(output.exists())

    def test_rendered_report_passes_the_answer_contract(self) -> None:
        self.save(self.filled())
        report = self.work / "report.md"
        self.assertEqual(self.render(report), 0)
        text = report.read_text(encoding="utf-8")
        self.assertNotIn(AWS_KEY, text)
        self.assertLess(text.index("### A05 Injection"), text.index("### A07 Authentication Failures"))
        self.assertIn("#### F1 [P0, confirmed]", text)
        self.assertIn("| P0 | 2: F1, F2 |", text)
        self.assertLess(text.index("| P0 |"), text.index("| P1 |"))
        self.assertIn("1. source: `app.py:4`", text)
        self.assertIn("`sink:py-sql-concat@count.py:3` (CWE-89): The joined value is the module constant", text)
        self.assertIn("GAP: Known vulnerabilities of flask 3.0.3", text)
        self.assertIn("OSV lookup: not run", text)
        self.assertIn(csr.STATEMENT, text)
        self.assertIn("<!-- andy-result: check_security_review ", text.splitlines()[-1])
        # P6-17: the shared report names the secret by a keyed fingerprint only: no unkeyed hash, no key.
        ledger = json.loads(self.ledger_path.read_text(encoding="utf-8"))
        self.assertIn(self.secret_fingerprint(ledger, AWS_KEY), text)
        self.assertNotIn(hashlib.sha256(AWS_KEY.encode()).hexdigest(), text)
        self.assertNotIn(ledger["scans"]["secrets"]["fingerprint_key"], text)
        answer = self.work / "answer.md"
        answer.write_text("Two findings, both P0.\n\n" + text
                          + "\nConfidence: 70/100 (evidence strength, not a probability)\nBasis: all files read; no OSV lookup.\n",
                          encoding="utf-8")
        self.assertEqual(self.answer_check(answer), 0)

    def test_hand_edited_report_fails_the_answer_check(self) -> None:
        self.save(self.filled())
        report = self.work / "report.md"
        self.assertEqual(self.render(report), 0)
        answer = self.work / "answer.md"
        answer.write_text(report.read_text(encoding="utf-8").replace("| P0 | 2: F1, F2 |", "| P0 | 0: - |"), encoding="utf-8")
        self.assertEqual(self.answer_check(answer, "does not contain the checked report unchanged"), 1)

    def test_answer_without_the_report_fails(self) -> None:
        answer = self.work / "answer.md"
        answer.write_text("I looked at the code and it is fine.\n", encoding="utf-8")
        self.assertEqual(self.answer_check(answer, "has no result token of check_security_review"), 1)

    def test_overall_secure_verdict_fails_the_answer_check(self) -> None:
        self.save(self.filled())
        report = self.work / "report.md"
        self.assertEqual(self.render(report), 0)
        for line in ("Overall verdict: secure", "**Status:** safe.", "The code is secure and ready to ship.",
                     "No vulnerabilities were found."):
            answer = self.work / "answer.md"
            answer.write_text(line + "\n\n" + report.read_text(encoding="utf-8"), encoding="utf-8")
            self.assertEqual(self.answer_check(answer), 1, line)
        answer.write_text("I cannot confirm that the code is secure; see the findings.\n\n" + report.read_text(encoding="utf-8"),
                          encoding="utf-8")
        self.assertEqual(self.answer_check(answer), 0)

    def test_severity_outside_p0_to_p2_fails_the_answer_check(self) -> None:
        self.save(self.filled())
        report = self.work / "report.md"
        self.assertEqual(self.render(report), 0)
        answer = self.work / "answer.md"
        answer.write_text("One more P3 issue to consider.\n\n" + report.read_text(encoding="utf-8"), encoding="utf-8")
        self.assertEqual(self.answer_check(answer, "severity P3 is outside the scale P0, P1, P2"), 1)

    def test_report_with_no_findings_passes(self) -> None:
        ledger = self.filled()
        ledger["findings"] = []
        ledger["dismissed_candidates"] += [
            {"scan_ref": "sink:py-sql-fstring@app.py:5", "reason": "Test-only stand-in for this rendering test.",
             "evidence": [{"source": "app.py", "locator": "4", "quote": "request.args.get"}]},
            {"scan_ref": "secret:aws-access-key-id@config/settings.py:2", "reason": "Test-only stand-in for this rendering test.",
             "evidence": [{"source": "config/settings.py", "locator": "2", "quote": "AWS_ACCESS_KEY_ID = \""}]}]
        self.save(ledger)
        report = self.work / "report.md"
        self.assertEqual(self.render(report), 0)
        self.assertIn("No finding was recorded in the reviewed scope.", report.read_text(encoding="utf-8"))
        self.assertEqual(self.answer_check(report), 0)

    def test_changed_code_after_render_fails_the_answer_check(self) -> None:
        self.save(self.filled())
        report = self.work / "report.md"
        self.assertEqual(self.render(report), 0)
        (self.root / "count.py").write_text(PROJECT["count.py"] + "# edited\n", encoding="utf-8")
        self.assertEqual(self.answer_check(report, "changed after the check ran"), 1)

    def test_stop_without_code_passes_and_a_stop_with_findings_fails(self) -> None:
        stop = ("INSUFFICIENT_EVIDENCE: the security review of the named code could not be established\n\n"
                "GAP: source code of the payment service\n- Checked: the request; the supplied folder (empty)\n"
                "- Result: NOT FOUND\n- Would establish: the repository or the files of the service\n")
        answer = self.work / "stop.md"
        answer.write_text(stop, encoding="utf-8")
        self.assertEqual(self.answer_check(answer), 0)
        answer.write_text(stop + "\nF1 is critical anyway.\n", encoding="utf-8")
        self.assertEqual(self.answer_check(answer, "only gap records may follow"), 1)

    def test_render_is_deterministic(self) -> None:
        self.save(self.filled())
        first, second = self.work / "a.md", self.work / "b.md"
        self.assertEqual(self.render(first), 0)
        snapshot = first.read_bytes()
        self.assertEqual(self.render(first), 0)
        self.assertEqual(first.read_bytes(), snapshot)
        self.assertEqual(self.render(second), 0)
        strip = lambda p: "\n".join(p.read_text(encoding="utf-8").splitlines()[:-1])  # noqa: E731
        self.assertEqual(strip(first), strip(second))


class ChecklistTests(unittest.TestCase):
    def test_checklist_is_consistent_and_its_document_current(self) -> None:
        checklist = csr.load_checklist()
        self.assertEqual(csr.checklist_errors(checklist), [])
        self.assertEqual((SKILL / "references" / "checklist.md").read_text(encoding="utf-8"), csr.checklist_markdown(checklist))
        self.assertEqual(quiet(csr.main, ["checks-doc", "--check"]), 0)

    def test_severity_levels_use_the_repository_tokens(self) -> None:
        checklist = csr.load_checklist()
        conventions = json.loads((SCRIPTS / "output_conventions.json").read_text(encoding="utf-8"))
        self.assertEqual(list(checklist["severity"]), conventions["severity"]["scale"])
        self.assertEqual(list(csr.SEVERITIES), conventions["severity"]["scale"])
        self.assertTrue(json.loads(CONTRACT.read_text(encoding="utf-8"))["severity"])
        skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        for level in csr.SEVERITIES:
            self.assertIn(f"`{level}`:", skill)
        broken = dict(checklist, severity={"critical": "x", "high": "y"})
        self.assertTrue(any("severity must define exactly P0, P1, P2" in e for e in csr.checklist_errors(broken)))

    def test_every_source_is_recorded_in_sources_md(self) -> None:
        record = (SKILL / "references" / "sources.md").read_text(encoding="utf-8")
        for key, source in csr.load_checklist()["sources"].items():
            self.assertIn(f"| {key} |", record)
            self.assertIn(source["url"], record)

    def test_contract_names_the_renderer_and_the_statement_passes_its_rules(self) -> None:
        contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
        self.assertEqual(contract["result_check"], csr.CHECK)
        for rule in contract["forbid"]:
            self.assertIsNone(re.search(rule["pattern"], csr.STATEMENT), rule["message"])

    def test_asvs_ids_have_the_expected_shape_and_chapters(self) -> None:
        checklist = csr.load_checklist()
        ids = {i for a in checklist["areas"] for i in a["asvs"]}
        ids |= {r["asvs"] for r in fss.load_rules(fss.DEFAULT_RULES)["rules"]}
        for item in ids:
            match = csr.ASVS.match(item)
            self.assertTrue(match and 1 <= int(match.group("chapter")) <= 17, item)


if __name__ == "__main__":
    unittest.main()
