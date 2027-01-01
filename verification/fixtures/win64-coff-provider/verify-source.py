# SPDX-License-Identifier: MIT
# Assembly fixture/test harness; not a Windows OS claim.
import hashlib, pathlib as P, struct, subprocess as S, tempfile
r=P.Path.cwd(); f=P.Path(__file__).resolve().parent
tool=r/'native-toolchain/experimental/win64/cao-coff-build.exe'
env={'PATH':'/nonexistent'}
obj=(f/'provider-multi-ro.obj').read_bytes()
def frame(code,profile=1,obj=obj): return struct.pack('<4sII',b'CWB2',len(code),profile)+code+obj
with tempfile.TemporaryDirectory() as tmp:
    p=P.Path(tmp); h=p/'h'; emitter=p/'emit'
    S.run(['cc','-O2','-fPIE','-pie',str(f/'pe-abi-harness.c'),'-o',str(h)],check=True)
    S.run([h,tool.parent/'cao-sdk-rebuild.exe','--emit-native',r/'source/runtime/win64-coff-build.cao',emitter],check=True,env=env)
    assert emitter.read_bytes()==tool.read_bytes()
    def run(exe,b=b''):
        return S.run([h,exe],input=b,stdout=S.PIPE,env=env,check=False)
    built=[]
    for stem,want in [('source-small',32),('source-wide',51)]:
        code=(f/(stem+'.cao')).read_bytes()
        res=run(tool,frame(code))
        assert res.returncode==0 and res.stdout[:2]==b'MZ',(stem,res.returncode)
        app=p/(stem+'.exe');app.write_bytes(res.stdout)
        assert (ret:=run(app).returncode)==want,(stem,ret,want)
        built.append(res.stdout)
        print(stem,want,hashlib.sha256(res.stdout).hexdigest())
    assert built[0]!=built[1]
    good=(f/'source-small.cao').read_bytes()
    negatives=[
        frame(b''), frame(good,2), frame(good,obj=b'MZ'), frame(good[:-4]),
        frame(good+'曹操'.encode()), frame('艹艹曹操'.encode()),
        frame('艹草艹草艹草艹草曹操'.encode()),
        frame('草·曹操'.encode()), frame(good[:2]+b' '+good[2:]),
        frame(b'\xef\xbb\xbf'+good), frame('？草曹操？？'.encode()),
        frame(good,obj=obj[:-1]),
    ]
    for i,x in enumerate(negatives):
        res=run(tool,x)
        assert res.returncode==1 and not res.stdout,(i,res.returncode,len(res.stdout))
    print('Rejected',len(negatives),'invalid source/frame/object cases without output')
