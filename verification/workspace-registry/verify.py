#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
import sys
import subprocess
import random
import re
import struct
from pathlib import Path

exe = Path(sys.argv[1]).resolve()
launcher = [Path(sys.argv[2]).resolve()] if len(sys.argv) == 3 else []
header = b'CAO-REGISTRY\t1\n'
row = b'package\talpha\t1.0.0-beta.1+3\tlocal/alpha\n'

def run(raw):
    p = subprocess.run([*launcher, exe], env={'PATH':'/nonexistent'}, input=raw, capture_output=True, timeout=5)
    assert not p.stderr
    return p.returncode, p.stdout

def record(name, version, path):
    m = re.fullmatch(rb'([0-9]+)\.([0-9]+)\.([0-9]+)(?:-([0-9A-Za-z.-]+))?(?:\+([0-9A-Za-z.-]+))?', version)
    assert m, version
    return (b'\0'.join((name, version, path))+b'\0'+
            struct.pack('<QQQBB', *(int(m[i]) for i in (1,2,3)), max(0,m.start(4)), max(0,m.start(5))))

assert run(header) == (0, b'\xa9')
assert run(header+row) == (0, record(b'alpha', b'1.0.0-beta.1+3', b'local/alpha') + b'\xa9')
many = [f'package\tp{i}\t1.0.0\tlocal/p{i}\n'.encode() for i in range(129)]
assert run(header+b''.join(many[:128]))[0] == 0
assert run(header+b''.join(many)) == (0,b''.join(record(f'p{i}'.encode(),b'1.0.0',f'local/p{i}'.encode()) for i in range(129))+b'\xa9')
wide=[(f'provider',f'1.0.{i}',f'path-{i:04d}-'+'x'*48) for i in range(1024)]
raw=header+b''.join(('\t'.join(('package',*r))+'\n').encode() for r in wide)
expect=b''.join(record(*(v.encode() for v in r)) for r in wide)+b'\xa9'
assert len(raw)>65536 and run(raw)==(0,expect)
assert run(raw+b'package\tprovider\t1.0.0\tother\n')==(1,b'')
assert run(raw+('\t'.join(('package','other','2.0.0',wide[0][2]))+'\n').encode())==(1,b'')
assert run(raw[:-1])==(1,b'')
# Scanner-only wide stream, beyond one MiB. Not a package graph capacity claim.
huge=[(b'pkg',f'1.0.{i}'.encode(),f'p-{i:05d}-'.encode()+b'z'*48) for i in range(16384)]
large=header+b''.join(b'package\t'+b'\t'.join(r)+b'\n' for r in huge)
large_receipt=b''.join(record(*r) for r in huge)+b'\xa9'
assert len(large)>1048576 and run(large)==(0,large_receipt)
assert run(large+b'package\tpkg\t1.0.16383\tunique\n')==(1,b'')
maxrow = b'package\t'+b'a'*64+b'\t'+b'1.2.3+'+b'v'*58+b'\t'+(b'p'*63+b'/')*2+b'p'*64+b'\n'
assert run(header+maxrow)[0] == 0
assert run(header+b'package\ta\t1.0.0\t'+b'a'*65+b'\n') == (1,b'')
data = header+row
bad = [data[:i] for i in range(len(data)) if i != len(header)]
bad += [data+b'\n', data+b'c'*65537, data.replace(b'1\n',b'2\n',1),
        data.replace(b'alpha\t',b'\t'),data.replace(b'1.0.0-beta.1+3',b'\0'),
        data.replace(b'\n',b'\r\n'), data.replace(b'local/alpha',b'a\tb'),
        data.replace(b'local/alpha',b'\xff'), data.replace(b'local/alpha',b'z z')]
bad += [header+row+row, header+row+row.replace(b'local/alpha',b'local/beta'),
        header+row+row.replace(b'alpha\t',b'beta\t')]
for field in (b'A', b'con', b'prn', b'aux', b'nul', b'com0', b'lpt9', b'9test', b'a_b', b'a'*65):
    bad.append(header+row.replace(b'alpha\t',field+b'\t',1))
for field in (b'/x', b'x/', b'x//b', b'a/../b', b'a/com7/b', b'lpt1', b'a\x5cb', b'x/' + b'a'*65):
    bad.append(header+row.replace(b'local/alpha',field))
for x in bad:
    assert run(x) == (1,b''), x
assert run(header+row+row.replace(b'1.0.0-beta.1+3',b'1.0.1').replace(b'local/alpha',b'local/beta'))[0] == 0
rng = random.Random(3720)
for _ in range(100):
    rows = [(f'p-{i}',f'1.{rng.randrange(100)}.0',f'local/p-{i}') for i in range(rng.randrange(129))]
    raw = header+b''.join(('\t'.join(('package',*r))+'\n').encode() for r in rows)
    expect = b''.join(record(*(v.encode() for v in r)) for r in rows)+b'\xa9'
    assert run(raw) == (0,expect)
versions = [b'0.0.0',b'18446744073709551615.18446744073709551615.18446744073709551615',
            b'0.0.0--+000', b'1.2.3-A-b.0.99.Z+001.Build',b'1.2.3-18446744073709551616',
            b'999.2.3+001.0',b'0.1.0-00a',b'1.2.3+0.'+b'z'*56]
invalid = [b'00.0.0', b'1.00.0',b'1.2.03',b'18446744073709551616.0.0',
           b'1.18446744073709551616.0',b'1.0.18446744073709551616',b'1.2',b'1.2.3.4',
           b'1.2.3-',b'1.2.3+',b'1.2.3-00',b'1.2.3-a.01',b'1.2.3-a..b',
           b'1.2.3+01.',b'1.2.3-+x', b'1.2.3+x+y',b'1.2.3-a_b',b'1.2.3+build/one']
for version in versions:
    src = header+b'package\talpha\t'+version+b'\tlocal/alpha\n'
    assert run(src) == (0,record(b'alpha',version,b'local/alpha')+b'\xa9'), version
for version in invalid:
    assert run(header+row.replace(b'1.0.0-beta.1+3',version)) == (1,b''), version
for _ in range(160):
    core = b'.'.join(str(rng.getrandbits(rng.randrange(65))).encode() for _ in range(3))
    pre = rng.choice((b'', b'-alpha.1', b'-0x1', b'-1.0-DEV'))
    build = rng.choice((b'', b'+000', b'+GIT-abc.000', b'+debug'))
    version = core+pre+build
    src = header+b'package\talpha\t'+version+b'\tlocal/alpha\n'
    expected = (1,b'') if len(version)>64 else (0,record(b'alpha',version,b'local/alpha')+b'\xa9')
    assert run(src) == expected, version
print(f'SemVer: 160 seeded typed cases, {len(versions)} typed boundaries and {len(invalid)} invalid versions tested.')
print(f'Native registry: 100 deterministic registry cases, {len(bad)} framing negatives, 128/129/1,024/16,384 registry rows, exact wide receipts and field limits.')

def constraint_record(raw):
    mode = {94:1,126:2}.get(raw[0],0)
    ver = raw[1:] if mode else raw
    return bytes([mode]) + record(b'x',ver,b'y')[-26:]

constraints = [b'0.0.0',b'^0.0.0',b'~1.2.3',b'1.2.3-rc.1+prod',
               b'^18446744073709551615.2.3',b'~0.1.2',
               b'1.2.3-0.1.2+001',b'1.2.3+prod']
def frame(values):
    return b'CAC1\n'+b''.join(v+b'\n' for v in values)
assert run(frame([]))==(0,b'\xaa')
assert run(frame(constraints))==(0,b''.join(map(constraint_record,constraints))+b'\xaa')
for n in range(1,129):
    sample = [rng.choice(constraints) for _ in range(n)]
    assert run(frame(sample)) == (0,b''.join(map(constraint_record,sample))+b'\xaa')
invalid_constraints = [b'',b'^',b'~',b'^^1.0.0',b'^1.2.3-preview',b'~1.2.3+prod',b'^1.2.3-0+001',
                       b'^01.0.0',b'~0.0.18446744073709551616',b'<=1.0.0',b'>=1.0.0',
                       b'1.0.0\0',b'1.0.0\r',b'1.0.0-aaa..b',b'1.0.0-a ']
for invalid_constraint in invalid_constraints:
    assert run(frame([b'1.0.0',invalid_constraint])) == (1,b'')
assert run(frame([b'1.0.0']*129)) == (1,b'')
assert run(frame([b'1.0.0'])[:-1]) == (1,b'')
print('Constraint receipt: 128 batch sizes, 15 invalid constraints, oversize and truncated batch refused.')
