"""Printer 打印机工具箱 — GitHub 风格，本地管理，链接点击才打开浏览器。

三平台单文件：Windows 用 pywin32/WIA，macOS/Linux 用 CUPS + SANE scanimage。
扫描参数对标系统扫描应用：彩色/灰度/黑白，BMP/JPG/TIF/PNG/PDF，
100/150/200/300/600/1200 DPI，纸张/方向/自定义，大小预估，PDF 多页合并。
读不到的数据（硒鼓余量、总页数）如实显示「驱动未提供」，不推算。
Built with Muse (Meta AI)；细节面板参考豆包版并经审查修正。
"""
import datetime
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile

try:
    from PySide6.QtCore import Qt, QThread, QUrl, Signal
    from PySide6.QtGui import (QColor, QDesktopServices, QImage, QImageWriter,
                               QPainter, QPdfWriter, QPixmap, QTransform)
    from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox,
                                   QFileDialog, QFormLayout, QFrame,
                                   QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                                   QMainWindow, QMessageBox, QPushButton,
                                   QScrollArea, QSlider, QSpinBox, QTableWidget,
                                   QTableWidgetItem, QVBoxLayout, QWidget)
    from PySide6.QtCore import QMarginsF, QSizeF
    from PySide6.QtGui import QPageLayout, QPageSize
except ImportError:
    print("请先安装: pip install PySide6")
    raise

IS_WIN = platform.system() == "Windows"
PAPER_MM = {"A4": (210.0, 297.0), "A5": (148.0, 210.0),
            "Letter": (215.9, 279.4), "Legal": (215.9, 355.6)}
DPI_OPTIONS = [100, 150, 200, 300, 600, 1200]
FORMAT_OPTIONS = ["BMP", "JPG", "TIF", "PNG", "PDF"]
COLOR_OPTIONS = [("彩色", "Color"), ("灰度", "Gray"), ("黑白", "Binary")]
CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".printer-toolkit")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")


def _run(cmd, timeout=20):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or ""), (r.stderr or "")
    except Exception as e:
        return 1, "", str(e)


# ---------------- 打印机后端 ----------------

WIN_STATUS = [
    (0x00000001, "已暂停", "在队列里恢复打印，或检查暂停原因。"),
    (0x00000002, "错误", "检查电源、线缆、纸张和硒鼓/墨盒。"),
    (0x00000004, "正在删除", "任务正在删除，稍等片刻。"),
    (0x00000008, "卡纸", "打开盖子取出卡纸，注意不要硬拽。"),
    (0x00000010, "缺纸", "放纸后按打印机上的继续/确认键。"),
    (0x00000020, "手动进纸", "把纸放进手动进纸口。"),
    (0x00000040, "纸张问题", "检查纸张类型和纸盒设置。"),
    (0x00000080, "离线", "检查 USB 线、电源和脱机状态。"),
    (0x00000100, "正在打印", "任务正在输出。"),
    (0x00000200, "忙碌", "打印机忙碌，稍等。"),
    (0x00000400, "正在输出", "正在输出。"),
    (0x00000800, "输出纸盒已满", "取走输出纸盒里的纸。"),
    (0x00001000, "不可用", "驱动或设备不可用，检查连接。"),
    (0x00002000, "等待", "等待中。"),
    (0x00004000, "正在处理", "正在处理任务。"),
    (0x00008000, "初始化中", "打印机初始化中。"),
    (0x00010000, "预热中", "打印机预热中。"),
    (0x00020000, "硒鼓/墨盒问题", "检查硒鼓/墨盒是否装好或已耗尽。"),
    (0x00040000, "盖子打开", "关好打印机盖子。"),
    (0x00080000, "需要人工干预", "到打印机旁看指示灯/屏幕提示。"),
    (0x00100000, "内存不足", "降低打印分辨率或分批打印。"),
    (0x00200000, "盖子打开", "关好打印机盖子。"),
]


def win_status_text(bits):
    hits = [(t, a) for bit, t, a in WIN_STATUS if bits & bit]
    if not hits:
        return "就绪", "打印机已连接，可以接收任务。", True
    text = "、".join(t for t, _ in hits)
    ok = all(t in ("正在打印", "正在输出", "忙碌", "预热中", "初始化中", "等待", "正在处理")
             for t, _ in hits)
    return text, hits[0][1], ok


def list_printers():
    """返回 [{name, driver, port, default, status, advice, ok}]"""
    if IS_WIN:
        try:
            import win32print
            flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
            default = ""
            try:
                default = win32print.GetDefaultPrinter()
            except Exception:
                pass
            out = []
            for p in win32print.EnumPrinters(flags, None, 2):
                text, advice, ok = win_status_text(p.get("Status", 0) or 0)
                out.append({"name": p.get("pPrinterName", ""),
                            "driver": p.get("pDriverName", "") or "驱动未提供",
                            "port": p.get("pPortName", "") or "未知",
                            "default": p.get("pPrinterName") == default,
                            "status": text, "advice": advice, "ok": ok})
            return out
        except Exception:
            return []
    _, out_s, _ = _run(["lpstat", "-p"])
    _, def_s, _ = _run(["lpstat", "-d"])
    default = def_s.rsplit(":", 1)[-1].strip() if ":" in def_s else ""
    _, dev_s, _ = _run(["lpstat", "-v"])
    ports = {}
    for line in dev_s.splitlines():
        m = re.match(r"device for (.+?):\s*(.+)", line)
        if m:
            ports[m.group(1)] = m.group(2)
    printers = []
    for line in out_s.splitlines():
        m = re.match(r"printer (\S+) (.*)", line)
        if not m:
            continue
        name, rest = m.group(1), m.group(2)
        if "disabled" in rest:
            status, advice, ok = "已暂停/禁用", "在系统设置或用 cupsenable 恢复。", False
        elif "idle" in rest or "空闲" in rest:
            status, advice, ok = "就绪", "打印机已连接，可以接收任务。", True
        elif "printing" in rest:
            status, advice, ok = "正在打印", "任务正在输出。", True
        else:
            status, advice, ok = rest.strip()[:60] or "未知", "驱动未提供明确状态。", False
        printers.append({"name": name, "driver": "CUPS（驱动见系统设置）",
                         "port": ports.get(name, "未知"),
                         "default": name == default, "status": status,
                         "advice": advice, "ok": ok})
    return printers


def list_jobs(printer):
    """返回 [{id, document, owner, pages, submitted, status}]，只含该打印机。"""
    if not printer:
        return []
    if IS_WIN:
        try:
            import win32print
            h = win32print.OpenPrinter(printer)
            try:
                jobs = []
                for j in win32print.EnumJobs(h, 0, 999, 1):
                    st = j.get("Status", 0) or 0
                    text, _, _ = win_status_text(st)
                    if st == 0:
                        text = "排队中"
                    submitted = j.get("Submitted")
                    jobs.append({
                        "id": str(j.get("JobId", "")),
                        "document": j.get("pDocument", "") or "（无标题）",
                        "owner": j.get("pUserName", "") or "未知",
                        "pages": str(j.get("TotalPages") or "驱动未提供"),
                        "submitted": submitted.strftime("%m-%d %H:%M") if submitted else "",
                        "status": text})
                return jobs
            finally:
                win32print.ClosePrinter(h)
        except Exception:
            return []
    _, out_s, _ = _run(["lpstat", "-o", printer])
    jobs = []
    for line in out_s.splitlines():
        parts = line.split()
        if len(parts) >= 2:
            jobs.append({"id": parts[0], "document": parts[0],
                         "owner": parts[1], "pages": "驱动未提供",
                         "submitted": " ".join(parts[2:5]), "status": "排队中"})
    return jobs


def cancel_job(printer, job_id):
    if IS_WIN:
        import win32print
        h = win32print.OpenPrinter(printer)
        try:
            win32print.SetJob(h, int(job_id), 0, None, win32print.JOB_CONTROL_DELETE)
        finally:
            win32print.ClosePrinter(h)
        return "作业已取消。"
    rc, _, err = _run(["cancel", job_id])
    if rc != 0:
        raise RuntimeError(err.strip() or "cancel 失败")
    return "作业已取消。"


def clear_jobs(printer):
    if IS_WIN:
        import win32print
        h = win32print.OpenPrinter(printer)
        try:
            win32print.SetPrinter(h, 0, None, win32print.PRINTER_CONTROL_PURGE)
        finally:
            win32print.ClosePrinter(h)
        return "队列已清空。"
    rc, _, err = _run(["cancel", "-a", printer])
    if rc != 0:
        raise RuntimeError(err.strip() or "cancel -a 失败")
    return "队列已清空。"


def pause_printer(printer, pause):
    if IS_WIN:
        import win32print
        h = win32print.OpenPrinter(printer)
        try:
            win32print.SetPrinter(h, 0, None,
                                  win32print.PRINTER_CONTROL_PAUSE if pause
                                  else win32print.PRINTER_CONTROL_RESUME)
        finally:
            win32print.ClosePrinter(h)
        return "已暂停。" if pause else "已恢复。"
    cmd = "cupsdisable" if pause else "cupsenable"
    rc, _, err = _run([cmd, printer])
    if rc != 0:
        raise RuntimeError((err.strip() or cmd + " 失败") + "（可能需要管理员权限）")
    return "已暂停。" if pause else "已恢复。"


def set_default_printer(printer):
    if IS_WIN:
        import win32print
        win32print.SetDefaultPrinter(printer)
        return "已设为默认打印机（若系统开启「让 Windows 管理默认打印机」，系统可能改回）。"
    rc, _, err = _run(["lpoptions", "-d", printer])
    if rc != 0:
        raise RuntimeError(err.strip() or "lpoptions 失败")
    return "已设为默认打印机。"


# ---------------- 测试页 ----------------

def _test_page_image(printer, driver, port):
    img = QImage(1240, 1754, QImage.Format_RGB32)
    img.fill(QColor("#ffffff"))
    p = QPainter(img)
    p.setPen(QColor("#1f2328"))
    f = p.font(); f.setPixelSize(64); f.setBold(True); p.setFont(f)
    p.drawText(90, 150, "Printer 打印机工具箱 · 测试页")
    f.setPixelSize(34); f.setBold(False); p.setFont(f)
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [f"打印机：{printer}", f"驱动：{driver}", f"端口：{port}", f"时间：{now}",
             "若文字清晰、色块均匀、无重影/条纹，打印基本正常。"]
    y = 250
    for line in lines:
        p.drawText(90, y, line); y += 58
    # 灰度阶梯 + 彩色块
    y += 30
    for i in range(10):
        v = 255 - i * 28
        p.fillRect(90 + i * 106, y, 100, 90, QColor(v, v, v))
    y += 130
    for i, c in enumerate(["#ff0000", "#00aa00", "#0000ff", "#00bbbb", "#bb00bb", "#bbbb00", "#000000"]):
        p.fillRect(90 + i * 150, y, 140, 90, QColor(c))
    y += 160
    for size in (18, 24, 32, 44, 60):
        f.setPixelSize(size); p.setFont(f)
        p.drawText(90, y, f"字号 {size}：永和九年，岁在癸丑。The quick brown fox 0123456789")
        y += size + 26
    p.setPen(QColor("#1f2328"))
    for i, wdt in enumerate((1, 2, 3, 5, 8)):
        pen = p.pen(); pen.setWidth(wdt); p.setPen(pen)
        p.drawLine(90, y + i * 22, 1150, y + i * 22)
    p.end()
    return img


def print_test_page(printer, driver, port):
    if IS_WIN:
        # 用 Qt 把测试页画成位图，经 win32ui 打印；失败回退 RAW 文本
        try:
            import win32con
            import win32ui
            img = _test_page_image(printer, driver, port)
            tmp = os.path.join(tempfile.gettempdir(), "printer_toolbox_test.bmp")
            img.save(tmp, "BMP")
            dc = win32ui.CreateDC()
            dc.CreatePrinterDC(printer)
            dc.StartDoc("Printer Toolbox Test")
            dc.StartPage()
            dib = win32ui.CreateBitmap()
            # 通过 BMP 文件读入 DIB
            import win32gui
            hbmp = win32gui.LoadImage(0, tmp, win32con.IMAGE_BITMAP, 0, 0,
                                      win32con.LR_LOADFROMFILE | win32con.LR_CREATEDIBSECTION)
            dib.Attach(hbmp)
            info = dib.GetInfo()
            mem = dc.CreateCompatibleDC()
            mem.SelectObject(dib)
            pw = dc.GetDeviceCaps(win32con.HORZRES)
            ph = dc.GetDeviceCaps(win32con.VERTRES)
            dc.StretchBlt((0, 0), (pw, ph), mem, (0, 0),
                          (info["bmWidth"], info["bmHeight"]), win32con.SRCCOPY)
            dc.EndPage(); dc.EndDoc(); dc.DeleteDC()
            return "测试页已发送到打印队列。"
        except Exception:
            import win32print
            h = win32print.OpenPrinter(printer)
            try:
                win32print.StartDocPrinter(h, 1, ("Printer Toolbox Test", None, "RAW"))
                win32print.StartPagePrinter(h)
                text = (f"Printer Toolbox test page\r\nPrinter: {printer}\r\n"
                        f"Time: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}\r\n\f")
                win32print.WritePrinter(h, text.encode("gbk", "replace"))
                win32print.EndPagePrinter(h); win32print.EndDocPrinter(h)
            finally:
                win32print.ClosePrinter(h)
            return "测试页已发送（RAW 文本回退）。"
    img = _test_page_image(printer, driver, port)
    tmp = os.path.join(tempfile.gettempdir(), "printer_toolbox_test.pdf")
    save_pdf([img], tmp, 150)
    rc, _, err = _run(["lp", "-d", printer, tmp], timeout=60)
    if rc != 0:
        raise RuntimeError(err.strip() or "lp 失败")
    return "测试页已发送到打印队列。"


# ---------------- 扫描 ----------------

def paper_mm(paper, orientation, custom_w, custom_h):
    if paper == "Custom":
        w, h = float(custom_w), float(custom_h)
    else:
        w, h = PAPER_MM.get(paper, PAPER_MM["A4"])
    if orientation == "Landscape":
        w, h = h, w
    return w, h


def estimate_scan(paper, orientation, dpi, color, fmt, custom_w, custom_h):
    w_mm, h_mm = paper_mm(paper, orientation, custom_w, custom_h)
    width = max(1, round(w_mm * dpi / 25.4))
    height = max(1, round(h_mm * dpi / 25.4))
    bits = {"Color": 24, "Gray": 8, "Binary": 1}.get(color, 24)
    raw_mb = width * height * bits / 8 / 1024 / 1024
    if fmt in ("JPG", "PDF"):
        lo, hi = raw_mb * 0.04, raw_mb * 0.20
        text = f"约 {lo:.1f}–{hi:.1f} MB（实际取决于画面内容）"
    elif fmt == "PNG":
        text = f"约 {raw_mb * 0.3:.1f}–{raw_mb * 0.8:.1f} MB（无损压缩，取决于画面）"
    else:
        text = f"约 {raw_mb:.1f} MB（未压缩估算）"
    return width, height, raw_mb, text


def _wia_set(props, pid, value, warnings, label):
    try:
        prop = props.Item(str(pid))
        prop.Value = value
        actual = prop.Value
        if actual != value:
            warnings.append(f"{label}：请求 {value}，设备实际 {actual}")
        return actual
    except Exception:
        warnings.append(f"{label}：驱动不支持设置（{value}），已按设备默认")
        return None


def scan_windows(dpi, color, paper, orientation, custom_w, custom_h):
    """返回 (QImage, actual_dpi, warnings)。WIA 属性按 ID 设置并读回。

    在 Worker 子线程里调用 COM，必须先 CoInitialize，否则 Dispatch 可能
    直接报「尚未调用 CoInitialize」。
    """
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    try:
        return _scan_windows(dpi, color, paper, orientation, custom_w, custom_h)
    finally:
        pythoncom.CoUninitialize()


def _scan_windows(dpi, color, paper, orientation, custom_w, custom_h):
    import win32com.client
    manager = win32com.client.Dispatch("WIA.DeviceManager")
    device = None
    for info in manager.DeviceInfos:
        if int(info.Type) == 1:  # 扫描仪
            device = info.Connect()
            break
    if device is None:
        raise RuntimeError("未检测到 WIA 扫描仪：请确认驱动已安装、USB 已连接。")
    item = device.Items.Item(1)  # WIA 集合是 1 起始，不能用 Python 下标
    props = item.Properties
    warnings = []
    intent = {"Color": 1, "Gray": 2, "Binary": 4}[color]  # 6146 Current Intent
    _wia_set(props, 6146, intent, warnings, "色彩模式")
    actual_dpi = _wia_set(props, 6147, dpi, warnings, "水平分辨率") or dpi
    _wia_set(props, 6148, dpi, warnings, "垂直分辨率")
    if paper != "Auto":
        w_mm, h_mm = paper_mm(paper, orientation, custom_w, custom_h)
        use_dpi = actual_dpi if isinstance(actual_dpi, int) and actual_dpi > 0 else dpi
        _wia_set(props, 6149, 0, warnings, "水平起始")
        _wia_set(props, 6150, 0, warnings, "垂直起始")
        _wia_set(props, 6151, int(w_mm * use_dpi / 25.4), warnings, "扫描宽度")
        _wia_set(props, 6152, int(h_mm * use_dpi / 25.4), warnings, "扫描高度")
    # 统一传 BMP（驱动支持最广），再由 Qt 转目标格式；避免 PNG GUID 等兼容问题
    bmp_guid = "{B96B3CAB-0728-11D3-9D7B-0000F81EF32E}"
    image_file = item.Transfer(bmp_guid)
    tmp = os.path.join(tempfile.gettempdir(),
                       f"printer_toolkit_scan_{os.getpid()}.bmp")
    if os.path.exists(tmp):
        os.remove(tmp)
    image_file.SaveFile(tmp)
    img = QImage(tmp)
    try:
        os.remove(tmp)
    except OSError:
        pass
    if img.isNull():
        raise RuntimeError("扫描返回的图像无法读取。")
    return img, int(actual_dpi) if str(actual_dpi).isdigit() else dpi, warnings


def scan_unix(dpi, color, paper, orientation, custom_w, custom_h):
    if not shutil.which("scanimage"):
        raise RuntimeError("未找到 scanimage：Linux 请装 sane-utils；"
                           "macOS 请用「图像捕捉」或 brew install sane-backends。")
    mode = {"Color": "Color", "Gray": "Gray", "Binary": "Lineart"}[color]
    cmd = ["scanimage", "--format=png", "--mode", mode, "--resolution", str(dpi)]
    if paper != "Auto":
        w_mm, h_mm = paper_mm(paper, orientation, custom_w, custom_h)
        cmd += ["-x", f"{w_mm:.1f}", "-y", f"{h_mm:.1f}"]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=600)
    except subprocess.TimeoutExpired:
        raise RuntimeError("扫描超时（高 DPI 较慢，可降低 DPI 重试）。")
    if r.returncode != 0 or not r.stdout:
        err = (r.stderr or b"").decode("utf-8", "replace").strip()
        raise RuntimeError(f"scanimage 失败：{err or '无输出'}"
                           "（设备可能不支持该 DPI/模式，请换一档）")
    img = QImage.fromData(r.stdout, "PNG")
    if img.isNull():
        raise RuntimeError("扫描返回的图像无法读取。")
    return img, dpi, []


def convert_color(img, color):
    if color == "Gray":
        return img.convertToFormat(QImage.Format_Grayscale8)
    if color == "Binary":
        return img.convertToFormat(QImage.Format_Mono)
    return img.convertToFormat(QImage.Format_RGB32)


def save_image(img, path, fmt, quality, dpi):
    img = QImage(img)
    dpm = round(dpi / 0.0254)
    img.setDotsPerMeterX(dpm); img.setDotsPerMeterY(dpm)
    qt_fmt = {"BMP": b"bmp", "JPG": b"jpg", "TIF": b"tiff", "PNG": b"png"}[fmt]
    writer = QImageWriter(path, qt_fmt)
    if fmt == "JPG":
        writer.setQuality(quality)
    if not writer.write(img):
        raise RuntimeError(f"保存 {fmt} 失败：{writer.errorString()}")


def save_pdf(images, path, dpi):
    writer = QPdfWriter(path)
    writer.setResolution(dpi)
    painter = QPainter()
    for i, img in enumerate(images):
        w_mm = img.width() * 25.4 / dpi
        h_mm = img.height() * 25.4 / dpi
        layout = QPageLayout(QPageSize(QSizeF(w_mm, h_mm), QPageSize.Millimeter),
                             QPageLayout.Portrait, QMarginsF(0, 0, 0, 0))
        writer.setPageLayout(layout)
        if i == 0:
            if not painter.begin(writer):
                raise RuntimeError("创建 PDF 失败。")
        else:
            writer.newPage()
        rect = writer.pageLayout().paintRectPixels(dpi)
        painter.drawImage(rect, img)
    painter.end()


def unique_path(folder, fmt):
    os.makedirs(folder, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    ext = fmt.lower()
    path = os.path.join(folder, f"扫描_{stamp}.{ext}")
    n = 1
    while os.path.exists(path):
        path = os.path.join(folder, f"扫描_{stamp}_{n}.{ext}")
        n += 1
    return path


# ---------------- 界面 ----------------

class Worker(QThread):
    done = Signal(object)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            self.done.emit((True, self.fn()))
        except Exception as e:
            self.done.emit((False, str(e)))


class Card(QFrame):
    def __init__(self, title, value="—"):
        super().__init__()
        self.setObjectName("card")
        lay = QVBoxLayout(self)
        a = QLabel(title); a.setObjectName("muted")
        b = QLabel(value); b.setObjectName("big"); b.setWordWrap(True)
        lay.addWidget(a); lay.addWidget(b)
        self.value = b


class Win(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Printer 打印机工具箱")
        self.resize(980, 860)
        self.config = self._load_config()
        self.dark = bool(self.config.get("dark", True))
        self.printers = []
        self.jobs = []
        self.workers = []
        self.pending_pages = []      # 多页 PDF 待合并的 QImage
        self.pending_dpi = 300       # 多页合并用实际 DPI，不是请求值
        self.last_scan = None        # (path, fmt, quality, dpi)
        self.last_image = None
        self.diagnostics = []

        root = QWidget(); self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(24, 18, 24, 14); outer.setSpacing(12)
        top = QHBoxLayout()
        title = QLabel("🖨 Printer 打印机工具箱"); title.setObjectName("title")
        self.theme_btn = QPushButton()
        self.theme_btn.clicked.connect(self.toggle_theme)
        top.addWidget(title); top.addStretch(); top.addWidget(self.theme_btn)
        outer.addLayout(top)
        sub = QLabel("本地管理 · 不联网、不上传 · 链接点击才打开浏览器 · GitHub 风格")
        sub.setObjectName("muted"); outer.addWidget(sub)

        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        content = QWidget(); scroll.setWidget(content)
        outer.addWidget(scroll, 1)
        lay = QVBoxLayout(content); lay.setSpacing(14)

        # 打印机选择
        prow = QHBoxLayout()
        prow.addWidget(QLabel("打印机："))
        self.combo = QComboBox(); self.combo.setMinimumWidth(280)
        self.combo.currentTextChanged.connect(self.on_printer_changed)
        prow.addWidget(self.combo, 1)
        self.reload_btn = QPushButton("刷新列表")
        self.reload_btn.clicked.connect(self.reload)
        self.default_btn = QPushButton("设为默认")
        self.default_btn.clicked.connect(lambda: self.simple_action(
            lambda: set_default_printer(self.current()), self.default_btn))
        prow.addWidget(self.reload_btn); prow.addWidget(self.default_btn)
        lay.addLayout(prow)
        self.info_label = QLabel("等待读取…"); self.info_label.setObjectName("muted")
        self.info_label.setWordWrap(True); lay.addWidget(self.info_label)

        grid = QGridLayout(); grid.setSpacing(12)
        self.c_status = Card("状态"); self.c_jobs = Card("打印队列", "0")
        self.c_toner = Card("硒鼓/墨盒余量", "驱动未提供")
        self.c_pages = Card("总打印页数", "驱动未提供")
        for i, c in enumerate([self.c_status, self.c_jobs, self.c_toner, self.c_pages]):
            grid.addWidget(c, i // 2, i % 2)
        lay.addLayout(grid)
        note = QLabel("余量与总页数普通驱动读不到时如实显示「驱动未提供」，不推算、不编造。")
        note.setObjectName("muted"); lay.addWidget(note)

        # 队列
        qtitle = QLabel("打印队列"); qtitle.setObjectName("section"); lay.addWidget(qtitle)
        self.queue_table = QTableWidget(0, 5)
        self.queue_table.setHorizontalHeaderLabels(["文档", "所有者", "页数", "提交时间", "状态"])
        self.queue_table.horizontalHeader().setStretchLastSection(True)
        self.queue_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.queue_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.queue_table.setMinimumHeight(130)
        lay.addWidget(self.queue_table)
        qrow = QHBoxLayout()
        self.cancel_btn = QPushButton("取消选中作业")
        self.cancel_btn.clicked.connect(self.cancel_selected)
        self.clear_btn = QPushButton("清空队列")
        self.clear_btn.clicked.connect(self.clear_queue)
        self.pause_btn = QPushButton("暂停")
        self.pause_btn.clicked.connect(lambda: self.simple_action(
            lambda: pause_printer(self.current(), True), self.pause_btn))
        self.resume_btn = QPushButton("恢复")
        self.resume_btn.clicked.connect(lambda: self.simple_action(
            lambda: pause_printer(self.current(), False), self.resume_btn))
        self.sys_queue_btn = QPushButton("打开系统队列")
        self.sys_queue_btn.clicked.connect(self.open_system_queue)
        for b in (self.cancel_btn, self.clear_btn, self.pause_btn,
                  self.resume_btn, self.sys_queue_btn):
            qrow.addWidget(b)
        lay.addLayout(qrow)

        # 扫描面板
        stitle = QLabel("扫描"); stitle.setObjectName("section"); lay.addWidget(stitle)
        frow = QHBoxLayout()
        self.folder_edit = QLineEdit(self.config.get(
            "scan_folder", os.path.join(os.path.expanduser("~"), "Desktop", "扫描")))
        browse = QPushButton("选择文件夹"); browse.clicked.connect(self.choose_folder)
        frow.addWidget(QLabel("保存到：")); frow.addWidget(self.folder_edit, 1)
        frow.addWidget(browse); lay.addLayout(frow)

        form = QFormLayout()
        self.color_combo = QComboBox()
        for label, value in COLOR_OPTIONS:
            self.color_combo.addItem(label, value)
        self.format_combo = QComboBox(); self.format_combo.addItems(FORMAT_OPTIONS)
        self.dpi_combo = QComboBox()
        for dpi in DPI_OPTIONS:
            self.dpi_combo.addItem(f"{dpi} DPI", dpi)
        self.paper_combo = QComboBox()
        self.paper_combo.addItems(["A4", "A5", "Letter", "Legal", "Auto", "Custom"])
        self.orient_combo = QComboBox(); self.orient_combo.addItems(["纵向", "横向"])
        self.custom_w = QSpinBox(); self.custom_w.setRange(20, 356); self.custom_w.setValue(210)
        self.custom_w.setSuffix(" mm")
        self.custom_h = QSpinBox(); self.custom_h.setRange(20, 356); self.custom_h.setValue(297)
        self.custom_h.setSuffix(" mm")
        self.quality = QSlider(Qt.Horizontal)
        self.quality.setRange(1, 100); self.quality.setValue(90)
        self.quality_label = QLabel("JPG 质量：90")
        qwrap = QHBoxLayout(); qwrap.addWidget(self.quality, 1); qwrap.addWidget(self.quality_label)
        self.multipage = QCheckBox("多页合并（仅 PDF：逐页扫描，最后点「完成合并」）")
        form.addRow("色彩模式", self.color_combo)
        form.addRow("文件类型", self.format_combo)
        form.addRow("分辨率", self.dpi_combo)
        form.addRow("纸张", self.paper_combo)
        form.addRow("方向", self.orient_combo)
        form.addRow("自定义宽", self.custom_w)
        form.addRow("自定义高", self.custom_h)
        form.addRow("JPG 质量", qwrap)
        form.addRow("", self.multipage)
        lay.addLayout(form)
        self.estimate_label = QLabel(); self.estimate_label.setObjectName("muted")
        self.estimate_label.setWordWrap(True); lay.addWidget(self.estimate_label)

        srow = QHBoxLayout()
        self.scan_btn = QPushButton("开始扫描"); self.scan_btn.clicked.connect(self.scan)
        self.finish_btn = QPushButton("完成合并 PDF")
        self.finish_btn.clicked.connect(self.finish_multipage)
        self.finish_btn.setEnabled(False)
        self.rotate_btn = QPushButton("旋转预览图 90°")
        self.rotate_btn.clicked.connect(self.rotate_last)
        self.rotate_btn.setEnabled(False)
        self.open_folder_btn = QPushButton("打开保存文件夹")
        self.open_folder_btn.clicked.connect(self.open_folder)
        for b in (self.scan_btn, self.finish_btn, self.rotate_btn, self.open_folder_btn):
            srow.addWidget(b)
        lay.addLayout(srow)
        self.preview = QLabel("扫描后在这里预览")
        self.preview.setObjectName("muted"); self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumHeight(160)
        lay.addWidget(self.preview)
        self.scan_result = QLabel(""); self.scan_result.setObjectName("muted")
        self.scan_result.setWordWrap(True); lay.addWidget(self.scan_result)

        # 测试页 / 自检
        arow = QHBoxLayout()
        self.test_btn = QPushButton("打印测试页"); self.test_btn.clicked.connect(self.test_page)
        self.diag_btn = QPushButton("运行自检"); self.diag_btn.clicked.connect(self.run_diagnostics)
        self.export_btn = QPushButton("导出诊断日志")
        self.export_btn.clicked.connect(self.export_log)
        for b in (self.test_btn, self.diag_btn, self.export_btn):
            arow.addWidget(b)
        lay.addLayout(arow)
        self.diag_label = QLabel("尚未运行自检。"); self.diag_label.setObjectName("muted")
        self.diag_label.setWordWrap(True); lay.addWidget(self.diag_label)

        footer = QLabel(
            '没装驱动？<a href="https://ps.koyi.uk">ps.koyi.uk 驱动索引</a>'
            '　·　<a href="https://github.com/koyen-US/printer-toolkit">GitHub printer-toolkit</a>'
            '　·　Built with Muse (Meta AI)')
        footer.setObjectName("footer"); footer.setOpenExternalLinks(True)
        footer.setAlignment(Qt.AlignCenter); outer.addWidget(footer)

        self._restore_prefs()
        self._bind_prefs()
        self.apply_theme()
        self.update_estimate()
        self.reload()

    # ----- 配置 -----
    def _load_config(self):
        try:
            with open(CONFIG_PATH, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def save_config(self):
        self.config.update({
            "dark": self.dark, "printer": self.current(),
            "scan_folder": self.folder_edit.text(),
            "color": self.color_combo.currentData(),
            "format": self.format_combo.currentText(),
            "dpi": self.dpi_combo.currentData(),
            "paper": self.paper_combo.currentText(),
            "orientation": self.orientation(),
            "custom_w": self.custom_w.value(), "custom_h": self.custom_h.value(),
            "quality": self.quality.value()})
        try:
            os.makedirs(CONFIG_DIR, exist_ok=True)
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(self.config, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def _restore_prefs(self):
        c = self.config
        idx = self.color_combo.findData(c.get("color", "Color"))
        if idx >= 0: self.color_combo.setCurrentIndex(idx)
        idx = self.format_combo.findText(c.get("format", "JPG"))
        if idx >= 0: self.format_combo.setCurrentIndex(idx)
        idx = self.dpi_combo.findData(c.get("dpi", 300))
        if idx >= 0: self.dpi_combo.setCurrentIndex(idx)
        idx = self.paper_combo.findText(c.get("paper", "A4"))
        if idx >= 0: self.paper_combo.setCurrentIndex(idx)
        if c.get("orientation") == "Landscape":
            self.orient_combo.setCurrentIndex(1)
        self.custom_w.setValue(int(c.get("custom_w", 210)))
        self.custom_h.setValue(int(c.get("custom_h", 297)))
        self.quality.setValue(int(c.get("quality", 90)))
        self.quality_label.setText(f"JPG 质量：{self.quality.value()}")

    def _bind_prefs(self):
        for w in (self.color_combo, self.format_combo, self.dpi_combo,
                  self.paper_combo, self.orient_combo):
            w.currentIndexChanged.connect(self.on_pref_changed)
        for w in (self.custom_w, self.custom_h, self.quality):
            w.valueChanged.connect(self.on_pref_changed)
        self.folder_edit.textChanged.connect(lambda _: self.save_config())

    def on_pref_changed(self, *_):
        self.quality_label.setText(f"JPG 质量：{self.quality.value()}")
        self.update_estimate()
        self.save_config()

    def orientation(self):
        return "Landscape" if self.orient_combo.currentIndex() == 1 else "Portrait"

    def current(self):
        return self.combo.currentText()

    def current_info(self):
        return next((p for p in self.printers if p["name"] == self.current()), None)

    # ----- 主题 -----
    def apply_theme(self):
        if self.dark:
            bg, fg, card, muted, border, accent = "#0d1117", "#e6edf3", "#151b23", "#9198a1", "#3d444d", "#1f6feb"
            self.theme_btn.setText("☀ 浅色")
        else:
            bg, fg, card, muted, border, accent = "#ffffff", "#1f2328", "#f6f8fa", "#59636e", "#d1d9e0", "#0969da"
            self.theme_btn.setText("🌙 深色")
        self.setStyleSheet(f"""
            QMainWindow,QWidget{{background:{bg};color:{fg};
              font-family:'Segoe UI','Microsoft YaHei','PingFang SC','Noto Sans CJK SC',sans-serif}}
            #title{{font-size:26px;font-weight:700}} #section{{font-size:17px;font-weight:700}}
            #muted{{color:{muted}}} #footer{{color:{muted};font-size:13px}}
            #footer a{{color:{accent};text-decoration:none}}
            #big{{font-size:22px;font-weight:700}}
            #card{{background:{card};border:1px solid {border};border-radius:12px;padding:10px}}
            QLabel,QCheckBox{{background:transparent}}
            QPushButton{{background:{card};color:{fg};border:1px solid {border};
              border-radius:8px;padding:9px 14px}}
            QPushButton:hover{{border-color:{accent}}}
            QPushButton:disabled{{color:{muted}}}
            QComboBox,QLineEdit,QSpinBox{{background:{card};color:{fg};
              border:1px solid {border};border-radius:8px;padding:8px}}
            QTableWidget{{background:{card};color:{fg};border:1px solid {border};
              border-radius:8px;gridline-color:{border}}}
            QHeaderView::section{{background:{bg};color:{fg};border:0;padding:6px}}
            QScrollArea{{border:0}}
        """)

    def toggle_theme(self):
        self.dark = not self.dark
        self.apply_theme(); self.save_config()

    # ----- 异步 -----
    def run_task(self, fn, on_ok, button=None):
        if button is not None:
            button.setEnabled(False)
            old = button.text(); button.setText("处理中…")
        else:
            old = None
        worker = Worker(fn)
        def finished(result):
            if button is not None:
                button.setEnabled(True); button.setText(old)
            ok, value = result
            if ok:
                on_ok(value)
            else:
                QMessageBox.warning(self, "失败", str(value))
            if worker in self.workers:
                self.workers.remove(worker)
        worker.done.connect(finished)
        self.workers.append(worker)
        worker.start()

    def simple_action(self, fn, button):
        if not self.current():
            QMessageBox.warning(self, "无打印机", "未检测到打印机。"); return
        def ok(msg):
            QMessageBox.information(self, "完成", msg)
            self.reload()
        self.run_task(fn, ok, button)


    # ----- 打印机/队列 -----
    def reload(self):
        def work():
            printers = list_printers()
            return printers
        def ok(printers):
            self.printers = printers
            names = [p["name"] for p in printers]
            cur = self.current() or self.config.get("printer", "")
            self.combo.blockSignals(True)
            self.combo.clear(); self.combo.addItems(names)
            pick = cur if cur in names else next(
                (p["name"] for p in printers if p["default"]),
                names[0] if names else "")
            if pick:
                self.combo.setCurrentText(pick)
            self.combo.blockSignals(False)
            self.refresh_info()
        self.run_task(work, ok, self.reload_btn)

    def on_printer_changed(self, _):
        self.refresh_info()
        self.save_config()

    def refresh_info(self):
        info = self.current_info()
        if not info:
            self.c_status.value.setText("⚠️ 未检测到打印机")
            self.info_label.setText("请确认驱动已安装、USB 已连接；没装驱动可到 ps.koyi.uk 查官方链接。")
            self.c_jobs.value.setText("0")
            self.jobs = []; self._fill_queue()
            return
        self.c_status.value.setText(("✅ " if info["ok"] else "⚠️ ") + info["status"])
        self.info_label.setText(
            f"驱动：{info['driver']}　端口：{info['port']}　"
            f"默认打印机：{'是' if info['default'] else '否'}　建议：{info['advice']}")
        name = info["name"]
        def ok(jobs):
            if self.current() != name:
                return
            self.jobs = jobs
            self.c_jobs.value.setText(str(len(jobs)))
            self._fill_queue()
        self.run_task(lambda: list_jobs(name), ok)

    def _fill_queue(self):
        self.queue_table.setRowCount(len(self.jobs))
        for row, job in enumerate(self.jobs):
            for col, key in enumerate(("document", "owner", "pages", "submitted", "status")):
                self.queue_table.setItem(row, col, QTableWidgetItem(str(job.get(key, ""))))

    def cancel_selected(self):
        row = self.queue_table.currentRow()
        if row < 0 or row >= len(self.jobs):
            QMessageBox.warning(self, "取消作业", "请先在队列里选中一个作业。"); return
        job_id = self.jobs[row]["id"]; printer = self.current()
        self.simple_action(lambda: cancel_job(printer, job_id), self.cancel_btn)

    def clear_queue(self):
        if not self.current():
            QMessageBox.warning(self, "无打印机", "未检测到打印机。"); return
        if QMessageBox.question(self, "清空队列",
                                f"确定取消「{self.current()}」队列中的全部作业？") != QMessageBox.Yes:
            return
        printer = self.current()
        self.simple_action(lambda: clear_jobs(printer), self.clear_btn)

    def open_system_queue(self):
        try:
            if IS_WIN:
                os.startfile("control", "printers")
            elif platform.system() == "Darwin":
                subprocess.Popen(["open", "/System/Library/PreferencePanes/PrintAndScan.prefPane"])
            else:
                subprocess.Popen(["system-config-printer"])
        except Exception:
            QMessageBox.information(self, "队列", "请在系统设置 → 打印机中查看队列。")

    def test_page(self):
        info = self.current_info()
        if not info:
            QMessageBox.warning(self, "无打印机", "未检测到打印机。"); return
        self.simple_action(
            lambda: print_test_page(info["name"], info["driver"], info["port"]),
            self.test_btn)

    # ----- 扫描 -----
    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "选择扫描保存文件夹",
                                                  self.folder_edit.text())
        if folder:
            self.folder_edit.setText(folder)

    def scan_params(self):
        return {
            "color": self.color_combo.currentData(),
            "fmt": self.format_combo.currentText(),
            "dpi": int(self.dpi_combo.currentData()),
            "paper": self.paper_combo.currentText(),
            "orientation": self.orientation(),
            "custom_w": self.custom_w.value(),
            "custom_h": self.custom_h.value(),
            "quality": self.quality.value(),
            "folder": self.folder_edit.text().strip() or os.path.join(
                os.path.expanduser("~"), "Desktop", "扫描"),
        }

    def update_estimate(self):
        p = self.scan_params()
        w, h, raw_mb, text = estimate_scan(p["paper"], p["orientation"], p["dpi"],
                                            p["color"], p["fmt"],
                                            p["custom_w"], p["custom_h"])
        extra = ""
        if p["paper"] == "Auto":
            extra = "（Auto 按 A4 预估，实际以设备幅面为准）"
        if p["fmt"] == "BMP":
            extra += " BMP 未压缩，文件较大。"
        self.estimate_label.setText(f"预计像素：{w} × {h} px；文件大小：{text}{extra}")

    def scan(self):
        p = self.scan_params()
        w, h, raw_mb, _ = estimate_scan(p["paper"], p["orientation"], p["dpi"],
                                        p["color"], p["fmt"],
                                        p["custom_w"], p["custom_h"])
        try:
            os.makedirs(p["folder"], exist_ok=True)
            free_mb = shutil.disk_usage(p["folder"]).free / 1024 / 1024
        except OSError as e:
            QMessageBox.warning(self, "保存文件夹", f"无法使用保存文件夹：{e}"); return
        if free_mb < raw_mb:
            QMessageBox.warning(self, "磁盘空间",
                                f"目标磁盘只剩约 {free_mb:.0f} MB，不够预计的 {raw_mb:.0f} MB，"
                                "请换目录或降低 DPI。")
            return
        if raw_mb > 100 and QMessageBox.question(
                self, "大文件确认",
                f"预计未压缩约 {raw_mb:.0f} MB（{w}×{h} px），扫描较慢且占内存/磁盘。继续？") != QMessageBox.Yes:
            return
        multipage = self.multipage.isChecked() and p["fmt"] == "PDF"
        if self.multipage.isChecked() and p["fmt"] != "PDF":
            QMessageBox.information(self, "多页合并", "多页合并仅支持 PDF，本次按单页保存。")

        def work():
            if IS_WIN:
                img, actual_dpi, warnings = scan_windows(
                    p["dpi"], p["color"], p["paper"], p["orientation"],
                    p["custom_w"], p["custom_h"])
            else:
                img, actual_dpi, warnings = scan_unix(
                    p["dpi"], p["color"], p["paper"], p["orientation"],
                    p["custom_w"], p["custom_h"])
            img = convert_color(img, p["color"])
            if multipage:
                return {"multipage": True, "image": img, "dpi": actual_dpi,
                        "warnings": warnings, "params": p}
            path = unique_path(p["folder"], p["fmt"])
            if p["fmt"] == "PDF":
                save_pdf([img], path, actual_dpi)
            else:
                save_image(img, path, p["fmt"], p["quality"], actual_dpi)
            return {"multipage": False, "image": img, "dpi": actual_dpi,
                    "warnings": warnings, "path": path, "params": p}

        def ok(result):
            img = result["image"]
            self.last_image = img
            pix = QPixmap.fromImage(img).scaled(520, 360, Qt.KeepAspectRatio,
                                                Qt.SmoothTransformation)
            self.preview.setPixmap(pix)
            warn = ("；注意：" + "；".join(result["warnings"])) if result["warnings"] else ""
            if result["multipage"]:
                self.pending_pages.append(img)
                self.pending_dpi = result["dpi"]
                self.rotate_btn.setEnabled(False)
                self.finish_btn.setEnabled(True)
                self.finish_btn.setText(f"完成合并 PDF（已扫 {len(self.pending_pages)} 页）")
                self.scan_result.setText(
                    f"第 {len(self.pending_pages)} 页已扫（{img.width()}×{img.height()} px，"
                    f"实际 DPI {result['dpi']}），继续扫描或点「完成合并 PDF」。{warn}")
                return
            path = result["path"]
            self.last_scan = (path, p["fmt"], p["quality"], result["dpi"])
            self.rotate_btn.setEnabled(p["fmt"] != "PDF")
            size_mb = os.path.getsize(path) / 1024 / 1024
            self.scan_result.setText(
                f"已保存：{path}；实际 {img.width()}×{img.height()} px，"
                f"实际 DPI {result['dpi']}，大小 {size_mb:.2f} MB。{warn}")
            QMessageBox.information(self, "扫描完成", f"文件已保存：\n{path}")

        self.run_task(work, ok, self.scan_btn)

    def finish_multipage(self):
        if not self.pending_pages:
            return
        p = self.scan_params()
        path = unique_path(p["folder"], "PDF")
        pages = list(self.pending_pages); dpi = self.pending_dpi
        def work():
            save_pdf(pages, path, dpi)
            return path
        def ok(saved):
            self.pending_pages = []
            self.finish_btn.setEnabled(False)
            self.finish_btn.setText("完成合并 PDF")
            size_mb = os.path.getsize(saved) / 1024 / 1024
            self.scan_result.setText(f"多页 PDF 已保存：{saved}（{len(pages)} 页，{size_mb:.2f} MB）")
            QMessageBox.information(self, "合并完成", f"文件已保存：\n{saved}")
        self.run_task(work, ok, self.finish_btn)

    def rotate_last(self):
        if self.last_image is None or not self.last_scan:
            return
        path, fmt, quality, dpi = self.last_scan
        img = self.last_image.transformed(QTransform().rotate(90))
        try:
            save_image(img, path, fmt, quality, dpi)
        except Exception as e:
            QMessageBox.warning(self, "旋转失败", str(e)); return
        self.last_image = img
        self.preview.setPixmap(QPixmap.fromImage(img).scaled(
            520, 360, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.scan_result.setText(f"已旋转并保存：{path}（{img.width()}×{img.height()} px）")

    def open_folder(self):
        folder = self.scan_params()["folder"]
        os.makedirs(folder, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    # ----- 自检 -----
    def run_diagnostics(self):
        info = self.current_info()
        def work():
            checks = []
            printers = list_printers()
            checks.append(("已识别打印机", bool(printers), f"数量：{len(printers)}"))
            if info:
                checks.append(("驱动与端口", info["driver"] != "驱动未提供",
                               f"驱动：{info['driver']}；端口：{info['port']}"))
                checks.append(("打印机状态", info["ok"],
                               f"{info['status']}；{info['advice']}"))
                jobs = list_jobs(info["name"])
                checks.append(("打印队列", True, f"当前作业：{len(jobs)}"))
            else:
                checks.append(("驱动与端口", False, "未选中/未检测到打印机"))
            if IS_WIN:
                try:
                    import pythoncom
                    import win32com.client
                    pythoncom.CoInitialize()
                    try:
                        manager = win32com.client.Dispatch("WIA.DeviceManager")
                        n = sum(1 for i in manager.DeviceInfos if int(i.Type) == 1)
                    finally:
                        pythoncom.CoUninitialize()
                    checks.append(("WIA 扫描仪", n > 0, f"扫描仪数量：{n}"))
                except Exception as e:
                    checks.append(("WIA 扫描仪", False, str(e)))
            else:
                checks.append(("scanimage (SANE)", bool(shutil.which("scanimage")),
                               shutil.which("scanimage") or "未找到，请装 sane-utils/sane-backends"))
                checks.append(("CUPS (lpstat)", bool(shutil.which("lpstat")),
                               shutil.which("lpstat") or "未找到 CUPS 客户端"))
            folder = self.scan_params()["folder"]
            try:
                os.makedirs(folder, exist_ok=True)
                free_mb = shutil.disk_usage(folder).free / 1024 / 1024
                checks.append(("扫描保存目录", True, f"{folder}；可用约 {free_mb:.0f} MB"))
            except OSError as e:
                checks.append(("扫描保存目录", False, str(e)))
            return checks
        def ok(checks):
            self.diagnostics = checks
            self.diag_label.setText("\n".join(
                f"{'✓' if passed else '✗'} {name}：{detail}"
                for name, passed, detail in checks))
        self.run_task(work, ok, self.diag_btn)

    def export_log(self):
        default = f"printer_toolkit_diag_{datetime.datetime.now():%Y%m%d_%H%M%S}.txt"
        path, _ = QFileDialog.getSaveFileName(self, "导出诊断日志", default,
                                              "文本文件 (*.txt)")
        if not path:
            return
        lines = ["Printer 打印机工具箱 诊断日志",
                 f"时间：{datetime.datetime.now():%Y-%m-%d %H:%M:%S}",
                 f"系统：{platform.platform()}",
                 f"打印机：{self.current() or '未检测到'}", ""]
        if self.diagnostics:
            lines += [f"{'✓' if ok else '✗'} {name}：{detail}"
                      for name, ok, detail in self.diagnostics]
        else:
            lines.append("尚未运行自检。")
        lines.append("")
        lines.append("（日志不含文档名、扫描内容等个人文件信息）")
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        QMessageBox.information(self, "诊断日志", f"日志已导出：\n{path}")

    def closeEvent(self, event):
        self.save_config()
        super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = Win()
    win.show()
    sys.exit(app.exec())
