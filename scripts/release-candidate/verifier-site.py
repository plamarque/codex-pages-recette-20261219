#!/usr/bin/env python3
"""Compare les réponses publiques à un artefact Pages du même run."""
import argparse
import hashlib
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import PurePosixPath


def files_from_artifact(path):
    files={}
    with tarfile.open(path,'r:*') as archive:
        for entry in archive:
            name=entry.name[2:] if entry.name.startswith('./') else entry.name
            if entry.isdir() and name in ('','.'): continue
            if entry.isdir(): continue
            p=PurePosixPath(name)
            if (not entry.isfile() or not name or name.startswith('/') or '\\' in name
                    or any(part in ('','.','..') for part in name.split('/')) or p.is_absolute() or name in files):
                raise ValueError('Entrée Pages non sûre ou ambiguë')
            stream=archive.extractfile(entry)
            if stream is None: raise ValueError('Entrée Pages illisible')
            data=stream.read()
            if name not in ('CNAME','.nojekyll'):
                files[name]=hashlib.sha256(data).hexdigest()
    if 'index.html' not in files: raise ValueError('Accueil absent')
    return files


def verify(path,base,*,timeout=120,interval=5,fetch=None,clock=time.monotonic,sleep=time.sleep):
    parsed=urllib.parse.urlsplit(base)
    if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError('URL Pages invalide')
    if not base.endswith('/'): base+='/'
    expected=files_from_artifact(path)
    def request(url):
        req=urllib.request.Request(url,headers={'User-Agent':'LaMalice-PagesVerify/1','Cache-Control':'no-cache'})
        with urllib.request.urlopen(req,timeout=15) as response:
            return response.status,response.headers,response.read()
    fetch=fetch or request
    deadline=clock()+timeout
    pending={**expected,'':expected['index.html']}
    while pending:
        for name,digest in list(pending.items()):
            url=base+urllib.parse.quote(name,safe='/')
            try:
                status,headers,body=fetch(url)
                robots=headers.get('X-Robots-Tag','').lower()
                if status==200 and 'noindex' not in robots and hashlib.sha256(body).hexdigest()==digest:
                    del pending[name]
            except (OSError,ValueError,urllib.error.URLError):
                pass
        if not pending:break
        if clock()>=deadline:raise ValueError('Réponses Pages non conformes : '+', '.join(sorted(pending)[:10]))
        sleep(min(interval,max(0,deadline-clock())))
    return len(expected)+1


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('artifact');p.add_argument('url');p.add_argument('--timeout',type=int,default=120)
    args=p.parse_args();print('Réponses vérifiées :',verify(args.artifact,args.url,timeout=args.timeout))
if __name__=='__main__':main()
