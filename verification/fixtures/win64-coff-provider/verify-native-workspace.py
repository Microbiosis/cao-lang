#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Real fixed-ABI Win64 file driver: lock author, direct build, reviewed replay.
The Linux route maps the known PE fixture, not an OS acceptance test."""
import os
import struct
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import subprocess as sp
import tempfile

here=Path(__file__).resolve().parent
repo=here.parents[2]
dist=repo/'native-toolchain/experimental/win64'
native=os.name=='nt'
env={'PATH':''}
if native:
    for k in ('SystemRoot','WINDIR','TEMP','TMP'):
        if k in os.environ:env[k]=os.environ[k]
sdk=Path(os.environ.get('CAO_WIN64_TEST_SDK',str(repo))).resolve()
tools=sdk/'native-toolchain/experimental/win64'
tool=tools/'cao-coff-workspace.exe'
author=tools/'cao-coff-lock-author.exe'
linker=tools/'cao-coff-build-stdlib.exe'
abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
with tempfile.TemporaryDirectory(prefix='Cao native workspace ') as temp:
    d=Path(temp).resolve()
    runner=[]
    if not native:
        h=d/'harness'
        sp.run(['cc','-O2','-fPIE','-pie',here/'pe-abi-harness.c','-o',h],check=True)
        runner=[h]
    def run(exe,*args,data=b''):
        if native:
            # Match the production ordinary-file frame handle, not pipe EOF.
            with tempfile.TemporaryFile() as stream:
                stream.write(data)
                stream.seek(0)
                return sp.run([*runner,exe,*args],stdin=stream,env=env,capture_output=True,timeout=60)
        return sp.run([*runner,exe,*args],input=data,env=env,capture_output=True,timeout=60)
    def invoke(*args,ok=True):
        p=run(tool,*args)
        assert (p.returncode==0)==ok and p.stdout==b'',(args,p.returncode,p.stderr)
    a=d/'contract.abi';a.write_bytes(abi)
    provider=(here/'provider-multi-ro.obj').read_bytes()
    o=d/'provider.obj';o.write_bytes(provider)
    cases=[('stdlib-small',32),('stdlib-carry',19),('stdlib-overflow',6)]
    for stem,want in cases:
        source=here/(stem+'.cao');lock=d/(stem+'.cwb3');app=d/(stem+'.exe')
        fresh=b'CWA1'+struct.pack('<II',source.stat().st_size,len(abi))+source.read_bytes()+abi+provider
        old_lock=run(author,data=fresh)
        assert old_lock.returncode==0
        old_app=run(linker,data=old_lock.stdout)
        assert old_app.returncode==0
        invoke('--fresh',source,a,o,lock,app)
        assert lock.read_bytes()==old_lock.stdout and app.read_bytes()==old_app.stdout
        assert run(app).returncode==want
        replay=d/(stem+' replay.exe'); reviewed=d/(stem+' reviewed.exe')
        invoke('--replay',lock,replay);invoke('--reviewed',source,a,o,lock,reviewed)
        assert app.read_bytes()==replay.read_bytes()==reviewed.read_bytes()
        assert run(replay).returncode==run(reviewed).returncode==want
        print(stem,want,sha256(app.read_bytes()).hexdigest(),flush=True)
    source=here/'stdlib-small.cao';lock=d/'stdlib-small.cwb3';old=lock.read_bytes()
    modified=bytearray(provider);modified[struct.unpack_from('<I',modified,80)[0]]+=1
    o.write_bytes(modified)
    missing=d/'missing';bad_lock=d/'rejected.cwb3';bad_app=d/'rejected.exe'
    def refuse(*args):
        invoke(*args,ok=False);assert not bad_lock.exists() and not bad_app.exists()
    refuse('--reviewed',source,a,o,lock,bad_app)
    new_lock=d/'revised.cwb3';new_app=d/'revised.exe'
    invoke('--fresh',source,a,o,new_lock,new_app);assert run(new_app).returncode==33
    assert lock.read_bytes()==old
    frozen=d/'frozen.exe';invoke('--replay',lock,frozen);assert run(frozen).returncode==32
    for data in [provider[:-1],provider+b'\0',b'\x7fELF'+provider[4:]]:
        o.write_bytes(data);refuse('--fresh',source,a,o,bad_lock,bad_app)
    o.write_bytes(provider)
    a.write_bytes(abi.replace(b'u32',b'u16'));refuse('--fresh',source,a,o,bad_lock,bad_app)
    a.write_bytes(abi)
    badsrc=d/'bad.cao';badsrc.write_text('bad')
    refuse('--fresh',badsrc,a,o,bad_lock,bad_app)
    refuse('--reviewed',here/'stdlib-carry.cao',a,o,lock,bad_app)
    refuse('--fresh',missing,a,o,bad_lock,bad_app)
    corrupt=d/'corrupt.cwb3'
    for data in [old[:-1],old+b'\0',b'wrong'+old[5:],old[:70]+bytes([old[70]^1])+old[71:]]:
        corrupt.write_bytes(data);refuse('--replay',corrupt,bad_app)
    occupied=d/'occupied';occupied.write_bytes(b'protected')
    refuse('--fresh',source,a,o,occupied,bad_app)
    refuse('--fresh',source,a,o,bad_lock,occupied)
    assert occupied.read_bytes()==b'protected'
    refuse('--replay',lock,occupied)
    refuse('--fresh',source,a,o,bad_app,bad_app)
    refuse('--fresh',source,a,o,missing/'lock',bad_app)
    refuse('--fresh',source,a,o,bad_lock,missing/'app')
    race_lock=d/'race.cwb3';race_app=d/'race.exe'
    def attempt(_):return run(tool,'--fresh',source,a,o,race_lock,race_app).returncode
    with ThreadPoolExecutor(2) as pool: results=list(pool.map(attempt,range(2)))
    assert sorted(results)==[0,1]
    assert race_lock.read_bytes()==old and race_app.read_bytes()==(d/'stdlib-small.exe').read_bytes()
    print('native file entry fresh/reviewed/replay; provider 32 -> 33; 18 refusals; concurrent writers one winner',flush=True)
    print('Windows OS' if native else 'Linux Win64 ABI fixture; not Windows OS',flush=True)
