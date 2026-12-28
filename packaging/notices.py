"""Gather bundled Rust crate notices from the wgpu-native build inputs."""
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tomllib
from pathlib import Path

out = Path(sys.argv[1])
version = subprocess.check_output(["pkg-config", "--modversion", "wgpu_native"], text=True).strip()
home = Path.home()
if "WGPU_LOCK" in os.environ:
    lock = Path(os.environ["WGPU_LOCK"]).read_bytes()
else:
    folder = f"wgpu-native-{version}"
    source = home / f".cache/yay/wgpu-native/{folder}.tar.gz"
    if not source.exists():
        sys.exit("Set WGPU_LOCK to the Cargo.lock used to build wgpu-native.")
    with tarfile.open(source) as archive:
        lock = archive.extractfile(f"{folder}/Cargo.lock").read()

rust = subprocess.check_output(["rustc", "--print", "sysroot"], text=True,
                               env={"RUSTUP_TOOLCHAIN": "stable", **os.environ}).strip()
shutil.copyfile(Path(rust) / "share/doc/rust/COPYRIGHT-library.html", out / "rust-library.html")
registry = Path(os.environ.get("CARGO_HOME", home / ".cargo")) / "registry/src"
members = subprocess.check_output(["ar", "t", os.environ["WGPU_ARCHIVE"]], text=True)
crates = set(re.findall(r"^(\w+)-[a-f0-9]{16}\.", members, re.M))
if "wgpu_core" not in crates:
    sys.exit("Cannot identify Rust crates in this archive.")

with (out / "dependencies.txt").open("w") as index:
    for dep in tomllib.loads(lock.decode())["package"]:
        if dep["name"].replace("-", "_") not in crates or "source" not in dep:
            continue
        key = f"{dep['name']}-{dep['version']}"
        src = next(registry.glob(f"*/{key}"), None)
        if not src:
            sys.exit(f"Missing {key} in the local Cargo source cache")
        meta = tomllib.loads((src / "Cargo.toml").read_text())["package"]
        print(key, meta.get("license", ""), meta.get("repository", ""),
              ", ".join(meta.get("authors", [])), file=index)
        for path in src.iterdir():
            if path.is_file() and path.name.lower().startswith(("license", "copying", "notice")):
                shutil.copyfile(path, out / f"{key}-{path.name}")
