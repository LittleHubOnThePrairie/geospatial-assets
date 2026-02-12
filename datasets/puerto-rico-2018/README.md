# 2018 USGS LiDAR DEM: Post-Hurricane Maria - Puerto Rico

## Overview

This dataset contains Digital Elevation Model (DEM) data for Puerto Rico and its surrounding
islands, produced as part of the USGS PR USVI 2018 LiDAR project. The data was collected
following Hurricane Maria (September 2017) to provide high-accuracy elevation data for disaster
recovery, floodplain mapping, infrastructure assessment, and conservation planning.

Class 2 (ground) LiDAR points combined with hydro breaklines were used to create 0.5-meter
hydro-flattened raster DEMs. The tiles in this folder have been converted to Cloud-Optimized
GeoTIFF (COG) format with DEFLATE compression for efficient cloud storage and streaming.

## Dataset Summary

| Attribute | Value |
|-----------|-------|
| **Title** | 2018 USGS LiDAR DEM: Post Hurricane Maria - Puerto Rico |
| **Publication Date** | 2020-03-11 |
| **Collection Period** | 2018-04-17 to 2019-04-18 |
| **Geographic Extent** | Puerto Rico (~3,585 square miles) |
| **Cell Size** | 0.5 meters |
| **Bit Depth** | 32-bit floating point |
| **Tile Schema** | 1,500 m x 1,500 m |
| **Original Tile Count** | 4,374 tiles (LAS), 4,399 DEM tiles |
| **Horizontal CRS** | NAD83 (2011) / Puerto Rico & USVI (EPSG:6566) |
| **Vertical Datum** | PRVD02 (GEOID12B, EPSG:6641) |
| **Units** | Meters |
| **Classification** | Unclassified / Public Domain |
| **InPort Catalog ID** | [60105](https://www.fisheries.noaa.gov/inport/item/60105) |

## Bounding Box

| Boundary | Coordinate |
|----------|------------|
| **West** | -67.955381 |
| **East** | -65.218638 |
| **South** | 17.874351 |
| **North** | 18.517999 |

## Survey Background

### Hurricane Maria Context

Hurricane Maria made landfall in Puerto Rico on September 20, 2017, as a Category 4 hurricane,
causing catastrophic damage across the island. This LiDAR survey was commissioned by the USGS
to capture post-storm terrain conditions for disaster recovery planning, infrastructure
reconstruction, and updated flood risk assessment.

### Project Specifications

- **Standard:** USGS National Geospatial Program Base LiDAR Specification, Version 1.3
- **Nominal Pulse Spacing (NPS):** 0.35 meters
- **USGS Contract:** G16PC00020
- **Prime Contractor:** Dewberry
- **Subcontractor:** Leading Edge Geomatics (LiDAR acquisition and calibration)
- **Processing Software:** Riegl (boresight), GeoCue (LAS delivery), Microstation/TerraScan
  (classification), ArcGIS 10.5 (DEM generation)

### Collection Conditions

LiDAR was collected in late 2018 under the following conditions:

- No snow on the ground
- Rivers at or below normal levels
- Cloud cover prevented acquisition of some portions of the island, mainly in the east,
  resulting in some ground voids (LiDAR sensors cannot penetrate clouds)

### Ground Control

- **112 ground control points** established across Puerto Rico for LiDAR calibration
- **167 independent accuracy checkpoints:**
  - 96 in Bare Earth and Urban land covers (NVA points)
  - 71 in Tall Grass and Brushland/Low Trees categories (VVA points)
- Checkpoints were NOT used to calibrate or post-process the data (independent validation only)

## Accuracy

### Vertical Accuracy

| Metric | Specification | Tested |
|--------|---------------|--------|
| **NVA (95% CL)** | 19.6 cm | 13.4 cm |
| **NVA RMSEz** | - | 6.83 cm |

The 232 checkpoints used to test LiDAR vertical accuracy were also used to validate the final
DEM products. DEM elevations were extracted at checkpoint x/y coordinates and compared to
surveyed elevations.

### Horizontal Accuracy

| Metric | Specification | Tested |
|--------|---------------|--------|
| **Accuracy Class** | 41 cm RMSEx/RMSEy | Met |
| **RMSEx** | - | 15.5 cm |
| **RMSEy** | - | 12.2 cm |
| **Positional (95% CL)** | +/- 1 meter | +/- 34.1 cm |

Note: Horizontal accuracy based on 17 photo-identifiable checkpoints (small sample, not
statistically significant, but within specification).

## Processing Lineage

### 1. LiDAR Acquisition and Boresight (Leading Edge Geomatics, 2018)

Raw data processed to LAS format flight lines using final GPS/IMU solution. Boresight
adjustment performed per-lift using Riegl software. Relative accuracy verified at <= 6 cm
RMSEz within swaths and <= 8 cm RMSEz in swath overlap.

### 2. Point Classification (Dewberry, 2019)

Bare earth surface manually reviewed for correct Class 2 (Ground) classification.
Hydro-breaklines digitized for water features. Ground points inside hydro-flattening
breaklines classified to water (Class 9). Overlap data classified per USGS-approved classes.
Final QA performed in Global Mapper.

### 3. DEM Generation (Dewberry)

Class 2 (ground) LiDAR points plus hydro breaklines used to create 0.5-meter hydro-flattened
raster DEMs. Original format: ERDAS Imagine IMG, tiled to 1,500 m x 1,500 m schema.
Interpolation method: Triangulated Irregular Network (TIN).

### 4. NOAA OCM Processing (2020)

NOAA Office for Coastal Management downloaded data from USGS and:

1. Assigned EPSG codes (Horizontal: 6566, Vertical: 6641)
2. Converted to cloud-optimized GeoTIFF format
3. Published to NOAA Digital Coast

### 5. Local COG Compression (LittleHub, 2026)

Downloaded from NOAA S3 bucket and converted to Cloud-Optimized GeoTIFF with:

- **Compression:** DEFLATE with predictor=2
- **Tiling:** 512 x 512 pixels
- **Overviews:** 2x, 4x, 8x, 16x (average resampling)
- **Tool:** rasterio (GDAL 3.12.1)

## Directory Structure

```
compressed/
├── README.md                                          # This file
├── USGS_PostMaria_PuertoRico_DEM_2018_EPSG-6566.vrt  # Full-island virtual raster mosaic
├── USGS_PostMaria_PeurtoRico_DEM_9101_m9101_met.xml   # ISO 19115-2 metadata (v1)
├── USGS_PostMaria_PeurtoRico_DEM_m9101_met.xml         # ISO 19115-2 metadata (v2)
├── .compression_progress.json                          # COG compression tracking
│
├── metadata/
│   ├── manifest.json                                    # File inventory with checksums and spatial metadata
│   └── tile_index.geojson                               # GeoJSON spatial index for tile lookup
│
├── prvi_a/                    # Block A - 1,164 files
│   ├── PR_BlockA.vrt          # Block A virtual raster
│   └── USGS_OPR_PR_PRVI_A_2018_*.tif
│
├── prvi_c/                    # Block C - 149 files
│   ├── PR_Block_C.vrt         # Block C virtual raster
│   └── USGS_OPR_PR_PRVI_C_2018_*.tif
│
├── prvi_d/                    # Block D - 855 files
│   └── USGS_OPR_PR_PRVI_D_2018_*.tif
│
├── prvi_e/                    # Block E - 279 files
│   └── USGS_OPR_PR_PRVI_E_2018_*.tif
│
├── prvi_f/                    # Block F - 494 files
│   └── USGS_OPR_PR_PRVI_F_2018_*.tif
│
├── prvi_g/                    # Block G - 303 files
│   └── USGS_OPR_PR_PRVI_G_2018_*.tif
│
└── prvi_h/                    # Block H - 1,157 files
    └── USGS_OPR_PR_PRVI_H_2018_*.tif
```

### Block Summary

| Block | Files | Description |
|-------|-------|-------------|
| **prvi_a** | 1,164 | Block A - largest western coverage area |
| **prvi_c** | 149 | Block C - smallest block |
| **prvi_d** | 855 | Block D |
| **prvi_e** | 279 | Block E |
| **prvi_f** | 494 | Block F |
| **prvi_g** | 303 | Block G |
| **prvi_h** | 1,157 | Block H - second largest block |
| **Total** | **4,399** | All COG-compressed DEM tiles |

### File Naming Convention

```
USGS_OPR_PR_PRVI_{Block}_{Year}_{TileID}.tif
```

- `USGS_OPR` - USGS Operational
- `PR_PRVI` - Puerto Rico / Puerto Rico Virgin Islands
- `{Block}` - Collection block letter (A, C, D, E, F, G, H)
- `{Year}` - 2018
- `{TileID}` - Grid tile identifier (e.g., `19QFA17502850`)

### Virtual Raster (VRT) Files

VRT files are lightweight XML descriptors that mosaic individual tiles into a seamless layer
without duplicating data. They can be opened directly in QGIS, ArcGIS, or any GDAL-compatible
application.

- `USGS_PostMaria_PuertoRico_DEM_2018_EPSG-6566.vrt` - Full-island mosaic of all tiles
- `prvi_a/PR_BlockA.vrt` - Block A mosaic
- `prvi_c/PR_Block_C.vrt` - Block C mosaic

### XML Metadata Files

Two ISO 19115-2 metadata records accompany this dataset:

- `USGS_PostMaria_PeurtoRico_DEM_9101_m9101_met.xml` - Original NOAA metadata record
- `USGS_PostMaria_PeurtoRico_DEM_m9101_met.xml` - Updated NOAA metadata record (2024-02-29)

Both contain full provenance, accuracy reports, processing lineage, and contact information.

### Manifest and Spatial Index

The `metadata/` directory contains machine-readable inventories generated by the LittleHub
geospatial manifest generator.

**manifest.json** — Complete file inventory for the dataset.

Each tile entry includes:

| Field | Description |
|-------|-------------|
| `path` | Relative path from the compressed directory |
| `filename` | Tile filename |
| `size_bytes` | File size in bytes |
| `checksum_md5` | MD5 hash for integrity verification (empty if generated with `--skip-checksums`) |
| `checksum_sha256` | SHA-256 hash for integrity verification |
| `width` / `height` | Raster dimensions in pixels |
| `crs` | Coordinate reference system (EPSG:6566) |
| `bounds` | Bounding box [left, bottom, right, top] in projected coordinates |
| `resolution` | Pixel size [x, y] in CRS units (meters) |
| `dtype` | Data type (float32) |
| `nodata` | NoData sentinel value |
| `band_count` | Number of raster bands |

The manifest also includes dataset-level fields: `name`, `total_files`, `total_size_bytes`,
`total_size_gb`, `crs`, and the overall `bounds` envelope for all tiles.

**tile_index.geojson** — GeoJSON FeatureCollection mapping each tile's bounding box as a
polygon feature. This enables spatial queries to find which tiles cover a given area of interest.

Each feature's `properties` include `filename`, `path`, `size_bytes`, `checksum_md5`, `crs`,
and `resolution`.

#### Validating File Integrity

```python
import json
from pathlib import Path

compressed = Path("data/geospatial/dem/puerto-rico-2018/compressed")

with open(compressed / "metadata" / "manifest.json") as f:
    manifest = json.load(f)

print(f"Dataset: {manifest['name']}")
print(f"Files: {manifest['total_files']}, Size: {manifest['total_size_gb']} GB")

# Check that all files exist and sizes match
missing = []
for tile in manifest["tiles"]:
    tile_path = compressed / tile["path"]
    if not tile_path.exists():
        missing.append(tile["path"])
    elif tile_path.stat().st_size != tile["size_bytes"]:
        missing.append(f"{tile['path']} (size mismatch)")

if missing:
    print(f"Issues found: {len(missing)}")
else:
    print("All files present and sizes match.")
```

#### Querying Tiles by Location

```python
import json
from pathlib import Path
from shapely.geometry import shape, Point

compressed = Path("data/geospatial/dem/puerto-rico-2018/compressed")

with open(compressed / "metadata" / "tile_index.geojson") as f:
    index = json.load(f)

# Find tiles that contain a point of interest (in EPSG:6566 projected coordinates)
poi = Point(180000, 240000)

matching = []
for feature in index["features"]:
    polygon = shape(feature["geometry"])
    if polygon.contains(poi):
        matching.append(feature["properties"]["filename"])

print(f"Tiles covering point: {matching}")
```

#### Regenerating the Manifest

```bash
python -m extensions.geospatial.cli manifest \
  --input data/geospatial/dem/puerto-rico-2018/compressed

# Skip checksums for faster generation (spatial metadata only)
python -m extensions.geospatial.cli manifest \
  --input data/geospatial/dem/puerto-rico-2018/compressed \
  --skip-checksums
```

## Data Size

| Stage | Size | Notes |
|-------|------|-------|
| **Original (S3)** | ~95.5 GB | LZW-compressed GeoTIFF tiles |
| **COG Compressed** | ~112.5 GB | DEFLATE + embedded overviews |

Note: The COG files are larger than the originals because embedded overviews (pyramid layers at
2x, 4x, 8x, 16x) add ~18% overhead. This tradeoff enables efficient range-request access for
cloud serving without needing a separate tile server.

## Usage

### Opening in Python (rasterio)

```python
import rasterio

# Open a single tile
with rasterio.open("prvi_a/USGS_OPR_PR_PRVI_A_2018_19QFA19002850.tif") as src:
    elevation = src.read(1)
    print(f"CRS: {src.crs}")
    print(f"Bounds: {src.bounds}")
    print(f"Resolution: {src.res}")

# Open full-island mosaic via VRT
with rasterio.open("USGS_PostMaria_PuertoRico_DEM_2018_EPSG-6566.vrt") as src:
    # Read a windowed subset
    from rasterio.windows import from_bounds
    window = from_bounds(-66.5, 18.0, -66.4, 18.1, src.transform)
    subset = src.read(1, window=window)
```

### Opening in QGIS

1. Drag any `.tif` or `.vrt` file into the QGIS layers panel
2. For full-island view, use `USGS_PostMaria_PuertoRico_DEM_2018_EPSG-6566.vrt`
3. Style with a terrain color ramp for elevation visualization

## Data Quality Notes

- Cloud cover during collection caused some ground voids, primarily in eastern Puerto Rico
- LiDAR cannot penetrate clouds; noise from clouds was removed, leaving data gaps in affected areas
- Temporal changes may have occurred since collection (2018-2019); data may not represent current conditions
- Users should not use this data for critical applications without understanding its limitations

## Credits and Attribution

**Citation:**
> OCM Partners, [Date of Access]: 2018 USGS Lidar DEM: Post Hurricane Maria - Puerto Rico
> [2018-04-17 to 2019-04-18],
> https://www.fisheries.noaa.gov/inport/item/60105.

**Credit:** USGS, Dewberry

**Distributor:** NOAA Office for Coastal Management

## References and Links

### Data Access

- [NOAA InPort Catalog (DEM)](https://www.fisheries.noaa.gov/inport/item/60105) - Full metadata record
- [NOAA InPort Catalog (Point Cloud)](https://www.fisheries.noaa.gov/inport/item/60085) - Source LiDAR point cloud
- [NOAA Digital Coast Data Viewer](https://coast.noaa.gov/dataviewer/#/lidar/search/where:ID=9101/details/9101) - Interactive data browser
- [NOAA S3 Bulk Download](https://noaa-nos-coastal-lidar-pds.s3.us-east-1.amazonaws.com/dem/USGS_PostMaria_PuertoRico_DEM_2018_9101/) - Original S3 bucket
- [NOAA Data Management Plan](https://www.fisheries.noaa.gov/inportserve/waf/noaa/nos/ocmp/dmp/pdf/60105.pdf)

### Survey Reports

- [Appendix A: Survey Report](https://noaa-nos-coastal-lidar-pds.s3.amazonaws.com/laz/geoid18/9102/supplemental/Appendix_A_Survey_Report.pdf)
- [PR/USVI LiDAR 2018 Project Report](https://noaa-nos-coastal-lidar-pds.s3.amazonaws.com/laz/geoid18/9102/supplemental/PR_USVI_Lidar_2018_Project_Report.pdf)
- [Appendix B: Ground Control Survey Report](https://noaa-nos-coastal-lidar-pds.s3.amazonaws.com/laz/geoid18/9102/supplemental/Appendix_B_Ground_Control_Survey_Report.pdf)
- [Appendix D: GPS Processing](https://noaa-nos-coastal-lidar-pds.s3.amazonaws.com/laz/geoid18/9102/supplemental/Appendix_D_GPS_Processing.pdf)
- [Coverage Extent KMZ](https://noaa-nos-coastal-lidar-pds.s3.amazonaws.com/laz/geoid18/9102/supplemental/extent_PR_2018_m9102.kmz)

### Contact

NOAA Office for Coastal Management
2234 South Hobson Ave, Charleston, SC 29405-2413
Phone: (843) 740-1202
Email: coastal.info@noaa.gov
Web: https://coast.noaa.gov

## License

This data is in the public domain. Access constraints: None. NOAA provides no warranty, nor
accepts any liability occurring from any incomplete, incorrect, or misleading data, or from any
incorrect, incomplete, or misleading use of the data.
