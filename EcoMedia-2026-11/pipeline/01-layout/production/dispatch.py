"""Submit ready layout batches as their PDF inputs arrive."""
from collections import defaultdict
import os
import hashlib
import json
from pathlib import Path
import subprocess
import time

batches = sorted(Path("manifests").glob("*.json"))
if len(batches) != 56:
    raise SystemExit(f"Expected 56 manifests, found {len(batches)}")
inputs = defaultdict(dict)
for batch in batches:
    for row in json.loads(batch.read_text()):
        inputs[batch][row["version_pdf"]] = row

journal = Path("submitted.tsv")
submitted = {line.split("\t")[0] for line in journal.read_text().splitlines()} if journal.exists() else set()
verified = set()
pending = [batch for batch in batches if batch.stem not in submitted]
deadline = time.monotonic() + 12 * 3600

def available(digest, row):
    if digest in verified:
        return True
    pilot_pdf = Path("../pilote_20261125/pdfs") / f"{digest}.pdf"
    corpus_pdf = Path("../pdfs_corpus") / row["transfer_path"]
    for path in (pilot_pdf, corpus_pdf):
        try:
            if path.stat().st_size != row["size_bytes"]:
                continue
            with path.open("rb") as stream:
                checksum = hashlib.sha256()
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    checksum.update(block)
        except FileNotFoundError:
            continue
        if checksum.hexdigest() == digest:
            verified.add(digest)
            return True
    return False

while pending and time.monotonic() < deadline:
    queue = subprocess.check_output(["squeue", "-h", "-u", os.environ.get("USER", ""), "-o", "%j"], text=True)
    capacity = max(0, 8 - sum(name.startswith("eco-layout-") for name in queue.splitlines()))
    if capacity:
        for batch in pending[:]:
            if not all(available(digest, row) for digest, row in inputs[batch].items()):
                continue
            result = subprocess.run(
                ["sbatch", "--parsable", f"--job-name=eco-layout-{batch.stem}", "layout.slurm", str(batch)],
                capture_output=True, text=True,
            )
            if result.returncode:
                print(f"{batch.stem}: {result.stderr.strip()}", flush=True)
                break
            job = result.stdout.strip()
            with journal.open("a") as stream:
                stream.write(f"{batch.stem}\t{job}\n")
            pending.remove(batch)
            capacity -= 1
            print(f"{batch.stem} submitted as {job}; {len(pending)} batches remain", flush=True)
            if not capacity:
                break
    if pending:
        time.sleep(60)

if pending:
    raise SystemExit(f"Deadline reached with {len(pending)} batches waiting")
print("Every batch submitted", flush=True)
