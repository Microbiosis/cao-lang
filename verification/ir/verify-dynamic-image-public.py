#!/usr/bin/env python3
"""Prove actual large application images, long branch spans and lock rejection."""
import argparse,hashlib,json,pathlib,struct,subprocess,time
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--output',type=pathlib.Path,required=True)
a=p.parse_args()
root=pathlib.Path(__file__).resolve().parents[2];d=a.output.resolve();d.mkdir(parents=True,exist_ok=True)
e=root/'examples/native';prov=e/'provider';env={'PATH':'/nonexistent'};cli=root/'native-toolchain/experimental/linux-x64'
def run(cmd,data=None):return subprocess.run(cmd,env=env,input=data,capture_output=True,timeout=180)
def sha(b):return hashlib.sha256(b).hexdigest()
rows=[]
for mode,source,bind,extra,input_data in (
    ('provider',e/'static-provider.cao',e/'ember-provider.caobind',[prov/x for x in ('ember.tsv','ember.lock','ember.o','ember-object.lock')],b'\x01'),
    ('builtin',e/'tensor-geometry.cao',e/'tensor-geometry.caobind',[],b'')):
    base=None
    for n,loop in ((0,False),(50000,False),(215000,False),(215000,True)):
        prefix='·艹'*n
        if loop:prefix='？草'+prefix+'？？'
        raw=prefix.encode()+source.read_bytes()
        label=f'{mode}-{n}-loop{int(loop)}'
        src=d/f'{label}.cao';src.write_bytes(raw);binding=d/f'{label}.caobind'
        lines=bind.read_text().splitlines();lines[0]='CAO-SOURCE-BIND 1 '+sha(raw);binding.write_text('\n'.join(lines)+'\n')
        app=d/label
        cmd=[cli/'cao-bound-schedule','--native-bound']+(['--provider-object'] if extra else [])+[root,app,src,binding]+extra
        t=time.monotonic();q=run(cmd);assert q.returncode==0,(label,q.stderr)
        q=run([app],input_data);assert q.returncode==0,(label,q.stderr,q.returncode)
        if base is None:base=q.stdout
        assert q.stdout==bytes(n if not loop else 0)+base,(label,len(q.stdout),q.stdout[-20:])
        b=app.read_bytes();slot=b.index(b'CAOIMGLX64V4::::')
        extent=struct.unpack_from('<I',b,slot+16)[0]
        assert len(b)==slot+extent==struct.unpack_from('<Q',b,96)[0]==struct.unpack_from('<Q',b,104)[0]
        if n:assert len(b)>1048576
        row={'mode':mode,'emit_count':n,'long_loop_skipped':loop,'elapsed':time.monotonic()-t,'source_bytes':len(raw),'elf_bytes':len(b),'sha256':sha(b),'output_bytes':len(q.stdout),'output_suffix':base.hex()}
        rows.append(row);print(row,flush=True)
        # Collision must not replace the output.
        q=run(cmd);assert q.returncode!=0 and sha(app.read_bytes())==row['sha256']
        if n==215000 and loop:
            # Syntactically legal change of equal size invalidates the lock.
            src.write_bytes(raw.replace('·艹'.encode(),'草·'.encode(),1));bad=d/f'{label}-bad';badcmd=list(cmd);badcmd[badcmd.index(app)]=bad
            q=run(badcmd);src.write_bytes(raw);assert q.returncode!=0 and not bad.exists()
(d/'receipt.json').write_text(json.dumps({'schema':'cao-dynamic-image-public-v1','cases':rows,'existing_output_unchanged':True,'same_length_tamper_refused':True},indent=2)+'\n')
