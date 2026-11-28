import sqlite3
import tempfile
import zipfile
from contextlib import closing
from pathlib import Path


def copy_db(src,dst):
    with closing(sqlite3.connect(src)) as source, closing(sqlite3.connect(dst)) as target:
        source.backup(target)


def save(path, office, spool):
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(path,"w",zipfile.ZIP_DEFLATED) as z:
        db=Path(tmp)/"portal"
        copy_db(office,db)
        z.write(db,"portal")
        db.unlink()
        copy_db(spool,db)
        with sqlite3.connect(db) as manifest:
            manifest.execute("delete from parts where (bundle,rev) not in (select bundle,rev from done)")
        z.write(db,"feed")


def load(path, office, spool):
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(path) as z:
        for name,dest in [("portal",office),("feed",spool)]:
            image=Path(tmp)/name
            image.write_bytes(z.read(name))
            copy_db(image,dest)
