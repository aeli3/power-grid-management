from .app import Console
from .client import GridClient
from .config import Settings


def main() -> None:
    settings = Settings()
    client = GridClient(settings.grid_api_url)
    Console(client).run()


if __name__ == "__main__":
    main()
