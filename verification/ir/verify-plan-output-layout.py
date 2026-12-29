#!/usr/bin/env python3
"""Independent audit of zero scratch and logical block relocation."""
import argparse,hashlib,json,runpy,subprocess,sys,tempfile
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('baseline',type=Path);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args()
assert __debug__
root=Path(__file__).resolve().parents[2];base=a.baseline.resolve();gen=root/'verification/ir/build-source-ir.py'
table=root/'examples/vm/opcodes.tsv';env={'PATH':'/nonexistent'}
old_layout=(0,1,None,None,6,2,4,7,5,None,8,None,None,None,None,None)
old_tail=(3,11,9,13,12,10)
new_layout=(0,4,None,None,12,2,6,8,10,None,9,None,None,None,None,None)
new_tail=(1,7,3,13,11,5)
moved={'漕·':16,'曹曹':8,'艹草':1,'曺·':-16,'操操':-8,'艹艹':-1}
def sha(b):return hashlib.sha256(b).hexdigest()
def audit(path,layout):
    # Nonmove operation sequence is compared at *logical* coordinates,
    # including predecessor constants and the negative sign-extension cell.
    by={v:i for i,v in enumerate(layout) if v is not None}
    constants={layout[i]*4-1:(i,-1) for i in (5,6,7,8)}
    constants[layout[8]*4+3]=(8,3)
    pos=0;tokens=path.read_text().split();ops=[];moves=0
    for op in tokens:
        if op in moved:
            pos+=moved[op];moves+=1
            assert 0<=pos<56
        else:ops.append((constants.get(pos,(by[pos//4],pos%4)),op))
    return ops,{'instructions':len(tokens),'move_instructions':moves,'source_bytes':path.stat().st_size,'sha256':sha(path.read_bytes())}
with tempfile.TemporaryDirectory(prefix='cao-output-layout-') as t:
    d=Path(t);args=sys.argv
    try:
        sys.argv=[str(gen),str(table),str(d/'normal.cao'),'--plan'];state=runpy.run_path(str(gen))
    finally:sys.argv=args
    assert (d/'normal.cao').read_bytes()==(root/'source/tools/native-source-plan.cao').read_bytes()
    g=state['write'].__globals__;layout=g['layout'];weights=g['weights']
    assert layout==new_layout+(None,)*len(weights)+new_tail
    prior=old_layout+(None,)*len(weights)+old_tail
    unrelocated=d/'unrelocated.py'
    # Reproduce the same generator with only the prior physical placement.
    text=gen.read_text().replace(str(new_layout).replace(' ',''),str(old_layout).replace(' ','')).replace(str(new_tail).replace(' ',''),str(old_tail).replace(' ',''))
    assert text!=gen.read_text();unrelocated.write_text(text)
    subprocess.run([sys.executable,unrelocated,table,d/'unrelocated.cao','--plan'],check=True)
    x,old=audit(d/'unrelocated.cao',prior);y,new=audit(d/'normal.cao',layout)
    assert x==y and new['move_instructions']<old['move_instructions']
    _,old_release=audit(base/'source/tools/native-source-plan.cao',prior)
    # The diagnostic code generator is outside the formal-plan change.
    for src,out in ((gen,d/'diagnostic-new.cao'),(base/'verification/ir/build-source-ir.py',d/'diagnostic-old.cao')):
        subprocess.run([sys.executable,src,table,out],check=True)
    assert (d/'diagnostic-new.cao').read_bytes()==(d/'diagnostic-old.cao').read_bytes()
    # Independently calculate shortest moves on the actual 56-cell tape.
    n=56;dist=[[0 if i==j else 1 if abs(i-j) in (1,8,16) else n+1 for j in range(n)] for i in range(n)]
    for k in range(n):
        for i in range(n):
            for j in range(n):dist[i][j]=min(dist[i][j],dist[i][k]+dist[k][j])
    for i in range(n):
        for j in range(n):
            at=i
            for op in g['move_paths'][i][j]:
                at+=moved[op];assert 0<=at<n
            assert at==j and len(g['move_paths'][i][j])==dist[i][j]
    # Exercise actual emitted helper code for all values and lengths. Each
    # output's following zero canary is read from the same scratch cell.
    checks=0
    for part in range(4):
        g['out'].clear();g['p']=0;expected=bytearray()
        for value in range(part*64,(part+1)*64):
            g['write'](value);g['mv'](g['byte']);g['emit']('·艹');expected+=bytes([value,0]);checks+=1
            for count in (1,2,3,4,8):
                g['repeated'](value,count);g['mv'](g['byte']);g['emit']('·艹');expected+=bytes([value])*count+b'\0';checks+=1
        src=d/f'helper-{part}.cao';src.write_text('\n'.join(' '.join(g['out'][i:i+24]) for i in range(0,len(g['out']),24))+'\n')
        exe=d/f'helper-{part}'
        subprocess.run([root/'bootstrap/linux-x64/cao',src,exe],env=env,check=True)
        got=subprocess.check_output([exe],env=env);assert got==expected,(part,len(got),len(expected))
    result={'schema':'cao-plan-output-layout-v1','prior':old_release,'zero_scratch_before_layout':old,'candidate':new,'identical_nonmove_logical_operations':len(y),'tape_cells':56,'shortest_paths_checked':n*n,'constant_and_repeated_output_cases':checks,'post_output_zero_canary_checks':checks,'diagnostic_generator_unchanged':True,'runtime':'native Linux x64','path_empty':True}
    a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
