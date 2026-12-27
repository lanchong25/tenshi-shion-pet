// SPDX-License-Identifier: GPL-3.0-only
// Build using the .NET Framework x64 csc /target:winexe /platform:x64 /optimize+ /codepage:65001
// Add /define:PANEL for the control panel. Icons are stored under app/tenshi-pet/assets.
using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;
using System.Reflection;
[assembly: AssemblyProduct("双人桌宠")]
[assembly: AssemblyVersion("1.0.0.0")]
#if PANEL
[assembly: AssemblyTitle("双人桌宠控制面板")]
#else
[assembly: AssemblyTitle("双人桌宠")]
#endif
class Launcher
{
    [STAThread]
    static int Main() {
#if PANEL
        const string entry = "pet_control_panel.py";
#else
        const string entry = "start_duo.py";
#endif
        try {
            var root = AppDomain.CurrentDomain.BaseDirectory;
            var runtime = Path.Combine(root, "runtime");
            var qt = Path.Combine(runtime, "PyQt5", "Qt5");
            var app = Path.Combine(root, "app", "tenshi-pet");
            var shion = Path.Combine(root, "app", "shion-pet");
            var py = Path.Combine(runtime, "pythonw.exe");
            foreach (var f in new [] { py, Path.Combine(app, entry), Path.Combine(shion, "shion_pet.py"),
                Path.Combine(qt, "plugins", "platforms", "qwindows.dll"), Path.Combine(runtime, "python313._pth") })
                if (!File.Exists(f)) throw new FileNotFoundException("找不到 " + Path.GetFileName(f));
            var start = new ProcessStartInfo(py, "-B \"" + Path.Combine(app,entry) + "\"");
            start.UseShellExecute = false;
            start.CreateNoWindow = true;
            start.WorkingDirectory = app;
            var env = start.EnvironmentVariables;
            env["SHION_PET_DIR"] = shion;
            env["QT_PLUGIN_PATH"] = Path.Combine(qt, "plugins");
            env["QT_QPA_PLATFORM_PLUGIN_PATH"] = Path.Combine(qt, "plugins", "platforms");
            env["PATH"] = Path.Combine(qt, "bin") + ";" + runtime + ";" + env["PATH"];
            using (var child = Process.Start(start)) {
#if PANEL
                if (!child.WaitForExit(2500)) return 0;
#else
                child.WaitForExit();
#endif
                if (child.ExitCode != 0) throw new Exception("程序退出，错误码 " + child.ExitCode);
            }
            return 0;
        } catch (Exception e) {
            MessageBox.Show("启动失败，请先将压缩包全部解压到同一文件夹，保留 app 和 runtime 目录。\n" + e.Message,
                "双人桌宠", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return 1;
        }
    }
}
