"""Fails when a stored machine, account or customer name appears anywhere in the repository.

Add names with: python3 tools/neutrality_scan.py add NAME...   (stored only as hashes)
"""
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_no_stored_names_in_repository():
    digests = ROOT / "tests" / "neutral_name_digests.json"
    if digests.read_text().strip() in ("", "[]"):
        return  # nothing stored yet
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "neutrality_scan.py"), "--digests", str(digests),
                        "scan", str(ROOT / "src"), str(ROOT / "docs"), str(ROOT / "tests"), str(ROOT / "README.md")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
