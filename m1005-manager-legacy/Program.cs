// Printer 打印机工具箱（旧系统版）— .NET Framework 4.0 WinForms，单文件 exe。
// 覆盖 Windows XP SP3 / Vista SP1 / 7 / 8 / 8.1 / Server 2003+ / 10 / 11。
// 功能同 PySide6 现版：枚举打印机下拉选择、状态/队列、测试页、WIA 扫描、
// GitHub 风格配色（深色 #0d1117 非纯黑）+ 明暗切换、底部链接。
// 旧系统无彩色 emoji，状态标记用文字 ✓ / ! 代替。
// Built with Muse (Meta AI).
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Printing;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace PrinterToolboxLegacy
{
    internal static class Program
    {
        [STAThread]
        private static void Main()
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new MainForm());
        }
    }

    // ---------- winspool 状态/队列 ----------
    internal static class PrinterNative
    {
        [DllImport("winspool.drv", CharSet = CharSet.Auto, SetLastError = true)]
        private static extern bool OpenPrinter(string name, out IntPtr handle, IntPtr defaults);

        [DllImport("winspool.drv", SetLastError = true)]
        private static extern bool ClosePrinter(IntPtr handle);

        [DllImport("winspool.drv", CharSet = CharSet.Auto, SetLastError = true)]
        private static extern bool GetPrinter(IntPtr handle, int level, IntPtr buffer, int size, out int needed);

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Auto)]
        private struct PrinterInfo2
        {
            public IntPtr pServerName;
            public IntPtr pPrinterName;
            public IntPtr pShareName;
            public IntPtr pPortName;
            public IntPtr pDriverName;
            public IntPtr pComment;
            public IntPtr pLocation;
            public IntPtr pDevMode;
            public IntPtr pSepFile;
            public IntPtr pPrintProcessor;
            public IntPtr pDatatype;
            public IntPtr pParameters;
            public IntPtr pSecurityDescriptor;
            public uint Attributes;
            public uint Priority;
            public uint DefaultPriority;
            public uint StartTime;
            public uint UntilTime;
            public uint Status;
            public uint cJobs;
            public uint AveragePPM;
        }

        public class Info
        {
            public string Status = "未知";
            public string Jobs = "—";
            public bool Ok;
        }

        public static Info Query(string name)
        {
            Info info = new Info();
            if (string.IsNullOrEmpty(name))
            {
                info.Status = "未检测到打印机";
                return info;
            }
            IntPtr handle;
            if (!OpenPrinter(name, out handle, IntPtr.Zero))
            {
                info.Status = "未检测到/驱动未就绪";
                return info;
            }
            try
            {
                int needed;
                GetPrinter(handle, 2, IntPtr.Zero, 0, out needed);
                if (needed <= 0)
                {
                    info.Status = "未检测到/驱动未就绪";
                    return info;
                }
                IntPtr buffer = Marshal.AllocHGlobal(needed);
                try
                {
                    int used;
                    if (!GetPrinter(handle, 2, buffer, needed, out used))
                    {
                        info.Status = "未检测到/驱动未就绪";
                        return info;
                    }
                    PrinterInfo2 pi = (PrinterInfo2)Marshal.PtrToStructure(buffer, typeof(PrinterInfo2));
                    info.Jobs = pi.cJobs.ToString();
                    info.Ok = pi.Status == 0;
                    info.Status = Describe(pi.Status);
                    return info;
                }
                finally
                {
                    Marshal.FreeHGlobal(buffer);
                }
            }
            finally
            {
                ClosePrinter(handle);
            }
        }

        private static string Describe(uint status)
        {
            if (status == 0) return "就绪";
            List<string> parts = new List<string>();
            if ((status & 0x00000080) != 0) parts.Add("脱机");
            if ((status & 0x00000010) != 0) parts.Add("缺纸");
            if ((status & 0x00000008) != 0) parts.Add("卡纸");
            if ((status & 0x00040000) != 0) parts.Add("无硒鼓/墨水");
            if ((status & 0x00020000) != 0) parts.Add("硒鼓/墨水低");
            if ((status & 0x00400000) != 0) parts.Add("盖子打开");
            if ((status & 0x00000001) != 0) parts.Add("已暂停");
            if ((status & 0x00000002) != 0) parts.Add("错误");
            if ((status & 0x00000400) != 0) parts.Add("打印中");
            if ((status & 0x00000200) != 0) parts.Add("忙");
            if ((status & 0x00002000) != 0) parts.Add("等待");
            if ((status & 0x00010000) != 0) parts.Add("预热中");
            if ((status & 0x00100000) != 0) parts.Add("需要人工干预");
            if (parts.Count == 0) return "状态码 " + status.ToString();
            return string.Join("、", parts.ToArray());
        }
    }

    // ---------- WIA 扫描（后期绑定 COM，XP 无 wiaaut.dll 时友好提示） ----------
    internal static class WiaScan
    {
        private const string JpegFormat = "{B96B3CAB-0728-11D3-9D7B-0000F81EF32E}";

        public static string ScanToFolder(string saveDir)
        {
            Type dialogType = Type.GetTypeFromProgID("WIA.CommonDialog");
            if (dialogType == null)
            {
                throw new InvalidOperationException(
                    "本机没有 WIA 扫描组件（Windows XP 默认不带）。\n" +
                    "请用驱动自带的扫描程序，或在 Vista/Win7 以上系统使用本功能。");
            }
            object dialog = Activator.CreateInstance(dialogType);
            // ShowSelectDevice(1=扫描仪, 总是显示选择框, 不用 UI 向导)
            object device = Call(dialog, "ShowSelectDevice", 1, true, false);
            if (device == null)
                throw new InvalidOperationException("未选择扫描设备（请确认驱动已安装、设备已连接）");

            object items = Get(device, "Items");
            object item = Call(items, "Item", 1); // COM 集合从 1 开始
            if (item == null)
                throw new InvalidOperationException("扫描设备没有可用的扫描项");

            object image = Call(dialog, "ShowTransfer", item, JpegFormat);
            if (image == null)
                throw new InvalidOperationException("扫描取消或无图像");

            Directory.CreateDirectory(saveDir);
            string path = Path.Combine(saveDir,
                "scan-" + DateTime.Now.ToString("yyyyMMdd-HHmmss") + ".jpg");
            Call(image, "SaveFile", path);
            return path;
        }

        private static object Call(object target, string method, params object[] args)
        {
            return target.GetType().InvokeMember(method,
                BindingFlags.InvokeMethod, null, target, args);
        }

        private static object Get(object target, string property)
        {
            return target.GetType().InvokeMember(property,
                BindingFlags.GetProperty, null, target, null);
        }
    }

    // ---------- 卡片 ----------
    internal class Card : Panel
    {
        public readonly Label ValueLabel;
        private readonly Label titleLabel;
        public Color BorderColor = Color.Gray;

        public Card(string title, string value)
        {
            Height = 92;
            titleLabel = new Label();
            titleLabel.Text = title;
            titleLabel.AutoSize = true;
            titleLabel.Location = new Point(16, 14);
            ValueLabel = new Label();
            ValueLabel.Text = value;
            ValueLabel.AutoSize = true;
            ValueLabel.Location = new Point(16, 40);
            Controls.Add(titleLabel);
            Controls.Add(ValueLabel);
        }

        public Label TitleLabel { get { return titleLabel; } }

        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            using (Pen pen = new Pen(BorderColor))
            {
                e.Graphics.DrawRectangle(pen, 0, 0, Width - 1, Height - 1);
            }
        }
    }

    // ---------- 主窗口 ----------
    internal class MainForm : Form
    {
        private readonly ComboBox printerCombo = new ComboBox();
        private readonly Card statusCard = new Card("状态", "—");
        private readonly Card jobsCard = new Card("打印队列", "—");
        private readonly Card pagesCard = new Card("总打印页数", "14,934*");
        private readonly Card tonerCard = new Card("硒鼓余量", "估算中");
        private readonly Label titleLabel = new Label();
        private readonly Label subLabel = new Label();
        private readonly Label printerLabel = new Label();
        private readonly Label noteLabel = new Label();
        private readonly Button themeButton = new Button();
        private readonly List<Button> actionButtons = new List<Button>();
        private readonly List<Card> cards = new List<Card>();
        private readonly LinkLabel psLink = new LinkLabel();
        private readonly LinkLabel githubLink = new LinkLabel();
        private readonly Label footerLabel = new Label();
        private bool dark = true;

        public MainForm()
        {
            Text = "Printer 打印机工具箱（旧系统版）";
            Width = 920;
            Height = 640;
            MinimumSize = new Size(720, 520);
            StartPosition = FormStartPosition.CenterScreen;
            Font = PickFont(10f);

            titleLabel.Text = "Printer 打印机工具箱";
            titleLabel.Font = PickFont(20f, FontStyle.Bold);
            titleLabel.AutoSize = true;
            titleLabel.Location = new Point(28, 22);
            Controls.Add(titleLabel);

            themeButton.Text = "明 / 暗";
            themeButton.Size = new Size(84, 34);
            themeButton.Anchor = AnchorStyles.Top | AnchorStyles.Right;
            themeButton.Click += delegate { dark = !dark; ApplyTheme(); };
            Controls.Add(themeButton);

            subLabel.Text = "旧系统版 · XP / Vista / Win7 / 8 / 8.1 / Server · 本地管理 · 链接点击才打开浏览器";
            subLabel.AutoSize = true;
            subLabel.Location = new Point(28, 66);
            Controls.Add(subLabel);

            printerLabel.Text = "打印机：";
            printerLabel.AutoSize = true;
            printerLabel.Location = new Point(28, 104);
            Controls.Add(printerLabel);

            printerCombo.DropDownStyle = ComboBoxStyle.DropDownList;
            printerCombo.Location = new Point(96, 100);
            printerCombo.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
            printerCombo.SelectedIndexChanged += delegate { RefreshStatus(); };
            Controls.Add(printerCombo);

            cards.Add(statusCard);
            cards.Add(jobsCard);
            cards.Add(pagesCard);
            cards.Add(tonerCard);
            foreach (Card card in cards)
            {
                card.ValueLabel.Font = PickFont(17f, FontStyle.Bold);
                Controls.Add(card);
            }

            noteLabel.Text = "* 页数为自检页读数（M1005）；硒鼓余量驱动读不到时不编造。";
            noteLabel.AutoSize = true;
            Controls.Add(noteLabel);

            AddAction("刷新状态", delegate { ReloadPrinters(); });
            AddAction("打印测试页", delegate { PrintTestPage(); });
            AddAction("扫描到桌面", delegate { Scan(); });
            AddAction("打开打印队列", delegate { OpenQueue(); });

            footerLabel.Text = "没装驱动？";
            footerLabel.AutoSize = true;
            Controls.Add(footerLabel);
            psLink.Text = "ps.koyi.uk 驱动索引";
            psLink.AutoSize = true;
            psLink.LinkClicked += delegate { OpenUrl("https://ps.koyi.uk"); };
            Controls.Add(psLink);
            githubLink.Text = "GitHub printer-toolkit";
            githubLink.AutoSize = true;
            githubLink.LinkClicked += delegate { OpenUrl("https://github.com/koyen-US/printer-toolkit"); };
            Controls.Add(githubLink);

            Resize += delegate { LayoutControls(); };
            LayoutControls();
            ApplyTheme();
            ReloadPrinters();
        }

        private static Font PickFont(float size)
        {
            return PickFont(size, FontStyle.Regular);
        }

        private static Font PickFont(float size, FontStyle style)
        {
            // XP 无微软雅黑时回退宋体
            string[] names = new string[] { "Microsoft YaHei", "微软雅黑", "SimSun", "宋体" };
            foreach (string name in names)
            {
                Font font = new Font(name, size, style);
                if (string.Equals(font.Name, name, StringComparison.OrdinalIgnoreCase))
                    return font;
                font.Dispose();
            }
            return new Font(FontFamily.GenericSansSerif, size, style);
        }

        private void AddAction(string text, EventHandler handler)
        {
            Button button = new Button();
            button.Text = text;
            button.Size = new Size(150, 42);
            button.FlatStyle = FlatStyle.Flat;
            button.Click += handler;
            actionButtons.Add(button);
            Controls.Add(button);
        }

        private void LayoutControls()
        {
            int margin = 28;
            int contentWidth = ClientSize.Width - margin * 2;
            themeButton.Location = new Point(ClientSize.Width - margin - themeButton.Width, 24);
            printerCombo.Width = contentWidth - (printerCombo.Left - margin);

            int gap = 14;
            int cardWidth = (contentWidth - gap) / 2;
            int cardTop = 148;
            for (int i = 0; i < cards.Count; i++)
            {
                int col = i % 2;
                int row = i / 2;
                cards[i].Location = new Point(margin + col * (cardWidth + gap),
                    cardTop + row * (cards[i].Height + gap));
                cards[i].Width = cardWidth;
            }
            int noteTop = cardTop + 2 * (statusCard.Height + gap) + 2;
            noteLabel.Location = new Point(margin, noteTop);

            int buttonTop = noteTop + 34;
            int buttonWidth = (contentWidth - gap * (actionButtons.Count - 1)) / actionButtons.Count;
            for (int i = 0; i < actionButtons.Count; i++)
            {
                actionButtons[i].Location = new Point(margin + i * (buttonWidth + gap), buttonTop);
                actionButtons[i].Width = buttonWidth;
            }

            int footerTop = ClientSize.Height - 42;
            int total = footerLabel.Width + 6 + psLink.Width + 18 + githubLink.Width;
            int x = (ClientSize.Width - total) / 2;
            footerLabel.Location = new Point(x, footerTop);
            psLink.Location = new Point(x + footerLabel.Width + 6, footerTop);
            githubLink.Location = new Point(psLink.Left + psLink.Width + 18, footerTop);
        }

        private void ApplyTheme()
        {
            Color bg, fg, cardBg, muted, border, accent;
            if (dark) // GitHub dark，非纯黑
            {
                bg = ColorTranslator.FromHtml("#0d1117");
                fg = ColorTranslator.FromHtml("#e6edf3");
                cardBg = ColorTranslator.FromHtml("#151b23");
                muted = ColorTranslator.FromHtml("#9198a1");
                border = ColorTranslator.FromHtml("#3d444d");
                accent = ColorTranslator.FromHtml("#4493f8");
            }
            else // GitHub light
            {
                bg = ColorTranslator.FromHtml("#ffffff");
                fg = ColorTranslator.FromHtml("#1f2328");
                cardBg = ColorTranslator.FromHtml("#f6f8fa");
                muted = ColorTranslator.FromHtml("#59636e");
                border = ColorTranslator.FromHtml("#d1d9e0");
                accent = ColorTranslator.FromHtml("#0969da");
            }
            BackColor = bg;
            titleLabel.ForeColor = fg;
            subLabel.ForeColor = muted;
            printerLabel.ForeColor = muted;
            noteLabel.ForeColor = muted;
            footerLabel.ForeColor = muted;
            psLink.LinkColor = accent;
            githubLink.LinkColor = accent;
            printerCombo.BackColor = cardBg;
            printerCombo.ForeColor = fg;
            themeButton.BackColor = cardBg;
            themeButton.ForeColor = fg;
            themeButton.FlatStyle = FlatStyle.Flat;
            themeButton.FlatAppearance.BorderColor = border;
            foreach (Card card in cards)
            {
                card.BackColor = cardBg;
                card.BorderColor = border;
                card.TitleLabel.ForeColor = muted;
                card.ValueLabel.ForeColor = fg;
                card.Invalidate();
            }
            foreach (Button button in actionButtons)
            {
                button.BackColor = cardBg;
                button.ForeColor = fg;
                button.FlatAppearance.BorderColor = border;
            }
        }

        private string SelectedPrinter
        {
            get { return printerCombo.SelectedItem == null ? "" : printerCombo.SelectedItem.ToString(); }
        }

        private void ReloadPrinters()
        {
            string current = SelectedPrinter;
            printerCombo.Items.Clear();
            foreach (string name in PrinterSettings.InstalledPrinters)
                printerCombo.Items.Add(name);

            string pick = "";
            if (current.Length > 0 && printerCombo.Items.Contains(current))
            {
                pick = current;
            }
            else
            {
                string defaultPrinter = new PrinterSettings().PrinterName;
                if (defaultPrinter != null && printerCombo.Items.Contains(defaultPrinter))
                    pick = defaultPrinter;
                else if (printerCombo.Items.Count > 0)
                    pick = printerCombo.Items[0].ToString();
            }
            if (pick.Length > 0)
                printerCombo.SelectedItem = pick;
            RefreshStatus();
        }

        private void RefreshStatus()
        {
            PrinterNative.Info info = PrinterNative.Query(SelectedPrinter);
            // 旧系统无彩色 emoji：✓ 表示就绪，! 表示异常
            statusCard.ValueLabel.Text = (info.Ok ? "✓ " : "! ") + info.Status;
            jobsCard.ValueLabel.Text = info.Jobs;
        }

        private void PrintTestPage()
        {
            string name = SelectedPrinter;
            if (name.Length == 0)
            {
                MessageBox.Show(this, "未检测到打印机。", "无打印机",
                    MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }
            try
            {
                using (PrintDocument doc = new PrintDocument())
                {
                    doc.PrinterSettings.PrinterName = name;
                    doc.DocumentName = "Printer Toolbox Test";
                    doc.PrintPage += delegate(object sender, PrintPageEventArgs e)
                    {
                        using (Font big = PickFont(22f, FontStyle.Bold))
                        using (Font normal = PickFont(12f))
                        {
                            e.Graphics.DrawString("Printer 打印机工具箱", big, Brushes.Black, 60, 60);
                            e.Graphics.DrawString("测试页", big, Brushes.Black, 60, 110);
                            e.Graphics.DrawString("打印机：" + name, normal, Brushes.Black, 60, 190);
                            e.Graphics.DrawString("时间：" + DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss"),
                                normal, Brushes.Black, 60, 225);
                            e.Graphics.DrawString("ps.koyi.uk 驱动索引 · Built with Muse (Meta AI)",
                                normal, Brushes.Black, 60, 260);
                        }
                    };
                    doc.Print();
                }
                MessageBox.Show(this, "测试页已发送到 " + name + "。", "已发送",
                    MessageBoxButtons.OK, MessageBoxIcon.Information);
                RefreshStatus();
            }
            catch (Exception ex)
            {
                MessageBox.Show(this, "无法打印：" + ex.Message, "失败",
                    MessageBoxButtons.OK, MessageBoxIcon.Warning);
            }
        }

        private void Scan()
        {
            string desktop = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
            string saveDir = Path.Combine(desktop, "扫描");
            try
            {
                string path = WiaScan.ScanToFolder(saveDir);
                MessageBox.Show(this, "已保存：\n" + path, "扫描完成",
                    MessageBoxButtons.OK, MessageBoxIcon.Information);
                try { Process.Start(saveDir); }
                catch { }
            }
            catch (Exception ex)
            {
                MessageBox.Show(this,
                    ex.Message + "\n\n请确认：驱动已安装、USB 已连接、系统里能看到扫描仪。",
                    "扫描失败", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            }
        }

        private void OpenQueue()
        {
            string name = SelectedPrinter;
            try
            {
                if (name.Length > 0)
                {
                    Process.Start("rundll32.exe",
                        "printui.dll,PrintUIEntry /o /n \"" + name.Replace("\"", "") + "\"");
                }
                else
                {
                    Process.Start("control.exe", "printers");
                }
            }
            catch
            {
                MessageBox.Show(this, "请在控制面板 → 打印机中查看队列。", "队列",
                    MessageBoxButtons.OK, MessageBoxIcon.Information);
            }
        }

        private static void OpenUrl(string url)
        {
            try { Process.Start(url); }
            catch { }
        }
    }
}
