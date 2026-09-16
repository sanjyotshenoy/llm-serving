#!/usr/bin/env python3
"""Run the authenticated OpenCode web UI with all state local to llm-serving."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def environment():
    os.umask(0o077)
    credentials = json.loads((ROOT/'opencode/private/credentials.json').read_text())
    env = os.environ.copy()
    for key, folder in [('XDG_CONFIG_HOME','config'), ('XDG_DATA_HOME','data'), ('XDG_CACHE_HOME','cache'), ('XDG_STATE_HOME','state')]:
        path = ROOT/'opencode'/folder
        path.mkdir(mode=0o700, exist_ok=True)
        env[key] = str(path)
    env.update({
        'OPENCODE_CONFIG': str(ROOT/'opencode/opencode.json'),
        'OPENCODE_SERVER_USERNAME': credentials['username'],
        'OPENCODE_SERVER_PASSWORD': credentials['password'],
        'OPENCODE_DISABLE_AUTOUPDATE': 'true',
        'BROWSER': '/bin/true',
    })
    return env

if __name__ == '__main__':
    os.chdir(ROOT)
    binary = str(ROOT/'opencode/v1.18.30/opencode')
    os.execve(binary, [binary, 'web', '--pure', '--hostname', '127.0.0.1', '--port', '4096'], environment())
