"""M11: iklim senaryoları; KNMI'23 deltalarıyla morph edilmiş TMY'de iki konumun
katkısız referans HDPE gevrekleşme süresi, bugünkü TMY'ye göre fark (K-031).

Kullanım:
    python -m pantarhei.reproduce_scenarios [--raw data/raw]
        [--out decisions/evidence/climate_scenarios.json]

Zincir M10 ile aynıdır (`reproduce_damage.placement_block`); yalnız hava
değişir. Gölge ve SVF geometrisi bugünkü TMY ile bir kez hesaplanır, her
senaryoda yalnız DNI'ya bağlı yüz ışınımı yeniden ölçeklenir
(`morph.rescale_geometry`). SPECTRL2 bant oranı her senaryonun sıcaklık ve
nemiyle yeniden hesaplanır.

Senaryolar: Ld, Ln, Hd, Hn × 2050, 2100 (ana: sıcaklık kaydırma); her biri
için varyantlar: sıcaklık germe (duyarlılık), yalnız sıcaklık/nem, yalnız
ışınım (etki ayrıştırması) ve açık gök sınırsız (kesilen ışınımın etkisi). Açık gök sınırı: pvlib simplified Solis
(Ineichen 2008; AOD700 = 0,1, yağışabilir su Gueymard 1994, TMY T ve RH'den).

pvlib gerekir. Çıktı deterministiktir.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from pantarhei.damage import DEFAULT_MATERIAL, load_material
from pantarhei.exposure import Weather, weather_from_tmy
from pantarhei.irradiance import TMY_OFFSET_MINUTES
from pantarhei.loaders import pvgis
from pantarhei.morph import DEFAULT_SCENARIOS, MorphInfo, ScenarioSet, load_scenarios, morph_weather, rescale_geometry, season_index
from pantarhei.paths import ensure_repo_root, input_evidence
from pantarhei.reproduce_climate import site_geometries
from pantarhei.reproduce_damage import TEMP_MODELS, month_start_hours, placement_block
from pantarhei.sites import site_window_inputs
from pantarhei.solar import tmy_solar_position
from pantarhei.spectral import AOD500, OZONE_ATM_CM, spectrl2_band_ratios

SITE_KEYS = ("acik", "golgeli")
# Ana koşuya ek varyantlar (senaryo başına): sıcaklık germe (K-031 duyarlılık),
# etki ayrıştırması (yalnız sıcaklık+nem+uzun dalga / yalnız ışınım) ve açık gök
# sınırı olmadan (kesilen ışınımın üst sınır etkisi).
VARIANTS = ("stretch", "temp_only", "solar_only", "no_clip")
TEMP_VARS = ("temp_mean_c", "temp_max_c", "temp_min_c", "rel_humidity_pct")
SOLAR_VARS = ("solar_w_m2",)
AOD700_CLEAR = 0.1  # pvlib simplified_solis varsayılanı (Ineichen 2008)


def _r(v: float, nd: int = 1) -> float:
    return float(round(float(v), nd))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def clear_sky_ghi(w: Weather, pressure_pa: np.ndarray) -> np.ndarray:
    import pvlib

    pw_cm = pvlib.atmosphere.gueymard94_pw(w.temp_air_c, w.rel_humidity_pct)
    cs = pvlib.clearsky.simplified_solis(np.maximum(w.elevation_deg, 0.0), aod700=AOD700_CLEAR, precipitable_water=pw_cm, pressure=pressure_pa)
    return np.where(w.elevation_deg > 0, np.nan_to_num(np.asarray(cs["ghi"], dtype=float)), 0.0)


def only(sset: ScenarioSet, keep: tuple[str, ...]) -> ScenarioSet:
    """Yalnız `keep` değişkenlerinin deltası kalır, diğerleri sıfırlanır."""
    delta = {k: {v: (d[v] if v in keep else (0.0, 0.0, 0.0, 0.0)) for v in d} for k, d in sset.delta.items()}
    return ScenarioSet(sset.source, sset.scenarios, sset.horizons, sset.reference, sset.reference_year, delta, sset.delta_year)


def morph_block(info: MorphInfo) -> dict:
    return {
        "clipped_hours": info.clipped_hours,
        "clipped_energy_kwh_m2": _r(info.clipped_energy_kwh_m2, 2),
        "target_solar_ratio_djf_mam_jja_son": [_r(v, 4) for v in info.target_solar_ratio],
        "achieved_solar_ratio_djf_mam_jja_son": [_r(v, 4) for v in info.achieved_solar_ratio],
        "achieved_temp_delta_c": [_r(v, 2) for v in info.achieved_temp_delta_c],
        "achieved_rh_delta_pct": [_r(v, 2) for v in info.achieved_rh_delta_pct],
        "rh_clipped_hours": info.rh_clipped_hours,
        "stretch_factor_range": None if info.stretch_factor_range is None else [_r(v, 3) for v in info.stretch_factor_range],
    }


def site_result(res: dict, raw: dict) -> dict:
    """Kutunun ilk gevrekleşen yüzü + alan ortalaması + sıcaklık modeli bandı (gün)."""
    box = res["box"]
    first = box["first_face"]
    face = res["faces"][first]
    _, temp = raw["uv_src"][first]
    tm = res["temperature_models"]
    return {
        "first_face": first,
        "first_face_days": _r(365.0 * box["first_face_years"], 0),
        "first_face_days_band": [_r(365.0 * v, 0) for v in box["first_face_years_band"]],
        "first_face_days_temp_model_band": [_r(365.0 * v, 0) for v in tm["first_face_years_band"]],
        "first_face_days_by_temp_model": {m: tm[m]["first_face_days"] for m in TEMP_MODELS},
        "area_mean_days": _r(365.0 * box["area_mean_years"], 0),
        "first_face_uv_295_400_mj_m2": face["uv_295_400_mj_m2"],
        "first_face_temp_mean_c": _r(np.mean(temp)),
        "first_face_hours_above_50c": _r(np.mean(np.sum(temp > 50.0, axis=1)), 0),
        "first_face_damage_share_above_50c_pct": face["damage_share_above_50c_pct"],
        "first_face_damage_share_above_50c_pct_by_temp_model": {m: tm[m]["first_face_damage_share_above_50c_pct"] for m in TEMP_MODELS},
        "_rate": raw["mean_rate"],
        "_rates_tm": raw["temp_model_mean_rates"],
        "_first_rate_years": box["first_face_years"],
    }


def change_pct(new: float, ref: float) -> float:
    return _r(100.0 * (new - ref) / ref, 1)


def main(argv: list[str] | None = None) -> None:
    ensure_repo_root()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw", type=Path, default=Path("data/raw"))
    parser.add_argument("--material", type=Path, default=DEFAULT_MATERIAL)
    parser.add_argument("--scenarios", type=Path, default=DEFAULT_SCENARIOS)
    parser.add_argument("--out", type=Path, default=Path("decisions/evidence/climate_scenarios.json"))
    args = parser.parse_args(argv)
    t_start = time.perf_counter()
    mat = load_material(args.material)
    sset = load_scenarios(args.scenarios)

    tmy_path = args.raw / "pvgis_tmy_usehorizon0.json"
    data = pvgis.load_tmy(tmy_path).data
    starts = month_start_hours(data.index)
    pressure = data["pressure_pa"].to_numpy(float)
    sun_times = data.index + pd.Timedelta(minutes=TMY_OFFSET_MINUTES)
    band = tuple(mat.band_nm)

    def w_of(lat: float, lon: float) -> Weather:
        return weather_from_tmy(data, tmy_solar_position(data.index, lat, lon, TMY_OFFSET_MINUTES))

    def ratios_for(w: Weather):
        return spectrl2_band_ratios(sun_times, w.elevation_deg, pressure, w.temp_air_c, w.rel_humidity_pct, (band,), OZONE_ATM_CM, AOD500)[band]

    geos, base_w, clear = {}, {}, {}
    for key in SITE_KEYS:
        t0 = time.perf_counter()
        geos[key], base_w[key], _ = site_geometries(args.raw, key, w_of)
        clear[key] = clear_sky_ghi(base_w[key], pressure)
        print(f"{key}: geometri {time.perf_counter() - t0:.1f} s")

    # (ad, anahtar, senaryo seti, germe, açık gök sınırı)
    cases = [("today", None, sset, False, True)]
    cases += [(f"{h}_{s}", (h, s), sset, False, True) for h, s in sset.keys()]
    variant_args = {"stretch": (sset, True, True), "temp_only": (only(sset, TEMP_VARS), False, True),
                    "solar_only": (only(sset, SOLAR_VARS), False, True), "no_clip": (sset, False, False)}
    cases += [(f"{h}_{s}_{v}", (h, s), *variant_args[v]) for v in VARIANTS for h, s in sset.keys()]

    results: dict[str, dict] = {}
    morph_info: dict[str, dict] = {}
    for name, key, ss, stretch, clip in cases:
        blk = {}
        for site in SITE_KEYS:
            if key is None:
                w, geo = base_w[site], geos[site]
            else:
                w, info = morph_weather(base_w[site], data.index, ss, key, clear[site] if clip else None, stretch, TMY_OFFSET_MINUTES)
                geo = {k: rescale_geometry(g, w) for k, g in geos[site].items()}
                if site == SITE_KEYS[0]:
                    morph_info[name] = morph_block(info)
            res, raw = placement_block(mat, geo, w, w.uv(), ratios_for(w), starts)
            blk[site] = site_result(res, raw)
            blk[site]["air_temp_mean_c"] = _r(np.nanmean(w.temp_air_c), 2)
            blk[site]["ghi_kwh_m2"] = _r(np.nansum(w.ghi_w_m2) / 1000.0, 1)
        results[name] = blk
        print(name, {s: (blk[s]["first_face"], blk[s]["first_face_days"], blk[s]["area_mean_days"]) for s in SITE_KEYS})

    # Bugüne göre değişim (süre, %) ve konumlar arası oran (gölgeli / açık süre).
    today = results["today"]
    for name, blk in results.items():
        for site in SITE_KEYS:
            r, t = blk[site], today[site]
            r["first_face_days_change_pct"] = change_pct(r["_first_rate_years"], t["_first_rate_years"])
            r["area_mean_days_change_pct"] = change_pct(1.0 / r["_rate"], 1.0 / t["_rate"])
            r["area_mean_days_change_pct_by_temp_model"] = {m: change_pct(1.0 / r["_rates_tm"][m], 1.0 / t["_rates_tm"][m]) for m in TEMP_MODELS}
        blk["golgeli_vs_acik_time_ratio"] = {
            "area_mean": _r(blk["acik"]["_rate"] / blk["golgeli"]["_rate"], 3),
            "by_temp_model": {m: _r(blk["acik"]["_rates_tm"][m] / blk["golgeli"]["_rates_tm"][m], 3) for m in TEMP_MODELS},
        }
    for blk in results.values():
        for site in SITE_KEYS:
            for k in ("_rate", "_rates_tm", "_first_rate_years"):
                blk[site].pop(k)

    # Özet: ufuk başına dört senaryonun bandı (ana = kaydırma).
    summary = {}
    for h in sset.horizons:
        names = [f"{h}_{s}" for s in sset.scenarios]
        row = {}
        for site in SITE_KEYS:
            ff = [results[n][site]["first_face_days_change_pct"] for n in names]
            am = [results[n][site]["area_mean_days_change_pct"] for n in names]
            tm = [v for n in names for v in results[n][site]["area_mean_days_change_pct_by_temp_model"].values()]
            var = {v: [results[f"{n}_{v}"][site]["area_mean_days_change_pct"] for n in names] for v in VARIANTS}
            row[site] = {
                "first_face_days_change_pct_band": [min(ff), max(ff)],
                "area_mean_days_change_pct_band": [min(am), max(am)],
                "area_mean_days_change_pct_band_all_temp_models": [min(tm), max(tm)],
                **{f"area_mean_days_change_pct_band_{v}": [min(x), max(x)] for v, x in var.items()},
                "first_face_damage_share_above_50c_pct_band": [min(results[n][site]["first_face_damage_share_above_50c_pct"] for n in names),
                                                               max(results[n][site]["first_face_damage_share_above_50c_pct"] for n in names)],
                "first_face_hours_above_50c_band": [min(results[n][site]["first_face_hours_above_50c"] for n in names),
                                                    max(results[n][site]["first_face_hours_above_50c"] for n in names)],
            }
        ratios = [results[n]["golgeli_vs_acik_time_ratio"]["area_mean"] for n in names]
        row["golgeli_vs_acik_time_ratio_band"] = [min(ratios), max(ratios)]
        summary[h] = row
    summary["today"] = {
        site: {k: today[site][k] for k in ("first_face", "first_face_days", "area_mean_days", "first_face_hours_above_50c")} for site in SITE_KEYS
    }
    summary["today"]["golgeli_vs_acik_time_ratio"] = today["golgeli_vs_acik_time_ratio"]["area_mean"]

    # M10 ile tutarlılık: bugünkü durum damage.json'daki sonuçla aynı olmalı.
    m10_path = Path("decisions/evidence/damage.json")
    m10_check = None
    if m10_path.exists():
        m10 = json.loads(m10_path.read_text(encoding="utf-8"))["results"]
        m10_check = {site: {"m10_first_face_days": _r(365.0 * m10[site]["box"]["first_face_years"], 0),
                            "today_first_face_days": today[site]["first_face_days"]} for site in SITE_KEYS}

    season = season_index(data.index, TMY_OFFSET_MINUTES)
    evidence = {
        "milestone": "M11",
        "variants": {"main": "temperature shift, DNI+DHI ratio with clear-sky clip, RH shift, LW T^4", **{v: v for v in VARIANTS}},
        "decisions": ["K-033", "K-031", "K-030", "K-026", "K-019", "K-002"],
        "label": f"{mat.label}; morphed TMY (KNMI'23), relative to today's TMY",
        "inputs": {
            "tmy": tmy_path.name,
            "tmy_sha256": _sha(tmy_path),
            **site_window_inputs(args.raw),
            "input_evidence_sha256": input_evidence(m10_path),
            "scenarios_file": str(args.scenarios),
            "scenarios_sha256": _sha(args.scenarios),
            "scenarios_source": sset.source,
            "material_file": str(args.material),
            "material_sha256": _sha(args.material),
            "clear_sky": {"model": "pvlib simplified_solis", "aod700": AOD700_CLEAR, "precipitable_water": "gueymard94_pw(T, RH)"},
            "tmy_year_by_month": {int(m): int(data.index.year[data.index.month == m][0]) for m in range(1, 13)},
            "tmy_season_hours": np.bincount(season).tolist(),
        },
        "m10_consistency": m10_check,
        "summary": summary,
        "morph": morph_info,
        "results": results,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(evidence, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print(f"-> {args.out}  ({time.perf_counter() - t_start:.0f} s)")


if __name__ == "__main__":
    main()
