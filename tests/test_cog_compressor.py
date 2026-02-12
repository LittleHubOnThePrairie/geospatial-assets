"""Tests for COGCompressor.

SCRUM-673: Validate COG compression functionality.
"""

import json
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from geospatial.cog_compressor import (
    CompressionMethod,
    CompressionStats,
    CompressionProgress,
    _check_gdal_available,
)


class TestCompressionMethod:
    """Tests for CompressionMethod enum."""

    def test_deflate_value(self) -> None:
        assert CompressionMethod.DEFLATE.value == "DEFLATE"

    def test_lzw_value(self) -> None:
        assert CompressionMethod.LZW.value == "LZW"

    def test_zstd_value(self) -> None:
        assert CompressionMethod.ZSTD.value == "ZSTD"

    def test_none_value(self) -> None:
        assert CompressionMethod.NONE.value == "NONE"

    def test_from_string(self) -> None:
        assert CompressionMethod["DEFLATE"] == CompressionMethod.DEFLATE


class TestCompressionStats:
    """Tests for CompressionStats dataclass."""

    def test_to_dict_success(self) -> None:
        """Should convert successful stats to dict."""
        stats = CompressionStats(
            input_path="/in/tile.tif",
            output_path="/out/tile.tif",
            input_size=1000000,
            output_size=500000,
            compression_ratio=2.0,
            duration_seconds=1.5,
            success=True,
        )

        result = stats.to_dict()

        assert result["input_path"] == "/in/tile.tif"
        assert result["output_path"] == "/out/tile.tif"
        assert result["input_size"] == 1000000
        assert result["output_size"] == 500000
        assert result["compression_ratio"] == 2.0
        assert result["success"] is True
        assert result["error"] is None

    def test_to_dict_failure(self) -> None:
        """Should convert failed stats to dict."""
        stats = CompressionStats(
            input_path="/in/tile.tif",
            output_path="/out/tile.tif",
            input_size=1000,
            output_size=0,
            compression_ratio=0,
            duration_seconds=0.1,
            success=False,
            error="File corrupted",
        )

        result = stats.to_dict()

        assert result["success"] is False
        assert result["error"] == "File corrupted"

    def test_to_dict_json_serializable(self) -> None:
        """Should produce JSON-serializable output."""
        stats = CompressionStats(
            input_path="a.tif",
            output_path="b.tif",
            input_size=100,
            output_size=50,
            compression_ratio=2.0,
            duration_seconds=1.0,
            success=True,
        )
        result = json.dumps(stats.to_dict())
        assert isinstance(result, str)


class TestCompressionProgress:
    """Tests for CompressionProgress dataclass."""

    def test_overall_ratio_zero_output(self) -> None:
        """Should return 0 when no output bytes."""
        progress = CompressionProgress(total_output_bytes=0)
        assert progress.overall_ratio == 0.0

    def test_overall_ratio(self) -> None:
        """Should calculate correct ratio."""
        progress = CompressionProgress(
            total_input_bytes=1000,
            total_output_bytes=500,
        )
        assert progress.overall_ratio == 2.0

    def test_space_saved_bytes(self) -> None:
        """Should calculate bytes saved."""
        progress = CompressionProgress(
            total_input_bytes=1000,
            total_output_bytes=400,
        )
        assert progress.space_saved_bytes == 600

    def test_space_saved_negative(self) -> None:
        """Should handle negative savings (file grew)."""
        progress = CompressionProgress(
            total_input_bytes=1000,
            total_output_bytes=1200,
        )
        assert progress.space_saved_bytes == -200

    def test_space_saved_percent_zero_input(self) -> None:
        """Should return 0 when no input bytes."""
        progress = CompressionProgress(total_input_bytes=0)
        assert progress.space_saved_percent == 0.0

    def test_space_saved_percent(self) -> None:
        """Should calculate percentage saved."""
        progress = CompressionProgress(
            total_input_bytes=1000,
            total_output_bytes=400,
        )
        assert progress.space_saved_percent == 60.0

    def test_to_dict(self) -> None:
        """Should convert to serializable dictionary."""
        progress = CompressionProgress(
            total_files=10,
            completed_files=8,
            failed_files=2,
            total_input_bytes=10000,
            total_output_bytes=5000,
        )

        result = progress.to_dict()

        assert result["total_files"] == 10
        assert result["completed_files"] == 8
        assert result["failed_files"] == 2
        assert result["overall_ratio"] == 2.0
        assert result["space_saved_bytes"] == 5000
        assert result["space_saved_percent"] == 50.0
        assert "start_time" in result
        assert "duration_seconds" in result

    def test_to_dict_json_serializable(self) -> None:
        """Should produce JSON-serializable output."""
        progress = CompressionProgress(total_files=1)
        result = json.dumps(progress.to_dict())
        assert isinstance(result, str)


class TestCheckGdalAvailable:
    """Tests for GDAL availability check."""

    def test_rasterio_available(self) -> None:
        """Should return True when rasterio is available with COG."""
        mock_rasterio = MagicMock()
        mock_rasterio.drivers.raster_driver_extensions.return_value = {"tif": "GTiff", "COG": "COG"}

        with patch("geospatial.cog_compressor.rasterio", mock_rasterio):
            assert _check_gdal_available() is True

    def test_neither_available(self) -> None:
        """Should return False when neither rasterio nor GDAL available."""
        with (
            patch("geospatial.cog_compressor.rasterio", None),
            patch("geospatial.cog_compressor.subprocess.run", side_effect=FileNotFoundError),
        ):
            assert _check_gdal_available() is False


class TestCOGCompressorInit:
    """Tests for COGCompressor initialization."""

    def test_raises_without_gdal_or_rasterio(self) -> None:
        """Should raise RuntimeError when no compression tool available."""
        with (
            patch("geospatial.cog_compressor.rasterio", None),
            patch("geospatial.cog_compressor._check_gdal_available", return_value=False),
        ):
            from geospatial.cog_compressor import COGCompressor

            with pytest.raises(RuntimeError, match="Neither rasterio nor GDAL"):
                COGCompressor("/in", "/out")


class TestCOGCompressorProgress:
    """Tests for compression progress persistence."""

    def test_load_progress_no_file(self, tmp_path: Path) -> None:
        """Should return empty dict when no progress file."""
        with patch("geospatial.cog_compressor.rasterio", MagicMock()):
            from geospatial.cog_compressor import COGCompressor

            compressor = COGCompressor(tmp_path / "in", tmp_path / "out")
            progress = compressor._load_progress()

            assert progress == {"completed": {}}

    def test_load_progress_with_file(self, tmp_path: Path) -> None:
        """Should load existing progress file."""
        out_dir = tmp_path / "out"
        out_dir.mkdir()
        progress_data = {"completed": {"file.tif": {"output_size": 500}}}
        (out_dir / ".compression_progress.json").write_text(json.dumps(progress_data))

        with patch("geospatial.cog_compressor.rasterio", MagicMock()):
            from geospatial.cog_compressor import COGCompressor

            compressor = COGCompressor(tmp_path / "in", out_dir)
            loaded = compressor._load_progress()

            assert "file.tif" in loaded["completed"]

    def test_save_progress(self, tmp_path: Path) -> None:
        """Should save progress to file."""
        out_dir = tmp_path / "out"

        with patch("geospatial.cog_compressor.rasterio", MagicMock()):
            from geospatial.cog_compressor import COGCompressor

            compressor = COGCompressor(tmp_path / "in", out_dir)
            compressor._ensure_output_dir()
            compressor._save_progress({"completed": {"tile.tif": {"output_size": 100}}})

            assert compressor.progress_file.exists()


class TestCOGCompressorFiles:
    """Tests for input file discovery."""

    def test_get_input_files_empty(self, tmp_path: Path) -> None:
        """Should return empty list for empty directory."""
        with patch("geospatial.cog_compressor.rasterio", MagicMock()):
            from geospatial.cog_compressor import COGCompressor

            compressor = COGCompressor(tmp_path, tmp_path / "out")
            files = compressor.get_input_files()

            assert files == []

    def test_get_input_files_finds_tifs(self, tmp_path: Path) -> None:
        """Should find .tif files recursively."""
        (tmp_path / "sub").mkdir()
        (tmp_path / "tile1.tif").write_bytes(b"data")
        (tmp_path / "sub" / "tile2.tif").write_bytes(b"data")
        (tmp_path / "readme.md").write_text("not a tif")

        with patch("geospatial.cog_compressor.rasterio", MagicMock()):
            from geospatial.cog_compressor import COGCompressor

            compressor = COGCompressor(tmp_path, tmp_path / "out")
            files = compressor.get_input_files()

            assert len(files) == 2
            assert all(f.suffix == ".tif" for f in files)

    def test_get_input_files_nonexistent_dir(self, tmp_path: Path) -> None:
        """Should return empty list for nonexistent directory."""
        with patch("geospatial.cog_compressor.rasterio", MagicMock()):
            from geospatial.cog_compressor import COGCompressor

            compressor = COGCompressor(tmp_path / "nonexistent", tmp_path / "out")
            files = compressor.get_input_files()

            assert files == []

    def test_compress_no_files(self, tmp_path: Path) -> None:
        """Should return empty progress when no files to compress."""
        with patch("geospatial.cog_compressor.rasterio", MagicMock()):
            from geospatial.cog_compressor import COGCompressor

            compressor = COGCompressor(tmp_path, tmp_path / "out")
            progress = compressor.compress(show_progress=False)

            assert progress.total_files == 0
            assert progress.completed_files == 0


class TestCompressDemDataset:
    """Tests for convenience function."""

    def test_raises_for_invalid_compression(self) -> None:
        """Should raise KeyError for invalid compression method."""
        from geospatial.cog_compressor import compress_dem_dataset

        with pytest.raises(KeyError):
            compress_dem_dataset(compression="INVALID")
