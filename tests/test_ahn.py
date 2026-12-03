import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from pantarhei.config import SITES
from pantarhei.loaders import ahn

NODATA = np.float32(3.4028234663852886e38)  # PDOK'un kullandığı float32 en büyük değer


def write_tiff(path, values, crs="EPSG:28992", nodata=NODATA):
    """Küçük bir test GeoTIFF'i yazar. Sol üst köşe (132500, 456400), 0,5 m piksel."""
    transform = from_origin(132500.0, 456400.0, 0.5, 0.5)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=values.shape[0],
        width=values.shape[1],
        count=1,
        dtype="float32",
        crs=crs,
        transform=transform,
        nodata=nodata,
    ) as ds:
        ds.write(values.astype("float32"), 1)


def test_nodata_becomes_nan_not_zero(tmp_path):
    values = np.full((4, 4), 2.0, dtype="float32")
    values[0, 0] = NODATA
    write_tiff(tmp_path / "r.tif", values)

    raster = ahn.load_raster(tmp_path / "r.tif")

    assert np.isnan(raster.values[0, 0])
    assert raster.values[1, 1] == 2.0
    assert raster.missing_fraction() == pytest.approx(1 / 16)


def test_geometry_helpers(tmp_path):
    write_tiff(tmp_path / "r.tif", np.zeros((4, 6), dtype="float32"))
    raster = ahn.load_raster(tmp_path / "r.tif")

    assert raster.pixel_size_m == (0.5, 0.5)
    assert raster.bounds == (132500.0, 456398.0, 132503.0, 456400.0)
    # Sol üst pikselin merkezi ve tersi
    assert raster.xy(0, 0) == (132500.25, 456399.75)
    assert raster.rowcol(132500.25, 456399.75) == (0, 0)
    assert raster.rowcol(132502.9, 456398.1) == (3, 5)


def test_wrong_crs_is_rejected(tmp_path):
    write_tiff(tmp_path / "r.tif", np.zeros((2, 2), dtype="float32"), crs="EPSG:4326")
    with pytest.raises(ValueError, match="RD New"):
        ahn.load_raster(tmp_path / "r.tif")


def test_unknown_coverage_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="Bilinmeyen kapsam"):
        ahn.download_window("dsm_5m", 0, 0, 10, tmp_path / "x.tif")


@pytest.mark.network
def test_download_real_window(tmp_path):
    x, y = SITES["acik"].rd()
    path = ahn.download_window("dsm_05m", x, y, 10, tmp_path / "dsm.tif")
    raster = ahn.load_raster(path)
    assert raster.values.shape == (40, 40)
    assert raster.pixel_size_m == (0.5, 0.5)
