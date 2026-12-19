#!/usr/bin/env python3
"""Restitue un fichier chiffré d'un brouillon dans un répertoire neuf, sans déployer."""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path
import paquet

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('pages', HERE/'preparer-pages.py')
pages = importlib.util.module_from_spec(spec); spec.loader.exec_module(pages)
REPO = re.compile(r'^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$')
SHA = re.compile(r'^[0-9a-f]{64}$')


def github(*args, output=None):
    result = subprocess.run(['gh','api',*args], stdout=output or subprocess.PIPE,
                            stderr=subprocess.PIPE, check=True, timeout=120)
    return result.stdout


def prepare(repo, release, asset, encrypted_sha, sha, destination, expected_cname, password):
    if not REPO.fullmatch(repo) or release <= 0 or asset <= 0 or not SHA.fullmatch(encrypted_sha) or not SHA.fullmatch(sha):
        raise ValueError('Paramètres invalides')
    if not password or len(password) < 32: raise ValueError('Clé absente ou invalide')
    if destination.exists() or destination.is_symlink(): raise ValueError('Destination déjà existante')
    info = json.loads(github(f'repos/{repo}/releases/{release}'))
    if info.get('draft') is not True: raise ValueError('La sauvegarde doit être un brouillon')
    assets = [x for x in info.get('assets',[]) if x.get('id') == asset]
    if len(assets) != 1 or assets[0].get('state') != 'uploaded': raise ValueError('Pièce jointe non présente dans le brouillon')
    if assets[0].get('digest') != 'sha256:'+encrypted_sha: raise ValueError('Empreinte GitHub chiffrée différente')
    with tempfile.TemporaryDirectory(prefix='malice-archive-') as name:
        encrypted=Path(name)/'site.zip.enc'; archive=Path(name)/'site.zip'
        fd=os.open(encrypted,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        with os.fdopen(fd,'wb') as out:
            github('-H','Accept: application/octet-stream',f'repos/{repo}/releases/assets/{asset}',output=out)
        if hashlib.sha256(encrypted.read_bytes()).hexdigest()!=encrypted_sha: raise ValueError('Archive téléchargée altérée')
        actual=paquet.crypt_file(encrypted,archive,password,decrypt=True)
        if actual!=sha: raise ValueError('Empreinte du paquet déchiffré différente')
        manifest=paquet.verify_archive(archive,sha)
        with zipfile.ZipFile(archive) as z:
            if expected_cname == 'NONE':
                if 'CNAME' in manifest['files']: raise ValueError('CNAME interdit dans cette recette')
            elif (not re.fullmatch(r'[A-Za-z0-9.-]+',expected_cname) or 'CNAME' not in manifest['files']
                  or z.read('CNAME').decode('utf-8').strip()!=expected_cname):
                raise ValueError('CNAME différent de la destination approuvée')
        return pages.prepare(archive,sha,destination,publication=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo',required=True);p.add_argument('--release',type=int,required=True);p.add_argument('--asset',type=int,required=True)
    p.add_argument('--encrypted-sha256',required=True);p.add_argument('--sha256',required=True)
    p.add_argument('--destination',type=Path,required=True);p.add_argument('--cname',required=True)
    a=p.parse_args();print(json.dumps(prepare(a.repo,a.release,a.asset,a.encrypted_sha256,a.sha256,a.destination,a.cname,os.environ.get('LA_MALICE_RC_KEY',''))))
if __name__=='__main__':main()
