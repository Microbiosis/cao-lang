#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Independent fixture generator, emitting genuine Cao loops (not native wrappers).
from pathlib import Path
import sys
def delta(old,new):
    d=(new-old+128)%256-128
    q,r=divmod(abs(d),16)
    t,u=divmod(r,10)
    p16,p10,p1=('曹草','曹·','草·') if d>=0 else ('操草','操·','草艹')
    return p16*q+p10*t+p1*u
def loop(digit,inner):
    assert 0<digit<256
    return delta(0,digit)+'？草艹草'+inner+'艹艹草艹？？'
def zeros(n):
    # all counters and current byte return to zero
    out=[];inner='·艹'
    while n:
        n,digit=divmod(n,64)
        if digit:out.append(loop(digit,inner))
        inner=loop(64,inner)
    return '\n'.join(out)
def emit(b):
    out=[];i=0;current=0
    while i<len(b):
        if b[i]==0:
            j=i+1
            while j<len(b) and b[j]==0:j+=1
            if j-i>=128:
                out.append('··'+zeros(j-i));current=0;i=j;continue
        out.append(delta(current,b[i])+'·艹');current=b[i];i+=1
    return '\n'.join(out)+'\n'
if __name__=='__main__':
    src,dst=map(Path,sys.argv[1:]);dst.write_text(emit(src.read_bytes()))
