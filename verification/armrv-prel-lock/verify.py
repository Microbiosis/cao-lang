# SPDX-License-Identifier: MIT
import argparse, hashlib, os, pathlib as P, struct, subprocess as S, tempfile
root=P.Path(__file__).resolve().parents[2]
parser=argparse.ArgumentParser(description='Execute and verify the CPL1 gate with target QEMU')
parser.add_argument('--rebuilt', type=P.Path, help='test exact executables from replay-native.py instead of distribution')
args=parser.parse_args()
qbase=P.Path(os.environ.get('QEMU_BIN_DIR','/usr/bin'))
env={'PATH':'/nonexistent'}
def frame(obj,machine,expected=None):
    h=expected or hashlib.sha256(obj).hexdigest().encode()
    return struct.pack('<4sII',b'CPL1',machine,len(obj))+h+obj
with tempfile.TemporaryDirectory() as d:
    p=P.Path(d)
    for arch,isa,stem,machine in [('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)]:
        q=qbase/f'qemu-{isa}'
        distributed=root/f'native-toolchain/experimental/linux-{arch}/cao-prel-compose-locked'
        f=distributed if args.rebuilt is None else args.rebuilt.resolve()/f'{arch}-cao-prel-compose-locked'
        if f.read_bytes()!=distributed.read_bytes():
            raise RuntimeError(f'{arch}: not the distribution-equivalent gate')
        old=root/f'verification/armrv-prel-abi/native-replay/linux-{arch}.composer'
        fixtures=root/'verification/armrv-prel-abi/fixtures'
        obj=(fixtures/f'{stem}-abi-call.o').read_bytes()
        def invoke(packet): return S.run([q,f],input=packet,capture_output=True,env=env)
        expected=S.check_output([q,old],input=obj,env=env)
        mint=S.run([q,f,'--author'],input=obj,capture_output=True,env=env)
        assert mint.returncode==0 and mint.stdout==frame(obj,machine),(arch,mint.returncode,mint.stderr)
        out=invoke(mint.stdout)
        assert not out.returncode and out.stdout==expected and out.stdout[-1:]==b'\xa8',(arch,out.returncode,out.stderr)
        app=p/f'{arch}.elf';app.write_bytes(out.stdout[:-1]);app.chmod(0o700)
        assert S.run([q,app],env=env).returncode==42
        stale=bytearray(obj); stale[-1]^=1
        good=frame(obj,machine)
        failures=[obj,good+b'X',good[:-1],good[:12],frame(bytes(stale),machine,hashlib.sha256(obj).hexdigest().encode()),frame(obj,243 if machine==183 else 183),frame(b'X'+obj[1:],machine),frame(obj,machine,b'Z'*64)]
        sh=struct.unpack_from('<Q',obj,40)[0]
        count=struct.unpack_from('<H',obj,60)[0]
        secs=[struct.unpack_from('<IIQQQQIIQQ',obj,sh+64*i) for i in range(count)]
        text=next(i for i,t in enumerate(secs) if t[1]==1 and t[2]==6 and t[5])
        rel=next(t[4] for t in secs if t[1]==4 and t[7]==text)
        wrong=bytearray(obj);struct.pack_into('<I',wrong,rel+8,0)
        accepted_header_only=S.run([q,f,'--author'],input=wrong,capture_output=True,env=env)
        assert accepted_header_only.returncode==0
        failures.append(accepted_header_only.stdout)
        # Exercise every possible tail length around SHA-256 padding boundaries.
        # This tests the author separately: ELF linkability is not implied by CPL1.
        for extra in range(128):
            padded=obj+bytes((7*i+extra)%256 for i in range(extra))
            r=S.run([q,f,'--author'],input=padded,capture_output=True,env=env)
            assert r.returncode==0 and r.stdout==frame(padded,machine),(arch,extra)
        for i,bad in enumerate(failures):
            r=invoke(bad)
            assert r.returncode==1 and not r.stdout,(arch,i,r.returncode,r.stderr)
        for bad in [b'',obj[:63],b'MZ'+obj[2:],obj[:18]+bytes([243 if machine==183 else 183])+obj[19:]]:
            r=S.run([q,f,'--author'],input=bad,capture_output=True,env=env)
            assert r.returncode==1 and not r.stdout
        print(arch,'authored and locked exact object and ran ABI exit 42, identical to native composer;',len(failures)+4,'rejected without output; 128 SHA-256 length cases; tool sha',hashlib.sha256(f.read_bytes()).hexdigest())
