"""Export the FastAPI OpenAPI schema for the TypeScript workspace package."""

import json
from pathlib import Path

from alphalens_api.main import app


def main() -> None:
    repository_root = Path(__file__).resolve().parents[1]
    output_path = (
        repository_root
        / "packages"
        / "typescript"
        / "api-client"
        / "openapi.json"
    )
    output_path.write_text(
        json.dumps(app.openapi(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"Exported OpenAPI schema to {output_path}")


if __name__ == "__main__":
    main()
