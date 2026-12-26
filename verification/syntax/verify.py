#!/usr/bin/env python3
"""Validate the published grammar against the actual native decoder/compiler."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
import csv
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
ENV = {"PATH": "/nonexistent"}
DECODER = ROOT / "native-toolchain/linux-x64/native-source-decode"
COMPILER = ROOT / "bootstrap/linux-x64/cao"
GLYPHS = "草·？艹曹操屮槽䒑糙嘈襙曺漕艚螬"


def run(argv, data=None):
    return subprocess.run(argv, input=data, capture_output=True, env=ENV, timeout=30)


def grammar_pairs():
    # Ignore EBNF comments. Each two-code-point terminal is one instruction.
    grammar = (ROOT / "docs/cao16.ebnf").read_text()
    grammar = re.sub(r"\(\*.*?\*\)", "", grammar, flags=re.S)
    pairs = re.findall(r'"([^"]+)"', grammar)
    assert all(len(p) == 2 and set(p) <= set(GLYPHS) for p in pairs)
    assert len(pairs) == len(set(pairs)) == 37
    return set(pairs)


with (ROOT / "examples/vm/opcodes.tsv").open() as f:
    LOWER = {r["pair"]: r["lowering"] for r in csv.DictReader(f, delimiter="\t")}
assert len(LOWER) == 36
assert grammar_pairs() == LOWER.keys() | {"曹操"}
LOWER["曹操"] = "C"
# Check the normative prose contains exactly these core instruction rows.
doc = (ROOT / "docs/CAO16.md").read_text()
rows = re.findall(r"^\| ([%s]{2}) \|" % GLYPHS, doc, flags=re.M)
assert set(rows) == LOWER.keys() - {"曹操"} and len(rows) == 36


def decode_case(pair):
    r = run([DECODER], pair.encode() + b"\xff")
    if pair in LOWER:
        assert r.returncode == 0 and r.stdout == LOWER[pair].encode() + b"\xa8", (pair, r.stdout)
    else:
        assert not r.stdout.endswith(b"\xa8"), (pair, r.stdout)


def interpret(code, data):
    """Reference semantics of the ten primitive instructions."""
    inst = "".join(LOWER[p] for p in code)
    ptr, index, pc = 0, 0, 0
    tape, out, stack, pairs = defaultdict(int), bytearray(), [], {}
    for i, op in enumerate(inst):
        if op == "[":
            stack.append(i)
        elif op == "]":
            j = stack.pop()
            pairs[i], pairs[j] = j, i
    assert not stack
    while pc < len(inst):
        op = inst[pc]
        if op == "+":
            tape[ptr] = (tape[ptr] + 1) % 256
        elif op == "-":
            tape[ptr] = (tape[ptr] - 1) % 256
        elif op == ">":
            ptr += 1
        elif op == "<":
            ptr -= 1
        elif op == "Z":
            tape[ptr] = 0
        elif op == "," and index < len(data):
            tape[ptr] = data[index]
            index += 1
        elif op == ".":
            out.append(tape[ptr])
        elif op == "N":
            out.extend(f"{tape[ptr]}\n".encode())
        elif (op == "[" and tape[ptr] == 0) or (op == "]" and tape[ptr] != 0):
            pc = pairs[pc]
        pc += 1
    return out


def compile_case(tmp, code, valid=True, data=b"", expected=None):
    src, exe = tmp / "case.cao", tmp / "case"
    src.write_bytes(code)
    exe.unlink(missing_ok=True)
    r = run([COMPILER, "linux-x64", src, exe])
    if not valid:
        assert r.returncode != 0 and not exe.exists(), (code[:80], r.returncode)
        return
    assert r.returncode == 0 and exe.exists(), (code[:80], r.stderr)
    r = run([exe], data)
    assert r.returncode == 0 and r.stdout == expected, (code[:80], r.stdout, expected)


def main():
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(decode_case, ("".join(p) for p in product(GLYPHS, repeat=2))))
    malformed = (b"\xef\xbb\xbf", b"\x00", b"\x80", b"\xe8", "草".encode(),
                 "草 ·".encode(), "草\n·".encode(), "草·\u3000".encode(),
                 "草?".encode(), "草·#".encode(), b"\r\n\xc0\xaf")
    for raw in malformed:
        r = run([DECODER], raw+b"\xff")
        assert not r.stdout.endswith(b"\xa8"), (raw, r.stdout)
    for raw in (b"", b" \t\r\n", " \t草·\r\n？艹 ".encode()):
        r = run([DECODER], raw+b"\xff")
        assert r.stdout == (b"+N" if "草".encode() in raw else b"") + b"\xa8"

    # Exercise all 34 non-control core instructions on nontrivial tape values.
    # Use distinct starting regions and varied values, including scratch cells.
    # The reference interpreter computes output independently of the compiler.
    code = []
    moves = {"艹草": 1, "艹艹": -1, "曹曹": 8, "操操": -8,
             "·操": 1, "？操": 1, "曺·": -16, "漕·": 16}
    for op in LOWER:
        if op in ("？草", "？？", "曹操"):
            continue
        code += ["曺·", "··", "曹·", "漕·", "操操", "··", "操？",
                 "曹曹", "艹艹", "··", "曹草", "艹草", "··", "曹？",
                 "艹草", "··", "曹·", "艹草", "··", "曹草", "艹艹", "艹艹",
                 "曹曹", "··", "曹·", "操操", "漕·", "··", "曹草", "曺·", op]
        # Dump the pointer-relative cells and return to the episode's origin.
        code += ["艹艹", "·艹", "艹草", "·艹", "艹草", "·艹",
                 "艹草", "·艹", "艹艹", "艹艹"]
        d = moves.get(op, 0)
        code += (["艹艹"] * d if d >= 0 else ["艹草"] * -d)
        code += ["漕·"] * 4
    code += ["··", "草·", "草·", "草·", "？草", "艹草", "草·", "艹艹",
             "草艹", "？？", "艹草", "？艹", "·草", "·艹", "·曹", "·艹"]
    data = bytes([0x00, 0x80, 0xff])
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        compile_case(tmp, " \t\r\n".join(code).encode(), data=data,
                     expected=interpret(code, data))
        compile_case(tmp, "曹？ ·草 ·艹 ·曹 ·艹".encode(), expected=b"\xff\x00")
        compile_case(tmp, b"", expected=b"")
        compile_case(tmp, ("？草"*16383 + "？？"*16383).encode(), expected=b"")
        for raw in (*malformed, "曹操".encode(), "？草".encode(), "？？".encode(),
                    ("？草"*16384 + "？？"*16384).encode()):
            compile_case(tmp, raw, valid=False)

    print("PASS: 256 glyph pairs (37 accepted, 219 rejected), 11 malformed lexical cases, "
          "3 whitespace cases, 34 straight-line core operations plus loops, EOF and "
          "empty-source behavior; 16383/16384 empty-loop nesting boundary and standalone ABI rejection.")


if __name__ == "__main__":
    main()
