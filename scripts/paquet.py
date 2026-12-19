#!/usr/bin/env python3
"""Fige et vérifie un paquet statique ; ne déploie ni ne contacte la production."""
import argparse
import hashlib
import io
import subprocess
import json
import os
import re
import stat
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

RC = re.compile(r'^v[0-9]+\.[0-9]+\.[0-9]+-rc\.[1-9][0-9]*$')
MAX_FILE = 20 * 1024 * 1024
MAX_TOTAL = 100 * 1024 * 1024


def digest(data):
    return hashlib.sha256(data).hexdigest()


def valid_name(name):
    p = PurePosixPath(name)
    return (bool(name) and not name.startswith('/') and '\\' not in name
            and all(part not in ('', '.', '..') for part in name.split('/'))
            and not any(ord(c) < 32 for c in name) and not p.is_absolute())


def make_archive(source, target, rc, revision):
    if not RC.fullmatch(rc): raise ValueError('Identifiant RC invalide')
    if not re.fullmatch(r'[0-9a-f]{40}', revision): raise ValueError('Révision Git invalide')
    if source.is_symlink() or not source.is_dir(): raise ValueError('Source invalide')
    if target.exists() or target.is_symlink(): raise ValueError('Destination déjà existante')
    if source.resolve() in target.resolve().parents: raise ValueError('Destination dans la source')
    files = []
    for path in sorted(source.rglob('*')):
        if path.is_symlink(): raise ValueError('Lien symbolique refusé')
        if path.is_dir(): continue
        if not path.is_file(): raise ValueError('Fichier spécial refusé')
        name = path.relative_to(source).as_posix()
        if not valid_name(name) or name == 'manifest.json': raise ValueError('Nom interdit')
        data = path.read_bytes()
        if len(data) > MAX_FILE: raise ValueError('Fichier trop volumineux')
        files.append((name, data))
    if not any(name == 'index.html' for name, _ in files): raise ValueError('index.html absent')
    if sum(len(data) for _, data in files) > MAX_TOTAL: raise ValueError('Paquet trop volumineux')
    manifest = {'format': 1, 'candidate': rc, 'source_commit': revision,
                'files': {name: {'sha256': digest(data), 'size': len(data)} for name, data in files}}
    payload = json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    target.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, 'wb') as out, zipfile.ZipFile(out, 'w', compression=zipfile.ZIP_DEFLATED) as z:
            for name, data in [('manifest.json', payload), *files]:
                item = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
                item.compress_type = zipfile.ZIP_DEFLATED
                item.external_attr = (stat.S_IFREG | 0o600) << 16
                z.writestr(item, data)
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return digest(target.read_bytes()), manifest


def verify_archive(archive, expected):
    if not re.fullmatch(r'[0-9a-f]{64}', expected): raise ValueError('Empreinte invalide')
    data = archive.read_bytes()
    if digest(data) != expected: raise ValueError('Empreinte du paquet différente')
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        infos = z.infolist(); names = [i.filename for i in infos]
        if len(names) != len(set(names)) or 'manifest.json' not in names: raise ValueError('Archive ambiguë')
        if any(not valid_name(i.filename) or i.is_dir() or i.file_size > MAX_FILE
               or stat.S_ISLNK(i.external_attr >> 16) for i in infos): raise ValueError('Entrée non sûre')
        if sum(i.file_size for i in infos) > MAX_TOTAL: raise ValueError('Archive trop volumineuse')
        manifest = json.loads(z.read('manifest.json'))
        if manifest.get('format') != 1 or not RC.fullmatch(manifest.get('candidate', '')):
            raise ValueError('Manifeste invalide')
        if not re.fullmatch(r'[0-9a-f]{40}', manifest.get('source_commit', '')):
            raise ValueError('Révision invalide')
        files = manifest.get('files')
        if not isinstance(files, dict) or set(names) != set(files) | {'manifest.json'} or 'index.html' not in files:
            raise ValueError('Inventaire invalide')
        for name, info in files.items():
            blob = z.read(name)
            if info != {'sha256': digest(blob), 'size': len(blob)}: raise ValueError('Fichier modifié')
        return manifest


def extract_archive(archive, expected, target):
    data = archive.read_bytes()
    with tempfile.NamedTemporaryFile(prefix='rc-verification-', delete=True) as snapshot:
        os.fchmod(snapshot.fileno(), 0o600)
        snapshot.write(data); snapshot.flush()
        manifest = verify_archive(Path(snapshot.name), expected)
    if target.exists() or target.is_symlink(): raise ValueError('Destination déjà existante')
    target.mkdir(mode=0o700, parents=False)
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for name in manifest['files']:
                path = target.joinpath(*PurePosixPath(name).parts)
                path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                with os.fdopen(fd, 'wb') as out: out.write(z.read(name))
    except BaseException:
        import shutil
        shutil.rmtree(target)
        raise
    return manifest


def crypt_file(source, target, password, *, decrypt=False):
    if len(password) < 32 or '\n' in password or '\r' in password: raise ValueError('Clé de chiffrement invalide')
    if source.is_symlink() or not source.is_file(): raise ValueError('Source invalide')
    if target.exists() or target.is_symlink(): raise ValueError('Destination déjà existante')
    target.parent.mkdir(parents=True, exist_ok=True)
    readfd, writefd = os.pipe()
    try:
        os.write(writefd, password.encode() + b'\n'); os.close(writefd); writefd = -1
        fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, 'wb') as out, source.open('rb') as src:
            args = ['openssl', 'enc', '-aes-256-cbc', '-pbkdf2', '-iter', '200000', '-pass', f'fd:{readfd}']
            if decrypt: args.append('-d')
            result = subprocess.run(args, stdin=src, stdout=out, stderr=subprocess.PIPE, pass_fds=(readfd,))
        if result.returncode: raise ValueError('Chiffrement ou déchiffrement impossible')
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    finally:
        os.close(readfd)
        if writefd != -1: os.close(writefd)
    return digest(target.read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest='action', required=True)
    create = subs.add_parser('figer'); create.add_argument('source', type=Path); create.add_argument('archive', type=Path); create.add_argument('--rc', required=True); create.add_argument('--commit', required=True)
    verify = subs.add_parser('verifier'); verify.add_argument('archive', type=Path); verify.add_argument('--sha256', required=True)
    extract = subs.add_parser('restituer'); extract.add_argument('archive', type=Path); extract.add_argument('destination', type=Path); extract.add_argument('--sha256', required=True)
    for action in ('chiffrer', 'dechiffrer'):
        command = subs.add_parser(action); command.add_argument('source', type=Path); command.add_argument('destination', type=Path)
    args = parser.parse_args()
    if args.action in ('chiffrer', 'dechiffrer'):
        password = os.environ.get('LA_MALICE_RC_KEY', '')
        print(json.dumps({'sha256': crypt_file(args.source, args.destination, password, decrypt=args.action == 'dechiffrer')}))
    elif args.action == 'figer':
        sha, manifest = make_archive(args.source, args.archive, args.rc, args.commit)
        print(json.dumps({'candidate': manifest['candidate'], 'sha256': sha, 'files': len(manifest['files'])}))
    elif args.action == 'verifier':
        manifest = verify_archive(args.archive, args.sha256)
        print(json.dumps({'candidate': manifest['candidate'], 'files': len(manifest['files'])}))
    else:
        manifest = extract_archive(args.archive, args.sha256, args.destination)
        print(json.dumps({'candidate': manifest['candidate'], 'files': len(manifest['files'])}))

if __name__ == '__main__': main()
