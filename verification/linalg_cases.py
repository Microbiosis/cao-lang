# SPDX-License-Identifier: MIT
"""Common typed number linear-algebra conformance vectors."""
import random, struct
def vec(x):return bytes([0x11,len(x),*x])
def mat(m,n,x):return bytes([0x15,m,n,*x])
def body(x,y):return vec(x)+vec(y)
def words(x):return struct.pack('<'+'H'*len(x),*(v&65535 for v in x))
def cases(include_signed=True,include_matrix=True,include_geometry=True):
    rng=random.Random(626)
    for n in range(1,9):
        for x,y in [([0]*n,[255]*n),([255]*n,[255]*n),
                    ([rng.randrange(256) for _ in range(n)],[rng.randrange(256) for _ in range(n)])]:
            for meth in (34,35,36):
                if meth==34:out=bytes([0x12,n])+words([a+b for a,b in zip(x,y)])
                elif meth==36:out=bytes([0x13,n])+words([a-b for a,b in zip(x,y)])
                else:
                    v=sum(a*b for a,b in zip(x,y));out=b'\x02'+words([v]) if v<=65535 else b''
                yield meth,131,body(x,y),0 if out else 6,out
            if n==3:
                v=[x[(i+1)%3]*y[(i+2)%3]-x[(i+2)%3]*y[(i+1)%3] for i in range(3)]
                yield 4,131,body(x,y),0,b'\x14\x03'+struct.pack('<iii',*v)
    for m,k,n in [(1,1,1),(1,8,8),(8,1,8),(8,8,1),(8,8,8),(3,4,5),(5,3,2),(2,2,2)]:
        for bound in (16,256):
            a=[rng.randrange(bound) for _ in range(m*k)]
            b=[rng.randrange(bound) for _ in range(k*n)]
            v=[sum(a[i*k+l]*b[l*n+j] for l in range(k)) for i in range(m) for j in range(n)]
            out=bytes([0x16,m,n])+words(v) if max(v)<=65535 else b''
            yield 10,131,mat(m,k,a)+mat(k,n,b),0 if out else 6,out
    # Explicit typed/capacity/shape and forbidden method cases.
    yield 255,131,b'',1,b''
    yield 34,131,b'\x11',2,b''
    yield 34,131,b'\x12\x01\x00',5,b''
    yield 34,131,body([],[]),3,b''
    yield 34,131,body([1],[1,2]),3,b''
    yield 34,131,body([1],[2])+b'X',2,b''
    yield 34,3,body([255],[255]),8,b''
    yield 4,131,body([1,2],[3,4]),3,b''
    yield 4,13,body([255,0,0],[0,255,0]),8,b''
    yield 10,131,mat(2,2,[1,2,3,4])+mat(1,1,[5]),3,b''
    yield 10,131,mat(2,2,[1,2,3,4])+mat(2,2,[1,2,3,4])[:-1],2,b''
    yield 10,130,mat(8,1,[1]*8)+mat(1,8,[1]*8),8,b''
    yield 10,131,mat(1,2,[255]*2)+mat(2,1,[255]*2),6,b''
    yield 35,131,body([255,255],[255,255]),6,b''
    yield 35,2,body([1],[2]),8,b''

    if not include_signed:return
    # Signed-vector tag 13: exact i32 vector results and checked i16 scalar.
    def sv(x):return bytes([0x13,len(x)])+words(x)
    def sb(x,y):return sv(x)+sv(y)
    for x,y in [
        ([-32768],[32767]),
        ([-32768,-32768],[32767,-32768]),
        ([-32768,32767,0],[32767,-32768,-1]),
        ([-1,2,-3],[4,-5,6]),
        ([-32768]*8,[-32768]*8),
        ([32767]*4+[-32768]*4,[1]*8),
        ([-32768,32767],[1,1]),
        ([32767,1],[1,0]),
        ([-32768,1],[1,0]),
    ]:
        n=len(x)
        for meth in (34,35,36):
            if meth==35:
                v=sum(a*b for a,b in zip(x,y))
                out=b'\x03'+words([v]) if -32768<=v<=32767 else b''
            else:
                v=[a+b if meth==34 else a-b for a,b in zip(x,y)]
                out=bytes([0x14,n])+struct.pack('<'+'i'*n,*v)
            yield meth,131,sb(x,y),0 if out else 6,out
        if n==3:
            v=[x[(i+1)%3]*y[(i+2)%3]-x[(i+2)%3]*y[(i+1)%3] for i in range(3)]
            yield 4,131,sb(x,y),0,b'\x14\x03'+struct.pack('<iii',*v)
    yield 34,131,sv([1])+vec([2]),5,b''
    yield 34,131,sv([1])+sv([2,3]),3,b''
    yield 34,131,sb([1],[2])[:-1],2,b''
    yield 34,131,sb([1],[2])+b'X',2,b''
    yield 36,5,sb([-32768],[32767]),8,b''
    yield 35,2,sb([-1],[1]),8,b''
    yield 4,131,sb([1,2],[3,4]),3,b''

    if not include_matrix:return
    def sm(m,n,x):return bytes([0x18,m,n])+words(x)
    # Rectangular, full dimensions, signed extrema and cancellation after
    # intermediate sums exceed 32 bits; result must remain an exact i16.
    for m,k,n in [(1,1,1),(1,8,8),(8,1,8),(8,8,1),(8,8,8),(3,4,5),(5,3,2),(2,2,2)]:
        for bound in (16,32768):
            a=[rng.randrange(-bound,bound) for _ in range(m*k)]
            b=[rng.randrange(-bound,bound) for _ in range(k*n)]
            v=[sum(a[i*k+l]*b[l*n+j] for l in range(k)) for i in range(m) for j in range(n)]
            out=sm(m,n,v) if all(-32768<=z<=32767 for z in v) else b''
            yield 10,131,sm(m,k,a)+sm(k,n,b),0 if out else 6,out
    a=[-32768]*8;b=[-32768]*4+[32767]*4
    yield 10,131,sm(1,8,a)+sm(8,1,b),6,b''
    a=[-32768]*8;b=[-32768]*4+[32767]*4
    # Four positive products followed by four negative products, plus
    # exact final cancellation by choosing symmetric representable factors.
    a=[-32768]*8;b=[32767]*4+[-32767]*4
    yield 10,131,sm(1,8,a)+sm(8,1,b),0,sm(1,1,[0])
    for x,y,status in [(-32768,1,0),(32767,1,0),(-32768,-1,6),(32767,2,6)]:
        yield 10,131,sm(1,1,[x])+sm(1,1,[y]),status,sm(1,1,[x*y]) if not status else b''
    yield 10,131,sm(1,1,[1])+mat(1,1,[1]),5,b''
    yield 10,131,sm(1,2,[1,2])+sm(1,1,[1]),3,b''
    yield 10,131,sm(1,1,[1])+sm(1,1,[2])[:-1],2,b''
    yield 10,131,sm(1,1,[1])+sm(1,1,[2])+b'X',2,b''
    yield 10,4,sm(1,1,[1])+sm(1,1,[2]),8,b''
    yield 10,130,sm(8,1,[1]*8)+sm(1,8,[1]*8),8,b''
    yield 10,131,sm(0,1,[])+sm(1,1,[2]),3,b''
    yield 10,131,sm(1,9,[1]*9)+sm(9,1,[1]*9),3,b''


    if not include_geometry:return
    def matrix(tag,m,n,x):
        return bytes([tag,m,n])+(bytes(x) if tag==0x15 else words(x))
    # All element domains, non-square and boundary sizes, and an
    # independent transpose oracle. Re-transpose tests include u16
    # matrices produced by the preexisting u8 multiplication method.
    for tag,lo,hi in ((0x15,0,255),(0x16,0,65535),(0x18,-32768,32767)):
        for m,n in ((1,1),(1,8),(8,1),(2,3),(3,2),(4,7),(8,8)):
            x=[rng.randint(lo,hi) for _ in range(m*n)]
            x[0]=lo;x[-1]=hi
            y=[x[i*n+j] for j in range(n) for i in range(m)]
            before=matrix(tag,m,n,x);after=matrix(tag,n,m,y)
            yield 37,131,before,0,after
            yield 37,131,after,0,before
        # Determinant oracle via permutation expansion, independent of
        # the implementation's explicit cofactor expansion.
        import itertools
        for n in (1,2,3):
            entries=[[0]*(n*n),[hi]*(n*n),[hi if i==j else lo for i in range(n) for j in range(n)],
                     [rng.randint(lo,hi) for _ in range(n*n)]]
            if n==3:entries.append([lo,hi,lo,hi,lo,hi,hi,lo,lo])
            for x in entries:
                det=0
                for perm in itertools.permutations(range(n)):
                    v=1;inv=sum(perm[i]>perm[j] for i in range(n) for j in range(i+1,n))
                    for i in range(n):v*=x[i*n+perm[i]]
                    det+=(-1 if inv&1 else 1)*v
                yield 38,9,matrix(tag,n,n,x),0,b'\x0a'+struct.pack('<q',det)
    yield 38,9,mat(2,2,[0,255,255,0]),0,b'\x0a'+struct.pack('<q',-65025)
    yield 38,9,matrix(0x16,3,3,[65535,0,0,0,65535,0,0,0,65535]),0,b'\x0a'+struct.pack('<q',65535**3)
    yield 38,9,sm(3,3,[-32768,0,0,0,-32768,0,0,0,-32768]),0,b'\x0a'+struct.pack('<q',(-32768)**3)
    for method in (37,38):
        yield method,131,b'\x15\x01',2,b''
        yield method,131,b'\x14\x01\x01',5,b''
        yield method,131,mat(0,1,[]),3,b''
        yield method,131,mat(1,9,[0]*9),3,b''
        yield method,131,sm(1,1,[1])[:-1],2,b''
        yield method,131,sm(1,1,[1])+b'X',2,b''
    yield 37,130,sm(8,8,[-32768]*64),8,b''
    yield 38,8,sm(3,3,[1,0,0,0,1,0,0,0,1]),8,b''
    yield 38,131,sm(2,3,[0]*6),3,b''
    yield 38,131,sm(4,4,[0]*16),3,b''
