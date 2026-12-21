"""M11: gelecek iklim için TMY morphing (Belcher ve ark. 2005), KNMI'23 deltaları (K-031).

Bugünkü saatlik TMY'nin yapısı (gün içi seyir, bulutlu/açık gün sırası)
korunur; yalnız mevsim ortalamaları KNMI'23 temel rakamlarına göre kaydırılır:

- Sıcaklık (°C): kaydırma T' = T + ΔT(t) (ana). Duyarlılık: kaydırma + germe,
  T' = T + ΔT(t) + a(t)·(T − T̄_gün), a = (ΔTmaks − ΔTmin) / DTR_TMY.
- Işınım (W/m²): DNI ve DHI aynı oranla k(t) çarpılır (GHI = k·GHI). Açık gök
  sınırı: k·GHI > maks(GHI_açık, GHI) olan saatlerde k, sınıra düşürülür;
  kesilen saatler ve kaybolan enerji raporlanır. Gece (0) 0 kalır.
- Bağıl nem (%): kaydırma RH' = RH + ΔRH(t), [1, 100] aralığına kesilir.
- Uzun dalga (W/m²): gök salıcılığı sabit, L' = L·(T'_K / T_K)⁴.
- Rüzgâr ve basınç değişmez.

Mevsimden saate: dört mevsim değeri (DJF, MAM, JJA, SON) yumuşak bir yıllık
harmonik eğriye (1, cos ω, sin ω, cos 2ω; ω = 2π·gün/365) oturtulur. Eğri,
TMY saatlerinin mevsim ortalamaları tablo değerine *tam* eşit olacak şekilde
çözülür (4×4 doğrusal sistem). Işınımda ortalama GHI ağırlıklıdır, yani
mevsimin enerjisi hedef oranla değişir. Basamak fonksiyonunun mevsim
sınırlarındaki yapay sıçraması böylece olmaz.

Sınırlar: aşırı olayların sıklığı değişmez (TMY'nin günleri aynı); deltalar
ülke ortalaması; TMY'nin yılları 1991–2020 referansıyla birebir örtüşmez
(taban farkı düzeltilmez).
"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd

from pantarhei.exposure import PointGeometry, Weather

DEFAULT_SCENARIOS = Path("configs/climate/knmi23_key_figures.toml")
SEASON_MONTHS = ((12, 1, 2), (3, 4, 5), (6, 7, 8), (9, 10, 11))
VARIABLES = ("temp_mean_c", "temp_max_c", "temp_min_c", "solar_w_m2", "rel_humidity_pct", "wind_speed_m_s")
RH_LIMITS_PCT = (1.0, 100.0)
_CUM_DAYS = np.cumsum([0, 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30])


@dataclass(frozen=True)
class ScenarioSet:
    source: str
    scenarios: tuple[str, ...]
    horizons: tuple[str, ...]
    reference: dict[str, tuple[float, ...]]
    reference_year: dict[str, float]
    delta: dict[tuple[str, str], dict[str, tuple[float, ...]]]  # (ufuk, senaryo) -> değişken -> 4 mevsim
    delta_year: dict[tuple[str, str], dict[str, float]]

    def keys(self) -> list[tuple[str, str]]:
        return [(h, s) for h in self.horizons for s in self.scenarios]


def load_scenarios(path: Path = DEFAULT_SCENARIOS) -> ScenarioSet:
    d = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    ref = {k: tuple(float(v) for v in d["reference"][k]) for k in VARIABLES}
    delta, year = {}, {}
    for h in d["horizons"]:
        for s in d["scenarios"]:
            blk = d["delta"][h][s]
            delta[(h, s)] = {k: tuple(float(v) for v in blk[k]) for k in VARIABLES}
            year[(h, s)] = {k: float(v) for k, v in blk["year"].items()}
    for v in list(ref.values()) + [x for dd in delta.values() for x in dd.values()]:
        if len(v) != 4:
            raise ValueError("her değişken için 4 mevsim değeri gerekir")
    return ScenarioSet(
        d["source"], tuple(d["scenarios"]), tuple(d["horizons"]), ref,
        {k: float(v) for k, v in d["reference"]["year"].items()}, delta, year,
    )


# --- Zaman: yılın günü ve mevsim -------------------------------------------------

def day_of_year(times: pd.DatetimeIndex, offset_minutes: float = 30.0) -> np.ndarray:
    """Artık olmayan takvimde kesirli gün [0, 365). TMY satırları farklı yıllardan
    geldiği için gerçek yıl kullanılmaz; 29 Şubat 28 Şubat sayılır."""
    t = times + pd.Timedelta(minutes=offset_minutes)
    day = np.minimum(t.day.to_numpy(), np.where(t.month.to_numpy() == 2, 28, 31))
    return _CUM_DAYS[t.month.to_numpy() - 1] + (day - 1) + (t.hour.to_numpy() + t.minute.to_numpy() / 60.0) / 24.0


def season_index(times: pd.DatetimeIndex, offset_minutes: float = 30.0) -> np.ndarray:
    m = (times + pd.Timedelta(minutes=offset_minutes)).month.to_numpy()
    out = np.empty(m.size, dtype=int)
    for i, months in enumerate(SEASON_MONTHS):
        out[np.isin(m, months)] = i
    return out


def _basis(doy: np.ndarray) -> np.ndarray:
    w = 2.0 * np.pi * np.asarray(doy, dtype=float) / 365.0
    return np.stack([np.ones_like(w), np.cos(w), np.sin(w), np.cos(2 * w)], axis=1)


def seasonal_curve(values, doy: np.ndarray, season: np.ndarray, weights: np.ndarray | None = None) -> np.ndarray:
    """Dört mevsim değerini yumuşak yıllık eğriye çevirir; her mevsimde (ağırlıklı)
    ortalama tam olarak tablo değeridir. Ağırlık toplamı sıfır olan mevsim (örn.
    gece saatleri) için ağırlıksız ortalama kullanılır."""
    b = _basis(doy)
    wts = np.ones(doy.size) if weights is None else np.nan_to_num(np.asarray(weights, dtype=float))
    a = np.empty((4, 4))
    for s in range(4):
        m = season == s
        if not m.any():
            raise ValueError(f"mevsim {s} için saat yok")
        ws = wts[m] if wts[m].sum() > 0 else np.ones(m.sum())
        a[s] = (b[m] * ws[:, None]).sum(axis=0) / ws.sum()
    coef = np.linalg.solve(a, np.asarray(values, dtype=float))
    return b @ coef


# --- Morphing ---------------------------------------------------------------------

@dataclass(frozen=True)
class MorphInfo:
    clipped_hours: int
    clipped_energy_kwh_m2: float  # hedef ışınımdan kesilen (yatay, yıllık)
    target_solar_ratio: tuple[float, ...]  # mevsim başına hedef GHI oranı
    achieved_solar_ratio: tuple[float, ...]  # kesmeden sonra gerçekleşen
    achieved_temp_delta_c: tuple[float, ...]
    achieved_rh_delta_pct: tuple[float, ...]
    rh_clipped_hours: int
    stretch_factor_range: tuple[float, float] | None


def daily_range_by_season(temp_air_c: np.ndarray, times: pd.DatetimeIndex, season: np.ndarray) -> np.ndarray:
    """TMY'nin mevsim başına ortalama günlük sıcaklık aralığı (°C), UTC günleri."""
    s = pd.Series(temp_air_c, index=np.arange(temp_air_c.size))
    day = pd.Index(day_of_year(times, 0.0).astype(int))
    g = s.groupby(day)
    dtr = (g.max() - g.min()).reindex(day).to_numpy()
    return np.array([np.mean(dtr[season == k]) for k in range(4)])


def daily_mean(temp_air_c: np.ndarray, times: pd.DatetimeIndex) -> np.ndarray:
    day = pd.Index(day_of_year(times, 0.0).astype(int))
    return pd.Series(temp_air_c).groupby(day).transform("mean").to_numpy()


def morph_weather(
    w: Weather,
    times: pd.DatetimeIndex,
    sset: ScenarioSet,
    key: tuple[str, str],
    ghi_clear_w_m2: np.ndarray | None = None,
    stretch: bool = False,
    offset_minutes: float = 30.0,
) -> tuple[Weather, MorphInfo]:
    """Bir senaryo (ufuk, senaryo) için morph edilmiş hava. `times`: TMY damgaları
    (saat başı; `offset_minutes` saatin temsil anına kaydırır, K-015)."""
    d = sset.delta[key]
    ref = sset.reference
    doy = day_of_year(times, offset_minutes)
    season = season_index(times, offset_minutes)

    # Sıcaklık
    dt = seasonal_curve(d["temp_mean_c"], doy, season)
    temp = w.temp_air_c + dt
    stretch_range = None
    if stretch:
        dtr = daily_range_by_season(w.temp_air_c, times, season)
        amp = (np.asarray(d["temp_max_c"]) - np.asarray(d["temp_min_c"])) / dtr
        a = seasonal_curve(amp, doy, season)
        temp = temp + a * (w.temp_air_c - daily_mean(w.temp_air_c, times))
        stretch_range = (float(np.min(a)), float(np.max(a)))

    # Işınım: GHI ağırlıklı mevsim ortalaması hedef orana eşit.
    ratio = (np.asarray(ref["solar_w_m2"]) + np.asarray(d["solar_w_m2"])) / np.asarray(ref["solar_w_m2"])
    k = seasonal_curve(ratio, doy, season, weights=w.ghi_w_m2)
    clipped, lost = 0, 0.0
    if ghi_clear_w_m2 is not None:
        ghi = np.nan_to_num(w.ghi_w_m2)
        ceiling = np.maximum(np.nan_to_num(ghi_clear_w_m2), ghi)
        over = (k * ghi > ceiling) & (ghi > 0)
        k_eff = np.where(over, ceiling / np.where(ghi > 0, ghi, 1.0), k)
        clipped = int(over.sum())
        lost = float(np.sum((k - k_eff) * ghi) / 1000.0)
        k = k_eff
    dni, dhi, ghi_new = w.dni_w_m2 * k, w.dhi_w_m2 * k, w.ghi_w_m2 * k

    # Nem ve uzun dalga
    rh_raw = w.rel_humidity_pct + seasonal_curve(d["rel_humidity_pct"], doy, season)
    rh = np.clip(rh_raw, *RH_LIMITS_PCT)
    lw = w.lw_down_w_m2 * ((temp + 273.15) / (w.temp_air_c + 273.15)) ** 4

    new = replace(w, dni_w_m2=dni, dhi_w_m2=dhi, ghi_w_m2=ghi_new, temp_air_c=temp, rel_humidity_pct=rh, lw_down_w_m2=lw)

    def per_season(fn):
        return tuple(float(fn(season == s)) for s in range(4))

    g0 = np.nan_to_num(w.ghi_w_m2)
    info = MorphInfo(
        clipped_hours=clipped,
        clipped_energy_kwh_m2=lost,
        target_solar_ratio=tuple(float(v) for v in ratio),
        achieved_solar_ratio=per_season(lambda m: np.nansum(ghi_new[m]) / np.sum(g0[m])),
        achieved_temp_delta_c=per_season(lambda m: np.nanmean(temp[m] - w.temp_air_c[m])),
        achieved_rh_delta_pct=per_season(lambda m: np.nanmean(rh[m] - w.rel_humidity_pct[m])),
        rh_clipped_hours=int(np.sum(rh != rh_raw)),
        stretch_factor_range=stretch_range,
    )
    return new, info


def rescale_geometry(g: PointGeometry, w: Weather) -> PointGeometry:
    """Gölge ve SVF iklimden bağımsızdır; yalnız DNI'ya bağlı gölgesiz yüz doğrudan
    ışınımı yeniden hesaplanır. Morphing DNI'yı pozitif bir oranla çarptığı için
    DNI > 0 saat kümesi (güneşli kesrin hesaplandığı saatler) değişmez."""
    beam = np.where(w.elevation_deg > 0, w.dni_w_m2 * np.maximum(g.cos_theta, 0.0), 0.0)
    beam = np.where(np.isnan(w.dni_w_m2), np.nan, beam)
    if not np.array_equal(np.nan_to_num(beam) > 0, np.nan_to_num(g.beam_unshaded_w_m2) > 0):
        raise ValueError("doğrudan ışınımlı saat kümesi değişti; geometri yeniden hesaplanmalı")
    return replace(g, beam_unshaded_w_m2=beam)
