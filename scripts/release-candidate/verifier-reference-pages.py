#!/usr/bin/env python3
"""Refuse une référence déjà utilisée pour une tentative de déploiement."""
import argparse
import json
import re
import subprocess

REPO=re.compile(r'^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$')
SHA=re.compile(r'^[0-9a-f]{40}$')

def api(path):
    p=subprocess.run(['gh','api','--paginate','--slurp',path],capture_output=True,check=True,timeout=120)
    pages=json.loads(p.stdout)
    if not isinstance(pages,list):raise ValueError('Réponse GitHub invalide')
    return pages

def check(repo,sha,run_id,attempt,*,get=api):
    if not REPO.fullmatch(repo) or not SHA.fullmatch(sha) or run_id<=0:raise ValueError('Paramètres invalides')
    if attempt!=1:raise ValueError('Ne pas relancer une exécution existante ; créer une nouvelle référence et une nouvelle exécution')
    pages=get(f'repos/{repo}/actions/runs?head_sha={sha}&per_page=100')
    for page in pages:
        for run in page.get('workflow_runs',[]):
            if run.get('id')==run_id:continue
            if run.get('head_sha')!=sha:raise ValueError('Référence GitHub inattendue')
            if run.get('status')!='completed':raise ValueError('Une autre exécution utilise déjà cette référence')
            jobs=get(f'repos/{repo}/actions/runs/{int(run["id"])}/jobs?filter=all&per_page=100')
            for jobpage in jobs:
                for job in jobpage.get('jobs',[]):
                    if job.get('name','').lower()=='deploy' and job.get('conclusion')!='skipped':
                        raise ValueError('Référence déjà utilisée pour un déploiement ; créer une nouvelle référence')
    return True

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--repo',required=True);p.add_argument('--sha',required=True);p.add_argument('--run-id',type=int,required=True);p.add_argument('--attempt',type=int,required=True)
    a=p.parse_args();check(a.repo,a.sha,a.run_id,a.attempt);print('Référence de déploiement non réutilisée')
if __name__=='__main__':main()
