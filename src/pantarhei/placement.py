"""Parametrik yerleştirme (M7): döndürülmüş kutu, taban maskeleme, yıllık doz.

Kutu artık sabit değil; konum (x, y; RD New, metre), yönelim (`yaw_deg`),
boyut ve kaide yüksekliği girdidir. Doz hesabı M5'in aynısıdır
(`dose.dose_from_points`: DNI·max(cos θ, 0)·güneşli kesir, DDA nokta ışını
K-022, görünür Güneş K-017, saat ortası K-015); yalnızca yüz noktaları ve
normaller döndürülür.

Yönelim: `yaw_deg` kutuyu yukarıdan bakınca saat yönünde (pusula yönünde)
döndürür. yaw = 0 K-010'dur: uzun kenar (yerel u ekseni) doğu-batı, yüz
adları (guney, kuzey, dogu, bati) bu duruşa göredir ve dönünce yüzle
birlikte döner (yaw = 90'da "guney" yüzü batıya bakar). Azimutu A olan
yatay bir vektör dönüşten sonra A + yaw azimutuna bakar:

    (e', n') = (e·cos ψ + n·sin ψ,  n·cos ψ − e·sin ψ)

Simetri: kutu 180° dönünce aynı noktalar aynı yerde kalır, yalnız yüz adları
yer değiştirir (guney↔kuzey, dogu↔bati, alanlar eşit); toplam doz değişmez.
Toplamı eniyilerken yönelim yalnız [0, 180) aralığında aranır (K-023).

Taban maskeleme: kutu DSM'de yoktur, ama yerleştirildiği yerdeki DSM
pikselleri (çimen tümseği, alçak cisim) kutunun kendi yüzlerini
gölgelememelidir. Merkezi kutu tabanının içinde kalan piksellerde DSM
yerine DTM kullanılır. Döndürülmüş kutu piksel ızgarasına oturmaz: tabana
kısmen giren ama merkezi dışarıda kalan pikseller maskelenmez; bunlar
gerçekten kutunun dışındaki yüzeydir (sütun modeli, K-022).

Geçerlilik: tabanın 0,25 m genişletilmiş izdüşümüne merkezi düşen her
piksel "zemin" olmalıdır: DSM ve DTM sonlu, DSM − DTM < 0,5 m (K-020'deki
zemin tanımı). Ağaç, bina, çit ya da su (DTM yok) üstüne kutu konmaz; bu
yerleşimler geçersizdir ve haritada NaN olur (0 değil).

Zemin yüksekliği: kutu merkezindeki DTM pikseli (M5 ile aynı kural). Taban
altındaki DTM eğimi (en büyük − en küçük) tanı olarak raporlanır. Kaide:
kutuyla aynı izdüşümde dolu blok; kutunun tabanı zeminden `pedestal_m`
yukarıdadır. Alt yüz ve kaidenin yanları doz almaz/hesaplanmaz.

Birimler: metre (RD New, NAP), derece, kWh/m² (yüz), kWh/yıl (kutu toplamı
= Σ alan · doz, alt yüz hariç).
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np

from pantarhei.dose import BOX, Box, FaceDose, dose_from_points, face_sample_points
from pantarhei.irradiance import BOX_FACES, Face
from pantarhei.loaders.ahn import Raster
from pantarhei.region import Region, load_region

GROUND_MAX_HEIGHT_M = 0.5  # DSM − DTM bundan küçükse piksel "zemin" (K-020)
VALIDITY_MARGIN_M = 0.25  # geçerlilik denetimi için taban genişletmesi
DOSE_FACES: tuple[Face, ...] = tuple(f for f in BOX_FACES if f.key != "alt")


@dataclass(frozen=True)
class Placement:
    x: float  # kutu taban merkezi, RD New metre
    y: float
    yaw_deg: float = 0.0  # pusula yönünde dönüş; 0 = uzun kenar doğu-batı (K-010)
    box: Box = BOX  # length_ew_m yerel u (uzun) kenar, width_ns_m yerel w kenarı
    pedestal_m: float = 0.0  # kaide yüksekliği, m

    def __post_init__(self) -> None:
        if self.pedestal_m < 0:
            raise ValueError("pedestal_m negatif olamaz")
        if min(self.box.length_ew_m, self.box.width_ns_m, self.box.height_m) <= 0:
            raise ValueError("Kutu boyutları pozitif olmalı")


def rotate_enu(v: np.ndarray, yaw_deg: float) -> np.ndarray:
    """Yatay bileşenleri pusula yönünde `yaw_deg` kadar döndürür; (..., 3) ya da (..., 2)."""
    v = np.asarray(v, dtype=float)
    if yaw_deg == 0.0:
        return v.copy()
    c, s = np.cos(np.radians(yaw_deg)), np.sin(np.radians(yaw_deg))
    out = v.copy()
    out[..., 0] = v[..., 0] * c + v[..., 1] * s
    out[..., 1] = v[..., 1] * c - v[..., 0] * s
    return out


def rotated_face(face: Face, yaw_deg: float) -> Face:
    n = rotate_enu(np.array(face.normal_enu), yaw_deg)
    az = face.azimuth_deg if face.tilt_deg in (0.0, 180.0) else (face.azimuth_deg + yaw_deg) % 360.0
    return Face(face.key, (float(n[0]), float(n[1]), float(n[2])), face.tilt_deg, az)


def placement_face_points(p: Placement, face: Face, ground_z: float, spacing_m: float | None) -> np.ndarray:
    """Döndürülmüş kutunun yüz örnek noktaları, (n, 3) RD / NAP metre."""
    local = face_sample_points(face, 0.0, 0.0, 0.0, p.box, spacing_m)
    pts = rotate_enu(local, p.yaw_deg)
    pts[:, 0] += p.x
    pts[:, 1] += p.y
    pts[:, 2] += ground_z + p.pedestal_m
    return pts


def _pixel_local_uv(dsm: Raster, p: Placement, reach_m: float):
    """Kutu çevresindeki piksellerin indisleri ve merkezlerinin yerel (u, w) koordinatı."""
    px = min(dsm.pixel_size_m)
    row, col = dsm.fractional_rowcol(p.x, p.y)
    r = int(np.ceil(reach_m / px)) + 1
    rows = np.arange(int(np.floor(row)) - r, int(np.floor(row)) + r + 1)
    cols = np.arange(int(np.floor(col)) - r, int(np.floor(col)) + r + 1)
    n_rows, n_cols = dsm.values.shape
    rows = rows[(rows >= 0) & (rows < n_rows)]
    cols = cols[(cols >= 0) & (cols < n_cols)]
    rr, cc = np.meshgrid(rows, cols, indexing="ij")
    xs, ys = dsm.transform @ (cc + 0.5, rr + 0.5)
    # Dünya -> yerel: ters dönüş (-yaw).
    d = rotate_enu(np.stack([np.asarray(xs) - p.x, np.asarray(ys) - p.y], axis=-1), -p.yaw_deg)
    return rr, cc, d[..., 0], d[..., 1]


def footprint_pixels(dsm: Raster, p: Placement, margin_m: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    """Merkezi (genişletilmiş) taban dikdörtgeninin içinde kalan piksellerin (satır, sütun) indisleri."""
    half_u = p.box.length_ew_m / 2 + margin_m
    half_w = p.box.width_ns_m / 2 + margin_m
    rr, cc, u, w = _pixel_local_uv(dsm, p, float(np.hypot(half_u, half_w)))
    inside = (np.abs(u) <= half_u) & (np.abs(w) <= half_w)
    return rr[inside], cc[inside]


@dataclass(frozen=True)
class SiteCheck:
    valid: bool
    reason: str  # "" geçerliyse
    ground_z: float  # kutu merkezindeki DTM (NAP m); geçersizse NaN olabilir
    footprint_pixels: int
    dtm_range_m: float  # taban altındaki DTM en büyük − en küçük (eğim tanısı)
    max_object_height_m: float  # genişletilmiş tabanda en büyük DSM − DTM


def check_site(dsm: Raster, dtm: Raster, p: Placement) -> SiteCheck:
    """Yerleşim geçerli mi (taban zeminde mi) ve zemin yüksekliği."""
    if dsm.values.shape != dtm.values.shape or dsm.transform != dtm.transform:
        raise ValueError("DSM ve DTM aynı ızgarada olmalı")
    if not dsm.contains(p.x, p.y):
        return SiteCheck(False, "pencere dışı", float("nan"), 0, float("nan"), float("nan"))
    ground_z = float(dtm.values[dtm.rowcol(p.x, p.y)])
    rr, cc = footprint_pixels(dsm, p)
    er, ec = footprint_pixels(dsm, p, VALIDITY_MARGIN_M)
    s, t = dsm.values[er, ec], dtm.values[er, ec]
    obj = s - t
    dtm_fp = dtm.values[rr, cc]
    dtm_range = float(np.nanmax(dtm_fp) - np.nanmin(dtm_fp)) if np.isfinite(dtm_fp).any() else float("nan")
    max_obj = float(np.nanmax(obj)) if np.isfinite(obj).any() else float("nan")
    reason = ""
    if not np.isfinite(ground_z):
        reason = "merkezde DTM yok"
    elif not (np.isfinite(s).all() and np.isfinite(t).all()):
        reason = "tabanda DSM/DTM yok"
    elif np.any(obj >= GROUND_MAX_HEIGHT_M):
        reason = "taban zemin değil"
    return SiteCheck(reason == "", reason, ground_z, int(rr.size), dtm_range, max_obj)


def masked_dsm(dsm: Raster, dtm: Raster, p: Placement, margin_m: float = 0.0) -> Raster:
    """Taban piksellerinde DSM yerine DTM olan kopya (kutu kendi yerindeki DSM'den gölge almaz).

    `margin_m > 0`: tabanın bu kadar genişletilmiş dikdörtgeni de temizlenir (K-033 cisimsiz varyant).
    """
    rr, cc = footprint_pixels(dsm, p, margin_m)
    values = dsm.values.copy()
    values[rr, cc] = dtm.values[rr, cc]
    return replace(dsm, values=values)


@dataclass(frozen=True)
class PlacementDose:
    placement: Placement
    check: SiteCheck
    faces: dict[str, FaceDose] = field(default_factory=dict)  # geçersizse boş

    @property
    def total_kwh(self) -> float:
        """Kutu toplamı, kWh/yıl = Σ alan · gölgeli doz (alt yüz hariç); geçersizse NaN."""
        if not self.check.valid:
            return float("nan")
        return float(sum(f.area_m2 * f.shaded_kwh_m2 for f in self.faces.values()))

    @property
    def worst_face(self) -> tuple[str, float]:
        """En çok doz alan yüz ve dozu (kWh/m²)."""
        if not self.check.valid:
            return "", float("nan")
        key = max(self.faces, key=lambda k: self.faces[k].shaded_kwh_m2)
        return key, self.faces[key].shaded_kwh_m2


def placement_dose(
    dsm: Raster,
    dtm: Raster,
    p: Placement,
    dni_w_m2: np.ndarray,
    elevation_deg: np.ndarray,
    azimuth_deg: np.ndarray,
    spacing_m: float | None = 0.25,
    faces: tuple[Face, ...] = DOSE_FACES,
) -> PlacementDose:
    """Bir yerleşimin yüz dozları. `spacing_m=None`: yalnız yüz merkezleri (tarama, K-023)."""
    check = check_site(dsm, dtm, p)
    if not check.valid:
        return PlacementDose(p, check)
    surface = masked_dsm(dsm, dtm, p)
    out = {}
    for face in faces:
        pts = placement_face_points(p, face, check.ground_z, spacing_m)
        rf = rotated_face(face, p.yaw_deg)
        out[face.key] = dose_from_points(
            surface, face.key, rf.normal_enu, p.box.face_area_m2(face), pts, dni_w_m2, elevation_deg, azimuth_deg
        )
    return PlacementDose(p, check, out)


# --- Çok sayıda yerleşim (harita, arama) -----------------------------------
# Süreçler arası paylaşılan salt-okunur girdiler. Her yerleşim bağımsızdır;
# sonuç sırası girdi sırasıdır (paralel/seri aynı sayıları verir).
_SHARED: dict = {}


def _init_shared(dsm, dtm, dni, h, az, spacing) -> None:
    _SHARED.update(dsm=dsm, dtm=dtm, dni=dni, h=h, az=az, spacing=spacing)


def _eval_one(p: Placement) -> PlacementDose:
    s = _SHARED
    return placement_dose(s["dsm"], s["dtm"], p, s["dni"], s["h"], s["az"], s["spacing"])


def evaluate_many(
    dsm: Raster,
    dtm: Raster,
    placements: list[Placement],
    dni_w_m2: np.ndarray,
    elevation_deg: np.ndarray,
    azimuth_deg: np.ndarray,
    spacing_m: float | None,
    workers: int = 1,
) -> list[PlacementDose]:
    """Yerleşimlerin dozları, girdi sırasıyla. `workers > 1` ise süreç havuzu."""
    args = (dsm, dtm, np.asarray(dni_w_m2), np.asarray(elevation_deg), np.asarray(azimuth_deg), spacing_m)
    if workers <= 1 or len(placements) < 2:
        _init_shared(*args)
        try:
            return [_eval_one(p) for p in placements]
        finally:
            _SHARED.clear()
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(max_workers=workers, initializer=_init_shared, initargs=args) as ex:
        return list(ex.map(_eval_one, placements, chunksize=max(1, len(placements) // (8 * workers))))


# --- Girdi dosyası (TOML) ----------------------------------------------------


@dataclass(frozen=True)
class MapConfig:
    x_min: float
    x_max: float
    y_min: float
    y_max: float
    grid_m: float = 2.0  # harita (tarama) ızgara aralığı
    window_half_size_m: float = 360.0  # DSM penceresi yarı kenarı (K-014 tamponu)
    min_buffer_m: float = 250.0  # harita sınırından pencere kenarına en az uzaklık


@dataclass(frozen=True)
class SearchConfig:
    n_candidates: int = 5  # en iyi ve en kötü küme sayısı (her biri)
    min_separation_m: float = 6.0  # kümeler arası en az uzaklık
    refine_half_m: float = 1.5  # ince arama yarı genişliği
    refine_step_m: float = 0.5  # ince arama aralığı
    yaw_step_deg: float = 15.0  # yönelim adımı, [0, 180) (K-023)
    full_spacing_m: float = 0.25  # tam hesap yüz ızgarası (K-018)
    rank_check: int = 10  # tarama–tam sıralama denetimi: en iyi ve en kötü bu kadar nokta


@dataclass(frozen=True)
class PlacementConfig:
    box: Box
    pedestal_m: float
    map: MapConfig
    search: SearchConfig
    placements: tuple[tuple[str, Placement], ...]  # adlandırılmış tek yerleşimler
    region: Region


def load_config(path, region: Region | None = None) -> PlacementConfig:
    """TOML girdi dosyasını okur. `[[placement]]` girdisi `site` (config.SITES anahtarı)
    ya da `x`, `y` ile verilir; `yaw_deg` isteğe bağlı.

    Harita alanı ve penceresi bölgeden gelir: `region` verilmişse o, yoksa
    [map] `region` dosyası (repo köküne göre yol). Bölge açıkça verilmişse
    alanın dışında kalan adlandırılmış yerleşimler alınmaz.
    """
    import tomllib

    from pantarhei.config import SITES

    with open(path, "rb") as f:
        raw = tomllib.load(f)
    b = raw.get("box", {})
    box = Box(
        length_ew_m=float(b.get("length_m", BOX.length_ew_m)),
        width_ns_m=float(b.get("width_m", BOX.width_ns_m)),
        height_m=float(b.get("height_m", BOX.height_m)),
    )
    pedestal = float(b.get("pedestal_m", 0.0))
    m = raw["map"]
    override = region is not None
    if region is None:
        region = load_region(Path(path).resolve().parents[1] / m["region"])
    x0, y0, x1, y1 = region.extent_rd
    grid = {k: float(v) for k, v in m.items() if k != "region"}
    map_cfg = MapConfig(
        x0, x1, y0, y1, window_half_size_m=region.window_half_size_m, min_buffer_m=region.min_buffer_m, **grid
    )
    search = SearchConfig(**raw.get("search", {}))
    named = []
    for i, e in enumerate(raw.get("placement", [])):
        if "site" in e:
            x, y = SITES[e["site"]].rd()
            name = e.get("name", e["site"])
        else:
            x, y = float(e["x"]), float(e["y"])
            name = e.get("name", f"yerlesim_{i}")
        if override and not region.contains(x, y):
            continue
        named.append((name, Placement(x, y, float(e.get("yaw_deg", 0.0)), box, pedestal)))
    return PlacementConfig(box, pedestal, map_cfg, search, tuple(named), region)
