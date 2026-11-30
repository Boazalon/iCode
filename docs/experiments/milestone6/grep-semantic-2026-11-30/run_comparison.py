"""Frozen M6 experiment; run from repo root. No provider calls or demo execution.

prepare builds the existing index and prints a block catalog without queries.
run requires a separately frozen definition.json containing premarked answers.
All writes are limited to this new evidence folder and its disposable workspace.
"""

import argparse
import datetime
import difflib
import errno
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import socket
import subprocess
import sys
from time import perf_counter_ns

ROOT = Path.cwd()
EVIDENCE = ROOT / "docs/experiments/milestone6/grep-semantic-2026-11-30"
WORK = ROOT / ".icode-cache/m6-comparison-2026-11-30/workspace"
sys.path.insert(0, str(ROOT))

from harness.discovery import CodeDiscovery, filtered_line, source_lines
from harness.semantic import LocalEmbedder, SemanticIndex
from harness.workspace import Workspace


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write_new(name, value, *, frozen=False):
    path = EVIDENCE / name
    with path.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(value, indent=2, sort_keys=True) + "\n")
    if frozen:
        path.chmod(0o444)
        with (EVIDENCE / (name + ".sha256")).open("x") as stream:
            stream.write(digest(path.read_bytes()) + "  " + name + "\n")


def read_frozen(name, hash_name=None):
    data = (EVIDENCE / name).read_bytes()
    expected = (EVIDENCE / (hash_name or name + ".sha256")).read_text().split()[0]
    assert digest(data) == expected, "Frozen experiment input changed"
    return json.loads(data)


def block_id(row):
    return f"{row['path']}:{row['start_line']}-{row['end_line']}"


class TimedIndex(SemanticIndex):
    """Time the existing refresh, without changing retrieval or embedding logic."""

    def refresh(self):
        start = perf_counter_ns()
        result = super().refresh()
        self.refresh_ns = perf_counter_ns() - start
        return result


def project_corpus(index):
    snapshot = CodeDiscovery(index.workspace).python_sources()
    assert not snapshot.truncated and snapshot.skipped_files == 0
    document = json.loads((WORK / ".icode-cache/index.json").read_text())
    rows = []
    for path, record in sorted(document["files"].items()):
        lines = [filtered_line(line) for line in source_lines(snapshot.sources[path])]
        for block in record["blocks"]:
            text = "\n".join(lines[block["start_line"] - 1:block["end_line"]])
            assert digest(text.encode()) == block["hash"]
            row = {key:block[key] for key in ("name","start_line","end_line","hash")}
            row.update(path=path, text=text)
            row["id"] = block_id(row)
            rows.append(row)
    return sorted(rows, key=lambda row:(row["path"],row["start_line"],row["end_line"]))


def grep_input(rows):
    """Only indexed, filtered spans; map virtual stdin lines to original blocks."""
    lines, mapping = [], []
    for row in rows:
        for offset, text in enumerate(row["text"].split("\n")):
            lines.append(text)
            mapping.append((row,row["start_line"] + offset))
    return ("\n".join(lines) + "\n").encode("utf-8"), mapping


def grep_lookup(query, prepared):
    data, mapping = prepared
    start = perf_counter_ns()
    result = subprocess.run(["/usr/bin/grep","-n","-F","-e",query], input=data,
                            capture_output=True, timeout=10, env={"LC_ALL":"C"})
    assert result.returncode in (0,1), "grep failed"
    found, seen = [], set()
    output_lines = result.stdout.splitlines()
    for line in output_lines:
        number, separator, text = line.partition(b":")
        assert separator and number.isdigit()
        row, source_number = mapping[int(number) - 1]
        if row["id"] not in seen:
            seen.add(row["id"])
            if len(found) < 3:
                found.append({**{key:row[key] for key in ("id","path","name","start_line","end_line","hash")},
                              "line_number":source_number,"matching_line":text.decode("utf-8")})
    return {"matches":found,"lookup_ns":perf_counter_ns() - start,
            "exit_code":result.returncode,"matched_lines":len(output_lines),
            "distinct_matching_blocks":len(seen),"raw_stdout":result.stdout.decode("utf-8")}


def semantic_lookup(index, query, corpus):
    start = perf_counter_ns()
    result = index.search(query)
    total = perf_counter_ns() - start
    assert result["status"] == "success", "Semantic lookup failed"
    assert result["refresh"]["embedded_blocks"] == 0, "Unexpected reindex during lookup"
    known = {row["id"]:row for row in corpus}
    for row in result["matches"]:
        row["id"] = block_id(row)
        assert row["id"] in known and row["hash"] == known[row["id"]]["hash"]
        assert row["name"] == known[row["id"]]["name"]
    return {"matches":result["matches"],"lookup_ns":total - index.refresh_ns,
            "refresh_ns":index.refresh_ns,"total_ns":total,"refresh":result["refresh"]}


def mark_hit(result, answers):
    result["hit"] = any(row["id"] in answers for row in result["matches"])
    for row in result["matches"]:
        row["correct"] = row["id"] in answers
    return result


def verify_baseline(protocol):
    for path, expected in protocol["files_sha256"].items():
        assert digest((WORK / path).read_bytes()) == expected
        assert digest((EVIDENCE / "baseline" / path).read_bytes()) == expected
        assert digest((ROOT / "demo_workspace" / path).read_bytes()) == expected


def setup_network_deny():
    os.environ.update(HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",
                      HF_HUB_DISABLE_TELEMETRY="1",HF_HUB_DISABLE_IMPLICIT_TOKEN="1",
                      HF_HOME=str(ROOT / ".icode-cache/huggingface"),
                      TORCH_HOME=str(ROOT / ".icode-cache/torch"),
                      XDG_CACHE_HOME=str(ROOT / ".icode-cache/xdg"),
                      TOKENIZERS_PARALLELISM="false",PYTHON_DOTENV_DISABLED="1")
    try:
        with socket.create_connection(("127.0.0.1",9),timeout=1):
            raise AssertionError("OS network deny policy missing")
    except OSError as error:
        assert error.errno in (errno.EPERM,errno.EACCES), error.errno
    attempts = []

    def deny(event, arguments):
        if event in ("socket.connect","socket.getaddrinfo","socket.sendto"):
            attempts.append(event)
            raise AssertionError("Unexpected network attempt")

    sys.addaudithook(deny)
    return attempts


def load_index():
    embedder = LocalEmbedder()
    start = perf_counter_ns()
    embedder._load()  # Separately measure the existing lazy CPU runtime.
    return TimedIndex(Workspace(str(WORK)),embedder=embedder), perf_counter_ns() - start


def prepare(protocol):
    assert not (EVIDENCE / "preparation.json").exists()
    verify_baseline(protocol)
    index, load_ns = load_index()
    assert not (WORK / ".icode-cache/index.json").exists(), "Use a fresh experiment workspace"
    stats = index.refresh()
    rows = project_corpus(index)
    assert rows and len({row["id"] for row in rows}) == len(rows)
    write_new("corpus.json",rows,frozen=True)
    data, _ = grep_input(rows)
    with (EVIDENCE / "grep-input.txt").open("xb") as stream:
        stream.write(data)
    report = {"created_at_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "queries_executed":0,"model_load_ns":load_ns,"initial_index_ns":index.refresh_ns,
              "index":stats,"model":index.embedder.signature,"python":platform.python_version(),
              "machine":platform.machine(),"macos":platform.mac_ver()[0],
              "versions":{name:importlib.metadata.version(name) for name in (
                  "sentence-transformers","torch","transformers","numpy","tokenizers")}}
    write_new("preparation.json",report,frozen=True)
    print(json.dumps(report,indent=2))
    print("PRODUCTION BLOCK CATALOG (no lookup scores)")
    for row in rows:
        if not row["path"].startswith("tests/"):
            print(row["id"],row["name"])


def compare_question(question, answers, index, rows):
    grep = mark_hit(grep_lookup(question["grep_query"],grep_input(rows)),answers)
    semantic = mark_hit(semantic_lookup(index,question["semantic_query"],rows),answers)
    return {**question,"accepted_block_ids":answers,"grep":grep,"semantic":semantic}


def line_shift(protocol, definition, index, original_rows):
    repeat = protocol["repeat"]
    question = next(row for row in protocol["questions"] if row["id"] == repeat["question_id"])
    target = WORK / repeat["edit_path"]
    before = target.read_bytes()
    after = b"\n\n" + before
    target.write_bytes(after)
    with (EVIDENCE / "line-shift.diff").open("x") as stream:
        stream.writelines(difflib.unified_diff(before.decode().splitlines(keepends=True),
                         after.decode().splitlines(keepends=True),fromfile="a/calculator.py",tofile="b/calculator.py"))
    (EVIDENCE / "after").mkdir()
    (EVIDENCE / "after/calculator.py").write_bytes(after)
    refresh = index.refresh()
    refresh_ns = index.refresh_ns
    rows = project_corpus(index)
    before_answers = definition["accepted_answers"][question["id"]]
    shifted = []
    for old in before_answers:
        new = next(row for row in rows if row["path"] == old["path"] and row["hash"] == old["hash"]
                   and row["start_line"] == old["start_line"] + 2 and row["end_line"] == old["end_line"] + 2)
        shifted.append({key:new[key] for key in ("id","path","name","start_line","end_line","hash")})
    comparison = compare_question(question,[row["id"] for row in shifted],index,rows)
    read = CodeDiscovery(index.workspace).read_lines(shifted[0]["path"],shifted[0]["start_line"],shifted[0]["end_line"])
    original = next(row for row in original_rows if row["id"] == before_answers[0]["id"])
    assert "\n".join(row["text"] for row in read["lines"]) == original["text"]
    report = {"edit":"prepend two LF bytes in disposable copy only","path":repeat["edit_path"],
              "before_sha256":digest(before),"after_sha256":digest(after),
              "before_answers":before_answers,"after_answers":shifted,
              "explicit_refresh":refresh,"explicit_refresh_ns":refresh_ns,
              "repeated_question":comparison,"read_lines":read,"content_unchanged":True}
    write_new("line-shift.json",report)
    return report


def console_report(report):
    lines = ["iCode M6: frozen grep vs local semantic lookup",
             "Model: " + report["model"]["id"],"Questions, answer blocks and timing rules were frozen before search.",
             f"Corpus: {report['corpus_blocks']} filtered blocks; visible tests included.",
             f"Initial model load: {report['setup']['model_load_ns']/1e9:.6f} s",
             f"Initial indexing: {report['setup']['initial_index_ns']/1e9:.6f} s",
             f"Search-process model reload: {report['search_setup']['model_reload_ns']/1e9:.6f} s",
             f"Cached refresh before questions: {report['search_setup']['cached_refresh_ns']/1e9:.6f} s",""]
    for row in report["questions"]:
        lines += [row["id"] + ": " + row["question"], "  Premarked answers: " + ", ".join(row["accepted_block_ids"])]
        for method in ("grep","semantic"):
            result = row[method]
            lines += [f"  {method} query: {row[method + '_query']}",
                      f"  {method}: hit={result['hit']}; lookup={result['lookup_ns']/1e6:.6f} ms"]
            if method == "semantic":
                lines.append(f"    refresh={result['refresh_ns']/1e6:.6f} ms; full call={result['total_ns']/1e6:.6f} ms")
            if not result["matches"]:
                lines.append("    (no matching blocks)")
            for rank, match in enumerate(result["matches"],1):
                score = f" cosine={match['score']:.6f}" if method == "semantic" else ""
                lines.append(f"    {rank}. {match['id']} {match['name']}{score}; correct={match['correct']}")
        lines.append("")
    for method in ("grep","semantic"):
        summary = report["summary"][method]
        lines.append(f"{method}: {summary['hits']}/4; total lookup={summary['lookup_total_ns']/1e6:.6f} ms; mean={summary['lookup_total_ns']/4e6:.6f} ms")
    shift = report["line_shift"]
    lines += ["", "Line-shift check (same q1 queries):", "  " + shift["before_answers"][0]["id"] + " -> " + shift["after_answers"][0]["id"],
              f"  same block content/hash: {shift['content_unchanged']}",
              f"  grep hit={shift['repeated_question']['grep']['hit']}; semantic hit={shift['repeated_question']['semantic']['hit']}",
              "No provider calls; OS network denied. Single-pass measurements, no tuning."]
    return "\n".join(lines) + "\n"


def run(protocol):
    assert not any((EVIDENCE / name).exists() for name in ["results.json","q1.json","q2.json","q3.json","q4.json"])
    definition = read_frozen("definition.json")
    preparation = read_frozen("preparation.json")
    frozen_rows = read_frozen("corpus.json")
    verify_baseline(protocol)
    index, reload_ns = load_index()
    stats = index.refresh()
    refresh_ns = index.refresh_ns
    assert stats["embedded_blocks"] == 0
    rows = project_corpus(index)
    assert rows == frozen_rows
    questions = []
    for question in protocol["questions"]:
        answers = [row["id"] for row in definition["accepted_answers"][question["id"]]]
        result = compare_question(question,answers,index,rows)
        write_new(question["id"] + ".json",result)
        questions.append(result)
    shifted = line_shift(protocol,definition,index,rows)
    report = {"created_at_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "definition_sha256":digest((EVIDENCE / "definition.json").read_bytes()),
              "protocol_sha256":digest((EVIDENCE / "protocol.json").read_bytes()),
              "corpus_sha256":digest((EVIDENCE / "corpus.json").read_bytes()),
              "corpus_blocks":len(rows),"setup":preparation,"model":index.embedder.signature,
              "search_setup":{"model_reload_ns":reload_ns,"cached_refresh_ns":refresh_ns,"cached_refresh":stats},
              "questions":questions,"summary":{method:{"hits":sum(row[method]["hit"] for row in questions),
                 "lookup_total_ns":sum(row[method]["lookup_ns"] for row in questions)} for method in ("grep","semantic")},
              "line_shift":shifted,"os_network_denied":True}
    write_new("results.json",report)
    text = console_report(report)
    with (EVIDENCE / "console.txt").open("x") as stream:
        stream.write(text)
    print(text)
    assert read_frozen("definition.json") == definition
    assert read_frozen("corpus.json") == frozen_rows
    for path, expected in protocol["files_sha256"].items():
        assert digest((EVIDENCE / "baseline" / path).read_bytes()) == expected
        assert digest((ROOT / "demo_workspace" / path).read_bytes()) == expected


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=("prepare","run"))
    phase = parser.parse_args().phase
    attempts = setup_network_deny()
    protocol = read_frozen("protocol.json","protocol.sha256")
    (prepare if phase == "prepare" else run)(protocol)
    assert not attempts
