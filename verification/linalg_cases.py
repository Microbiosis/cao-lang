# SPDX-License-Identifier: MIT
"""Common typed number linear-algebra conformance vectors."""
import random, struct
def vec(x):return bytes([0x11,len(x),*x])
def mat(m,n,x):return bytes([0x15,m,n,*x])
def body(x,y):return vec(x)+vec(y)
def words(x):return struct.pack('<'+'H'*len(x),*(v&65535 for v in x))
def cases(include_signed=True,include_matrix=True,include_geometry=True,include_composition=True,wide_det=True):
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
    yield 34,131,b'\x14\x01\x00',5,b''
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
    yield 38,131,sm(4,4,[0]*16),0 if wide_det else 3,b'\x0a'+bytes(8) if wide_det else b''

    if not include_composition:return
    yield from composition_cases()

def composition_cases():
    # Matrix multiplication is closed over u16 output: a u8 product can
    # feed another product without narrowing, and exact u16 overflow
    # rejects the whole result. Python integers are the independent oracle.
    rng=random.Random(140)
    def um(m,n,x):return bytes([0x16,m,n])+words(x)
    def emit(m,k,n,a,b,cap=131):
        values=[sum(a[i*k+l]*b[l*n+j] for l in range(k)) for i in range(m) for j in range(n)]
        out=um(m,n,values) if max(values)<=65535 else b''
        return (10,cap,um(m,k,a)+um(k,n,b),6 if not out else 8 if len(out)>cap else 0,out if len(out)<=cap else b'')
    for m,k,n in ((1,1,1),(1,8,8),(8,1,8),(8,8,1),(8,8,8),(3,4,5),(5,3,2),(2,2,2)):
        for hi in (32,65536):
            a=[rng.randrange(hi) for _ in range(m*k)]
            b=[rng.randrange(hi) for _ in range(k*n)]
            yield emit(m,k,n,a,b)
    # Identity preserves every 16-bit value, including values impossible
    # to represent as u8, for the largest allowed matrix.
    ident=[int(i==j) for i in range(8) for j in range(8)]
    a=[rng.randrange(65536) for _ in range(64)];a[0]=65535
    yield emit(8,8,8,a,ident)
    yield emit(8,8,8,ident,a)
    yield emit(8,8,8,a,ident,130)
    for a,b in ((65535,1),(65535,2),(256,256),(255,257),(32768,1),(0,65535)):
        yield emit(1,1,1,[a],[b])
    yield emit(1,8,1,[65535]*8,[65535]*8)
    yield emit(1,2,2,[65535,1],[1,0,0,1])
    yield emit(2,2,2,[1,0,0,65535],[1,0,0,2])
    # Two-stage chain: u8 A*B returns 16-bit P; P*Q then yields 16-bit R.
    a=[10,20,30,40];b=[5,6,7,8]
    product=[sum(a[2*i+l]*b[2*l+j] for l in range(2)) for i in range(2) for j in range(2)]
    yield 10,131,mat(2,2,a)+mat(2,2,b),0,um(2,2,product)
    yield emit(2,2,2,product,[3,4,5,6])
    yield 10,131,um(1,1,[5])+mat(1,1,[2]),5,b''
    yield 10,131,mat(1,1,[5])+um(1,1,[2]),5,b''
    yield 10,131,um(1,1,[5])+b'\x18\x01\x01\x01\x00',5,b''
    yield 10,131,um(1,2,[1,2])+um(1,1,[3]),3,b''
    yield 10,131,um(1,1,[1])+um(1,1,[2])[:-1],2,b''
    yield 10,131,um(1,1,[1])+um(1,1,[2])+b'X',2,b''
    yield 10,4,um(1,1,[1])+um(1,1,[2]),8,b''
    yield 10,131,um(0,1,[])+um(1,1,[2]),3,b''
    yield 10,131,um(1,9,[1]*9)+um(9,1,[1]*9),3,b''

def elementwise_cases():
    """Exact matrix addition/subtraction, checked ranges and unchanged errors."""
    rng=random.Random(150)
    def matrix(tag,m,n,x):
        return bytes([tag,m,n])+(bytes(x) if tag==0x15 else words(x))
    def calc(method,tag,m,n,a,b,cap=131):
        ot=0x16 if tag==0x15 and method==42 else 0x18 if tag==0x15 else tag
        bounds=(0,65535) if ot==0x16 else (-32768,32767)
        v=[x+y if method==42 else x-y for x,y in zip(a,b)]
        status=6 if any(not bounds[0]<=x<=bounds[1] for x in v) else 8 if 3+2*m*n>cap else 0
        return method,cap,matrix(tag,m,n,a)+matrix(tag,m,n,b),status,matrix(ot,m,n,v) if not status else b''
    for tag,lo,hi in ((0x15,0,255),(0x16,0,65535),(0x18,-32768,32767)):
        for method in (42,43):
            for m,n in ((1,1),(2,3),(8,8)):
                count=m*n
                a=[rng.randint(max(lo,-120),min(120,hi)) for _ in range(count)]
                b=[rng.randint(max(lo,-120),min(120,hi)) for _ in range(count)]
                if tag==0x16 and method==43:a,b=map(list,zip(*(sorted((x,y),reverse=True) for x,y in zip(a,b))))
                yield calc(method,tag,m,n,a,b)
            for x,y in ((lo,hi),(hi,hi),(hi,1),(lo,1),(hi,lo)):
                yield calc(method,tag,1,1,[x],[y])
            # Error on the final element after an otherwise valid one.
            if tag!=0x15:
                x,y=(hi,1) if method==42 else (lo,1)
                yield calc(method,tag,1,2,[2,x],[1,y])
            yield calc(method,tag,1,1,[1],[1],4)
    for method in (42,43):
        good=matrix(0x16,1,1,[1])
        yield method,131,b'\x16\x01',2,b''
        yield method,131,b'\x14\x01\x01',5,b''
        yield method,131,matrix(0x16,0,1,[])+good,3,b''
        yield method,131,matrix(0x16,1,9,[0]*9)+good,3,b''
        yield method,131,good+matrix(0x18,1,1,[1]),5,b''
        yield method,131,good+matrix(0x16,2,1,[1,2]),3,b''
        yield method,131,good+good[:-1],2,b''
        yield method,131,good+good+b'X',2,b''
    # The promoted u8 output is usable by the existing typed matrix methods.
    a=[255,2,3,4];b=[1,6,7,8]
    yield calc(42,0x15,2,2,a,b)
    yield calc(43,0x15,2,2,a,b)
    yield 10,131,matrix(0x16,2,2,[256,8,10,12])+matrix(0x16,2,2,[1,0,0,1]),0,matrix(0x16,2,2,[256,8,10,12])
    yield 37,131,matrix(0x18,2,2,[254,-4,-4,-4]),0,matrix(0x18,2,2,[254,-4,-4,-4])

def hadamard_cases():
    """Matrix elementwise product; exact independent Python integer oracle."""
    rng=random.Random(160)
    def matrix(tag,m,n,x):
        return bytes([tag,m,n])+(bytes(x) if tag==0x15 else words(x))
    def calc(tag,m,n,a,b,cap=131):
        ot=0x16 if tag==0x15 else tag
        lo,hi=(0,65535) if ot==0x16 else (-32768,32767)
        v=[x*y for x,y in zip(a,b)]
        status=6 if any(not lo<=x<=hi for x in v) else 8 if 3+2*m*n>cap else 0
        return 44,cap,matrix(tag,m,n,a)+matrix(tag,m,n,b),status,matrix(ot,m,n,v) if not status else b''
    for tag,lo,hi in ((0x15,0,255),(0x16,0,65535),(0x18,-32768,32767)):
        for m,n in ((1,1),(2,3),(8,8),(1,8),(8,1)):
            a=[rng.randint(max(lo,-120),min(120,hi)) for _ in range(m*n)]
            b=[rng.randint(max(lo,-120),min(120,hi)) for _ in range(m*n)]
            yield calc(tag,m,n,a,b)
        for x,y in ((lo,hi),(hi,hi),(hi,1),(lo,1),(hi,lo),(0,hi),(1,1)):
            yield calc(tag,1,1,[x],[y])
        yield calc(tag,1,2,[2,hi],[1,2])
        yield calc(tag,1,1,[1],[1],4)
        yield calc(tag,8,8,[1]*64,[1]*64,130)
        if tag==0x18:
            for x,y in ((-32768,-1),(-1,-32768),(-32768,0),(-128,256),(-128,-256),(-181,181),(181,181)):
                yield calc(tag,1,1,[x],[y])
    good=matrix(0x16,1,1,[1])
    for req,status in ((b'\x16\x01',2),(b'\x14\x01\x01',5),(matrix(0x16,0,1,[])+good,3),
                       (matrix(0x16,1,9,[0]*9)+good,3),(good+matrix(0x18,1,1,[1]),5),
                       (good+matrix(0x16,2,1,[1,2]),3),(good+good[:-1],2),(good+good+b'X',2)):
        yield 44,131,req,status,b''

def trace_cases():
    """Exact signed scalar trace; off-diagonal terms never contribute."""
    rng=random.Random(45)
    for tag,lo,hi in ((0x15,0,255),(0x16,0,65535),(0x18,-32768,32767)):
        def matrix(m,n,x):
            return bytes([tag,m,n])+(bytes(x) if tag==0x15 else words(x))
        for n in range(1,9):
            for diag in ([lo]*n,[hi]*n,[lo if i%2 else hi for i in range(n)],
                         [rng.randint(lo,hi) for _ in range(n)]):
                x=[rng.randint(lo,hi) for _ in range(n*n)]
                for i,v in enumerate(diag):x[i*n+i]=v
                expect=b'\x0a'+struct.pack('<q',sum(diag))
                yield 45,9,matrix(n,n,x),0,expect
            # Trace is invariant under transpose.
            if n in (2,8):
                y=[x[i*n+j] for j in range(n) for i in range(n)]
                yield 45,131,matrix(n,n,y),0,expect
        yield 45,9,matrix(2,3,[hi]*6),3,b''
        yield 45,9,matrix(0,0,[]),3,b''
        yield 45,9,matrix(9,9,[lo]*81),3,b''
        yield 45,9,matrix(2,2,[lo]*4)[:-1],2,b''
        yield 45,9,matrix(1,1,[hi])+b'X',2,b''
        yield 45,8,matrix(8,8,[hi]*64),8,b''
    yield 45,9,b'\x15\x01',2,b''
    yield 45,9,b'\x14\x01\x01',5,b''

def matrix_inner_cases():
    """Frobenius inner product; exact i64, same-shaped matrices."""
    rng=random.Random(46)
    def matrix(tag,m,n,x):
        return bytes([tag,m,n])+(bytes(x) if tag==0x15 else words(x))
    for tag,lo,hi in ((0x15,0,255),(0x16,0,65535),(0x18,-32768,32767)):
        for m,n in ((1,1),(1,8),(8,1),(2,3),(3,2),(8,8)):
            for x,y in (([lo]*(m*n),[hi]*(m*n)),([hi]*(m*n),[hi]*(m*n)),
                        ([rng.randint(lo,hi) for _ in range(m*n)],[rng.randint(lo,hi) for _ in range(m*n)])):
                expected=b'\x0a'+struct.pack('<q',sum(a*b for a,b in zip(x,y)))
                yield 46,9,matrix(tag,m,n,x)+matrix(tag,m,n,y),0,expected
                if m!=n:
                    yield 46,9,matrix(tag,n,m,[x[i*n+j] for j in range(n) for i in range(m)])+matrix(tag,n,m,[y[i*n+j] for j in range(n) for i in range(m)]),0,expected
            good=matrix(tag,m,n,[hi]*(m*n))
            if (m,n)==(8,8):
                yield 46,8,good+good,8,b''
        good=matrix(tag,1,1,[hi])
        for req,status in ((good[:-1],2),(good+good[:-1],2),(good+good+b'X',2),
                           (matrix(tag,0,1,[])+good,3),(matrix(tag,1,9,[lo]*9)+good,3),
                           (good+matrix(tag,2,1,[lo,hi]),3),(good+matrix(0x18 if tag!=0x18 else 0x16,1,1,[0]),5)):
            yield 46,9,req,status,b''
    yield 46,9,b'\x14\x01\x01',5,b''
    # Summed positive and negative products cancel without 32-bit truncation.
    yield 46,9,matrix(0x18,2,8,[-32768]*16)+matrix(0x18,2,8,[32767]*8+[-32767]*8),0,b'\x0a'+struct.pack('<q',0)

def u16_vector_cases():
    """Exact widened vector results, checked scalar and signed cross product."""
    rng=random.Random(1948)
    def v(x):return bytes([0x12,len(x)])+words(x)
    def row(method,x,y,cap=131):
        if method==34:values=[a+b for a,b in zip(x,y)]
        elif method==36:values=[a-b for a,b in zip(x,y)]
        elif method==35:
            n=sum(a*b for a,b in zip(x,y))
            out=b'\x02'+words([n]) if n<=65535 else b''
            return method,cap,v(x)+v(y),6 if not out else 8 if len(out)>cap else 0,out if len(out)<=cap else b''
        else:values=[x[(i+1)%3]*y[(i+2)%3]-x[(i+2)%3]*y[(i+1)%3] for i in range(3)]
        out=bytes([0x14,len(values)])+struct.pack('<'+'i'*len(values),*values) if all(-2**31<=z<2**31 for z in values) else b''
        return method,cap,v(x)+v(y),6 if not out else 8 if len(out)>cap else 0,out if len(out)<=cap else b''
    for n in range(1,9):
        for x,y in [([0]*n,[65535]*n),([65535]*n,[65535]*n),([65535]*n,[0]*n),
                    ([rng.randrange(65536) for _ in range(n)],[rng.randrange(65536) for _ in range(n)]),
                    ([1]*n,[65535//n]*n),([0]*n,[0]*n)]:
            for method in (34,35,36):
                yield row(method,x,y)
            if n==3:yield row(4,x,y)
    for x,y in [([0,65535,0],[0,0,65535]),([0,0,65535],[0,65535,0]),([65535,65535,0],[65535,65535,0]),
                ([0,32768,0],[0,0,65535]),([0,32769,0],[0,0,65535]),
                ([0,0,32768],[0,65535,0]),([0,0,32769],[0,65535,0]),([510,3,7],[4,5,6])]:
        yield row(4,x,y)
    for method,x,y,cap in [(34,[65535],[65535],5),(36,[0],[65535],5),(35,[255],[257],2),(35,[256],[256],0),(4,[0,32768,0],[0,0,65535],13),(4,[0,65535,0],[0,0,65535],0)]:
        yield row(method,x,y,cap)
    yield 34,131,v([1])+bytes([0x13,1,2,0]),5,b''
    yield 34,131,v([1])+bytes([0x11,1,2]),5,b''
    yield 34,131,v([])+v([]),3,b''
    yield 34,131,v([1]*9)+v([2]*9),3,b''
    yield 36,131,v([1])+v([2,3]),3,b''
    yield 4,131,v([1,2])+v([3,4]),3,b''
    yield 35,131,(v([65535])+v([1]))[:-1],2,b''
    yield 35,131,v([1])+v([2])+b'X',2,b''
    yield 34,131,b'\x12\x01\x00',2,b''

def matrix_vector_cases():
    """Matrix-vector product with exact row sums and atomic checked narrowing."""
    rng=random.Random(47)
    def matrix(tag,m,k,x):
        return bytes([tag,m,k])+(bytes(x) if tag==0x15 else words(x))
    def vector(tag,k,x):
        vt={0x15:0x11,0x16:0x12,0x18:0x13}[tag]
        return bytes([vt,k])+(bytes(x) if tag==0x15 else words(x))
    def case(tag,m,k,x,y,cap=131):
        values=[sum(x[i*k+j]*y[j] for j in range(k)) for i in range(m)]
        lo,hi=(-32768,32767) if tag==0x18 else (0,65535)
        out=bytes([0x13 if tag==0x18 else 0x12,m])+words(values) if all(lo<=v<=hi for v in values) else b''
        return 47,cap,matrix(tag,m,k,x)+vector(tag,k,y),6 if not out else 8 if len(out)>cap else 0,out if len(out)<=cap else b''
    for tag,lo,hi in ((0x15,0,255),(0x16,0,65535),(0x18,-32768,32767)):
        for m,k in ((1,1),(1,8),(8,1),(2,3),(3,2),(8,8),(5,7),(7,5)):
            yield case(tag,m,k,[hi]*(m*k),[0]*k)
            yield case(tag,m,k,[hi]*(m*k),[hi]*k)
            yield case(tag,m,k,[rng.randint(max(lo,-4),4) for _ in range(m*k)],[rng.randint(max(lo,-4),4) for _ in range(k)],2+2*m)
        yield case(tag,2,2,[1,0,0,1],[lo,hi],5)
        yield case(tag,2,2,[1,0,0,1],[lo,hi],6)
        yield case(tag,2,1,[1,hi],[2],0)
        good=matrix(tag,1,1,[1]); vec1=vector(tag,1,[1])
        for req,status in ((good[:-1],2),(good+vec1[:-1],2),(good+vec1+b'X',2),
            (matrix(tag,0,1,[])+vec1,3),(matrix(tag,1,9,[0]*9)+vec1,3),
            (good+vector(tag,2,[1,1]),3),(good+vector(0x18 if tag!=0x18 else 0x16,1,[1]),5)):
            yield 47,131,req,status,b''
    # Intermediate signed accumulation exceeds 32 bits but final result cancels.
    yield case(0x18,1,8,[-32768]*8,[32767]*4+[-32767]*4)
    yield case(0x18,2,8,[-32768]*8+[1]*8,[32767]*4+[-32767]*4)
    yield case(0x18,1,1,[-32768],[-1])
    yield 47,131,b'\x14\x01\x01',5,b''

def wide_determinant_cases():
    """Independent compact determinant cases for managed SDKs."""
    import sys
    from pathlib import Path
    sys.path.insert(0,str(Path(__file__).resolve().parent/'linalg-wide-determinant'))
    from oracle import managed_rows
    yield from managed_rows()
