"""Run the API with `python -m alphalens_api`."""

import uvicorn


def main() -> None:
    uvicorn.run(
        "alphalens_api.main:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
    )


if __name__ == "__main__":
    main()
