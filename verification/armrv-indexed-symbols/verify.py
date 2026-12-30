#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exact CBL3 locks and real high-count calls, pointers and address pairs."""
import argparse,hashlib,json,struct,subprocess as sp,tempfile,sys,random,statistics,time,os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'armrv-dynamic-tables'))
from fixtures import root,fix,assemble,sections,symbols,replace_reloc,rename,counts
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('--clang',type=Path,required=True);p.add_argument('--baseline',type=Path,required=True,help='directory containing exact preceding arm64-trio and riscv64-trio');p.add_argument('--receipt',type=Path,required=True);a=p.parse_args();assert __debug__
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n';env={'PATH':'/nonexistent'};h=lambda b:hashlib.sha256(b).hexdigest()
def verify(spec):
    t,isa,tag,m=spec;q=a.qemu.resolve()/('qemu-'+isa);tool=root/f'native-toolchain/experimental/linux-{t}/cao-prel-link-trio';old=a.baseline.resolve()/f'{t}-trio'
    def run(exe,*args,data=b'',rc=0):
        r=sp.run([q,exe,*args],input=data,capture_output=True,env=env,timeout=180);assert r.returncode==rc,(t,args,r.returncode,r.stderr[:200]);assert rc==0 or not r.stdout;return r.stdout
    def lock(role,o):
        src=b'table-count';return struct.pack('<4sIIIII',b'CBL3',m,role,len(src),len(abi),len(o))+b''.join(h(x).encode() for x in (src,abi,o))+src+abi+o
    def auth(role,o,rc=0,exe=tool):
        src=b'table-count';req=struct.pack('<4sIII',b'CBI3',len(src),len(abi),len(o))+src+abi+o
        out=run(exe,'--author-'+['app','stdlib','provider'][role-1],data=req,rc=rc)
        if not rc:
            assert out==lock(role,o)
            if exe==tool:assert run(old,'--author-'+['app','stdlib','provider'][role-1],data=req)==out
        elif exe==tool:run(old,'--author-'+['app','stdlib','provider'][role-1],data=req,rc=rc)
        return out
    app,std,prov=[(fix/f'{tag}-{k}.o').read_bytes() for k in ('app-direct','stdlib','provider')]
    la,ls,lp=[auth(i+1,o) for i,o in enumerate((app,std,prov))];rows=[];neg=0
    with tempfile.TemporaryDirectory() as td:
        d=Path(td);image=d/'app'
        def check(rec,bias):
            payload=b''.join(rec);out=run(tool,data=payload);assert run(old,data=payload)==out;image.write_bytes(out);image.chmod(0o700)
            for x,y in ((0,0),(9,10),(1000,2000)):assert run(image,data=struct.pack('<HH',x,y))==struct.pack('<H',x+y+bias)
            run(image,data=struct.pack('<HH',65535,1),rc=6);return h(out)
        for profile,ss,pp,name in [('named','stdlib-wide','provider-wide','wide_call_'),('pointers','stdlib-wide-data','provider-wide-pointer','wide_data_')]:
            for n in (48,49,64,65,96,97,128,256,512):
                s=assemble(a.clang,d,isa,ss,n);v=assemble(a.clang,d,isa,pp,n);slock,vlock=auth(2,s),auth(3,v);im=check((la,slock,vlock),n)
                rows.append({'profile':profile,'named_count':n,'stdlib':counts(s),'provider':counts(v),'image_sha256':im,'result_for_9_10':19+n})
                if n==512:
                    for k in (32,63,64,127,255,511):
                        bad=replace_reloc(v,name+str(k),name+'0');auth(3,bad,1);run(tool,data=la+slock+lock(3,bad),rc=1);neg+=2
                    missing=rename(v,name+'511',name+'999');run(tool,data=la+slock+auth(3,missing),rc=1);neg+=1
                    duplicate=rename(s,name+'511',name+'510');auth(2,duplicate,1);run(tool,data=la+lock(2,duplicate)+vlock,rc=1);neg+=2
                    # Same length hash tampering, malformed normalized origin and
                    # malformed RELA table length all refuse without output.
                    bad=bytearray(vlock);bad[-1]^=1;run(tool,data=la+slock+bad,rc=1);neg+=1
                    rel=next(x for x in sections(v) if x[1]==4 and x[5]>=48);bad=bytearray(v);struct.pack_into('<Q',bad,rel[4]+24,struct.unpack_from('<Q',v,rel[4])[0]);auth(3,bad,1);neg+=1
                    sh=struct.unpack_from('<Q',v,40)[0];rid=sections(v).index(rel);bad=bytearray(v);struct.pack_into('<Q',bad,sh+64*rid+32,rel[5]-1);auth(3,bad,1);neg+=1
        for n in (128,512):
            s=assemble(a.clang,d,isa,'stdlib-wide-data',n);v=assemble(a.clang,d,isa,'provider-pairs',n)
            im=check((la,auth(2,s),auth(3,v)),n);assert counts(v)['largest_rela_section']>=2*n
            rows.append({'profile':'address-pairs','named_count':n,'stdlib':counts(s),'provider':counts(v),'image_sha256':im,'result_for_9_10':19+n})
            v=assemble(a.clang,d,isa,'local',n);im=check((la,ls,auth(3,v)),n)
            rows.append({'profile':'local-calls','named_count':n,'provider':counts(v),'image_sha256':im,'result_for_9_10':19+n})
            v=assemble(a.clang,d,isa,'provider-limit',n);im=check((la,ls,auth(3,v)),n)
            rows.append({'profile':'provider-abi-calls','call_count':n,'provider':counts(v),'image_sha256':im,'result_for_9_10':19+n})
            ap=assemble(a.clang,d,isa,'app-many',n);im=check((auth(1,ap),ls,lp),23*n)
            rows.append({'profile':'app-abi-calls','call_count':n+1,'app':counts(ap),'image_sha256':im,'result_for_9_10':19+23*n})
        # Preserve symbol/relocation row order but scramble name order within
        # equal-length buckets. This exercises both directions of the index.
        n=1024;s=assemble(a.clang,d,isa,'stdlib-wide',n);v=assemble(a.clang,d,isa,'provider-wide',n)
        mapping={};rng=random.Random(1829)
        for length in (1,2,3,4):
            seq=[i for i in range(n) if len(str(i))==length];perm=seq.copy();rng.shuffle(perm);mapping.update(zip(seq,perm))
        def scramble(raw):
            sm=symbols(raw);out=bytearray(raw)
            for i,j in mapping.items():
                a='wide_call_'+str(i);b='wide_call_'+str(j);at=sm[a][1];out[at:at+len(a)]=b.encode()
            return bytes(out)
        s,v=scramble(s),scramble(v);rec=(la,auth(2,s),auth(3,v));im=check(rec,n)
        rows.append({'profile':'permuted-names','named_count':n,'stdlib':counts(s),'provider':counts(v),'image_sha256':im,'result_for_9_10':19+n})
        payload=b''.join(rec);samples={'before':[],'after':[]}
        for i in range(7):
            for label,exe in ([('before',old),('after',tool)] if i%2==0 else [('after',tool),('before',old)]):
                with tempfile.TemporaryFile() as inp,tempfile.TemporaryFile() as out,tempfile.TemporaryFile() as err:
                    inp.write(payload);inp.seek(0);start=time.monotonic_ns()
                    proc=sp.Popen([q,exe],stdin=inp,stdout=out,stderr=err,env=env);_,status,usage=os.wait4(proc.pid,0);proc.returncode=os.waitstatus_to_exitcode(status)
                    elapsed=(time.monotonic_ns()-start)/1e6
                    err.seek(0);assert proc.returncode==0,err.read()
                    out.seek(0);assert h(out.read())==im
                samples[label].append({'wall_ms':round(elapsed,3),'cpu_ms':round((usage.ru_utime+usage.ru_stime)*1000,3),'rss_kib':usage.ru_maxrss})
        perf={key:{k:statistics.median([x[k] for x in v]) for k in ('wall_ms','cpu_ms','rss_kib')} for key,v in samples.items()}
    return {'target':t,'runtime':'matching QEMU-user','cases':rows,'negative_checks':neg,'prior_all_positive_exact':True,'path_empty':True,'permuted_input_sha256':h(payload),'samples':samples,'median':perf}
with ThreadPoolExecutor(max_workers=2) as ex:rows=list(ex.map(verify,[('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)]))
a.receipt.write_text(json.dumps({'schema':'cao-armrv-indexed-symbols-v1','targets':rows},indent=2)+'\n');print(json.dumps(rows),flush=True)
