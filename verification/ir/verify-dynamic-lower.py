#!/usr/bin/env python3
"""Verify dynamic native lowering, independent relative branch offsets and old small bytes."""
import argparse, hashlib, json, random, resource, struct, subprocess, tempfile
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--candidate',type=Path,required=True)
p.add_argument('--baseline',type=Path,required=True)
p.add_argument('--receipt',type=Path,required=True)
a=p.parse_args()
root=Path(__file__).resolve().parents[2]
tools=root/'native-toolchain/linux-x64'
env={'PATH':'/nonexistent'}
cases=[]
def run(driver,source,count,limit=None):
    def restrict():
        resource.setrlimit(resource.RLIMIT_FSIZE,(limit,limit))
    return subprocess.run([driver.resolve(),tools,source,count],env=env,capture_output=True,timeout=120,preexec_fn=restrict if limit else None)
def oracle(code,ops):
    """Independent jump-position walk. The numerical offsets are signed rel32."""
    pos=5
    stack=[]
    for op in ops:
        if op=='emit':
            pos+=25
        elif op=='open':
            assert code[pos+15:pos+17]==b'\x0f\x84'
            stack.append(pos)
            pos+=21
        elif op=='close':
            begin=stack.pop()
            assert code[pos]==0xe9
            assert struct.unpack_from('<i',code,begin+17)[0]==pos+5-(begin+21)
            assert struct.unpack_from('<i',code,pos+1)[0]==begin-(pos+5)
            pos+=5
    assert not stack
    assert len(code)==pos+9 and code[-1]==0xa8
with tempfile.TemporaryDirectory() as td:
    d=Path(td);source=d/'source';count=d/'count'
    def check(name,raw,*,expected=True,old=None,ops=None,limit=None,bind=0):
        source.write_bytes(raw.encode() if isinstance(raw,str) else raw)
        count.write_bytes(struct.pack('<H',bind)+b'\xa3')
        q=run(a.candidate,source,count,limit)
        assert (q.returncode==0)==expected,(name,q.returncode,q.stderr)
        if expected:
            assert q.stdout[-1]==0xa8
            if ops is not None: oracle(q.stdout,ops)
        else: assert not q.stdout,(name,len(q.stdout))
        row={'name':name,'source_bytes':source.stat().st_size,'accepted':expected,'machine_bytes':len(q.stdout),'sha256':hashlib.sha256(q.stdout).hexdigest()}
        if old is not None:
            b=run(a.baseline,source,count,limit)
            assert (b.returncode==0)==old,(name,b.returncode,b.stderr)
            if old: assert b.stdout==q.stdout,name
            row['baseline_accepted']=old
        cases.append(row)
    check('empty','',old=True,ops=[])
    check('mixed','草· ·艹 ？草 草艹 ？？ 曹操',old=True,bind=1)
    rng=random.Random(42)
    token={'open':'？草','close':'？？','emit':'·艹'}
    for i in range(100):
        ops=[];depth=0
        for j in range(rng.randrange(1,200)):
            op=rng.choice(['open','emit']+(['close'] if depth else []))
            ops.append(op);depth+=(op=='open')-(op=='close')
        ops+=['close']*depth
        check(f'random_{i}', ' '.join(token[x] for x in ops),old=True,ops=ops)
    for n in (41942,50000,215000):
        ops=['emit']*n
        check(f'wide_{n}',token['emit']*n,old=False,ops=ops)
    n=50000
    ops=['open','emit','open']+['emit']*n+['close','emit','close']
    check('wide_nested',' '.join(token[x] for x in ops),old=False,ops=ops)
    check('depth120','？草'*120+'？？'*120,old=True)
    check('depth121','？草'*121+'？？'*121,expected=False,old=False)
    check('unbalanced','？草',expected=False,old=False)
    check('wrong_binding','曹操',expected=False,old=False)
    check('invalid_utf8',b'\x80',expected=False,old=False)
    check('inherited_file_limit','·艹'*300,expected=False,old=False,limit=4096)
a.receipt.write_text(json.dumps({'schema':'cao-dynamic-lower-v1','candidate_sha256':hashlib.sha256(a.candidate.read_bytes()).hexdigest(),'baseline_sha256':hashlib.sha256(a.baseline.read_bytes()).hexdigest(),'cases':cases},indent=2)+'\n')
print('passed:',len(cases))
