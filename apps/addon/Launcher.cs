// Opens the 8BitDo app together with the add-on. No file of the app is changed: only this
// start gets the setting that loads RingPad.Addon.dll.
using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;
[assembly: System.Reflection.AssemblyTitle("RingPad")]
[assembly: System.Reflection.AssemblyProduct("RingPad")]
[assembly: System.Reflection.AssemblyVersion("12.0.0.0")]
[assembly: System.Reflection.AssemblyFileVersion("12.0.0.0")]

static class Launcher {
    const string Title = "RingPad";

    [STAThread]
    static void Main() {
        string here = AppDomain.CurrentDomain.BaseDirectory, dll = Path.Combine(here, "RingPad.Addon.dll"),
            app = Path.Combine(here, "8BitDo Ultimate Software V2.exe"),
            moved = Path.Combine(here, "app-path.txt");
        try {
            if (!File.Exists(dll)) {
                Say(
                    "RingPad.Addon.dll is not beside this program.\n"
                        + "Unpack the whole zip file into a folder first, then start it from there."
                );
                return;
            }
            // one line: the full path of the app
            if (File.Exists(moved))
                app = File.ReadAllText(moved).Trim();
            // a folder that cannot be written: it asks again the next time
            if (!File.Exists(app)) {
                app = Ask();
                if (app == null) return;
                try { File.WriteAllText(moved, app); } catch (Exception) { }
            }
            if (Process.GetProcessesByName(Path.GetFileNameWithoutExtension(app)).Length > 0) {
                Say("The 8BitDo app is already open.\nClose it, then open it again from here.");
                return;
            }
            var i = new ProcessStartInfo(app) {
                UseShellExecute = false, WorkingDirectory = Path.GetDirectoryName(app)
            };
            i.EnvironmentVariables["DOTNET_STARTUP_HOOKS"] = dll;
            Process.Start(i);
        } catch (Exception e) {
            Say(e.Message);
        }
    }

    // First start, or the app was moved: the user shows where it is.
    static string Ask() {
        var answer = MessageBox.Show(
            "Choose your 8BitDo app in the next window:\n8BitDo Ultimate Software V2.exe\n\n"
                + "This is asked only once. The app itself is not changed.",
            Title,
            MessageBoxButtons.OKCancel,
            MessageBoxIcon.Information
        );
        if (answer != DialogResult.OK) return null;
        using (var d = new OpenFileDialog {
            Title = "Where is the 8BitDo app?",
            Filter = "8BitDo app|8BitDo Ultimate Software*.exe|Programs|*.exe",
            CheckFileExists = true
        })
            return d.ShowDialog() == DialogResult.OK ? d.FileName : null;
    }

    static void Say(string s) { MessageBox.Show(s, Title, MessageBoxButtons.OK, MessageBoxIcon.Information); }
}
