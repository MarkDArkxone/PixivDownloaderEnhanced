# PixivDownloaderEnhanced

Windows 优先的 Python 桌面工具：按关键词搜索可访问的 Pixiv 插画，以 AND / OR 合并候选作品，再按设定数量下载原图。跳过动图。仅用于下载你有权保存的内容，不绕过访问控制、验证码、二次验证或付费限制。不隶属于 Pixiv。

## Windows 安装与启动

需要 Python 3.12。使用浏览器登录方式时还需要 Chrome 和与其版本兼容的 [ChromeDriver](https://googlechromelabs.github.io/chrome-for-testing/)。

下载源码并解压，进入项目文件夹，打开 PowerShell：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe pixiv_downloader_gui.py
```

1. 勾选 Chrome 登录态方式时，建议使用专用 Chrome 用户数据目录，在该浏览器配置里先手动登录 Pixiv，关闭占用同一配置的 Chrome 窗口后再运行。工具不会默认读取你的日常浏览器配置。较新 Chrome 可能拒绝对默认用户数据目录使用自动化。
2. 如使用会话 Cookie，只在本机界面输入，不要把 Cookie、账号密码发到聊天、Issue、截图或日志里。遇到 CAPTCHA / 2FA 须在正常登录流程中自行处理。
3. 选输出目录，填逗号分隔的关键词和作品数。建议先设为 1 验证。应用只在下载成功后替换已有目标文件；正常停止时会清理本次部分下载。
4. 搜索基于站点页面提供的数据，仅合并有限分页内的结果，不保证覆盖全部作品。站点接口变化后，登录或下载可能失效。

## 离线验收及打包

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe pixiv_downloader_gui.py --smoke-test
.\.venv\Scripts\python.exe build.py
```

`--smoke-test` 打开界面后自动退出，不登录、不发起下载。打包产物在 `dist/`，须在目标系统上构建；Linux 包不能作为 Windows EXE 使用。

## 发布与授权

本仓库的项目代码和文档采用 [MIT 许可证](LICENSE)。第三方依赖按各自许可证分发。当前仍是待审核候选版，正式发布前还须验证 Windows 和真实登录流程。不要在发布包内加入证书、凭证、用户数据目录、下载图片或未经授权分发的依赖文件。
