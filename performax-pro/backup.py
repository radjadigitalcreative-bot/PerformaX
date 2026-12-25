"""Run once per day with the application's private state directory."""
import os,sqlite3,tempfile,time
from pathlib import Path

def backup(db):
    folder=db.parent/'backups'
    folder.mkdir(mode=0o700,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=folder) as tmp:
        source=sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)
        dst=sqlite3.connect(tmp.name)
        try:
            source.backup(dst,pages=128)
            if dst.execute('pragma integrity_check').fetchall()!=[('ok',)]:
                raise RuntimeError('Invalid copy')
        finally:
            source.close()
            dst.close()
        os.link(tmp.name,folder/f'pro-{time.time_ns()}.db')
    for old in sorted(folder.glob('pro-*.db'))[:-2]:
        if old.stem[4:].isdigit():
            old.unlink()

if __name__=='__main__':
    backup(Path(os.environ['PRO_DB']).resolve())
