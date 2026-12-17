# SPDX-License-Identifier: MIT
# The development harness below is not the Windows OS or a build dependency.
import os, pathlib as P, struct, subprocess as S, tempfile
root=P.Path.cwd()
stems={'provider':42,'provider-rel32':42,'provider-ro':49,'provider-multi-ro':55}
f=P.Path(__file__).resolve().parent
n=root/'native-toolchain/experimental/win64'
env={'PATH':'/nonexistent'}
with tempfile.TemporaryDirectory() as tmp:
    p=P.Path(tmp); h=p/'harness'; e=p/'emit'
    S.run(['cc','-O2','-fPIE','-pie',str(f/'pe-abi-harness.c'),'-o',str(h)],check=True)
    S.run([str(root/'bootstrap/linux-x64/cao'),str(root/'source/runtime/win64-coff-build.cao'),str(e)],check=True,env=env)
    assert S.check_output([e],env=env)==(n/'cao-coff-build.exe').read_bytes()
    def work(exe,b=b''):
        return S.run([h,exe],input=b,stdout=S.PIPE,env=env,check=False)
    for stem,want in stems.items():
        obj=(f/(stem+'.obj')).read_bytes()
        receipt=work(n/'cao-coff-provider.exe',obj)
        old=work(n/'cao-coff-pe-link.exe',receipt.stdout)
        new=work(n/'cao-coff-build.exe',obj)
        assert receipt.returncode==old.returncode==new.returncode==0 and new.stdout==old.stdout
        app=p/(stem+'.exe');app.write_bytes(new.stdout)
        assert work(app).returncode==want
    obj=(f/'provider-multi-ro.obj').read_bytes()
    for length in range(len(obj)):
        res=work(n/'cao-coff-build.exe',obj[:length])
        assert res.returncode==1 and not res.stdout
    for wrong in [b'',b'\x7fELF'+obj[4:],obj+b'\0']:
        res=work(n/'cao-coff-build.exe',wrong)
        assert res.returncode==1 and not res.stdout
    print(f'{len(stems)} direct generated PEs match staged path bit-for-bit and run; {len(obj)} truncations and wrong ELF/appended input rejected without output')
