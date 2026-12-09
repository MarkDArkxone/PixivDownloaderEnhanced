"""Build a native desktop package on the intended OS."""
import os
import subprocess
import sys
from pathlib import Path


def main():
    here = Path(__file__).resolve().parent
    name = "PixivDownloaderEnhanced"
    subprocess.run(
        [sys.executable, "-m", "PyInstaller", "--onefile", "--windowed",
         "--name", name, "--collect-data", "customtkinter", "pixiv_downloader_gui.py"],
        cwd=here, check=True,
    )
    artifact = here / "dist" / (name + (".exe" if os.name == "nt" else ""))
    if not artifact.is_file():
        raise FileNotFoundError(artifact)
    print(f"Built: {artifact}")


if __name__ == "__main__":
    main()
