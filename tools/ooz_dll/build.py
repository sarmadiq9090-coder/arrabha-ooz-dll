# SPDX-License-Identifier: GPL-3.0-or-later
"""Build Arrabha's Oodle-compatible ``oo2core_9_win64.dll`` from the open-source ooz 7.0 decompressor (owner 2026-12-10).

    python tools/ooz_dll/build.py                    # build into build/ooz_dll/, check the pinned sha256
    python tools/ooz_dll/build.py --install          # ... and put it in Arrabha's tools folder (where retoc gets it)
    python tools/ooz_dll/build.py --work DIR         # another build folder (a second build must give the same bytes)

What it does, every step checked (standard library only):

1. fetches ooz's own source files from github.com/powzix/ooz at the pinned commit (:data:`OOZ_COMMIT`, = tag ``v7.0``,
   the release ooz.exe 7.0 was built from), each one refused unless its sha256 is the pinned one. Only powzix's GPL
   decompressor files are used: ``kraken.cpp`` (with the decoders' common code and ooz's command line, renamed away
   with ``/Dmain=ooz_cli_main`` and dropped by the linker), ``lzna.cpp``, ``bitknit.cpp``, ``stdafx.h``,
   ``targetver.h``. Not the zao/ooz fork, not its compressor. The upstream files are not committed to Arrabha;
2. adds our shim (``oodle_shim.cpp`` + ``oodle_shim.def``, this folder, GPL-3.0-or-later): the four exports retoc
   0.1.5 resolves, decoding through ooz's ``Kraken_Decompress``, no compressor;
3. compiles with the pinned free Microsoft C++ Build Tools (:data:`TOOLSET`, :data:`CL_VERSION`, Windows SDK
   :data:`SDK`; refused otherwise: another compiler gives other bytes), static runtime (``/MT``: no VC++
   redistributable needed), ``/Brepro`` (no time stamps: the same inputs give the same bytes), no debug info;
4. checks the DLL: exactly the four exports, imports from ``KERNEL32.dll`` only, ooz's own loader of Epic's Oodle
   DLL (its ``--dll`` option) gone, and its sha256 against :data:`arrabha.engines.unreal.tools.OOZ_DLL` ``["exe_sha256"]``.

The built DLL is never committed and never bundled in the installer (GPL-3.0-or-later; its source = ooz at the pinned
commit + this folder). Exit 0 = built and equal to the pin; 1 = anything else (the reason is printed).
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent

OOZ_COMMIT = "05038060aa68f9187ae9923b2388ca8db40e58d1"      # powzix/ooz tag v7.0 (2019-02-13), the release's source
OOZ_URL = "https://raw.githubusercontent.com/powzix/ooz/{commit}/{name}"
# The whole source archive of that commit, for the record only (318,984,092 bytes, mostly test data; not fetched):
# https://github.com/powzix/ooz/archive/05038060aa68f9187ae9923b2388ca8db40e58d1.zip
#   sha256 a5e94369967075eab153469fbfb30b08a46e6aa055fac6ddcf6bf5b8e3cc7c97 (2026-12-10); its five files below match.
SOURCES = {
    "kraken.cpp": "20c48a30db54efa7681f8c9c674f2a16f081373872d033885a6fdf244b9cff01",
    "lzna.cpp": "8fc3fa71d814918f4a286d076c38a155ae8d93375281d796e2feba8ab866c712",
    "bitknit.cpp": "6e448d52fe485032e8b7aaf3efff2f0efd6394c776d0c6b14f91d2e1d286ed73",
    "stdafx.h": "92b798615ee1ac90ed53a2685fc62dfbe7133d5ba69e567733d8081d420cf701",
    "targetver.h": "7f988ed4cd4fe1acdede1f014931a08c508cc82f9407bc2b869ec2195c10c9c9",
}
OURS = ("oodle_shim.cpp", "oodle_shim.def")
OUT_NAME = "oo2core_9_win64.dll"                  # the one name retoc's oodle_loader loads (beside its private exe)
# The bytes every build must give (= arrabha/engines/unreal/tools.py OOZ_DLL, checked by a test): kept here too so this
# folder builds and verifies on its own (the public GPL repository arrabha-ooz-dll holds just this folder + ooz's files)
EXPECTED_SHA256 = "924a179e25f97c5aa5de710c2c3dcd39f7a6b5a2c261888cc03481e90d415739"
EXPECTED_SIZE = 167_424

TOOLSET = "14.44.35207"                           # Visual Studio 2022 Build Tools 17.14 (free), MSVC v143
CL_VERSION = "19.44.35229"
SDK = "10.0.26100.0"
CFLAGS = ["/nologo", "/c", "/O2", "/MT", "/GS", "/Gy", "/Gw", "/guard:cf", "/EHsc", "/W3", "/DNDEBUG",
          "/D_CRT_SECURE_NO_WARNINGS", "/Dmain=ooz_cli_main", "/FIsys/types.h", "/FIsys/stat.h", "/Brepro"]
# sys/stat.h: ooz's command line (unused here) calls stat(); the newer SDK headers no longer bring it in by themselves
LFLAGS = ["/nologo", "/DLL", "/MACHINE:X64", "/DEF:oodle_shim.def", f"/OUT:{OUT_NAME}", "/Brepro", "/OPT:REF",
          "/OPT:ICF", "/INCREMENTAL:NO", "/DEBUG:NONE", "/guard:cf", "/DYNAMICBASE", "/NXCOMPAT", "/HIGHENTROPYVA",
          "/MANIFEST:NO", "/NOIMPLIB", "/NOEXP"]
EXPORTS = {"OodleLZ_Decompress", "OodleLZ_Compress", "OodleLZ_GetCompressedBufferSizeNeeded",
           "OodleCore_Plugins_SetPrintf"}


class BuildError(RuntimeError):
    pass


def sha256(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def fetch_sources(dest: Path, offline: Path | None = None) -> None:
    """The pinned ooz files into ``dest`` (from ``offline``, a folder holding them, or from GitHub), sha256 checked."""
    dest.mkdir(parents=True, exist_ok=True)
    for name, want in SOURCES.items():
        p = dest / name
        if not (p.is_file() and sha256(p) == want):
            if offline is not None:
                data = (Path(offline) / name).read_bytes()
            else:
                url = OOZ_URL.format(commit=OOZ_COMMIT, name=name)
                with urllib.request.urlopen(url, timeout=60) as r:     # noqa: S310 - a fixed https URL
                    data = r.read(4 << 20)
            if hashlib.sha256(data).hexdigest() != want:
                raise BuildError(f"{name}: not the pinned ooz source (sha256 differs): refused")
            p.write_bytes(data)
    for name in OURS:
        shutil.copyfile(HERE / name, dest / name)


def msvc() -> Path:
    """The Build Tools folder holding the pinned MSVC toolset (via Microsoft's own vswhere)."""
    vswhere = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / \
        "Microsoft Visual Studio/Installer/vswhere.exe"
    if not vswhere.is_file():
        raise BuildError("Microsoft C++ Build Tools are not installed (vswhere.exe not found)")
    out = subprocess.run([str(vswhere), "-all", "-products", "*", "-requires",
                          "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
                         capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        root = Path(line.strip())
        if (root / "VC/Tools/MSVC" / TOOLSET / "bin/Hostx64/x64/cl.exe").is_file():
            return root
    raise BuildError(f"MSVC toolset {TOOLSET} not found (another toolset gives other bytes: install that one)")


def bin_dir(root: Path) -> Path:
    return root / "VC/Tools/MSVC" / TOOLSET / "bin/Hostx64/x64"


def compile_dll(src: Path, root: Path) -> Path:
    cmd = src / "build.cmd"
    files = ["kraken.cpp", "lzna.cpp", "bitknit.cpp", "oodle_shim.cpp"]
    cmd.write_text("@echo off\r\n"
                   f'set "PATH={root.parent.parent / "Installer"};%PATH%"\r\n'      # vcvarsall looks for vswhere there
                   f'call "{root / "VC/Auxiliary/Build/vcvarsall.bat"}" x64 {SDK} -vcvars_ver={TOOLSET} >nul\r\n'
                   "if errorlevel 1 exit /b 1\r\n"
                   f'if not "%WindowsSDKVersion%"=="{SDK}\\" (echo Windows SDK {SDK} not found & exit /b 1)\r\n'
                   f"cl {' '.join(CFLAGS)} {' '.join(files)}\r\n"
                   "if errorlevel 1 exit /b 1\r\n"
                   f"link {' '.join(LFLAGS)} {' '.join(Path(f).stem + '.obj' for f in files)}\r\n",
                   encoding="ascii")
    out = src / OUT_NAME
    if out.exists():
        out.unlink()
    r = subprocess.run(["cmd", "/d", "/c", str(cmd)], cwd=src, capture_output=True, text=True, errors="replace")
    if r.returncode != 0 or not out.is_file():
        raise BuildError(f"the build failed ({r.returncode}):\n{(r.stdout + r.stderr)[-3000:]}")
    return out


def check_banner(root: Path) -> None:
    r = subprocess.run([str(bin_dir(root) / "cl.exe")], capture_output=True, text=True, errors="replace")
    m = re.search(r"Version (\d+\.\d+\.\d+)", r.stdout + r.stderr)
    if not m or m.group(1) != CL_VERSION:
        raise BuildError(f"cl.exe {m.group(1) if m else '?'} is not the pinned {CL_VERSION}")


def check_dll(dll: Path, root: Path) -> None:
    """Exactly the four exports; imports only from KERNEL32.dll (no VC++ runtime); ooz's Oodle loader removed."""
    dumpbin = str(bin_dir(root) / "dumpbin.exe")
    exp = subprocess.run([dumpbin, "/nologo", "/exports", str(dll)], capture_output=True, text=True).stdout
    got = set(re.findall(r"^\s+\d+\s+[0-9A-F]+\s+[0-9A-F]{8}\s+(\S+)", exp, re.M))
    if got != EXPORTS:
        raise BuildError(f"unexpected exports: {sorted(got)}")
    imp = subprocess.run([dumpbin, "/nologo", "/imports", str(dll)], capture_output=True, text=True).stdout
    dlls = {d.upper() for d in re.findall(r"^\s{4}(\S+\.dll)\s*$", imp, re.M | re.I)}
    if dlls != {"KERNEL32.DLL"}:
        raise BuildError(f"unexpected imports: {sorted(dlls)}")
    # the static C runtime imports LoadLibraryExW / GetProcAddress for its own system DLLs; ooz's own Oodle loader
    # (LoadLibraryA of oo2core_7_win64.dll, its --dll option) must be gone (unreferenced, removed by /OPT:REF)
    if re.search(r"\bLoadLibrary[AW]\b", imp) or b"oo2core_7" in dll.read_bytes():
        raise BuildError("ooz's own Oodle DLL loader is still in the DLL: refused")


def pinned() -> str:
    """The pin: Arrabha's own (``OOZ_DLL``) inside the Arrabha repository, else :data:`EXPECTED_SHA256` (this folder
    on its own, e.g. the public source repository of the DLL); the two are kept equal by a test."""
    if (REPO / "arrabha" / "engines" / "unreal" / "tools.py").is_file():
        sys.path.insert(0, str(REPO))
        from arrabha.engines.unreal import tools as UT
        return UT.OOZ_DLL["exe_sha256"]
    return EXPECTED_SHA256


def install(dll: Path) -> Path:
    sys.path.insert(0, str(REPO))
    from arrabha.engines import exetools as X
    from arrabha.engines.unreal import tools as UT
    dest = X.exe_path(UT.OOZ_DLL)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    shutil.copyfile(dll, tmp)
    if sha256(tmp) != UT.OOZ_DLL["exe_sha256"]:
        tmp.unlink()
        raise BuildError("the copy in the tools folder differs: not installed")
    os.replace(tmp, dest)
    return dest


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--work", type=Path, default=(REPO if (REPO / "arrabha").is_dir() else HERE) / "build" / "ooz_dll")
    ap.add_argument("--sources", type=Path, help="a folder already holding the pinned ooz files (no download)")
    ap.add_argument("--install", action="store_true", help="copy the checked DLL into Arrabha's tools folder")
    a = ap.parse_args(argv)
    try:
        root = msvc()
        check_banner(root)
        src = a.work.resolve() / "src"
        fetch_sources(src, a.sources)
        dll = compile_dll(src, root)
        check_dll(dll, root)
        got, want = sha256(dll), pinned()
        print(f"{dll}\nsize {dll.stat().st_size}\nsha256 {got}")
        if got != want:
            raise BuildError(f"sha256 differs from the pinned {want}")
        print("OK: equal to the pinned sha256")
        if a.install:
            if not (REPO / "arrabha").is_dir():
                raise BuildError("--install needs the Arrabha repository (this folder alone only builds and verifies)")
            print(f"installed: {install(dll)}")
    except (BuildError, OSError, subprocess.SubprocessError) as e:
        print(f"ooz DLL build: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
