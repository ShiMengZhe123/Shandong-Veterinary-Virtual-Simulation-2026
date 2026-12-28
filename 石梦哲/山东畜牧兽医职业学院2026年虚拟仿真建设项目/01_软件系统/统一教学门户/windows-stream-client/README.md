# Windows x64 远程实训客户端

运行 `win-x64/SmartEdu.StreamClient.exe`。输入统一门户地址后点「登录」，使用门户提供的账户登录，再点「远程实训」并选择场景。默认地址为 `http://127.0.0.1:8790`，也可以在小窗口地址栏中指定其他本机端口。网页「断开」释放服务端会话，网页或窗口「重连」重新协商。客户端支持 Windows 窗口全屏和网页画面全屏。

同机需已有 Microsoft Edge WebView2 Runtime 和 Windows x64 .NET Desktop Runtime 8。客户端使用现有统一登录和 WebRTC 页面，用户目录保存在项目内 `07_测试验收/.work/stream-client-profile`。当前 WebRTC 端点在统一门户隔离演示模式提供。编码可以选择自动协商、仅 H.264 或仅 VP8。自动协商优先 H.264，实际编码以网络状态显示的协商结果为准。勾选「音频链路测试音」可验证 Opus 音频接收。

医院远程画面随漫游和设备工作台切换。影像科的 CT 可通过远程部件列表和操作按钮完成教学。重连沿用同一会话及当前工作台，显式断开回收渲染进程。当前验证使用开发电脑的回环连接。独立主管电脑、跨网传输、学校 GPU 和场景原声待现场验证。

项目在 `.csproj` 声明 Microsoft.Web.WebView2 SDK 1.0.2903.40。下载包 SHA-256 为 `EF128016DD1E51C59178C827ED5B8AA3322C57AFA8675D930F8109505542AD74`，二进制旁附 Microsoft 许可和第三方声明。x64 编译使用 `dotnet publish -c Release -r win-x64 --self-contained false`。本项目运行验证将构建目录、临时目录和 NuGet 缓存指向项目内 `07_测试验收/.work/stream-15`。
