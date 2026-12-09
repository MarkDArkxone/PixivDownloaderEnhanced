import os
import re
import time
import random
import threading
import queue
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote, urlsplit
from tkinter import filedialog

import requests
import customtkinter as ctk

# Selenium used when not using PHPSESSID or user-data-dir
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException

APP_TITLE = "Pixiv Downloader (Login Fix v2.1)"
REQ_TIMEOUT = 30
MAX_RETRY = 3
RETRY_BACKOFF = 1.8


def safe_name(s: str, repl="_"):
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]', repl, s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:120].rstrip(" .")


def image_extension(url: str) -> str | None:
    """Accept only HTTPS originals on the expected Pixiv image host."""
    try:
        parts = urlsplit(url)
        suffix = Path(parts.path).suffix.lower()
        if (parts.scheme == "https" and parts.netloc.lower() == "i.pximg.net"
                and suffix in {".jpg", ".jpeg", ".png", ".gif", ".webp"}):
            return suffix
    except ValueError:
        pass
    return None


def default_user_data_dir():
    if os.name == "nt":
        # Windows
        return os.path.join(os.environ.get("LOCALAPPDATA", ""), "Google", "Chrome", "User Data")
    else:
        # macOS / Linux 常见路径（可手动修改）
        mac = os.path.expanduser("~/Library/Application Support/Google/Chrome")
        linux = os.path.expanduser("~/.config/google-chrome")
        return mac if os.path.exists(mac) else linux


class PixivDownloaderApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("Dark")
        ctk.set_default_color_theme("blue")
        self.title(APP_TITLE)
        self.geometry("1000x680")
        self.minsize(900, 620)

        self.stop_event = threading.Event()
        self.thread = None
        self.sess = None
        self.log_messages = queue.SimpleQueue()
        self.ui_thread = threading.get_ident()

        # --- UI state ---
        # Login modes
        self.var_phpsessid = ctk.StringVar(value="")  # 若填写则优先使用
        self.var_use_profile = ctk.BooleanVar(value=False)
        self.var_user_data_dir = ctk.StringVar(value=default_user_data_dir())
        self.var_profile_dir = ctk.StringVar(value="Default")

        self.var_username = ctk.StringVar(value="")
        self.var_password = ctk.StringVar(value="")
        self.var_auto_login = ctk.BooleanVar(value=False)  # 仅当不使用前两种方式时启用
        self.var_show_browser = ctk.BooleanVar(value=True)

        # Search
        self.var_keywords = ctk.StringVar(value="博丽灵梦, 東方Project")
        self.var_logic = ctk.StringVar(value="AND")
        self.var_limit = ctk.IntVar(value=15)

        # Paths
        self.var_save_dir = ctk.StringVar(value=os.path.abspath("./pixiv_downloads"))
        exe = "chromedriver.exe" if os.name == "nt" else "chromedriver"
        self.var_driver_path = ctk.StringVar(value=os.path.abspath(exe))

        self.build_ui()
        self.after(100, self.flush_logs)
        self.log("准备就绪。优先顺序：PHPSESSID > 使用本机 Chrome 登录态 > 账号密码自动登录")

    # ---------------- UI ----------------
    def build_ui(self):
        left = ctk.CTkScrollableFrame(self, width=360)
        left.pack(side="left", fill="y", padx=10, pady=10)

        row = 0
        ctk.CTkLabel(left, text="登录方式（按优先级尝试）", font=ctk.CTkFont(size=16, weight="bold")).grid(row=row,
                                                                                                         column=0,
                                                                                                         sticky="w",
                                                                                                         pady=(8, 4));
        row += 1

        # Mode 1: PHPSESSID
        ctk.CTkLabel(left, text="方式一：直接使用 PHPSESSID（无需浏览器）").grid(row=row, column=0, sticky="w");
        row += 1
        ctk.CTkEntry(left, textvariable=self.var_phpsessid, width=320, show="*",
                     placeholder_text="粘贴从浏览器获取的 PHPSESSID").grid(row=row, column=0, sticky="w");
        row += 1
        ctk.CTkLabel(left, text="* 在已登录 Pixiv 的浏览器里导出 cookie，找到 PHPSESSID 值粘贴即可").grid(row=row,
                                                                                                         column=0,
                                                                                                         sticky="w");
        row += 1

        # Mode 2: Use Chrome profile
        ctk.CTkLabel(left, text="方式二：使用本机 Chrome 登录态（推荐）").grid(row=row, column=0, sticky="w",
                                                                            pady=(10, 0));
        row += 1
        ctk.CTkCheckBox(left, text="使用本机 Chrome 登录态（user-data-dir）", variable=self.var_use_profile).grid(row=row,
                                                                                                                column=0,
                                                                                                                sticky="w");
        row += 1

        ctk.CTkLabel(left, text="用户数据目录 user-data-dir").grid(row=row, column=0, sticky="w");
        row += 1
        row2 = ctk.CTkFrame(left);
        row2.grid(row=row, column=0, sticky="we");
        row += 1
        ctk.CTkEntry(row2, textvariable=self.var_user_data_dir, width=260).pack(side="left", fill="x", expand=True)
        ctk.CTkButton(row2, text="选择", width=50, command=self.pick_user_data_dir).pack(side="left", padx=(6, 0))

        ctk.CTkLabel(left, text="配置文件名（常见：Default / Profile 1 / Profile 2）").grid(row=row, column=0, sticky="w");
        row += 1
        ctk.CTkEntry(left, textvariable=self.var_profile_dir, width=220).grid(row=row, column=0, sticky="w");
        row += 1

        # Mode 3: Automated login
        ctk.CTkLabel(left, text="方式三：账号密码自动登录（可能触发验证码）").grid(row=row, column=0, sticky="w",
                                                                                pady=(10, 0));
        row += 1
        ctk.CTkLabel(left, text="Pixiv 账号/邮箱").grid(row=row, column=0, sticky="w");
        row += 1
        ctk.CTkEntry(left, textvariable=self.var_username, width=260).grid(row=row, column=0, sticky="w");
        row += 1
        ctk.CTkLabel(left, text="密码").grid(row=row, column=0, sticky="w");
        row += 1
        ctk.CTkEntry(left, textvariable=self.var_password, show="*", width=260).grid(row=row, column=0, sticky="w");
        row += 1
        ctk.CTkCheckBox(left, text="启用账号密码自动登录", variable=self.var_auto_login).grid(row=row, column=0,
                                                                                              sticky="w");
        row += 1
        ctk.CTkCheckBox(left, text="显示浏览器（取消为无头）", variable=self.var_show_browser).grid(row=row, column=0,
                                                                                                  sticky="w");
        row += 1

        # Driver path
        ctk.CTkLabel(left, text="ChromeDriver 路径").grid(row=row, column=0, sticky="w", pady=(10, 0));
        row += 1
        driver_row = ctk.CTkFrame(left);
        driver_row.grid(row=row, column=0, sticky="we");
        row += 1
        ctk.CTkEntry(driver_row, textvariable=self.var_driver_path, width=260).pack(side="left", fill="x", expand=True)
        ctk.CTkButton(driver_row, text="选择", width=50, command=self.pick_driver).pack(side="left", padx=(6, 0))

        # Save dir
        ctk.CTkLabel(left, text="保存目录").grid(row=row, column=0, sticky="w", pady=(10, 0));
        row += 1
        save_row = ctk.CTkFrame(left);
        save_row.grid(row=row, column=0, sticky="we");
        row += 1
        ctk.CTkEntry(save_row, textvariable=self.var_save_dir, width=260).pack(side="left", fill="x", expand=True)
        ctk.CTkButton(save_row, text="选择", width=50, command=self.pick_save_dir).pack(side="left", padx=(6, 0))

        # Keywords & logic
        ctk.CTkLabel(left, text="关键词（逗号分隔）").grid(row=row, column=0, sticky="w", pady=(10, 0));
        row += 1
        ctk.CTkEntry(left, textvariable=self.var_keywords, width=300).grid(row=row, column=0, sticky="w");
        row += 1

        logic_row = ctk.CTkFrame(left);
        logic_row.grid(row=row, column=0, sticky="we", pady=(6, 0));
        row += 1
        ctk.CTkLabel(logic_row, text="关键词逻辑").pack(side="left")
        ctk.CTkOptionMenu(logic_row, variable=self.var_logic, values=["AND", "OR"], width=90).pack(side="left",
                                                                                                   padx=(8, 0))
        ctk.CTkLabel(logic_row, text="下载作品数").pack(side="left", padx=(10, 0))
        ctk.CTkEntry(logic_row, textvariable=self.var_limit, width=60).pack(side="left")

        btn_row = ctk.CTkFrame(left);
        btn_row.grid(row=row, column=0, sticky="we", pady=(10, 0));
        row += 1
        ctk.CTkButton(btn_row, text="开始下载", command=self.on_start, width=120).pack(side="left")
        ctk.CTkButton(btn_row, text="停止", command=self.on_stop, width=80).pack(side="left", padx=(8, 0))

        # Right panel log
        right = ctk.CTkFrame(self)
        right.pack(side="left", fill="both", expand=True, padx=(0, 10), pady=10)
        ctk.CTkLabel(right, text="日志", font=ctk.CTkFont(size=16, weight="bold")).pack(anchor="w", padx=10,
                                                                                        pady=(6, 4))
        self.logbox = ctk.CTkTextbox(right, wrap="word")
        self.logbox.pack(fill="both", expand=True, padx=10, pady=6)

    def pick_user_data_dir(self):
        d = filedialog.askdirectory(title="选择 Chrome 用户数据目录 (user-data-dir)")
        if d:
            self.var_user_data_dir.set(d)

    def pick_driver(self):
        fp = filedialog.askopenfilename(title="选择 chromedriver 可执行文件")
        if fp:
            self.var_driver_path.set(fp)

    def pick_save_dir(self):
        d = filedialog.askdirectory(title="选择保存目录")
        if d:
            self.var_save_dir.set(d)

    # -------------- Log helpers --------------
    def log(self, msg):
        if threading.get_ident() != self.ui_thread:
            self.log_messages.put(msg)
            return
        self.logbox.insert("end", msg + "\n")
        self.logbox.see("end")

    def flush_logs(self):
        for _ in range(100):
            try:
                msg = self.log_messages.get_nowait()
            except queue.Empty:
                break
            self.log(msg)
        self.after(100, self.flush_logs)

    # -------------- Net helpers --------------
    def backoff_sleep(self, attempt):
        time.sleep((RETRY_BACKOFF ** attempt) + random.uniform(0, 0.4))

    def GET(self, sess: requests.Session, url: str, headers=None, stream=False, timeout=REQ_TIMEOUT, allow_redirects=True):
        for attempt in range(MAX_RETRY):
            try:
                r = sess.get(url, headers=headers, timeout=timeout, stream=stream, allow_redirects=allow_redirects)
                if r.status_code in (200, 206):
                    return r
                if r.status_code in (429, 500, 502, 503, 504):
                    self.log(f"服务器 {r.status_code}，退避后重试（{attempt + 1}/{MAX_RETRY}）...")
                    r.close()
                    self.backoff_sleep(attempt)
                    continue
                return r
            except requests.exceptions.RequestException as e:
                self.log(f"请求异常: {type(e).__name__}，正在重试（{attempt + 1}/{MAX_RETRY}）...")
                self.backoff_sleep(attempt)
        self.log("GET 请求失败。")
        return None

    # -------------- Ajax helpers --------------
    def ajax_search_ids_for_word(self, sess: requests.Session, word: str, max_pages: int = 5):
        out = []
        page = 1
        while page <= max_pages and not self.stop_event.is_set():
            url = f"https://www.pixiv.net/ajax/search/artworks/{quote(word)}?word={quote(word)}&p={page}&s_mode=s_tag_full&mode=all&lang=zh"
            r = self.GET(sess, url)
            if not r or r.status_code != 200:
                break
            try:
                j = r.json()
                data = j["body"]["illustManga"]["data"]
                if not data:
                    break
                for d in data:
                    if d.get("illustType") == 2:  # 跳过 ugoira
                        continue
                    _id = str(d.get("id", ""))
                    if re.fullmatch(r"[0-9]+", _id) and _id not in out:
                        out.append(_id)
                if not j["body"]["illustManga"].get("next"):
                    break
            except Exception:
                break
            page += 1
        return out

    def ajax_illust_pages(self, sess: requests.Session, illust_id: str):
        pages_url = f"https://www.pixiv.net/ajax/illust/{illust_id}/pages"
        r = self.GET(sess, pages_url)
        if r and r.status_code == 200:
            j = r.json()
            if not j.get("error") and isinstance(j.get("body"), list):
                urls = []
                for pg in j["body"]:
                    orig = pg.get("urls", {}).get("original")
                    if orig:
                        urls.append(orig)
                return urls
        return []

    def ajax_illust_title(self, sess: requests.Session, illust_id: str, default=None):
        meta_url = f"https://www.pixiv.net/ajax/illust/{illust_id}"
        r = self.GET(sess, meta_url)
        if r and r.status_code == 200:
            try:
                j = r.json()
                if not j.get("error"):
                    return j.get("body", {}).get("title", default)
            except Exception:
                pass
        return default

    def download_file(self, sess: requests.Session, url: str, out_path: str):
        if not image_extension(url) or self.stop_event.is_set():
            return False
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        r = self.GET(sess, url, headers={"Referer": "https://www.pixiv.net/"},
                     stream=True, allow_redirects=False)
        if r is None:
            return False
        temporary = None
        try:
            with r:
                if r.status_code != 200 or not r.headers.get("Content-Type", "").lower().startswith("image/"):
                    return False
                size = 0
                with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".pixiv-",
                                                 suffix=".part", delete=False) as f:
                    temporary = Path(f.name)
                    for chunk in r.iter_content(chunk_size=8192):
                        if self.stop_event.is_set():
                            return False
                        if chunk:
                            size += f.write(chunk)
                if not size or self.stop_event.is_set():
                    return False
                temporary.replace(target)
                return True
        except (OSError, requests.RequestException):
            return False
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    # -------------- Sessions --------------
    def session_from_phpsessid(self, phpsessid: str) -> requests.Session:
        sess = requests.Session()
        sess.cookies.set("PHPSESSID", phpsessid, domain=".pixiv.net")
        sess.headers.update({
            "User-Agent": "Mozilla/5.0",
            "Accept": "*/*",
            "Accept-Language": "ja,en-US;q=0.9,en;q=0.8,zh-CN;q=0.7,zh;q=0.6",
            "Referer": "https://www.pixiv.net/",
        })
        r = self.GET(sess, "https://www.pixiv.net/ajax/user/self/status")
        if r and r.status_code == 200:
            self.log("PHPSESSID 登录校验通过。")
            return sess
        self.log("PHPSESSID 可能无效或已过期。")
        return None

    def build_driver(self, with_profile: bool):
        driver_path = self.var_driver_path.get().strip()
        if not os.path.exists(driver_path):
            raise FileNotFoundError(f"未找到 chromedriver：{driver_path}")
        options = Options()
        if not self.var_show_browser.get():
            options.add_argument("--headless=new")
        if with_profile:
            udd = self.var_user_data_dir.get().strip()
            prof = self.var_profile_dir.get().strip() or "Default"
            options.add_argument(f"--user-data-dir={udd}")
            options.add_argument(f"--profile-directory={prof}")
            self.log(f"使用本机 Chrome 登录态：{udd} / {prof}")
        service = Service(executable_path=driver_path)
        driver = webdriver.Chrome(service=service, options=options)
        try:
            if self.var_show_browser.get():
                driver.maximize_window()
        except Exception:
            pass
        return driver

    def session_from_driver(self, driver) -> requests.Session:
        sess = requests.Session()
        try:
            ua = driver.execute_script("return navigator.userAgent;")
        except Exception:
            ua = "Mozilla/5.0"
        for c in driver.get_cookies():
            dom = c.get("domain", "")
            if dom.lstrip(".").lower() in {"pixiv.net", "www.pixiv.net", "accounts.pixiv.net"}:
                try:
                    sess.cookies.set(c["name"], c["value"], domain=dom)
                except Exception:
                    pass
        sess.headers.update({
            "User-Agent": ua,
            "Accept": "*/*",
            "Accept-Language": "ja,en-US;q=0.9,en;q=0.8,zh-CN;q=0.7,zh;q=0.6",
            "Referer": "https://www.pixiv.net/",
        })
        return sess

    def automated_login(self, driver, username, password) -> bool:
        self.log("尝试账号密码自动登录...")
        driver.get("https://accounts.pixiv.net/login")

        def login_origin_ok():
            page = urlsplit(driver.current_url)
            return page.scheme == "https" and page.netloc == "accounts.pixiv.net"

        if not login_origin_ok():
            self.log("登录页未留在 Pixiv 官方登录域名，已停止。")
            return False

        wait = WebDriverWait(driver, 30)
        # 账号
        for sel in ["input[autocomplete*='username']", "input[name='login_id']", "input[name='pixiv_id']", "input[type='text'][autocomplete='username']",
                    "input[type='email']"]:
            try:
                el = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, sel)))
                if not login_origin_ok():
                    return False
                el.clear()
                el.send_keys(username)
                break
            except Exception:
                continue
        else:
            self.log("找不到账号输入框。")
            return False

        # 密码
        for sel in ["input[autocomplete*='current-password']", "input[name='password']", "input[type='password']"]:
            try:
                elp = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, sel)))
                if not login_origin_ok():
                    return False
                elp.clear()
                elp.send_keys(password)
                try:
                    elp.submit()
                except Exception:
                    pass
                break
            except Exception:
                continue
        else:
            self.log("找不到密码输入框。")
            return False

        # 点击提交按钮（兜底）
        try:
            btn = driver.find_element(By.CSS_SELECTOR, "button[type='submit']")
            btn.click()
        except Exception:
            pass

        try:
            WebDriverWait(driver, 35).until(lambda d: urlsplit(d.current_url).scheme == "https"
                and urlsplit(d.current_url).netloc == "www.pixiv.net"
                and not urlsplit(d.current_url).path.startswith("/login"))
            self.log("账号密码登录成功。")
            return True
        except TimeoutException:
            self.log("账号密码登录可能需要验证码或 2FA，自动登录未完成。")
            return False

    # -------------- Orchestration --------------
    def on_start(self):
        if self.thread and self.thread.is_alive():
            self.log("已有任务在运行。")
            return
        self.stop_event.clear()
        self.thread = threading.Thread(target=self.run_flow, daemon=True)
        self.thread.start()

    def on_stop(self):
        self.stop_event.set()
        self.log("停止信号已发出。")

    def run_flow(self):
        try:
            # Step 1: Session by priority
            phpsessid = self.var_phpsessid.get().strip()
            if phpsessid:
                self.log("使用 PHPSESSID 登录方式。")
                self.sess = self.session_from_phpsessid(phpsessid)

            if self.sess is None and self.var_use_profile.get():
                self.log("尝试使用本机 Chrome 登录态。")
                driver = self.build_driver(with_profile=True)
                try:
                    driver.get("https://www.pixiv.net/")
                    time.sleep(3)
                    has_cookie = any(c.get("name") == "PHPSESSID" for c in driver.get_cookies())
                    if has_cookie:
                        self.log("检测到已登录的浏览器状态。")
                        self.sess = self.session_from_driver(driver)
                    else:
                        self.log("未检测到登录状态：请在弹出的浏览器里手动登录后再点“开始下载”。")
                        return
                finally:
                    try:
                        driver.quit()
                    except Exception:
                        pass

            if self.sess is None and self.var_auto_login.get():
                user = self.var_username.get().strip()
                pwd = self.var_password.get().strip()
                if not user or not pwd:
                    self.log("请填写账号与密码，或选择其他登录方式。")
                    return
                driver = self.build_driver(with_profile=False)
                try:
                    ok = self.automated_login(driver, user, pwd)
                    if not ok:
                        self.log("自动登录失败。建议优先使用 PHPSESSID 或本机 Chrome 登录态。")
                        return
                    self.sess = self.session_from_driver(driver)
                finally:
                    try:
                        driver.quit()
                    except Exception:
                        pass

            if self.sess is None:
                self.log("没有可用的登录方式。请至少选择一种并配置。")
                return

            # Step 2: Collect and filter ids
            kw_raw = self.var_keywords.get().strip()
            if not kw_raw:
                self.log("请填写关键词（逗号分隔）。")
                return
            keywords = [k.strip() for k in kw_raw.split(",") if k.strip()]
            logic = self.var_logic.get().upper().strip()
            limit = max(1, int(self.var_limit.get()))
            save_dir = self.var_save_dir.get().strip()
            os.makedirs(save_dir, exist_ok=True)

            self.log(f"搜索关键词：{keywords}，逻辑：{logic}，目标作品数：{limit}")
            lists = []
            for w in keywords:
                ids = self.ajax_search_ids_for_word(self.sess, w, max_pages=6)
                self.log(f"  - «{w}» 收集到 {len(ids)} 个候选作品")
                lists.append(ids)
                if self.stop_event.is_set():
                    return

            if not lists:
                self.log("未收集到任何结果。")
                return

            if logic == "AND":
                base = lists[0]
                others = [set(x) for x in lists[1:]]
                final_ids = [_id for _id in base if all(_id in s for s in others)]
            else:
                seen = set();
                final_ids = []
                for lst in lists:
                    for _id in lst:
                        if _id not in seen:
                            seen.add(_id);
                            final_ids.append(_id)

            if not final_ids:
                self.log("综合筛选后没有符合条件的作品。")
                return

            final_ids = final_ids[:limit]
            self.log(f"将下载 {len(final_ids)} 个作品。")

            # Step 3: Download
            done = 0
            for illust_id in final_ids:
                if self.stop_event.is_set():
                    break
                title = self.ajax_illust_title(self.sess, illust_id, default=f"illust_{illust_id}")
                title = safe_name(title) or f"illust_{illust_id}"
                pages = self.ajax_illust_pages(self.sess, illust_id)
                if not pages:
                    self.log(f"[跳过] {illust_id}（未取到页面或为 ugoira）")
                    continue
                saved = 0
                for idx, url in enumerate(pages, start=1):
                    ext = image_extension(url)
                    if not ext or self.stop_event.is_set():
                        continue
                    suffix = "" if len(pages) == 1 else f"_p{idx:02d}"
                    filename = f"{title}_{illust_id}{suffix}{ext}"
                    out_path = os.path.join(save_dir, filename)
                    ok = self.download_file(self.sess, url, out_path)
                    if ok:
                        saved += 1
                        self.log(f"  -> 已保存：{out_path}")
                    else:
                        self.log(f"  -> 下载失败：作品 {illust_id} 第 {idx} 页")
                if saved == len(pages):
                    done += 1
            self.log(f"完成：共下载 {done} 个作品。")

        except Exception as e:
            self.log(f"[异常] {type(e).__name__}。请检查输入、网络与输出目录。")
        finally:
            if self.sess is not None:
                self.sess.close()
                self.sess = None

    def on_closing(self):
        self.stop_event.set()
        self.destroy()


if __name__ == "__main__":
    app = PixivDownloaderApp()
    app.protocol("WM_DELETE_WINDOW", app.on_closing)
    if "--smoke-test" in sys.argv:
        app.after(500, app.destroy)
    app.mainloop()


