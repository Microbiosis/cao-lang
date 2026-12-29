#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Test-only fixture encoder using existing tape loops for long zero runs."""
def source(data):
    out=[];cur=0;i=0
    while i<len(data):
        if data[i]==0:
            j=i+1
            while j<len(data) and data[j]==0:j+=1
            n=j-i
            if n>=40:
                out.append('··');cur=0
                while n>=40:
                    k=min(255,n);n-=k
                    out.append('艹草··'+'曹？' if k==255 else '艹草··'+'曹草'*(k//16)+'草·'*(k%16))
                    out.append('？草艹艹·艹艹草草艹？？艹艹')
                out.append('·艹'*n);i=j;continue
        b=data[i];delta=(b-cur+128)%256-128;q,r=divmod(abs(delta),16);t,u=divmod(r,10)
        ops=('曹草','曹·','草·') if delta>=0 else ('操草','操·','草艹');out.append(ops[0]*q+ops[1]*t+ops[2]*u+'·艹');cur=b;i+=1
    return ('\n'.join(out)+'\n').encode()
