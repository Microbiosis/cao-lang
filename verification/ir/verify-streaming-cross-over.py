#!/usr/bin/env python3
"""The v3 plan accepts an over-budget, fully cancelling source on every target."""
import argparse,json,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--qemu-dir',type=Path,required=True);p.add_argument('--pe-runner',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args()
t=Path(__file__).resolve().parents[2]/'native-toolchain';q=a.qemu_dir.resolve()
cmds={'linux-x64':[t/'linux-x64/native-source-plan'],'linux-arm64':[q/'qemu-aarch64',t/'linux-arm64/native-source-plan'],'linux-riscv64':[q/'qemu-riscv64',t/'linux-riscv64/native-source-plan'],'win64-abi':[a.pe_runner.resolve(),t/'win64/native-source-plan.exe']}
raw=('曹草'*262160).encode();frame=b'\3\0\0'+raw+b'\xff';j={}
for name,cmd in cmds.items():
 start=time.monotonic()
 result=subprocess.run(cmd,input=frame,env={'PATH':'/nonexistent'},capture_output=True,timeout=1200)
 assert result.returncode==0 and result.stdout==b'\xa4\xa7'
 j[name]={'source_bytes':len(raw),'expanded_primitives':4194560,'frame_hex':result.stdout.hex(),'seconds':time.monotonic()-start};print(name,j[name],flush=True)
 a.receipt.write_text(json.dumps(j,indent=2)+'\n')
