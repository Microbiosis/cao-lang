# SPDX-License-Identifier: MIT
"""Cross-platform scalar number oracle and shared deterministic edge cases."""
import math, random
METHODS="uadd usub umul sadd ssub smul sneg sabs ucmp scmp udivmod sdivmod ugcd uisqrt uand uor uxor unot ushiftl ushiftr sshiftr upopcount uclz uctz urotl urotr umin umax smin smax".split()
def cases():
    result=[(x,y) for x in (0,1,2,255,32767,32768,32769,65534,65535) for y in (0,1,2,255,32767,32768,65535)]
    rng=random.Random(4609);result.extend((rng.randrange(65536),rng.randrange(65536)) for _ in range(64))
    result.extend((n*n+d,(n+1)&65535) for n in (2,15,16,127,128,181,254,255) for d in (-1,0,1))
    result.extend([(65535,65534),(65529,3),(7,65533),(65529,65533),(46368,28657),(28657,17711),(65535,255),(65535,65535)])
    result.extend(((0x8001 ^ (n*0x111)) & 65535, n) for n in range(16))
    result.extend((1<<n, (0xa55a ^ n)) for n in range(16))
    return result
def signed(n):return n-65536 if n&32768 else n
def results(x,y):
    sx,sy=signed(x),signed(y)
    vals=[(x+y,0,65535),(x-y,0,65535),(x*y,0,65535),
          (sx+sy,-32768,32767),(sx-sy,-32768,32767),(sx*sy,-32768,32767),
          (-sx,-32768,32767),(abs(sx),-32768,32767)]
    pairs=[(v&65535,0,0) if lo<=v<=hi else (x,6,0) for v,lo,hi in vals]
    compare=lambda a,b: ((a>b)-(a<b))&65535
    def divmod16(a,b):
        if not b or (a==-32768 and b==-1):return x,6,0
        q=abs(a)//abs(b)
        if (a<0)!=(b<0):q=-q
        return q&65535,0,(a-q*b)&65535
    def shift(v):return (v&65535,0,0) if y<16 else (x,6,0)
    n=y&15
    rotl=((x<<n)|(x>>((16-n)&15)))&65535
    rotr=((x>>n)|(x<<((16-n)&15)))&65535
    return pairs+[(compare(x,y),0,0),(compare(sx,sy),0,0),divmod16(x,y),divmod16(sx,sy),(math.gcd(x,y),0,0),(math.isqrt(x),0,0),(x&y,0,0),(x|y,0,0),(x^y,0,0),((~x)&65535,0,0),shift(x<<y) if y<16 else (x,6,0),shift(x>>y),shift(sx>>y),(x.bit_count(),0,0),(16-x.bit_length(),0,0),((x&-x).bit_length()-1 if x else 16,0,0),(rotl,0,0),(rotr,0,0),(min(x,y),0,0),(max(x,y),0,0),(min(sx,sy)&65535,0,0),(max(sx,sy)&65535,0,0)]
