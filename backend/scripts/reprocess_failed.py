"""
Re-process all failed documents one at a time.
Run inside container: python3 -m scripts.reprocess_failed
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["ORT_DISABLE_MEMORY_ARENA"] = "1"
os.environ["OMP_NUM_THREADS"] = "2"

from app.config import settings
from app.db.models import Document, SessionLocal


def main():
    s = SessionLocal()
    docs = s.query(Document).filter(Document.status == "failed").all()
    s.close()

    if not docs:
        print("No failed documents.")
        return

    print(f"Processing {len(docs)} failed document(s) one at a time...")
    for i, doc in enumerate(docs):
        fpath = os.path.join(settings.upload_dir, doc.filename)
        if not os.path.exists(fpath):
            print(f"  [{i+1}/{len(docs)}] SKIP {doc.filename} — file not found")
            continue

        print(f"  [{i+1}/{len(docs)}] {doc.filename}...", end=" ", flush=True)

        s2 = SessionLocal()
        d = s2.query(Document).filter(Document.id == doc.id).first()
        d.status = "pending"
        s2.commit()
        s2.close()

        r = subprocess.run(
            [sys.executable, "-m", "scripts.process_document", str(doc.id), fpath, doc.filename],
            capture_output=True, text=True, timeout=600,
        )
        if r.returncode == 0:
            print("OK")
        else:
            print(f"FAILED")
            if r.stderr:
                print(f"  {r.stderr.strip()[-200:]}")

    s3 = SessionLocal()
    ready = s3.query(Document).filter(Document.status == "ready").count()
    failed = s3.query(Document).filter(Document.status == "failed").count()
    s3.close()
    print(f"\nDone. Ready: {ready}, Failed: {failed}")


if __name__ == "__main__":
    main()
