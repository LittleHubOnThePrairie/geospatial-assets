"""CLI for Geospatial Data Extensions.

Provides command-line interface for downloading, compressing, and
organizing geospatial datasets.

SCRUM-673: Puerto Rico LiDAR DEM data pipeline
"""

import argparse
import json
import logging
import sys
from pathlib import Path

from geospatial.dem_downloader import DEMDownloader, S3DataSource
from geospatial.cog_compressor import COGCompressor, CompressionMethod
from geospatial.manifest_generator import ManifestGenerator


def setup_logging(verbose: bool = False) -> None:
    """Configure logging."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )


def cmd_download(args: argparse.Namespace) -> int:
    """Download DEM dataset from S3."""
    source = S3DataSource.puerto_rico_dem()
    downloader = DEMDownloader(
        output_dir=args.output,
        max_workers=args.workers,
    )

    print(f"Downloading to: {args.output}")
    print(f"Source: s3://{source.bucket}/{source.prefix}")
    print()

    progress = downloader.download(source, show_progress=not args.quiet)

    print()
    print(f"Downloaded: {progress.completed_files} files")
    print(f"Skipped: {progress.skipped_files} files")
    print(f"Failed: {progress.failed_files} files")
    print(f"Total: {progress.downloaded_bytes / 1e9:.2f} GB")

    if args.json:
        print(json.dumps(progress.to_dict(), indent=2))

    return 0 if progress.failed_files == 0 else 1


def cmd_compress(args: argparse.Namespace) -> int:
    """Compress GeoTIFF files to COG format."""
    method = CompressionMethod[args.compression.upper()]
    compressor = COGCompressor(
        input_dir=args.input,
        output_dir=args.output,
        compression=method,
        max_workers=args.workers,
    )

    print(f"Compressing: {args.input}")
    print(f"Output: {args.output}")
    print(f"Method: {method.value}")
    print()

    progress = compressor.compress(show_progress=not args.quiet)

    print()
    print(f"Compressed: {progress.completed_files} files")
    print(f"Failed: {progress.failed_files} files")
    print(f"Compression ratio: {progress.overall_ratio:.1f}x")
    print(f"Space saved: {progress.space_saved_bytes / 1e9:.2f} GB ({progress.space_saved_percent:.1f}%)")

    if args.json:
        print(json.dumps(progress.to_dict(), indent=2))

    return 0 if progress.failed_files == 0 else 1


def cmd_manifest(args: argparse.Namespace) -> int:
    """Generate manifest and spatial index."""
    generator = ManifestGenerator(
        data_dir=args.input,
        output_dir=args.output or Path(args.input) / "metadata",
    )

    print(f"Scanning: {args.input}")
    print()

    manifest = generator.generate(
        name=args.name,
        description=args.description,
        source_url=args.source_url,
        show_progress=not args.quiet,
        include_checksums=not args.skip_checksums,
        include_spatial=not args.skip_spatial,
    )

    manifest_path = generator.save_manifest(manifest)
    index_path = generator.save_tile_index(manifest)

    print()
    print(f"Manifest: {manifest_path}")
    print(f"Tile index: {index_path}")
    print(f"Total files: {manifest.total_files}")
    print(f"Total size: {manifest.total_size_bytes / 1e9:.2f} GB")

    if manifest.bounds:
        print(f"Bounds: {manifest.bounds}")
    if manifest.crs:
        print(f"CRS: {manifest.crs}")

    if args.json:
        print(json.dumps(manifest.to_dict(), indent=2))

    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    """Validate files against manifest."""
    generator = ManifestGenerator(data_dir=args.input)

    manifest_path = Path(args.manifest)
    if not manifest_path.exists():
        print(f"Manifest not found: {manifest_path}")
        return 1

    with open(manifest_path) as f:
        manifest_data = json.load(f)

    # Reconstruct manifest from JSON
    from geospatial.manifest_generator import DatasetManifest, TileMetadata

    tiles = [TileMetadata(**t) for t in manifest_data.get("tiles", [])]
    manifest = DatasetManifest(
        name=manifest_data["name"],
        description=manifest_data["description"],
        created_at=manifest_data["created_at"],
        source_url=manifest_data.get("source_url"),
        total_files=manifest_data["total_files"],
        total_size_bytes=manifest_data["total_size_bytes"],
        crs=manifest_data.get("crs"),
        bounds=tuple(manifest_data["bounds"]) if manifest_data.get("bounds") else None,
        tiles=tiles,
    )

    print(f"Validating {manifest.total_files} files against manifest...")
    print()

    valid, errors = generator.validate(manifest)

    if valid:
        print("Validation PASSED: All files match manifest")
        return 0
    else:
        print(f"Validation FAILED: {len(errors)} errors")
        for error in errors[:10]:
            print(f"  - {error}")
        if len(errors) > 10:
            print(f"  ... and {len(errors) - 10} more errors")
        return 1


def cmd_pipeline(args: argparse.Namespace) -> int:
    """Run complete pipeline: download, compress, manifest."""
    base_dir = Path(args.output)
    raw_dir = base_dir / "raw"
    compressed_dir = base_dir / "compressed"

    print("=" * 60)
    print("GEOSPATIAL DATA PIPELINE")
    print("=" * 60)
    print()

    # Step 1: Download
    if not args.skip_download:
        print("STEP 1: Download")
        print("-" * 40)
        args.output = str(raw_dir)
        args.quiet = False
        args.json = False
        result = cmd_download(args)
        if result != 0 and not args.continue_on_error:
            return result
        print()

    # Step 2: Compress
    if not args.skip_compress:
        print("STEP 2: Compress")
        print("-" * 40)
        args.input = str(raw_dir)
        args.output = str(compressed_dir)
        result = cmd_compress(args)
        if result != 0 and not args.continue_on_error:
            return result
        print()

    # Step 3: Generate manifest
    print("STEP 3: Generate Manifest")
    print("-" * 40)
    args.input = str(compressed_dir)
    args.output = None
    args.name = "USGS Puerto Rico LiDAR DEM 2018"
    args.description = "Post-Hurricane Maria Digital Elevation Model (COG compressed)"
    args.source_url = "https://noaa-nos-coastal-lidar-pds.s3.amazonaws.com/dem/USGS_PostMaria_PuertoRico_DEM_2018_9101/"
    args.skip_checksums = False
    args.skip_spatial = False
    result = cmd_manifest(args)
    print()

    print("=" * 60)
    print("PIPELINE COMPLETE")
    print("=" * 60)

    return result


def main() -> int:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Geospatial Data Extensions CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Verbose output")

    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # Download command
    dl_parser = subparsers.add_parser("download", help="Download DEM dataset")
    dl_parser.add_argument(
        "-o", "--output",
        default="./data/geospatial/dem/puerto-rico-2018/raw",
        help="Output directory",
    )
    dl_parser.add_argument(
        "-w", "--workers",
        type=int,
        default=4,
        help="Parallel download workers",
    )
    dl_parser.add_argument("-q", "--quiet", action="store_true", help="Quiet mode")
    dl_parser.add_argument("--json", action="store_true", help="Output JSON")
    dl_parser.set_defaults(func=cmd_download)

    # Compress command
    cmp_parser = subparsers.add_parser("compress", help="Compress to COG format")
    cmp_parser.add_argument(
        "-i", "--input",
        default="./data/geospatial/dem/puerto-rico-2018/raw",
        help="Input directory",
    )
    cmp_parser.add_argument(
        "-o", "--output",
        default="./data/geospatial/dem/puerto-rico-2018/compressed",
        help="Output directory",
    )
    cmp_parser.add_argument(
        "-c", "--compression",
        choices=["deflate", "lzw", "zstd"],
        default="deflate",
        help="Compression method",
    )
    cmp_parser.add_argument(
        "-w", "--workers",
        type=int,
        default=2,
        help="Parallel compression workers",
    )
    cmp_parser.add_argument("-q", "--quiet", action="store_true", help="Quiet mode")
    cmp_parser.add_argument("--json", action="store_true", help="Output JSON")
    cmp_parser.set_defaults(func=cmd_compress)

    # Manifest command
    man_parser = subparsers.add_parser("manifest", help="Generate manifest")
    man_parser.add_argument(
        "-i", "--input",
        default="./data/geospatial/dem/puerto-rico-2018/compressed",
        help="Input directory",
    )
    man_parser.add_argument("-o", "--output", help="Output directory for manifest")
    man_parser.add_argument(
        "-n", "--name",
        default="USGS Puerto Rico LiDAR DEM 2018",
        help="Dataset name",
    )
    man_parser.add_argument(
        "-d", "--description",
        default="Post-Hurricane Maria Digital Elevation Model",
        help="Dataset description",
    )
    man_parser.add_argument("--source-url", help="Original data source URL")
    man_parser.add_argument(
        "--skip-checksums",
        action="store_true",
        help="Skip checksum computation",
    )
    man_parser.add_argument(
        "--skip-spatial",
        action="store_true",
        help="Skip spatial metadata extraction",
    )
    man_parser.add_argument("-q", "--quiet", action="store_true", help="Quiet mode")
    man_parser.add_argument("--json", action="store_true", help="Output JSON")
    man_parser.set_defaults(func=cmd_manifest)

    # Validate command
    val_parser = subparsers.add_parser("validate", help="Validate against manifest")
    val_parser.add_argument(
        "-i", "--input",
        default="./data/geospatial/dem/puerto-rico-2018/compressed",
        help="Data directory",
    )
    val_parser.add_argument(
        "-m", "--manifest",
        default="./data/geospatial/dem/puerto-rico-2018/compressed/metadata/manifest.json",
        help="Manifest file",
    )
    val_parser.set_defaults(func=cmd_validate)

    # Pipeline command
    pipe_parser = subparsers.add_parser("pipeline", help="Run complete pipeline")
    pipe_parser.add_argument(
        "-o", "--output",
        default="./data/geospatial/dem/puerto-rico-2018",
        help="Base output directory",
    )
    pipe_parser.add_argument(
        "-c", "--compression",
        choices=["deflate", "lzw", "zstd"],
        default="deflate",
        help="Compression method",
    )
    pipe_parser.add_argument(
        "-w", "--workers",
        type=int,
        default=4,
        help="Parallel workers",
    )
    pipe_parser.add_argument(
        "--skip-download",
        action="store_true",
        help="Skip download step",
    )
    pipe_parser.add_argument(
        "--skip-compress",
        action="store_true",
        help="Skip compression step",
    )
    pipe_parser.add_argument(
        "--continue-on-error",
        action="store_true",
        help="Continue pipeline on errors",
    )
    pipe_parser.set_defaults(func=cmd_pipeline)

    args = parser.parse_args()
    setup_logging(args.verbose)

    if not args.command:
        parser.print_help()
        return 1

    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
