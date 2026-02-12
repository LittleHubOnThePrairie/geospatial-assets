"""Cloud-Optimized GeoTIFF (COG) Compressor.

Converts standard GeoTIFF files to Cloud-Optimized GeoTIFF format
with configurable compression for efficient cloud storage and streaming.

SCRUM-673: Compress USGS Puerto Rico LiDAR DEM data
"""

import json
import logging
import os
import shutil
import subprocess
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Literal

try:
    from tqdm import tqdm
except ImportError:
    tqdm = None  # type: ignore

try:
    import rasterio
    from rasterio.enums import Resampling
except ImportError:
    rasterio = None  # type: ignore

logger = logging.getLogger(__name__)


class CompressionMethod(Enum):
    """Available compression methods for COG."""

    DEFLATE = "DEFLATE"
    LZW = "LZW"
    ZSTD = "ZSTD"
    NONE = "NONE"


@dataclass
class CompressionStats:
    """Statistics for a single file compression."""

    input_path: str
    output_path: str
    input_size: int
    output_size: int
    compression_ratio: float
    duration_seconds: float
    success: bool
    error: str | None = None

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "input_path": self.input_path,
            "output_path": self.output_path,
            "input_size": self.input_size,
            "output_size": self.output_size,
            "compression_ratio": self.compression_ratio,
            "duration_seconds": self.duration_seconds,
            "success": self.success,
            "error": self.error,
        }


@dataclass
class CompressionProgress:
    """Tracks compression progress for a dataset."""

    total_files: int = 0
    completed_files: int = 0
    failed_files: int = 0
    total_input_bytes: int = 0
    total_output_bytes: int = 0
    start_time: datetime = field(default_factory=datetime.now)
    stats: list[CompressionStats] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)

    @property
    def overall_ratio(self) -> float:
        """Calculate overall compression ratio."""
        if self.total_output_bytes == 0:
            return 0.0
        return self.total_input_bytes / self.total_output_bytes

    @property
    def space_saved_bytes(self) -> int:
        """Calculate bytes saved by compression."""
        return self.total_input_bytes - self.total_output_bytes

    @property
    def space_saved_percent(self) -> float:
        """Calculate percentage of space saved."""
        if self.total_input_bytes == 0:
            return 0.0
        return (self.space_saved_bytes / self.total_input_bytes) * 100

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "total_files": self.total_files,
            "completed_files": self.completed_files,
            "failed_files": self.failed_files,
            "total_input_bytes": self.total_input_bytes,
            "total_output_bytes": self.total_output_bytes,
            "overall_ratio": round(self.overall_ratio, 2),
            "space_saved_bytes": self.space_saved_bytes,
            "space_saved_percent": round(self.space_saved_percent, 1),
            "start_time": self.start_time.isoformat(),
            "duration_seconds": (datetime.now() - self.start_time).total_seconds(),
            "errors": self.errors,
        }


def _check_gdal_available() -> bool:
    """Check if GDAL is available (via rasterio or CLI)."""
    # First check rasterio (preferred)
    if rasterio is not None:
        try:
            # Check if rasterio has COG driver
            return "COG" in rasterio.drivers.raster_driver_extensions()
        except Exception:
            pass

    # Fallback to CLI check
    try:
        result = subprocess.run(
            ["gdal_translate", "--version"],
            capture_output=True,
            text=True,
        )
        return result.returncode == 0
    except FileNotFoundError:
        return False


def _compress_file_rasterio(
    input_path: Path,
    output_path: Path,
    compression: CompressionMethod,
) -> CompressionStats:
    """Compress a single GeoTIFF to COG using rasterio.

    Args:
        input_path: Path to input GeoTIFF
        output_path: Path for output COG
        compression: Compression method to use

    Returns:
        CompressionStats with results
    """
    start_time = datetime.now()
    input_size = input_path.stat().st_size

    try:
        # Ensure output directory exists
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with rasterio.open(input_path) as src:
            # COG profile with compression
            profile = src.profile.copy()
            profile.update(
                driver="GTiff",
                compress=compression.value if compression != CompressionMethod.NONE else None,
                tiled=True,
                blockxsize=512,
                blockysize=512,
                predictor=2 if compression in (CompressionMethod.DEFLATE, CompressionMethod.LZW) else 1,
                copy_src_overviews=True,
                BIGTIFF="IF_SAFER",
            )

            # Write output
            with rasterio.open(output_path, "w", **profile) as dst:
                dst.write(src.read())

                # Build overviews
                factors = [2, 4, 8, 16]
                dst.build_overviews(factors, Resampling.average)
                dst.update_tags(ns="rio_overview", resampling="average")

        output_size = output_path.stat().st_size
        ratio = input_size / output_size if output_size > 0 else 0

        return CompressionStats(
            input_path=str(input_path),
            output_path=str(output_path),
            input_size=input_size,
            output_size=output_size,
            compression_ratio=round(ratio, 2),
            duration_seconds=(datetime.now() - start_time).total_seconds(),
            success=True,
        )

    except Exception as e:
        return CompressionStats(
            input_path=str(input_path),
            output_path=str(output_path),
            input_size=input_size,
            output_size=0,
            compression_ratio=0,
            duration_seconds=(datetime.now() - start_time).total_seconds(),
            success=False,
            error=str(e),
        )


def _compress_file_gdal(
    input_path: Path,
    output_path: Path,
    compression: CompressionMethod,
    use_predictor: bool = True,
    overviews: bool = True,
) -> CompressionStats:
    """Compress a single GeoTIFF to COG using GDAL.

    Args:
        input_path: Path to input GeoTIFF
        output_path: Path for output COG
        compression: Compression method to use
        use_predictor: Use predictor for better compression
        overviews: Generate internal overviews

    Returns:
        CompressionStats with results
    """
    start_time = datetime.now()
    input_size = input_path.stat().st_size

    try:
        # Build gdal_translate command
        cmd = [
            "gdal_translate",
            "-of", "COG",
            "-co", f"COMPRESS={compression.value}",
        ]

        # Add predictor for floating point data
        if use_predictor and compression in (
            CompressionMethod.DEFLATE,
            CompressionMethod.LZW,
            CompressionMethod.ZSTD,
        ):
            cmd.extend(["-co", "PREDICTOR=2"])

        # Add overview settings
        if overviews:
            cmd.extend(["-co", "OVERVIEWS=AUTO"])

        # Input and output paths
        cmd.extend([str(input_path), str(output_path)])

        # Ensure output directory exists
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Run conversion
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
        )

        if result.returncode != 0:
            return CompressionStats(
                input_path=str(input_path),
                output_path=str(output_path),
                input_size=input_size,
                output_size=0,
                compression_ratio=0,
                duration_seconds=(datetime.now() - start_time).total_seconds(),
                success=False,
                error=result.stderr,
            )

        output_size = output_path.stat().st_size
        ratio = input_size / output_size if output_size > 0 else 0

        return CompressionStats(
            input_path=str(input_path),
            output_path=str(output_path),
            input_size=input_size,
            output_size=output_size,
            compression_ratio=round(ratio, 2),
            duration_seconds=(datetime.now() - start_time).total_seconds(),
            success=True,
        )

    except Exception as e:
        return CompressionStats(
            input_path=str(input_path),
            output_path=str(output_path),
            input_size=input_size,
            output_size=0,
            compression_ratio=0,
            duration_seconds=(datetime.now() - start_time).total_seconds(),
            success=False,
            error=str(e),
        )


class COGCompressor:
    """Compresses GeoTIFF files to Cloud-Optimized GeoTIFF format.

    Features:
    - Parallel compression with configurable workers
    - Multiple compression algorithms (DEFLATE, LZW, ZSTD)
    - Progress tracking
    - Automatic overview generation
    """

    def __init__(
        self,
        input_dir: str | Path,
        output_dir: str | Path,
        compression: CompressionMethod = CompressionMethod.DEFLATE,
        max_workers: int = 2,  # CPU-bound, fewer workers
    ):
        """Initialize the compressor.

        Args:
            input_dir: Directory containing input GeoTIFF files
            output_dir: Directory for compressed output files
            compression: Compression method to use
            max_workers: Number of parallel compression processes
        """
        if rasterio is None and not _check_gdal_available():
            raise RuntimeError(
                "Neither rasterio nor GDAL CLI found. "
                "Install with: pip install rasterio"
            )

        self.input_dir = Path(input_dir)
        self.output_dir = Path(output_dir)
        self.compression = compression
        self.max_workers = max_workers
        self.progress_file = self.output_dir / ".compression_progress.json"

    def _ensure_output_dir(self) -> None:
        """Create output directory if it doesn't exist."""
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def _load_progress(self) -> dict:
        """Load previous compression progress."""
        if self.progress_file.exists():
            try:
                with open(self.progress_file) as f:
                    return json.load(f)
            except (json.JSONDecodeError, OSError):
                pass
        return {"completed": {}}

    def _save_progress(self, progress: dict) -> None:
        """Save compression progress."""
        try:
            with open(self.progress_file, "w") as f:
                json.dump(progress, f, indent=2)
        except OSError as e:
            logger.warning(f"Could not save progress: {e}")

    def get_input_files(self) -> list[Path]:
        """Get list of input GeoTIFF files.

        Returns:
            List of Path objects for .tif files
        """
        if not self.input_dir.exists():
            return []
        return sorted(self.input_dir.rglob("*.tif"))

    def compress(
        self,
        skip_existing: bool = True,
        show_progress: bool = True,
    ) -> CompressionProgress:
        """Compress all GeoTIFF files in input directory.

        Args:
            skip_existing: Skip files that already have compressed output
            show_progress: Show progress bar

        Returns:
            CompressionProgress with results
        """
        self._ensure_output_dir()

        # Get input files
        input_files = self.get_input_files()
        if not input_files:
            logger.warning(f"No .tif files found in {self.input_dir}")
            return CompressionProgress()

        logger.info(f"Found {len(input_files)} files to compress")

        # Load previous progress
        saved_progress = self._load_progress()
        completed = saved_progress.get("completed", {})

        # Initialize progress tracking
        progress = CompressionProgress(
            total_files=len(input_files),
            total_input_bytes=sum(f.stat().st_size for f in input_files),
        )

        # Build work queue
        work_items = []
        for input_path in input_files:
            # Compute output path (same relative structure)
            relative = input_path.relative_to(self.input_dir)
            output_path = self.output_dir / relative

            # Skip if already completed
            if skip_existing:
                if str(input_path) in completed:
                    progress.completed_files += 1
                    progress.total_output_bytes += completed[str(input_path)].get(
                        "output_size", 0
                    )
                    continue
                if output_path.exists():
                    progress.completed_files += 1
                    progress.total_output_bytes += output_path.stat().st_size
                    completed[str(input_path)] = {
                        "output_size": output_path.stat().st_size
                    }
                    continue

            work_items.append((input_path, output_path))

        if not work_items:
            logger.info("All files already compressed")
            return progress

        logger.info(
            f"Compressing {len(work_items)} files "
            f"({progress.completed_files} already complete)"
        )

        # Setup progress bar
        pbar = None
        if show_progress and tqdm is not None:
            pbar = tqdm(
                total=len(work_items),
                desc=f"Compressing ({self.compression.value})",
                unit="files",
            )

        # Process files (use sequential for better error handling)
        # Prefer rasterio if available, fallback to GDAL CLI
        compress_func = _compress_file_rasterio if rasterio is not None else _compress_file_gdal

        for input_path, output_path in work_items:
            stats = compress_func(
                input_path,
                output_path,
                self.compression,
            )
            progress.stats.append(stats)

            if stats.success:
                progress.completed_files += 1
                progress.total_output_bytes += stats.output_size
                completed[str(input_path)] = {
                    "output_size": stats.output_size,
                    "ratio": stats.compression_ratio,
                    "completed_at": datetime.now().isoformat(),
                }
            else:
                progress.failed_files += 1
                progress.errors.append({
                    "file": str(input_path),
                    "error": stats.error,
                })

            # Save progress periodically
            if progress.completed_files % 5 == 0:
                self._save_progress({"completed": completed})

            if pbar is not None:
                pbar.update(1)
                pbar.set_postfix(
                    ratio=f"{progress.overall_ratio:.1f}x",
                    saved=f"{progress.space_saved_bytes / 1e9:.1f}GB",
                )

        if pbar is not None:
            pbar.close()

        # Save final progress
        self._save_progress({"completed": completed})

        logger.info(
            f"Compression complete: {progress.completed_files} files, "
            f"{progress.overall_ratio:.1f}x ratio, "
            f"{progress.space_saved_bytes / 1e9:.1f} GB saved"
        )

        return progress


def compress_dem_dataset(
    input_dir: str | Path = "./data/geospatial/dem/puerto-rico-2018/raw",
    output_dir: str | Path = "./data/geospatial/dem/puerto-rico-2018/compressed",
    compression: str = "DEFLATE",
) -> CompressionProgress:
    """Convenience function to compress a DEM dataset.

    Args:
        input_dir: Directory with raw GeoTIFF files
        output_dir: Directory for compressed COG files
        compression: Compression method (DEFLATE, LZW, ZSTD)

    Returns:
        CompressionProgress with results
    """
    method = CompressionMethod[compression.upper()]
    compressor = COGCompressor(input_dir, output_dir, compression=method)
    return compressor.compress()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    progress = compress_dem_dataset()
    print(json.dumps(progress.to_dict(), indent=2))
