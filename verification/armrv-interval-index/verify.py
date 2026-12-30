#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exact native link differential for indexed function and data extents."""
import argparse,hashlib,json,struct,subprocess as sp,tempfile,sys,random,statistics,time,os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'armrv-dynamic-tables'))
from fixtures import root,fix,assemble,sections,symbols,counts
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('--clang',type=Path,required=True);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args();assert __debug__
env={'PATH':'/nonexistent'};abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n';h=lambda b:hashlib.sha256(b).hexdigest()
def compile_fixture(d,isa,n,profile):
    arm=isa=='aarch64';s=[] if arm else ['.option norelax','.option norvc']
    s+=['.text','.p2align 2','.globl provider','.type provider,%function','provider:']
    if profile=='functions':
        s+=['str x30,[sp,#-16]!'] if arm else ['addi sp,sp,-16','sd ra,8(sp)']
        for i in range(n):s += [('bl ' if arm else 'jal ra,')+f'fn_{i}']
        s+=['ldr x30,[sp],#16','ret'] if arm else ['ld ra,8(sp)','addi sp,sp,16','ret']
        s+=['.size provider,.-provider','.type wide_data_0,%object']
        for i in range(n):
            name=f'fn_{i}';s+=['.p2align 2',f'.globl {name}',f'.type {name},%function',name+':']
            s+=['adrp x9,wide_data_0','ldr w10,[x9,:lo12:wide_data_0]','add w0,w0,w10','ret'] if arm else [f'.Lh{i}: auipc t0,%pcrel_hi(wide_data_0)',f'lw t1,%pcrel_lo(.Lh{i})(t0)','add a0,a0,t1','ret']
            s+=[f'.size {name},.-{name}','.word 0'] # a deliberate gap between function extents
    else:
        # Two pools have the same merged relative offsets; each pointer
        # relocation belongs to a distinct named interval of eight bytes.
        s+=['.type wide_data_0,%object']
        for k in range(2):
            name=f'cell_{k}_0'
            if arm:s += [f'adrp x9,{name}',f'add x9,x9,:lo12:{name}',f'mov w10,#{n}',f'.Lloop{k}: ldr x11,[x9],#8','ldr w11,[x11]','add w0,w0,w11','subs w10,w10,#1',f'b.ne .Lloop{k}']
            else:s += [f'.Lbase{k}: auipc t0,%pcrel_hi({name})',f'addi t0,t0,%pcrel_lo(.Lbase{k})',f'li t1,{n}',f'.Lloop{k}: ld t2,0(t0)','lwu t2,0(t2)','add a0,a0,t2','addi t0,t0,8','addi t1,t1,-1','bnez t1,-20']
        s+=['ret','.size provider,.-provider']
        for k in range(2):
            s += ['.section .rodata,"a",@progbits' if k==0 else '.data','.p2align 3']
            for i in range(n):
                name=f'cell_{k}_{i}';s += [f'.globl {name}',f'.type {name},%object',name+':','.quad wide_data_0',f'.size {name},.-{name}']
    src=d/'provider.S';obj=d/'provider.o';src.write_text('\n'.join(s)+'\n')
    sp.run([a.clang,f'--target={isa}-linux-gnu',*([] if arm else ['-march=rv64im','-mabi=lp64']),'-c',src,'-o',obj],check=True,capture_output=True)
    return obj.read_bytes()
def shuffle_symbols(raw,seed):
    sec=sections(raw);sy=next(x for x in sec if x[1]==2);rng=random.Random(seed);out=bytearray(raw)
    old=list(range(sy[7],sy[5]//24));new=old.copy();rng.shuffle(new);mapping=dict(zip(new,old))
    for i,j in mapping.items():out[sy[4]+24*j:sy[4]+24*(j+1)]=raw[sy[4]+24*i:sy[4]+24*(i+1)]
    for x in sec:
        if x[1]!=4:continue
        for off in range(x[4],x[4]+x[5],24):
            i=struct.unpack_from('<I',raw,off+12)[0]
            if i in mapping:struct.pack_into('<I',out,off+12,mapping[i])
    return bytes(out)
def mutate_symbol(raw,name,field,value):
    sy=next(x for x in sections(raw) if x[1]==2);i=symbols(raw)[name][0];out=bytearray(raw);struct.pack_into('<Q',out,sy[4]+24*i+field,value);return bytes(out)
def symval(raw,name,field):
    sy=next(x for x in sections(raw) if x[1]==2);i=symbols(raw)[name][0];return struct.unpack_from('<Q',raw,sy[4]+24*i+field)[0]
def verify(spec):
    t,isa,tag,m=spec;q=a.qemu.resolve()/('qemu-'+isa);new=root/f'native-toolchain/experimental/linux-{t}/cao-prel-link-trio';old=a.baseline.resolve()/f'{t}-trio'
    def run(exe,*args,data=b'',rc=0):
        r=sp.run([q,exe,*args],input=data,capture_output=True,env=env,timeout=300);assert r.returncode==rc,(t,args,r.returncode,r.stderr[:120]);assert rc==0 or not r.stdout;return r.stdout
    def lock(role,o):
        src=b'interval-index';return struct.pack('<4sIIIII',b'CBL3',m,role,len(src),len(abi),len(o))+b''.join(h(x).encode() for x in (src,abi,o))+src+abi+o
    def auth(role,o,rc=0):
        src=b'interval-index';req=struct.pack('<4sIII',b'CBI3',len(src),len(abi),len(o))+src+abi+o;args=('--author-'+['app','stdlib','provider'][role-1],)
        x=run(old,*args,data=req,rc=rc);y=run(new,*args,data=req,rc=rc);assert x==y
        if not rc:assert y==lock(role,o)
        return y
    app=(fix/f'{tag}-app-direct.o').read_bytes();la=auth(1,app);rows=[];negative=0;perf={}
    with tempfile.TemporaryDirectory() as td:
        d=Path(td);ls=auth(2,assemble(a.clang,d,isa,'stdlib-wide-data',1));image=d/'app'
        def check(raw,bias):
            payload=la+ls+auth(3,raw);x=run(old,data=payload);y=run(new,data=payload);assert x==y;image.write_bytes(y);image.chmod(0o700)
            for x,y in ((0,0),(9,10),(1000,2000)):assert run(image,data=struct.pack('<HH',x,y))==struct.pack('<H',x+y+bias)
            run(image,data=struct.pack('<HH',65535,1),rc=6);return payload,h(image.read_bytes())
        for profile in ('functions','data-pools'):
            for n in (1,32,512,2048):
                print(t,profile,n,flush=True);raw=compile_fixture(d,isa,n,profile);bias=n if profile=='functions' else n*2
                original,digest=check(raw,bias);mix=shuffle_symbols(raw,2168+n);payload,digest2=check(mix,bias);assert digest==digest2
                rows.append({'profile':profile,'count_per_pool':n,'rows':counts(raw),'symbol_order_permuted':True,'image_sha256':digest,'result_9_10':19+bias})
                if n!=2048:continue
                names=('fn_0','fn_1') if profile=='functions' else ('cell_0_0','cell_0_1')
                left,right=names
                bads=[mutate_symbol(mix,right,8,symval(mix,left,8)),mutate_symbol(mix,left,16,symval(mix,left,16)+8)]
                if profile=='functions':
                    # Remove the last two instructions from the named extent,
                    # so a relocation pair can no longer fit completely.
                    bads+=[mutate_symbol(mix,'fn_1024',16,4),mutate_symbol(mix,'fn_1024',8,symval(mix,'provider',8))]
                else:
                    # A pointer of width eight cannot fit a four-byte cell.
                    bads+=[mutate_symbol(mix,'cell_0_1024',16,4),mutate_symbol(mix,'cell_1_1024',16,4)]
                for bad in bads:
                    auth(3,bad,1);run(old,data=la+ls+lock(3,bad),rc=1);run(new,data=la+ls+lock(3,bad),rc=1);negative+=2
                samples={'before':[],'after':[]}
                for i in range(7):
                    for label,exe in ([('before',old),('after',new)] if i%2==0 else [('after',new),('before',old)]):
                        with tempfile.TemporaryFile() as inp,tempfile.TemporaryFile() as out,tempfile.TemporaryFile() as err:
                            inp.write(payload);inp.seek(0);start=time.monotonic_ns();proc=sp.Popen([q,exe],stdin=inp,stdout=out,stderr=err,env=env);_,st,u=os.wait4(proc.pid,0);proc.returncode=os.waitstatus_to_exitcode(st);elapsed=(time.monotonic_ns()-start)/1e6;assert proc.returncode==0;out.seek(0);assert h(out.read())==digest
                        samples[label].append({'wall_ms':elapsed,'cpu_ms':(u.ru_utime+u.ru_stime)*1000,'rss_kib':u.ru_maxrss})
                perf[profile]={'payload_sha256':h(payload),'samples':samples,'median':{k:{m:statistics.median(x[m] for x in v) for m in ('wall_ms','cpu_ms','rss_kib')} for k,v in samples.items()}}
    return {'target':t,'cases':rows,'negative_checks':negative,'runtime':'matching QEMU-user','path_empty':True,'performance':perf}
with ThreadPoolExecutor(max_workers=2) as pool:rows=list(pool.map(verify,[('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)]))
a.receipt.write_text(json.dumps({'schema':'cao-armrv-interval-index-v1','targets':rows},indent=2)+'\n');print(json.dumps({r['target']:{k:v['median'] for k,v in r['performance'].items()} for r in rows}),flush=True)
