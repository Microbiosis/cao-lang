#!/usr/bin/env python3
"""Independent framed input negatives, no final executable on malformed input."""
import argparse,hashlib,json,pathlib,struct,subprocess
p=argparse.ArgumentParser();p.add_argument('--public',type=pathlib.Path,required=True);p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args()
root=pathlib.Path(__file__).resolve().parents[2];d=a.output.resolve();d.mkdir(parents=True,exist_ok=True)
cli=root/'native-toolchain/experimental/linux-x64';env={'PATH':'/nonexistent'}
# Recover the already-verified provider bytes and normalized binding rows
# from a generated fixture. This is testing the finalizer contract, not
# replacing the real relocation or lock-verification path.
b=(a.public/'provider-0-loop0').read_bytes();slot=b.index(b'CAOIMGLX64V4::::')
used,code,nb,np=struct.unpack_from('<4I',b,slot+16)
table=bytearray(b[slot+32+code:slot+used])
off,entry,_,_=struct.unpack_from('<IIHH',table,108+96)
provider=b[slot+off:slot+32+code]
struct.pack_into('<II',table,108+96,0,0)
src=a.public/'provider-0-loop0.cao';count=d/'count';count.write_bytes(struct.pack('<H',nb)+b'\xa3')
q=subprocess.run([cli/'cao-lower-x64',root/'native-toolchain/linux-x64',src,count],env=env,capture_output=True,check=True)
app=q.stdout[:-1];header=b'CAOBLD1\0'+struct.pack('<IIIHBB',len(app),len(provider),entry-off,nb,np,1)
raw=header+app+provider
tab=bytes(table)+b'\xa8'
def replace(data,off,fmt,v):
    b=bytearray(data);struct.pack_into(fmt,b,off,v);return bytes(b)
rows=[]
for name,frame,rows_data,ok in (
    ('valid',raw,tab,True),
    ('truncated',raw[:-1],tab,False),
    ('trailing',raw+b'\0',tab,False),
    ('u32_code',replace(raw,8,'<I',0xffffffff),tab,False),
    ('u32_provider',replace(raw,12,'<I',0xffffffff),tab,False),
    ('entry_past_provider',replace(raw,16,'<I',len(provider)),tab,False),
    ('zero_binding',replace(raw,20,'<H',0),tab,False),
    ('binding_513',replace(raw,20,'<H',513),tab,False),
    ('provider_index',replace(raw,23,'<B',np),tab,False),
    ('truncated_table',raw,tab[:-1],False),
    ('invalid_table_seal',raw,tab[:-1]+b'\xa7',False),
    ('provider_position_unsealed',raw,replace(tab,108+96,'<I',1),False),
    ('invalid_machine_entry',raw[:24]+b'\0'+raw[25:],tab,False),
):
    f=d/'frame';f.write_bytes(frame);t=d/'table';t.write_bytes(rows_data);out=d/name
    r=subprocess.run([cli/'cao-finalize-image',cli/'cao-image-seed',f,t,out],env=env,capture_output=True,timeout=20)
    assert (r.returncode==0)==ok and out.exists()==ok,(name,r.returncode,r.stderr)
    rows.append({'name':name,'accepted':ok,'published':out.exists()})
(d/'receipt.json').write_text(json.dumps({'schema':'cao-dynamic-image-negative-v1','cases':rows},indent=2)+'\n')
print('validated',len(rows),'frame cases')
