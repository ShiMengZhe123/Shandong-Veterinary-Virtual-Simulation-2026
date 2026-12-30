# 山东畜牧兽医职业学院2026年虚拟仿真建设项目

## [下载完整项目 ZIP（1.15 GB）](https://github.com/ShiMengZhe123/Shandong-Veterinary-Virtual-Simulation-2026/releases/download/v2026.12.28/Shandong-Teacher-Complete.zip)

**石梦哲-山东畜牧兽医职业学院2026年虚拟仿真建设项目.zip**

适用于 Windows 64 位电脑。点击上方链接即可下载，免登录。浏览器保存的文件名可能是 `Shandong-Teacher-Complete.zip`。请使用上方完整包，绿色 Code 菜单里的 Download ZIP 仅供查看源码。

### 解压与启动

1. 右键点击下载的 ZIP，选择“全部解压”，建议解压到较短的可写路径，如 `D:\实训`。
2. 依次打开 **石梦哲 → 山东畜牧兽医职业学院2026年虚拟仿真建设项目**，双击 **打开虚拟仿真实训平台.cmd**，使用期间保留启动窗口。
3. 浏览器打开统一门户后，选择体验身份，进入物联网、药物制剂或宠物医院。用户操作手册在 `05_项目文档\02_正式用户手册` 中。

已包含 Python、运行依赖和 Ollama 组件。首次启动时，系统会联网自动补齐缺少的 AI 模型，最多约 1.63 GB。下载期间可先使用普通教学功能。

### 使用 PyCharm 运行（可选）

1. 在 PyCharm 中打开包含上述 CMD 文件的项目文件夹。
2. 将项目解释器设为包内的 `01_软件系统\Python运行时\python.exe`。
3. 选择运行配置 **虚拟仿真实训平台（本机演示）**，点击绿色运行按钮，再点击控制台中以 `/portal/` 结尾的地址。

运行配置未出现时，打开 `01_软件系统/统一教学门户/launch.py`，将运行参数设为 `--demo --port 0`，工作目录设为包含 CMD 文件的项目根目录。

### 文件校验

完整包共 1,150,855,077 字节。下载后在文件所在目录用 PowerShell 运行 `Get-FileHash .\Shandong-Teacher-Complete.zip -Algorithm SHA256`，核对以下校验值。

`8019d3c897a9df00ce4a2f933517daa5aeb0856301aa7d4d2400fcf2e64ccc93`

完整包内的 `交付文件清单.csv` 可用于逐文件核验。[项目源码和文档](石梦哲/山东畜牧兽医职业学院2026年虚拟仿真建设项目/) · [历史发行版及资源备份](https://github.com/ShiMengZhe123/Shandong-Veterinary-Virtual-Simulation-2026/releases)
