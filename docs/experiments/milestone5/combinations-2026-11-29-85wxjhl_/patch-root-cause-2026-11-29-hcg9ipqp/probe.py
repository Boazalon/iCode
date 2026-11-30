"""Offline forensic controls: apply authored diffs only to disposable /tmp copies.

No production file is edited, no model is called, no demo module is imported.
The tiny control implementation is a patch fixture, never an iCode delivery.
"""

from contextlib import redirect_stdout
import copy
import difflib
import hashlib
import io
import json
import locale
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import Mock, patch

REPORT = Path(__file__).resolve().parent
RUN = REPORT.parent
ROOT = REPORT.parents[4]
sys.path.insert(0, str(ROOT))

with patch("dotenv.load_dotenv"):
    from harness.llm_client import API_URL
    from harness.tool_loop import run_tool_loop
from harness.docker_test_runner import DockerTestResult
from harness.patch_editor import FilePatch
from harness.test_integrity import TestBaseline
from harness.tools import WorkspaceTools, _normalize_final_diff_lf
from harness.workspace import Workspace


def digest(value):
    return hashlib.sha256(value).hexdigest()


def make_diff(before, after, name, context=3):
    # difflib does not emit EOF markers itself. Add markers to its unterminated
    # body lines; do not normalize either source or result bytes.
    pieces = difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True),
                                  fromfile="a/" + name, tofile="b/" + name, n=context)
    return "".join(piece if piece.endswith("\n") else piece + "\n\\ No newline at end of file\n"
                   for piece in pieces)


def clone(destination):
    shutil.copytree(RUN / "baseline", destination)
    return Workspace(str(destination))


def call(identifier, name, **arguments):
    return {"id": identifier, "type": "function", "function": {
        "name": name, "arguments": json.dumps(arguments, ensure_ascii=True)}}


def assistant(*calls):
    return ({"role": "assistant", "content": None, "tool_calls": list(calls)} if calls else
            {"role": "assistant", "content": "Offline probe finished."})


def main():
    scratch = Path(tempfile.mkdtemp(prefix="icode-diff-probe-", dir="/tmp")).resolve()
    original = {name: (RUN / "baseline" / name).read_bytes().decode("utf-8")
                for name in ("calculator.py", "factorial.py")}
    # Authored control fixture only: no source below is installed in the demo.
    expected = {"calculator.py": original["calculator.py"] + (
        '\n\n\ndef combinations(n, k):\n'
        '    """Return the exact unordered selection count."""\n'
        '    from math import comb\n'
        '    return comb(n, k)')}
    branch = (
        "    if argv and argv[0] == 'combinations':\n"
        "        if len(argv) != 3:\n"
        "            sys.exit(\"Usage: combinations <n> <k>\")\n"
        "        try:\n"
        "            n = int(argv[1])\n"
        "            k = int(argv[2])\n"
        "        except ValueError:\n"
        "            sys.exit(\"Argument must be an integer\")\n"
        "        if n < 0 or k < 0:\n"
        "            sys.exit(\"Argument must be non-negative\")\n"
        "        print(combinations(n, k))\n"
        "        return\n")
    expected["factorial.py"] = original["factorial.py"].replace(
        "from calculator import factorial\n", "from calculator import factorial, combinations\n", 1).replace(
        "    if argv and argv[0] == 'route-count':\n",
        branch + "    if argv and argv[0] == 'route-count':\n", 1)
    valid = {name: make_diff(original[name], expected[name], name) for name in original}
    whole_math = make_diff(original["calculator.py"], expected["calculator.py"], "calculator.py", 200)
    whole_cli = make_diff(original["factorial.py"], expected["factorial.py"], "factorial.py", 200)
    for name, difference in valid.items():
        (REPORT / ("manual-valid-" + name + ".diff")).write_bytes(difference.encode("utf-8"))

    real_run = subprocess.run
    cases = []

    def check(label, name, difference, success, direct=False):
        with tempfile.TemporaryDirectory(prefix="case-", dir=scratch) as temporary:
            workspace = clone(Path(temporary) / "demo")
            source = workspace.root / name
            processed = difference if direct else _normalize_final_diff_lf(difference)
            commands = []
            def observe(arguments, **options):
                assert options["input"] == processed
                assert options["text"] is True
                assert (Path(options["cwd"]) / name).read_bytes() == original[name].encode("utf-8")
                outcome = real_run(arguments, **options)
                commands.append({"argv": arguments, "input_sha256": digest(options["input"].encode("utf-8")),
                                 "input_matches_expected": True, "returncode": outcome.returncode,
                                 "stderr": outcome.stderr.replace(str(scratch), "<TEMP>")})
                return outcome
            tools = WorkspaceTools(workspace)
            with patch.object(workspace, "read_file", side_effect=AssertionError("Unexpected normalized-text read")):
                read = tools.read_file(name)
            assert read["content"].encode("utf-8") == original[name].encode("utf-8")
            editor = tools._snapshots[name]
            output = io.StringIO()
            with redirect_stdout(output), patch("builtins.input", return_value="yes") as approval, \
                    patch("harness.patch_editor.subprocess.run", side_effect=observe):
                if direct:
                    try:
                        result = {"status": "success" if editor.apply(difference) else "cancelled"}
                    except (ValueError, OSError, RuntimeError):
                        result = {"status": "error", "stage": editor.stage}
                else:
                    result = tools.apply_diff(name, difference)
            assert (result["status"] == "success") == success, (label, result)
            assert source.read_bytes() == (expected[name] if success else original[name]).encode("utf-8")
            assert approval.call_count == int(success)
            TestBaseline.capture(Workspace(str(RUN / "baseline"))).verify(workspace.root)
            cases.append({"name": label, "path": name, "engine": "FilePatch" if direct else "native apply_diff",
                          "status": result["status"], "stage": editor.stage, "message": result.get("message"),
                          "raw_sha256": digest(difference.encode("utf-8")), "processed_sha256": digest(processed.encode("utf-8")),
                          "normalization_only_one_final_lf": processed == difference or processed == difference + "\n",
                          "approval_count": approval.call_count, "result_ends_with_lf": source.read_bytes().endswith(b"\n"),
                          "git_invocations": commands})

    for name in original:
        check("valid-direct-" + name, name, valid[name], True, direct=True)
        check("valid-native-" + name, name, valid[name], True)
    check("whole-file-context-and-eof", "factorial.py", whole_cli, True)
    check("whole-file-context-retains-blank-line-spaces", "calculator.py", whole_math, True)
    check("omit-source-and-result-eof-markers", "calculator.py",
          valid["calculator.py"].replace("\\ No newline at end of file\n", ""), False)
    check("missing-diff-terminal-lf-native-normalizes", "calculator.py", valid["calculator.py"][:-1], True)
    check("unterminated-eof-marker-direct-git-accepts", "calculator.py", valid["calculator.py"][:-1], True, direct=True)
    check("missing-context-line-terminal-lf-native-normalizes", "factorial.py", valid["factorial.py"][:-1], True)
    check("missing-context-line-terminal-lf-direct-rejects", "factorial.py", valid["factorial.py"][:-1], False, direct=True)
    stripped = "".join(" " + line[1:-1].rstrip(" \t") + "\n" if line.startswith(" ") and line.endswith("\n") else line
                       for line in whole_math.splitlines(keepends=True))
    check("strip-source-blank-line-spaces", "calculator.py", stripped, False)
    check("wrong-first-context-line", "factorial.py", whole_cli.replace(" import sys\n", " import os\n", 1), False)
    check("literal-json-escaped-quotes-in-context", "calculator.py",
          whole_math.replace(' """Mathematical', ' \\"\\"\\"Mathematical', 1), False)
    # Use the actual generated header rather than assume an authored line count.
    import re
    recounted = re.sub(r"@@ -1,\d+ \+1,\d+ @@", "@@ -1,999 +1,999 @@", whole_math, count=1)
    check("wrong-hunk-counts-recounted-by-git", "calculator.py", recounted, True)
    (REPORT / "patch-controls.json").write_text(json.dumps(cases, indent=2) + "\n")

    # Full real loop/client code with fake HTTP replies and deferred Docker.
    workspace = clone(scratch / "wire-workspace")
    replies = iter([
        assistant(*(call("read_" + str(i), "read_file", path=name) for i, name in enumerate(original))),
        assistant(*(call("edit_" + str(i), "apply_diff", path=name, diff=valid[name]) for i, name in enumerate(original))),
        assistant(),
    ])
    boundaries = []
    import requests
    def provider(url, **options):
        assert url == API_URL
        body = requests.Request("POST", API_URL, json=options["json"]).prepare().body
        decoded = json.loads(body)
        for message in decoded["messages"]:
            if message["role"] == "tool":
                value = json.loads(message["content"])
                if "content" in value:
                    name = value["path"]
                    assert value["content"].encode("utf-8") == original[name].encode("utf-8")
                    assert value["ends_with_newline"] is False
                    boundaries.append({"path": name, "source_sha256": digest(value["content"].encode("utf-8")),
                                       "source_roundtrip_exact": True, "ends_with_newline": value["ends_with_newline"],
                                       "source_first_line_repr": repr(value["content"].splitlines()[0]),
                                       "inner_tool_json_prefix_repr": repr(message["content"][:180]),
                                       "outer_json_bytes": len(body)})
            for requested in message.get("tool_calls") or []:
                if requested["function"]["name"] == "apply_diff":
                    args = json.loads(requested["function"]["arguments"])
                    assert args["diff"] == valid[args["path"]]
        message = next(replies)
        response = Mock(ok=True, status_code=200)
        response.json.return_value = {"choices": [{"finish_reason": "tool_calls" if message.get("tool_calls") else "stop",
                                                   "message": copy.deepcopy(message)}]}
        return response
    with patch.dict(os.environ, {"OPENROUTER_API_KEY": "offline-probe-placeholder", "RESPAN_API_KEY": ""}), \
            patch("requests.post", side_effect=provider), \
            patch("harness.tools.run_demo_tests", return_value=DockerTestResult(reason="forensic_docker_deferred")), \
            patch("builtins.input", return_value="yes"), redirect_stdout(io.StringIO()):
        loop = run_tool_loop("offline/probe", (RUN / "request.txt").read_text(), workspace, max_model_calls=3)
    assert loop.model_calls == 3 and loop.stop_reason == "model_finished"
    assert loop.patch_applied and all((workspace.root / name).read_bytes() == expected[name].encode() for name in expected)
    (REPORT / "wire-boundary.json").write_text(json.dumps({"actual_http_sent": False, "roundtrips": boundaries,
        "native_model_attempts_mocked": loop.model_calls, "real_git_edits_in_temp_only": 2,
        "automatic_test_results": "stubbed unverified; actual Docker verification is a separate step",
        "locale_encoding_for_text_subprocess": locale.getpreferredencoding(False)}, indent=2) + "\n")

    # Exact read_file preservation for CRLF/Unicode/empty/no-final-LF controls.
    reads = []
    for index, content in enumerate((b"", b"x = 1", b"x = 1\n", '# שלום\r\nx = 1\r\n'.encode("utf-8"))):
        with tempfile.TemporaryDirectory(prefix="read-", dir=scratch) as temporary:
            path = Path(temporary) / "sample.py"
            path.write_bytes(content)
            read = WorkspaceTools(Workspace(temporary)).read_file("sample.py")
            inner = json.dumps(read, ensure_ascii=True)
            outer = json.dumps({"messages": [{"role": "tool", "content": inner}]})
            restored = json.loads(json.loads(outer)["messages"][0]["content"])
            assert restored["content"].encode("utf-8") == content
            reads.append({"case": index, "bytes": len(content), "sha256": digest(content),
                          "source_and_json_roundtrip_exact": True, "ends_with_newline": read["ends_with_newline"]})
    (REPORT / "read-controls.json").write_text(json.dumps(reads, indent=2) + "\n")
    Path("/tmp/icode-rootcause-temp-workspace.txt").write_text(str(workspace.root) + "\n")
    Path("/tmp/icode-rootcause-temp-root.txt").write_text(str(scratch) + "\n")
    summary = {"patch_cases": len(cases), "successful_controls": sum(c["status"] == "success" for c in cases),
               "expected_rejections": sum(c["status"] == "error" for c in cases),
               "all_assertions_passed": True, "read_controls": len(reads), "temporary_workspace_retained_for_docker": True}
    (REPORT / "probe-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    with patch("requests.sessions.Session.send", side_effect=AssertionError("Real network disabled")):
        main()
