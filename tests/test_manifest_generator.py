"""Tests for ManifestGenerator.

SCRUM-673: Validate manifest generation and validation.
"""

import json
import tempfile
from pathlib import Path

import pytest

from geospatial.manifest_generator import (
    ManifestGenerator,
    TileMetadata,
    DatasetManifest,
    _compute_checksums,
)


class TestComputeChecksums:
    """Tests for checksum computation."""

    def test_compute_checksums_returns_md5_and_sha256(self, tmp_path: Path) -> None:
        """Should return both MD5 and SHA256 checksums."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("Hello, World!")

        md5, sha256 = _compute_checksums(test_file)

        assert len(md5) == 32  # MD5 is 32 hex chars
        assert len(sha256) == 64  # SHA256 is 64 hex chars

    def test_compute_checksums_deterministic(self, tmp_path: Path) -> None:
        """Should return same checksums for same content."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("Deterministic content")

        md5_1, sha256_1 = _compute_checksums(test_file)
        md5_2, sha256_2 = _compute_checksums(test_file)

        assert md5_1 == md5_2
        assert sha256_1 == sha256_2


class TestTileMetadata:
    """Tests for TileMetadata dataclass."""

    def test_to_dict(self) -> None:
        """Should convert to dictionary."""
        tile = TileMetadata(
            path="tiles/tile_001.tif",
            filename="tile_001.tif",
            size_bytes=1024000,
            checksum_md5="abc123",
            checksum_sha256="def456",
            width=256,
            height=256,
        )

        result = tile.to_dict()

        assert result["path"] == "tiles/tile_001.tif"
        assert result["size_bytes"] == 1024000
        assert result["width"] == 256

    def test_to_geojson_feature_with_bounds(self) -> None:
        """Should create GeoJSON feature with bounds."""
        tile = TileMetadata(
            path="tile.tif",
            filename="tile.tif",
            size_bytes=1000,
            checksum_md5="abc",
            checksum_sha256="def",
            bounds=(-66.5, 18.0, -66.0, 18.5),
        )

        feature = tile.to_geojson_feature()

        assert feature is not None
        assert feature["type"] == "Feature"
        assert feature["geometry"]["type"] == "Polygon"
        assert feature["properties"]["filename"] == "tile.tif"

    def test_to_geojson_feature_without_bounds(self) -> None:
        """Should return None without bounds."""
        tile = TileMetadata(
            path="tile.tif",
            filename="tile.tif",
            size_bytes=1000,
            checksum_md5="abc",
            checksum_sha256="def",
        )

        feature = tile.to_geojson_feature()

        assert feature is None


class TestDatasetManifest:
    """Tests for DatasetManifest dataclass."""

    def test_to_dict(self) -> None:
        """Should convert to dictionary."""
        manifest = DatasetManifest(
            name="Test Dataset",
            description="Test description",
            created_at="2026-02-10T12:00:00Z",
            total_files=10,
            total_size_bytes=1024000000,
        )

        result = manifest.to_dict()

        assert result["name"] == "Test Dataset"
        assert result["total_files"] == 10
        assert result["total_size_gb"] == 1.02

    def test_to_geojson(self) -> None:
        """Should create GeoJSON FeatureCollection."""
        tile = TileMetadata(
            path="tile.tif",
            filename="tile.tif",
            size_bytes=1000,
            checksum_md5="abc",
            checksum_sha256="def",
            bounds=(-66.5, 18.0, -66.0, 18.5),
        )
        manifest = DatasetManifest(
            name="Test",
            description="Test",
            created_at="2026-02-10",
            crs="EPSG:6566",
            tiles=[tile],
        )

        geojson = manifest.to_geojson()

        assert geojson["type"] == "FeatureCollection"
        assert len(geojson["features"]) == 1


class TestManifestGenerator:
    """Tests for ManifestGenerator."""

    def test_get_raster_files_empty_dir(self, tmp_path: Path) -> None:
        """Should return empty list for empty directory."""
        generator = ManifestGenerator(tmp_path)
        files = generator.get_raster_files()
        assert files == []

    def test_get_raster_files_finds_tif(self, tmp_path: Path) -> None:
        """Should find .tif files."""
        (tmp_path / "tile1.tif").write_bytes(b"fake tif data")
        (tmp_path / "tile2.tif").write_bytes(b"fake tif data")
        (tmp_path / "other.txt").write_text("not a tif")

        generator = ManifestGenerator(tmp_path)
        files = generator.get_raster_files()

        assert len(files) == 2
        assert all(f.suffix == ".tif" for f in files)

    def test_generate_creates_manifest(self, tmp_path: Path) -> None:
        """Should generate manifest with file info."""
        (tmp_path / "tile.tif").write_bytes(b"x" * 1000)

        generator = ManifestGenerator(tmp_path)
        manifest = generator.generate(
            name="Test",
            description="Test dataset",
            show_progress=False,
            include_spatial=False,  # Skip rasterio
        )

        assert manifest.name == "Test"
        assert manifest.total_files == 1
        assert manifest.total_size_bytes == 1000
        assert len(manifest.tiles) == 1
        assert manifest.tiles[0].size_bytes == 1000

    def test_save_manifest_creates_file(self, tmp_path: Path) -> None:
        """Should save manifest to JSON file."""
        (tmp_path / "data").mkdir()
        (tmp_path / "data" / "tile.tif").write_bytes(b"data")

        generator = ManifestGenerator(tmp_path / "data")
        manifest = generator.generate(
            name="Test",
            description="Test",
            show_progress=False,
            include_spatial=False,
        )
        path = generator.save_manifest(manifest)

        assert path.exists()
        with open(path) as f:
            saved = json.load(f)
        assert saved["name"] == "Test"

    def test_validate_passes_for_valid_files(self, tmp_path: Path) -> None:
        """Should pass validation for matching files."""
        (tmp_path / "tile.tif").write_bytes(b"test data")

        generator = ManifestGenerator(tmp_path)
        manifest = generator.generate(
            name="Test",
            description="Test",
            show_progress=False,
            include_spatial=False,
        )

        valid, errors = generator.validate(manifest)

        assert valid
        assert len(errors) == 0

    def test_validate_fails_for_missing_file(self, tmp_path: Path) -> None:
        """Should fail validation for missing files."""
        tile = TileMetadata(
            path="missing.tif",
            filename="missing.tif",
            size_bytes=1000,
            checksum_md5="abc",
            checksum_sha256="def",
        )
        manifest = DatasetManifest(
            name="Test",
            description="Test",
            created_at="2026-02-10",
            tiles=[tile],
        )

        generator = ManifestGenerator(tmp_path)
        valid, errors = generator.validate(manifest)

        assert not valid
        assert "Missing file" in errors[0]

    def test_validate_fails_for_size_mismatch(self, tmp_path: Path) -> None:
        """Should fail validation for size mismatch."""
        (tmp_path / "tile.tif").write_bytes(b"short")

        tile = TileMetadata(
            path="tile.tif",
            filename="tile.tif",
            size_bytes=99999,  # Wrong size
            checksum_md5="abc",
            checksum_sha256="def",
        )
        manifest = DatasetManifest(
            name="Test",
            description="Test",
            created_at="2026-02-10",
            tiles=[tile],
        )

        generator = ManifestGenerator(tmp_path)
        valid, errors = generator.validate(manifest)

        assert not valid
        assert "Size mismatch" in errors[0]
