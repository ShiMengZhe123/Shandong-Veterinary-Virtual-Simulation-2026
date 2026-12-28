from pathlib import Path
import os,subprocess,sys
root=Path(__file__).resolve().parents[3]
work=root/'07_测试验收/.work/phase6/maya-repair'
assert work.resolve().is_relative_to(root)
work.mkdir(parents=True,exist_ok=True)
e=root/'07_测试验收/本轮证据/阶段六/Maya场景整改'
assert work.is_relative_to(root) and e.resolve().is_relative_to(root)
maya=Path(sys.argv[1]).resolve(strict=True)
script=Path(sys.argv[2]).resolve(strict=True)
assert script.is_relative_to(root)
directory_names=('prefs','temp','home','local','roaming','workspace','xdg')
for name in directory_names:
    folder=work/name
    assert folder.resolve().is_relative_to(root)
    folder.mkdir(exist_ok=True)
env=dict(os.environ)
for k in ('MAYA_SCRIPT_PATH','MAYA_MODULE_PATH','MAYA_PLUG_IN_PATH','PYTHONPATH','PYTHONHOME','XBMLANGPATH',
          'MAYA_SHELF_PATH','MAYA_PRESET_PATH','MAYA_PACKAGE_PATH','MAYA_TOOL_ICON_PATH'):
    env.pop(k,None)
for key,folder in {'MAYA_APP_DIR':'prefs','MAYA_ENV_DIR':'prefs','MAYA_PROJECT':'workspace',
   'MAYA_PROJECTS_DIR':'workspace','MAYA_TEMPDIR':'temp','TEMP':'temp','TMP':'temp','TMPDIR':'temp',
   'USERPROFILE':'home','HOME':'home','LOCALAPPDATA':'local','APPDATA':'roaming',
   'XDG_CACHE_HOME':'xdg','XDG_CONFIG_HOME':'xdg','XDG_DATA_HOME':'xdg','QT_SHADER_CACHE_DIR':'temp'}.items():
    env[key]=str(work/folder)
env.update(MAYA_DISABLE_CIP='1',MAYA_DISABLE_CER='1',MAYA_DISABLE_CLIC_IPM='1',MAYA_NO_CONSOLE_WINDOW='1',
    MAYA_SKIP_NEW_UI='1',PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1',HOSPITAL_PROJECT_ROOT=str(root),
    HOSPITAL_MAYA_WORK=str(work),HOSPITAL_MAYA_EVIDENCE=str(e),
    MAYA_CMD_FILE_OUTPUT=str(work/'maya-commands.log'),HOSPITAL_MAYA_SCRIPT=str(script))
if env.get("HOMEDRIVE"):
    env["HOMEDRIVE"]=work.drive
    env["HOMEPATH"]=str(work/'home')[len(work.drive):]
log=e/(script.stem+'.log')
with log.open('wb') as out:
    try:
        result=subprocess.run([str(maya),'-B','-c',"import os,runpy; runpy.run_path(os.environ['HOSPITAL_MAYA_SCRIPT'],run_name='__main__')",*sys.argv[3:]],cwd=work/'workspace',env=env,stdout=out,
             stderr=subprocess.STDOUT,timeout=1800 if any(arg.startswith("--refine-pharmacy-plinth") for arg in sys.argv[3:]) else 500)
    finally:
        out.flush()
try:
    rows=log.read_bytes().splitlines()
    def decode(row):
        try:
            return row.decode("utf8")
        except UnicodeDecodeError:
            return row.decode("gb18030",errors="replace")
    print("\n".join(decode(row) for row in rows)[-16000:])
except OSError:
    pass
raise SystemExit(result.returncode)
