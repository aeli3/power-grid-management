import argparse
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import boto3


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bucket", required=True)
    args = parser.parse_args()

    s3 = boto3.client("s3")

    with TemporaryDirectory() as directory:
        sources = Path(directory) / "sources.json"
        consumers = Path(directory) / "consumers.json"

        s3.download_file(args.bucket, "seed/sources.json", str(sources))

        s3.download_file(args.bucket, "seed/consumers.json", str(consumers))

        subprocess.run(
            [
                sys.executable,
                "scripts/import_grid.py",
                "--sources",
                str(sources),
                "--consumers",
                str(consumers),
            ],
            check=True,
        )


if __name__ == "__main__":
    main()
