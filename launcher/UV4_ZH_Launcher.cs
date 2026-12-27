using System;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Windows.Forms;

// Keil µVision 汉化启动器：原生菜单/对话框由同目录的 UV4.exe 负责；
// Windows/MFC 在运行时生成的属性表标准按钮由本进程即时改写为中文。
internal static class UV4ZhLauncher
{
    private const uint WM_SETTEXT = 0x000C;
    private const uint WM_GETTEXT = 0x000D;
    private const uint SMTO_ABORTIFHUNG = 0x0002;
    private const uint MessageTimeoutMs = 100;
    private const int GWL_STYLE = -16;
    private const int BS_TYPEMASK = 0xF;
    private const int BS_DEFPUSHBUTTON = 1;
    private const int MfcHelpId = 57670; // CSV 中多个对话框使用的 ID_HELP

    // 索引对应 Win32 的 IDOK 至 IDCONTINUE。仅在 ID 和英文标题同时匹配时翻译。
    private static readonly string[,] Captions = {
        { null, null },
        { "OK", "确定" }, { "Cancel", "取消" }, { "Abort", "中止" },
        { "Retry", "重试" }, { "Ignore", "忽略" }, { "Yes", "是" },
        { "No", "否" }, { "Close", "关闭" }, { "Help", "帮助" },
        { "Try Again", "重试" }, { "Continue", "继续" }
    };

    private delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);

    [DllImport("user32.dll")]
    private static extern bool EnumWindows(EnumWindowsProc callback, IntPtr lParam);

    [DllImport("user32.dll")]
    private static extern bool EnumChildWindows(IntPtr parent, EnumWindowsProc callback, IntPtr lParam);

    [DllImport("user32.dll")]
    private static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint processId);

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern int GetClassName(IntPtr hWnd, StringBuilder className, int maxCount);

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern int GetWindowLong(IntPtr hWnd, int index);

    [DllImport("user32.dll")]
    private static extern int GetDlgCtrlID(IntPtr hWnd);

    [DllImport("user32.dll")]
    private static extern bool IsWindowVisible(IntPtr hWnd);

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern IntPtr SendMessageTimeout(
        IntPtr hWnd, uint message, IntPtr wParam, [Out] StringBuilder lParam,
        uint flags, uint timeout, out IntPtr result);

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern IntPtr SendMessageTimeout(
        IntPtr hWnd, uint message, IntPtr wParam, string lParam,
        uint flags, uint timeout, out IntPtr result);

    private static string ReadClass(IntPtr hWnd)
    {
        StringBuilder value = new StringBuilder(128);
        GetClassName(hWnd, value, value.Capacity);
        return value.ToString();
    }

    private static bool InProcess(IntPtr hWnd, int childPid)
    {
        uint pid;
        return GetWindowThreadProcessId(hWnd, out pid) != 0 && pid == (uint)childPid;
    }

    private static string RuntimeCaption(int controlId, string original)
    {
        string expected = Captions[controlId, 0];
        string translated = Captions[controlId, 1];
        if (original == expected)
            return translated;

        // 保留原来的 Alt 助记键，如 O&K → 确定(&K)。不猜测自定义按钮的用途。
        int pos = original.IndexOf('&');
        if (pos < 0 || pos >= expected.Length || original.Remove(pos, 1) != expected
            || !char.IsLetter(expected[pos]))
            return null;
        return translated + "(&" + char.ToUpperInvariant(expected[pos]) + ")";
    }

    private static void LocalizeButtons(IntPtr dialog, int childPid)
    {
        EnumChildWindows(dialog, delegate(IntPtr child, IntPtr unused)
        {
            int controlId = GetDlgCtrlID(child);
            if (controlId == MfcHelpId)
                controlId = 9;
            if (controlId < 1 || controlId >= Captions.GetLength(0) ||
                !InProcess(child, childPid) || !IsWindowVisible(child) ||
                ReadClass(child) != "Button" ||
                (GetWindowLong(child, GWL_STYLE) & BS_TYPEMASK) > BS_DEFPUSHBUTTON)
                return true;

            // GetWindowText 无法可靠读取另一进程的控件。读、写均限制等待时间。
            StringBuilder text = new StringBuilder(32);
            IntPtr result;
            if (SendMessageTimeout(child, WM_GETTEXT, (IntPtr)text.Capacity, text,
                SMTO_ABORTIFHUNG, MessageTimeoutMs, out result) == IntPtr.Zero)
                return false; // 对话框无响应，留待下次轮询。
            string translated = RuntimeCaption(controlId, text.ToString());
            if (translated != null && InProcess(child, childPid))
            {
                SendMessageTimeout(child, WM_SETTEXT, IntPtr.Zero, translated,
                    SMTO_ABORTIFHUNG, MessageTimeoutMs, out result);
            }
            return true;
        }, IntPtr.Zero);
    }

    private static void LocalizeDialogs(int childPid)
    {
        EnumWindows(delegate(IntPtr top, IntPtr unused)
        {
            if (InProcess(top, childPid) && IsWindowVisible(top) && ReadClass(top) == "#32770")
                LocalizeButtons(top, childPid);
            return true;
        }, IntPtr.Zero);
    }

    // 按 Windows 命令行拆分的逆过程为已解析参数重新加引号。
    private static string QuoteArgument(string value)
    {
        if (value.Length > 0 && value.IndexOfAny(new char[] { ' ', '\t', '\r', '\n', '\v', '"' }) < 0)
            return value;
        StringBuilder quoted = new StringBuilder("\"");
        int backslashes = 0;
        foreach (char ch in value)
        {
            if (ch == '\\')
            {
                backslashes++;
            }
            else if (ch == '"')
            {
                quoted.Append('\\', backslashes * 2 + 1);
                quoted.Append('"');
                backslashes = 0;
            }
            else
            {
                quoted.Append('\\', backslashes);
                quoted.Append(ch);
                backslashes = 0;
            }
        }
        quoted.Append('\\', backslashes * 2);
        quoted.Append('"');
        return quoted.ToString();
    }

    private static int ReportError(int status, string message)
    {
        if (Console.OpenStandardError() != Stream.Null || !Environment.UserInteractive)
            Console.Error.WriteLine(message);
        else
            MessageBox.Show(message, "Keil 中文启动器", MessageBoxButtons.OK, MessageBoxIcon.Error);
        return status;
    }

    [STAThread]
    private static int Main(string[] args)
    {
        string baseDir = AppDomain.CurrentDomain.BaseDirectory;
        string target = Path.Combine(baseDir, "UV4.exe");
        if (string.Equals(typeof(UV4ZhLauncher).Assembly.Location, target, StringComparison.OrdinalIgnoreCase))
            return ReportError(3, "请勿将启动器改名为 UV4.exe。请恢复主程序，并将启动器命名为 UV4_ZH.exe。");
        if (!File.Exists(target))
            return ReportError(2, "找不到或无法访问主程序，请将启动器放在 UV4.exe 所在目录。\n" + target);

        string commandLine = string.Join(" ", Array.ConvertAll(args, QuoteArgument));
        ProcessStartInfo info = new ProcessStartInfo(target, commandLine);
        info.UseShellExecute = false;
        try
        {
            // 从命令行打开相对路径工程或指定构建日志时，沿用调用者的工作目录。
            info.WorkingDirectory = args.Length == 0 ? baseDir : Environment.CurrentDirectory;
            using (Process child = Process.Start(info))
            {
                if (child == null)
                    return ReportError(3, "无法启动主程序。\n" + target);
                int childPid = child.Id;
                while (!child.WaitForExit(120))
                    LocalizeDialogs(childPid);
                return child.ExitCode;
            }
        }
        catch (Win32Exception ex) { return ReportError(3, target + "\n" + ex.Message); }
        catch (InvalidOperationException ex) { return ReportError(3, target + "\n" + ex.Message); }
        catch (IOException ex) { return ReportError(3, target + "\n" + ex.Message); }
        catch (UnauthorizedAccessException ex) { return ReportError(3, target + "\n" + ex.Message); }
    }
}
