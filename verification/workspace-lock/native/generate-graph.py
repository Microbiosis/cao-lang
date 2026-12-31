#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Development generator for the pure Cao CDG3 sparse dependency graph certificate verifier."""
import sys
from pathlib import Path

OPS = {'+':'草·','-':'草艹','>':'艹草','<':'艹艹','R':'漕·','L':'曺·','[':'？草',']':'？？',
       ',':'·曹','.':'·艹','0':'··'}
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


# CDG3: header n, peeled (big-endian u32); tagged rows in proposed peel
# order. Each row lists every outgoing edge as target rank (big-endian u32).
# Verify the exact maximal peel fixed point independently: every peeled row
# points only to earlier rows; every residual row points to a residual row.
# Invalid or incomplete input emits no receipt. Only a successful complete
# proof emits result 1 (DAG) / 2 (cycle), A7. No graph size tape buffer.
VALID=1
TAG=2
ROWS=3
EDGES=4
PEELED=5
RESIDUAL_EDGE=6
F=7
RESULT=8
N=32
P=36
I=40
T=44
LESS=48
GREATER=49
EQUAL=50
A=51
B=52
CONT=53
TMP=54
ZERO=55
S=56
CARRY=57
NEXT=58

def iszero(src,dst):
    copy(src,S,TMP)
    setb(dst,1)
    once(S,lambda:setb(dst,0))

def nonzero(src,dst):
    copy(src,S,TMP)
    setb(dst,0)
    once(S,lambda:setb(dst,1))

def equals(src,value,dst):
    copy(src,S,TMP)
    add(S,-value)
    setb(dst,1)
    once(S,lambda:setb(dst,0))

def check(src,value):
    equals(src,value,F)
    iszero(F,ZERO)
    once(ZERO,lambda:setb(VALID,0))

def cmp(lhs,rhs):
    setb(LESS,0);setb(GREATER,0);setb(EQUAL,1)
    for k in range(4):
        copy(EQUAL,CONT,TMP)
        def part(k=k):
            copy(lhs+k,A,TMP)
            copy(rhs+k,B,TMP)
            # Subtract in parallel until either operand is zero.
            def step():
                add(A,-1)
                add(B,-1)
                nonzero(A,CONT)
                iszero(B,ZERO)
                once(ZERO,lambda:setb(CONT,0))
            nonzero(A,CONT)
            iszero(B,ZERO)
            once(ZERO,lambda:setb(CONT,0))
            loop(CONT,step)
            nonzero(B,LESS)
            nonzero(A,GREATER)
            nonzero(A,ZERO)
            once(ZERO,lambda:setb(EQUAL,0))
            nonzero(B,ZERO)
            once(ZERO,lambda:setb(EQUAL,0))
        once(CONT,part)

def inc():
    setb(CARRY,1)
    for k in reversed(range(4)):
        copy(CARRY,NEXT,TMP)
        def step(k=k):
            add(I+k,1)
            iszero(I+k,CARRY)
        once(NEXT,step)
    once(CARRY,lambda:setb(VALID,0))

def read4(base):
    for k in range(4):op(base+k,',')

setb(VALID,1)
for b in b'CDG3':
    op(TAG,',');check(TAG,b)
read4(N);read4(P)
cmp(N,I)
iszero(GREATER,F)
once(F,lambda:setb(VALID,0))
cmp(P,N)
once(GREATER,lambda:setb(VALID,0))
op(TAG,',')
equals(TAG,1,ROWS)

def row():
    cmp(I,N)
    iszero(LESS,F);once(F,lambda:setb(VALID,0))
    cmp(I,P)
    copy(LESS,PEELED,TMP)
    setb(RESIDUAL_EDGE,0)
    op(TAG,',')
    equals(TAG,2,EDGES)
    def edge():
        read4(T)
        cmp(T,N)
        iszero(LESS,F);once(F,lambda:setb(VALID,0))
        copy(PEELED,F,TMP)
        def removed():
            cmp(T,I)
            iszero(LESS,ZERO);once(ZERO,lambda:setb(VALID,0))
        once(F,removed)
        iszero(PEELED,F)
        def residual():
            cmp(T,P)
            iszero(LESS,ZERO)
            once(ZERO,lambda:setb(RESIDUAL_EDGE,1))
        once(F,residual)
        op(TAG,',')
        equals(TAG,2,EDGES)
    loop(EDGES,edge)
    check(TAG,3)
    iszero(PEELED,F)
    def require_residual():
        iszero(RESIDUAL_EDGE,ZERO)
        once(ZERO,lambda:setb(VALID,0))
    once(F,require_residual)
    inc()
    op(TAG,',')
    equals(TAG,1,ROWS)
loop(ROWS,row)
check(TAG,0xa5)
cmp(I,N)
iszero(EQUAL,F);once(F,lambda:setb(VALID,0))
# Zero-on-EOF core input cannot distinguish EOF from one trailing NUL.
# Reject a trailing nonzero byte; manager supplies exact complete frame.
op(TAG,',');check(TAG,0)
def finish():
    cmp(P,N)
    setb(RESULT,1)
    once(LESS,lambda:setb(RESULT,2))
    op(RESULT,'.')
    setb(TAG,0xa7);op(TAG,'.')
once(VALID,finish)
tokens=''.join(code)
Path(sys.argv[1]).write_text('\n'.join(''.join(OPS[x] for x in tokens[i:i+56])
    for i in range(0,len(tokens),56))+'\n',encoding='utf-8')
