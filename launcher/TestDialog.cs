// Stand-in for UV4.exe in test.ps1. A zero-sized, non-activating Win32 dialog
// exercises the actual cross-process code without opening an IDE or a user project.
using System;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;

internal static class TestDialog
{
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern IntPtr CreateWindowEx(uint exStyle, string className, string title,
        uint style, int x, int y, int w, int h, IntPtr parent, IntPtr id, IntPtr instance, IntPtr param);

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern int GetWindowText(IntPtr hwnd, StringBuilder text, int count);

    private static string Caption(IntPtr button)
    {
        StringBuilder text = new StringBuilder(64);
        GetWindowText(button, text, text.Capacity);
        return text.ToString();
    }

    [STAThread]
    private static int Main(string[] args)
    {
        if (args.Length == 0)
            return File.Exists("UV4_ZH.exe") ? 40 : 50;
        if (args.Length != 5 || args[0] != "-b" || args[1] != "中 demo.uvprojx" ||
            !File.Exists(args[1]) || args[2] != "" || args[3] != "a\\\"b" || args[4] != "c d\\")
            return 51;

        // WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW, WS_POPUP | WS_VISIBLE
        IntPtr dialog = CreateWindowEx(0x08000080, "#32770", "", 0x90000000,
            0, 0, 0, 0, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero);
        if (dialog == IntPtr.Zero)
            return 52;
        int[] ids = { 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 101, 1, 6, 2, 57670 };
        string[] source = { "O&K", "Cancel", "&Abort", "Retry", "Ignore", "&Yes", "&No", "Close",
            "Help", "Try &Again", "Continue", "OK", "OK to All", "Yes", "&&Cancel", "&Help" };
        string[] expected = { "确定(&K)", "取消", "中止(&A)", "重试", "忽略", "是(&Y)", "否(&N)", "关闭",
            "帮助", "重试(&A)", "继续", "OK", "OK to All", "Yes", "&&Cancel", "帮助(&H)" };
        IntPtr[] buttons = new IntPtr[ids.Length];
        for (int i = 0; i < ids.Length; i++)
        {
            // Default push button, checkbox (must stay unchanged), or normal push button.
            uint style = i == 0 ? 1u : i == 13 ? 2u : 0u;
            buttons[i] = CreateWindowEx(0, "Button", source[i], 0x50000000 | style,
                0, 0, 0, 0, dialog, (IntPtr)ids[i], IntPtr.Zero, IntPtr.Zero);
            if (buttons[i] == IntPtr.Zero)
                return 53;
        }
        Stopwatch timer = Stopwatch.StartNew();
        while (timer.ElapsedMilliseconds < 4000)
        {
            Application.DoEvents();
            if (Caption(buttons[0]) == expected[0] &&
                Caption(buttons[buttons.Length - 1]) == expected[buttons.Length - 1])
                break;
            Thread.Sleep(10);
        }
        for (int i = 0; i < ids.Length; i++)
            if (Caption(buttons[i]) != expected[i])
                return 60 + i;
        return 41;
    }
}
