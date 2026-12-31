#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Development generator for the pure Cao CDL2 lock serializer."""
import sys
from pathlib import Path

OPS = {'+':'草·','-':'草艹','>':'艹草','<':'艹艹','[':'？草',']':'？？',
       ',':'·草','.':'·艹','0':'··'}
code = []
at = 0

def go(pos):
    global at
    code.append(('>' if pos >= at else '<') * abs(pos - at))
    at = pos

def op(pos, tok):
    go(pos)
    code.append(tok)

def add(pos, n):
    n %= 256
    op(pos, '+' * n if n < 129 else '-' * (256 - n))

def setb(pos, n):
    op(pos, '0')
    add(pos, n)

def loop(pos, body):
    op(pos, '[')
    body()
    op(pos, ']')

def once(pos, body):
    def do():
        setb(pos, 0)
        body()
    loop(pos, do)

def copy(src, dst, tmp=10):
    setb(dst, 0)
    setb(tmp, 0)
    def take():
        add(src, -1)
        add(dst, 1)
        add(tmp, 1)
    def give():
        add(tmp, -1)
        add(src, 1)
    loop(src, take)
    loop(tmp, give)

# Keep a sticky failure bit (1 = valid). Temp cells 8–15 belong to predicates.
def require_range(src, lo, hi):
    copy(src, 8)
    add(8, -lo)
    setb(9, hi-lo+1)
    setb(11, 0)
    def step():
        add(9, -1)
        setb(12, 1)
        copy(8, 13)
        once(13, lambda: setb(12, 0))
        def found():
            setb(11, 1)
            setb(9, 0)
        once(12, found)
        add(8, -1)
    loop(9, step)
    setb(12, 1)
    once(11, lambda: setb(12, 0))
    once(12, lambda: setb(1, 0))

def output(text):
    for b in text:
        setb(7, b)
        op(7, '.')

def read(pos):
    setb(pos, 0)
    op(pos, ',')

def literal(n):
    read(5)
    require_range(5, n, n)

def valid_only(callback):
    copy(1, 6)
    once(6, callback)

def stop_invalid(*counters):
    setb(19, 1)
    copy(1, 20)
    once(20, lambda: setb(19, 0))
    def clear():
        for c in counters:
            setb(c, 0)
    once(19, clear)

def column():
    read(4)
    require_range(4, 1, 255)
    stop_invalid(4)
    def char():
        add(4, -1)
        read(5)
        require_range(5, 33, 126)
        valid_only(lambda: op(5, '.'))
        stop_invalid(4)
    loop(4, char)

def hash_col():
    # Byte values 1..16 encode lowercase hex nibbles. Zero / EOF invalid.
    setb(4, 64)
    stop_invalid(4)
    def emit():
        add(4, -1)
        read(5)
        require_range(5, 1, 16)
        copy(1, 16)
        copy(5, 14)
        require_range(5, 11, 16)
        copy(1, 15)
        copy(16, 1)
        add(14, 47)
        once(15, lambda: add(14, 39))
        valid_only(lambda: op(14, '.'))
        stop_invalid(4)
    loop(4, emit)

setb(1, 1)
for byte in b'CDL2':
    literal(byte)
valid_only(lambda: output(b'CAO-DEPS-LOCK\t1\nworkspace\t'))
hash_col()
valid_only(lambda: output(b'\n'))

def package():
    valid_only(lambda: output(b'package\t'))
    for field in (column, column, hash_col):
        field()
        valid_only(lambda: output(b'\t'))
    read(5)
    require_range(5, 1, 2)
    copy(5, 17)
    add(17, -1)
    setb(18, 1)
    def dependency():
        setb(18, 0)
        hash_col()
    once(17, dependency)
    once(18, lambda: valid_only(lambda: output(b'-')))
    valid_only(lambda: output(b'\n'))

def use():
    valid_only(lambda: output(b'use\t'))
    for _ in range(4):
        column()
        valid_only(lambda: output(b'\t'))
    hash_col()
    valid_only(lambda: output(b'\n'))

# CDL2: typed rows, no total package counter. The tape holds only one row's
# local state (tag, package-seen, use-phase) plus field scratch.
# Tag 1 = package, 2 = use, A5 = end. No package may follow a use.
setb(21, 0)  # package seen
setb(22, 0)  # use phase
setb(23, 1)  # read another tag
stop_invalid(23)

def row():
    read(28)
    copy(28, 24)
    copy(24, 25)
    add(25, -1)
    setb(26, 1)
    once(25, lambda: setb(26, 0))
    def package_row():
        copy(22, 27)
        once(27, lambda: setb(1, 0))
        setb(21, 1)
        valid_only(package)
        setb(24, 0)
    once(26, package_row)
    copy(24, 25)
    add(25, -2)
    setb(26, 1)
    once(25, lambda: setb(26, 0))
    def use_row():
        require_range(21, 1, 1)
        setb(22, 1)
        valid_only(use)
        setb(24, 0)
    once(26, use_row)
    # Stop on A5; distinguish processed rows using a dedicated marker.
    # The original tag is saved in 28 before processing.
    copy(28, 25)
    add(25, -0xa5)
    setb(26, 1)
    once(25, lambda: setb(26, 0))
    def end():
        require_range(21, 1, 1)
        setb(23, 0)
        read(5)
        require_range(5, 0, 0)
        setb(24, 0)
    once(26, end)
    require_range(28, 1, 255)
    copy(24, 25)
    once(25, lambda: setb(1, 0))
    stop_invalid(23)

loop(23, row)
valid_only(lambda: output(b'\xa8'))
tokens = ''.join(code)
text = '\n'.join(''.join(OPS[ch] for ch in tokens[i:i+56])
                 for i in range(0, len(tokens), 56)) + '\n'
Path(sys.argv[1]).write_text(text, encoding='utf-8')
