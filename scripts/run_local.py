"""Run locally in the user's terminal; closing the chat does not close that terminal."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)

def main():
    # Reuse this workspace's isolated dependencies if available, never change global Python.
    for directory in [ROOT / '.deps', Path('C:/workspace/fd')]:
        if (directory / 'uvicorn').is_dir() and (directory / 'fastapi').is_dir():
            sys.path.insert(0, str(directory))
            break
    if not all(importlib.util.find_spec(name) for name in ['uvicorn', 'fastapi', 'pydantic']):
        environment = ROOT / '.venv'
        interpreter = environment / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
        if not interpreter.exists():
            subprocess.run([sys.executable, '-m', 'venv', str(environment)], check=True)
        subprocess.run([str(interpreter), '-m', 'pip', 'install', '-r', str(ROOT / 'requirements.txt')], check=True)
        return subprocess.call([str(interpreter), str(Path(__file__).resolve())])
    sys.path.insert(0, str(ROOT))
    import uvicorn
    print('Farraz: http://127.0.0.1:8765', flush=True)
    print('Keep this terminal open. Ctrl+C stops the local server.', flush=True)
    uvicorn.run('api.index:app', host='127.0.0.1', port=8765, log_level='info')
    return 0

if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        pass
