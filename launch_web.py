"""Prefer the existing detector environment without installing into it."""
import os,sys,subprocess,runpy
from model_paths import AI,ROOT
os.chdir(ROOT)
def run():
    ai_exe=AI/'.venv/Scripts/python.exe'
    if not ai_exe.is_file():return 77
    modules=['torch','ultralytics','cv2','numpy','PIL','lap']
    check="import importlib.util as u,sys;sys.exit(0 if sys.version_info>=(3,10) and all(u.find_spec(n) is not None for n in "+repr(modules)+") else 1)"
    try:
        if subprocess.run([str(ai_exe),'-I','-c',check],timeout=20).returncode:return 77
    except (OSError,subprocess.TimeoutExpired):return 77
    if '--check' in sys.argv:return subprocess.call([str(ai_exe),str(ROOT/'check_models.py')])
    print('Using the local AI environment. Web packages stay in the website folder.',flush=True)
    return subprocess.call([str(ai_exe),str(ROOT/'launch_web.py'),'--web'])
if __name__=='__main__':
    if '--web' not in sys.argv:sys.exit(run())
    packages=ROOT/'.web-runtime'/sys.implementation.cache_tag
    if not (packages/'.ready').exists():
        packages.mkdir(parents=True,exist_ok=True)
        subprocess.check_call([sys.executable,'-m','pip','install','--upgrade','--target',str(packages),'-r','web_only.txt'])
        (packages/'.ready').touch()
    sys.path.insert(0,str(packages))
    runpy.run_module('app',run_name='__main__')
