"""M10: kaynaklı hasar modeli; katkısız referans HDPE'nin gevrekleşme süresi
(Utrecht yerleşimleri) ve Florida 2016 bağımsız doğrulaması (K-026..K-028).

Kullanım:
    python -m pantarhei.reproduce_damage [--raw data/raw]
        [--out decisions/evidence/damage.json]

Zincir (M8 motoru, `exposure.py`, yüzey elemanı başına):
    hava → yüz UV-A (315–400) doğrudan/difüz → SPECTRL2 bant oranı →
    295–400 nm UV → yüzey sıcaklığı → r = I^p·Arrhenius → D = Σr/Q.

Utrecht: M8'in iki konumu ve M7 en az / en çok yerleşimi; yüz başına
(eleman ortalamalı hız ve en hızlı eleman), kutunun ilk gevrekleşen yüzü,
başlangıç ayına göre süre (sonuç aylar mertebesinde olduğu için mevsim
önemli), bant (Ea ± sd × p ± sd × Q min/gm/maks), parçalı sıcaklık modeli,
30–50 °C dışı hasar payı, ozon/aerosol duyarlılığı.

Florida: Homestead yakını, PVGIS-ERA5 2016 saatlik (ışınım, T2m, rüzgâr);
nem, uzun dalga ve basınç aynı noktanın PVGIS TMY'sinden (ay-gün-saat).
Panel engelsiz, güneye bakan, eğim 5° (ana; kullanıcı seçimi), 0° ve 45°
bant. Başlangıç 3 Ağustos 2016 yerel gece yarısı (EDT). Kabul (K-028):
tahmin / gözlem (1512 h) ∈ [0,67; 1,5]. Ek kontroller: modelin 295–385 nm
dozu ölçülen 56,7 (1512 h) ve 79 MJ/m² (3 Ağu – 25 Eki) ile; model panel
sıcaklığı makalenin istatistikleriyle.

pvlib gerekir (SPECTRL2). Çıktı deterministiktir.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from pantarhei import fetch
from pantarhei.config import FLORIDA_LAT, FLORIDA_LON, MAP_WINDOW_KEY, SITES
from pantarhei.damage import (
    DEFAULT_MATERIAL,
    DamageMaterial,
    criterion_dose,
    criterion_doses,
    cyclic_failure_time_h,
    damage_rate,
    failure_time_h,
    load_material,
    outside_range_share,
    piecewise_damage_rate,
    segment_activation_kj_mol,
)
from pantarhei.diffuse import extraterrestrial_normal_w_m2
from pantarhei.exposure import PointGeometry, Weather, point_fields, weather_from_tmy
from pantarhei.irradiance import TMY_OFFSET_MINUTES, cos_incidence
from pantarhei.loaders import pvgis
from pantarhei.loaders.ahn import load_raster
from pantarhei.paths import ensure_repo_root, input_evidence
from pantarhei.placement import Placement
from pantarhei.reproduce_climate import MAP_HALF_SIZE_M, placement_geometries, site_geometries
from pantarhei.sites import site_window_inputs
from pantarhei.solar import solar_position, tmy_solar_position
from pantarhei.surface_temp import ThermalParams, faiman_temp_c, sapm_temp_c
from pantarhei.spectral import AOD500, OZONE_ATM_CM, UVA_BAND_NM, convert_band, spectrl2_band_ratios

HOURS_PER_YEAR = 8760.0
FLORIDA_TILTS_DEG = (5.0, 0.0, 45.0)  # ilk = ana (kullanıcı seçimi, M10)
# Panel ısıl modeli: ilk = ana. "fitted_alpha": etkin α, makalenin panel sıcaklığı
# istatistiklerine uydurulur (sıcaklık ölçülmüş bir girdidir; gevrekleşme süresi
# uydurmaya girmez). "utrecht_alpha": yeşil PE kutu varsayımı (K-011, α = 0,80).
FLORIDA_THERMAL = ("fitted_alpha", "utrecht_alpha")
UTRECHT_ALPHA = 0.80
ALPHA_GRID = np.round(np.arange(0.05, 0.951, 0.01), 2)
SPECTRAL_VARIANTS = {"ozone_0.27": (0.27, AOD500), "ozone_0.35": (0.35, AOD500), "aod_0.05": (OZONE_ATM_CM, 0.05), "aod_0.3": (OZONE_ATM_CM, 0.3)}
# K-030: sıcaklık modeli bandı. İlk = ana (enerji dengesi, K-024 4A); ampirik
# PV modül modelleri yalnız bant için (uydurma yok).
TEMP_MODELS = ("energy_balance", "faiman", "sapm")
MONTH_NAMES = ("Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara")


def _r(v: float, nd: int = 1) -> float:
    return float(round(float(v), nd))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --- Yüz alanları: 295–400 nm UV ve sıcaklık (nokta × saat) ------------------

def empirical_temps(shortwave: np.ndarray, w: Weather) -> dict[str, np.ndarray]:
    """K-030: aynı yüz kısa dalga ışınımından Faiman ve SAPM sıcaklığı (nokta × saat)."""
    ta, ws = w.temp_air_c[None, :], w.wind_speed_m_s[None, :]
    return {"faiman": faiman_temp_c(shortwave, ta, ws), "sapm": sapm_temp_c(shortwave, ta, ws)}


def source_band_fields_all(g: PointGeometry, w: Weather, uv, ratios, thermal: ThermalParams = ThermalParams()):
    """(I_kaynak, {model: T_yüzey}, I_315–400); modeller `TEMP_MODELS`."""
    f = point_fields(g, w, uv, thermal)
    uv_beam = uv.beam_ratio * f.beam
    uv_diff = f.uv - uv_beam
    temps = {"energy_balance": f.temp_c, **empirical_temps(f.shortwave, w)}
    return convert_band(uv_beam, uv_diff, ratios), temps, f.uv


def band_combos(mat: DamageMaterial):
    """Ea ± sd × p ± sd × Q {min, gm, maks}: 27 birleşim."""
    eas = (mat.ea_kj_mol - mat.ea_sd_kj_mol, mat.ea_kj_mol, mat.ea_kj_mol + mat.ea_sd_kj_mol)
    ps = (mat.p - mat.p_sd, mat.p, mat.p + mat.p_sd)
    return list(itertools.product(eas, ps, ("min", "gmean", "max")))


def face_result(mat: DamageMaterial, i_src: np.ndarray, temp: np.ndarray, month_starts: list[int]) -> tuple[dict, dict]:
    """Bir yüzün sonucu; yanında kutu birleşimi için ham hız dizileri."""
    q = criterion_dose(mat)
    rate = damage_rate(i_src, temp, mat.ea_kj_mol, mat.p)  # (n, H)
    annual = np.sum(rate, axis=1)  # (n,)
    mean_series = rate.mean(axis=0)
    years = q / annual.mean()
    band = []
    for ea, p, which in band_combos(mat):
        r = damage_rate(i_src, temp, ea, p).sum(axis=1).mean()
        band.append(criterion_dose(mat, ea, p, which) / r)
    pw = piecewise_damage_rate(i_src, temp, mat).sum(axis=1).mean()
    share = outside_range_share(rate, temp, *mat.lab_temp_range_c)
    by_month = [[MONTH_NAMES[m], _r(cyclic_failure_time_h(mean_series, q, s) / 24.0, 0)] for m, s in enumerate(month_starts)]
    out = {
        "n_elements": int(rate.shape[0]),
        "uv_295_400_kwh_m2": _r(np.mean(np.sum(i_src, axis=1)) / 1000.0, 2),
        "uv_295_400_mj_m2": _r(np.mean(np.sum(i_src, axis=1)) * 3600e-6, 1),
        "years": _r(years, 3),
        "days": _r(years * 365.0, 0),
        "years_band": [_r(min(band), 3), _r(max(band), 3)],
        "years_fastest_element": _r(q / annual.max(), 3),
        "years_slowest_element": _r(q / annual.min(), 3),
        "years_piecewise": _r(1.0 / pw, 3),
        "damage_share_below_30c_pct": _r(100 * share["below"], 1),
        "damage_share_above_50c_pct": _r(100 * share["above"], 1),
        "days_by_start_month": by_month,
    }
    raw = {"rate_mean": annual.mean(), "band_rates": None, "mean_series": mean_series}
    return out, raw


def temp_model_block(mat: DamageMaterial, fields: dict, area: dict) -> tuple[dict, dict]:
    """K-030: her sıcaklık modeliyle ilk gevrekleşen yüz ve alan ortalamalı süre (ana Ea, p, Q)."""
    q = criterion_dose(mat)
    a_tot = sum(area.values())
    out, mean_rates = {}, {}
    for m in TEMP_MODELS:
        rates = {k: float(damage_rate(i, t[m], mat.ea_kj_mol, mat.p).sum(axis=1).mean()) for k, (i, t) in fields.items()}
        first = max(rates, key=rates.get)
        mean_rates[m] = sum(area[k] * rates[k] for k in rates) / a_tot
        i, t = fields[first]
        share = outside_range_share(damage_rate(i, t[m], mat.ea_kj_mol, mat.p), t[m], *mat.lab_temp_range_c)
        out[m] = {
            "first_face": first,
            "first_face_years": _r(q / rates[first], 3),
            "first_face_days": _r(365.0 * q / rates[first], 0),
            "area_mean_years": _r(q / mean_rates[m], 3),
            "first_face_temp_max_c": _r(float(np.mean(np.max(t[m], axis=1)))),
            "first_face_damage_share_above_50c_pct": _r(100 * share["above"], 1),
            "first_face_damage_share_below_30c_pct": _r(100 * share["below"], 1),
        }
    yrs = [v["first_face_years"] for v in out.values()]
    out["first_face_years_band"] = [min(yrs), max(yrs)]
    am = [v["area_mean_years"] for v in out.values() if isinstance(v, dict)]
    out["area_mean_years_band"] = [min(am), max(am)]
    return out, mean_rates


def placement_block(mat, geo: dict, w: Weather, uv, ratios, month_starts) -> tuple[dict, dict]:
    faces, raws, uv_src = {}, {}, {}
    area = {}
    fields = {}
    for k, g in geo.items():
        i_src, temps, _ = source_band_fields_all(g, w, uv, ratios)
        temp = temps["energy_balance"]
        faces[k], raws[k] = face_result(mat, i_src, temp, month_starts)
        uv_src[k] = (i_src, temp)
        fields[k] = (i_src, temps)
        area[k] = g.area_m2
    tm, tm_rates = temp_model_block(mat, fields, area)
    first = min(faces, key=lambda k: faces[k]["years"])
    # Alan ortalamalı hız: kutunun "ortalama" yüzeyi (göreceli karşılaştırma için).
    a_tot = sum(area.values())
    q = criterion_dose(mat)
    mean_rate = sum(area[k] * raws[k]["rate_mean"] for k in faces) / a_tot
    box = {
        "first_face": first,
        "first_face_years": faces[first]["years"],
        "first_face_years_band": faces[first]["years_band"],
        "area_mean_years": _r(q / mean_rate, 3),
    }
    return {"faces": faces, "box": box, "temperature_models": tm}, {
        "uv_src": uv_src, "mean_rate": mean_rate, "face_rates": {k: raws[k]["rate_mean"] for k in faces}, "temp_model_mean_rates": tm_rates,
    }


def ratio_summary(ratios, uv_series_w_m2: np.ndarray) -> dict:
    """UV ağırlıklı yıllık bant oranı (doğrudan ve difüz)."""
    w = np.asarray(uv_series_w_m2, dtype=float)
    return {"beam_weighted": _r(np.sum(ratios.beam * w) / np.sum(w), 4), "diffuse_weighted": _r(np.sum(ratios.diffuse * w) / np.sum(w), 4)}


# --- Florida -------------------------------------------------------------------

def florida_weather(raw: Path) -> tuple[Weather, pd.DataFrame, dict]:
    series = pvgis.load_series(fetch.florida_series_path(raw, "horizontal"), fetch.florida_series_path(raw, "two_axis"))
    tmy = pvgis.load_tmy(fetch.florida_tmy_path(raw))
    d = series.data
    times = d.index  # hh:30, saatin temsil anı
    sun = solar_position(times, FLORIDA_LAT, FLORIDA_LON)
    # TMY: damga hh:00 + 30 dk = aynı saat. Ay-gün-saat eşlemesi; 29 Şubat → 28 Şubat.
    t = tmy.data
    tkey = pd.MultiIndex.from_arrays([t.index.month, t.index.day, t.index.hour])
    lut = pd.DataFrame(t[["rel_humidity_pct", "lw_down_w_m2", "pressure_pa"]].to_numpy(), index=tkey, columns=["rh", "lw", "sp"])
    day = np.where((times.month == 2) & (times.day == 29), 28, times.day)
    fill = lut.reindex(pd.MultiIndex.from_arrays([times.month, day, times.hour])).to_numpy()
    if np.isnan(fill).any():
        raise ValueError("TMY eşlemesinde eksik saat")
    w = Weather(
        dni_w_m2=d["dni_w_m2"].to_numpy(float),
        dhi_w_m2=d["dhi_w_m2"].to_numpy(float),
        ghi_w_m2=d["ghi_w_m2"].to_numpy(float),
        temp_air_c=d["temp_air_c"].to_numpy(float),
        wind_speed_m_s=d["wind_speed_m_s"].to_numpy(float),
        rel_humidity_pct=fill[:, 0],
        lw_down_w_m2=fill[:, 1],
        elevation_deg=np.asarray(sun.apparent_elevation_deg, dtype=float),
        azimuth_deg=np.asarray(sun.azimuth_deg, dtype=float),
        dni_extra_w_m2=extraterrestrial_normal_w_m2(times),
    )
    h_up = d["sun_height_deg"].to_numpy() > 5
    info = {
        "series_hours": int(len(d)),
        "radiation_db": series.radiation_db,
        "series_location": [series.latitude, series.longitude, series.elevation_m],
        "tmy_radiation_db": tmy.radiation_db,
        "sun_height_vs_pvgis_h_sun_deg": {
            "mean": _r(np.mean(sun.elevation_deg[h_up] - d["sun_height_deg"].to_numpy()[h_up]), 3),
            "max_abs": _r(np.max(np.abs(sun.elevation_deg[h_up] - d["sun_height_deg"].to_numpy()[h_up])), 3),
        },
        "missing": {k: int(v) for k, v in d.isna().sum().items()},
    }
    return w, pd.DataFrame({"sp": fill[:, 2]}, index=times), info


def panel_geometry(w: Weather, tilt_deg: float) -> PointGeometry:
    """Engelsiz, güneye bakan panel; tek eleman. F_gök = (1 + cos β)/2."""
    b = np.radians(tilt_deg)
    normal = (0.0, -float(np.sin(b)), float(np.cos(b)))
    cos_t = cos_incidence(np.array(normal), w.elevation_deg, w.azimuth_deg)
    beam = np.where(w.elevation_deg > 0, w.dni_w_m2 * np.maximum(cos_t, 0.0), 0.0)
    h = beam.size
    return PointGeometry("panel", normal, 1.0, np.zeros((1, 3)), np.array([(1 + np.cos(b)) / 2]), np.ones((1, h)), beam, cos_t, 0, 0)


def panel_temp_stats(temp_c: np.ndarray) -> tuple[float, dict[str, float]]:
    return float(np.mean(temp_c)), {k: float(100 * np.mean(temp_c > float(k))) for k in ("30", "40", "50")}


def fit_panel_absorptance(g: PointGeometry, w: Weather, uv, period: slice, outdoor: dict) -> tuple[float, float]:
    """Etkin α (ızgara 0,05–0,95, 0,01): ölçülen ortalama (°C) ve %30/40/50 °C üstü süre
    (yüzde puan) ile model arasındaki farkların karesel ortalamasını en aza indirir.

    En yüksek sıcaklık (tek saatlik uç değer) uydurmaya girmez, kontrol olarak raporlanır.
    Etkin α; numune α'sını, panel arka yüz koşulunu ve h_c hatasını birlikte taşır.
    """
    meas_mean = float(outdoor["panel_temp_mean_c"])
    meas_above = {k: float(v) for k, v in outdoor["panel_time_above_pct"].items()}
    best = (float("inf"), float("nan"))
    for a in ALPHA_GRID:
        t = point_fields(g, w, uv, replace(ThermalParams(), absorptance=float(a))).temp_c[0][period]
        m, above = panel_temp_stats(t)
        err = [m - meas_mean] + [above[k] - meas_above[k] for k in meas_above]
        rms = float(np.sqrt(np.mean(np.square(err))))
        if rms < best[0]:
            best = (rms, float(a))
    return best[1], best[0]


def florida_block(mat: DamageMaterial, raw: Path) -> dict:
    w, extra, info = florida_weather(raw)
    o = mat.outdoor
    start_utc = pd.Timestamp(o["start_local"], tz="UTC") - pd.Timedelta(hours=o["utc_offset_h"])
    end_utc = pd.Timestamp(o["end_local"], tz="UTC") - pd.Timedelta(hours=o["utc_offset_h"])
    hour_start = extra.index - pd.Timedelta(minutes=30)
    i0 = int(np.searchsorted(hour_start, start_utc))
    i_end = int(np.searchsorted(hour_start, end_utc))
    obs_h = float(o["time_to_failure_h"])
    uv = w.uv()
    band_src = tuple(mat.band_nm)
    band_meas = tuple(o["dose_band_nm"])
    ratios = spectrl2_band_ratios(extra.index, w.elevation_deg, extra["sp"].to_numpy(), w.temp_air_c, w.rel_humidity_pct, (band_src, band_meas))
    q = criterion_dose(mat)
    lo, hi = o["acceptance_ratio"]
    out: dict = {"weather": info, "start_utc": str(start_utc), "start_index": i0, "observed_h": obs_h, "acceptance_ratio": [lo, hi], "runs": {}, "summary": {}}
    for (thermal_key, tilt) in itertools.product(FLORIDA_THERMAL, FLORIDA_TILTS_DEG):
        g = panel_geometry(w, tilt)
        if thermal_key == "fitted_alpha":
            alpha, fit_err = fit_panel_absorptance(g, w, uv, slice(i0, i_end), o)
        else:
            alpha, fit_err = UTRECHT_ALPHA, None
        f = point_fields(g, w, uv, replace(ThermalParams(), absorptance=alpha))
        uv_beam = uv.beam_ratio * f.beam
        uv_diff = f.uv - uv_beam
        i_src = convert_band(uv_beam, uv_diff, ratios[band_src])[0]
        i_meas = convert_band(uv_beam, uv_diff, ratios[band_meas])[0]
        temp = f.temp_c[0]
        seg = slice(i0, None)
        rate = damage_rate(i_src, temp, mat.ea_kj_mol, mat.p)[seg]
        pred = failure_time_h(rate, q)
        band = []
        for ea, p, which in band_combos(mat):
            band.append(failure_time_h(damage_rate(i_src, temp, ea, p)[seg], criterion_dose(mat, ea, p, which)))
        pw = failure_time_h(piecewise_damage_rate(i_src, temp, mat)[seg], 1.0)
        n_obs = int(obs_h)
        t_exp = temp[i0:i_end]
        share = outside_range_share(rate[: int(np.ceil(pred))], temp[seg][: int(np.ceil(pred))], *mat.lab_temp_range_c)
        mj = lambda a: float(np.sum(a) * 3600e-6)  # noqa: E731
        blk = {
            "absorptance": alpha,
            "fit_rms": None if fit_err is None else _r(fit_err, 2),
            "predicted_h": _r(pred, 0),
            "ratio": _r(pred / obs_h, 3),
            "pass": bool(lo <= pred / obs_h <= hi),
            "predicted_h_band": [_r(min(band), 0), _r(max(band), 0)],
            "ratio_band": [_r(min(band) / obs_h, 3), _r(max(band) / obs_h, 3)],
            "predicted_h_piecewise": _r(pw, 0),
            "ratio_piecewise": _r(pw / obs_h, 3),
            "damage_share_below_30c_pct": _r(100 * share["below"], 1),
            "damage_share_above_50c_pct": _r(100 * share["above"], 1),
            "uv_check": {
                "model_295_385_mj_m2_first_1512h": _r(mj(i_meas[i0:i0 + n_obs]), 1),
                "measured_295_385_mj_m2_first_1512h": o["dose_at_failure_mj_m2"],
                "model_295_385_mj_m2_full_period": _r(mj(i_meas[i0:i_end]), 1),
                "measured_295_385_mj_m2_full_period": o["dose_total_mj_m2"],
                "full_period_h": i_end - i0,
                "model_295_400_mj_m2_first_1512h": _r(mj(i_src[i0:i0 + n_obs]), 1),
                "model_315_400_mj_m2_first_1512h": _r(mj(f.uv[0][i0:i0 + n_obs]), 1),
                "model_max_295_400_w_m2": _r(np.max(i_src[i0:i_end]), 1),
            },
            "temperature_check": {
                "model_mean_c": _r(np.mean(t_exp)),
                "model_min_c": _r(np.min(t_exp)),
                "model_max_c": _r(np.max(t_exp)),
                "model_time_above_pct": {str(k): _r(100 * np.mean(t_exp > k)) for k in (30, 40, 50)},
                "measured_mean_c": o["panel_temp_mean_c"],
                "measured_min_c": o["panel_temp_min_c"],
                "measured_max_c": o["panel_temp_max_c"],
                "measured_time_above_pct": o["panel_time_above_pct"],
                "air_mean_c": _r(np.mean(w.temp_air_c[i0:i_end])),
            },
        }
        out["runs"].setdefault(thermal_key, {})[f"{tilt:g}"] = blk
        if thermal_key == FLORIDA_THERMAL[0] and tilt == FLORIDA_TILTS_DEG[0]:
            n = int(obs_h)
            out["measured_dose_in_source_band_mj_m2"] = _r(
                o["dose_at_failure_mj_m2"] * float(np.sum(i_src[i0:i0 + n])) / float(np.sum(i_meas[i0:i0 + n])), 1
            )
    # K-030: ampirik sıcaklık modelleri, ana eğim, uydurma yok (enerji dengesinin α'sına bağlı değil).
    g = panel_geometry(w, FLORIDA_TILTS_DEG[0])
    f = point_fields(g, w, uv)
    uv_beam = uv.beam_ratio * f.beam
    i_src = convert_band(uv_beam, f.uv - uv_beam, ratios[band_src])[0]
    emp = {}
    for m, temp in empirical_temps(f.shortwave, w).items():
        temp = temp[0]
        pred = failure_time_h(damage_rate(i_src, temp, mat.ea_kj_mol, mat.p)[i0:], q)
        t_exp = temp[i0:i_end]
        emp[m] = {
            "predicted_h": _r(pred, 0),
            "ratio": _r(pred / obs_h, 3),
            "pass": bool(lo <= pred / obs_h <= hi),
            "model_mean_c": _r(np.mean(t_exp)),
            "model_max_c": _r(np.max(t_exp)),
            "model_time_above_pct": {str(k): _r(100 * np.mean(t_exp > k)) for k in (30, 40, 50)},
        }
    out["empirical_temp_models"] = {"tilt_deg": FLORIDA_TILTS_DEG[0], **emp}
    for tk, runs in out["runs"].items():
        main = runs[f"{FLORIDA_TILTS_DEG[0]:g}"]
        out["summary"][tk] = {
            "tilt_deg": FLORIDA_TILTS_DEG[0],
            "ratio": main["ratio"],
            "ratio_band": main["ratio_band"],
            "pass": main["pass"],
            "tilt_band_ratio": [min(b["ratio"] for b in runs.values()), max(b["ratio"] for b in runs.values())],
        }
    out["main"] = {"thermal": FLORIDA_THERMAL[0], **out["summary"][FLORIDA_THERMAL[0]]}
    return out


# --- Ana -----------------------------------------------------------------------

def month_start_hours(index: pd.DatetimeIndex) -> list[int]:
    """TMY satırlarında her ayın ilk saatinin konumu (satırlar ay-gün-saat sıralı)."""
    return [int(np.flatnonzero(index.month == m)[0]) for m in range(1, 13)]


def main(argv: list[str] | None = None) -> None:
    ensure_repo_root()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw", type=Path, default=Path("data/raw"))
    parser.add_argument("--material", type=Path, default=DEFAULT_MATERIAL)
    parser.add_argument("--out", type=Path, default=Path("decisions/evidence/damage.json"))
    args = parser.parse_args(argv)
    t_start = time.perf_counter()
    mat = load_material(args.material)

    tmy_path = args.raw / "pvgis_tmy_usehorizon0.json"
    data = pvgis.load_tmy(tmy_path).data
    starts = month_start_hours(data.index)

    def w_of(lat: float, lon: float) -> Weather:
        return weather_from_tmy(data, tmy_solar_position(data.index, lat, lon, TMY_OFFSET_MINUTES))

    def ratios_for(w: Weather, ozone=OZONE_ATM_CM, aod=AOD500):
        sun_times = data.index + pd.Timedelta(minutes=TMY_OFFSET_MINUTES)
        return spectrl2_band_ratios(sun_times, w.elevation_deg, data["pressure_pa"].to_numpy(float), w.temp_air_c, w.rel_humidity_pct, (tuple(mat.band_nm),), ozone, aod)[tuple(mat.band_nm)]

    geos, weathers = {}, {}
    for key in ("acik", "golgeli"):
        t0 = time.perf_counter()
        geo, w, _ = site_geometries(args.raw, key, w_of)
        geos[key], weathers[key] = geo, w
        print(f"{key}: geometri {time.perf_counter() - t0:.1f} s")
    m7 = json.loads(Path("decisions/evidence/placement.json").read_text(encoding="utf-8"))["summary"]
    mdsm = load_raster(fetch.ahn_path(args.raw, MAP_WINDOW_KEY, "dsm_05m", MAP_HALF_SIZE_M))
    mdtm = load_raster(fetch.ahn_path(args.raw, MAP_WINDOW_KEY, "dtm_05m", MAP_HALF_SIZE_M))
    lat = sum(v.lat for v in SITES.values()) / len(SITES)
    lon = sum(v.lon for v in SITES.values()) / len(SITES)
    w_map = w_of(lat, lon)
    for key, src in (("m7_en_az", "best"), ("m7_en_cok", "worst")):
        t0 = time.perf_counter()
        p = Placement(float(m7[src]["x"]), float(m7[src]["y"]), float(m7[src]["yaw_deg"]))
        geos[key], _ = placement_geometries(mdsm, mdtm, p, w_map)
        weathers[key] = w_map
        print(f"{key}: geometri {time.perf_counter() - t0:.1f} s")

    results, raws = {}, {}
    ratio_cache = {}
    for key, geo in geos.items():
        w = weathers[key]
        if id(w) not in ratio_cache:
            ratio_cache[id(w)] = ratios_for(w)
        ratios = ratio_cache[id(w)]
        results[key], raws[key] = placement_block(mat, geo, w, w.uv(), ratios, starts)
        print(key, results[key]["box"])

    # Konumlar arası: süre oranı (= hız oranının tersi), Q ve bandın büyük kısmı sadeleşir.
    def rel(a: str, b: str) -> dict:
        ra, rb = raws[a], raws[b]
        out = {f: _r(ra["face_rates"][f] / rb["face_rates"][f], 3) for f in ra["face_rates"]}
        out["area_mean"] = _r(ra["mean_rate"] / rb["mean_rate"], 3)
        out["area_mean_by_temp_model"] = {m: _r(ra["temp_model_mean_rates"][m] / rb["temp_model_mean_rates"][m], 3) for m in TEMP_MODELS}
        return out

    relative = {
        "golgeli_vs_acik_time_ratio": rel("acik", "golgeli"),
        "m7_en_az_vs_en_cok_time_ratio": rel("m7_en_cok", "m7_en_az"),
    }

    # Spektral duyarlılık: iki konum, kutunun ilk gevrekleşen yüzü ve alan ortalaması.
    spec = {}
    for name, (oz, aod) in SPECTRAL_VARIANTS.items():
        blk = {}
        for key in ("acik", "golgeli"):
            w = weathers[key]
            r = ratios_for(w, oz, aod)
            res, _ = placement_block(mat, geos[key], w, w.uv(), r, starts)
            blk[key] = res["box"]
        spec[name] = blk
        print("spektral", name, blk)

    w = weathers["acik"]
    uv = w.uv()
    r_main = ratio_cache[id(w)]
    florida = florida_block(mat, args.raw)
    print("florida", florida["summary"])

    evidence = {
        "milestone": "M10",
        "decisions": ["K-033", "K-026", "K-027", "K-028", "K-029", "K-030", "K-024", "K-019", "K-002"],
        "material": {
            "key": mat.key,
            "label": mat.label,
            "criterion": mat.criterion,
            "source": mat.source,
            "ea_kj_mol": [mat.ea_kj_mol, mat.ea_sd_kj_mol],
            "p": [mat.p, mat.p_sd],
            "band_nm": list(mat.band_nm),
            "lab_irradiance_w_m2": [_r(pt.irradiance_w_m2, 2) for pt in mat.lab],
            "criterion_dose_q_by_lab_point": {f"{pt.temp_c:g}C": _r(q, 0) for pt, q in zip(mat.lab, criterion_doses(mat))},
            "criterion_dose_q_gmean": _r(criterion_dose(mat), 0),
            "q_unit": "(W/m2)^p h, T_ref 30 C",
            "piecewise_segment_ea_kj_mol": [_r(v, 1) for v in segment_activation_kj_mol(mat)],
        },
        "inputs": {
            "tmy": tmy_path.name,
            "tmy_sha256": _sha(tmy_path),
            **site_window_inputs(args.raw),
            "material_file": str(args.material),
            "material_sha256": _sha(args.material),
            "spectrl2": {"ozone_atm_cm": OZONE_ATM_CM, "aod500": AOD500, "uva_band_nm": list(UVA_BAND_NM), "note": "295 nm -> 300 nm (SPECTRL2 grid start)"},
            "florida_tilts_deg": list(FLORIDA_TILTS_DEG),
            "florida_series_horizontal_sha256": _sha(fetch.florida_series_path(args.raw, "horizontal")),
            "florida_series_two_axis_sha256": _sha(fetch.florida_series_path(args.raw, "two_axis")),
            "florida_tmy_sha256": _sha(fetch.florida_tmy_path(args.raw)),
            "input_evidence_sha256": input_evidence(Path("decisions/evidence/placement.json")),
        },
        "band_ratio_utrecht_295_400_over_315_400": ratio_summary(r_main, uv.global_h_w_m2),
        "results": results,
        "relative": relative,
        "spectral_sensitivity": spec,
        "florida": florida,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(evidence, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"-> {args.out}  ({time.perf_counter() - t_start:.0f} s)")


if __name__ == "__main__":
    main()
