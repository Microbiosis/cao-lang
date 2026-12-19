#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Development generator for the pure Cao CDG2 complete dependency cycle check."""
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





# CDG2: fixed 48 x 48 row-major adjacency (1=no edge, 2=edge), then A5.
N = 48
stride = 5*(N+1) + 6
def base(i): return 32 + stride*i
def cell(i,j): return base(i)+6+5*j

def scan(i, body):
    global at
    e = cell(i,0)
    op(e,'[')
    body(e)
    op(e+5,']')
    at = cell(i,N)  # the next marker after 48 entries is zero

setb(1,1)
for b in b'CDG2':
    op(5,',')
    require_range(5,b,b)
for i in range(N):
    b = base(i)
    setb(b,1)
    for j in range(N):
        setb(cell(i,j),1)
    def entry(e):
        op(e+1,',')
        add(e+1,-1)
        copy(e+1,e+2,e+3)
        def nonzero():
            add(e+2,-1)
            once(e+2,lambda:setb(e+4,1))
        loop(e+2,nonzero)
        once(e+4,lambda:setb(e+9,1))
    scan(i,entry)
    once(cell(i,N)+4,lambda:setb(1,0))
op(5,',')
require_range(5,0xa5,0xa5)
def solve():
    setb(6,1)
    def sweep():
        setb(6,0)
        for i in range(N):
            b = base(i)
            copy(b,b+1,b+2)
            def check():
                def entry(e):
                    copy(e+1,e+2,e+3)
                    once(e+2,lambda:setb(e+4,1))
                    once(e+4,lambda:setb(e+9,1))
                scan(i,entry)
                setb(b+4,1)
                once(cell(i,N)+4,lambda:setb(b+4,0))
                def remove():
                    setb(b,0)
                    for src in range(N):
                        setb(cell(src,i)+1,0)
                    setb(6,1)
                once(b+4,remove)
            once(b+1,check)
    loop(6,sweep)
    for i in range(N):
        b = base(i)
        add(b,1)
        op(b,'.')
    setb(5,0xa7)
    op(5,'.')
once(1,solve)
tokens=''.join(code)
Path(sys.argv[1]).write_text('\n'.join(''.join(OPS[x] for x in tokens[i:i+56])
    for i in range(0,len(tokens),56))+'\n',encoding='utf-8')
