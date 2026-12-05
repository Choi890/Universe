using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

internal static class UniverseLauncher
{
    [STAThread]
    private static int Main()
    {
        string project = AppDomain.CurrentDomain.BaseDirectory;
        string localData = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        string state = Path.Combine(localData, "Codex", "Universe");
        string logPath = Path.Combine(state, "launcher-" + Process.GetCurrentProcess().Id + ".log");
        string projectPython = Path.Combine(project, ".venv", "Scripts", "python.exe");
        string installedPython = Path.Combine(state, "venv", "Scripts", "python.exe");
        string python = File.Exists(projectPython) ? projectPython : installedPython;

        try
        {
            if (!File.Exists(Path.Combine(project, "run.py")))
                throw new FileNotFoundException("Universe.exe를 프로젝트의 run.py와 같은 폴더에 두세요.");
            if (!File.Exists(python))
                throw new FileNotFoundException("프로젝트를 실행할 Python 환경을 찾지 못했습니다. README의 설치 절차를 확인하세요.");

            Directory.CreateDirectory(state);
            using (var log = new StreamWriter(logPath, true))
            using (var process = new Process())
            {
                object logLock = new object();
                log.AutoFlush = true;
                log.WriteLine(DateTimeOffset.Now.ToString("u") + " Universe");
                process.StartInfo = new ProcessStartInfo
                {
                    FileName = python,
                    Arguments = "-u run.py",
                    WorkingDirectory = project,
                    UseShellExecute = false,
                    CreateNoWindow = true,
                    RedirectStandardOutput = true,
                    RedirectStandardError = true
                };
                process.OutputDataReceived += delegate(object sender, DataReceivedEventArgs data)
                {
                    if (data.Data != null) lock (logLock) log.WriteLine(data.Data);
                };
                process.ErrorDataReceived += delegate(object sender, DataReceivedEventArgs data)
                {
                    if (data.Data != null) lock (logLock) log.WriteLine(data.Data);
                };
                process.Start();
                process.BeginOutputReadLine();
                process.BeginErrorReadLine();
                process.WaitForExit();
                if (process.ExitCode == 0)
                    return 0;
                throw new InvalidOperationException("Universe가 종료되었습니다. 실행 기록을 확인하세요.\n" + logPath);
            }
        }
        catch (Exception error)
        {
            MessageBox.Show(error.Message, "Universe", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}
