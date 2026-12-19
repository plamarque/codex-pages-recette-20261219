#!/usr/bin/env python3
"""Prépare un répertoire Pages exact depuis une archive vérifiée, sans déployer."""
import argparse
import json
import re
import zipfile
from html.parser import HTMLParser
from pathlib import Path
import paquet


class RobotsParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.blocked = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() != 'meta': return
        values = {k.lower(): (v or '') for k, v in attrs}
        if values.get('name', '').lower() not in ('robots', 'googlebot', 'bingbot'): return
        directives = re.split(r'[\s,;]+', values.get('content', '').lower())
        if 'noindex' in directives or 'none' in directives: self.blocked.append(values['name'])


def check_indexability(archive, manifest):
    with zipfile.ZipFile(archive) as z:
        for name in manifest['files']:
            if not name.lower().endswith(('.html', '.htm')): continue
            parser = RobotsParser()
            parser.feed(z.read(name).decode('utf-8'))
            if parser.blocked: raise ValueError(f'Indexation interdite dans {name}: {parser.blocked}')


def prepare(archive, sha, destination, *, publication=False):
    if publication:
        manifest = paquet.verify_archive(archive, sha)
        check_indexability(archive, manifest)
    manifest=paquet.extract_archive(archive,sha,destination)
    files={p.relative_to(destination).as_posix() for p in destination.rglob('*') if p.is_file()}
    if files != set(manifest['files']): raise ValueError('Inventaire de sortie différent')
    for name,info in manifest['files'].items():
        if paquet.digest((destination/name).read_bytes())!=info['sha256']:
            raise ValueError('Fichier de sortie différent : '+name)
    return {'candidate':manifest['candidate'],'archive_sha256':sha,'files':len(files),
            'source_commit':manifest['source_commit']}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive',type=Path);parser.add_argument('destination',type=Path);parser.add_argument('--sha256',required=True)
    parser.add_argument('--publication',action='store_true',help='Refuser les pages HTML non indexables avant publication')
    args=parser.parse_args();print(json.dumps(prepare(args.archive,args.sha256,args.destination,publication=args.publication)))
if __name__=='__main__':main()
