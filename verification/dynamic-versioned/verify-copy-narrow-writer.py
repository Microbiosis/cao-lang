#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise the native writer independently of object discovery/prelink claims."""
from pathlib import Path
import os,struct,subprocess,sys,tempfile
writer=Path(sys.argv[1]).resolve()
env={'PATH':'/nonexistent'}
def base(left,right):
    # MOVZX of each COPY object; each claimed field is a RIP displacement.
    code=bytearray()
    sites=[]
    for ins in (left,right):
        code+=bytes.fromhex(ins)
        sites.append(len(code))
        code+=bytes(4)
    code+=bytes.fromhex('01c789f8b83c0000000f05') # add eax to edi, exit
    marks=[]
    for i,site in enumerate(sites,1):
        at=len(code);marks.append(at)
        struct.pack_into('<i',code,site,at-site-4)
        code+=b'\x0f\x0bCAO-DYN-DATA---'+str(i).encode()+struct.pack('<Hi',1,site-at)+bytes(124)
    p=bytearray(4096)+code
    p[:16]=b'\x7fELF\x02\x01\x01'+bytes(9)
    struct.pack_into('<HHIQQQI6H',p,16,2,62,1,0x401000,64,0,0,64,56,2,0,0,0)
    struct.pack_into('<II6Q',p,64,1,5,0,0x400000,0x400000,len(p),len(p),4096)
    struct.pack_into('<II6Q',p,120,0x6474e551,6,0,0,0,0,0,16)
    return p,[4096+x for x in sites],[4096+x for x in marks]
with tempfile.TemporaryDirectory(prefix='cao-copy-writer-') as tmp:
    w=Path(tmp);source=w/'source'
    source.write_text('unsigned char one=5; unsigned short two=7;\n')
    subprocess.run(['cc','-x','c','-shared','-nostdlib','-fPIC','-Wl,-soname,libnarrow.so',source,'-o',w/'libnarrow.so'],check=True)
    def emit(raw,kinds=('copy1','copy2'),ok=True):
        (w/'base').write_bytes(raw)
        args=[writer,w/'base','--imports','libnarrow.so','one',kinds[0],'-','libnarrow.so','two',kinds[1],'-']
        r=subprocess.run(args,env=env,capture_output=True)
        assert (r.returncode==0)==ok,(kinds,r.returncode,r.stderr)
        if not ok:assert not r.stdout
        return r.stdout
    raw,sites,marks=base('0fb63d','0fb705') # movzbl to edi, movzwl to eax
    app=w/'app';app.write_bytes(emit(raw));app.chmod(0o755)
    assert subprocess.run([app],env={**env,'LD_LIBRARY_PATH':tmp}).returncode==12
    for code in ('0fb73d','0fbe3d'): # latter valid byte sign-extension; wrong declaration rejects
        x,_,_=base(code,'0fb705');emit(x,('copy1' if code=='0fb73d' else 'copy2','copy2'),False)
    for code in ('0fb605','0fbe05','8b05','480fb605','668b05'):
        # a word load cannot be replaced by byte extension or dword MOV;
        # operand-size MOV is valid word access but not COPY4.
        x,_,_=base('0fb63d',code)
        emit(x,('copy1','copy4' if code=='668b05' else 'copy2'),False)
    x=bytearray(raw);x[sites[0]]^=1;emit(x,ok=False)
    x=bytearray(raw);struct.pack_into('<H',x,marks[0]+18,0);emit(x,ok=False)
    x=bytearray(raw);struct.pack_into('<H',x,marks[0]+18,33);emit(x,ok=False)
    x=bytearray(raw);struct.pack_into('<i',x,marks[1]+20,sites[0]-marks[1]);emit(x,ok=False)
    x=bytearray(raw);x[sites[0]-1]=0x00;emit(x,ok=False)
    print('independent writer: real executable exit 12, twelve malformed/width claims refused without output')
