# Printer 打印机工具箱（旧系统版）

.NET Framework 4.0 WinForms 单文件 exe，几百 KB，免安装。
功能同现版（PySide6）：枚举系统打印机下拉选择、状态/打印队列、打印测试页、
WIA 扫描保存到桌面「扫描」文件夹、GitHub 风格配色（深色 `#0d1117` 非纯黑）明暗切换、
底部 ps.koyi.uk / GitHub 链接。旧系统没有彩色 emoji，状态标记用 ✓ / ! 代替。

## 下载

**[⬇️ Printer-Toolbox-Legacy.exe](https://github.com/koyen-US/printer-toolkit/releases/latest/download/Printer-Toolbox-Legacy.exe)**
（Releases 最新版，双击运行；首次可能弹 SmartScreen，点「仍要运行」）

Win10/11 也可以用这一版，或用现版
[Printer-Toolbox.exe](https://github.com/koyen-US/printer-toolkit/releases/latest/download/Printer-Toolbox.exe)。

## 支持系统

| 系统 | 支持 | 说明 |
|---|---|---|
| Windows XP SP3 | ✅ | 需 .NET Framework 4.0（见下）；扫描见下方说明 |
| Windows Vista SP1+ | ✅ | 需 .NET Framework 4.0 |
| Windows 7 / 8 / 8.1 | ✅ | Win8/8.1 内置 .NET 4.x，Win7 可能需装 4.0 |
| Windows Server 2003 / 2008 / 2012 / 2016 / 2019 / 2022 / 2025 | ✅ | 2003/2008 需装 .NET 4.0，2012 起内置 |
| Windows 10 / 11 | ✅ | 内置 .NET 4.x，直接运行 |

## .NET Framework 4.0（XP/Vista/Win7 没装时）

国内 XP/Win7 镜像大多已预装。没装时双击 exe 会提示，先装微软官方版：
https://www.microsoft.com/en-us/download/details.aspx?id=17718

## 扫描说明

扫描走 WIA（调用已装驱动）。Vista 起系统自带 WIA 自动化组件；
**Windows XP 默认没有**，点「扫描到桌面」会友好提示，请改用驱动自带的扫描程序。
打印、状态、队列、测试页在 XP 上正常。

## 打包

GitHub Actions workflow `build-legacy.yml`（内容见本目录 `build-legacy.yml.txt`，
需手动放到仓库 `.github/workflows/build-legacy.yml`）：
用 .NET Framework 4.0 参考程序集 + 系统自带 csc.exe 编译 x86 单文件 exe，
自动发布到 Releases（与现版同一个 Release，文件名为 `Printer-Toolbox-Legacy.exe`）。

本地编译（装了 .NET Framework 4.0 的 Windows）：
`C:\Windows\Microsoft.NET\Framework\v4.0.30319\csc.exe /target:winexe /platform:x86 /out:Printer-Toolbox-Legacy.exe /reference:System.dll /reference:System.Drawing.dll /reference:System.Windows.Forms.dll Program.cs AssemblyInfo.cs`

Built with Muse (Meta AI).
