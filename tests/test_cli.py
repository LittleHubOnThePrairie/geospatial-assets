"""Tests for geospatial CLI.

SCRUM-673: Validate CLI argument parsing and command dispatch.
"""

import argparse
from unittest.mock import patch, MagicMock

import pytest

from geospatial.cli import main, setup_logging


class TestSetupLogging:
    """Tests for logging configuration."""

    def test_default_level(self) -> None:
        """Should set INFO level by default."""
        with patch("geospatial.cli.logging") as mock_logging:
            setup_logging(verbose=False)
            mock_logging.basicConfig.assert_called_once()
            call_kwargs = mock_logging.basicConfig.call_args
            assert call_kwargs[1]["level"] == mock_logging.INFO

    def test_verbose_level(self) -> None:
        """Should set DEBUG level when verbose."""
        with patch("geospatial.cli.logging") as mock_logging:
            setup_logging(verbose=True)
            mock_logging.basicConfig.assert_called_once()
            call_kwargs = mock_logging.basicConfig.call_args
            assert call_kwargs[1]["level"] == mock_logging.DEBUG


class TestMainParser:
    """Tests for CLI argument parsing."""

    def test_no_command_returns_1(self) -> None:
        """Should return 1 when no command given."""
        with patch("sys.argv", ["cli"]):
            result = main()
            assert result == 1

    def test_download_defaults(self) -> None:
        """Should parse download with defaults."""
        with (
            patch("sys.argv", ["cli", "download"]),
            patch("geospatial.cli.cmd_download", return_value=0) as mock_cmd,
        ):
            result = main()
            assert result == 0
            args = mock_cmd.call_args[0][0]
            assert "raw" in args.output
            assert args.workers == 4
            assert args.quiet is False

    def test_download_custom_args(self) -> None:
        """Should parse download with custom arguments."""
        with (
            patch("sys.argv", ["cli", "download", "-o", "/tmp/data", "-w", "8", "-q"]),
            patch("geospatial.cli.cmd_download", return_value=0) as mock_cmd,
        ):
            result = main()
            args = mock_cmd.call_args[0][0]
            assert args.output == "/tmp/data"
            assert args.workers == 8
            assert args.quiet is True

    def test_compress_defaults(self) -> None:
        """Should parse compress with defaults."""
        with (
            patch("sys.argv", ["cli", "compress"]),
            patch("geospatial.cli.cmd_compress", return_value=0) as mock_cmd,
        ):
            result = main()
            assert result == 0
            args = mock_cmd.call_args[0][0]
            assert "raw" in args.input
            assert "compressed" in args.output
            assert args.compression == "deflate"
            assert args.workers == 2

    def test_compress_zstd(self) -> None:
        """Should parse zstd compression option."""
        with (
            patch("sys.argv", ["cli", "compress", "-c", "zstd"]),
            patch("geospatial.cli.cmd_compress", return_value=0) as mock_cmd,
        ):
            main()
            args = mock_cmd.call_args[0][0]
            assert args.compression == "zstd"

    def test_manifest_defaults(self) -> None:
        """Should parse manifest with defaults."""
        with (
            patch("sys.argv", ["cli", "manifest"]),
            patch("geospatial.cli.cmd_manifest", return_value=0) as mock_cmd,
        ):
            result = main()
            assert result == 0
            args = mock_cmd.call_args[0][0]
            assert "compressed" in args.input
            assert "USGS Puerto Rico" in args.name

    def test_manifest_skip_options(self) -> None:
        """Should parse manifest skip flags."""
        with (
            patch("sys.argv", ["cli", "manifest", "--skip-checksums", "--skip-spatial"]),
            patch("geospatial.cli.cmd_manifest", return_value=0) as mock_cmd,
        ):
            main()
            args = mock_cmd.call_args[0][0]
            assert args.skip_checksums is True
            assert args.skip_spatial is True

    def test_validate_defaults(self) -> None:
        """Should parse validate with defaults."""
        with (
            patch("sys.argv", ["cli", "validate"]),
            patch("geospatial.cli.cmd_validate", return_value=0) as mock_cmd,
        ):
            result = main()
            assert result == 0
            args = mock_cmd.call_args[0][0]
            assert "compressed" in args.input
            assert "manifest.json" in args.manifest

    def test_pipeline_defaults(self) -> None:
        """Should parse pipeline with defaults."""
        with (
            patch("sys.argv", ["cli", "pipeline"]),
            patch("geospatial.cli.cmd_pipeline", return_value=0) as mock_cmd,
        ):
            result = main()
            assert result == 0
            args = mock_cmd.call_args[0][0]
            assert args.compression == "deflate"
            assert args.workers == 4

    def test_pipeline_skip_flags(self) -> None:
        """Should parse pipeline skip flags."""
        with (
            patch("sys.argv", ["cli", "pipeline", "--skip-download", "--skip-compress"]),
            patch("geospatial.cli.cmd_pipeline", return_value=0) as mock_cmd,
        ):
            main()
            args = mock_cmd.call_args[0][0]
            assert args.skip_download is True
            assert args.skip_compress is True


class TestCmdDownload:
    """Tests for download command."""

    def test_returns_0_on_success(self) -> None:
        """Should return 0 when no failures."""
        from geospatial.cli import cmd_download
        from geospatial.dem_downloader import DownloadProgress

        mock_progress = DownloadProgress(
            total_files=5,
            completed_files=5,
            failed_files=0,
        )

        mock_downloader = MagicMock()
        mock_downloader.download.return_value = mock_progress

        args = argparse.Namespace(
            output="/tmp/test",
            workers=4,
            quiet=True,
            json=False,
        )

        with patch("geospatial.cli.DEMDownloader", return_value=mock_downloader):
            result = cmd_download(args)
            assert result == 0

    def test_returns_1_on_failures(self) -> None:
        """Should return 1 when downloads fail."""
        from geospatial.cli import cmd_download
        from geospatial.dem_downloader import DownloadProgress

        mock_progress = DownloadProgress(
            total_files=5,
            completed_files=3,
            failed_files=2,
        )

        mock_downloader = MagicMock()
        mock_downloader.download.return_value = mock_progress

        args = argparse.Namespace(
            output="/tmp/test",
            workers=4,
            quiet=True,
            json=False,
        )

        with patch("geospatial.cli.DEMDownloader", return_value=mock_downloader):
            result = cmd_download(args)
            assert result == 1


class TestCmdCompress:
    """Tests for compress command."""

    def test_returns_0_on_success(self) -> None:
        """Should return 0 when no failures."""
        from geospatial.cli import cmd_compress
        from geospatial.cog_compressor import CompressionProgress

        mock_progress = CompressionProgress(
            total_files=3,
            completed_files=3,
            failed_files=0,
        )

        mock_compressor = MagicMock()
        mock_compressor.compress.return_value = mock_progress

        args = argparse.Namespace(
            input="/tmp/in",
            output="/tmp/out",
            compression="deflate",
            workers=2,
            quiet=True,
            json=False,
        )

        with patch("geospatial.cli.COGCompressor", return_value=mock_compressor):
            result = cmd_compress(args)
            assert result == 0

    def test_returns_1_on_failures(self) -> None:
        """Should return 1 when compression fails."""
        from geospatial.cli import cmd_compress
        from geospatial.cog_compressor import CompressionProgress

        mock_progress = CompressionProgress(
            total_files=3,
            completed_files=2,
            failed_files=1,
        )

        mock_compressor = MagicMock()
        mock_compressor.compress.return_value = mock_progress

        args = argparse.Namespace(
            input="/tmp/in",
            output="/tmp/out",
            compression="deflate",
            workers=2,
            quiet=True,
            json=False,
        )

        with patch("geospatial.cli.COGCompressor", return_value=mock_compressor):
            result = cmd_compress(args)
            assert result == 1
