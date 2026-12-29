@echo off
setlocal
chcp 65001 >nul
set "SD_SCRIPT=%~f0"
set "SD_TARGET=%~1"
powershell.exe -NoLogo -NoProfile -Command "$ErrorActionPreference='Stop'; $body = [IO.File]::ReadAllText($env:SD_SCRIPT,[Text.Encoding]::UTF8); $marker = '# --' + 'RESTORE--'; & ([ScriptBlock]::Create($body.Substring($body.IndexOf($marker)+$marker.Length))) -Destination $env:SD_TARGET"
set "SD_EXIT=%ERRORLEVEL%"
if "%~1"=="" pause
exit /b %SD_EXIT%
# --RESTORE--
param([string]$Destination = '')
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Add-Type -AssemblyName System.Net.Http
Add-Type -AssemblyName System.IO.Compression.FileSystem
$indexText = @'
{
  "repository": "https://github.com/ShiMengZhe123/Shandong-Veterinary-Virtual-Simulation-2026",
  "release": "https://github.com/ShiMengZhe123/Shandong-Veterinary-Virtual-Simulation-2026/releases/tag/v2026.12.28",
  "prefix": "石梦哲/山东畜牧兽医职业学院2026年虚拟仿真建设项目/",
  "count": 4779,
  "fullZip": "石梦哲-山东畜牧兽医职业学院2026年虚拟仿真建设项目.zip",
  "originalZipSha256": "fb0410507e9d37eb812bc42bc20452d9a9fae2a16a62f50ccac657cc024502a7",
  "manifestSha256": "ceeb2033ce7e0117cd8943078b93ec26161a02291e8450aa16e5d260048d78ca",
  "directories": [
    "01_软件系统",
    "02_三维模型",
    "03_教学资源",
    "04_AI与数字人",
    "05_项目文档",
    "06_成果展示",
    "07_测试验收"
  ],
  "assets": [
    {
      "name": "石梦哲-虚拟仿真建设项目主体资源.zip",
      "size": 1092399751,
      "sha256": "3a3d78b3bd1d4fa4fe8700fb19490165ec8ebe1ba73bdfdb9660ab0426bedc9a",
      "count": 4719,
      "url": "https://github.com/ShiMengZhe123/Shandong-Veterinary-Virtual-Simulation-2026/releases/download/v2026.12.28/Shandong-main.zip",
      "api": "https://api.github.com/repos/ShiMengZhe123/Shandong-Veterinary-Virtual-Simulation-2026/releases/assets/957964804"
    },
    {
      "name": "石梦哲-人工智能与数字人完整资源.zip",
      "size": 1575284459,
      "sha256": "156dde82e3b309f698d4e5e0e4f852210771e7d6e7e5947184c5e09216a96a6b",
      "count": 20,
      "url": "https://github.com/ShiMengZhe123/Shandong-Veterinary-Virtual-Simulation-2026/releases/download/v2026.12.28/Shandong-AI.zip",
      "api": "https://api.github.com/repos/ShiMengZhe123/Shandong-Veterinary-Virtual-Simulation-2026/releases/assets/957926065"
    },
    {
      "name": "本地推理运行组件.zip",
      "size": 34517184,
      "sha256": "dda3dbb89f192b51bba5004ad00bcf849b3af060f6fd0249c3027aaeab065fdd",
      "count": 42,
      "url": "https://github.com/ShiMengZhe123/Shandong-Veterinary-Virtual-Simulation-2026/releases/download/v2026.12.28/Shandong-CPU.zip",
      "api": "https://api.github.com/repos/ShiMengZhe123/Shandong-Veterinary-Virtual-Simulation-2026/releases/assets/961875771"
    }
  ],
  "teacherManifest": "a9704f615d9cc5020d11a72e48b922168dbaa133af4a76f676c5ea2c631947bb"
}
'@
$index = $indexText | ConvertFrom-Json
if (!$Destination) {
    $Destination = Join-Path ([Environment]::GetFolderPath('MyDocuments')) '山东虚拟仿真项目恢复'
    if (Test-Path -LiteralPath 'E:\') { $Destination = 'E:\Codex\山东虚拟仿真项目恢复' }
}
if ($Destination -notmatch '^[A-Za-z]:[\\/]') { throw '请选择本机磁盘中的绝对路径' }
$Destination = [IO.Path]::GetFullPath($Destination)
function New-SafeDirectory([string]$Folder) {
    $check = [IO.DirectoryInfo]::new($Folder)
    while ($check) {
        if ($check.Exists -and ($check.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw "请选择无链接的目录 $Folder" }
        $check = $check.Parent
    }
    [void][IO.Directory]::CreateDirectory($Folder)
}
New-SafeDirectory $Destination
$downloads = Join-Path $Destination '下载'
New-SafeDirectory $downloads
if ((Test-Path -LiteralPath (Join-Path $Destination $index.fullZip)) -or (Test-Path -LiteralPath (Join-Path $Destination '石梦哲'))) {
    throw "已有恢复结果，保留原数据。请另选空目录 $Destination"
}
function Test-Asset([string]$Path,$Item) {
    if (!(Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
    $file = Get-Item -LiteralPath $Path
    if ($file.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "请移除路径链接 $Path" }
    if ($file.Length -ne $Item.size) { return $false }
    $algorithm = [Security.Cryptography.SHA256]::Create()
    $reader = [IO.File]::OpenRead($Path)
    try {
        $actual = [BitConverter]::ToString($algorithm.ComputeHash($reader)).Replace('-','')
        return ($actual -eq $Item.sha256)
    } finally {
        $reader.Dispose()
        $algorithm.Dispose()
    }
}
function Receive-Asset($Item) {
    $target = Join-Path $downloads $Item.name
    if (Test-Asset $target $Item) { Write-Host "已校验 $target"; return }
    if (Test-Path -LiteralPath $target) { throw "已存在同名文件且校验不符，请更换恢复目录 $target" }
    $partial = "$target.partial"
    for ($attempt = 0; $attempt -lt 10; $attempt++) {
        $uri = @($Item.api,$Item.url)[$attempt % 2]
        $reply = $null
        $stream = $null
        $output = $null
        $request = $null
        try {
            Write-Host "下载 $($Item.name) 第 $($attempt+1) 次"
            $offset = 0L
            if (Test-Path -LiteralPath $partial) {
                $existing = Get-Item -LiteralPath $partial
                if ($existing.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw '临时文件存在链接' }
                $offset = $existing.Length
                if ($offset -ge $Item.size) {
                    if (Test-Asset $partial $Item) { [IO.File]::Move($partial,$target); return }
                    [IO.File]::Delete($partial)
                    $offset = 0L
                }
            }
            $request = [Net.Http.HttpRequestMessage]::new([Net.Http.HttpMethod]::Get,$uri)
            if ($offset -gt 0) {
                [void]$request.Headers.TryAddWithoutValidation('Range', "bytes=$offset-")
                Write-Host "接续下载，已保存 $offset 字节"
            }
            $reply = $client.SendAsync($request,[Net.Http.HttpCompletionOption]::ResponseHeadersRead).GetAwaiter().GetResult()
            [void]$reply.EnsureSuccessStatusCode()
            if ($reply.RequestMessage.RequestUri.Scheme -ne 'https') { throw '下载地址必须使用 HTTPS' }
            $stream = $reply.Content.ReadAsStreamAsync().GetAwaiter().GetResult()
            if ($stream.CanTimeout) { $stream.ReadTimeout=120000 }
            if ([int]$reply.StatusCode -eq 206) {
                $range = $reply.Content.Headers.ContentRange
                if (!$range -or $range.From -ne $offset -or $range.Length -ne $Item.size) { throw '服务器返回的续传位置异常' }
                $mode = [IO.FileMode]::Append
            } elseif ([int]$reply.StatusCode -eq 200) {
                $offset = 0L
                $mode = [IO.FileMode]::Create
            } else { throw '服务器未返回可用的附件' }
            $output = [IO.File]::Open($partial,$mode,[IO.FileAccess]::Write,[IO.FileShare]::None)
            $buffer = New-Object byte[] 1048576
            $total = $offset
            $progress = -1
            while (($read = $stream.Read($buffer,0,$buffer.Length)) -gt 0) {
                $total += $read
                if ($total -gt $Item.size) { throw '实际长度超出清单' }
                $output.Write($buffer,0,$read)
                $percent = [int][math]::Floor(100.0*$total/$Item.size)
                if ($percent -ge $progress+5 -or $percent -eq 100) {
                    Write-Host "$percent%  $total / $($Item.size) 字节"
                    $progress=$percent
                }
            }
            $output.Dispose()
            if (!(Test-Asset $partial $Item)) { throw '长度或 SHA-256 核验失败' }
            [IO.File]::Move($partial,$target)
            Write-Host "校验通过 $($Item.sha256)"
            return
        } catch {
            if ($attempt -eq 9) { throw }
            Write-Warning $_.Exception.Message
            Start-Sleep -Seconds (2+$attempt*2)
        } finally {
            if ($output) { $output.Dispose() }
            if ($stream) { $stream.Dispose() }
            if ($reply) { $reply.Dispose() }
            if ($request) { $request.Dispose() }
        }
    }
}
$lock = [IO.File]::Open((Join-Path $downloads '恢复.lock'),[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::Write,[IO.FileShare]::None)
$client=[Net.Http.HttpClient]::new()
$client.Timeout=[TimeSpan]::FromSeconds(70)
$client.DefaultRequestHeaders.UserAgent.ParseAdd('Shandong-Teaching-Restore/1.0')
$client.DefaultRequestHeaders.Accept.ParseAdd('application/octet-stream')
try {
    Write-Host "首次恢复需从 GitHub 获取约 2.70 GB，完成后可以离线启动。"
    foreach ($item in $index.assets) { Receive-Asset $item }
    $temp=Join-Path $downloads ('校验-'+[guid]::NewGuid().ToString('N').Substring(0,8))
    New-SafeDirectory $temp
    $env:TEMP=$temp
    $env:TMP=$temp
    $env:PYTHONUTF8='1'
    $env:PYTHONDONTWRITEBYTECODE='1'
    $config = Join-Path $temp 'index.json'
    $script = Join-Path $temp 'restore.py'
    [IO.File]::WriteAllText($config,$indexText,[Text.UTF8Encoding]::new($false))
    $code=@'
import csv
import hashlib
import io
import json
import os
import shutil
import sqlite3
import ssl
import sys
import zipfile
from pathlib import Path, PurePosixPath

if sys.version_info < (3, 10) or not (ssl.OPENSSL_VERSION and sqlite3.sqlite_version):
    raise RuntimeError("要求支持 SSL、SQLite 的 Python 3.10 或更高版本")
print("Python", sys.version.split()[0], "SQLite", sqlite3.sqlite_version, flush=True)
folder = Path(sys.argv[1]).resolve()
index = json.loads(Path(sys.argv[2]).read_text("utf-8-sig"))
prefix = index["prefix"]
manifest = "交付文件清单.csv"
parts = [folder / "下载" / item["name"] for item in index["assets"]]
stage = folder / "恢复中"
project = stage / prefix
stage.mkdir(exist_ok=True)
final = folder / prefix.split("/")[0]
archive = folder / index["fullZip"]
if final.exists() or archive.exists():
    raise FileExistsError("目录已存在交付结果，请指定另一个空目录")
if shutil.disk_usage(folder).free < 7600000000:
    raise OSError("解压及合包还需至少 7.6 GB 可用空间")

def check_path(path):
    if path.is_symlink() or getattr(path.lstat(), "st_file_attributes", 0) & 1024:
        raise ValueError("检测到链接，请更换空目录 " + str(path))

def hashed(stream, output=None):
    h = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        h.update(block)
        if output is not None:
            output.write(block)
    return h.hexdigest()

def verify_file(path, size, digest):
    if not path.is_file() or path.stat().st_size != size:
        raise ValueError("文件大小不符 " + str(path))
    with path.open("rb") as stream:
        if hashed(stream) != digest:
            raise ValueError("文件校验失败 " + str(path))

with zipfile.ZipFile(parts[2]) as z:
    data = z.read(prefix + manifest)
if hashlib.sha256(data).hexdigest() != index["manifestSha256"]:
    raise ValueError("交付清单校验失败")
setup_name = '01_软件系统/统一教学门户/start_platform.py'
launch_name = '01_软件系统/统一教学门户/launch.py'
with zipfile.ZipFile(parts[2]) as z:
    setup = z.read(prefix + setup_name)
with zipfile.ZipFile(parts[0]) as z:
    launcher = z.read(prefix + launch_name)

# Windows may scan the local executables before starting their first process.
setup = setup.replace(b'for attempt in range(180):', b'for attempt in range(1600):')
setup = setup.replace(b'if not executable or not (models / "manifests").is_dir():', b'if not executable or Path(executable).parent == LOCAL_AI or not (models / "manifests").is_dir():')
launcher = launcher.replace(b'for attempt in range(24):', b'for attempt in range(450):')
launcher = launcher.replace(b'if not existing and chat in found:', b'if chat not in existing and chat in found:')
launcher = launcher.replace(b'OLLAMA_NO_CLOUD="1", USERPROFILE',b'OLLAMA_NO_CLOUD="1", OLLAMA_NOPRUNE="1", USERPROFILE')
overrides = {setup_name:setup, launch_name:launcher}
rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
for row in rows[1:]:
    if row[0] in overrides:
        content = overrides[row[0]]
        row[1:3] = [str(len(content)), hashlib.sha256(content).hexdigest()]
buf = io.StringIO(newline="")
csv.writer(buf).writerows(rows)
data = buf.getvalue().encode('utf-8-sig')
overrides[manifest] = data
if hashlib.sha256(data).hexdigest() != index["teacherManifest"]:
    raise ValueError("教师版启动清单核验失败")
records = {manifest: (len(data), index["teacherManifest"])}
for row in list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))[1:]:
    filename, size, digest = row[:3]
    if filename in records:
        raise ValueError("重复的清单路径 " + filename)
    records[filename] = (int(size), digest)
if len(records) != index["count"] or len({n.casefold() for n in records}) != len(records):
    raise ValueError("清单计数或路径异常")
check_path(stage)
seen = set()
for number, part in enumerate(parts):
    print("解压并校验", part.name, flush=True)
    with zipfile.ZipFile(part) as z:
        if len(z.infolist()) != index["assets"][number]["count"]:
            raise ValueError("附件文件数异常")
        for entry in z.infolist():
            path = entry.filename
            name = path[len(prefix):]
            if number == 0 and name in (manifest, "01_软件系统/统一教学门户/start_platform.py"):
                # 附件散列已校验。这两项由随包组件提供更新后的版本。
                continue
            if (not path.startswith(prefix) or name not in records or name in seen
                    or ":" in path or "\\" in path or ".." in PurePosixPath(path).parts
                    or name.startswith("04_AI与数字人/") != (number == 1)):
                raise ValueError("异常路径 " + path)
            dest = stage / path
            if not dest.resolve().is_relative_to(stage):
                raise ValueError("解压路径异常")
            dest.parent.mkdir(parents=True, exist_ok=True)
            for parent in dest.parents:
                if parent == stage:
                    break
                check_path(parent)
            size, digest = records[name]
            if name not in overrides and size != entry.file_size:
                raise ValueError("大小不符 " + name)
            if dest.exists():
                check_path(dest)
                verify_file(dest, size, digest)
            else:
                tmp = dest.with_name(dest.name + ".partial")
                if tmp.exists():
                    check_path(tmp)
                    tmp.unlink()
                stream = io.BytesIO(overrides[name]) if name in overrides else z.open(entry)
                with stream as src, tmp.open("xb") as out:
                    actual = hashed(src, out)
                if actual != digest:
                    raise ValueError("SHA-256 不符 " + name)
                tmp.rename(dest)
            seen.add(name)
            if len(seen) % 500 == 0:
                print(len(seen), "/", len(records), flush=True)
if seen != set(records) or {p.relative_to(project).as_posix() for p in project.rglob("*") if p.is_file()} != seen:
    raise ValueError("缺少文件或存在额外文件")
if {p.name for p in project.iterdir() if p.is_dir() and p.name[:2].isdigit()} != set(index["directories"]):
    raise ValueError("七大目录核验失败")
print("逐文件校验完成，正在合成完整 ZIP。大型模型压缩需要数分钟。", flush=True)
pending = archive.with_suffix(".zip.partial")
if pending.exists():
    check_path(pending)
    pending.unlink()
with zipfile.ZipFile(pending, "x", zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as out:
    for i, name in enumerate(sorted(records), 1):
        out.write(project / name, prefix + name)
        if i % 500 == 0 or records[name][0] > 200000000:
            print("打包", i, "/", len(records), flush=True)
with zipfile.ZipFile(pending) as z:
    if len(z.infolist()) != len(records):
        raise ValueError("合成包数量异常")
    for name, (size, digest) in records.items():
        with z.open(prefix + name) as stream:
            if hashed(stream) != digest:
                raise ValueError("合成包复核失败 " + name)
with pending.open("rb") as stream:
    checksum = hashed(stream)
(stage / final.name).rename(final)
try:
    pending.rename(archive)
except OSError:
    final.rename(stage / final.name)
    raise
print("完成", len(records), "个文件", folder / prefix, flush=True)
print("完整压缩包", archive, flush=True)
print("SHA-256", checksum, flush=True)
print("已包含 Python 和 AI 推理运行组件。双击项目内的「打开虚拟仿真实训平台.cmd」即可进入。", flush=True)

'@
    [IO.File]::WriteAllText($script,$code,[Text.UTF8Encoding]::new($false))
    $archive = [IO.Compression.ZipFile]::OpenRead((Join-Path $downloads $index.assets[0].name))
    try {
        $runtime = $index.prefix+'01_软件系统/Python运行时/'
        foreach ($entry in $archive.Entries) {
            if (!$entry.FullName.StartsWith($runtime,[StringComparison]::Ordinal)) { continue }
            $leaf=$entry.FullName.Substring($runtime.Length)
            if ($leaf -notmatch '^[a-zA-Z0-9._-]+$' -or $leaf -in '.','..') { throw '运行时路径异常' }
            [IO.Compression.ZipFileExtensions]::ExtractToFile($entry,(Join-Path $temp $leaf))
        }
    } finally { $archive.Dispose() }
    $python=Join-Path $temp 'python.exe'
    & $python -I -B -X utf8 $script $Destination $config
    if ($LASTEXITCODE -ne 0) { throw "恢复未完成，退出码 $LASTEXITCODE" }
} finally {
    $client.Dispose()
    $lock.Dispose()
    if ($temp -and [IO.Path]::GetDirectoryName($temp) -eq $downloads -and [IO.Path]::GetFileName($temp) -match '^校验-[0-9a-f]{8}$') {
        foreach ($file in [IO.Directory]::GetFiles($temp)) { [IO.File]::Delete($file) }
        [IO.Directory]::Delete($temp,$false)
    }
}
