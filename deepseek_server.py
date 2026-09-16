#!/usr/bin/env python3
"""Local DeepSeek web harness. No GPU allocation or model startup."""
import os
from pathlib import Path
ROOT = Path(__file__).resolve().parent
NODE = Path('/software/rhel9/manual/install/nodejs/24.4.1/python3.11/bin/node')
CLI = ROOT/'deepseek/install/node_modules/@deepseek-ai/dsh/lib/bin.js'
TAIL_HOST = 'pitt-qwen-svs64.tail079ecc.ts.net:3080'
def environment(home=None):
    os.umask(0o077)
    env = os.environ.copy()
    for name in ['OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'DEEPSEEK_API_KEY']:
        env.pop(name, None)
    env.update(DSH_HOME=str(home or ROOT/'deepseek/home'), DSH_VLLM_API_KEY='local',
               BROWSER='/bin/true', npm_config_cache=str(ROOT/'deepseek/cache/npm'),
               XDG_CACHE_HOME=str(ROOT/'deepseek/cache'),
               PATH=str(NODE.parent)+os.pathsep+env.get('PATH',''))
    return env
if __name__ == '__main__':
    os.chdir(ROOT)
    os.execve(str(NODE), [str(NODE), str(CLI), 'web', '--no-open', '--port', '3080',
                         '--trusted-host', TAIL_HOST], environment())
