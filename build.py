import os
import shutil
import subprocess
import sys
from pathlib import Path

# 确认打包的应用名称和入口文件名
APP_NAME = "PixivDownloaderEnhanced"
ENTRY = "pixiv_downloader_gui.py"


def main():
    # 获取脚本所在的目录，确保所有操作都在正确的项目文件夹内进行
    here = Path(__file__).resolve().parent
    os.chdir(here)  # <-- 关键：将当前工作目录切换到项目文件夹

    dist = here / "dist"
    build = here / "build"

    # 清理旧的打包文件
    for p in (dist, build):
        if p.exists():
            shutil.rmtree(p)

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--onefile",
        "--windowed",
        "--noconsole",  # 在最终版中添加 --noconsole 来隐藏后台黑窗
        "--name", APP_NAME,
        ENTRY
    ]

    print("=" * 60)
    print("将在正确的项目目录中执行以下打包命令:")
    print(" ".join(cmd))
    print("=" * 60)

    try:
        subprocess.check_call(cmd)
        exe_path = dist / (APP_NAME + (".exe" if os.name == "nt" else ""))
        print("\n" + "=" * 60)
        print(f"打包成功！可执行文件位于: {exe_path}")
        print("=" * 60)
    except subprocess.CalledProcessError as e:
        print("\n" + "!" * 60)
        print(f"打包失败，错误码: {e.returncode}")
        print("!" * 60)
    except FileNotFoundError:
        print("\n" + "!" * 60)
        print("[错误] 找不到 PyInstaller。请确保您已正确安装所有依赖库。")
        print("请尝试运行: py -m pip install -r requirements.txt")
        print("!" * 60)


if __name__ == "__main__":
    main()

