# SPDX-License-Identifier: MIT
import hashlib, pathlib as P, struct, subprocess as S, tempfile
r=P.Path.cwd(); f=P.Path(__file__).resolve().parent
tool=r/'native-toolchain/experimental/win64/cao-coff-build-locked.exe'
env={'PATH':'/nonexistent'}
abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
def sha(x):return hashlib.sha256(x).hexdigest().encode()
def records(src,obj):
    ah=sha(abi)
    return [src,b'CAO-SOURCE-BIND 1 '+sha(src)+b'\nimport cao-winpair 1.0.0\nbind winpair.sum -\n',abi,b'CAO-NATIVE-LOCK\t1\tcao-winpair\t1.0.0\t'+ah+b'\n',b'CAO-STATIC-OBJECT\t1\tcao-winpair\t1.0.0\t'+ah+b'\t'+sha(obj)+b'\n',obj]
def frame(parts):return b'CWB3'+struct.pack('<5I',*[len(x) for x in parts[:-1]])+b''.join(parts)
obj=(f/'provider-multi-ro.obj').read_bytes()
with tempfile.TemporaryDirectory() as tmp:
    p=P.Path(tmp); h=p/'h'; e=p/'e'
    S.run(['cc','-O2','-fPIE','-pie',str(f/'pe-abi-harness.c'),'-o',str(h)],check=True)
    S.run([r/'bootstrap/linux-x64/cao',r/'source/runtime/win64-coff-build-locked.cao',e],check=True,env=env)
    assert S.check_output([e],env=env)==tool.read_bytes()
    def run(exe,data=b''):return S.run([h,exe],input=data,stdout=S.PIPE,env=env)
    for stem,want in [('source-small',32),('source-wide',51)]:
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
    for data in [obj,b'CWB2',frame(good)[:-1],frame(good)+b'\0',frame(records(good[0],obj[:-1]))]:
        out=run(tool,data);assert out.returncode==1 and not out.stdout
    print('11 malformed/mismatched records rejected without output')
