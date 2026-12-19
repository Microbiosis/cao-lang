#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Development generator for the pure Cao CCB1 source composition helper."""
import sys
from pathlib import Path

OPS = {'+':'草·','-':'草艹','>':'艹草','<':'艹艹','R':'漕·','L':'曺·','[':'？草',']':'？？',
       ',':'·草','.':'·艹','0':'··'}
code = []
at = 0

def go(pos):
    global at
    d = pos - at
    code.append(('R' if d >= 0 else 'L') * (abs(d) // 16))
    code.append(('>' if d >= 0 else '<') * (abs(d) % 16))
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






# Each 1..255 length is followed by that many literal bytes. A zero length
# ends the stream. EOF cannot complete a truncated frame: A5 is mandatory.
def read(p):
    setb(p,0)
    op(p,',')
setb(1,1)
for b in b'CCB1':
    read(5)
    require_range(5,b,b)
def unpack():
    read(2)
    def chunk():
        def byte():
            add(2,-1)
            read(3)
            op(3,'.')
        loop(2,byte)
        read(2)
    loop(2,chunk)
    read(5)
    require_range(5,0xa5,0xa5)
    read(5)
    require_range(5,0,0)
once_pos = 21
copy(1,once_pos)
once(once_pos,unpack)
def reply():
    setb(5,0xa7)
    op(5,'.')
once(1,reply)
tokens=''.join(code)
Path(sys.argv[1]).write_text('\n'.join(''.join(OPS[x] for x in tokens[i:i+56])
    for i in range(0,len(tokens),56))+'\n',encoding='utf-8')
