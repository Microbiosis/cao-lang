# SPDX-License-Identifier: MIT
"""Independent byte-level and ABI check for the bounded ARM/RV lock path."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import struct
import subprocess
import tempfile

root=Path(__file__).resolve().parents[2]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--rebuilt', type=Path)
args=parser.parse_args()
fixtures=root/'verification/armrv-prel-abi/fixtures'
env={'PATH':'/nonexistent'}
contract=b'cao-abi-v1\nprovider(u32)->u32\n'
def request(*parts):
    return struct.pack('<4sIII',b'CBI1',*map(len,parts))+b''.join(parts)
def lock(machine,*parts):
    return (struct.pack('<4sIIII',b'CBL1',machine,*map(len,parts))
            +b''.join(sha256(x).hexdigest().encode() for x in parts)+b''.join(parts))
def flip(data,i):
    return data[:i]+bytes([data[i]^1])+data[i+1:]

for target,isa,tag,machine in [('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)]:
    qemu=Path(os.environ.get('QEMU_BIN_DIR','/usr/bin'))/f'qemu-{isa}'
    tool=root/f'native-toolchain/experimental/linux-{target}/cao-prel-compose-bound'
    if args.rebuilt:
        rebuilt=args.rebuilt/f'{target}-cao-prel-compose-bound'
        assert rebuilt.read_bytes()==tool.read_bytes()
        tool=rebuilt.resolve()
    def run(exe,data=b'',*cli):
        return subprocess.run([qemu,exe,*cli],input=data,capture_output=True,env=env,timeout=30)
    source=(fixtures/f'{tag}-abi-call.S').read_bytes()
    obj=(fixtures/f'{tag}-abi-call.o').read_bytes()
    parts=(source,contract,obj)
    good=lock(machine,*parts)
    authored=run(tool,request(*parts),'--author')
    assert (authored.returncode,authored.stdout)==(0,good),(target,authored.returncode,authored.stderr)
    assert len(set(good[i:i+64] for i in (20,84,148)))==3
    accepted=run(tool,good)
    old=root/f'verification/armrv-prel-abi/native-replay/linux-{target}.composer'
    assert accepted.returncode==0 and accepted.stdout==run(old,obj).stdout and accepted.stdout[-1:]==b'\xa8'
    with tempfile.TemporaryDirectory() as d:
        app=Path(d)/'program'
        app.write_bytes(accepted.stdout[:-1])
        app.chmod(0o700)
        assert run(app).returncode==42
    # A source-only change changes its digest, not either of the other two;
    # the source is a locked snapshot, not proof of object provenance.
    new=source+b'\n'
    fresh=run(tool,request(new,contract,obj),'--author')
    assert fresh.returncode==0 and fresh.stdout==lock(machine,new,contract,obj)
    assert fresh.stdout[84:212]==good[84:212]
    assert run(tool,fresh.stdout).stdout==accepted.stdout
    sh,=struct.unpack_from('<Q',obj,40)
    n,=struct.unpack_from('<H',obj,60)
    sections=[struct.unpack_from('<IIQQQQIIQQ',obj,sh+64*i) for i in range(n)]
    reloc=next(s[4] for s in sections if s[1]==4 and s[7]==1)
    symbols=next(s for s in sections if s[1]==2)
    symidx,=struct.unpack_from('<I',obj,reloc+12)
    sym=symbols[4]+24*symidx
    code=sections[1][4]+struct.unpack_from('<Q',obj,sym+8)[0]
    changed=bytearray(obj)
    word,=struct.unpack_from('<I',changed,code)
    inc=1<<(10 if machine==183 else 20)
    struct.pack_into('<I',changed,code,word+inc)
    changed=bytes(changed)
    changed_source=source.replace(b'23',b'24')
    assert changed_source!=source
    new_author=run(tool,request(changed_source,contract,changed),'--author')
    assert new_author.returncode==0 and new_author.stdout==lock(machine,changed_source,contract,changed)
    new_image=run(tool,new_author.stdout)
    assert new_image.returncode==0 and new_image.stdout[-1:]==b'\xa8'
    with tempfile.TemporaryDirectory() as d:
        app=Path(d)/'fresh-program'
        app.write_bytes(new_image.stdout[:-1])
        app.chmod(0o700)
        assert run(app).returncode==43
    renamed=bytearray(obj)
    strtab=sections[symbols[6]][4]
    name,=struct.unpack_from('<I',obj,sym)
    renamed[strtab+name]^=1
    badobj=[bytes(renamed),flip(obj,sym+4),flip(obj,sym+5),flip(obj,reloc+8),flip(obj,reloc+12),flip(obj,reloc+16)]
    badparts=[(source,contract,x) for x in badobj]+[(source,flip(contract,11),obj)]
    packets=[obj,good+b'x',good[:-1],good[:211],flip(good,4),flip(good,20),flip(good,84),flip(good,148),
             flip(good,212),flip(good,212+len(source)),flip(good,len(good)-1)]
    packets += [good[:-len(obj)]+changed]+[lock(machine,*p) for p in badparts]
    for i,p in enumerate(packets):
        result=run(tool,p)
        assert (result.returncode,result.stdout)==(1,b''),(target,i,result.returncode)
    for i,p in enumerate(badparts):
        result=run(tool,request(*p),'--author')
        assert (result.returncode,result.stdout)==(1,b''),(target,'author',i,result.returncode)
    print(target,'source/ABI/object locks and canonical provider binding: exit 42/43;',
          len(packets)+len(badparts),'negative cases refused; app sha',sha256(accepted.stdout[:-1]).hexdigest())
