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
repo = here.parents[2]
sdk = Path(os.environ.get("CAO_WIN64_TEST_SDK", repo)).resolve()
native = os.name == 'nt'
env = {'PATH': ''}
if native and 'SystemRoot' in os.environ:
    env['SystemRoot'] = os.environ['SystemRoot']
abi = b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
obj = (here / 'provider-multi-ro.obj').read_bytes()

def digest(data):
    return hashlib.sha256(data).hexdigest()

def provider_source(raw):
    current = 0
    lines = []
    for value in raw:
        delta = (value-current+128)%256-128
        step16, step1 = ('曹草','草·') if delta >= 0 else ('操草','草艹')
        q, r = divmod(abs(delta),16)
        lines.append(step16*q+step1*r+'·艹')
        current=value
    return ('\n'.join(lines)+'\n').encode()

def invoke(argv, data=b'', code=0):
    r = sp.run(argv, input=data, capture_output=True, env=env, timeout=120)
    assert (r.returncode != 0 if code is None else r.returncode == code), (argv,r.returncode,r.stderr)
    return r.stdout

with tempfile.TemporaryDirectory(prefix='cao workspace ') as tmp:
    root = Path(tmp)
    harness = root / 'win64 abi runner'
    if not native:
        sp.run(['cc','-O2','-fPIE','-pie',here/'pe-abi-harness.c','-o',harness], check=True)
    caolib = repo / ('win64/caolib.exe' if native else 'linux-x64/caolib')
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
    license = (repo/'LICENSE').read_bytes()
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
    def bundle_command(out, descriptor=abi_path, provider=obj_path, resolution='-'):
        return [caolib,'deps-exe',reg,workspace,resolution,sdk,out,'--win64-bundle',descriptor,provider,*extra]
    emitter_path=root/'provider emitter.cao'
    emitter_path.write_bytes(provider_source(obj))
    def source_bundle(out, emitter=emitter_path, build_sdk=sdk):
        return [caolib,'deps-exe',reg,workspace,'-',build_sdk,out,'--win64-source-bundle',abi_path,emitter,*extra]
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
        # No prior lock should be needed for a fresh bundle. Verify the
        # emitted lock against the independent two-command path.
        lock.unlink()
        bundle=root/(name+' bundle')
        invoke(bundle_command(bundle))
        assert not lock.exists()
        assert {p.name for p in bundle.iterdir()} == {'app.exe','cao.resolved','provider.cwb3'}
        assert (bundle/'cao.resolved').read_bytes()==locked
        assert (bundle/'provider.cwb3').read_bytes()==frame
        assert (bundle/'app.exe').read_bytes()==out.read_bytes()
        from_source=root/(name+' from source')
        invoke(source_bundle(from_source))
        assert {p.name:p.read_bytes() for p in from_source.iterdir()} == {p.name:p.read_bytes() for p in bundle.iterdir()}
        invoke([*runner,from_source/'app.exe'],code=code)
        invoke([*runner,bundle/'app.exe'],code=code)
        invoke([caolib,'deps-check',reg,workspace,bundle/'cao.resolved'])
        bundle_replay=root/(name+'-bundle-replay.exe')
        invoke([caolib,'deps-exe',reg,workspace,bundle/'cao.resolved',replay_sdk,bundle_replay,
                '--win64-locked',bundle/'provider.cwb3',*extra])
        assert bundle_replay.read_bytes()==out.read_bytes()
        lock.write_bytes(locked)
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
    missing_bundle=root/'must not publish'
    refuse(missing_bundle,bundle_command(missing_bundle,bad_abi))
    refuse(missing_bundle,bundle_command(missing_bundle,resolution=lock))
    keep=root/'existing empty directory'
    keep.mkdir()
    invoke(bundle_command(keep),code=None)
    assert list(keep.iterdir())==[]
    invoke(bundle_command(bundle),code=None)
    assert (bundle/'app.exe').read_bytes()==good
    assert (bundle/'cao.resolved').read_bytes()==locked
    assert (bundle/'provider.cwb3').read_bytes()==frame
    workspace_text=workspace.read_bytes()
    workspace.write_bytes(workspace_text.replace(b'1.0.0',b'9.0.0'))
    refuse(missing_bundle,bundle_command(missing_bundle))
    workspace.write_bytes(workspace_text.replace(b'WORKSPACE\t1',b'WORKSPACE\t2\nallow\twrite',1))
    strict_result = sp.run(bundle_command(missing_bundle), capture_output=True, env=env, timeout=120)
    assert strict_result.returncode and b'UncheckedNativeEffects' in strict_result.stderr, strict_result
    assert not missing_bundle.exists()
    workspace.write_bytes(workspace_text)
    obj_path.write_bytes(obj[:-1])
    refuse(case)
    refuse(missing_bundle,bundle_command(missing_bundle))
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
    revised_bundle=root/'revised bundle'
    invoke(bundle_command(revised_bundle))
    assert (revised_bundle/'provider.cwb3').read_bytes()==revised_frame
    assert (revised_bundle/'app.exe').read_bytes()==out.read_bytes()
    assert (revised_bundle/'cao.resolved').read_bytes()==locked
    race=root/'one winner'
    children=[sp.Popen(bundle_command(race),stdout=sp.PIPE,stderr=sp.PIPE,env=env) for _ in range(2)]
    for child in children:
        child.communicate(timeout=120)
    assert sum(child.returncode==0 for child in children)==1
    for name in ('cao.resolved','provider.cwb3','app.exe'):
        assert (race/name).read_bytes()==(revised_bundle/name).read_bytes()
    assert not list(root.glob('.caolib-win-*'))
    print('fresh bundle: 3 locked app replays; changed provider; wrong ABI, truncated COFF, wrong lock argument, unresolved workspace, format 2 and occupied destination refused; concurrent writers leave one complete bundle')
    emitter_path.write_bytes(provider_source(changed))
    changed_from_source=root/'changed from source'
    invoke(source_bundle(changed_from_source))
    assert {p.name:p.read_bytes() for p in changed_from_source.iterdir()} == {p.name:p.read_bytes() for p in revised_bundle.iterdir()}
    invoke([*runner,changed_from_source/'app.exe'],code=33)
    missing_seed_sdk=root/'SDK without compiler'
    needed=author.parent.relative_to(sdk)
    shutil.copytree(author.parent,missing_seed_sdk/needed)
    refuse(case,source_bundle(case,build_sdk=missing_seed_sdk))
    for invalid in (b'',provider_source(obj)+'草·'.encode(),provider_source(obj)+b'not code',
                    '草？艹？·艹'.encode(),provider_source(b'\x64\x86'+bytes(18))):
        wrong_emitter=root/'wrong.cao';wrong_emitter.write_bytes(invalid)
        refuse(case,source_bundle(case,wrong_emitter))
    source_before={p.name:p.read_bytes() for p in changed_from_source.iterdir()}
    invoke(source_bundle(changed_from_source),code=None)
    assert {p.name:p.read_bytes() for p in changed_from_source.iterdir()} == source_before
    print('source-to-COFF: three builds and revised provider matched raw-object route; six missing or invalid inputs refused')
    # The checked-in archive is generated by an independent lib.exe-compatible
    # tool with a COFF NUL-terminated extended name and a short member.
    coff_lib=root/'provider library.lib'
    raw_lib=(here/'provider-coff.lib').read_bytes()
    coff_lib.write_bytes(raw_lib)
    long_name='provider_with_a_long_name.obj'
    for name in (long_name, 'short.obj'):
        path=root/(name+'-bundle')
        invoke(bundle_command(path,provider=f'ar:{coff_lib}:{name}'))
        assert {p.name:p.read_bytes() for p in path.iterdir()} == {
            p.name:p.read_bytes() for p in bundle.iterdir()}
        invoke([*runner,path/'app.exe'],code=32)
    from_lib=root/'direct archive build.exe'
    invoke(command(from_lib,provider=f'ar:{coff_lib}:{long_name}'))
    assert from_lib.read_bytes()==good
    lib_replay=root/'archive replay.exe'
    invoke(replay(lib_replay,root/(long_name+'-bundle')/'provider.cwb3'))
    assert lib_replay.read_bytes()==good
    # Change the name reference, not the COFF bytes. A mid-name pointer is
    # not a legitimate table reference even if the remaining suffix matches.
    cursor=8
    while cursor<len(raw_lib):
        size=int(raw_lib[cursor+48:cursor+58])
        end=cursor+60+size+(size%2)
        if raw_lib[cursor:cursor+16].rstrip()==b'/0':
            break
        cursor=end
    else:
        raise AssertionError('COFF fixture missing long-name member')
    bad_lib=root/'bad.lib'
    for data in (raw_lib[:-1], b'!<thin>\n'+raw_lib[8:],
                 raw_lib+raw_lib[cursor:end],
                 raw_lib[:cursor+1]+b'1'+raw_lib[cursor+2:]):
        bad_lib.write_bytes(data)
        refuse(case,bundle_command(case,provider=f'ar:{bad_lib}:{long_name}'))
    for name in ('missing.obj','../short.obj'):
        refuse(case,bundle_command(case,provider=f'ar:{coff_lib}:{name}'))
    print('COFF .lib: long and short names, direct build and locked replay pass; six bad selections refused')
    print('fresh provider returns 33;',  'real Windows' if native else 'Linux-hosted Win64 ABI harness, not Windows OS')
