"""Native semantic lookup with fake embeddings and both HTTP destinations mocked."""

import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from test_run_tests_tool import NativeToolFixture, assistant, call
from test_semantic import FakeEmbedder
from harness.semantic import SemanticIndex, LocalEmbedder
from harness.tool_loop import run_tool_loop
from harness.tools import TOOL_DEFINITIONS, WorkspaceTools
from harness.tracing import RunTrace


class TestSemanticIntegration(NativeToolFixture):
    def setUp(self):
        super().setUp()
        self.embedder = FakeEmbedder()
        self.semantic = SemanticIndex(self.workspace, embedder=self.embedder)
        factory = patch("harness.tools.SemanticIndex", return_value=self.semantic)
        self.factory = factory.start()
        self.addCleanup(factory.stop)
        (self.root / "factorial.py").write_text(
            'def multiply(a, b):\n    return a * b\n\n'
            'def apple():\n    return "apple"\n\n'
            'def banana():\n    return "banana"\n\n'
            'def other():\n    return 0\n')

    def semantic_span(self):
        return next(row for row in self.uploads[-1]["logs"] if row["span_name"] == "search_semantic")

    def test_native_search_feedback_drives_next_read_lines_with_matching_ids(self):
        original = (self.root / "factorial.py").read_bytes()
        baseline = self.test_file.read_bytes()
        events = []
        self.messages = iter([assistant(call("semantic_1", "search_semantic", {"query":"multiply numbers"}))])

        def respond(url, **kwargs):
            # Choose the next tool arguments from the actual returned search
            # result, rather than hardcoding the path/range into the test model.
            if url.endswith('/chat/completions') and len(self.sent) == 1:
                feedback = kwargs["json"]["messages"][-1]
                self.assertEqual(feedback["tool_call_id"], "semantic_1")
                match = json.loads(feedback["content"])["matches"][0]
                arguments = {key:match[key] for key in ("path","start_line","end_line")}
                self.messages = iter([assistant(call("lines_1", "read_lines", arguments)), assistant()])
            return self.respond(url, **kwargs)

        self.post.side_effect = respond
        run = run_tool_loop("test/model", "Find multiplication and inspect its code.", self.workspace,
                            max_model_calls=3, on_tool_event=events.append)
        results = self.tool_results(run)
        self.assertEqual((run.stop_reason, run.model_calls), ("model_finished", 3))
        self.assertEqual([row["tool_call_id"] for row in run.messages if row["role"] == "tool"],
                         ["semantic_1", "lines_1"])
        self.assertEqual(len(results[0]["matches"]), 3)
        best = results[0]["matches"][0]
        self.assertEqual((best["path"],best["name"],best["start_line"],best["end_line"]),
                         ("factorial.py","multiply",1,2))
        self.assertIn("score",best)
        self.assertEqual([row["text"] for row in results[1]["lines"]],
                         ['def multiply(a, b):','    return a * b'])
        self.assertEqual(self.sent[2]["messages"][-1]["tool_call_id"], "lines_1")
        self.assertEqual(self.sent[0]["messages"][1],
                         {"role":"user","content":"Find multiplication and inspect its code."})
        self.assertNotIn("factorial.py",json.dumps(self.sent[0]))
        span = self.semantic_span()
        self.assertEqual(span["metadata"]["tool_call_id"], "semantic_1")
        self.assertTrue(span["metadata"]["feedback_in_model_request"])
        self.assertEqual(span["metadata"]["semantic_search"]["result_count"],3)
        self.assertGreaterEqual(span["latency"],0)
        payload = json.dumps(self.uploads[-1])
        for forbidden in ('multiply numbers','factorial.py','def multiply','vector','matches','start_line','"name"'):
            self.assertNotIn(forbidden,payload)
        self.assertNotIn("matches",json.dumps(events))
        self.assertEqual((self.root / "factorial.py").read_bytes(),original)
        self.assertEqual(self.test_file.read_bytes(),baseline)
        self.assertFalse(run.patch_applied)
        self.docker.assert_not_called()

    def test_schema_accepts_query_only_and_advertises_three_results(self):
        definition = next(item["function"] for item in TOOL_DEFINITIONS if item["function"]["name"] == "search_semantic")
        self.assertEqual(definition["parameters"], {"type":"object","properties":{
            "query":{"type":"string","minLength":1,"maxLength":200}},
            "required":["query"],"additionalProperties":False})
        self.assertIn("three",definition["description"])
        self.messages = iter([assistant(),])
        self.run_loop()
        self.assertIn(definition, [row["function"] for row in self.sent[0]["tools"]])

    def test_no_semantic_call_never_loads_model_or_optional_libraries(self):
        with patch.object(LocalEmbedder,"_load",side_effect=AssertionError("unexpected model load")):
            self.messages = iter([assistant(call("list","list_files",{})),assistant()])
            self.run_loop()
        code = """
import sys
from unittest.mock import patch
with patch('dotenv.load_dotenv'):
    from harness.tools import WorkspaceTools
from harness.workspace import Workspace
WorkspaceTools(Workspace(sys.argv[1]))
assert not any(name in sys.modules for name in ('torch','numpy','sentence_transformers'))
"""
        result = subprocess.run([sys.executable,"-B","-c",code,str(self.root)],
                                capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)

    def test_engine_controls_refresh_and_reuses_vectors_on_second_native_search(self):
        self.messages = iter([assistant(call("first","search_semantic",{"query":"multiply"})),
                              assistant(call("second","search_semantic",{"query":"apple"})),assistant()])
        with patch.object(self.semantic,"refresh",wraps=self.semantic.refresh) as refresh:
            run = self.run_loop(limit=3)
        self.assertEqual(refresh.call_count,2)
        first,second = self.tool_results(run)
        self.assertEqual(first["refresh"]["embedded_blocks"],4)
        self.assertEqual(second["refresh"]["embedded_blocks"],0)
        self.assertEqual(second["refresh"]["reused_blocks"],4)

    def test_native_range_reads_follow_ast_lines_after_unicode_separator_and_edit(self):
        source = 'text = "a\u2028b"\n\ndef multiply(a,b):\n    return a*b\n'
        (self.root / "factorial.py").write_text(source)
        tools = WorkspaceTools(self.workspace)
        first = tools.execute("search_semantic",{"query":"multiply"})["matches"][0]
        self.assertEqual((first["start_line"],first["end_line"]),(3,4))
        (self.root / "factorial.py").write_text('\n\n' + source)
        updated = tools.execute("search_semantic",{"query":"multiply"})["matches"][0]
        self.assertEqual((updated["start_line"],updated["end_line"]),(5,6))
        lines = tools.execute("read_lines",{key:updated[key] for key in ("path","start_line","end_line")})
        self.assertEqual([row["text"] for row in lines["lines"]],['def multiply(a,b):','    return a*b'])
        literal = tools.execute("search_text",{"query":"def multiply"})
        self.assertEqual(literal["matches"][0]["line_number"],5)

    def test_index_empty_is_success_with_message_and_coverage(self):
        (self.root / "factorial.py").unlink()
        self.messages = iter([assistant(call("empty","search_semantic",{"query":"multiply"})),assistant()])
        result = self.tool_results(self.run_loop())[0]
        self.assertEqual((result["status"],result["code"],result["matches"]),("success","index_empty",[]))
        self.assertIn("No searchable blocks",result["message"])
        self.assertEqual(result["refresh"]["indexed_blocks"],0)
        metadata = self.semantic_span()["metadata"]["semantic_search"]
        self.assertEqual((metadata["result_count"],metadata["code"]),(0,"index_empty"))

    def test_missing_model_and_controlled_engine_errors_reach_next_request(self):
        for code in ("model_unavailable","model_mismatch","cache_unavailable","embedding_failed","semantic_failed"):
            with self.subTest(code=code):
                self.messages = iter([assistant(call("failed","search_semantic",{"query":"multiply"})),assistant()])
                with patch.object(self.semantic,"search",return_value={"status":"error","code":code,"matches":[]}):
                    run = self.run_loop()
                result = self.tool_results(run)[0]
                self.assertEqual((result["status"],result["code"]),("error",code))
                self.assertTrue(result["message"])
                self.assertEqual(json.loads(self.sent[-1]["messages"][-1]["content"]),result)
                self.assertEqual(self.semantic_span()["metadata"]["semantic_search"]["code"],code)
                self.assertEqual(run.stop_reason,"model_finished")

    def test_actual_missing_weights_uses_local_error_without_import_or_download(self):
        self.semantic.embedder = LocalEmbedder()
        self.messages = iter([assistant(call("missing","search_semantic",{"query":"multiply"})),assistant()])
        with patch("harness.semantic.MODEL_CACHE",self.root / "missing-model"):
            result = self.tool_results(self.run_loop())[0]
        self.assertEqual(result["code"],"model_unavailable")
        self.assertIn("no download was attempted",result["message"])

    def test_unexpected_search_failure_is_controlled_without_exception_text_or_retry(self):
        self.messages = iter([assistant(call("failed","search_semantic",{"query":"multiply"})),assistant()])
        with patch.object(self.semantic,"search",side_effect=RuntimeError("/Users/private/code router-fake-key")) as search:
            run = self.run_loop()
        result = self.tool_results(run)[0]
        self.assertEqual(result["code"],"semantic_failed")
        self.assertNotIn("private",json.dumps(result)+json.dumps(self.uploads))
        search.assert_called_once_with("multiply")
        self.assertEqual(run.model_calls,2)

    def test_strict_arguments_and_invalid_queries_cannot_override_workspace_or_limits(self):
        tools = WorkspaceTools(self.workspace)
        with patch.object(self.semantic,"search",wraps=self.semantic.search) as search:
            for args in ({},{"query":"a","root":"/"},{"query":"a","limit":100},{"query":"a","cache":"elsewhere"}):
                self.assertEqual(tools.execute("search_semantic",args)["code"],"invalid_arguments")
            search.assert_not_called()
        for query in (None,1,""," ","x"*201,"a\nb"):
            self.assertEqual(tools.execute("search_semantic",{"query":query})["code"],"invalid_arguments")
        self.assertEqual(tools.execute("search_semantic",{"query":"word "*31})["code"],"query_too_long")

    def test_partial_index_coverage_reaches_model_and_only_counters_reach_trace(self):
        (self.root / "large.py").write_text('value = "' + 'word '*100 + '"\n')
        self.messages = iter([assistant(call("lookup","search_semantic",{"query":"multiply"})),assistant()])
        result = self.tool_results(self.run_loop())[0]
        self.assertTrue(result["refresh"]["truncated"])
        self.assertEqual(result["refresh"]["skipped_blocks"],1)
        metadata = self.semantic_span()["metadata"]["semantic_search"]
        self.assertTrue(metadata["truncated"])
        self.assertEqual(metadata["skipped_blocks"],1)
        self.assertNotIn("large.py",json.dumps(self.uploads[-1]))

    def test_final_budget_feedback_is_retained_without_extra_model_request(self):
        self.messages = iter([assistant(call("last","search_semantic",{"query":"multiply"}))])
        run = self.run_loop(limit=1)
        self.assertEqual((run.model_calls,run.stop_reason),(1,"call_limit"))
        self.assertEqual(len(self.sent),1)
        self.assertEqual(self.tool_results(run)[0]["status"],"success")
        self.assertFalse(self.semantic_span()["metadata"]["feedback_in_model_request"])

    def test_duplicate_tool_ids_are_rejected_before_search_side_effect(self):
        self.messages = iter([assistant(call("same","search_semantic",{"query":"a"}),
                                         call("same","search_semantic",{"query":"b"}))])
        with patch.object(self.semantic,"search",side_effect=AssertionError("must not dispatch")):
            run = self.run_loop()
        self.assertEqual((run.stop_reason,run.model_calls),("protocol_error",1))
        self.assertEqual(self.tool_results(run),[])

    def test_trace_export_failure_does_not_repeat_search_or_model_calls(self):
        self.export_failure = True
        self.messages = iter([assistant(call("lookup","search_semantic",{"query":"multiply"})),assistant()])
        with patch.object(self.semantic,"search",wraps=self.semantic.search) as search:
            run = self.run_loop()
        search.assert_called_once()
        self.assertEqual((run.model_calls,run.tracing.code),(2,"timeout"))
        self.assertEqual(len(self.uploads),1)

    def test_trace_record_failure_does_not_repeat_search_or_stop_model_loop(self):
        self.messages = iter([assistant(call("lookup","search_semantic",{"query":"multiply"})),assistant()])
        trace = RunTrace("test/model",2)
        original = trace.record

        def record(event):
            if event["event"] == "tool_end":
                raise RuntimeError("private trace failure")
            original(event)

        with patch.object(trace,"record",side_effect=record), patch.object(self.semantic,"search",wraps=self.semantic.search) as search:
            run = run_tool_loop("test/model","Find multiplication.",self.workspace,max_model_calls=2,trace=trace)
        self.assertEqual((run.model_calls,run.stop_reason,run.tracing.code),(2,"model_finished","recording_error"))
        search.assert_called_once()
        self.assertEqual(self.tool_results(run)[0]["status"],"success")

    def test_semantic_discovery_cannot_create_an_edit_snapshot(self):
        original = (self.root / "factorial.py").read_bytes()
        self.messages = iter([assistant(call("lookup","search_semantic",{"query":"multiply"})),
                              assistant(call("patch","apply_diff",{"path":"factorial.py","diff":"unused"})),assistant()])
        run = self.run_loop(limit=3)
        self.assertEqual(self.tool_results(run)[1]["code"],"read_required")
        self.assertEqual((self.root / "factorial.py").read_bytes(),original)
        self.docker.assert_not_called()

    def test_native_search_retains_workspace_exclusions(self):
        (self.root / "secrets.py").write_text('def multiply():\n    return "forbidden-sentinel"\n')
        (self.root / "evidence").mkdir()
        (self.root / "evidence/code.py").write_text('def multiply():\n    return "forbidden-sentinel"\n')
        self.messages = iter([assistant(call("lookup","search_semantic",{"query":"multiply"})),assistant()])
        result = self.tool_results(self.run_loop())[0]
        self.assertTrue(all(row["path"]=="factorial.py" for row in result["matches"]))
        self.assertNotIn("forbidden-sentinel",str(self.embedder.encoded))


class TestSemanticNamesAndTraceBoundary(unittest.TestCase):
    def test_semantic_names_are_current_qualified_and_do_not_reembed_cached_vectors(self):
        import tempfile
        from harness.workspace import Workspace
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "code.py").write_text('class Calculator:\n    def multiply(self,a,b):\n        return a*b\n')
            embedder = FakeEmbedder()
            index = SemanticIndex(Workspace(temporary),embedder=embedder)
            index.refresh()
            cache = root / ".icode-cache/index.json"
            document = json.loads(cache.read_text())
            row = document["files"]["code.py"]["blocks"][0]
            vectors = copy.deepcopy(row["vector"])
            row["name"] = "injected-name-sentinel"
            cache.write_text(json.dumps(document))
            stats = index.refresh()
            row = json.loads(cache.read_text())["files"]["code.py"]["blocks"][0]
            self.assertEqual(row["name"],"Calculator.multiply")
            self.assertEqual(row["vector"],vectors)
            self.assertEqual(stats["embedded_blocks"],0)
            del row["name"]
            document["files"]["code.py"]["blocks"][0] = row
            cache.write_text(json.dumps(document))
            with patch.object(embedder,"token_count",side_effect=AssertionError("old cache re-tokenized")):
                self.assertEqual(index.refresh()["reused_blocks"],1)
            self.assertEqual(json.loads(cache.read_text())["files"]["code.py"]["blocks"][0]["name"],"Calculator.multiply")

    def test_trace_boundary_drops_content_vectors_paths_and_bad_primitive_types(self):
        trace = RunTrace("test/model",1)
        trace.record({"event":"model_start","round":1})
        trace.record({"event":"model_end","round":1,"attempted":True,"outcome":"success"})
        trace.record({"event":"tool_start","round":1,"tool":"search_semantic","tool_call_id":"lookup"})
        trace.record({"event":"tool_end","round":1,"tool_call_id":"lookup","outcome":"success",
                      "search_result":{"matches":[{"text":"source-sentinel"}]},
                      "semantic_search":{"result_count":True,"skipped_files":-1,"skipped_blocks":99999999,
                                         "truncated":"false","code":["model_unavailable"],
                                         "query":"query-sentinel","matches":[],"path":"secret.py",
                                         "vector":[1,2,3],"name":"name-sentinel"}})
        metadata = trace.logs[-1]["metadata"]
        self.assertEqual(metadata["semantic_search"],{})
        for forbidden in ('source-sentinel','query-sentinel','secret.py','vector','name-sentinel','search_result'):
            self.assertNotIn(forbidden,json.dumps(trace.logs))

    def test_preflight_failure_does_not_claim_semantic_feedback_was_sent(self):
        trace = RunTrace("test/model",2)
        trace.record({"event":"model_start","round":1})
        trace.record({"event":"model_end","round":1,"attempted":True,"outcome":"success"})
        trace.record({"event":"tool_start","round":1,"tool":"search_semantic","tool_call_id":"lookup"})
        trace.record({"event":"tool_end","round":1,"tool_call_id":"lookup","outcome":"success",
                      "semantic_search":{"result_count":0,"code":"index_empty"}})
        trace.record({"event":"model_start","round":2})
        trace.record({"event":"model_end","round":2,"attempted":False,"outcome":"api_error"})
        self.assertFalse(trace.logs[-1]["metadata"]["feedback_in_model_request"])


if __name__ == "__main__":
    unittest.main()
