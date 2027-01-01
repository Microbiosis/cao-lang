# SPDX-License-Identifier: MIT
"""Independent exact integer oracle: pivoted fraction-free Bareiss."""
import random,struct

def determinant(a,n):
    a=[list(a[i*n:(i+1)*n]) for i in range(n)]
    d=1;sign=1
    for k in range(n-1):
        pivot=next((i for i in range(k,n) if a[i][k]),None)
        if pivot is None:return 0
        if pivot!=k:a[k],a[pivot]=a[pivot],a[k];sign=-sign
        p=a[k][k]
        for i in range(k+1,n):
            for j in range(k+1,n):
                q,r=divmod(a[i][j]*p-a[i][k]*a[k][j],d)
                assert r==0
                a[i][j]=q
            a[i][k]=0
        d=p
    return sign*a[-1][-1]

def matrix(tag,n,x):
    return bytes([tag,n,n])+(bytes(x) if tag==0x15 else struct.pack('<'+'H'*len(x),*(v&65535 for v in x)))

def values(samples=28):
    rng=random.Random(0xCA038)
    for tag,lo,hi in ((0x15,0,255),(0x16,0,65535),(0x18,-32768,32767)):
        for n in range(1,9):
            eye=[int(i==j) for i in range(n) for j in range(n)]
            patterns=[[0]*n*n,eye,[hi]*n*n,[lo]*n*n,
                      [hi if i==j else 0 for i in range(n) for j in range(n)],
                      [lo if i==j else 0 for i in range(n) for j in range(n)],
                      [int(j==n-1-i)*hi for i in range(n) for j in range(n)],
                      [hi-int(i==j) for i in range(n) for j in range(n)]]
            for _ in range(samples):
                patterns.append([rng.randint(lo,hi) for _ in range(n*n)])
                patterns.append([rng.randint(max(lo,-3),min(hi,3)) for _ in range(n*n)])
                x=[rng.randint(lo,hi) for _ in range(n*n)]
                if n>1:x[-n:]=x[:n]
                patterns.append(x)
                # Dense high-magnitude rank-one base + identity has extensive cancellation.
                x=[hi-int(i==j) for i in range(n) for j in range(n)]
                if n>1:
                    i,j=rng.sample(range(n),2); x[i*n:(i+1)*n],x[j*n:(j+1)*n]=x[j*n:(j+1)*n],x[i*n:(i+1)*n]
                patterns.append(x)
            for x in patterns:yield tag,n,x
    # signed i64 edge exactly: diag product 2^63, odd cycle product -1
    n=5;diag=[16384]*4+[128]
    for edge in (-1,0,1):
        x=[diag[i] if i==j else 0 for i in range(n) for j in range(n)]
        for i in range(n):x[i*n+(i+1)%n]=1
        x[(n-1)*n]=edge
        yield 0x18,n,x.copy()
        for j in range(n):x[j]=-x[j]
        yield 0x18,n,x.copy()

def rows(samples=28):
    for tag,n,x in values(samples):
        v=determinant(x,n)
        expected=bytes([10])+struct.pack('<q',v) if -(1<<63)<=v<(1<<63) else b''
        yield 38,9,matrix(tag,n,x),0 if expected else 6,expected

def managed_rows():
    # Compact representative table for all public native managed builders.
    rr=list(rows(0))
    for row in rr[::4]+rr[-6:]:yield row
    a=matrix(0x18,8,[int(i==j) for i in range(8) for j in range(8)])
    yield 38,8,a,8,b''
    yield 38,9,a[:-1],2,b''
    yield 38,9,a+b'X',2,b''
    yield 38,9,bytes([0x18,8,7])+a[3:],3,b''
    yield 38,9,bytes([0x14])+a[1:],5,b''
