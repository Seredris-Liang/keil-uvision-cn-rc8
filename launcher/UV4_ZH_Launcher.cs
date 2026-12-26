using System;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

// Keil µVision 汉化启动器：原生菜单/对话框由同目录的 UV4.exe 负责；
// Windows/MFC 在运行时生成的属性表标准按钮由本进程即时改写为中文。
internal static class UV4ZhLauncher
{
    private const uint WM_SETTEXT = 0x000C;
    private const uint SMTO_ABORTIFHUNG = 0x0002;
    private static int s_childPid;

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
    private static extern int GetWindowText(IntPtr hWnd, StringBuilder text, int maxCount);

    [DllImport("user32.dll")]
    private static extern int GetDlgCtrlID(IntPtr hWnd);

    [DllImport("user32.dll")]
    private static extern bool IsWindowVisible(IntPtr hWnd);

    [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern IntPtr SendMessageTimeout(
        IntPtr hWnd, uint message, IntPtr wParam, string lParam,
        uint flags, uint timeout, out IntPtr result);

    private static string ReadClass(IntPtr hWnd)
    {
        StringBuilder value = new StringBuilder(128);
        GetClassName(hWnd, value, value.Capacity);
        return value.ToString();
    }

    private static string ReadText(IntPtr hWnd)
    {
        StringBuilder value = new StringBuilder(512);
        GetWindowText(hWnd, value, value.Capacity);
        return value.ToString();
    }

    private static string RuntimeCaption(int controlId, string original)
    {
        if (controlId == 1 && (original == "OK" || original == "&OK" || original == "O&K"))
            return "确定";
        if (controlId == 2 && (original == "Cancel" || original == "&Cancel"))
            return "取消";
        if (controlId == 9 && (original == "Help" || original == "&Help"))
            return "帮助";
        return null;
    }

    private static void LocalizeButtons(IntPtr dialog)
    {
        EnumChildWindows(dialog, delegate(IntPtr child, IntPtr unused)
        {
            if (ReadClass(child) != "Button")
                return true;
            int controlId = GetDlgCtrlID(child);
            string original = ReadText(child);
            string translated = RuntimeCaption(controlId, original);
            if (translated != null)
            {
                IntPtr result;
                SendMessageTimeout(child, WM_SETTEXT, IntPtr.Zero, translated,
                    SMTO_ABORTIFHUNG, 600, out result);
            }
            return true;
        }, IntPtr.Zero);
    }

    private static void LocalizeDialogs()
    {
        EnumWindows(delegate(IntPtr top, IntPtr unused)
        {
            uint pid;
            GetWindowThreadProcessId(top, out pid);
            if ((int)pid != s_childPid || !IsWindowVisible(top))
                return true;
            if (ReadClass(top) == "#32770")
                LocalizeButtons(top);
            return true;
        }, IntPtr.Zero);
    }

    // 按 Windows 命令行拆分的逆过程为已解析参数重新加引号。
    private static string QuoteArgument(string value)
    {
        if (value.Length > 0 && value.IndexOfAny(new char[] { ' ', '\t', '\n', '\v', '"' }) < 0)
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

    [STAThread]
    private static int Main(string[] args)
    {
        string baseDir = AppDomain.CurrentDomain.BaseDirectory;
        string target = Path.Combine(baseDir, "UV4.exe");
        if (!File.Exists(target))
        {
            System.Windows.Forms.MessageBox.Show("未找到 UV4.exe，请把本启动器放在 uVision 安装目录。",
                "Keil 中文启动器", System.Windows.Forms.MessageBoxButtons.OK,
                System.Windows.Forms.MessageBoxIcon.Error);
            return 2;
        }
        string commandLine = string.Join(" ", Array.ConvertAll(args, QuoteArgument));
        ProcessStartInfo info = new ProcessStartInfo(target, commandLine);
        info.WorkingDirectory = baseDir;
        info.UseShellExecute = false;
        Process child = Process.Start(info);
        if (child == null)
            return 3;
        s_childPid = child.Id;
        // MFC 的属性表按钮在对话框显示后才设置英文标题；短轮询比注入或 HOOK 更稳定。
        while (true)
        {
            try
            {
                LocalizeDialogs();
                if (child.HasExited)
                    return child.ExitCode;
            }
            catch (InvalidOperationException)
            {
                return 0;
            }
            Thread.Sleep(70);
        }
    }
}
