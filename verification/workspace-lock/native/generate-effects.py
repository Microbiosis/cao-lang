#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Development generator for the pure Cao CEP1 effect policy checker."""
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


# Valid flag, row count/index, result row/code, and decoded bit cells.
def read(pos):
    setb(pos,0)
    op(pos,',')
def match(pos,value,action):
    copy(pos,7)
    add(7,-value)
    setb(9,1)
    once(7,lambda:setb(9,0))
    once(9,action)
def decode(base,missing=False):
    setb(8,0)
    for bit in range(3):
        setb(base+bit,0)
    if missing:
        setb(26,0)
    for val in range(8):
        def found():
            setb(8,1)
            for bit in range(3):
                if val&(1<<bit):
                    setb(base+bit,1)
        match(4,val+1,found)
    if missing:
        def absent():
            setb(8,1)
            setb(26,1)
        match(4,9,absent)
    add(8,-1)
    once(8,lambda:setb(1,0))
def byte(n):
    read(4)
    add(4,-n)
    once(4,lambda:setb(1,0))
def row():
    add(2,-1)
    add(3,1)
    read(4)
    decode(23,True)
    setb(27,0)
    for bit in (2,1,0):
        def required():
            setb(6,1)
            copy(20+bit,5)
            once(5,lambda:setb(6,0))
            once(6,lambda:setb(27,bit+1))
        once(23+bit,required)
    once(26,lambda:setb(27,4))
    setb(6,1)
    copy(17,5)
    once(5,lambda:setb(6,0))
    def maybe_first():
        copy(27,5)
        def save():
            copy(27,17)
            copy(3,16)
        once(5,save)
    once(6,maybe_first)
setb(1,1)
for c in b'CEP1':
    byte(c)
read(4)
decode(20)
read(4)
setb(2,0)
# Find count+1 among the 129 valid encodings.
setb(12,129)
setb(13,0)
setb(14,0)
def find_count():
    add(12,-1)
    add(4,-1)
    setb(15,1)
    copy(4,5)
    once(5,lambda:setb(15,0))
    def hit():
        setb(14,1)
        copy(13,2)
        setb(12,0)
    once(15,hit)
    add(13,1)
loop(12,find_count)
add(14,-1)
once(14,lambda:setb(1,0))
loop(2,row)
byte(0xa5)
def receipt():
    setb(4,0xa8)
    for pos in (4,16,17):
        op(pos,'.')
once(1,receipt)
tokens=''.join(code)
Path(sys.argv[1]).write_text('\n'.join(''.join(OPS[x] for x in tokens[i:i+56])
    for i in range(0,len(tokens),56))+'\n',encoding='utf-8')
