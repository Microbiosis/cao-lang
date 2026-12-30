# SPDX-License-Identifier: MIT
"""Generate independently assembled variable-count native ELF fixtures."""
from pathlib import Path
import re,subprocess as sp,struct
root=Path(__file__).resolve().parents[2];fix=root/'verification/armrv-trio/fixtures'
def assemble(clang,d,isa,profile,n,upgrade=False):
    flags=[] if isa=='aarch64' else ['-march=rv64im','-mabi=lp64']
    if profile in ('stdlib-wide','provider-wide','stdlib-wide-data','provider-wide-pointer','provider-limit','local','app-many'):
        stem={'local':'stdlib-wide','app-many':'app-direct'}.get(profile,profile)
        text=(fix/(stem+'.S')).read_text()
        text=re.sub(r'^\.irp n,.*$','.irp n,'+','.join(map(str,range(n))),text,flags=re.M)
        text=text.replace('../../../stdlib/native/armrv/number-uadd.S',str(root/'stdlib/native/armrv/number-uadd.S'))
        text=text.replace('\\n == 47','\\n == '+str(n-1))
        if profile=='local':
            # Place independent local definitions and many local call sites in
            # the same provider. No external named imports are involved.
            text=text.replace('#include "'+str(root/'stdlib/native/armrv/number-uadd.S')+'"','')
            pro=(fix/'provider-wide.S').read_text()
            pro=re.sub(r'^\.irp n,.*$','.irp n,'+','.join(map(str,range(n))),pro,flags=re.M)
            text=pro+'\n'+text
        if profile=='app-many':
            text=text.replace('    bl provider','    .rept '+str(n)+'\n    bl provider\n    .endr').replace('    jal ra,provider','    .rept '+str(n)+'\n    jal ra,provider\n    .endr')
            text=text.replace('bne a0,t0,64','bne a0,t0,'+str(64+4*(n-1))).replace('bnez a1,56','bnez a1,'+str(56+4*(n-1)))
    elif profile=='provider-pairs':
        text='.text\n.p2align 2\n.globl provider\n.type provider,%function\nprovider:\n'
        if isa=='riscv64':text='.option norelax\n.option norvc\n'+text
        for i in range(n):
            name=f'wide_data_{i}';text+=f'.type {name},%object\n'
            if isa=='aarch64':text+=f'adrp x9,{name}\nldr w10,[x9,:lo12:{name}]\nadd w0,w0,w10\n'
            else:text+=f'.Lhi{i}: auipc t0,%pcrel_hi({name})\nlw t1,%pcrel_lo(.Lhi{i})(t0)\nadd a0,a0,t1\n'
        text+='ret\n.size provider,.-provider\n'
    else:raise ValueError(profile)
    f=d/(profile+'.S');out=d/(profile+'.o');f.write_text(text)
    defs=[f'-DCAO_WIDE_COUNT={n}',f'-DCAO_CALL_COUNT={n}']+(['-DCAO_WIDE_UPGRADE=1'] if upgrade else [])
    sp.run([str(clang),f'--target={isa}-linux-gnu',*flags,*defs,'-c',f,'-o',out],check=True,capture_output=True)
    return out.read_bytes()
def sections(b):
    o=struct.unpack_from('<Q',b,40)[0];n=struct.unpack_from('<H',b,60)[0]
    return [struct.unpack_from('<IIQQQQIIQQ',b,o+64*i) for i in range(n)]
def symbols(b):
    sec=sections(b);sy=next(s for s in sec if s[1]==2);st=sec[sy[6]];rows={}
    for i in range(1,sy[5]//24):
        off=sy[4]+i*24;no=struct.unpack_from('<I',b,off)[0];name=b[st[4]+no:st[4]+st[5]].split(b'\0',1)[0].decode()
        if name:rows[name]=(i,st[4]+no)
    return rows
def replace_reloc(b,old,new):
    sy=symbols(b);before,after=sy[old][0],sy[new][0];x=bytearray(b);count=0
    for s in sections(b):
        if s[1]!=4:continue
        for i in range(s[5]//24):
            off=s[4]+24*i;info=struct.unpack_from('<Q',b,off+8)[0]
            if info>>32==before:struct.pack_into('<Q',x,off+8,after<<32|(info&0xffffffff));count+=1
    assert count>=1
    return bytes(x)
def rename(b,old,new):
    assert len(old)==len(new);at=symbols(b)[old][1];x=bytearray(b);x[at:at+len(old)]=new.encode();return bytes(x)
def counts(b):
    sec=sections(b);return {'symtab_rows':next(s[5]//24 for s in sec if s[1]==2),'total_rela_rows':sum(s[5]//24 for s in sec if s[1]==4),'largest_rela_section':max([s[5]//24 for s in sec if s[1]==4] or [0])}
