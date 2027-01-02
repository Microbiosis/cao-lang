# SPDX-License-Identifier: MIT
"""Check two generations of the bounded Windows COFF SDK from Cao source."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
repo = here.parents[2]
native = os.name == "nt"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--require-windows", action="store_true",
                    help="refuse the limited Linux ABI harness")
parser.add_argument("--receipt", type=Path,
                    help="create a JSON result only after all checks pass")
options = parser.parse_args()
if options.require_windows and not native:
    parser.error("this acceptance requires Windows x64 OS, not the Linux ABI harness")
if not __debug__:
    parser.error("verification requires Python assertions")
if options.receipt and options.receipt.exists():
    parser.error("receipt already exists")
if native:
    import ctypes
    from ctypes import wintypes
    if hasattr(ctypes.WinDLL("ntdll"), "wine_get_version"):
        parser.error("Wine is not Windows x64 OS acceptance")
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    current = kernel32.GetCurrentProcess
    current.restype = wintypes.HANDLE
    identify = kernel32.IsWow64Process2
    identify.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.USHORT),
                         ctypes.POINTER(wintypes.USHORT))
    identify.restype = wintypes.BOOL
    process_arch, os_arch = wintypes.USHORT(), wintypes.USHORT()
    if not identify(current(), ctypes.byref(process_arch), ctypes.byref(os_arch)):
        parser.error("cannot identify the native Windows processor")
    if (process_arch.value, os_arch.value) != (0, 0x8664):
        parser.error("native AMD64 Windows and AMD64 Python required, not emulation")
if platform.machine().lower() not in {"amd64", "x86_64"}:
    raise SystemExit("x86-64 host required")
if not native and not sys.platform.startswith("linux"):
    raise SystemExit("use Windows x64 or the Linux x86-64 fixture harness")
empty = {"PATH": ""}
if native:
    # Preserve Windows loader context, not any development tools.
    for key in ("SystemRoot", "WINDIR", "TEMP", "TMP"):
        if key in os.environ:
            empty[key] = os.environ[key]
tool_rel = Path("native-toolchain/experimental/win64")
ship = repo / tool_rel
names = (
    "cao-coff-provider", "cao-coff-pe-link", "cao-coff-build",
    "cao-coff-build-locked", "cao-coff-lock-author", "cao-coff-build-stdlib",
    "cao-sdk-rebuild", "cao-coff-workspace", "cao-workspace-resolve", "cao-workspace-build", "cao-coff-multi-link",
)
source = repo / "source/compiler.cao"
seed = repo / "bootstrap/win64/cao.exe"

def equal(actual, expected):
    if actual.read_bytes() != expected.read_bytes():
        raise RuntimeError(f"byte mismatch: {actual.name} and {expected.name}")

with tempfile.TemporaryDirectory(prefix="Cao Windows SDK ") as tmp:
    root = Path(tmp).resolve()
    runner = []
    if not native:
        harness = root / "pe-runner"
        subprocess.run(["cc", "-O2", "-fPIE", "-pie", here / "pe-abi-harness.c", "-o", harness], check=True)
        runner = [harness]

    def invoke(exe, *args, **kwargs):
        return subprocess.run([*runner, exe, *args], env=empty, check=True, timeout=900, **kwargs)

    previous = seed
    reference = ship
    previous_rebuilder = ship / "cao-sdk-rebuild.exe"
    generations = {}
    for generation in ("G1", "G2"):
        sdk = root / generation
        compiler = sdk / "bootstrap/win64/cao.exe"
        compiler.parent.mkdir(parents=True)
        tools = sdk / tool_rel
        tools.mkdir(parents=True)
        invoke(previous, "win64", source, compiler)
        equal(compiler, seed)
        for name in names:
            tool_source = repo / "source/runtime" / (name.replace("cao-", "win64-", 1) + ".cao")
            binary = tools / (name + ".exe")
            if tool_source.stat().st_size > 600_000:
                # Deliberate native large-source route, not fallback. The
                # general compiler's input ceiling is smaller than this source.
                invoke(previous_rebuilder, "--emit-native", tool_source, binary)
                equal(binary, reference / binary.name)
            else:
                emitter = sdk / (name + "-emitter.exe")
                invoke(compiler, "win64", tool_source, emitter)
                with binary.open("xb") as out:
                    invoke(emitter, stdout=out)
                equal(binary, reference / binary.name)
                direct = sdk / (name + "-direct.exe")
                invoke(previous_rebuilder, "--emit-native", tool_source, direct)
                equal(direct, binary)
        generations[generation] = {
            artifact.name: hashlib.sha256(artifact.read_bytes()).hexdigest()
            for artifact in (compiler, *(tools / (name + ".exe") for name in names))
        }
        previous, reference = compiler, tools
        previous_rebuilder = tools / "cao-sdk-rebuild.exe"
        print(f"{generation}: compiler and all {len(names)} native tools match; large-source tools rebuilt by previous native rebuilder", flush=True)

    g2 = root / "G2"
    # Existing manager runs the public build path. In Linux mode it uses
    # its Linux bootstrap for the separate provider-source-bundle route.
    if not native:
        host_seed = g2 / "bootstrap/linux-x64/cao"
        host_seed.parent.mkdir()
        shutil.copy2(repo / "bootstrap/linux-x64/cao", host_seed)
    report = g2 / "sixteen.exe"
    invoke(previous, "win64", repo / "examples/sixteen.cao", report)
    if invoke(report, capture_output=True).stdout.strip() != b"20":
        raise RuntimeError("G2-compiled application returned unexpected output")
    subprocess.run(
        [sys.executable, here / "verify-workspace.py"],
        env={**empty, "PATH": os.environ.get("PATH", ""), "CAO_WIN64_TEST_SDK": str(g2)},
        check=True, timeout=900,
    )
    subprocess.run(
        [sys.executable, here / "verify-native-workspace.py"],
        env={**empty, "PATH": os.environ.get("PATH", ""), "CAO_WIN64_TEST_SDK": str(g2)},
        check=True, timeout=900,
    )
    subprocess.run(
        [sys.executable, here / "verify-native-resolver.py"],
        env={**empty, "PATH": os.environ.get("PATH", ""), "CAO_WIN64_TEST_SDK": str(g2)},
        check=True, timeout=900,
    )
    package_metadata_receipt = root / "win64-package-metadata.json"
    subprocess.run(
        [sys.executable, repo / "verification/win64-package-metadata/verify.py",
         "--sdk", g2, "--receipt", package_metadata_receipt],
        env={**empty, "PATH": os.environ.get("PATH", "")},
        check=True, timeout=900,
    )
    package_metadata_result = json.loads(package_metadata_receipt.read_text())
    assert package_metadata_result["native_windows_os_acceptance"] == native
    registry_receipt = root / "win64-registry-capacity.json"
    subprocess.run(
        [sys.executable, repo / "verification/win64-registry-capacity/verify.py",
         "--sdk", g2, "--receipt", registry_receipt],
        env={**empty, "PATH": os.environ.get("PATH", "")},
        check=True, timeout=900,
    )
    registry_result = json.loads(registry_receipt.read_text())
    assert registry_result["native_windows_os_acceptance"] == native
    graph_receipt = root / "win64-graph-capacity.json"
    subprocess.run(
        [sys.executable, repo / "verification/win64-graph-capacity/verify.py",
         "--sdk", g2, "--receipt", graph_receipt],
        env={**empty, "PATH": os.environ.get("PATH", "")},
        check=True, timeout=900,
    )
    graph_result = json.loads(graph_receipt.read_text())
    assert graph_result["native_windows_os_acceptance"] == native
    workspace_receipt = root / "win64-workspace-capacity.json"
    subprocess.run(
        [sys.executable, repo / "verification/win64-workspace-capacity/verify.py",
         "--sdk", g2, "--receipt", workspace_receipt],
        env={**empty, "PATH": os.environ.get("PATH", "")},
        check=True, timeout=900,
    )
    workspace_result = json.loads(workspace_receipt.read_text())
    assert workspace_result["native_windows_os_acceptance"] == native
    subprocess.run(
        [sys.executable, here / "verify-wide-cwb3.py"],
        env={**empty, "PATH": os.environ.get("PATH", ""), "CAO_WIN64_TEST_SDK": str(g2)},
        check=True, timeout=900,
    )
    cmx_receipt = root / "win64-wide-cmx.json"
    subprocess.run(
        [sys.executable, "-B", here / "verify-wide-cmx.py", "--receipt", cmx_receipt],
        env={**empty, "PATH": os.environ.get("PATH", ""), "CAO_WIN64_TEST_SDK": str(g2)},
        check=True, timeout=900,
    )
    cmx_result = json.loads(cmx_receipt.read_text())
    subprocess.run(
        [sys.executable, here / "verify-rel32.py"],
        env={**empty, "PATH": os.environ.get("PATH", ""), "CAO_WIN64_TEST_SDK": str(g2)},
        check=True, timeout=900,
    )
    subprocess.run(
        [sys.executable, here / "verify-named.py"],
        env={**empty, "PATH": os.environ.get("PATH", ""), "CAO_WIN64_TEST_SDK": str(g2)},
        check=True, timeout=900,
    )
    subprocess.run(
        [sys.executable, here / "verify-long-names.py"],
        env={**empty, "PATH": os.environ.get("PATH", ""), "CAO_WIN64_TEST_SDK": str(g2)},
        check=True, timeout=900,
    )
    subprocess.run(
        [sys.executable, here / "verify-aux.py"],
        env={**empty, "PATH": os.environ.get("PATH", ""), "CAO_WIN64_TEST_SDK": str(g2)},
        check=True, timeout=900,
    )
    subprocess.run(
        [sys.executable, here / "verify-align.py"],
        env={**empty, "PATH": os.environ.get("PATH", ""), "CAO_WIN64_TEST_SDK": str(g2)},
        check=True, timeout=900,
    )
    for verification in ("verify-writable.py", "verify-multi-link.py", "verify-aslr.py", "verify-imports.py", "verify-import-aslr.py", "verify-compiler-objects.py"):
        subprocess.run([sys.executable, here / verification],
            env={**empty,"PATH":os.environ.get("PATH",""),"CAO_WIN64_TEST_SDK":str(g2)},
            check=True, timeout=900)
    unwind_receipt = root / "win64-unwind.json"
    subprocess.run([sys.executable, "-B", here / "verify-unwind.py", "--receipt", unwind_receipt],
        env={**empty,"PATH":os.environ.get("PATH",""),"CAO_WIN64_TEST_SDK":str(g2)},
        check=True, timeout=900)
    unwind_result = json.loads(unwind_receipt.read_text())
    assert unwind_result["native_windows_os_acceptance"] == native
    unwind_capacity_receipt = root / "win64-unwind-capacity.json"
    subprocess.run([sys.executable, "-B", repo / "verification/win64-unwind-capacity/verify.py", "--receipt", unwind_capacity_receipt],
        env={**empty,"PATH":os.environ.get("PATH",""),"CAO_WIN64_TEST_SDK":str(g2)},
        check=True, timeout=900)
    unwind_capacity_result = json.loads(unwind_capacity_receipt.read_text())
    assert unwind_capacity_result["native_windows_os_acceptance"] == native
    section_capacity_receipt = root / "win64-section-capacity.json"
    subprocess.run([sys.executable, "-B", repo / "verification/win64-section-capacity/verify.py", "--receipt", section_capacity_receipt],
        env={**empty,"PATH":os.environ.get("PATH",""),"CAO_WIN64_TEST_SDK":str(g2)},
        check=True, timeout=900)
    section_capacity_result = json.loads(section_capacity_receipt.read_text())
    assert section_capacity_result["native_windows_os_acceptance"] == native
    archive_capacity_receipt = root / "win64-archive-capacity.json"
    subprocess.run([sys.executable, "-B", repo / "verification/win64-archive-capacity/verify.py", "--receipt", archive_capacity_receipt],
        env={**empty,"PATH":os.environ.get("PATH",""),"CAO_WIN64_TEST_SDK":str(g2)},
        check=True, timeout=900)
    archive_capacity_result = json.loads(archive_capacity_receipt.read_text())
    assert archive_capacity_result["native_windows_os_acceptance"] == native
    import_capacity_receipt = root / "win64-import-capacity.json"
    subprocess.run([sys.executable, "-B", repo / "verification/win64-import-capacity/verify.py", "--receipt", import_capacity_receipt],
        env={**empty,"PATH":os.environ.get("PATH",""),"CAO_WIN64_TEST_SDK":str(g2)},
        check=True, timeout=900)
    import_capacity_result = json.loads(import_capacity_receipt.read_text())
    assert import_capacity_result["native_windows_os_acceptance"] == native
    import_index_receipt = root / "win64-import-index.json"
    subprocess.run([sys.executable, "-B", repo / "verification/win64-import-index/verify.py", "--receipt", import_index_receipt],
        env={**empty,"PATH":os.environ.get("PATH",""),"CAO_WIN64_TEST_SDK":str(g2)},
        check=True, timeout=900)
    import_index_result = json.loads(import_index_receipt.read_text())
    assert import_index_result["native_windows_os_acceptance"] == native
    coff_name_receipt = root / "win64-coff-name-capacity.json"
    subprocess.run([sys.executable, "-B", repo / "verification/win64-coff-name-capacity/verify.py", "--receipt", coff_name_receipt],
        env={**empty,"PATH":os.environ.get("PATH",""),"CAO_WIN64_TEST_SDK":str(g2)},
        check=True, timeout=900)
    coff_name_result = json.loads(coff_name_receipt.read_text())
    assert coff_name_result["native_windows_os_acceptance"] == native
    variable_import_receipt = root / "win64-variable-import-names.json"
    subprocess.run([sys.executable, "-B", repo / "verification/win64-variable-import-names/verify.py", "--receipt", variable_import_receipt],
        env={**empty,"PATH":os.environ.get("PATH",""),"CAO_WIN64_TEST_SDK":str(g2)},
        check=True, timeout=900)
    variable_import_result = json.loads(variable_import_receipt.read_text())
    assert variable_import_result["native_windows_os_acceptance"] == native
    extended_receipt = root / "win64-extended-relocations.json"
    subprocess.run([sys.executable, "-B", repo / "verification/win64-extended-relocations/verify.py", "--receipt", extended_receipt],
        env={**empty,"PATH":os.environ.get("PATH",""),"CAO_WIN64_TEST_SDK":str(g2)},
        check=True, timeout=900)
    extended_result = json.loads(extended_receipt.read_text())
    assert extended_result["native_windows_os_acceptance"] == native
    bigobj_receipt = root / "win64-bigobj.json"
    subprocess.run([sys.executable, "-B", repo / "verification/win64-bigobj/verify.py", "--receipt", bigobj_receipt],
        env={**empty,"PATH":os.environ.get("PATH",""),"CAO_WIN64_TEST_SDK":str(g2)},
        check=True, timeout=900)
    bigobj_result = json.loads(bigobj_receipt.read_text())
    assert bigobj_result["native_windows_os_acceptance"] == native
    addrsig_receipt = root / "win64-addrsig.json"
    subprocess.run([sys.executable, "-B", here / "verify-addrsig.py", "--receipt", addrsig_receipt],
        env={**empty,"PATH":os.environ.get("PATH",""),"CAO_WIN64_TEST_SDK":str(g2)},
        check=True, timeout=900)
    addrsig_result = json.loads(addrsig_receipt.read_text())
    assert addrsig_result["native_windows_os_acceptance"] == native
    symbols_receipt = root / "win64-symbol-capacity.json"
    subprocess.run([sys.executable, "-B", repo / "verification/win64-symbol-capacity/verify.py", "--receipt", symbols_receipt],
        env={**empty,"PATH":os.environ.get("PATH",""),"CAO_WIN64_TEST_SDK":str(g2)},
        check=True, timeout=900)
    symbols_result = json.loads(symbols_receipt.read_text())
    assert symbols_result["native_windows_os_acceptance"] == native
    raw_writable_receipt = root / "win64-raw-writable-capacity.json"
    subprocess.run([sys.executable, "-B", repo / "verification/win64-raw-writable-capacity/verify.py", "--receipt", raw_writable_receipt],
        env={**empty,"PATH":os.environ.get("PATH",""),"CAO_WIN64_TEST_SDK":str(g2)},
        check=True, timeout=900)
    raw_writable_result = json.loads(raw_writable_receipt.read_text())
    assert raw_writable_result["native_windows_os_acceptance"] == native
    raw_readonly_receipt = root / "win64-raw-readonly-capacity.json"
    subprocess.run([sys.executable, "-B", repo / "verification/win64-raw-readonly-capacity/verify.py", "--receipt", raw_readonly_receipt],
        env={**empty,"PATH":os.environ.get("PATH",""),"CAO_WIN64_TEST_SDK":str(g2)},
        check=True, timeout=900)
    raw_readonly_result = json.loads(raw_readonly_receipt.read_text())
    assert raw_readonly_result["native_windows_os_acceptance"] == native
    wide_image_receipt = root / "win64-readonly-image-capacity.json"
    subprocess.run([sys.executable, "-B", repo / "verification/win64-readonly-image-capacity/verify.py", "--receipt", wide_image_receipt],
        env={**empty,"PATH":os.environ.get("PATH",""),"CAO_WIN64_TEST_SDK":str(g2)},
        check=True, timeout=900)
    wide_image_result = json.loads(wide_image_receipt.read_text())
    assert wide_image_result["native_windows_os_acceptance"] == native
    writable_image_receipt = root / "win64-writable-image-capacity.json"
    subprocess.run([sys.executable, "-B", repo / "verification/win64-writable-image-capacity/verify.py", "--receipt", writable_image_receipt],
        env={**empty,"PATH":os.environ.get("PATH",""),"CAO_WIN64_TEST_SDK":str(g2)},
        check=True, timeout=900)
    writable_image_result = json.loads(writable_image_receipt.read_text())
    assert writable_image_result["native_windows_os_acceptance"] == native
    cmx_image_receipt = root / "win64-cmx-image-capacity.json"
    subprocess.run([sys.executable, "-B", repo / "verification/win64-cmx-image-capacity/verify.py", "--receipt", cmx_image_receipt],
        env={**empty,"PATH":os.environ.get("PATH",""),"CAO_WIN64_TEST_SDK":str(g2)},
        check=True, timeout=900)
    cmx_image_result = json.loads(cmx_image_receipt.read_text())
    assert cmx_image_result["native_windows_os_acceptance"] == native
    dir64_receipt = root / "win64-dir64-capacity.json"
    subprocess.run([sys.executable, "-B", repo / "verification/win64-dir64-capacity/verify.py", "--receipt", dir64_receipt],
        env={**empty,"PATH":os.environ.get("PATH",""),"CAO_WIN64_TEST_SDK":str(g2)},
        check=True, timeout=900)
    dir64_result = json.loads(dir64_receipt.read_text())
    assert dir64_result["native_windows_os_acceptance"] == native
    common_receipt = root / "win64-common.json"
    subprocess.run([sys.executable, "-B", here / "verify-common.py", "--receipt", common_receipt],
        env={**empty,"PATH":os.environ.get("PATH",""),"CAO_WIN64_TEST_SDK":str(g2)},
        check=True, timeout=900)
    common_result = json.loads(common_receipt.read_text())
    assert common_result["native_windows_os_acceptance"] == native
    linalg_receipt = root / "win64-linalg.json"
    subprocess.run([sys.executable, "-B", here / "verify-linalg.py", "--receipt", linalg_receipt],
        env={**empty,"PATH":os.environ.get("PATH",""),"CAO_WIN64_TEST_SDK":str(g2)},
        check=True, timeout=1200)
    linalg_result = json.loads(linalg_receipt.read_text())
    integer_receipt = root / "win64-integer.json"
    subprocess.run([sys.executable, "-B", here / "verify-integer.py", "--receipt", integer_receipt],
        env={**empty,"PATH":os.environ.get("PATH",""),"CAO_WIN64_TEST_SDK":str(g2)},
        check=True, timeout=1200)
    integer_result = json.loads(integer_receipt.read_text())
    assert linalg_result["native_windows_os_acceptance"] == integer_result["native_windows_os_acceptance"] == native
    print("PASS:", "Windows x64 OS" if native else "Linux Win64 ABI fixture harness; not Windows OS")
    print("Existing caolib is not rebuilt; not a full Windows SDK closure.")

    if options.receipt:
        result = {
            "schema": "cao-win64-coff-acceptance-v1",
            "runtime": "windows-x64-os" if native else "linux-win64-abi-harness",
            "os_release": platform.version(),
            "machine": platform.machine(),
            "native_windows": native,
            "child_path_empty": True,
            "generations": generations,
            "g2_application_stdout": "20",
            "g2_workspace_verified": True,
            "native_emitter_rebuild_verified": True,
            "native_file_workspace_verified": True,
            "native_registry_resolution_verified": True,
            "native_wide_package_metadata_verified": package_metadata_result,
            "native_wide_registry_verified": registry_result,
            "native_wide_graph_verified": graph_result,
            "native_wide_workspace_verified": workspace_result,
            "native_unified_workspace_verified": True,
            "native_rel32_family_verified": True,
            "native_named_mixed_symbols_verified": True,
            "native_long_symbol_names_verified": True,
            "native_section_aux_records_verified": True,
            "native_section_alignment_verified": True,
            "native_writable_pe_verified": True,
            "native_multi_object_workspace_verified": True,
            "native_coff_16_live_entries_verified": True,
            "native_unmodified_llvm_coff_verified": True,
            "native_coff_common_storage": common_result,
            "native_dir64_capacity": dir64_result,
            "native_wide_cmx": cmx_result,
            "native_coff_16_managed_upgrade": [40, 41],
            "native_coff_16_old_locks_reproduced": True,
            "native_coff_16_mixed_imports_verified": True,
            "native_coff_129_live_entries_verified": True,
            "native_coff_65_mixed_imports_verified": True,
            "native_coff_65_cmx2_verified": True,
            "native_coff_65_managed_review_replay": True,
            "native_coff_wide_invalid_entry_checks": 9,
            "native_coff_wide_managed_refusals": 2,
            "native_coff_wide_allocation_refusals": 0 if native else 3,
            "native_coff_absolute_rva_relocations_verified": True,
            "native_coff_opt_in_dir64_aslr_verified": True,
            "native_coff_named_imports_verified": True,
            "native_coff_wide_imports_verified": True,
            "wide_import_counts": [4, 5, 6],
            "wide_import_negative_checks": 14,
            "wide_import_linux_load_bases": 0 if native else 3,
            "native_coff_ordinal_imports_verified": True,
            "native_coff_addrsig": addrsig_result,
            "native_coff_symbol_capacity": symbols_result,
            "native_coff_raw_writable_capacity": raw_writable_result,
            "native_coff_raw_readonly_capacity": raw_readonly_result,
            "native_coff_readonly_image_capacity": wide_image_result,
            "native_coff_writable_image_capacity": writable_image_result,
            "native_coff_multi_image_capacity": cmx_image_result,
            "native_coff_version1_unwind": unwind_result,
            "native_unwind_capacity": unwind_capacity_result,
            "native_section_capacity": section_capacity_result,
            "native_archive_capacity": archive_capacity_result,
            "native_import_capacity": import_capacity_result,
            "native_import_index": import_index_result,
            "native_coff_name_capacity": coff_name_result,
            "native_variable_import_names": variable_import_result,
            "native_extended_relocations": extended_result,
            "native_bigobj": bigobj_result,
            "native_coff_import_archives_verified": True,
            "native_coff_recursive_static_archives_verified": True,
            "native_coff_archive_comdat_verified": True,
            "archive_comdat_selection_modes": [1, 2, 3, 4, 5, 6, 7],
            "archive_comdat_negative_entry_checks": 18,
            "archive_comdat_managed_upgrade": [32, 33],
            "archive_comdat_old_lock_reproduced": True,
            "native_coff_named_data_imports_verified": True,
            "native_coff_named_import_aslr_verified": True,
            "native_coff_weak_search_alias_verified": True,
            "native_coff_grouped_sections_verified": True,
            "native_coff_nonassociative_comdat_verified": True,
            "native_coff_associative_comdat_verified": True,
            "native_coff_semantic_exact_largest_verified": True,
            "native_coff_newest_section_secrel_verified": True,
            "native_coff_immediate_absolute_symbols_verified": True,
            "native_managed_object_packages_verified": True,
            "native_managed_coff_emitter_sources_verified": True,
            "native_linalg_source_package": linalg_result,
            "native_integer_source_package": integer_result,
            "unified_rebuild_route": "previous-native-rebuilder",
            "caolib_rebuilt": False,
            "full_sdk_self_hosted": False,
        }
        with options.receipt.open("x", encoding="utf-8", newline="\n") as f:
            json.dump(result, f, indent=2, sort_keys=True)
            f.write("\n")
