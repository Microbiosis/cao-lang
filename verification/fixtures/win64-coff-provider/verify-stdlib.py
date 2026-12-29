# SPDX-License-Identifier: MIT
import hashlib, pathlib as P, struct, subprocess as S, tempfile
r=P.Path.cwd(); f=P.Path(__file__).resolve().parent
tool=r/'native-toolchain/experimental/win64/cao-coff-build-stdlib.exe'
env={'PATH':'/nonexistent'}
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
    S.run([h,tool.with_name('cao-sdk-rebuild.exe'),'--emit-native',r/'source/runtime/win64-coff-build-stdlib.cao',e],check=True,env=env)
    assert e.read_bytes()==tool.read_bytes()
    def run(exe,data=b''):return S.run([h,exe],input=data,stdout=S.PIPE,env=env)
    for stem,want in [('stdlib-small',32),('stdlib-carry',19),('stdlib-overflow',6)]:
        good=records((f/(stem+'.cao')).read_bytes(),obj)
        out=run(tool,frame(good))
        assert out.returncode==0 and out.stdout[:2]==b'MZ',(stem,out.returncode)
        app=p/(stem+'.exe');app.write_bytes(out.stdout)
        assert run(app).returncode==want
        print(stem,want,sha(out.stdout).decode())
    changed=[good[0]+b'\n',good[1].replace(b'.sum',b'.bad'),good[2].replace(b'u32',b'u16'),good[3].replace(b'1.0.0',b'1.0.1'),good[4].replace(b'1.0.0',b'1.0.1'),(f/'provider-ro.obj').read_bytes()]
    for i, val in enumerate(changed):
        bad=good.copy();bad[i]=val
        out=run(tool,frame(bad))
        assert out.returncode==1 and not out.stdout,(i,out.returncode,len(out.stdout))
    for data in [obj,b'CWB2',frame(records('曹操艹草艹艹曹操'.encode(),obj)),frame(records('曹操'.encode(),obj)),frame(good)[:-1],frame(good)+b'\0',frame(records(good[0],obj[:-1]))]:
        out=run(tool,data);assert out.returncode==1 and not out.stdout
    for stem,want in [('stdlib-small',bytes.fromhex('00001300')),('stdlib-carry',bytes.fromhex('00000501')),('stdlib-overflow',bytes.fromhex('0600ffff'))]:
        src=(f/(stem+'.cao')).read_text().rstrip()
        assert src.endswith('曹操曹操')
        src=src[:-2]+ '·艹艹草·艹艹草·艹艹草·艹'
        ca=p/(stem+'-linux.cao'); bi=p/(stem+'-linux.bind'); exe=p/(stem+'-linux')
        ca.write_bytes(src.encode())
        bi.write_bytes(b'CAO-SOURCE-BIND 1 '+sha(ca.read_bytes())+b'\nimport cao-unified 0.4.0\nbind number.uadd -\n')
        S.run([r/'native-toolchain/experimental/linux-x64/cao-bound-schedule','--native-bound',r,exe,ca,bi],check=True,env=env)
        assert S.check_output([exe],env=env)==want
        print('Linux public number.uadd trace',stem,want.hex())
    print('13 malformed/mismatched records rejected without output')
