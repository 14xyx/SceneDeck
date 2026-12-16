"""Optional local publisher for the public SceneDeck checkout. Dry-run unless opted in."""
from pathlib import Path
import argparse, re, subprocess, time, sys

ROOT=Path(__file__).resolve().parents[1]
APPROVED={'https://github.com/14xyx/SceneDeck.git','https://github.com/14xyx/SceneDeck','git@github.com:14xyx/SceneDeck.git'}
def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT,text=True).strip()

def changes():
    if Path(git('rev-parse','--show-toplevel')).resolve()!=ROOT:raise RuntimeError('Use a dedicated repository clone.')
    if git('remote','get-url','--push','--all','origin') not in APPROVED:raise RuntimeError('Unexpected push destination.')
    if git('branch','--show-current')!='main':raise RuntimeError('Use the public main checkout only.')
    if git('diff','--cached','--name-only'):raise RuntimeError('Existing staged changes. Review them first.')
    if git('rev-parse','HEAD')!=git('rev-parse','origin/main'):raise RuntimeError('Resolve unpushed or conflicting commits manually.')
    files=git('diff','--name-only','--diff-filter=M').splitlines()
    selected=[s for s in files if re.fullmatch(r'SKILL\.md|README\.md|requirements\.txt|scripts/[a-z_0-9]+\.py|references/[a-z_0-9]+\.md|references/lookbook\.json',s)]
    for name in selected:
        file=ROOT/name
        if file.is_symlink() or not file.resolve().is_relative_to(ROOT) or file.stat().st_size>500000:
            raise RuntimeError('Review file manually: '+name)
        content=file.read_text(encoding='utf8')
        if re.search(r'PRIVATE KEY|github_pat_|gh[pousr]_[a-zA-Z0-9]{20}|/Users/|/home/|/workspace/|libfile_|\x00',content):
            raise RuntimeError('Potential private content in '+name)
    return {s:git('hash-object','--',s) for s in selected}

def publish(snapshot):
    for suite in ('selftest','arttest','worktest','stagetest'):
        subprocess.run([sys.executable,'scripts/'+suite+'.py'],cwd=ROOT,check=True)
    if snapshot!=changes():raise RuntimeError('Edited during test. Review again.')
    git('fetch','origin','main')
    if changes()!=snapshot:raise RuntimeError('Checkout changed. Review again.')
    git('add','--',*snapshot)
    if set(git('diff','--cached','--name-only').splitlines())!=set(snapshot) or any(git('rev-parse',':'+s)!=h for s,h in snapshot.items()):
        raise RuntimeError('Staged content differs. Review before publishing.')
    git('diff','--cached','--check')
    git('commit','-m','Update tested SceneDeck source')
    git('push','origin','HEAD:main')
    print('Published',git('rev-parse','--short','HEAD'),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument('--publish',action='store_true',help='Test and push pending tracked source edits once')
    mode.add_argument('--watch',action='store_true',help='Publish tracked edits after two stable scans. Ctrl+C stops.')
    args=p.parse_args()
    last=None
    while True:
        snap=changes()
        if snap!=last:print('Tracked source changes:',list(snap),flush=True)
        if snap and (args.publish or (args.watch and last==snap)):publish(snap)
        if not args.watch:break
        last=snap;time.sleep(5)
