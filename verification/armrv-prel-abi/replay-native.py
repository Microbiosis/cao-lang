import concurrent.futures as cf, hashlib, os, pathlib, subprocess, sys, time
root=pathlib.Path(__file__).resolve().parent
work=root/'fixtures'
qdir=pathlib.Path(os.environ.get('QEMU_BIN_DIR','/usr/bin'))
expected={'arm64':'8cf82bef488c3700a39cc8cd0bc0c932e2e0e032d497afd1f230e2402c76c861','riscv64':'f6adbafb8eaaac3a357929c379a0c434215f13a5b85b5d94266714a03b4650ba'}
q={'arm64':qdir/'qemu-aarch64','riscv64':qdir/'qemu-riscv64'}
env={'PATH':'/nonexistent'}
deltas=dict(zip(['草·','草艹','曹·','操·','曹草','操草'],[1,-1,10,-10,16,-16]))
def digest(b): return hashlib.sha256(b).hexdigest()
def sharded(arch):
    src=''.join((work/f'linux-{arch}-prel-compose.cao').read_text().split())
    tokens=[src[i:i+2] for i in range(0,len(src),2)]
    chunks=[]; curr=0; buf=[]; count=0
    for t in tokens:
        buf.append(t)
        if t=='·艹':
            count+=1
            if count % 400==0:
                chunks.append(buf); buf=['曹草']*(curr//16)+['草·']*(curr%16)
        else: curr=(curr+deltas[t])%256
    if count%400: chunks.append(buf)
    return chunks
def compile_unit(arch, job, source):
    folder=root/'built'; folder.mkdir(exist_ok=True)
    out=folder/f'{arch}-{job}.emitter'
    log=folder/f'{arch}-{job}.log'
    seed=pathlib.Path(os.environ.get('CAO_SDK_ROOT',root.parent.parent))/f'bootstrap/linux-{arch}/cao'
    before=time.monotonic()
    with log.open('w') as err:
        subprocess.run([q[arch],seed,source,out],env=env,stdout=err,stderr=err,check=True)
    r=subprocess.run([q[arch],out],env=env,stdout=subprocess.PIPE,check=True)
    print(f'{arch} {job}: {len(r.stdout)} bytes in {time.monotonic()-before:.1f}s',flush=True)
    return r.stdout
def run(arch, mode):
    folder=root/'built'; folder.mkdir(exist_ok=True)
    if mode=='whole':
        data=compile_unit(arch,'whole',work/f'linux-{arch}-prel-compose.cao')
    else:
        chunks=sharded(arch); args=[]
        for i,c in enumerate(chunks):
            src=folder/f'{arch}-{i}.cao'
            src.write_text(''.join(c))
            args.append((arch,i,src))
        with cf.ThreadPoolExecutor(int(os.environ.get('CAO_REPLAY_JOBS','3'))) as pool: data=b''.join(pool.map(lambda t:compile_unit(*t),args))
    actual=digest(data)
    assert actual==expected[arch],(actual,expected[arch])
    out=work/f'linux-{arch}.composer'
    tmp=out.with_suffix('.'+mode+'.tmp')
    tmp.write_bytes(data);tmp.chmod(0o755);os.replace(tmp,out)
    print(f'{arch} {mode} compiler replay exact composer SHA256: {actual}',flush=True)
if __name__=='__main__': run(*sys.argv[1:])
