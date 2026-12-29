# Printer 打印机工具箱
GitHub 风格配色（深色 #0d1117），枚举系统打印机下拉选择，状态 ✅/队列/测试页，真扫描保存到桌面「扫描」文件夹。
Windows 用 WIA 扫描；macOS/Linux 用 CUPS 打印 + SANE scanimage 扫描（Linux 装 sane-utils，macOS 可用 brew install sane-backends）。
运行：`pip install -r requirements.txt` 后 `python main.py`
下载（[Releases](https://github.com/koyen-US/printer-toolkit/releases)）：
- Windows：[Printer-Toolbox.exe](https://github.com/koyen-US/printer-toolkit/releases/latest/download/Printer-Toolbox.exe)（免安装；旧系统见 Legacy 版）
- macOS Intel：[Printer-Toolbox-mac-x64.dmg](https://github.com/koyen-US/printer-toolkit/releases/latest/download/Printer-Toolbox-mac-x64.dmg)；Apple 芯片：[Printer-Toolbox-mac-arm64.dmg](https://github.com/koyen-US/printer-toolkit/releases/latest/download/Printer-Toolbox-mac-arm64.dmg)（首次右键→打开）
- Linux：[Printer-Toolbox-linux-x86_64.AppImage](https://github.com/koyen-US/printer-toolkit/releases/latest/download/Printer-Toolbox-linux-x86_64.AppImage)（chmod +x 后运行）
打包：GitHub Actions（Printer Toolbox workflow）三平台自动打包并发布到 Releases。
Built with Muse (Meta AI).
