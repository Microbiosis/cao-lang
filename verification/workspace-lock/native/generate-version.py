#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Development generator for the pure Cao CVR3 numeric range predicate."""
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


# CVR3, count 1..64, records of prefix plus 48 nibble pairs,
# A5. A8 match / D0 miss; final A7 only for the entire valid batch.
def read(pos):
    setb(pos,0)
    op(pos,',')
def literal(n):
    read(5)
    require_range(5,n,n)
def set_first(dst,src):
    setb(30,1)
    copy(dst,31)
    once(31,lambda:setb(30,0))
    once(30,lambda:copy(src,dst))
def nibble():
    add(3,-1)
    read(21)
    read(22)
    require_range(21,1,16)
    require_range(22,1,16)
    setb(23,0)
    def minus():
        add(22,-1)
        setb(24,1)
        copy(21,25)
        def present():
            add(21,-1)
            setb(24,0)
        once(25,present)
        once(24,lambda:setb(23,1))
    loop(22,minus)
    once(21,lambda:setb(23,2))
    set_first(18,23)
    set_first(20,23)
def component():
    setb(20,0)
    setb(3,16)
    loop(3,nibble)
    copy(2,26)
    def check_prefix():
        add(2,-1)
        once(20,lambda:setb(19,1))
    once(26,check_prefix)
def response(n):
    setb(28,n)
    op(28,'.')
def numeric():
    for pos in (18,19,20):
        setb(pos,0)
    for _ in range(3):
        component()
    add(18,-1)
    setb(27,1)
    once(18,lambda:setb(27,0))
    once(19,lambda:setb(27,1))
def nonzero(pos):
    copy(pos,24)
    setb(25,1)
    once(24,lambda:setb(25,0))
    once(25,lambda:setb(1,0))
def exact_pair():
    add(3,-1)
    read(21)
    read(22)
    nonzero(21)
    nonzero(22)
    def subtract():
        add(22,-1)
        add(21,-1)
    loop(22,subtract)
    once(21, lambda:setb(27,1))
def exact():
    setb(34,0)
    setb(27,0)
    setb(3,65)
    loop(3,exact_pair)
def row():
    add(32,-1)
    read(2)
    require_range(2,1,4)
    setb(34,1)
    copy(2,33)
    add(33,-4)
    setb(35,1)
    once(33,lambda:setb(35,0))
    once(35,exact)
    once(34,numeric)
    copy(1,29)
    def reply():
        setb(28,0xa8)
        once(27,lambda:setb(28,0xd0))
        op(28,'.')
    once(29,reply)
setb(1,1)
for b in b'CVR3':
    literal(b)
read(32)
require_range(32,1,64)
copy(1,29)
once(29,lambda:loop(32,row))
literal(0xa5)
once(1,lambda:response(0xa7))
tokens=''.join(code)
Path(sys.argv[1]).write_text('\n'.join(''.join(OPS[x] for x in tokens[i:i+56])
    for i in range(0,len(tokens),56))+'\n',encoding='utf-8')
