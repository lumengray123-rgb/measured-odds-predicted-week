"""Sandbox entrypoint: hand the grader the bind receipt, nothing else.

The live bot runs outside the sandbox (python/main.py).  Inside the grader
there is no network and no secret, so this program only copies the committed
PREDICTED.json from the repository root to the output directory, byte for
byte, so two runs always agree.
"""

import os
import shutil
import sys


def main() -> int:
    source_dir = os.environ.get("MAKEFUN_BOT_DIR", "/bot")
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(output_dir, exist_ok=True)
    source = os.path.join(source_dir, "PREDICTED.json")
    target = os.path.join(output_dir, "PREDICTED.json")
    try:
        shutil.copyfile(source, target)
    except OSError as exc:
        print(f"cannot copy PREDICTED.json: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
