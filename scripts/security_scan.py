"""Secret and dependency scan.

    python scripts/security_scan.py            # secret scan + dependency audits (network)
    python scripts/security_scan.py --secrets  # secret scan only (offline; run by check.py)

Secret scan: every file git tracks (and would commit) is searched for API keys, private
keys, and passwords. `.env` and other ignored files are not tracked, so they are not
scanned; that is intended. Dependency audits: pip-audit for the Python environment and
`npm audit` for the frontend (both query public advisory databases).
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IS_WINDOWS = sys.platform == "win32"
VENV = ROOT / ".venv" / ("Scripts" if IS_WINDOWS else "bin")

PATTERNS = {
    "Groq API key": re.compile(r"gsk_[A-Za-z0-9]{20,}"),
    "OpenAI-style key": re.compile(r"sk-[A-Za-z0-9]{32,}"),
    "AWS access key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "Private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "GitHub token": re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}"),
    "Password assignment": re.compile(
        r"(?i)\b(password|passwd|secret)\s*[:=]\s*['\"][^'\"\s]{8,}['\"]"
    ),
}
# Test fixtures use obvious fake passwords on purpose.
ALLOW = (re.compile(r"correct-horse-battery-staple|a-long-enough-password|wrong-password"),)


def tracked_files() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [ROOT / line for line in out.splitlines() if line]


def secret_scan() -> list[str]:
    findings = []
    for path in tracked_files():
        if not path.is_file() or path.stat().st_size > 2_000_000:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue  # binary files (PDF, DOCX, PNG)
        for number, line in enumerate(text.splitlines(), start=1):
            for name, pattern in PATTERNS.items():
                if pattern.search(line) and not any(a.search(line) for a in ALLOW):
                    findings.append(f"{path.relative_to(ROOT)}:{number}: {name}")
    return findings


def main() -> int:
    findings = secret_scan()
    print(f"Secret scan: {len(tracked_files())} files checked, {len(findings)} finding(s).")
    for f in findings:
        print(f"  {f}")
    if "--secrets" in sys.argv:
        return 1 if findings else 0
    print("\npip-audit (Python dependencies):", flush=True)
    pip_code = subprocess.call([str(VENV / "pip-audit"), "--progress-spinner", "off"], cwd=ROOT)
    print("\nnpm audit (frontend dependencies):", flush=True)
    npm = "npm.cmd" if IS_WINDOWS else "npm"
    npm_code = subprocess.call([npm, "audit", "--audit-level=high"], cwd=ROOT / "frontend")
    ok = not findings and pip_code == 0 and npm_code == 0
    print("\nSecurity scan passed." if ok else "\nSecurity scan found problems (see above).")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
