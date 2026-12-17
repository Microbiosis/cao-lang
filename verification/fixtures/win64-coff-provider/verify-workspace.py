# SPDX-License-Identifier: MIT
"""Verify one-command Win64 author/link via Windows or the limited Linux ABI harness."""
import hashlib
import os
import shutil
from pathlib import Path
import struct
import subprocess as sp
import tempfile

here = Path(__file__).resolve().parent
sdk = here.parents[2]
native = os.name == 'nt'
env = {'PATH': ''}
if native and 'SystemRoot' in os.environ:
    env['SystemRoot'] = os.environ['SystemRoot']
abi = b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
obj = (here / 'provider-multi-ro.obj').read_bytes()

def digest(data):
    return hashlib.sha256(data).hexdigest()

def invoke(argv, data=b'', code=0):
    r = sp.run(argv, input=data, capture_output=True, env=env, timeout=120)
    assert (r.returncode != 0 if code is None else r.returncode == code), (argv,r.returncode,r.stderr)
    return r.stdout

with tempfile.TemporaryDirectory(prefix='cao workspace ') as tmp:
    root = Path(tmp)
    harness = root / 'win64 abi runner'
    if not native:
        sp.run(['cc','-O2','-fPIE','-pie',here/'pe-abi-harness.c','-o',harness], check=True)
    caolib = sdk / ('win64/caolib.exe' if native else 'linux-x64/caolib')
    runner = [] if native else [harness]
    extra = [] if native else ['--runner',harness]
    author = sdk / 'native-toolchain/experimental/win64/cao-coff-lock-author.exe'
    builder = author.with_name('cao-coff-build-stdlib.exe')
    abi_path = root / 'provider.abi'
    abi_path.write_bytes(abi)
    obj_path = root / 'provider.obj'
    obj_path.write_bytes(obj)
    reg = root / 'registry'
    package = reg / 'application'
    fragments = package / 'fragments'
    fragments.mkdir(parents=True)
    license = (sdk/'LICENSE').read_bytes()
    (package/'LICENSE').write_bytes(license)
    (reg/'cao.registry').write_bytes(b'CAO-REGISTRY\t1\npackage\tapplication\t1.0.0\tapplication\n')
    workspace=root/'app.workspace'
    workspace.write_bytes(b'CAO-WORKSPACE\t1\nrequire\tapplication\t1.0.0\nuse\tapplication\tfragment\tsetup\nuse\tapplication\tfragment\tcall\n')
    lock=root/'app.resolved'
    def setup(src):
        entries = src.splitlines(keepends=True)
        parts = (b''.join(entries[:-1]), entries[-1])
        manifest = f'CAO-PACKAGE\t1\npackage\tapplication\t1.0.0\nlicense\t{digest(license)}\n'
        for name, data in zip(('setup','call'),parts):
            (fragments/(name+'.cao')).write_bytes(data)
            manifest += f'file\tfragment\t{name}\t{digest(data)}\n'
        (package/'cao.package').write_bytes(manifest.encode())
        lock.unlink(missing_ok=True)
        invoke([caolib,'deps-lock',reg,workspace,lock])
    def command(out, descriptor=abi_path, provider=obj_path):
        return [caolib,'deps-exe',reg,workspace,lock,sdk,out,'--win64-author',descriptor,provider,*extra]
    def lock_frame(src, coff):
        frame = b'CWA1' + struct.pack('<II',len(src),len(abi)) + src + abi + coff
        return invoke([*runner,author],frame)
    def baseline(src, coff):
        return invoke([*runner,builder],lock_frame(src,coff))
    replay_sdk=root/'read only replay SDK'
    relative=builder.relative_to(sdk)
    (replay_sdk/relative.parent).mkdir(parents=True)
    shutil.copy2(builder,replay_sdk/relative)
    # Author not even present in this SDK; locked replay cannot re-author.
    frame_path=root/'pinned.cwb3'
    def replay(out, frame=frame_path):
        return [caolib,'deps-exe',reg,workspace,lock,replay_sdk,out,'--win64-locked',frame,*extra]
    def refuse(out, cmd=None):
        invoke(cmd or command(out),code=None)
        assert not out.exists()
        assert not list(root.glob('.caolib-win-*'))
    for name, code in [('stdlib-carry',19),('stdlib-overflow',6),('stdlib-small',32)]:
        src = (here/(name+'.cao')).read_bytes().replace(b'\r\n',b'\n')
        setup(src)
        out = root / (name+'.exe')
        locked = lock.read_bytes()
        invoke(command(out))
        frame = lock_frame(src,obj)
        frame_path.write_bytes(frame)
        replayed=root/(name+'-replayed.exe')
        invoke(replay(replayed))
        assert out.read_bytes()==replayed.read_bytes()==baseline(src,obj)
        assert frame_path.read_bytes()==frame
        invoke([*runner,replayed],code=code)
        assert lock.read_bytes()==locked
        invoke([*runner,out],code=code)
        print(name, code, digest(out.read_bytes()))
    good=out.read_bytes()
    invoke(command(out),code=None)
    assert out.read_bytes()==good
    case = root/'negative.exe'
    if not native:
        refuse(case,command(case)[:-2])
    bad_abi = root/'bad.abi'
    bad_abi.write_bytes(abi.replace(b'u32',b'u16'))
    refuse(case, command(case,bad_abi))
    obj_path.write_bytes(obj[:-1])
    refuse(case)
    obj_path.write_bytes(b'\x7fELF'+obj[4:])
    refuse(case)
    obj_path.write_bytes(obj)
    lock.write_bytes(locked+b'\n')
    refuse(case)
    lock.write_bytes(locked)
    chunk=fragments/'call.cao'
    actual=chunk.read_bytes()
    chunk.write_bytes(actual+b'\n')
    refuse(case)
    chunk.write_bytes(actual)
    changed = bytearray(obj)
    changed[struct.unpack_from('<I',changed,80)[0]] += 1
    # A well-formed, independently locked frame for another application
    # must fail even though the native builder accepts it on its own.
    badframe=root/'bad.cwb3'
    other=lock_frame((here/'stdlib-carry.cao').read_bytes().replace(b'\r\n',b'\n'),obj)
    assert invoke([*runner,builder],other)[:2]==b'MZ'
    badframe.write_bytes(other)
    refuse(case,replay(case,badframe))
    frame_path.write_bytes(frame)
    invoke(replay(replayed),code=None)
    assert replayed.read_bytes()==good
    stale=bytearray(frame)
    stale[-len(obj):]=changed
    badframe.write_bytes(stale)
    refuse(case,replay(case,badframe))
    wrong_abi=bytearray(frame)
    abi_offset=24+sum(struct.unpack_from('<II',frame,4))
    wrong_abi[abi_offset]^=1
    badframe.write_bytes(wrong_abi)
    refuse(case,replay(case,badframe))
    for blob in (frame[:23],frame[:-len(obj)],b'CWA1'+frame[4:],
                 frame[:4]+b'\xff'*4+frame[8:]):
        badframe.write_bytes(blob)
        refuse(case,replay(case,badframe))
    lock.write_bytes(locked+b'\n')
    refuse(case,replay(case))
    lock.write_bytes(locked)
    assert frame_path.read_bytes()==frame
    obj_path.write_bytes(changed)
    out=root/'new-provider.exe'
    invoke(command(out))
    assert out.read_bytes() != good and out.read_bytes()==baseline(src,changed)
    invoke([*runner,out],code=33)
    assert lock.read_bytes()==locked and not list(root.glob('.caolib-win-*'))
    revised_frame=lock_frame(src,changed)
    new_frame=root/'revised.cwb3'
    new_frame.write_bytes(revised_frame)
    revised_replay=root/'revised-replay.exe'
    invoke(replay(revised_replay,new_frame))
    assert revised_replay.read_bytes()==out.read_bytes()
    invoke([*runner,revised_replay],code=33)
    assert new_frame.read_bytes()==revised_frame
    print('strict locked replay: missing author OK; wrong source, stale object/ABI, malformed frames and stale resolution refused')
    print('fresh provider returns 33;',  'real Windows' if native else 'Linux-hosted Win64 ABI harness, not Windows OS')
