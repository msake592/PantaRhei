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
    params = {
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
