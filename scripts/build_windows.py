#!/usr/bin/env python3
"""Build the Windows app bundle and installer on a Windows runner.

This script is intended to be run by GitHub Actions (or by developers who
want to reproduce a CI build).  Release installers are published from the
GitHub Actions workflow, not committed to the repository.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read_version() -> str:
    namespace: dict[str, object] = {}
    source = (ROOT / "pdf_workbench" / "constants.py").read_text(encoding="utf-8")
    exec(compile(source, "constants.py", "exec"), namespace)
    return str(namespace["VERSION"])


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def find_iscc() -> Path | None:
    env = os.environ.get("ISCC")
    candidates: list[Path] = []
    if env:
        candidates.append(Path(env))

    for env_name in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        base = os.environ.get(env_name)
        if not base:
            continue
        programs = Path(base) / "Programs"
        candidates += [
            Path(base) / "Inno Setup 7" / "ISCC.exe",
            Path(base) / "Inno Setup 6" / "ISCC.exe",
            programs / "Inno Setup 7" / "ISCC.exe",
            programs / "Inno Setup 6" / "ISCC.exe",
        ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def run(cmd: list[str], **kwargs: object) -> None:
    print("+", " ".join(str(part) for part in cmd), flush=True)
    subprocess.run(cmd, check=True, cwd=ROOT, **kwargs)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--skip-installer",
        action="store_true",
        help="Only build the PyInstaller bundle (no Inno Setup installer).",
    )
    args = parser.parse_args()

    if os.name != "nt":
        raise SystemExit("build_windows.py must run on Windows.")

    version = read_version()
    env = dict(os.environ)
    env["PDF_WORKBENCH_VERSION"] = version

    run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "packaging/windows/PDFWorkbench.spec",
            "--noconfirm",
            "--clean",
            "--distpath",
            "dist/windows",
            "--workpath",
            "build/windows",
        ],
        env=env,
    )

    app_dir = ROOT / "dist" / "windows" / "PDFWorkbench"
    exe_path = app_dir / "PDFWorkbench.exe"
    if not exe_path.is_file():
        raise SystemExit(f"PyInstaller output is missing: {exe_path}")

    smoke_dir = ROOT / "build" / "smoke"
    smoke_dir.mkdir(parents=True, exist_ok=True)
    smoke_png = smoke_dir / "windows-smoke.png"
    smoke_png.unlink(missing_ok=True)
    smoke_env = dict(env, QT_QPA_PLATFORM="offscreen")
    print("+ packaged smoke test (offscreen)", flush=True)
    subprocess.run(
        [str(exe_path), "--smoke-shot", str(smoke_png)],
        check=True,
        cwd=ROOT,
        env=smoke_env,
        timeout=90,
    )
    if not smoke_png.is_file() or smoke_png.stat().st_size < 1024:
        raise SystemExit("Packaged smoke test did not produce a screenshot.")

    if args.skip_installer:
        print(f"App bundle ready: {app_dir}")
        return 0

    iscc = find_iscc()
    if iscc is None:
        raise SystemExit(
            "ISCC.exe (Inno Setup) was not found. Install Inno Setup on the "
            "runner or set the ISCC environment variable to its full path."
        )

    issuer_component = "/DMyAppVersion={}".format(version)
    run([str(iscc), "/Qp", issuer_component, "packaging/windows/PDFWorkbench.iss"])

    installer = ROOT / "dist" / "windows" / f"PDFWorkbench-{version}-win-x64-setup.exe"
    if not installer.is_file():
        raise SystemExit(f"Inno Setup output is missing: {installer}")

    digest = sha256(installer)
    checksum_file = installer.with_name(installer.name + ".sha256")
    checksum_file.write_text(f"{digest}  {installer.name}\n", encoding="utf-8")
    print(f"Installer: {installer} ({installer.stat().st_size / 1024 / 1024:.1f} MiB)")
    print(f"SHA256: {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
