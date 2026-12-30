#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Pair/address ordering and raw slot occupancy of the actual native linker."""
import argparse,hashlib,json,struct,subprocess as sp,tempfile,sys,random,statistics,time,os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'armrv-dynamic-tables'))
from fixtures import root,fix,assemble,sections,counts
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('--clang',type=Path,required=True);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args();assert __debug__
env={'PATH':'/nonexistent'};abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n';h=lambda b:hashlib.sha256(b).hexdigest()

def provider(d,isa,n,shared=False,ptrs=False):
    arm=isa=='aarch64';head='.text\n.p2align 2\n.globl provider\n.type provider,%function\nprovider:\n';prefix='' if arm else '.option norelax\n.option norvc\n'
    text=prefix+head+'.type wide_data_0,%object\n'
    if ptrs:
        # Data occupancy stress: a single named cell has N independent
        # pointer relocations, all pointing to the same imported symbol.
        if arm:text+='adrp x9,wide_ptrs\nadd x9,x9,:lo12:wide_ptrs\nmov w10,#'+str(n)+'\n1: ldr x11,[x9],#8\nldr w11,[x11]\nadd w0,w0,w11\nsubs w10,w10,#1\nb.ne 1b\n'
        else:text+='.Lp: auipc t0,%pcrel_hi(wide_ptrs)\naddi t0,t0,%pcrel_lo(.Lp)\nli t1,'+str(n)+'\n1: ld t2,0(t0)\nlwu t2,0(t2)\nadd a0,a0,t2\naddi t0,t0,8\naddi t1,t1,-1\nbnez t1,-20\n'
        text+='ret\n.size provider,.-provider\n.section .rodata,"a",@progbits\n.p2align 3\n.globl wide_ptrs\n.type wide_ptrs,%object\nwide_ptrs:\n.rept '+str(n)+'\n.quad wide_data_0\n.endr\n.size wide_ptrs,.-wide_ptrs\n'
    else:
        if shared:text+='adrp x9,wide_data_0\n' if arm else '.Lhi: auipc t0,%pcrel_hi(wide_data_0)\n'
        for i in range(n):
            if arm:
                if not shared:text+='adrp x9,wide_data_0\n'
                text+='ldr w10,[x9,:lo12:wide_data_0]\nadd w0,w0,w10\n'
            else:
                label='.Lhi' if shared else f'.Lh{i}'
                if not shared:text+=f'{label}: auipc t0,%pcrel_hi(wide_data_0)\n'
                text+=f'lw t1,%pcrel_lo({label})(t0)\nadd a0,a0,t1\n'
        text+='ret\n.size provider,.-provider\n'
    src=d/'provider.S';obj=d/'provider.o';src.write_text(text)
    flags=[] if arm else ['-march=rv64im','-mabi=lp64']
    sp.run([a.clang,f'--target={isa}-linux-gnu',*flags,'-c',src,'-o',obj],check=True,capture_output=True)
    return obj.read_bytes()

def shuffled(raw,seed):
    out=bytearray(raw);rng=random.Random(seed)
    for sec in sections(raw):
        if sec[1]!=4 or not sec[5]:continue
        rows=[raw[i:i+24] for i in range(sec[4],sec[4]+sec[5],24)]
        assert all(struct.unpack_from('<I',r,8)[0]!=51 for r in rows)
        rng.shuffle(rows);out[sec[4]:sec[4]+sec[5]]=b''.join(rows)
    return bytes(out)

def verify(spec):
    t,isa,tag,m=spec;q=a.qemu.resolve()/('qemu-'+isa);new=root/f'native-toolchain/experimental/linux-{t}/cao-prel-link-trio';old=a.baseline.resolve()/f'{t}-trio'
    def run(exe,*args,data=b'',rc=0):
        r=sp.run([q,exe,*args],input=data,capture_output=True,env=env,timeout=300);assert r.returncode==rc,(t,args,r.returncode,r.stderr[:100]);assert rc==0 or not r.stdout;return r.stdout
    def lock(role,o):
        src=b'relocation-index';return struct.pack('<4sIIIII',b'CBL3',m,role,len(src),len(abi),len(o))+b''.join(h(x).encode() for x in (src,abi,o))+src+abi+o
    def auth(role,o,rc=0):
        src=b'relocation-index';req=struct.pack('<4sIII',b'CBI3',len(src),len(abi),len(o))+src+abi+o;args=('--author-'+['app','stdlib','provider'][role-1],)
        left=run(old,*args,data=req,rc=rc);right=run(new,*args,data=req,rc=rc);assert left==right
        if not rc:assert right==lock(role,o)
        return right
    app=(fix/f'{tag}-app-direct.o').read_bytes();la=auth(1,app);rows=[];samples={};negative=0
    with tempfile.TemporaryDirectory() as td:
        d=Path(td);std=assemble(a.clang,d,isa,'stdlib-wide-data',1);ls=auth(2,std);image=d/'app'
        def check(obj,n):
            payload=la+ls+auth(3,obj);before=run(old,data=payload);after=run(new,data=payload);assert before==after;image.write_bytes(after);image.chmod(0o700)
            for x,y in ((0,0),(9,10),(1000,2000)):assert run(image,data=struct.pack('<HH',x,y))==struct.pack('<H',x+y+n)
            run(image,data=struct.pack('<HH',65535,1),rc=6);return payload,h(after)
        for profile,shared,ptrs in [('independent',False,False),('shared-high',True,False),('pointers',False,True)]:
            for n in (1,64,512,2048):
                print(t,profile,n,flush=True);v=provider(d,isa,n,shared,ptrs);orig,digest=check(v,n);scrambled=shuffled(v,20261230+n);payload,got=check(scrambled,n);assert digest==got
                rows.append({'profile':profile,'count':n,'raw':counts(v),'shuffled':True,'image_sha256':got,'result_9_10':19+n})
                if n!=2048:continue
                # Duplicates and overlap under permuted order, huge or missing
                # high/low address sites, malformed data/relax rows.
                rel=next(s for s in sections(scrambled) if s[1]==4 and s[5]>=48 and (not ptrs or s[5]//24==n));off=rel[4];bad=bytearray(scrambled)
                struct.pack_into('<Q',bad,off+24,struct.unpack_from('<Q',bad,off)[0]);auth(3,bad,1);run(new,data=la+ls+lock(3,bad),rc=1);run(old,data=la+ls+lock(3,bad),rc=1);negative+=2
                bad=bytearray(scrambled);struct.pack_into('<Q',bad,off,0xfffffffffffffff8);auth(3,bad,1);negative+=1
                if ptrs:
                    bad=bytearray(scrambled);at=struct.unpack_from('<Q',bad,off)[0];struct.pack_into('<Q',bad,off+24,at+4);struct.pack_into('<I',bad,off+32,258 if isa=='aarch64' else 1);auth(3,bad,1);negative+=1
                else:
                    # Drop a high by substituting a primary low type; pairing
                    # now lacks the canonical base and must reject.
                    bad=bytearray(scrambled)
                    for i in range(rel[5]//24):
                        offi=off+24*i;ty=struct.unpack_from('<I',bad,offi+8)[0]
                        if ty==(275 if isa=='aarch64' else 23):struct.pack_into('<I',bad,offi+8,286 if isa=='aarch64' else 24);break
                    else:raise AssertionError('no high')
                    auth(3,bad,1);negative+=1
                perf={'before':[],'after':[]}
                for i in range(7):
                    for label,exe in ([('before',old),('after',new)] if i%2==0 else [('after',new),('before',old)]):
                        with tempfile.TemporaryFile() as inp,tempfile.TemporaryFile() as out,tempfile.TemporaryFile() as err:
                            inp.write(payload);inp.seek(0);start=time.monotonic_ns();proc=sp.Popen([q,exe],stdin=inp,stdout=out,stderr=err,env=env);_,st,u=os.wait4(proc.pid,0);proc.returncode=os.waitstatus_to_exitcode(st);elapsed=(time.monotonic_ns()-start)/1e6;assert proc.returncode==0;out.seek(0);assert h(out.read())==got
                        perf[label].append({'wall_ms':elapsed,'cpu_ms':(u.ru_utime+u.ru_stime)*1000,'rss_kib':u.ru_maxrss})
                samples[profile]={'payload_sha256':h(payload),'samples':perf,'median':{k:{m:statistics.median(x[m] for x in v) for m in ('wall_ms','cpu_ms','rss_kib')} for k,v in perf.items()}}
    return {'target':t,'cases':rows,'negative_checks':negative,'runtime':'matching QEMU-user','path_empty':True,'performance':samples}
with ThreadPoolExecutor(max_workers=2) as pool:rows=list(pool.map(verify,[('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)]))
a.receipt.write_text(json.dumps({'schema':'cao-armrv-reloc-site-index-v1','targets':rows},indent=2)+'\n');print(json.dumps({r['target']:{k:v['median'] for k,v in r['performance'].items()} for r in rows}),flush=True)
