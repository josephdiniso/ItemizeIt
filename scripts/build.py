"""Build a native x86_64 app and its download archive."""
import platform
import subprocess
import sys
import tarfile
from pathlib import Path


def main():
    if sys.platform not in ("linux", "darwin") or platform.machine() != "x86_64":
        raise SystemExit("Build on x86_64 Linux or Intel macOS.")
    root = Path(__file__).resolve().parent.parent
    subprocess.run(
        [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
         str(root / "packaging" / "ItemizeIt.spec")],
        cwd=root, check=True,
    )
    dist = root / "dist"
    if sys.platform == "darwin":
        archive = dist / "ItemizeIt-macos-x86_64.zip"
        subprocess.run(["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent",
                        str(dist / "ItemizeIt.app"), str(archive)], check=True)
    else:
        archive = dist / "ItemizeIt-linux-x86_64.tar.gz"
        with tarfile.open(archive, "w:gz") as output:
            output.add(dist / "ItemizeIt", arcname="ItemizeIt")
    print(f"Built {archive}")


if __name__ == "__main__":
    main()
