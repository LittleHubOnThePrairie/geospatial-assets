# Geospatial Assets

Geospatial data pipelines for downloading, compressing, and organizing Digital Elevation Model
(DEM) datasets. Part of the LittleHub PRD-20 Geospatial Data Extensions.

## Datasets

### Puerto Rico LiDAR DEM 2018

Post-Hurricane Maria USGS LiDAR DEM for Puerto Rico. 4,399 Cloud-Optimized GeoTIFF tiles at
0.5m resolution (EPSG:6566).

- **Source:** [NOAA Coastal LiDAR](https://noaa-nos-coastal-lidar-pds.s3.us-east-1.amazonaws.com/dem/USGS_PostMaria_PuertoRico_DEM_2018_9101/)
- **Size:** ~112.5 GB (COG compressed with DEFLATE + overviews)
- **Documentation:** [datasets/puerto-rico-2018/README.md](datasets/puerto-rico-2018/README.md)
- **Manifest:** [datasets/puerto-rico-2018/metadata/manifest.json](datasets/puerto-rico-2018/metadata/manifest.json)
- **Tile Index:** [datasets/puerto-rico-2018/metadata/tile_index.geojson](datasets/puerto-rico-2018/metadata/tile_index.geojson)

## Pipeline Tools

Python CLI for the full data pipeline: download, compress, generate manifests, and validate.

```bash
# Install dependencies
pip install -r requirements.txt

# Download from NOAA S3
python -m geospatial.cli download -o ./data/raw -w 8

# Compress to Cloud-Optimized GeoTIFF
python -m geospatial.cli compress -i ./data/raw -o ./data/compressed

# Generate manifest and spatial index
python -m geospatial.cli manifest -i ./data/compressed

# Validate compressed tiles against manifest
python -m geospatial.cli validate -i ./data/compressed

# Full pipeline (download + compress + manifest + validate)
python -m geospatial.cli pipeline
```

### Modules

| Module | Description |
|--------|-------------|
| [geospatial/dem_downloader.py](geospatial/dem_downloader.py) | S3 download with resume capability and parallel transfers |
| [geospatial/cog_compressor.py](geospatial/cog_compressor.py) | COG compression via rasterio/GDAL with progress tracking |
| [geospatial/manifest_generator.py](geospatial/manifest_generator.py) | Manifest and GeoJSON spatial index generation |
| [geospatial/cli.py](geospatial/cli.py) | CLI for download, compress, manifest, validate, pipeline |

## Running Tests

```bash
pip install -r requirements-dev.txt
pytest tests/ -v
```

## Related

- [SCRUM-672](https://littlehubonprairie.atlassian.net/browse/SCRUM-672): PRD-20 Geospatial Data Extensions Epic
- [SCRUM-673](https://littlehubonprairie.atlassian.net/browse/SCRUM-673): Download and compress USGS Puerto Rico LiDAR DEM
- [SCRUM-674](https://littlehubonprairie.atlassian.net/browse/SCRUM-674): Dataset documentation

## License

Pipeline tools: MIT. Dataset documentation references public domain USGS/NOAA data.
