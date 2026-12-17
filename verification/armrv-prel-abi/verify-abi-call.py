import hashlib, os, pathlib, struct, subprocess, sys, tempfile
root = pathlib.Path(__file__).resolve().parent
fixtures=root/'fixtures'
qdir=pathlib.Path(os.environ.get('QEMU_BIN_DIR','/usr/bin'))
tool_dir=pathlib.Path(sys.argv[1]).resolve()
prefix=sys.argv[2] if len(sys.argv)>2 else ''
env={'PATH':'/nonexistent'}
targets=[
 ('arm','arm64','aarch64','8cf82bef488c3700a39cc8cd0bc0c932e2e0e032d497afd1f230e2402c76c861'),
 ('rv','riscv64','riscv64','f6adbafb8eaaac3a357929c379a0c434215f13a5b85b5d94266714a03b4650ba')]
for name, arch, emu, digest in targets:
    q=qdir/f'qemu-{emu}'; tool=tool_dir/f'{prefix}{arch}.composer'
    assert hashlib.sha256(tool.read_bytes()).hexdigest()==digest,arch
    def run(obj):
        return subprocess.run([q,tool],input=obj,env=env,capture_output=True)
    obj=(fixtures/f'{name}-abi-call.o').read_bytes()
    res=run(obj)
    assert res.returncode==0 and res.stdout[:4]==b'\x7fELF' and res.stdout[-1:]==b'\xa8',(arch,res.returncode,res.stderr)
    with tempfile.TemporaryDirectory() as tmp:
        app=pathlib.Path(tmp)/'app'
        app.write_bytes(res.stdout[:-1]); app.chmod(0o700)
        assert subprocess.run([q,app],env=env).returncode==42,arch
    section_start=struct.unpack_from('<Q',obj,40)[0]
    section_count=struct.unpack_from('<H',obj,60)[0]
    sections=[struct.unpack_from('<IIQQQQIIQQ',obj,section_start+i*64) for i in range(section_count)]
    text=next(i for i,s in enumerate(sections) if s[1]==1 and s[2]==6 and s[5])
    rela=next(s for s in sections if s[1]==4 and s[7]==text)
    symbols=sections[rela[6]][4]
    which=struct.unpack_from('<Q',obj,rela[4]+8)[0]>>32
    for shndx in [0,0xfff1]:
        invalid=bytearray(obj)
        struct.pack_into('<H',invalid,symbols+24*which+6,shndx)
        bad=run(invalid)
        assert bad.returncode==1 and not bad.stdout,(arch,shndx,bad.returncode)
    print(f'{arch}: ABI integer parameter 19, provider adds 23, observed exit 42; undefined/absolute provider rejected. ELF SHA-256 {hashlib.sha256(res.stdout[:-1]).hexdigest()}')
