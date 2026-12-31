#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Independent exhaustive oracle for the CDP2 native solver."""
import argparse,itertools,random,struct,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('exe',type=Path);p.add_argument('launcher',type=Path,nargs='?');p.add_argument('reference',type=Path,nargs='?');p.add_argument('--legacy-reference',type=Path);p.add_argument('--receipt',type=Path);a=p.parse_args()
exe=a.exe.resolve();launcher=[a.launcher.resolve()] if a.launcher else [];reference=a.reference.resolve() if a.reference else None
NONE=0xffffffff
env={'PATH':'/nonexistent'}
def words(*v):return struct.pack('<'+'I'*len(v),*v)
def frame(n,roots,rows,uses=0):
    # Candidates supplied in owner order, indices are absolute.
    assert all(rows[i][0]<=rows[i+1][0] for i in range(len(rows)-1))
    r=[s for s in range(n) if roots>>s&1];u=[s for s in range(n) if uses>>s&1]
    counts=[0]*n
    for owner,_ in rows:counts[owner]+=1
    return b'CDP2'+words(n,len(rows),len(r),len(u),*r,*u,*counts)+b''.join(
        words(len(req))+b''.join(words(s,len(allowed),*allowed) for s,allowed in req)
        for _,req in rows)
def legacy_frame(n,roots,rows,uses=0):
    return b'CDP1'+struct.pack('<BBHH',n,len(rows),roots,uses)+b''.join(
        struct.pack('<BH',owner,sum(1<<s for s,_ in req))+struct.pack('<'+'I'*n,*[
            sum(1<<i for i in dict(req).get(s,[])) for s in range(n)]) for owner,req in rows)
def raw_run(raw):
    p=subprocess.run([*launcher,exe],input=raw,capture_output=True,env=env,timeout=120)
    assert not p.stderr,p.stderr
    if reference:
        q=subprocess.run([reference],input=raw,capture_output=True,env=env,timeout=120)
        assert (p.returncode,p.stdout)==(q.returncode,q.stdout),(raw[:100],p.returncode,p.stdout[:100],q.returncode,q.stdout[:100])
    return p.returncode,p.stdout
def run(n,roots,rows,uses=0):
    rc,raw=raw_run(frame(n,roots,rows,uses))
    out=()
    if rc==0:
        assert raw[:1]==b'\xa7' and len(raw)==1+4*n
        out=struct.unpack('<'+'I'*n,raw[1:])
    else:assert not raw
    if a.legacy_reference and n<=16 and len(rows)<=32 and all(len(dict(req))==len(req) for _,req in rows):
        q=subprocess.run([a.legacy_reference.resolve()],input=legacy_frame(n,roots,rows,uses),env=env,capture_output=True,timeout=120)
        old=tuple(NONE if x==255 else x for x in q.stdout[1:]) if q.returncode==0 else ()
        assert (rc,out)==(q.returncode,old),(rc,out,q.returncode,old)
    return rc,out

def oracle(n,roots,rows,uses):
    opts=[[i for i,(owner,_) in enumerate(rows) if owner==s]+[NONE] for s in range(n)]
    answers=set()
    for chosen in itertools.product(*opts):
        active={s for s in range(n) if roots>>s&1};todo=set(active);graph={}
        while todo:
            s=todo.pop();i=chosen[s]
            if i==NONE:break
            req=rows[i][1]
            if any(chosen[t] not in mask for t,mask in req):break
            graph[s]={t for t,_ in req};todo.update(graph[s]-active);active.update(graph[s])
        else:
            if any(s not in active for s in range(n) if uses>>s&1):continue
            if active!={s for s in range(n) if chosen[s]!=NONE}:continue
            while graph:
                leaves={s for s,dep in graph.items() if not dep}
                if not leaves:break
                graph={s:dep-leaves for s,dep in graph.items() if s not in leaves}
            if not graph:answers.add(chosen)
    return answers

conflict=[(0,[(1,[2])]),(0,[(1,[3])]),(1,[]),(1,[]),(2,[(1,[3])])]
assert run(3,5,conflict)==(0,(1,3,4))
assert run(3,1,conflict)==(0,(0,2,NONE))
assert run(2,1,[(0,[(1,[2])]),(0,[]),(1,[(0,[0])])])==(0,(1,NONE))
assert run(1,1,[(0,[(0,[0])])])==(2,())
assert run(2,1,[(0,[]),(0,[(1,[2])]),(1,[])],2)==(0,(1,2))
assert run(2,1,[(0,[(1,[])])])==(2,())
assert run(16,65535,[(s,[]) for s in range(16) for _ in range(2)])==(0,tuple(range(0,32,2)))
# Repeated constraints target the same slot; the intersection is enforced.
assert run(2,1,[(0,[(1,[1,2]),(1,[2,3])]),(1,[]),(1,[]),(1,[])])==(0,(0,2))
assert run(2,1,[(0,[(1,[1]),(1,[2])]),(1,[]),(1,[])])==(2,())
data=frame(3,5,conflict)
bad=[data[:i] for i in range(len(data))]
def mutate(raw,index,x):return raw[:index*4]+words(x)+raw[(index+1)*4:]
bad += [data+b'\0',data+words(0),b'BAD!'+data[4:],b'CDP1'+data[4:],mutate(data,1,0),
        mutate(data,1,NONE),mutate(data,2,NONE),mutate(data,3,0),mutate(data,3,4),
        mutate(data,5,3),mutate(data,6,0),mutate(data,7,NONE),mutate(data,10,NONE)]
# Allowed indices out of owner range, out of frame, duplicated or descending.
sample=frame(2,1,[(0,[(1,[1,2])]),(1,[]),(1,[])])
bad += [mutate(sample,9,2),mutate(sample,10,NONE),mutate(sample,11,0),
        mutate(sample,12,1),mutate(sample,11,2),mutate(sample,12,NONE)]
for raw in bad:
    assert raw_run(raw)==(1,b''),raw.hex()
# Mutate a realistic short frame and use an independent parser/oracle. This
# also checks that arbitrary malformed data returns a bounded status instead
# of crashing or emitting a partial result.
def decode(raw):
    if len(raw)%4 or len(raw)<20 or raw[:4]!=b'CDP2':return None
    data=struct.unpack('<'+'I'*(len(raw)//4),raw)
    _,n,m,nr,nu=data[:5]
    if not n or not m or not nr or nr>n or nu>n or n+m+nr+nu>len(data)-5:return None
    pos=5;roots=data[pos:pos+nr];pos+=nr;uses=data[pos:pos+nu];pos+=nu
    if any(x>=n for x in roots+uses) or tuple(sorted(set(roots)))!=roots or tuple(sorted(set(uses)))!=uses:return None
    counts=data[pos:pos+n];pos+=n
    if sum(counts)!=m:return None
    owners=[i for i,count in enumerate(counts) for _ in range(count)]
    rows=[]
    for owner in owners:
        if pos==len(data):return None
        count=data[pos];pos+=1
        if count>(len(data)-pos)//2:return None
        req=[]
        for _ in range(count):
            if pos+2>len(data):return None
            s,k=data[pos:pos+2];pos+=2
            if s>=n or k>len(data)-pos:return None
            good=list(data[pos:pos+k]);pos+=k
            if any(j>=m or owners[j]!=s for j in good) or sorted(set(good))!=good:return None
            req.append((s,good))
        rows.append((owner,req))
    if pos!=len(data):return None
    return n,sum(1<<s for s in roots),rows,sum(1<<s for s in uses)
fuzz=random.Random(38219);fuzz_invalid=fuzz_valid=0
for i in range(300):
    raw=bytearray(data)
    for _ in range(fuzz.randrange(1,5)):
        if fuzz.randrange(4)==0:
            raw[fuzz.randrange(len(raw)):]=b''
            if not raw:break
        else:
            j=fuzz.randrange(len(raw));raw[j]^=1<<fuzz.randrange(8)
    parsed=decode(bytes(raw));status,ans=raw_run(bytes(raw))
    if parsed is None:
        fuzz_invalid+=1;assert (status,ans)==(1,b''),raw.hex()
    else:
        fuzz_valid+=1;n,roots,rows,uses=parsed
        solutions=oracle(n,roots,rows,uses)
        if solutions:
            assert status==0 and len(ans)==1+4*n and ans[:1]==b'\xa7'
            assert struct.unpack('<'+'I'*n,ans[1:]) in solutions
        else:assert (status,ans)==(2,b'')
r=random.Random(990021);yes=no=0
for _ in range(400):
    n=r.randint(1,5);owners=[s for s in range(n) for _ in range(r.randint(1,3))]
    rows=[]
    for owner in owners:
        req=[]
        for s in range(n):
            if r.random()<0.26: req.append((s,[i for i,o in enumerate(owners) if o==s and r.random()<0.65]))
        rows.append((owner,req))
    roots=r.randint(1,(1<<n)-1);uses=0 if r.random()<0.6 else r.randint(0,(1<<n)-1)
    answers=oracle(n,roots,rows,uses)
    status,out=run(n,roots,rows,uses)
    if answers:yes+=1;assert status==0 and out in answers,(rows,status,out,answers)
    else:no+=1;assert (status,out)==(2,()),(rows,status,out)
budget=[(s,[(s,[30,31])] if s==15 else []) for s in range(16) for _ in range(2)]
assert run(16,65535,budget)==(3,())
large=[]
for n in (17,49,256,1024,4096):
    chain=[(i,[(i+1,[i+1])] if i+1<n else []) for i in range(n)]
    start=time.monotonic();assert run(n,1,chain,1<<(n-1))==(0,tuple(range(n)))
    elapsed=round(time.monotonic()-start,5)
    chain[-1]=(n-1,[(0,[0])])
    assert run(n,1,chain)==(2,())
    large.append({'slots':n,'chain_and_cycle':True,'seconds':elapsed})
# Wide alternative range, with selection index beyond the historical byte span.
n=2;m=4097;rows=[(0,[(1,[4096])])]+[(1,[]) for _ in range(4096)]
assert run(n,1,rows)==(0,(0,4096))
# Reconvergent graph of 1024 slots and >4000 edges verifies exact closure.
n=1024;rows=[(i,[(j,[j]) for j in (i+1,i+2,i+5,i+17) if j<n]) for i in range(n)]
assert run(n,1,rows)==(0,tuple(range(n)))
edges=sum(len(req) for _,req in rows)
# More than 16 slots, version conflict and rollback with deep dependency closure.
n=1024;rows=[(0,[(1,[2])]),(0,[(1,[2])])]+[(i,[(i+1,[i+2])] if i+1<n else []) for i in range(1,n)]
# First choice has cyclic terminal dependency constraint; it can never win.
rows[0]=(0,[(1,[2]),(0,[0])])
assert run(n,1,rows)==(0,tuple([1,*range(2,n+1)]))
result={'oracle_cases':400,'satisfiable':yes,'unsatisfiable':no,'invalid_frames':len(bad),'fuzz_invalid':fuzz_invalid,'fuzz_valid':fuzz_valid,'legacy_differential':bool(a.legacy_reference),'reference_differential':reference is not None,'direct_large':large,'max_candidate_index':4096,'reconvergent_edges':edges,'deep_backtracking':True,'budget_refused':True}
if a.receipt:
    import json;a.receipt.write_text(json.dumps(result,indent=2)+'\n')
print(result,flush=True)
