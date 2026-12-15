"""Gölge çekirdeklerinin analitik ve tutarlılık testleri (sentetik DSM, ağ gerekmez).

Analitik sahne: düz zemin (z = 0) + 4×4 m, H = 20 m kule. Gölge kule
kenarından itibaren H / tan(h) uzunluğunda, azimut + 180° yönündedir.
"""
from __future__ import annotations

import numpy as np
import pytest
from rasterio.transform import from_origin

from pantarhei.loaders.ahn import Raster
from pantarhei.shadow import point_sunlit, point_sunlit_step, shadow_map

PIXEL = 0.5
ORIGIN_X, ORIGIN_Y = 1000.0, 2000.0  # sol üst köşe, RD metre
H = 20.0
HALF_W = 2.0  # kule yarı genişliği, m
# Tolerans: adım (0,25 m) + en yakın piksel kuantalaması (±0,25 m) + pay.
TOL_M = 1.0


def tower_scene(size: int = 600) -> tuple[Raster, float, float]:
    values = np.zeros((size, size), dtype="float64")
    c = size // 2
    k = int(HALF_W / PIXEL)
    values[c - k : c + k, c - k : c + k] = H
    dsm = Raster(values=values, transform=from_origin(ORIGIN_X, ORIGIN_Y, PIXEL, PIXEL), crs="EPSG:28992")
    # Kule merkezi: piksel köşesi (c, c)
    x_c = ORIGIN_X + c * PIXEL
    y_c = ORIGIN_Y - c * PIXEL
    return dsm, x_c, y_c


def edge_distance(azimuth_deg: float) -> float:
    """Kule merkezinden, azimut yönünde kare kulenin kenarına uzaklık."""
    a = np.radians(azimuth_deg)
    return HALF_W / max(abs(np.sin(a)), abs(np.cos(a)))


def probe(x_c: float, y_c: float, azimuth_deg: float, distance_m: float) -> tuple[float, float]:
    """Kule merkezinden gölge yönünde (azimut + 180°) `distance_m` uzaktaki nokta."""
    a = np.radians(azimuth_deg + 180.0)
    return x_c + distance_m * np.sin(a), y_c + distance_m * np.cos(a)


SUNS = [(30.0, 180.0), (20.0, 135.0), (45.0, 250.0), (10.0, 90.0), (15.0, 310.0)]


@pytest.mark.parametrize("h, az", SUNS)
def test_point_kernel_shadow_length_and_direction(h, az):
    dsm, x_c, y_c = tower_scene()
    length = H / np.tan(np.radians(h))
    tip = edge_distance(az) + length
    inside = probe(x_c, y_c, az, tip - TOL_M)
    outside = probe(x_c, y_c, az, tip + TOL_M)
    sunward = probe(x_c, y_c, az + 180.0, edge_distance(az) + 5.0)  # kulenin güneş tarafı

    for (x, y), expected in [(inside, False), (outside, True), (sunward, True)]:
        result = point_sunlit(dsm, x, y, 0.0, h, az)
        assert bool(result.sunlit[0]) is expected, (x, y)


@pytest.mark.parametrize("h, az", SUNS)
def test_map_kernel_shadow_length_and_direction(h, az):
    dsm, x_c, y_c = tower_scene()
    length = H / np.tan(np.radians(h))
    tip = edge_distance(az) + length
    result = shadow_map(dsm, h, az)

    def at(x, y):
        r, c = dsm.rowcol(x, y)
        return bool(result.shadow[r, c])

    assert at(*probe(x_c, y_c, az, tip - TOL_M)) is True
    assert at(*probe(x_c, y_c, az, tip + TOL_M)) is False
    assert at(*probe(x_c, y_c, az + 180.0, edge_distance(az) + 5.0)) is False


def test_map_shadow_area_matches_analytic_for_south_sun():
    # Güneş tam güneyde: gölge kuzeye uzanan 4 m × L dikdörtgen. Satırlar
    # güneye doğru arttığı için gölge kulenin ÜSTÜNDEKİ (küçük indisli) satırlarda.
    h, az = 30.0, 180.0
    dsm, _, _ = tower_scene()
    result = shadow_map(dsm, h, az)
    tower = dsm.values > 0
    ground_shadow = result.shadow & ~tower
    expected_area = 2 * HALF_W * H / np.tan(np.radians(h))
    area = ground_shadow.sum() * PIXEL**2
    assert area == pytest.approx(expected_area, abs=2 * HALF_W * TOL_M)
    rows = np.flatnonzero(ground_shadow.any(axis=1))
    tower_rows = np.flatnonzero(tower.any(axis=1))
    assert rows.max() < tower_rows.min()  # tamamen kuzeyde


def test_sun_below_horizon_is_not_sunlit():
    dsm, x_c, y_c = tower_scene(size=200)
    result = point_sunlit(dsm, x_c + 30, y_c, 0.0, [-5.0, 0.0, 30.0], [180.0, 180.0, 180.0])
    assert result.sunlit.tolist() == [False, False, True]
    m = shadow_map(dsm, -1.0, 180.0)
    assert m.shadow.all()


def test_edge_is_open_sky():
    # Kule pencerenin hemen dışında olsaydı gölge düşürürdü; pencere dışı açık gökyüzü (K-014).
    values = np.zeros((200, 200))
    dsm = Raster(values=values, transform=from_origin(ORIGIN_X, ORIGIN_Y, PIXEL, PIXEL), crs="EPSG:28992")
    x, y = dsm.xy(5, 100)  # kuzey kenarına 2,5 m
    assert point_sunlit(dsm, x, y, 0.0, 5.0, 0.0).sunlit[0]
    assert not shadow_map(dsm, 5.0, 0.0).shadow.any()


def test_nan_samples_are_skipped_and_counted():
    dsm, x_c, y_c = tower_scene(size=200)
    values = dsm.values.copy()
    values[:, 110:120] = np.nan  # kuleyle nokta arasında veri yok şeridi
    dsm_nan = Raster(values=values, transform=dsm.transform, crs=dsm.crs)
    x, y = probe(x_c, y_c, 270.0, 10.0)  # batıdan güneş, nokta kulenin doğusunda
    r = point_sunlit(dsm_nan, x, y, 0.0, 30.0, 270.0)
    assert r.missing_samples > 0
    # NaN engel sayılmaz ama kule hâlâ gölge düşürür
    assert not r.sunlit[0]
    m = shadow_map(dsm_nan, 30.0, 270.0)
    assert m.missing_samples > 0
    assert not m.valid[:, 110:120].any() and not m.shadow[:, 110:120].any()


def test_point_above_everything_is_sunlit():
    dsm, x_c, y_c = tower_scene(size=200)
    x, y = probe(x_c, y_c, 180.0, 5.0)
    assert point_sunlit(dsm, x, y, H + 1.0, 5.0, 180.0).sunlit[0]


def random_city(seed: int = 7, size: int = 300) -> Raster:
    rng = np.random.default_rng(seed)
    values = rng.normal(0.0, 0.05, (size, size))  # hafif pürüzlü zemin
    for _ in range(25):
        r, c = rng.integers(0, size, 2)
        hr, wc = rng.integers(4, 30, 2)
        values[r : r + hr, c : c + wc] = rng.uniform(3.0, 25.0)
    values[40:60, 200:230] = np.nan
    return Raster(values=values, transform=from_origin(ORIGIN_X, ORIGIN_Y, PIXEL, PIXEL), crs="EPSG:28992")


def test_kernels_agree_on_random_city():
    """Harita çekirdeği ile sabit adımlı nokta ışını aynı ayrıklaştırma
    kuralını (piksel merkezinden en yakın piksel, aynı adım) uyguladığından
    piksel merkezlerinde aynı sonucu vermeli. DDA (`point_sunlit`) aynı
    ışının geçtiği her pikseli gördüğü için harita gölgesinin üst kümesini
    verir: haritanın gölge dediği yerde DDA hiç güneş demez.

    Azimutlar "yuvarlak" seçilmez: örn. 120°'de cos = −0,5 olduğundan
    d·cos(az)/piksel tam olarak x,5 çıkar ve en yakın piksel bir eşitlik
    (tie) olur; iki çekirdek kayan noktayı farklı yoldan hesapladığı için
    eşitliği farklı yöne bozabilir (gerçek bir geometri farkı değil, ölçüsü
    sıfır bir ayrıklaştırma belirsizliği). TMY azimutlarında pratikte olmaz;
    gerçek konumlardaki uyuşmazlıklar yine de sayılıp raporlanır."""
    dsm = random_city()
    rng = np.random.default_rng(1)
    rows, cols = dsm.values.shape
    pix = [(int(r), int(c)) for r, c in rng.integers(0, [rows, cols], (150, 2)) if np.isfinite(dsm.values[r, c])]
    suns = [(8.0, 121.37), (25.0, 199.21), (50.0, 170.6), (12.0, 290.83), (35.0, 44.11)]
    h = np.array([s[0] for s in suns])
    az = np.array([s[1] for s in suns])
    maps = [shadow_map(dsm, hh, aa).shadow for hh, aa in suns]

    mismatches = 0
    shaded = 0
    dda_lit_map_shade = 0
    for r, c in pix:
        x, y = dsm.xy(r, c)
        lit = point_sunlit_step(dsm, x, y, dsm.values[r, c], h, az).sunlit
        exact = point_sunlit(dsm, x, y, dsm.values[r, c], h, az).sunlit
        for k in range(len(suns)):
            mismatches += int(lit[k] == maps[k][r, c])
            shaded += int(maps[k][r, c])
            dda_lit_map_shade += int(exact[k] and maps[k][r, c])
    assert shaded > 0  # sahnede gerçekten gölge var
    assert mismatches == 0
    assert dda_lit_map_shade == 0


def test_core_does_not_import_viz():
    """K-016: çekirdek viz'e (matplotlib) bağlı değildir."""
    import os
    import subprocess
    import sys
    from pathlib import Path

    code = (
        "import sys, pantarhei.shadow, pantarhei.irradiance, pantarhei.reproduce_shadow; "
        "sys.exit(int('matplotlib' in sys.modules or 'pantarhei.viz' in sys.modules))"
    )
    # Alt süreç editable kurulumun .pth dosyasına bağlı kalmasın (macOS + iCloud
    # gizli .pth'yi atlayabilir): src yolu PYTHONPATH'in başına eklenir.
    src = str(Path(__file__).resolve().parents[1] / "src")
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [src, env.get("PYTHONPATH")]))
    assert subprocess.run([sys.executable, "-c", code], env=env).returncode == 0


@pytest.mark.parametrize("h, az", [(4.0, 135.0), (25.0, 200.0), (60.0, 290.0), (12.0, 0.0)])
def test_region_map_equals_full_map_crop(h, az):
    """M9: `region` yalnız alt bölgeyi hesaplar; sonuç tam haritanın kesitiyle birebir aynı.

    Bölge pencere kenarına değiyor (kenar kuralı, K-014) ve NaN bloğunu kapsıyor.
    """
    dsm = random_city()
    region = (slice(0, 120), slice(150, 300))
    full = shadow_map(dsm, h, az)
    part = shadow_map(dsm, h, az, region=region)
    np.testing.assert_array_equal(part.shadow, full.shadow[region])
    np.testing.assert_array_equal(part.valid, full.valid[region])
    assert part.n_shifts == full.n_shifts


def test_region_must_be_contiguous_and_nonempty():
    dsm = random_city(size=50)
    with pytest.raises(ValueError):
        shadow_map(dsm, 30.0, 180.0, region=(slice(0, 10, 2), slice(0, 10)))
    with pytest.raises(ValueError):
        shadow_map(dsm, 30.0, 180.0, region=(slice(5, 5), slice(0, 10)))
