"""
Re-process all existing documents with the current embedding model.
Run inside container: python3 -m scripts.reprocess_all
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import settings
from app.db.models import Document, SessionLocal


def main():
    session = SessionLocal()
    try:
        docs = session.query(Document).all()
        if not docs:
            print("No documents to re-process.")
            return

        print(f"Found {len(docs)} document(s). Re-processing...")
        for doc in docs:
            doc.status = "pending"
        session.commit()

        for doc in docs:
            file_path = os.path.join(settings.upload_dir, doc.filename)
            if not os.path.exists(file_path):
                print(f"  [SKIP] {doc.filename} — file not found at {file_path}")
                doc.status = "failed"
                session.commit()
                continue

            print(f"  [PROCESS] {doc.filename} (id={doc.id})")
            subprocess.Popen(
                [sys.executable, "-m", "scripts.process_document",
                 str(doc.id), file_path, doc.filename],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

        print("Done. Documents are being re-processed in background.")
    finally:
        session.close()


if __name__ == "__main__":
    main()
