"""Write the OpenAPI document of the API to a file, without starting a server.

    python -m app.export_openapi                      # prints it
    python -m app.export_openapi ../docs/api/openapi.json

The same document is served live at /openapi.json and rendered at /docs.
DEPENDENCY(#43): the API documentation issue decides where the committed copy
lives and adds this command to CI (#29) so it never gets stale.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from app.main import create_app


def openapi_json() -> str:
    return json.dumps(create_app().openapi(), ensure_ascii=False, indent=2) + "\n"


def main() -> None:
    text = openapi_json()
    if len(sys.argv) > 1:
        target = Path(sys.argv[1])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        print(f"OpenAPI written to {target}")
    else:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
        print(text, end="")


if __name__ == "__main__":
    main()
