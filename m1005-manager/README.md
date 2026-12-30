# Printer 打印机工具箱
GitHub 风格配色（深色 #0d1117，非纯黑），枚举系统打印机下拉选择，状态说人话（就绪/离线/缺纸/卡纸/盖子打开…并给建议）、驱动/端口/默认打印机、队列列表（取消单个/清空/暂停/恢复）、正式测试页（色块/灰阶/字号/细线）、一键自检与诊断日志导出、偏好记忆（主题/打印机/扫描参数）。
扫描面板对标系统扫描应用：彩色/灰度/黑白，BMP/JPG/TIF/PNG/PDF，100/150/200/300/600/1200 DPI，A4/A5/Letter/Legal/Auto/自定义纸张与方向，JPG 质量滑杆，实时预计像素与文件大小（超 100 MB 确认、磁盘不足拦截），扫后预览/旋转，PDF 多页合并。实际 DPI 以设备读回为准并如实显示，不悄悄降档。
硒鼓/墨盒余量与总打印页数普通驱动读不到时显示「驱动未提供」，不推算、不编造。
Windows 用 pywin32 + WIA 扫描；macOS/Linux 用 CUPS 打印 + SANE scanimage 扫描（Linux 装 sane-utils，macOS 可用 brew install sane-backends）。程序不联网、不上传，链接点击才打开浏览器；不打包任何厂商驱动，没装驱动到 ps.koyi.uk 查官方链接索引。
运行：`pip install -r requirements.txt` 后 `python main.py`
下载（[Releases](https://github.com/koyen-US/printer-toolkit/releases)）：
- Windows：[Printer-Toolbox.exe](https://github.com/koyen-US/printer-toolkit/releases/latest/download/Printer-Toolbox.exe)（免安装；旧系统见 Legacy 版）
- macOS Intel：[Printer-Toolbox-mac-x64.dmg](https://github.com/koyen-US/printer-toolkit/releases/latest/download/Printer-Toolbox-mac-x64.dmg)；Apple 芯片：[Printer-Toolbox-mac-arm64.dmg](https://github.com/koyen-US/printer-toolkit/releases/latest/download/Printer-Toolbox-mac-arm64.dmg)（首次右键→打开）
- Linux：[Printer-Toolbox-linux-x86_64.AppImage](https://github.com/koyen-US/printer-toolkit/releases/latest/download/Printer-Toolbox-linux-x86_64.AppImage)（chmod +x 后运行）
打包：GitHub Actions（Printer Toolbox workflow）三平台自动打包并发布到 Releases。
Built with Muse (Meta AI)。细节面板参考豆包版并经审查修正（跨平台、WIA 参数读回、假数据删除）。
