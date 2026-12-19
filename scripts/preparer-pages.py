#!/usr/bin/env python3
"""Prépare un répertoire Pages exact depuis une archive vérifiée, sans déployer."""
import argparse
import json
from pathlib import Path
import paquet


def prepare(archive, sha, destination):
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
    args=parser.parse_args();print(json.dumps(prepare(args.archive,args.sha256,args.destination)))
if __name__=='__main__':main()
