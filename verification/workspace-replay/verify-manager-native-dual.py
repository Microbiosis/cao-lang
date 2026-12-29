#!/usr/bin/env python3
"""Native target decoder's complete workspace helper suite, two generations."""
import argparse,hashlib,json,shutil,subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('qemu_dir',type=Path);p.add_argument('output',type=Path)
a=p.parse_args();root=Path(__file__).resolve().parents[2];out=a.output.resolve();out.mkdir(parents=True,exist_ok=True)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
helpers=['sdk-rebuild','trio','workspace-replay','workspace-build','workspace-integrity','workspace-range','workspace-registry','workspace-solve','workspace-sdk','package-pack']
def target(arch):
    isa='aarch64' if arch=='arm64' else arch
    q=a.qemu_dir.resolve()/('qemu-'+isa)
    dist=root/'native-toolchain/experimental'/('linux-'+arch);base=root/'bootstrap'/('linux-'+arch)/'cao'
    prior=dist;gens={}
    for g in ('g1','g2'):
        d=out/arch/g;d.mkdir(parents=True)
        shutil.copy2(base,d/'compiler')
        for helper in helpers:
            name='cao-prel-link-trio' if helper=='trio' else 'cao-'+helper
            target=d/name
            subprocess.run([q,prior/'cao-sdk-rebuild','--emit-native',root/'source/runtime'/f'linux-{arch}-{helper}.cao',target],env={'PATH':'/nonexistent'},check=True,timeout=120)
            assert sha(target)==sha(dist/name),(arch,g,name)
        gens[g]={f.name:sha(f) for f in d.iterdir()}
        prior=d
    assert gens['g1']==gens['g2']
    return arch,{'generations':gens,'unchanged_compiler':sha(base),'rebuild':'target native decoder under QEMU-user, compiler inherited unchanged'}
with ThreadPoolExecutor(2) as pool:
    targets=dict(pool.map(target,('arm64','riscv64')))
(out/'receipt.json').write_text(json.dumps({'targets':targets,'physical_hardware_verified':False,'empty_path':True},indent=2)+'\n')
print('ARM64 and RISC-V64 40 helper outputs equal distributed bytes')
