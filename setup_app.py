"""One-time Windows bootstrap. No downloads during normal play."""

import hashlib
import os
import platform
import shutil
import subprocess
import sys
import urllib.request
import venv
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = ROOT / ".venv" / "Scripts" / "python.exe"
NPM = ROOT / ".tools" / "package" / "bin" / "npm-cli.js"
SF = "stockfish-windows-x86-64-universal"
SHA = "3c8bf1f9ea66a09350a40df4f632288285ac206d99f33ab5842c408fc30b48a7"


def build_frontend(install=False):
    frontend = ROOT / "frontend"
    dist = frontend / "dist" / "index.html"
    if not install and dist.is_file():
        inputs = [
            frontend / "index.html",
            frontend / "tsconfig.json",
            frontend / "package.json",
            frontend / "package-lock.json",
            *(frontend / "src").rglob("*"),
        ]
        built = dist.stat().st_mtime_ns
        if all(p.stat().st_mtime_ns <= built for p in inputs):
            return
    if shutil.which("npm.cmd"):
        npm = [shutil.which("npm.cmd")]
    elif NPM.is_file() and shutil.which("node"):
        npm = ["node", NPM]
    else:
        raise RuntimeError("Install Node.js 22.12+ with npm and reopen the terminal.")
    if install:
        subprocess.run(
            [*npm, "ci", "--no-audit", "--no-fund"], cwd=frontend, check=True
        )
    # A normal restart must work offline, including after a source-only update.
    subprocess.run([*npm, "--offline", "run", "build"], cwd=frontend, check=True)


def setup():
    os.chdir(ROOT)
    if not PY.exists():
        venv.create(ROOT / ".venv", with_pip=True)
    subprocess.run([PY, "-m", "pip", "install", "-r", "requirements.txt"], check=True)
    if (
        not os.getenv("STOCKFISH_PATH")
        and not (ROOT / "engine" / "stockfish" / (SF + ".exe")).is_file()
    ):
        if platform.machine().lower() not in ("amd64", "x86_64"):
            raise RuntimeError("Set STOCKFISH_PATH for this CPU.")
        archive = ROOT / "engine" / "download.zip"
        url = f"https://github.com/official-stockfish/Stockfish/releases/download/sf_19/{SF}.zip"
        print("Downloading Stockfish 19...", flush=True)
        # Use the Windows trust store, including intermediates managed by the OS.
        curl = shutil.which("curl.exe")
        if curl:
            subprocess.run(
                [
                    curl,
                    "--fail",
                    "--location",
                    "--silent",
                    "--show-error",
                    "--proto",
                    "=https",
                    "--retry",
                    "3",
                    "--output",
                    archive,
                    url,
                ],
                check=True,
            )
        else:
            urllib.request.urlretrieve(url, archive)
        if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA:
            raise ValueError("Unexpected Stockfish download checksum")
        with zipfile.ZipFile(archive) as z:
            z.extractall(ROOT / "engine")
        archive.unlink()
    build_frontend(install=True)
    (ROOT / ".venv" / "ready").touch()


if __name__ == "__main__":
    if sys.argv[1:] == ["--refresh"]:
        build_frontend()
    else:
        setup()
