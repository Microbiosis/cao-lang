# SPDX-License-Identifier: MIT
"""Encode a reviewed reference tool as an executable Cao byte emitter."""
from pathlib import Path
from heapq import heappop, heappush
import sys

args=sys.argv[1:]
packed='--packed' in args
if packed:args.remove('--packed')
dense='--dense' in args or packed
if '--dense' in args:args.remove('--dense')
compact='--compact' in args or dense
if '--compact' in args:args.remove('--compact')
profile=args[0] if args and args[0] in ('--bundle','--archive') else ''
src, dst = map(Path, args[1:] if profile else args)
code = src.read_bytes()
magic={'--bundle':b'CMR1','--archive':b'!<arch>\n','':b'\x7fELF\x02\x01'}[profile]
assert code.startswith(magic) and len(code) < 65536
# Optional compact emitter for SDK source-size limits.  Every transformation
# acts on the current byte only. Minimize UTF-8 source bytes while using
# constant-time scalar operations with compact native encodings.
def shortest(start):
    best={start:(0,'')};queue=[(0,'',start)]
    while queue:
        cost,seq,value=heappop(queue)
        if best[value]!=(cost,seq):continue
        ops=[('草·',value+1),('草艹',value-1),('曹·',value+10),
                       ('操·',value-10),('曹草',value+16),('操草',value-16),
                       ('··',0),('曹？',255),('操？',1)]
        if dense:ops.append(('糙·',-value))
        for op,nxt in ops:
            nxt%=256;candidate=(cost+len(op.encode()),seq+op)
            if nxt not in best or candidate<best[nxt]:
                best[nxt]=candidate;heappush(queue,(*candidate,nxt))
    assert len(best)==256
    return {v:s for v,(_,s) in best.items()}

current = 0
lines = []
paths={}

# Packed mode adds the existing output-and-clear operations.
# Choose the shortest one-cell emitter under these operations, preserving the current byte
# or zero after output. This changes only developer fixture encoding.
if packed:
    states={0:(0,None)}
    nodes=[]
    for byte in code:
        new={}
        for prev,(cost,tail) in states.items():
            if prev not in paths:paths[prev]=shortest(prev)
            step=paths[prev][byte]
            for nxt,out in ((byte,'·艹'),(0,'嘈·')):
                seq=step+out
                c=cost+len(seq.encode())
                if nxt not in new or c<new[nxt][0]:
                    nodes.append((tail,seq));new[nxt]=(c,len(nodes)-1)
        states=new
    _,tail=min(states.values())
    while tail is not None:
        tail,seq=nodes[tail];lines.append(seq)
    lines.reverse()
    lines=[''.join(lines[i:i+128]) for i in range(0,len(lines),128)]
    dst.write_bytes(('\n'.join(lines)+'\n').encode())
    sys.exit(0)

for byte in code:
    if compact:
        if current not in paths:paths[current]=shortest(current)
        lines.append(paths[current][byte]+'·艹')
        current=byte
        continue
    delta = (byte - current + 128) % 256 - 128
    q, r = divmod(abs(delta), 16)
    t, u = divmod(r, 10)
    p16, p10, p1 = ('曹草','曹·','草·') if delta >= 0 else ('操草','操·','草艹')
    lines.append(p16*q + p10*t + p1*u + '·艹')
    current = byte
if dense:lines=[''.join(lines[i:i+128]) for i in range(0,len(lines),128)]
dst.write_bytes(('\n'.join(lines) + '\n').encode())
