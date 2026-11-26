from pathlib import Path

import uvicorn
from dotenv import load_dotenv


BACKEND_DIRECTORY = Path(__file__).resolve().parent
ENV_FILE = BACKEND_DIRECTORY / ".env"


def main() -> None:
    load_dotenv(ENV_FILE)
    uvicorn.run(
        "app.main:app",
        app_dir=str(BACKEND_DIRECTORY),
        env_file=str(ENV_FILE),
        host="127.0.0.1",
        port=3001,
    )


if __name__ == "__main__":
    main()
