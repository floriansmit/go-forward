using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

class BadlandsStudio {
    [STAThread]
    static void Main() {
        string folder = AppDomain.CurrentDomain.BaseDirectory;
        try {
            var start = new ProcessStartInfo(Path.Combine(folder, "runtime", "pythonw.exe"),
                "-E -s \"" + Path.Combine(folder, "standalone", "badlands_desktop.py") + "\"");
            start.WorkingDirectory = folder;
            start.UseShellExecute = false;
            Process.Start(start);
        } catch (Exception error) {
            MessageBox.Show(error.Message, "Badlands Studio");
        }
    }
}
