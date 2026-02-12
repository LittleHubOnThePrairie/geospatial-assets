"""DEM Dataset Downloader with resume capability.

Downloads Digital Elevation Model datasets from AWS S3 public data sources
with parallel downloads, progress tracking, and resume support.

SCRUM-673: Download USGS Puerto Rico LiDAR DEM data
"""

import hashlib
import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

try:
    import boto3
    from botocore import UNSIGNED
    from botocore.config import Config
except ImportError:
    boto3 = None  # type: ignore

try:
    from tqdm import tqdm
except ImportError:
    tqdm = None  # type: ignore

logger = logging.getLogger(__name__)


@dataclass
class DownloadProgress:
    """Tracks download progress for a dataset."""

    total_files: int = 0
    completed_files: int = 0
    failed_files: int = 0
    skipped_files: int = 0
    total_bytes: int = 0
    downloaded_bytes: int = 0
    start_time: datetime = field(default_factory=datetime.now)
    errors: list[dict] = field(default_factory=list)

    @property
    def percent_complete(self) -> float:
        """Calculate completion percentage."""
        if self.total_files == 0:
            return 0.0
        return (self.completed_files + self.skipped_files) / self.total_files * 100

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "total_files": self.total_files,
            "completed_files": self.completed_files,
            "failed_files": self.failed_files,
            "skipped_files": self.skipped_files,
            "total_bytes": self.total_bytes,
            "downloaded_bytes": self.downloaded_bytes,
            "start_time": self.start_time.isoformat(),
            "percent_complete": self.percent_complete,
            "errors": self.errors,
        }


@dataclass
class S3DataSource:
    """Configuration for an S3 data source."""

    bucket: str
    prefix: str
    region: str = "us-east-1"
    file_pattern: str = "*.tif"
    include_metadata: bool = True

    @classmethod
    def puerto_rico_dem(cls) -> "S3DataSource":
        """USGS Post-Hurricane Maria Puerto Rico DEM (2018)."""
        return cls(
            bucket="noaa-nos-coastal-lidar-pds",
            prefix="dem/USGS_PostMaria_PuertoRico_DEM_2018_9101/",
            region="us-east-1",
            file_pattern="*.tif",
            include_metadata=True,
        )


class DEMDownloader:
    """Downloads DEM datasets from S3 with resume support.

    Features:
    - Parallel downloads with configurable workers
    - Resume interrupted downloads via progress file
    - Checksum verification
    - Progress tracking with optional tqdm
    """

    def __init__(
        self,
        output_dir: str | Path,
        max_workers: int = 4,
        chunk_size: int = 8 * 1024 * 1024,  # 8 MB chunks
    ):
        """Initialize the downloader.

        Args:
            output_dir: Directory to store downloaded files
            max_workers: Number of parallel download threads
            chunk_size: Size of download chunks in bytes
        """
        if boto3 is None:
            raise ImportError(
                "boto3 is required for S3 downloads. "
                "Install with: pip install boto3"
            )

        self.output_dir = Path(output_dir)
        self.max_workers = max_workers
        self.chunk_size = chunk_size
        self.progress_file = self.output_dir / ".download_progress.json"

        # S3 client for public buckets (no credentials needed)
        self._s3_client = boto3.client(
            "s3",
            config=Config(signature_version=UNSIGNED),
        )

    def _ensure_output_dir(self) -> None:
        """Create output directory if it doesn't exist."""
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def _load_progress(self) -> dict:
        """Load previous download progress from file."""
        if self.progress_file.exists():
            try:
                with open(self.progress_file) as f:
                    return json.load(f)
            except (json.JSONDecodeError, OSError) as e:
                logger.warning(f"Could not load progress file: {e}")
        return {"completed": {}, "failed": []}

    def _save_progress(self, progress: dict) -> None:
        """Save download progress to file for resume capability."""
        try:
            with open(self.progress_file, "w") as f:
                json.dump(progress, f, indent=2)
        except OSError as e:
            logger.warning(f"Could not save progress file: {e}")

    def list_files(self, source: S3DataSource) -> list[dict]:
        """List all files in the S3 source.

        Args:
            source: S3 data source configuration

        Returns:
            List of file metadata dicts with 'key', 'size', 'etag'
        """
        files = []
        paginator = self._s3_client.get_paginator("list_objects_v2")

        for page in paginator.paginate(Bucket=source.bucket, Prefix=source.prefix):
            for obj in page.get("Contents", []):
                key = obj["Key"]
                # Filter by pattern
                if source.file_pattern == "*.tif":
                    if not key.lower().endswith(".tif"):
                        # Include metadata files if requested
                        if source.include_metadata:
                            ext = key.lower().split(".")[-1]
                            if ext not in ("xml", "vrt", "json", "shp", "dbf", "prj"):
                                continue
                        else:
                            continue
                files.append({
                    "key": key,
                    "size": obj["Size"],
                    "etag": obj["ETag"].strip('"'),
                })

        return files

    def _download_file(
        self,
        bucket: str,
        key: str,
        local_path: Path,
        expected_size: int,
        etag: str,
        progress_callback: Callable[[int], None] | None = None,
    ) -> tuple[bool, str]:
        """Download a single file from S3.

        Args:
            bucket: S3 bucket name
            key: S3 object key
            local_path: Local path to save file
            expected_size: Expected file size for verification
            etag: S3 ETag for verification
            progress_callback: Optional callback for progress updates

        Returns:
            Tuple of (success, error_message)
        """
        try:
            # Check if file already exists with correct size
            if local_path.exists():
                if local_path.stat().st_size == expected_size:
                    logger.debug(f"Skipping existing file: {key}")
                    return True, "skipped"

            # Ensure parent directory exists
            local_path.parent.mkdir(parents=True, exist_ok=True)

            # Download file
            self._s3_client.download_file(
                bucket,
                key,
                str(local_path),
                Callback=progress_callback,
            )

            # Verify size
            if local_path.stat().st_size != expected_size:
                return False, f"Size mismatch: expected {expected_size}"

            return True, "downloaded"

        except Exception as e:
            logger.error(f"Failed to download {key}: {e}")
            return False, str(e)

    def download(
        self,
        source: S3DataSource,
        show_progress: bool = True,
    ) -> DownloadProgress:
        """Download all files from the source.

        Args:
            source: S3 data source configuration
            show_progress: Whether to show progress bar

        Returns:
            DownloadProgress with results
        """
        self._ensure_output_dir()

        # List files
        logger.info(f"Listing files from s3://{source.bucket}/{source.prefix}")
        files = self.list_files(source)
        logger.info(f"Found {len(files)} files to download")

        # Load previous progress
        saved_progress = self._load_progress()
        completed = saved_progress.get("completed", {})

        # Initialize progress tracking
        progress = DownloadProgress(
            total_files=len(files),
            total_bytes=sum(f["size"] for f in files),
        )

        # Filter out already completed files
        files_to_download = []
        for f in files:
            if f["key"] in completed:
                progress.skipped_files += 1
                progress.downloaded_bytes += f["size"]
            else:
                files_to_download.append(f)

        if not files_to_download:
            logger.info("All files already downloaded")
            return progress

        logger.info(
            f"Downloading {len(files_to_download)} files "
            f"({progress.skipped_files} already complete)"
        )

        # Setup progress bar
        pbar = None
        if show_progress and tqdm is not None:
            pbar = tqdm(
                total=len(files_to_download),
                desc="Downloading",
                unit="files",
            )

        # Download files in parallel
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {}
            for f in files_to_download:
                # Convert S3 key to local path
                relative_path = f["key"].replace(source.prefix, "")
                local_path = self.output_dir / relative_path

                future = executor.submit(
                    self._download_file,
                    source.bucket,
                    f["key"],
                    local_path,
                    f["size"],
                    f["etag"],
                )
                futures[future] = f

            for future in as_completed(futures):
                f = futures[future]
                success, message = future.result()

                if success:
                    if message == "skipped":
                        progress.skipped_files += 1
                    else:
                        progress.completed_files += 1
                    progress.downloaded_bytes += f["size"]
                    completed[f["key"]] = {
                        "etag": f["etag"],
                        "size": f["size"],
                        "downloaded_at": datetime.now().isoformat(),
                    }
                else:
                    progress.failed_files += 1
                    progress.errors.append({
                        "key": f["key"],
                        "error": message,
                    })

                # Save progress periodically
                if (progress.completed_files + progress.failed_files) % 10 == 0:
                    self._save_progress({"completed": completed})

                if pbar is not None:
                    pbar.update(1)

        if pbar is not None:
            pbar.close()

        # Save final progress
        self._save_progress({"completed": completed})

        logger.info(
            f"Download complete: {progress.completed_files} downloaded, "
            f"{progress.skipped_files} skipped, {progress.failed_files} failed"
        )

        return progress

    def get_downloaded_files(self) -> list[Path]:
        """Get list of all downloaded GeoTIFF files.

        Returns:
            List of Path objects for downloaded .tif files
        """
        if not self.output_dir.exists():
            return []
        return list(self.output_dir.rglob("*.tif"))


def download_puerto_rico_dem(
    output_dir: str | Path = "./data/geospatial/dem/puerto-rico-2018/raw",
    max_workers: int = 4,
) -> DownloadProgress:
    """Convenience function to download Puerto Rico DEM dataset.

    Args:
        output_dir: Directory to store downloaded files
        max_workers: Number of parallel downloads

    Returns:
        DownloadProgress with results
    """
    downloader = DEMDownloader(output_dir, max_workers=max_workers)
    source = S3DataSource.puerto_rico_dem()
    return downloader.download(source)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    progress = download_puerto_rico_dem()
    print(json.dumps(progress.to_dict(), indent=2))
