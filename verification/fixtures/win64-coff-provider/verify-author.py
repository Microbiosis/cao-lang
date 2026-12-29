# SPDX-License-Identifier: MIT
import hashlib, pathlib as P, struct, subprocess as S, tempfile
r=P.Path.cwd(); f=P.Path(__file__).resolve().parent
tool=r/'native-toolchain/experimental/win64/cao-coff-build-stdlib.exe'
env={'PATH':'/nonexistent'}
author=tool.with_name('cao-coff-lock-author.exe')
def fresh_input(src, obj, descriptor=None):
    d=abi if descriptor is None else descriptor
    return b'CWA1'+struct.pack('<II',len(src),len(d))+src+d+obj
abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
def sha(x):return hashlib.sha256(x).hexdigest().encode()
def records(src,obj):
    ah=sha(abi)
    return [src,b'CAO-SOURCE-BIND 1 '+sha(src)+b'\nimport cao-unified 0.4.0\nimport cao-winpair 1.0.0\nbind number.uadd -\nbind winpair.sum -\n',abi,b'CAO-NATIVE-LOCK\t1\tcao-winpair\t1.0.0\t'+ah+b'\n',b'CAO-STATIC-OBJECT\t1\tcao-winpair\t1.0.0\t'+ah+b'\t'+sha(obj)+b'\n',obj]
def frame(parts):return b'CWB3'+struct.pack('<5I',*[len(x) for x in parts[:-1]])+b''.join(parts)
obj=(f/'provider-multi-ro.obj').read_bytes()
with tempfile.TemporaryDirectory() as tmp:
    p=P.Path(tmp); h=p/'h'; e=p/'e'
    S.run(['cc','-O2','-fPIE','-pie',str(f/'pe-abi-harness.c'),'-o',str(h)],check=True)
    S.run([h,tool.with_name('cao-sdk-rebuild.exe'),'--emit-native',r/'source/runtime/win64-coff-lock-author.cao',e],check=True,env=env)
    assert e.read_bytes()==author.read_bytes()
    def run(exe,data=b''):return S.run([h,exe],input=data,stdout=S.PIPE,env=env)
    for stem,want in [('stdlib-small',32),('stdlib-carry',19),('stdlib-overflow',6)]:
        good=records((f/(stem+'.cao')).read_bytes(),obj)
        authored=run(author,fresh_input(good[0],obj))
        assert authored.returncode==0 and authored.stdout==frame(good)
        out=run(tool,authored.stdout)
        assert out.returncode==0 and out.stdout[:2]==b'MZ',(stem,out.returncode)
        app=p/(stem+'.exe');app.write_bytes(out.stdout)
        assert run(app).returncode==want
        print(stem,want,sha(out.stdout).decode())
    src=good[0]
    for bad in [obj, frame(good), fresh_input(src,obj[:-1]), fresh_input(src,obj+b'\0'),
                fresh_input(src,obj,abi.replace(b'u32',b'u16')), fresh_input(b'bad',obj)]:
        out=run(author,bad)
        assert out.returncode==1 and not out.stdout
    changed=bytearray(obj)
    offset=struct.unpack_from('<I',changed,80)[0]
    changed[offset]+=1
    fresh=run(author,fresh_input((f/'stdlib-small.cao').read_bytes(),changed))
    assert fresh.returncode==0 and fresh.stdout==frame(records((f/'stdlib-small.cao').read_bytes(),changed))
    app=p/'changed.exe'
    written=run(tool,fresh.stdout)
    assert not written.returncode
    app.write_bytes(written.stdout)
    assert run(app).returncode==33
    print('fresh modified object runs with result 33; 6 invalid author inputs rejected without bytes')
