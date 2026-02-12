"""Tests for DEMDownloader.

SCRUM-673: Validate download functionality with mocked S3.
"""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch, PropertyMock

import pytest

from geospatial.dem_downloader import (
    DownloadProgress,
    S3DataSource,
)


class TestDownloadProgress:
    """Tests for DownloadProgress dataclass."""

    def test_percent_complete_zero_files(self) -> None:
        """Should return 0 when no files."""
        progress = DownloadProgress(total_files=0)
        assert progress.percent_complete == 0.0

    def test_percent_complete_partial(self) -> None:
        """Should calculate correct percentage."""
        progress = DownloadProgress(
            total_files=100,
            completed_files=30,
            skipped_files=20,
        )
        assert progress.percent_complete == 50.0

    def test_percent_complete_all_done(self) -> None:
        """Should return 100 when all files done."""
        progress = DownloadProgress(
            total_files=10,
            completed_files=10,
        )
        assert progress.percent_complete == 100.0

    def test_to_dict(self) -> None:
        """Should convert to serializable dictionary."""
        progress = DownloadProgress(
            total_files=5,
            completed_files=3,
            failed_files=1,
            skipped_files=1,
            total_bytes=5000,
            downloaded_bytes=4000,
        )

        result = progress.to_dict()

        assert result["total_files"] == 5
        assert result["completed_files"] == 3
        assert result["failed_files"] == 1
        assert result["skipped_files"] == 1
        assert result["total_bytes"] == 5000
        assert result["downloaded_bytes"] == 4000
        assert result["percent_complete"] == 80.0
        assert "start_time" in result
        assert isinstance(result["errors"], list)

    def test_to_dict_json_serializable(self) -> None:
        """Should produce JSON-serializable output."""
        progress = DownloadProgress(total_files=1, completed_files=1)
        result = json.dumps(progress.to_dict())
        assert isinstance(result, str)


class TestS3DataSource:
    """Tests for S3DataSource configuration."""

    def test_puerto_rico_dem_factory(self) -> None:
        """Should create correct Puerto Rico DEM source."""
        source = S3DataSource.puerto_rico_dem()

        assert source.bucket == "noaa-nos-coastal-lidar-pds"
        assert "USGS_PostMaria_PuertoRico_DEM_2018_9101" in source.prefix
        assert source.region == "us-east-1"
        assert source.file_pattern == "*.tif"
        assert source.include_metadata is True

    def test_custom_source(self) -> None:
        """Should accept custom configuration."""
        source = S3DataSource(
            bucket="my-bucket",
            prefix="data/",
            region="us-west-2",
            file_pattern="*.img",
            include_metadata=False,
        )

        assert source.bucket == "my-bucket"
        assert source.prefix == "data/"
        assert source.region == "us-west-2"
        assert source.file_pattern == "*.img"
        assert source.include_metadata is False


class TestDEMDownloaderInit:
    """Tests for DEMDownloader initialization."""

    def test_raises_without_boto3(self) -> None:
        """Should raise ImportError when boto3 not available."""
        with patch("geospatial.dem_downloader.boto3", None):
            from geospatial.dem_downloader import DEMDownloader

            with pytest.raises(ImportError, match="boto3"):
                DEMDownloader("/tmp/test")


class TestDEMDownloaderProgress:
    """Tests for download progress persistence."""

    def test_load_progress_no_file(self, tmp_path: Path) -> None:
        """Should return empty dict when no progress file exists."""
        with patch("geospatial.dem_downloader.boto3") as mock_boto3:
            mock_boto3.client.return_value = MagicMock()
            from geospatial.dem_downloader import DEMDownloader

            downloader = DEMDownloader(tmp_path)
            progress = downloader._load_progress()

            assert progress == {"completed": {}, "failed": []}

    def test_load_progress_with_file(self, tmp_path: Path) -> None:
        """Should load existing progress file."""
        progress_data = {
            "completed": {"file1.tif": {"etag": "abc", "size": 100}},
            "failed": [],
        }
        progress_file = tmp_path / ".download_progress.json"
        progress_file.write_text(json.dumps(progress_data))

        with patch("geospatial.dem_downloader.boto3") as mock_boto3:
            mock_boto3.client.return_value = MagicMock()
            from geospatial.dem_downloader import DEMDownloader

            downloader = DEMDownloader(tmp_path)
            loaded = downloader._load_progress()

            assert "file1.tif" in loaded["completed"]

    def test_save_progress(self, tmp_path: Path) -> None:
        """Should save progress to file."""
        with patch("geospatial.dem_downloader.boto3") as mock_boto3:
            mock_boto3.client.return_value = MagicMock()
            from geospatial.dem_downloader import DEMDownloader

            downloader = DEMDownloader(tmp_path)
            downloader._ensure_output_dir()
            downloader._save_progress({"completed": {"test.tif": {"size": 100}}})

            assert downloader.progress_file.exists()
            with open(downloader.progress_file) as f:
                saved = json.load(f)
            assert "test.tif" in saved["completed"]

    def test_load_progress_corrupt_file(self, tmp_path: Path) -> None:
        """Should handle corrupt progress file gracefully."""
        progress_file = tmp_path / ".download_progress.json"
        progress_file.write_text("not valid json{{{")

        with patch("geospatial.dem_downloader.boto3") as mock_boto3:
            mock_boto3.client.return_value = MagicMock()
            from geospatial.dem_downloader import DEMDownloader

            downloader = DEMDownloader(tmp_path)
            progress = downloader._load_progress()

            assert progress == {"completed": {}, "failed": []}


class TestDEMDownloaderFiles:
    """Tests for file listing and download tracking."""

    def test_get_downloaded_files_empty(self, tmp_path: Path) -> None:
        """Should return empty list for empty directory."""
        with patch("geospatial.dem_downloader.boto3") as mock_boto3:
            mock_boto3.client.return_value = MagicMock()
            from geospatial.dem_downloader import DEMDownloader

            downloader = DEMDownloader(tmp_path)
            files = downloader.get_downloaded_files()

            assert files == []

    def test_get_downloaded_files_finds_tifs(self, tmp_path: Path) -> None:
        """Should find .tif files recursively."""
        (tmp_path / "sub").mkdir()
        (tmp_path / "tile1.tif").write_bytes(b"data")
        (tmp_path / "sub" / "tile2.tif").write_bytes(b"data")
        (tmp_path / "other.xml").write_text("not a tif")

        with patch("geospatial.dem_downloader.boto3") as mock_boto3:
            mock_boto3.client.return_value = MagicMock()
            from geospatial.dem_downloader import DEMDownloader

            downloader = DEMDownloader(tmp_path)
            files = downloader.get_downloaded_files()

            assert len(files) == 2
            assert all(f.suffix == ".tif" for f in files)

    def test_get_downloaded_files_nonexistent_dir(self, tmp_path: Path) -> None:
        """Should return empty list for nonexistent directory."""
        with patch("geospatial.dem_downloader.boto3") as mock_boto3:
            mock_boto3.client.return_value = MagicMock()
            from geospatial.dem_downloader import DEMDownloader

            downloader = DEMDownloader(tmp_path / "nonexistent")
            files = downloader.get_downloaded_files()

            assert files == []


class TestDEMDownloaderDownloadFile:
    """Tests for single file download."""

    def test_skip_existing_correct_size(self, tmp_path: Path) -> None:
        """Should skip files that already exist with correct size."""
        existing = tmp_path / "tile.tif"
        existing.write_bytes(b"x" * 500)

        with patch("geospatial.dem_downloader.boto3") as mock_boto3:
            mock_boto3.client.return_value = MagicMock()
            from geospatial.dem_downloader import DEMDownloader

            downloader = DEMDownloader(tmp_path)
            success, msg = downloader._download_file(
                "bucket", "key", existing, 500, "etag"
            )

            assert success is True
            assert msg == "skipped"
