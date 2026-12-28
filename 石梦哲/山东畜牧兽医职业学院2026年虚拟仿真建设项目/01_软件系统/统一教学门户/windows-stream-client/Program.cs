using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace SmartEdu.StreamClient;

internal static class Program
{
    [STAThread]
    private static void Main(string[] args)
    {
        ApplicationConfiguration.Initialize();
        try
        {
            var data = FindProfileDirectory();
            Environment.SetEnvironmentVariable("TEMP", data);
            Environment.SetEnvironmentVariable("TMP", data);
            Application.Run(new StreamWindow(data, args.FirstOrDefault()));
        }
        catch (Exception error)
        {
            MessageBox.Show(error.Message, "远程实训客户端", MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
    }

    private static string FindProfileDirectory()
    {
        for (var current = new DirectoryInfo(AppContext.BaseDirectory); current != null; current = current.Parent)
        {
            if (!File.Exists(Path.Combine(current.FullName, "打开虚拟仿真实训平台.cmd")))
                continue;

            var folder = current.FullName;
            foreach (var part in new[] { "07_测试验收", ".work", "stream-client-profile" })
            {
                folder = Path.Combine(folder, part);
                var directory = Directory.CreateDirectory(folder);
                if (directory.Attributes.HasFlag(FileAttributes.ReparsePoint))
                    throw new IOException("客户端缓存目录不能使用文件系统链接。");
            }
            return folder;
        }
        throw new DirectoryNotFoundException("请从完整项目中的统一教学门户目录启动客户端。");
    }
}

internal sealed class StreamWindow : Form
{
    private readonly WebView2 web = new() { Dock = DockStyle.Fill, AllowExternalDrop = false };
    private readonly FlowLayoutPanel toolbar = new()
    {
        Dock = DockStyle.Top,
        AutoSize = true,
        Padding = new Padding(7),
        WrapContents = true
    };
    private readonly TextBox address = new() { Width = 246 };
    private readonly ToolStripStatusLabel network = new() { Text = "正在初始化 WebView2…" };
    private readonly string profile;
    private Uri? portal;
    private System.Windows.Forms.Timer? metricTimer;
    private FormWindowState priorState;
    private bool fullscreen;
    private bool pageFullscreen;
    private bool exiting;

    internal StreamWindow(string profile, string? server)
    {
        this.profile = profile;
        Text = "山东畜牧兽医职业学院 · 远程实训";
        Width = 1260;
        Height = 850;
        MinimumSize = new Size(650, 440);
        KeyPreview = true;
        StartPosition = FormStartPosition.CenterScreen;
        address.Text = server ?? "http://127.0.0.1:8790";
        address.AccessibleName = "本机统一门户地址";
        toolbar.Controls.Add(address);
        AddButton("登录", () => Navigate("/portal/"));
        AddButton("远程实训", () => Navigate("/portal/remote-render"));
        AddButton("重连", Reconnect);
        AddButton("全屏 F11", ToggleFullscreen);
        AddButton("退出", Close);
        var status = new StatusStrip();
        status.Items.Add(network);
        Controls.Add(web);
        Controls.Add(toolbar);
        Controls.Add(status);
        Shown += async (_, _) => await Initialize();
        FormClosing += CloseSession;
    }

    private void AddButton(string label, Action action)
    {
        var button = new Button { Text = label, AutoSize = true };
        button.Click += (_, _) => action();
        toolbar.Controls.Add(button);
    }

    private async Task Initialize()
    {
        try
        {
            var environment = await CoreWebView2Environment.CreateAsync(userDataFolder: profile);
            await web.EnsureCoreWebView2Async(environment);
            web.CoreWebView2.Settings.AreDevToolsEnabled = false;
            web.CoreWebView2.Settings.AreDefaultContextMenusEnabled = false;
            web.CoreWebView2.NewWindowRequested += (_, args) =>
            {
                args.Handled = true;
                if (IsPortal(args.Uri))
                    web.CoreWebView2.Navigate(args.Uri);
            };
            web.CoreWebView2.NavigationStarting += (_, args) => args.Cancel = !IsPortal(args.Uri);
            web.CoreWebView2.NavigationCompleted += (_, args) =>
            {
                network.Text = args.IsSuccess ? "门户已连接" : $"门户连接失败 · {args.WebErrorStatus}";
            };
            web.CoreWebView2.ContainsFullScreenElementChanged += (_, _) =>
            {
                var contains = web.CoreWebView2.ContainsFullScreenElement;
                if (contains && !fullscreen)
                {
                    pageFullscreen = true;
                    ToggleFullscreen();
                }
                else if (!contains && pageFullscreen)
                {
                    pageFullscreen = false;
                    if (fullscreen) ToggleFullscreen();
                }
            };
            metricTimer = new System.Windows.Forms.Timer { Interval = 1500 };
            metricTimer.Tick += async (_, _) => await RefreshStatus();
            metricTimer.Start();
            Navigate("/portal/");
        }
        catch (Exception error)
        {
            network.Text = "WebView2 初始化失败 · " + error.Message;
        }
    }

    private static bool TryReadAddress(string text, out Uri? uri)
    {
        if (Uri.TryCreate(text.Trim(), UriKind.Absolute, out var value) &&
            value.Scheme == Uri.UriSchemeHttp && value.Host is "127.0.0.1" or "localhost" &&
            value.AbsolutePath == "/" && string.IsNullOrEmpty(value.UserInfo) &&
            string.IsNullOrEmpty(value.Query) && string.IsNullOrEmpty(value.Fragment))
        {
            uri = new UriBuilder(Uri.UriSchemeHttp, "127.0.0.1", value.Port).Uri;
            return true;
        }
        uri = null;
        return false;
    }

    private bool IsPortal(string destination) =>
        portal != null && Uri.TryCreate(destination, UriKind.Absolute, out var target) &&
        target.Scheme == portal.Scheme && target.Host == portal.Host && target.Port == portal.Port &&
        string.IsNullOrEmpty(target.UserInfo);

    private void Navigate(string path)
    {
        if (!TryReadAddress(address.Text, out var selected) || selected == null)
        {
            network.Text = "请输入本机门户地址，例如 http://127.0.0.1:8790";
            return;
        }
        if (web.CoreWebView2 == null)
            return;
        portal = selected;
        address.Text = selected.GetLeftPart(UriPartial.Authority);
        network.Text = "正在连接门户…";
        web.CoreWebView2.Navigate(new Uri(selected, path).AbsoluteUri);
    }

    private async void Reconnect()
    {
        if (!OnStreamPage())
        {
            Navigate("/portal/remote-render");
            return;
        }
        try
        {
            await web.ExecuteScriptAsync("document.querySelector('#reconnect:not(:disabled), #start:not(:disabled)')?.click()");
        }
        catch (InvalidOperationException) { }
    }

    private bool OnStreamPage() =>
        web.Source != null && IsPortal(web.Source.AbsoluteUri) &&
        web.Source.AbsolutePath == "/portal/remote-render" && web.CoreWebView2 != null;

    private async Task RefreshStatus()
    {
        if (!OnStreamPage())
            return;
        try
        {
            var result = await web.ExecuteScriptAsync(
                "[document.querySelector('#status')?.textContent, document.querySelector('#metrics')?.textContent].filter(Boolean).join(' · ')");
            string? text = System.Text.Json.JsonSerializer.Deserialize<string>(result);
            if (!string.IsNullOrEmpty(text))
                network.Text = text;
        }
        catch (InvalidOperationException) { }
    }

    private void ToggleFullscreen()
    {
        fullscreen = !fullscreen;
        if (fullscreen)
        {
            priorState = WindowState;
            FormBorderStyle = FormBorderStyle.None;
            WindowState = FormWindowState.Maximized;
        }
        else
        {
            FormBorderStyle = FormBorderStyle.Sizable;
            WindowState = priorState;
        }
        toolbar.Visible = !fullscreen;
    }

    protected override bool ProcessCmdKey(ref Message message, Keys key)
    {
        if (key == Keys.F11)
        {
            ToggleFullscreen();
            return true;
        }
        return base.ProcessCmdKey(ref message, key);
    }

    private async void CloseSession(object? sender, FormClosingEventArgs args)
    {
        if (exiting || !OnStreamPage())
            return;
        args.Cancel = true;
        exiting = true;
        metricTimer?.Stop();
        try
        {
            await web.ExecuteScriptAsync("document.querySelector('#close:not(:disabled)')?.click()");
            await Task.Delay(350);
        }
        catch (InvalidOperationException) { }
        Close();
    }
}
