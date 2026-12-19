#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Development generator for the pure Cao CDS1 dependency manifest parser."""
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







# Input: CDS1 + original cao.deps bytes (no 00 or FF) + FF A5.
# Output: type byte and two/three NUL-terminated fields for each row, then A7.
def read(pos=3):
    setb(pos,0)
    op(pos,',')
def literal(value):
    read()
    require_range(3,value,value)
def equal_do(pos, value, action):
    copy(pos,16)
    add(16,-value)
    setb(17,1)
    once(16,lambda:setb(17,0))
    once(17,action)
def emit(value):
    setb(18,value)
    op(18,'.')
def field(terminal):
    setb(20,1)
    setb(22,0)  # nonempty
    def consume():
        read()
        setb(21,1)
        def stop():
            setb(20,0)
            setb(21,0)
        equal_do(3,terminal,stop)
        for rejected in (0,9,10,255):
            if rejected == terminal:
                continue
            def reject():
                setb(1,0)
                stop()
            equal_do(3,rejected,reject)
        def data():
            op(3,'.')
            setb(22,1)
        once(21,data)
    loop(20,consume)
    setb(23,1)
    once(22,lambda:setb(23,0))
    once(23,lambda:setb(1,0))
    emit(0)

setb(1,1)
for v in b'CDS1CAO-DEPS\t':
    literal(v)
read()
require_range(3,ord('1'),ord('2'))
setb(24,0)
equal_do(3,ord('2'),lambda:setb(24,1))
literal(10)
def rows():
    setb(25,1)
    def row():
        read()
        setb(26,1)
        def end():
            setb(25,0)
            setb(26,0)
        def require():
            setb(26,0)
            for v in b'equire\t':
                literal(v)
            emit(1)
            field(9)
            field(10)
        def effect():
            setb(26,0)
            require_range(24,1,1)
            for v in b'ffect\t':
                literal(v)
            emit(2)
            field(9)
            field(9)
            field(10)
        # Dispatch values are tested on a snapshot of the first byte.
        copy(3,27)
        equal_do(27,255,end)
        equal_do(27,ord('r'),require)
        equal_do(27,ord('e'),effect)
        once(26,lambda:setb(1,0))
        setb(28,1)
        copy(1,29)
        once(29,lambda:setb(28,0))
        once(28,lambda:setb(25,0))
    loop(25,row)
    literal(0xa5)
    literal(0)
copy(1,30)
once(30,rows)
once(1,lambda:emit(0xa7))
tokens=''.join(code)
Path(sys.argv[1]).write_text('\n'.join(''.join(OPS[x] for x in tokens[i:i+56])
    for i in range(0,len(tokens),56))+'\n',encoding='utf-8')
