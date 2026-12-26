#!/usr/bin/env python3
"""decoder.tsv_format: validate decoder/cases.tsv against the SPEC.md format.

Independent of the C++ decoder: checks only file format and coverage rules.
"""
import re
import sys

HEADER = "word\tstatus\tdst\tlhs\trhs"


def main(path: str) -> int:
    errors = []
    raw = open(path, "rb").read()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        print(f"FAIL: not UTF-8: {exc}")
        return 1
    if raw.startswith(b"\xef\xbb\xbf"):
        errors.append("BOM present")
    if b"\r" in raw:
        errors.append("CR found; LF line endings required")
    if not text.endswith("\n"):
        errors.append("missing final LF")
    lines = text.split("\n")[:-1]
    if not lines or lines[0] != HEADER:
        errors.append("bad header")
    seen = set()
    ok_rows, counts = [], {"ok": 0, "unsupported": 0, "bad_word": 0}
    for n, line in enumerate(lines[1:], start=2):
        f = line.split("\t")
        if len(f) != 5:
            errors.append(f"line {n}: {len(f)} fields")
            continue
        word, status, *regs = f
        if word in seen:
            errors.append(f"line {n}: duplicate word {word}")
        seen.add(word)
        if status not in counts:
            errors.append(f"line {n}: bad status {status!r}")
            continue
        counts[status] += 1
        if status == "bad_word":
            if not re.fullmatch(r"[0-9a-f]{16}", word) or int(word, 16) < (1 << 48):
                errors.append(f"line {n}: bad_word needs 16 hex digits with a bit >= 48 set")
        elif not re.fullmatch(r"[0-9a-f]{12}", word):
            errors.append(f"line {n}: word must be 12 lowercase hex digits")
        if status == "ok":
            if not all(re.fullmatch(r"0|[1-9][0-9]?", r) and int(r) < 16 for r in regs):
                errors.append(f"line {n}: ok row needs decimal register indices 0-15")
                continue
            ok_rows.append(tuple(int(r) for r in regs))
        elif regs != ["---"] * 3:
            errors.append(f"line {n}: error row needs --- in dst, lhs, rhs")
    distinct = [r for r in ok_rows if len(set(r)) == 3]
    if not any(a[i] != b[i] for a in distinct for b in distinct for i in range(3)) or not any(
        all(a[i] != b[i] for i in range(3)) for a in distinct for b in distinct
    ):
        errors.append("need two distinct-register positive rows differing in every field")
    if counts["unsupported"] < 3 or counts["bad_word"] < 1:
        errors.append(f"insufficient negative rows: {counts}")
    for e in errors:
        print("FAIL:", e)
    print(f"decoder.tsv_format: {counts}, distinct-register ok rows: {len(distinct)}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
