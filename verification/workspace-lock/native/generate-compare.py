#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Development generator for the pure Cao CLC1 lock comparison."""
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


# Frame: CLC1, nonzero-size blocks of interleaved nonzero byte pairs,
# zero block-size marker, A5. EOF is zero on supported runtimes.
def read(pos):
    setb(pos, 0)
    op(pos, ',')
def reject_if(pos):
    once(pos, lambda: setb(1, 0))
def exact(n):
    read(4)
    add(4, -n)
    reject_if(4)
def nonzero(pos):
    copy(pos, 5)
    setb(6, 1)
    once(5, lambda: setb(6, 0))
    reject_if(6)
def pair():
    add(2, -1)
    read(4)
    read(7)
    nonzero(4)
    nonzero(7)
    def subtract():
        add(7, -1)
        add(4, -1)
    loop(7, subtract)
    reject_if(4)
def block():
    loop(2, pair)
    read(2)
setb(1, 1)
for byte in b'CLC1':
    exact(byte)
read(2)
loop(2, block)
exact(0xa5)
def receipt():
    setb(4, 0xa8)
    op(4, '.')
once(1, receipt)
tokens = ''.join(code)
Path(sys.argv[1]).write_text(
    '\n'.join(''.join(OPS[ch] for ch in tokens[i:i+56])
              for i in range(0, len(tokens), 56)) + '\n', encoding='utf-8')
