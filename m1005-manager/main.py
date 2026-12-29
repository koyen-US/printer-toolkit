"""Printer 打印机工具箱 — GitHub 风格，本地管理，链接点击才打开浏览器。
枚举系统打印机下拉选择；状态/测试页/队列；WIA 真扫描保存图片。
Built with Muse (Meta AI).
"""
import sys, os, datetime, subprocess, platform, shutil, tempfile
try:
    from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
        QHBoxLayout, QLabel, QPushButton, QFrame, QGridLayout, QMessageBox, QComboBox)
    from PySide6.QtCore import Qt
except ImportError:
    print("请先安装: pip install PySide6"); raise

def _run(cmd):
    try:
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=15)
        return r.stdout or ""
    except Exception:
        return ""

def list_printers():
    if platform.system()=="Windows":
        try:
            import win32print
            flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
            return [p[2] for p in win32print.EnumPrinters(flags)]
        except Exception:
            return []
    out=_run(["lpstat","-p"])
    names=[]
    for line in out.splitlines():
        parts=line.split()
        if len(parts)>=2 and parts[0]=="printer":
            names.append(parts[1])
    return names

def default_printer():
    if platform.system()=="Windows":
        try:
            import win32print; return win32print.GetDefaultPrinter()
        except Exception: return ""
    out=_run(["lpstat","-d"])
    return out.rsplit(":",1)[-1].strip() if ":" in out else ""

def printer_info(name):
    info = {"status": "未知", "jobs": "—", "ok": False}
    if not name:
        info["status"] = "未检测到打印机"; return info
    if platform.system()!="Windows":
        out=_run(["lpstat","-p",name])
        jobs=_run(["lpq","-P",name])
        info["jobs"]=str(max(0,len([l for l in jobs.splitlines() if l.strip()])-1)) if jobs else "0"
        if "idle" in out or "空闲" in out:
            info["status"]="就绪"; info["ok"]=True
        elif out:
            info["status"]=out.strip().splitlines()[0][:60]
        else:
            info["status"]="未检测到/驱动未就绪"
        return info
    try:
        import win32print
        h = win32print.OpenPrinter(name)
        try:
            jobs = win32print.EnumJobs(h, 0, 99, 1)
            st = win32print.GetPrinter(h, 2).get("Status", 0)
            info["jobs"] = str(len(jobs))
            info["status"] = "就绪" if st == 0 else f"状态码 {st}"
            info["ok"] = (st == 0)
        finally:
            win32print.ClosePrinter(h)
    except Exception:
        info["status"] = "未检测到/驱动未就绪"
    return info

def wia_scan(save_dir):
    """真扫描：Windows WIA / Linux SANE scanimage / macOS scanimage(Image Capture)。"""
    if platform.system()!="Windows":
        os.makedirs(save_dir, exist_ok=True)
        ts=datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        path=os.path.join(save_dir,f"scan-{ts}.jpg")
        if shutil.which("scanimage"):
            r=subprocess.run(["scanimage","--format=jpeg","--resolution","300"],capture_output=True,timeout=180)
            if r.returncode!=0 or not r.stdout:
                raise RuntimeError("scanimage 失败：请确认扫描仪已连接、SANE/Image Capture 驱动已安装")
            open(path,"wb").write(r.stdout); return path
        raise RuntimeError("未找到 scanimage：Linux 请装 sane-utils；macOS 请用「图像捕捉」或 brew install sane-backends")

    import win32com.client
    os.makedirs(save_dir, exist_ok=True)
    dlg = win32com.client.Dispatch("WIA.CommonDialog")
    dev = dlg.ShowSelectDevice(1, True, False)  # 1=扫描仪
    if dev is None:
        raise RuntimeError("未选择扫描设备（请确认驱动已安装、设备已连接）")
    item = dev.Items[1]
    img = dlg.ShowTransfer(item, "{B96B3CAB-0728-11D3-9D7B-0000F81EF32E}")  # JPEG
    if img is None:
        raise RuntimeError("扫描取消或无图像")
    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    path = os.path.join(save_dir, f"scan-{ts}.jpg")
    img.SaveFile(path)
    return path

class Card(QFrame):
    def __init__(self, title, value):
        super().__init__(); self.setObjectName("card")
        l = QVBoxLayout(self)
        a = QLabel(title); a.setObjectName("muted")
        b = QLabel(value); b.setObjectName("big")
        l.addWidget(a); l.addWidget(b); self.value = b

class Win(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Printer 打印机工具箱"); self.resize(920, 640)
        root = QWidget(); self.setCentralWidget(root)
        lay = QVBoxLayout(root); lay.setContentsMargins(28, 24, 28, 24); lay.setSpacing(16)
        top = QHBoxLayout()
        title = QLabel("🖨 Printer 打印机工具箱"); title.setObjectName("title")
        self.theme = QPushButton("☀ / 🌙"); self.theme.clicked.connect(self.toggle)
        top.addWidget(title); top.addStretch(); top.addWidget(self.theme); lay.addLayout(top)
        sub = QLabel("本地管理 · 链接点击才打开浏览器 · GitHub 风格"); sub.setObjectName("muted"); lay.addWidget(sub)
        # 打印机选择
        prow = QHBoxLayout()
        plab = QLabel("打印机："); plab.setObjectName("muted")
        self.combo = QComboBox(); self.combo.currentTextChanged.connect(lambda _: self.refresh())
        prow.addWidget(plab); prow.addWidget(self.combo, 1); lay.addLayout(prow)
        grid = QGridLayout(); grid.setSpacing(14)
        self.c_status = Card("状态", "—"); self.c_jobs = Card("打印队列", "—")
        self.c_pages = Card("总打印页数", "14,934*"); self.c_toner = Card("硒鼓余量", "估算中")
        for i, c in enumerate([self.c_status, self.c_jobs, self.c_pages, self.c_toner]):
            grid.addWidget(c, i // 2, i % 2)
        lay.addLayout(grid)
        note = QLabel("* 页数为自检页读数（M1005）；硒鼓余量驱动读不到时不编造。")
        note.setObjectName("muted"); lay.addWidget(note)
        row = QHBoxLayout()
        for text, fn in [("刷新状态", self.reload), ("打印测试页", self.test),
                         ("扫描到桌面", self.scan), ("打开打印队列", self.queue)]:
            b = QPushButton(text); b.clicked.connect(fn); row.addWidget(b)
        lay.addLayout(row); lay.addStretch()
        # 底部链接：没装驱动先去索引找官方链接
        footer = QLabel(
            '没装驱动？<a href="https://ps.koyi.uk">ps.koyi.uk 驱动索引</a>'
            '　·　<a href="https://github.com/koyen-US/printer-toolkit">GitHub printer-toolkit</a>'
            '　·　Built with Muse (Meta AI)')
        footer.setObjectName("footer"); footer.setOpenExternalLinks(True)
        footer.setAlignment(Qt.AlignCenter)
        lay.addWidget(footer)
        self.dark = True; self.apply(); self.reload()

    def apply(self):
        if self.dark:  # GitHub dark
            bg, fg, card, muted, border, accent = "#0d1117", "#e6edf3", "#151b23", "#9198a1", "#3d444d", "#1f6feb"
        else:          # GitHub light
            bg, fg, card, muted, border, accent = "#ffffff", "#1f2328", "#f6f8fa", "#59636e", "#d1d9e0", "#0969da"
        self.setStyleSheet(f"""
            QMainWindow,QWidget{{background:{bg};color:{fg};font-family:'Segoe UI','Microsoft YaHei','PingFang SC','Noto Sans CJK SC',sans-serif}}
            #title{{font-size:28px;font-weight:700}} #muted{{color:{muted}}}
            #footer{{color:{muted};font-size:13px}} #footer a{{color:{accent};text-decoration:none}}
            #big{{font-size:26px;font-weight:700}}
            #card{{background:{card};border:1px solid {border};border-radius:12px;padding:10px}}
            QPushButton{{background:{card};color:{fg};border:1px solid {border};border-radius:8px;padding:11px 16px}}
            QPushButton:hover{{border-color:{accent}}}
            QComboBox{{background:{card};color:{fg};border:1px solid {border};border-radius:8px;padding:10px}}
        """)

    def toggle(self): self.dark = not self.dark; self.apply()

    def reload(self):
        names = list_printers()
        cur = self.combo.currentText()
        self.combo.blockSignals(True); self.combo.clear(); self.combo.addItems(names)
        default = default_printer()
        pick = cur if cur in names else (default if default in names else (names[0] if names else ""))
        if pick: self.combo.setCurrentText(pick)
        self.combo.blockSignals(False); self.refresh()

    def refresh(self):
        i = printer_info(self.combo.currentText())
        self.c_status.value.setText(("✅ " if i["ok"] else "⚠️ ") + i["status"])
        self.c_jobs.value.setText(i["jobs"])

    def test(self):
        name = self.combo.currentText()
        if not name:
            QMessageBox.warning(self, "无打印机", "未检测到打印机。"); return
        if platform.system()!="Windows":
            try:
                with tempfile.NamedTemporaryFile("w",delete=False,suffix=".txt") as f:
                    f.write("Printer Toolbox test page\n"); tmp=f.name
                r=subprocess.run(["lp","-d",name,tmp],capture_output=True,text=True,timeout=30)
                if r.returncode!=0: raise RuntimeError(r.stderr or "lp 失败")
                QMessageBox.information(self, "已发送", f"测试页已发送到 {name}。")
            except Exception as e:
                QMessageBox.warning(self, "失败", f"无法打印：{e}")
            return
        try:
            import win32print
            h = win32print.OpenPrinter(name)
            try:
                win32print.StartDocPrinter(h, 1, ("Printer Toolbox Test", None, "RAW"))
                win32print.StartPagePrinter(h)
                win32print.WritePrinter(h, b"Printer Toolbox test page\r\n\f")
                win32print.EndPagePrinter(h); win32print.EndDocPrinter(h)
            finally:
                win32print.ClosePrinter(h)
            QMessageBox.information(self, "已发送", f"测试页已发送到 {name}。")
        except Exception as e:
            QMessageBox.warning(self, "失败", f"无法打印：{e}")

    def scan(self):
        desktop = os.path.join(os.path.expanduser("~"), "Desktop", "扫描")
        try:
            path = wia_scan(desktop)
            QMessageBox.information(self, "扫描完成", f"已保存：\n{path}")
            try:
                if platform.system()=="Windows": os.startfile(desktop)
                elif platform.system()=="Darwin": subprocess.Popen(["open",desktop])
                else: subprocess.Popen(["xdg-open",desktop])
            except Exception: pass
        except Exception as e:
            QMessageBox.warning(self, "扫描失败",
                f"{e}\n\n请确认：驱动已安装、USB 已连接、系统设置里能看到扫描仪。")

    def queue(self):
        try:
            if platform.system()=="Windows": os.startfile("control", "printers")
            elif platform.system()=="Darwin": subprocess.Popen(["open","/System/Library/PreferencePanes/PrintAndScan.prefPane"])
            else: subprocess.Popen(["system-config-printer"])
        except Exception:
            QMessageBox.information(self, "队列", "请在系统设置 → 打印机中查看队列。")

if __name__ == "__main__":
    app = QApplication(sys.argv); w = Win(); w.show(); sys.exit(app.exec())
