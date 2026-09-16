#!/usr/bin/env python3
"""Print the private per-process DeepSeek sign-in URL for a given serving job."""
import argparse
from pathlib import Path
import re
from urllib.parse import urlsplit, urlunsplit
p=argparse.ArgumentParser(); p.add_argument('job_id',type=int); a=p.parse_args()
log=Path(__file__).resolve().parent/'logs'/f'server-{a.job_id}.log'
urls=re.findall(r'dsh web: (http://127\.0\.0\.1:3080/\?token=[^\s]+)',log.read_text())
if not urls: raise SystemExit('No ready sign-in URL yet; check this job and its private log.')
u=urlsplit(urls[-1]);print(urlunsplit((u.scheme,'pitt-qwen-svs64.tail079ecc.ts.net:3080',u.path,u.query,'')))
print('This is a sign-in secret. It works only while the corresponding serving session is running.')
