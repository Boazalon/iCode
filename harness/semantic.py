"""Local, bounded semantic indexing. No tool-loop or provider integration.

The module imports only the stdlib and discovery. The optional ML libraries and
model weights are loaded on first semantic computation, never on construction.
"""

import ast
from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import stat
import warnings
from uuid import uuid4

from harness.discovery import CodeDiscovery, MAX_QUERY_CHARS, filtered_line, source_lines
from harness.workspace import Workspace


MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
MODEL_CACHE = Path(__file__).resolve().parent.parent / ".icode-cache/huggingface/hub"
MAX_CHUNK_LINES = 40
MAX_CHUNKS = 1024
MAX_CACHE_BYTES = 16 * 1024 * 1024
CHUNK_VERSION = "ast-statements-v1-lines40"


class SemanticError(ValueError):
    """Controlled codes only; never expose source or native exception text."""


def _hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _unit(vector, dimension):
    if (not isinstance(vector, list) or len(vector) != dimension
            or any(type(x) not in (int, float) or not math.isfinite(x) for x in vector)):
        raise ValueError("invalid_vector")
    norm = math.hypot(*vector)
    if not math.isfinite(norm) or norm == 0:
        raise ValueError("invalid_vector")
    return [x / norm for x in vector]


class LocalEmbedder:
    """Pinned local Safetensors snapshot; deliberately has no download fallback."""

    signature = {"id": MODEL_ID, "revision": MODEL_REVISION,
                 "dimension": 384, "max_tokens": 256}

    def __init__(self):
        self._model = None

    def _load(self):
        if self._model is None:
            snapshot = MODEL_CACHE / "models--sentence-transformers--all-MiniLM-L6-v2" / "snapshots" / MODEL_REVISION
            if not snapshot.is_dir():
                raise SemanticError("model_unavailable")
            os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                              HF_HUB_DISABLE_TELEMETRY="1", HF_HUB_DISABLE_IMPLICIT_TOKEN="1")
            try:
                from sentence_transformers import SentenceTransformer

                model = SentenceTransformer(
                    str(snapshot), device="cpu", local_files_only=True,
                    trust_remote_code=False, token=False,
                    model_kwargs={"use_safetensors": True},
                )
                if (model.max_seq_length != self.signature["max_tokens"]
                        or model.get_embedding_dimension() != self.signature["dimension"]
                        or next(model.parameters()).device.type != "cpu"):
                    raise SemanticError("model_mismatch")
                self._model = model
            except SemanticError:
                raise
            except Exception:
                raise SemanticError("model_unavailable") from None
        return self._model

    def token_count(self, text):
        try:
            return len(self._load().tokenizer(
                text, add_special_tokens=True, truncation=False, verbose=False)["input_ids"])
        except SemanticError:
            raise
        except Exception:
            raise SemanticError("embedding_failed") from None

    def encode(self, texts):
        if any(self.token_count(text) > self.signature["max_tokens"] for text in texts):
            raise SemanticError("text_too_long")
        try:
            return self._load().encode(
                texts, batch_size=16, normalize_embeddings=True,
                convert_to_numpy=True, show_progress_bar=False).tolist()
        except Exception:
            raise SemanticError("embedding_failed") from None


def _chunks(tree, lines, embedder):
    """Yield disjoint AST-based ranges, with an explicit None for omitted lines."""
    def split(start, end, cuts):
        text = "\n".join(lines[start - 1:end])
        if (end - start < MAX_CHUNK_LINES
                and embedder.token_count(text) <= embedder.signature["max_tokens"]):
            yield {"start_line": start, "end_line": end, "hash": _hash(text), "text": text}
            return
        if start == end:
            yield None  # One line cannot fit: never silently truncate its tokens.
            return
        candidates = [cut for cut in cuts if start < cut <= end]
        midpoint = (start + end + 1) / 2
        middle = (min(candidates, key=lambda cut: (abs(cut - midpoint), cut))
                  if candidates else (start + end + 1) // 2)
        yield from split(start, middle - 1, cuts)
        yield from split(middle, end, cuts)

    def candidates(nodes):
        for node in nodes:
            if isinstance(node, ast.ClassDef):
                yield from candidates(node.body)
            else:
                yield node

    start, end, cuts = None, None, set()
    for node in candidates(tree.body):
        first = min([node.lineno] + [item.lineno for item in getattr(node, "decorator_list", [])])
        if start is not None and first > end:
            yield from split(start, end, cuts)
            start, end, cuts = None, None, set()
        # Semicolon-separated statements can share a physical line. Merge their
        # ranges before splitting so both search and cache contain distinct rows.
        start = first if start is None else start
        end = node.end_lineno if end is None else max(end, node.end_lineno)
        for child in ast.walk(node):
            if isinstance(child, ast.stmt):
                cuts.update((child.lineno, child.end_lineno + 1))
    if start is not None:
        yield from split(start, end, cuts)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_key")
        result[key] = value
    return result


def _name_blocks(tree, blocks):
    """Label current ranges from syntax, never from untrusted cached strings."""
    owners = [(node.lineno, node.end_lineno, 1, "module." + type(node).__name__)
              for node in tree.body]

    def visit(node, scope=()):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            scope = (*scope, node.name)
            start = min([node.lineno] + [item.lineno for item in node.decorator_list])
            owners.append((start, node.end_lineno, 0, ".".join(scope)))
        for child in ast.iter_child_nodes(node):
            visit(child, scope)

    visit(tree)
    for block in blocks:
        start, end = block["start_line"], block["end_line"]
        candidates = [owner for owner in owners if owner[0] <= start <= end <= owner[1]]
        if candidates:
            first, last, _, name = min(candidates, key=lambda row: (row[1] - row[0], row[2]))
            if (start, end) != (first, last):
                name += f":{start}-{end}"
        else:
            name = f"module.Block:{start}-{end}"
        block["name"] = filtered_line(name)[:120]


class SemanticIndex:
    def __init__(self, workspace: Workspace, *, embedder=None):
        self.workspace = workspace
        self.discovery = CodeDiscovery(workspace)
        self.embedder = embedder if embedder is not None else LocalEmbedder()
        self._rows = []

    @property
    def _signature(self):
        return {"schema": 1, "chunking": CHUNK_VERSION, "model": self.embedder.signature}

    @contextmanager
    def _cache_directory(self, *, create=False):
        with self.workspace.open_directory() as root:
            if create:
                try:
                    os.mkdir(".icode-cache", mode=0o700, dir_fd=root)
                except FileExistsError:
                    pass
            descriptor = os.open(".icode-cache", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=root)
            try:
                yield descriptor
            finally:
                os.close(descriptor)

    def _read_cache(self):
        try:
            with self._cache_directory() as directory:
                descriptor = os.open("index.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
                with os.fdopen(descriptor, "rb") as stream:
                    info = os.fstat(stream.fileno())
                    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                        raise SemanticError("unsafe_cache")
                    if info.st_size > MAX_CACHE_BYTES:
                        return None
                    data = stream.read(MAX_CACHE_BYTES + 1)
            if len(data) > MAX_CACHE_BYTES:
                return None
            value = json.loads(data, object_pairs_hook=_unique_object)
            return value if isinstance(value, dict) else None
        except FileNotFoundError:
            return None
        except (UnicodeError, ValueError, RecursionError) as error:
            if isinstance(error, SemanticError):
                raise
            return None
        except OSError:
            raise SemanticError("cache_unavailable") from None

    def _write_cache(self, document):
        data = json.dumps(document, allow_nan=False, separators=(",", ":")).encode("utf-8")
        if len(data) > MAX_CACHE_BYTES:
            raise SemanticError("index_limit")
        temporary = "index-" + uuid4().hex + ".tmp"
        try:
            with self._cache_directory(create=True) as directory:
                created = False
                try:
                    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                                         0o600, dir_fd=directory)
                    created = True
                    with os.fdopen(descriptor, "wb") as stream:
                        stream.write(data)
                    os.replace(temporary, "index.json", src_dir_fd=directory, dst_dir_fd=directory)
                finally:
                    if created:
                        try:
                            os.unlink(temporary, dir_fd=directory)
                        except FileNotFoundError:
                            pass
        except OSError:
            raise SemanticError("cache_unavailable") from None

    def _cached_blocks(self, record, source_hash, lines):
        if (not isinstance(record, dict) or record.get("sha256") != source_hash
                or record.get("limited") is not False
                or record.get("filtered_sha256") != _hash("\n".join(lines))
                or not isinstance(record.get("blocks"), list)
                or len(record["blocks"]) > MAX_CHUNKS
                or type(record.get("skipped_blocks")) is not int
                or not 0 <= record["skipped_blocks"] <= len(lines)):
            return None
        previous_end = 0
        blocks = []
        try:
            for row in record["blocks"]:
                start, end = row["start_line"], row["end_line"]
                if (type(start) is not int or type(end) is not int
                        or not previous_end < start <= end <= len(lines)
                        or end - start >= MAX_CHUNK_LINES
                        or row["hash"] != _hash("\n".join(lines[start - 1:end]))):
                    return None
                _unit(row["vector"], self.embedder.signature["dimension"])
                if not math.isclose(math.hypot(*row["vector"]), 1.0, rel_tol=1e-6, abs_tol=1e-6):
                    return None
                vector = row["vector"]  # Preserve cached floats, without repeated rounding.
                blocks.append({"start_line": start, "end_line": end,
                               "hash": row["hash"], "vector": vector})
                previous_end = end
        except (KeyError, TypeError, ValueError, OverflowError):
            return None
        return blocks

    def refresh(self):
        """Rebuild current ranges, reuse unchanged files and atomically save JSON."""
        self._rows = []
        snapshot = self.discovery.python_sources()
        cached = self._read_cache()
        old_files = cached.get("files", {}) if cached and cached.get("signature") == self._signature else {}
        if not isinstance(old_files, dict):
            old_files = {}
        files, rows = {}, []
        stats = {"status": "success", "indexed_files": 0, "indexed_blocks": 0,
                 "embedded_blocks": 0, "reused_blocks": 0,
                 "truncated": snapshot.truncated, "skipped_files": snapshot.skipped_files,
                 "skipped_blocks": 0}
        for path, source in snapshot.sources.items():
            if len(rows) >= MAX_CHUNKS:
                stats["truncated"] = True
                break
            try:
                # Parsing can warn with raw source excerpts, before redaction.
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    tree = ast.parse(source)
            except (SyntaxError, ValueError, RecursionError):
                stats["skipped_files"] += 1
                stats["truncated"] = True
                continue
            source_hash = _hash(source)
            # AST counts physical newlines, not Unicode separators inside strings.
            # Retain the historical terminal-empty-line hash representation.
            lines = [filtered_line(line) for line in source_lines(source)]
            if not source or source.endswith(("\n", "\r")):
                lines.append("")
            record = old_files.get(path)
            blocks = self._cached_blocks(record, source_hash, lines)
            skipped = record["skipped_blocks"] if blocks is not None else 0
            limited = False
            if blocks is not None:
                if len(rows) + len(blocks) > MAX_CHUNKS:
                    stats["truncated"] = True
                    break
                stats["reused_blocks"] += len(blocks)
            else:
                blocks, texts = [], []
                for block in _chunks(tree, lines, self.embedder):
                    if block is None:
                        skipped += 1
                        continue
                    if len(rows) + len(blocks) >= MAX_CHUNKS:
                        stats["truncated"] = True
                        limited = True
                        break
                    texts.append(block.pop("text"))
                    blocks.append(block)
                if texts:
                    vectors = self.embedder.encode(texts)
                    try:
                        if len(vectors) != len(blocks):
                            raise ValueError("invalid_vector_count")
                        for block, vector in zip(blocks, vectors):
                            block["vector"] = _unit(vector, self.embedder.signature["dimension"])
                    except (ValueError, TypeError, OverflowError):
                        raise SemanticError("embedding_failed") from None
                stats["embedded_blocks"] += len(blocks)
            _name_blocks(tree, blocks)
            files[path] = {"sha256": source_hash, "filtered_sha256": _hash("\n".join(lines)),
                           "blocks": blocks, "skipped_blocks": skipped, "limited": limited}
            rows.extend({"path": path, **block} for block in blocks)
            stats["skipped_blocks"] += skipped
            stats["truncated"] |= skipped > 0
        document = {"signature": self._signature, "files": files}
        if document != cached:
            self._write_cache(document)
        self._rows = rows
        stats.update(indexed_files=len(files), indexed_blocks=len(rows))
        return stats

    def search(self, query, *, limit=3):
        """Refresh first; return only current relative ranges, hashes and scores."""
        if (not isinstance(query, str) or not query.strip() or len(query) > MAX_QUERY_CHARS
                or any(not c.isprintable() for c in query)
                or type(limit) is not int or not 1 <= limit <= 10):
            return {"status": "error", "code": "invalid_arguments", "matches": []}
        try:
            query = filtered_line(query)
            if self.embedder.token_count(query) > self.embedder.signature["max_tokens"]:
                raise SemanticError("query_too_long")
            stats = self.refresh()
            matches = []
            if self._rows:
                vector = _unit(self.embedder.encode([query])[0], self.embedder.signature["dimension"])
                for row in self._rows:
                    score = max(-1.0, min(1.0, math.fsum(a * b for a, b in zip(vector, row["vector"]))))
                    matches.append({key: row[key] for key in ("path", "name", "start_line", "end_line", "hash")})
                    matches[-1]["score"] = score
                matches.sort(key=lambda row: (-row["score"], row["path"], row["start_line"], row["end_line"]))
            return {"status": "success", "matches": matches[:limit], "refresh": stats}
        except SemanticError as error:
            return {"status": "error", "code": str(error), "matches": []}
        except (OSError, ValueError, TypeError, IndexError, RecursionError):
            return {"status": "error", "code": "semantic_failed", "matches": []}
