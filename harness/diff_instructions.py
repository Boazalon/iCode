"""Shared Unified Diff format rules; delivery remains specific to each mode."""


def unified_diff_instructions(path: str, *, tools: bool = False) -> str:
    """Describe the same patch format for plain responses and native tool arguments."""
    if tools:
        delivery_instruction = (
            "Use native tool calling to request edits through apply_diff. "
            "Put only the unified diff in its diff string argument, not in assistant content. "
            "Use the actual relative path returned by read_file in the file headers; "
            "path below is a placeholder.\n"
            "read_file reports ends_with_newline without changing the source content. "
            "If it is false and a hunk includes the final source line without LF, "
            "put '\\ No newline at end of file' immediately after that line in the diff. "
            "This marker does not replace the LF required at the end of every diff line.\n"
        )
        format_instruction = "Within the diff argument, do not include Markdown, explanations, or code fences.\n"
        example_target = "The diff argument must edit the actual file returned by read_file."
    else:
        delivery_instruction = "Return only a unified diff with surrounding context lines.\n"
        format_instruction = "Do not include Markdown, explanations, or code fences.\n"
        example_target = "Your answer must edit the actual factorial.py source below."
    return (
        delivery_instruction
        + "Use exactly these file headers:\n"
        f"--- a/{path}\n"
        f"+++ b/{path}\n"
        + format_instruction
        + "Edit only this existing file; do not create, delete, rename, or change its mode.\n"
        "Use hunk headers of the form @@ -old_start,old_count +new_start,new_count @@.\n"
        "Count context and removed lines in old_count; count context and added lines in new_count.\n"
        "Prefix every unchanged context line with one space, every removed line with '-', "
        "and every added line with '+'. Preserve Python indentation after that prefix.\n"
        "Include unchanged surrounding lines copied exactly from the source. "
        "Do not use ellipses or omit lines within a hunk.\n"
        "Terminate every diff line, including the final diff line, with LF.\n"
        "If a hunk includes a source or result line without a terminating newline, "
        "put the literal marker '\\ No newline at end of file' immediately after it. "
        "Do not count this marker in either hunk line count.\n"
        "Format example only: do not copy its path or contents into your answer. "
        + example_target
        + "\n"
        + "BEGIN EXAMPLE SOURCE\n"
        "value = 1\nprint(value)\n"
        "END EXAMPLE SOURCE\n"
        "BEGIN EXAMPLE RESULT\n"
        "value = 2\nprint(value)\n"
        "END EXAMPLE RESULT\n"
        "BEGIN EXAMPLE DIFF\n"
        "--- a/example.py\n+++ b/example.py\n"
        "@@ -1,2 +1,2 @@\n"
        "-value = 1\n+value = 2\n print(value)\n"
        "END EXAMPLE DIFF\n"
        "The example has one removed line, one added line, and one context line: "
        "old_count = 1 + 1 = 2; new_count = 1 + 1 = 2.\n\n"
    )
