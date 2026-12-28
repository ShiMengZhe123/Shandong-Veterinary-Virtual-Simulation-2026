"""按相对路径和 SHA-256 恢复本次交付的配套卷。"""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import os
import shutil
import sys
import tempfile
import zipfile

project = Path(__file__).resolve().parents[2]


def checksum(stream):
    h = hashlib.sha256()
    for data in iter(lambda: stream.read(1048576), b''):
        h.update(data)
    return h.hexdigest()


def verify(path, expected):
    with path.open('rb') as stream:
        if checksum(stream) != expected:
            raise ValueError(f'文件校验失败，请核对版本：{path}')


def original(name):
    path = project / name
    if not path.resolve().is_relative_to(project) or path.resolve() != path or path.is_symlink():
        raise ValueError(f'文件路径异常：{name}')
    return path


def restore(folder):
    with (project / '交付文件清单.csv').open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.reader(f))[1:]
    checks = {}
    for line in (project / '资源包校验.sha256').read_text(encoding='utf8').splitlines():
        sha, filename = line.split('  ', 1)
        if Path(filename).name != filename or not filename.endswith('.zip'):
            raise ValueError(filename)
        checks[filename] = sha
    if set(r[3] for r in rows) != set(checks) | {'普通Git'}:
        raise ValueError('资源卷与文件清单不匹配')
    if len(set(r[0].casefold() for r in rows)) != len(rows):
        raise ValueError('清单有重复路径')
    for name, size, sha, channel, _ in rows:
        path = original(name)
        if channel == '普通Git' or path.exists():
            verify(path, sha)

    def unpack(filename):
        path = folder / filename
        verify(path, checks[filename])
        required = {r[0]:r for r in rows if r[3] == filename}
        with zipfile.ZipFile(path) as archive:
            if sorted(archive.namelist()) != sorted(required):
                raise ValueError(f'卷内文件列表不符：{filename}')
            for name, size, sha, _, _ in required.values():
                dest = original(name)
                if dest.exists():
                    continue
                dest.parent.mkdir(exist_ok=True, parents=True)
                with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
                    part = Path(tmp) / 'part'
                    with archive.open(name) as src, part.open('xb') as out:
                        shutil.copyfileobj(src, out, 1048576)
                    verify(part, sha)
                    if dest.exists():
                        raise FileExistsError(dest)
                    os.rename(part, dest)
        print(f'已恢复 {filename}，共 {len(required)} 项', flush=True)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(unpack, checks))
    for name, size, sha, _, _ in rows:
        path = original(name)
        if path.stat().st_size != int(size):
            raise ValueError(name)
        verify(path, sha)
    print(f'已核实 {len(rows)} 个文件的大小及 SHA-256')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('请指定包含全部 ZIP 文件的配套资源包目录。')
    restore(Path(sys.argv[1]).resolve(strict=True))
