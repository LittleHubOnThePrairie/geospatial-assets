"""Manifest Generator for Geospatial Datasets.

Generates file manifests with checksums, spatial indexes, and metadata
for geospatial datasets to enable validation and efficient querying.

SCRUM-673: Organize and validate Puerto Rico DEM data
"""

import hashlib
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

try:
    import rasterio
    from rasterio.crs import CRS
except ImportError:
    rasterio = None  # type: ignore

try:
    from tqdm import tqdm
except ImportError:
    tqdm = None  # type: ignore

logger = logging.getLogger(__name__)


@dataclass
class TileMetadata:
    """Metadata for a single raster tile."""

    path: str
    filename: str
    size_bytes: int
    checksum_md5: str
    checksum_sha256: str
    width: int | None = None
    height: int | None = None
    crs: str | None = None
    bounds: tuple[float, float, float, float] | None = None
    resolution: tuple[float, float] | None = None
    dtype: str | None = None
    nodata: float | None = None
    band_count: int | None = None

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "path": self.path,
            "filename": self.filename,
            "size_bytes": self.size_bytes,
            "checksum_md5": self.checksum_md5,
            "checksum_sha256": self.checksum_sha256,
            "width": self.width,
            "height": self.height,
            "crs": self.crs,
            "bounds": self.bounds,
            "resolution": self.resolution,
            "dtype": self.dtype,
            "nodata": self.nodata,
            "band_count": self.band_count,
        }

    def to_geojson_feature(self) -> dict | None:
        """Convert to GeoJSON feature for spatial index."""
        if self.bounds is None:
            return None

        left, bottom, right, top = self.bounds
        return {
            "type": "Feature",
            "properties": {
                "filename": self.filename,
                "path": self.path,
                "size_bytes": self.size_bytes,
                "checksum_md5": self.checksum_md5,
                "crs": self.crs,
                "resolution": self.resolution,
            },
            "geometry": {
                "type": "Polygon",
                "coordinates": [[
                    [left, bottom],
                    [right, bottom],
                    [right, top],
                    [left, top],
                    [left, bottom],
                ]],
            },
        }


@dataclass
class DatasetManifest:
    """Complete manifest for a geospatial dataset."""

    name: str
    description: str
    created_at: str
    source_url: str | None = None
    total_files: int = 0
    total_size_bytes: int = 0
    crs: str | None = None
    bounds: tuple[float, float, float, float] | None = None
    tiles: list[TileMetadata] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "name": self.name,
            "description": self.description,
            "created_at": self.created_at,
            "source_url": self.source_url,
            "total_files": self.total_files,
            "total_size_bytes": self.total_size_bytes,
            "total_size_gb": round(self.total_size_bytes / 1e9, 2),
            "crs": self.crs,
            "bounds": self.bounds,
            "metadata": self.metadata,
            "tiles": [t.to_dict() for t in self.tiles],
        }

    def to_geojson(self) -> dict:
        """Convert to GeoJSON FeatureCollection for spatial index."""
        features = []
        for tile in self.tiles:
            feature = tile.to_geojson_feature()
            if feature is not None:
                features.append(feature)

        return {
            "type": "FeatureCollection",
            "name": self.name,
            "crs": {"type": "name", "properties": {"name": self.crs}},
            "features": features,
        }


def _compute_checksums(file_path: Path) -> tuple[str, str]:
    """Compute MD5 and SHA256 checksums for a file.

    Args:
        file_path: Path to file

    Returns:
        Tuple of (md5_hex, sha256_hex)
    """
    md5 = hashlib.md5()
    sha256 = hashlib.sha256()

    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            md5.update(chunk)
            sha256.update(chunk)

    return md5.hexdigest(), sha256.hexdigest()


def _extract_raster_metadata(file_path: Path) -> dict:
    """Extract spatial metadata from a raster file.

    Args:
        file_path: Path to raster file

    Returns:
        Dictionary with raster metadata
    """
    if rasterio is None:
        return {}

    try:
        with rasterio.open(file_path) as src:
            return {
                "width": src.width,
                "height": src.height,
                "crs": str(src.crs) if src.crs else None,
                "bounds": src.bounds,
                "resolution": src.res,
                "dtype": str(src.dtypes[0]),
                "nodata": src.nodata,
                "band_count": src.count,
            }
    except Exception as e:
        logger.warning(f"Could not read raster metadata from {file_path}: {e}")
        return {}


class ManifestGenerator:
    """Generates manifests and spatial indexes for geospatial datasets.

    Features:
    - File checksums (MD5, SHA256) for integrity verification
    - Raster metadata extraction (bounds, CRS, resolution)
    - GeoJSON spatial index generation
    - Validation against existing manifests
    """

    def __init__(
        self,
        data_dir: str | Path,
        output_dir: str | Path | None = None,
    ):
        """Initialize the manifest generator.

        Args:
            data_dir: Directory containing geospatial data
            output_dir: Directory for manifest files (default: data_dir/metadata)
        """
        self.data_dir = Path(data_dir)
        self.output_dir = Path(output_dir) if output_dir else self.data_dir / "metadata"

    def _ensure_output_dir(self) -> None:
        """Create output directory if it doesn't exist."""
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def get_raster_files(self) -> list[Path]:
        """Get list of raster files in data directory.

        Returns:
            List of Path objects for .tif files
        """
        if not self.data_dir.exists():
            return []
        return sorted(self.data_dir.rglob("*.tif"))

    def generate(
        self,
        name: str,
        description: str,
        source_url: str | None = None,
        show_progress: bool = True,
        include_checksums: bool = True,
        include_spatial: bool = True,
    ) -> DatasetManifest:
        """Generate manifest for the dataset.

        Args:
            name: Dataset name
            description: Dataset description
            source_url: Original data source URL
            show_progress: Show progress bar
            include_checksums: Compute file checksums
            include_spatial: Extract spatial metadata

        Returns:
            DatasetManifest with all tile information
        """
        self._ensure_output_dir()

        files = self.get_raster_files()
        if not files:
            logger.warning(f"No .tif files found in {self.data_dir}")
            return DatasetManifest(
                name=name,
                description=description,
                created_at=datetime.now().isoformat(),
                source_url=source_url,
            )

        logger.info(f"Processing {len(files)} files for manifest")

        # Setup progress bar
        pbar = None
        if show_progress and tqdm is not None:
            pbar = tqdm(total=len(files), desc="Generating manifest", unit="files")

        tiles = []
        all_bounds = []
        dataset_crs = None

        for file_path in files:
            relative_path = str(file_path.relative_to(self.data_dir))
            size = file_path.stat().st_size

            # Compute checksums
            md5, sha256 = ("", "")
            if include_checksums:
                md5, sha256 = _compute_checksums(file_path)

            # Extract raster metadata
            raster_meta = {}
            if include_spatial:
                raster_meta = _extract_raster_metadata(file_path)

            # Track CRS and bounds
            if raster_meta.get("crs") and dataset_crs is None:
                dataset_crs = raster_meta["crs"]
            if raster_meta.get("bounds"):
                all_bounds.append(raster_meta["bounds"])

            tile = TileMetadata(
                path=relative_path,
                filename=file_path.name,
                size_bytes=size,
                checksum_md5=md5,
                checksum_sha256=sha256,
                **raster_meta,
            )
            tiles.append(tile)

            if pbar is not None:
                pbar.update(1)

        if pbar is not None:
            pbar.close()

        # Compute dataset bounds
        dataset_bounds = None
        if all_bounds:
            dataset_bounds = (
                min(b[0] for b in all_bounds),  # left
                min(b[1] for b in all_bounds),  # bottom
                max(b[2] for b in all_bounds),  # right
                max(b[3] for b in all_bounds),  # top
            )

        manifest = DatasetManifest(
            name=name,
            description=description,
            created_at=datetime.now().isoformat(),
            source_url=source_url,
            total_files=len(tiles),
            total_size_bytes=sum(t.size_bytes for t in tiles),
            crs=dataset_crs,
            bounds=dataset_bounds,
            tiles=tiles,
        )

        logger.info(
            f"Manifest generated: {manifest.total_files} files, "
            f"{manifest.total_size_bytes / 1e9:.2f} GB"
        )

        return manifest

    def save_manifest(self, manifest: DatasetManifest) -> Path:
        """Save manifest to JSON file.

        Args:
            manifest: DatasetManifest to save

        Returns:
            Path to saved manifest file
        """
        self._ensure_output_dir()
        manifest_path = self.output_dir / "manifest.json"

        with open(manifest_path, "w") as f:
            json.dump(manifest.to_dict(), f, indent=2)

        logger.info(f"Manifest saved to {manifest_path}")
        return manifest_path

    def save_tile_index(self, manifest: DatasetManifest) -> Path:
        """Save spatial tile index as GeoJSON.

        Args:
            manifest: DatasetManifest to convert

        Returns:
            Path to saved GeoJSON file
        """
        self._ensure_output_dir()
        index_path = self.output_dir / "tile_index.geojson"

        geojson = manifest.to_geojson()
        with open(index_path, "w") as f:
            json.dump(geojson, f, indent=2)

        logger.info(f"Tile index saved to {index_path}")
        return index_path

    def validate(self, manifest: DatasetManifest) -> tuple[bool, list[str]]:
        """Validate files against manifest checksums.

        Args:
            manifest: Manifest to validate against

        Returns:
            Tuple of (all_valid, list of error messages)
        """
        errors = []

        for tile in manifest.tiles:
            file_path = self.data_dir / tile.path

            # Check file exists
            if not file_path.exists():
                errors.append(f"Missing file: {tile.path}")
                continue

            # Check size
            actual_size = file_path.stat().st_size
            if actual_size != tile.size_bytes:
                errors.append(
                    f"Size mismatch for {tile.path}: "
                    f"expected {tile.size_bytes}, got {actual_size}"
                )
                continue

            # Check checksum
            if tile.checksum_md5:
                actual_md5, _ = _compute_checksums(file_path)
                if actual_md5 != tile.checksum_md5:
                    errors.append(f"Checksum mismatch for {tile.path}")

        if errors:
            logger.warning(f"Validation failed with {len(errors)} errors")
        else:
            logger.info("Validation passed: all files match manifest")

        return len(errors) == 0, errors


def generate_dem_manifest(
    data_dir: str | Path = "./data/geospatial/dem/puerto-rico-2018/compressed",
    name: str = "USGS Puerto Rico LiDAR DEM 2018",
    description: str = "Post-Hurricane Maria Digital Elevation Model",
    source_url: str = "https://noaa-nos-coastal-lidar-pds.s3.amazonaws.com/dem/USGS_PostMaria_PuertoRico_DEM_2018_9101/",
) -> DatasetManifest:
    """Convenience function to generate manifest for Puerto Rico DEM.

    Args:
        data_dir: Directory with compressed COG files
        name: Dataset name
        description: Dataset description
        source_url: Original data source URL

    Returns:
        DatasetManifest with all tile information
    """
    generator = ManifestGenerator(data_dir)
    manifest = generator.generate(
        name=name,
        description=description,
        source_url=source_url,
    )
    generator.save_manifest(manifest)
    generator.save_tile_index(manifest)
    return manifest


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    manifest = generate_dem_manifest()
    print(json.dumps(manifest.to_dict(), indent=2))
