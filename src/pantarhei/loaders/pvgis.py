"""PVGIS TMY (temsili meteorolojik yıl) verisini indirme ve okuma.

Birimler PVGIS'in verdiği gibidir ve sütun adlarında yazılıdır.
Eksik değerler NaN olarak kalır; asla 0'a çevrilmez.

Zaman damgaları UTC'dir. TMY'de her ay farklı bir yıldan seçildiği için
(ör. Ocak 2019, Şubat 2005) indeks yıllar arasında atlar; sıralama ay,
gün ve saate göredir. Güneş konumu her saatin kendi kaynak yılında
hesaplanır (K-013); damgalar burada değiştirilmez.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
import requests

PVGIS_TMY_URL = "https://re.jrc.ec.europa.eu/api/v5_3/tmy"

# PVGIS sütun adı -> bizim sütun adımız (birim adın içinde).
COLUMNS = {
    "Gb(n)": "dni_w_m2",  # doğrudan normal ışınım, W/m²
    "Gd(h)": "dhi_w_m2",  # yatay düzlemde difüz ışınım, W/m²
    "G(h)": "ghi_w_m2",  # yatay düzlemde toplam ışınım, W/m²
    "T2m": "temp_air_c",  # 2 m hava sıcaklığı, °C
    "WS10m": "wind_speed_m_s",  # 10 m rüzgâr hızı, m/s
    "RH": "rel_humidity_pct",  # bağıl nem, % (M8: çiy noktası, ıslaklık süresi)
    "IR(h)": "lw_down_w_m2",  # yatay düzleme gelen uzun dalga gök ışınımı, W/m² (M8)
    "SP": "pressure_pa",  # yüzey basıncı, Pa (M8)
}
TIME_COLUMN = "time(UTC)"
HOURS_PER_YEAR = 8760


@dataclass(frozen=True)
class TMY:
    data: pd.DataFrame  # indeks: "time_utc" (UTC), sütunlar: COLUMNS değerleri
    latitude: float
    longitude: float
    elevation_m: float
    irradiance_time_offset_h: float  # PVGIS'in bildirdiği ışınım zaman kayması, saat
    radiation_db: str
    use_horizon: bool  # PVGIS kendi ufuk gölgesini uyguladı mı
    months_selected: tuple[tuple[int, int], ...]  # (ay, yıl) çiftleri

    def missing_counts(self) -> dict[str, int]:
        """Her sütundaki eksik (NaN) değer sayısı."""
        return {col: int(n) for col, n in self.data.isna().sum().items()}


def download_tmy(
    lat: float, lon: float, use_horizon: bool, out_path: Path, timeout: float = 120
) -> Path:
    """TMY'yi PVGIS'ten JSON olarak indirir. Dosya varsa yeniden indirmez."""
    out_path = Path(out_path)
    if out_path.exists():
        return out_path
    params: dict[str, Any] = {
        "lat": lat,
        "lon": lon,
        "usehorizon": int(use_horizon),
        "outputformat": "json",
    }
    response = requests.get(PVGIS_TMY_URL, params=params, timeout=timeout)
    response.raise_for_status()
    payload = response.json()  # JSON değilse burada hata verir
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload), encoding="utf-8")
    return out_path


def load_tmy(path: Path, require_full_year: bool = True) -> TMY:
    """İndirilmiş PVGIS TMY JSON dosyasını okur."""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return parse_tmy(payload, require_full_year=require_full_year)


def parse_tmy(payload: dict, require_full_year: bool = True) -> TMY:
    """PVGIS TMY JSON içeriğini TMY nesnesine çevirir."""
    location = payload["inputs"]["location"]
    meteo = payload["inputs"]["meteo_data"]
    raw = pd.DataFrame(payload["outputs"]["tmy_hourly"])

    needed = [TIME_COLUMN, *COLUMNS]
    missing_columns = [c for c in needed if c not in raw.columns]
    if missing_columns:
        raise ValueError(f"PVGIS verisinde eksik sütunlar: {missing_columns}")

    # "20190101:1200" -> 2019-01-01 12:00 UTC
    time = pd.to_datetime(raw[TIME_COLUMN], format="%Y%m%d:%H%M", utc=True)

    # Sayıya çevrilemeyen veya boş (null) değerler NaN olur, 0 olmaz.
    data = raw[list(COLUMNS)].apply(pd.to_numeric, errors="coerce")
    data = data.rename(columns=COLUMNS)
    data.index = pd.DatetimeIndex(time, name="time_utc")

    if require_full_year:
        validate_full_year(data.index)

    months = tuple(
        (int(m["month"]), int(m["year"])) for m in payload["outputs"]["months_selected"]
    )
    return TMY(
        data=data,
        latitude=float(location["latitude"]),
        longitude=float(location["longitude"]),
        elevation_m=float(location["elevation"]),
        irradiance_time_offset_h=float(location.get("irradiance_time_offset", float("nan"))),
        radiation_db=str(meteo["radiation_db"]),
        use_horizon=bool(meteo["use_horizon"]),
        months_selected=months,
    )


def validate_full_year(index: pd.DatetimeIndex) -> None:
    """Saatlerin eksiksiz bir yılı (8760 saat, 29 Şubat yok) kapsadığını denetler.

    Yıllar aylara göre karışık olduğundan her zaman damgası artık yıl
    olmayan bir referans yıla (2001) taşınır; sonra ardışık farkların
    tam 1 saat olduğuna bakılır.
    """
    if len(index) != HOURS_PER_YEAR:
        raise ValueError(f"{HOURS_PER_YEAR} saat bekleniyordu, {len(index)} bulundu")
    if ((index.month == 2) & (index.day == 29)).any():
        raise ValueError("29 Şubat bulundu; 8760 saatlik yıl beklenmiyordu")
    if (index.minute != 0).any():
        raise ValueError("Tam saat olmayan zaman damgası bulundu")

    reference = pd.to_datetime(
        {
            "year": 2001,
            "month": index.month,
            "day": index.day,
            "hour": index.hour,
        },
        utc=True,
    )
    steps = pd.Series(reference).diff().dropna()
    if not (steps == pd.Timedelta(hours=1)).all():
        raise ValueError("Saatler sıralı ve eksiksiz değil (atlanan veya tekrarlanan saat var)")


# --- Saatlik seri (seriescalc), M10 Florida doğrulaması ----------------------
#
# PVGIS-ERA5 saatlik serisi TMY değildir: tek bir gerçek yıl (ör. 2016). Nem
# (RH), uzun dalga (IR) ve basınç bu uçta yoktur; M10'da TMY'den tamamlanır.
# Damgalar "hh:30" biçimindedir ve saatin temsil anıdır (Güneş konumu bu
# anda hesaplanır; PVGIS'in H_sun sütunuyla karşılaştırılarak doğrulanır).
# DNI için iki eksenli izleme (Gb(i) = normal doğrudan), DHI/GHI için yatay
# (angle=0) ayrı istek atılır.

PVGIS_SERIES_URL = "https://re.jrc.ec.europa.eu/api/v5_3/seriescalc"
SERIES_MOUNTINGS = ("horizontal", "two_axis")


def download_series(
    lat: float,
    lon: float,
    start_year: int,
    end_year: int,
    mounting: str,
    out_path: Path,
    radiation_db: str = "PVGIS-ERA5",
    timeout: float = 180,
) -> Path:
    """PVGIS saatlik ışınım serisini JSON olarak indirir (ufuk gölgesi yok). Dosya varsa indirmez."""
    if mounting not in SERIES_MOUNTINGS:
        raise ValueError(f"mounting {SERIES_MOUNTINGS} içinden olmalı")
    out_path = Path(out_path)
    if out_path.exists():
        return out_path
    params: dict[str, Any] = {
        "lat": lat,
        "lon": lon,
        "raddatabase": radiation_db,
        "startyear": start_year,
        "endyear": end_year,
        "components": 1,
        "usehorizon": 0,
        "outputformat": "json",
    }
    if mounting == "horizontal":
        params.update(angle=0, aspect=0)
    else:
        params.update(trackingtype=2)
    response = requests.get(PVGIS_SERIES_URL, params=params, timeout=timeout)
    response.raise_for_status()
    payload = response.json()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload), encoding="utf-8")
    return out_path


@dataclass(frozen=True)
class HourlySeries:
    data: pd.DataFrame  # indeks "time_utc" (hh:30, temsil anı); dni/dhi/ghi W/m², temp_air_c, wind_speed_m_s, sun_height_deg
    latitude: float
    longitude: float
    elevation_m: float
    radiation_db: str


def _series_frame(payload: dict) -> pd.DataFrame:
    raw = pd.DataFrame(payload["outputs"]["hourly"])
    needed = ["time", "Gb(i)", "Gd(i)", "H_sun", "T2m", "WS10m"]
    missing = [c for c in needed if c not in raw.columns]
    if missing:
        raise ValueError(f"PVGIS serisinde eksik sütunlar: {missing}")
    time = pd.to_datetime(raw["time"], format="%Y%m%d:%H%M", utc=True)
    data = raw[needed[1:]].apply(pd.to_numeric, errors="coerce")
    data.index = pd.DatetimeIndex(time, name="time_utc")
    return data


def parse_series(horizontal: dict, two_axis: dict) -> HourlySeries:
    """Yatay ve iki eksenli seriyi birleştirir: DNI (iki eksen Gb), DHI ve GHI (yatay).

    İki seri aynı damgaları taşımalı. Gr (yerden yansıma) yatayda 0'dır ve
    kullanılmaz. Eksik değerler NaN kalır.
    """
    for p, m in ((horizontal, "horizontal"), (two_axis, "two_axis")):
        ms = p["inputs"]["mounting_system"]
        is_two_axis = "two_axis" in ms
        if is_two_axis != (m == "two_axis"):
            raise ValueError(f"{m} beklenen seri değil: {list(ms)}")
        if m == "horizontal" and float(ms["fixed"]["slope"]["value"]) != 0.0:
            raise ValueError("yatay seri eğimi 0 olmalı")
    h = _series_frame(horizontal)
    t = _series_frame(two_axis)
    if not h.index.equals(t.index):
        raise ValueError("yatay ve iki eksenli serinin damgaları farklı")
    data = pd.DataFrame(
        {
            "dni_w_m2": t["Gb(i)"],
            "dhi_w_m2": h["Gd(i)"],
            "ghi_w_m2": h["Gb(i)"] + h["Gd(i)"],
            "temp_air_c": h["T2m"],
            "wind_speed_m_s": h["WS10m"],
            "sun_height_deg": h["H_sun"],
        },
        index=h.index,
    )
    loc = horizontal["inputs"]["location"]
    return HourlySeries(
        data=data,
        latitude=float(loc["latitude"]),
        longitude=float(loc["longitude"]),
        elevation_m=float(loc["elevation"]),
        radiation_db=str(horizontal["inputs"]["meteo_data"]["radiation_db"]),
    )


def load_series(horizontal_path: Path, two_axis_path: Path) -> HourlySeries:
    return parse_series(
        json.loads(Path(horizontal_path).read_text(encoding="utf-8")),
        json.loads(Path(two_axis_path).read_text(encoding="utf-8")),
    )
