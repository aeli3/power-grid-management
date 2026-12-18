import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import boto3
from import_grid_data import import_grid_files


def main() -> None:
    parser = argparse.ArgumentParser(description="Import power grid data from the S3 seed bucket")
    parser.add_argument("--bucket", required=True)
    args = parser.parse_args()

    s3 = boto3.client("s3")

    with TemporaryDirectory() as directory:
        sources = Path(directory) / "sources.json"
        consumers = Path(directory) / "consumers.json"

        s3.download_file(args.bucket, "seed/sources.json", str(sources))
        s3.download_file(args.bucket, "seed/consumers.json", str(consumers))

        import_grid_files(sources, consumers)

    print("Power grid imported successfully")


if __name__ == "__main__":
    main()
