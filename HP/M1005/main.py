import sys, os, json, datetime
try:
    from PySide6.QtWidgets import QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QFrame,QGridLayout,QMessageBox,QComboBox
    from PySide6.QtCore import Qt
except ImportError:
    print("请先安装: pip install PySide6 pywin32 WMI"); raise

def printer_info():
    info={"name":"HP LaserJet M1005","status":"未知","jobs":"未知"}
    try:
        import win32print
        name=win32print.GetDefaultPrinter()
        h=win32print.OpenPrinter(name)
        jobs=win32print.EnumJobs(h,0,99,1)
        info.update(name=name,status="就绪",jobs=str(len(jobs)))
        win32print.ClosePrinter(h)
    except Exception as e:
        info["status"]="未检测到/驱动未就绪"
    return info

class Card(QFrame):
    def __init__(self,title,value):
        super().__init__(); self.setObjectName("card")
        l=QVBoxLayout(self); a=QLabel(title); a.setObjectName("muted"); b=QLabel(value); b.setObjectName("big")
        l.addWidget(a); l.addWidget(b); self.value=b

class Win(QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle("M1005 管理"); self.resize(900,620)
        root=QWidget(); self.setCentralWidget(root); lay=QVBoxLayout(root); lay.setContentsMargins(28,24,28,24); lay.setSpacing(18)
        top=QHBoxLayout(); title=QLabel("HP LaserJet M1005"); title.setObjectName("title")
        self.theme=QPushButton("☀ / 🌙"); self.theme.clicked.connect(self.toggle)
        top.addWidget(title); top.addStretch(); top.addWidget(self.theme); lay.addLayout(top)
        sub=QLabel("传奇耐打王 · 本地管理 · 不联网"); sub.setObjectName("muted"); lay.addWidget(sub)
        grid=QGridLayout(); grid.setSpacing(14)
        self.c_status=Card("状态","—"); self.c_pages=Card("总打印页数","14,934*"); self.c_toner=Card("硒鼓余量","估算中"); self.c_jobs=Card("打印队列","—")
        for i,c in enumerate([self.c_status,self.c_pages,self.c_toner,self.c_jobs]): grid.addWidget(c,i//2,i%2)
        lay.addLayout(grid)
        note=QLabel("* 页数为 2026-12-24 自检页读数；硒鼓余量为估算，驱动读不到时不编造。"); note.setObjectName("muted"); lay.addWidget(note)
        row=QHBoxLayout()
        for text,fn in [("刷新状态",self.refresh),("打印测试页",self.test),("扫描到文件夹",self.scan),("打开打印队列",self.queue)]:
            b=QPushButton(text); b.clicked.connect(fn); row.addWidget(b)
        lay.addLayout(row); lay.addStretch(); self.dark=True; self.apply(); self.refresh()
    def apply(self):
        bg="#111" if self.dark else "#f5f5f7"; fg="#fff" if self.dark else "#111"; card="#1c1c1e" if self.dark else "#fff"; muted="#aaa" if self.dark else "#666"
        self.setStyleSheet(f"QMainWindow,QWidget{{background:{bg};color:{fg};font-family:'Segoe UI','Microsoft YaHei'}} #title{{font-size:30px;font-weight:700}} #muted{{color:{muted}}} #big{{font-size:28px;font-weight:700}} #card{{background:{card};border-radius:18px;padding:10px}} QPushButton{{background:{card};color:{fg};border:1px solid {muted};border-radius:12px;padding:12px 16px}} QPushButton:hover{{opacity:.8}}")
    def toggle(self): self.dark=not self.dark; self.apply()
    def refresh(self):
        i=printer_info(); self.c_status.value.setText(i["status"]); self.c_jobs.value.setText(i["jobs"])
    def test(self):
        try:
            import win32print; name=win32print.GetDefaultPrinter(); h=win32print.OpenPrinter(name)
            win32print.StartDocPrinter(h,1,("M1005 Test",None,"RAW")); win32print.StartPagePrinter(h)
            win32print.WritePrinter(h,b"M1005 test page\r\n\f"); win32print.EndPagePrinter(h); win32print.EndDocPrinter(h); win32print.ClosePrinter(h)
            QMessageBox.information(self,"已发送","测试页已发送到打印机。")
        except Exception as e: QMessageBox.warning(self,"失败",f"无法打印：{e}")
    def scan(self): QMessageBox.information(self,"扫描","请确认扫描仪已被 Windows 识别。\n完整扫描功能将在驱动确认后启用，文件默认保存到桌面「扫描」文件夹。")
    def queue(self):
        try: os.startfile("control","printers")
        except Exception: QMessageBox.information(self,"队列","请在 Windows 设置 → 打印机和扫描仪中查看队列。")

if __name__=="__main__":
    app=QApplication(sys.argv); w=Win(); w.show(); sys.exit(app.exec())
