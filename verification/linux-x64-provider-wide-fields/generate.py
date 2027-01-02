#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Developer-only source generator: byte-tape parsers, not executable emitters.

The actual SDK compiles and runs these Cao programs directly. The generator
keeps byte addresses and predicates readable and emits ordinary Cao16 tape
operations. No foreign runtime code is embedded.
"""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
OP={'+':'草·','-':'草艹','>':'艹草','<':'艹艹',',':'·曹','.':'·艹','[':'？草',']':'？？','Z':'··'}
class Program:
    def __init__(self):self.cells=0;self.p=0;self.ops=[]
    def cell(self):x=self.cells;self.cells+=1;return x
    def at(self,x):
        d=x-self.p;self.ops.extend(('>' if d>=0 else '<')*abs(d));self.p=x
    def add(self,x,n):self.at(x);n=(n+128)%256-128;self.ops.extend(('+' if n>=0 else '-')*abs(n))
    def zero(self,x):self.at(x);self.ops.append('Z')
    def set(self,x,v):self.zero(x);self.add(x,v)
    def read(self,x):self.at(x);self.ops.append(',')
    def write(self,x):self.at(x);self.ops.append('.')
    def loop(self,x,body):
        self.at(x);self.ops.append('[');body();self.at(x);self.ops.append(']')
    def once(self,x,body):
        def b():self.zero(x);body()
        self.loop(x,b)
    def copy(self,x,y,t):
        assert len({x,y,t})==3
        self.zero(y);self.zero(t)
        def a():self.add(x,-1);self.add(y,1);self.add(t,1)
        def b():self.add(t,-1);self.add(x,1)
        self.loop(x,a);self.loop(t,b)
    def eq(self,x,k,d,tmp,backup):
        self.copy(x,tmp,backup);self.add(tmp,-k);self.set(d,1)
        self.once(tmp,lambda:self.zero(d))
    def file(self,name):
        text=''.join(OP[o] for o in self.ops)
        dest=ROOT/'source/tools'/('native-provider-elf-'+name+'.cao')
        dest.write_text('\n'.join(text[i:i+240] for i in range(0,len(text),240))+'\n')

def helpers(p):
    v=p.cell();eq=p.cell();tmp=p.cell();backup=p.cell();notflag=p.cell();result=p.cell()
    def iseq(x,k,d=eq):p.eq(x,k,d,tmp,backup)
    def require(x,k):
        iseq(x,k);p.set(notflag,1);p.once(eq,lambda:p.zero(notflag));p.once(notflag,lambda:p.zero(v))
    def nonzero(x):
        iseq(x,0);p.once(eq,lambda:p.zero(v))
    def require_any(pairs):
        # OR of individual equality predicates.
        p.zero(result)
        for x,k in pairs:
            iseq(x,k);p.once(eq,lambda:p.set(result,1))
        p.set(notflag,1);p.once(result,lambda:p.zero(notflag));p.once(notflag,lambda:p.zero(v))
    def branch_eq(x,k,yes,no):
        yesflag=p.cell();iseq(x,k,yesflag);flag=p.cell();p.set(flag,1)
        def y():p.zero(flag);yes()
        p.once(yesflag,y);p.once(flag,no)
    return v,iseq,require,nonzero,require_any,branch_eq

def header():
    p=Program();b=[p.cell() for _ in range(65)]
    v,iseq,require,nonzero,anyof,branch=helpers(p)
    p.set(v,1)
    for x in b:p.read(x)
    fixed={0:127,1:69,2:76,3:70,4:2,5:1,6:1,7:0,8:0,16:1,17:0,18:62,19:0,20:1,
           **{i:0 for i in range(21,40)},**{i:0 for i in range(44,52)},
           52:64,53:0,54:0,55:0,56:0,57:0,58:64,59:0,64:165}
    for i,k in fixed.items():require(b[i],k)
    def output():
        for i in [40,41,42,43,60,61,62,63]:p.write(b[i])
        p.set(v,168);p.write(v);p.zero(v)
    p.once(v,output);p.file('header')

def records(symbols):
    p=Program();b=[p.cell() for _ in range(24)];tag=p.cell();active=p.cell();first=p.cell();enough=p.cell()
    v,iseq,require,nonzero,anyof,branch=helpers(p)
    p.set(active,1);p.set(first,1)
    def symbol_row():
        def initial():
            for x in b:require(x,0)
            p.zero(first)
        def later():
            anyof([(b[5],i) for i in range(4)])
            def regular():nonzero(b[6])
            def absolute():require(b[7],255);require(b[6],241)
            branch(b[7],0,regular,lambda:branch(b[7],255,absolute,lambda:None))
            p.set(enough,1)
        branch(first,1,initial,later)
    def rela_row():
        for i in [4,5,6,7,9,10,11]:require(b[i],0)
        anyof([(b[8],2),(b[8],4)])
        # Nonzero full U32 ELF64 r_info symbol index.
        branch(b[12],0,lambda:branch(b[13],0,lambda:branch(b[14],0,lambda:nonzero(b[15]),lambda:None),lambda:None),lambda:None)
        # Full sign extension of the low signed i32 addend. Detect high bit
        # via 128-step wrap, without changing the original field.
        count=p.cell();aux=p.cell();backup2=p.cell();wrap=p.cell();sign=p.cell()
        p.copy(b[19],count,backup2);p.set(aux,128);p.zero(sign)
        def step():
            p.add(count,-1);p.add(aux,-1);iseq(aux,0,wrap);p.once(wrap,lambda:p.set(sign,1))
        p.loop(count,step)
        branch(sign,0,lambda:[require(b[i],0) for i in range(20,24)],lambda:[require(b[i],255) for i in range(20,24)])
        def plt():
            for i,k in zip(range(16,20),[252,255,255,255]):require(b[i],k)
        branch(b[8],4,plt,lambda:None)
    def record():
        for x in b:p.read(x)
        p.set(v,1)
        if symbols:symbol_row();order=[6,7,4,5,0,1,2,3]+list(range(8,24))
        else:rela_row();order=[0,1,2,3,8,12,13,14,15,16,17,18,19]
        def valid():
            for i in order:p.write(b[i])
            p.set(active,1)
        p.once(v,valid)
    def end():
        def seal():p.set(tag,168);p.write(tag)
        if symbols:branch(enough,1,seal,lambda:None)
        else:seal()
    def step():
        p.zero(active);p.read(tag)
        branch(tag,165,record,lambda:branch(tag,166,end,lambda:None))
    p.loop(active,step);p.file('symbols' if symbols else 'rela')
if __name__=='__main__':
    header();records(True);records(False)
