\# PixivDownloaderEnhanced



这是一个使用 Python 和 CustomTkinter 制作的 Pixiv 图片下载工具，提供了图形用户界面，方便用户进行操作。



\## ✨ 主要功能



\- 通过作品 ID 或作者 ID 下载 Pixiv 图片。

\- 提供图形化界面，操作直观。

\- 支持自动登录 (需要本地 Chrome 浏览器和正确的用户数据)。

\- (可以继续添加您认为重要的其他功能)



\## ⚙️ 环境依赖



本项目依赖于以下 Python 库：



\- `requests`

\- `selenium`

\- `customtkinter`



您可以通过以下命令安装所有依赖：

```bash

pip install -r requirements.txt

```



\## 🚀 如何使用



1\.  \*\*准备 ChromeDriver\*\*:

&nbsp;   - 查看您电脑上 Chrome 浏览器的版本 (地址栏输入 `chrome://version`)。

&nbsp;   - 前往 \[ChromeDriver 官方镜像](https://googlechromelabs.github.io/chrome-for-testing/) 下载与您浏览器版本\*\*完全对应\*\*的 `chromedriver.exe`。

&nbsp;   - 将下载好的 `chromedriver.exe` 放置于本项目的根目录下。



2\.  \*\*运行程序\*\*:

&nbsp;   ```bash

&nbsp;   python pixiv\_downloader\_gui.py

&nbsp;   ```



\## 📦 如何打包



本项目提供了 `build.py` 脚本用于打包成可执行文件。



1\.  确保您已安装 `pyinstaller`:

&nbsp;   ```bash

&nbsp;   pip install pyinstaller

&nbsp;   ```



2\.  运行打包脚本:

&nbsp;   ```bash

&nbsp;   python build.py

&nbsp;   ```

&nbsp;   打包成功后，可在 `dist` 文件夹内找到生成的 `.exe` 文件。

