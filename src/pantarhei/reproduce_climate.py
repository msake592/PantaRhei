"""M8: iklim ve bozunma; toplam ışınım, UV-A, yüzey sıcaklığı, göreceli
bozunma indeksi ve ıslaklık süresi (K-024).

Kullanım:
    python -m pantarhei.reproduce_climate [--raw data/raw]
        [--out decisions/evidence/climate.json]

Yerleşimler: M5'in iki konumu (AHN'ye hizalı ortak 360 m pencere, taban
maskeli, kendi Güneşleri; K-033), gölgeli konumun cisimsiz varyantı ve M7'nin en az ve en çok doğrudan doz alan yerleşimi (360 m harita
penceresi, harita merkezinde Güneş, taban maskeli DSM; K-023).

Hesaplananlar:
- Yüz başına (0,25 m ızgara, K-018): F_gök, yıllık doğrudan / circumsolar /
  izotropik / yansıyan / toplam ışınım (kWh/m²), UV-A (kWh/m²), yüzey
  sıcaklığı (ortalama, yıllık en büyük, > 40 °C saat), yüzey ıslaklık
  süresi, bozunma indeksi (Ea × p ızgarası).
- Kutu: alan ağırlıklı toplamlar; gölgeli konum açıktan % kaç az.
- Duyarlılık (iki konum): h_c ×0,7 / ×1,3, ε 0,85 / 0,97, toplu (örtük
  Euler) model, açık gün UV difüz payı 0,40 / 0,50.
- Yakınsama: F_gök 36 / 72 / 144 azimut.
- Model belirsizliği: gölgesiz yüzlerde Hay–Davies ile Perez (pvlib)
  yıllık gök difüzü.
- Doğrulama: gölgesiz yatay doğrudan + difüz = PVGIS GHI (yıllık);
  doğrudan bileşen M5 ile birebir.

pvlib gerekir (Perez karşılaştırması). Çıktı deterministiktir.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np

from pantarhei import fetch
from pantarhei.config import MAP_WINDOW_KEY, MATERIAL, SITES
from pantarhei.degradation import EA_RANGE_KJ_MOL, P_VALUES, iso9223_tow_hours
from pantarhei.dose import BOX, face_sample_points
from pantarhei.exposure import (
    PointGeometry,
    Weather,
    box_totals,
    index_key,
    point_fields,
    point_geometry,
    summarize_face,
    unshaded_geometry,
    weather_from_tmy,
)
from pantarhei.irradiance import TMY_OFFSET_MINUTES
from pantarhei.loaders import pvgis
from pantarhei.loaders.ahn import Raster, load_raster
from pantarhei.paths import ensure_repo_root, input_evidence
from pantarhei.placement import DOSE_FACES, Placement, check_site, masked_dsm, placement_face_points, rotated_face
from pantarhei.sky import points_sky_view_factor
from pantarhei.solar import tmy_solar_position
from pantarhei.sites import CLEAR_MARGIN_M, SITE_WINDOW_HALF_SIZE_M, load_site_scene, site_window_inputs
from pantarhei.surface_temp import ThermalParams, time_constant_s

SOLWEIG_HALF_SIZE_M = 300.0  # yalnız SOLWEIG SVF doğrulaması (M6'nın pencereleri)
MAP_HALF_SIZE_M = SITE_WINDOW_HALF_SIZE_M
SPACING_M = 0.25
N_AZIMUTH = 72
AZIMUTH_CONVERGENCE = (36, 72, 144)
MAIN_EA, MAIN_P = 55.0, 1.0


def _r(v: float, nd: int = 1) -> float:
    return float(round(float(v), nd))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _less_pct(a: float, b: float) -> float:
    """b, a'dan % kaç az (a referans)."""
    return _r(100.0 * (a - b) / a, 2)


def site_geometries(
    raw: Path, key: str, w_of, clear_margin_m: float = 0.0
) -> tuple[dict[str, PointGeometry], Weather, dict]:
    """Sabit konumun kutu yüzleri; hizalı pencere ve taban maskeleme (K-033)."""
    site = SITES[key]
    scene = load_site_scene(raw, key, clear_margin_m)
    dsm, x, y, gz = scene.dsm, scene.x, scene.y, scene.ground_z
    w = w_of(site.lat, site.lon)
    geo = {}
    for f in DOSE_FACES:
        pts = face_sample_points(f, x, y, gz, BOX, SPACING_M)
        geo[f.key] = point_geometry(dsm, f.key, f.normal_enu, BOX.face_area_m2(f), pts, w, N_AZIMUTH)
    info = {"x": _r(x, 2), "y": _r(y, 2), "ground_z_m": _r(gz, 3), "window_half_size_m": MAP_HALF_SIZE_M, "dsm": dsm}
    return geo, w, info


def placement_geometries(dsm: Raster, dtm: Raster, p: Placement, w: Weather) -> tuple[dict[str, PointGeometry], dict]:
    chk = check_site(dsm, dtm, p)
    if not chk.valid:
        raise ValueError(f"Yerleşim geçersiz: {chk.reason}")
    surface = masked_dsm(dsm, dtm, p)
    geo = {}
    for f in DOSE_FACES:
        pts = placement_face_points(p, f, chk.ground_z, SPACING_M)
        rf = rotated_face(f, p.yaw_deg)
        geo[f.key] = point_geometry(surface, f.key, rf.normal_enu, p.box.face_area_m2(f), pts, w, N_AZIMUTH)
    info = {"x": p.x, "y": p.y, "yaw_deg": p.yaw_deg, "ground_z_m": _r(chk.ground_z, 3),
            "window_half_size_m": MAP_HALF_SIZE_M, "dsm": surface}
    return geo, info


def evaluate(geo: dict[str, PointGeometry], w: Weather, uv, thermal=ThermalParams(), model="steady", uv_mode="split") -> dict:
    faces = {}
    for k, g in geo.items():
        f = point_fields(g, w, uv, thermal, model=model, uv_mode=uv_mode)
        faces[k] = summarize_face(g, f, w)
    return faces


def faces_block(faces: dict) -> dict:
    out = {}
    for k, e in faces.items():
        d = asdict(e)
        d.pop("face")
        out[k] = {kk: (_r(v, 3) if kk == "sky_view_mean" else ({ik: _r(iv, 0) for ik, iv in v.items()} if isinstance(v, dict) else (_r(v) if isinstance(v, float) else v))) for kk, v in d.items()}
    return out


def totals_block(faces: dict) -> dict:
    return {k: _r(v, 1) for k, v in box_totals(faces).items()}


def relative_block(ref: dict, other: dict) -> dict:
    """other, ref'ten % kaç az (pozitif = daha az)."""
    keys = ["beam_kwh", "sky_kwh", "total_kwh", "uva_kwh"] + [f"index[{index_key(ea, p)}]" for ea in EA_RANGE_KJ_MOL for p in P_VALUES]
    out = {k: _less_pct(ref[k], other[k]) for k in keys}
    out["tow_surface_hours_diff"] = _r(other["tow_surface_hours"] - ref["tow_surface_hours"], 0)
    return out


def perez_vs_haydavies(w: Weather) -> dict:
    """Gölgesiz yüzlerde yıllık gök difüzü (kWh/m²): Hay–Davies (bizim) ve Perez (pvlib)."""
    import pvlib

    z = 90.0 - w.elevation_deg
    am = pvlib.atmosphere.get_relative_airmass(np.clip(z, 0, 90), model="kastenyoung1989")
    up = w.elevation_deg > 0
    out = {}
    for f in DOSE_FACES:
        tilt, az = f.tilt_deg, f.azimuth_deg
        hd = pvlib.irradiance.haydavies(tilt, az, w.dhi_w_m2, w.dni_w_m2, w.dni_extra_w_m2, z, w.azimuth_deg)
        pz = pvlib.irradiance.perez(tilt, az, w.dhi_w_m2, w.dni_w_m2, w.dni_extra_w_m2, z, w.azimuth_deg, am)
        iso = pvlib.irradiance.isotropic(tilt, w.dhi_w_m2)
        hd_k = float(np.nansum(np.where(up, hd, 0.0)) / 1000)
        pz_k = float(np.nansum(np.where(up, pz, 0.0)) / 1000)
        iso_k = float(np.nansum(np.where(up, iso, 0.0)) / 1000)
        out[f.key] = {
            "haydavies_kwh_m2": _r(hd_k),
            "perez_kwh_m2": _r(pz_k),
            "isotropic_kwh_m2": _r(iso_k),
            "perez_minus_haydavies_pct": _r(100 * (pz_k - hd_k) / hd_k, 2),
        }
    return out


def solweig_svf_comparison(raw: Path, radius_m: float = 10.0) -> dict:
    """Zemin piksellerinde (K-020 tanımı) yatay SVF: bizim (ufuk profili, 72 azimut) ve SOLWEIG.

    Alıcı piksel yüzeyinde (DSM). Ek olarak +5 cm alıcı (sütun modelinin
    yere yakın alıcıdaki duyarlılığı, K-022).
    """
    from pantarhei.sky import azimuth_centers, horizon_dda, sky_view_factor
    from pantarhei.solweig_compare import SOLWEIG_VERSION, ground_pixels, prepare_dsm, rust_svf

    az = azimuth_centers(N_AZIMUTH)
    out: dict = {"solweig_version": SOLWEIG_VERSION, "radius_m": radius_m, "patches": 153}
    means = {}
    for key in ("acik", "golgeli"):
        dsm = load_raster(fetch.ahn_path(raw, key, "dsm_05m", SOLWEIG_HALF_SIZE_M))
        dtm = load_raster(fetch.ahn_path(raw, key, "dtm_05m", SOLWEIG_HALF_SIZE_M))
        theirs_all = rust_svf(prepare_dsm(dsm))
        x, y = SITES[key].rd()
        gp = ground_pixels(dsm, dtm, x, y, radius_m, 0.5)
        theirs = theirs_all[gp.rows, gp.cols]
        block = {"n_pixels": int(len(gp.rows)), "solweig_mean": _r(theirs.mean(), 4)}
        for label, dz in (("surface", 0.0), ("plus_5cm", 0.05)):
            ours = np.array([sky_view_factor((0.0, 0.0, 1.0), horizon_dda(dsm, px, py, pz + dz, az))
                             for px, py, pz in zip(gp.x_m, gp.y_m, gp.z_m)])
            d = ours - theirs
            block[label] = {
                "ours_mean": _r(ours.mean(), 4),
                "diff_mean": _r(d.mean(), 4),
                "diff_rel_mean_pct": _r(100 * d.mean() / theirs.mean(), 2),
                "abs_diff_p50": _r(np.median(np.abs(d)), 4),
                "abs_diff_p95": _r(np.percentile(np.abs(d), 95), 4),
                "abs_diff_max": _r(np.abs(d).max(), 4),
                "ours_lower_share_pct": _r(100 * np.mean(d < 0), 1),
            }
            means[(key, label)] = ours.mean()
        means[(key, "solweig")] = theirs.mean()
        out[key] = block
    out["golgeli_vs_acik_less_pct"] = {
        "ours_surface": _less_pct(means[("acik", "surface")], means[("golgeli", "surface")]),
        "ours_plus_5cm": _less_pct(means[("acik", "plus_5cm")], means[("golgeli", "plus_5cm")]),
        "solweig": _less_pct(means[("acik", "solweig")], means[("golgeli", "solweig")]),
    }
    return out


def main(argv: list[str] | None = None) -> None:
    ensure_repo_root()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw", type=Path, default=Path("data/raw"))
    parser.add_argument("--out", type=Path, default=Path("decisions/evidence/climate.json"))
    parser.add_argument("--no-solweig", action="store_true", help="SOLWEIG SVF karşılaştırmasını atla")
    args = parser.parse_args(argv)
    t_start = time.perf_counter()

    tmy_path = args.raw / "pvgis_tmy_usehorizon0.json"
    tmy = pvgis.load_tmy(tmy_path)
    data = tmy.data

    def w_of(lat: float, lon: float) -> Weather:
        return weather_from_tmy(data, tmy_solar_position(data.index, lat, lon, TMY_OFFSET_MINUTES))

    # --- İki M5 konumu -----------------------------------------------------
    placements: dict = {}
    geos: dict = {}
    weathers: dict = {}
    for key in ("acik", "golgeli"):
        t0 = time.perf_counter()
        geo, w, info = site_geometries(args.raw, key, w_of)
        geos[key], weathers[key] = geo, w
        placements[key] = {"info": {k: v for k, v in info.items() if k != "dsm"}, "dsm": info["dsm"]}
        print(f"{key}: geometri {time.perf_counter() - t0:.1f} s")

    # Kutuya bitişik cisim silinmiş gölgeli konum (K-033); yalnız göreceli satır.
    geo_clear, _, _ = site_geometries(args.raw, "golgeli", w_of, CLEAR_MARGIN_M)

    # --- M7 en az / en çok yerleşimi ------------------------------------------
    m7 = json.loads(Path("decisions/evidence/placement.json").read_text(encoding="utf-8"))["summary"]
    mdsm = load_raster(fetch.ahn_path(args.raw, MAP_WINDOW_KEY, "dsm_05m", MAP_HALF_SIZE_M))
    mdtm = load_raster(fetch.ahn_path(args.raw, MAP_WINDOW_KEY, "dtm_05m", MAP_HALF_SIZE_M))
    lat = sum(v.lat for v in SITES.values()) / len(SITES)
    lon = sum(v.lon for v in SITES.values()) / len(SITES)
    w_map = w_of(lat, lon)
    for key, src in (("m7_en_az", "best"), ("m7_en_cok", "worst")):
        t0 = time.perf_counter()
        p = Placement(float(m7[src]["x"]), float(m7[src]["y"]), float(m7[src]["yaw_deg"]))
        geo, info = placement_geometries(mdsm, mdtm, p, w_map)
        geos[key], weathers[key] = geo, w_map
        placements[key] = {"info": {k: v for k, v in info.items() if k != "dsm"}, "dsm": info["dsm"]}
        print(f"{key}: geometri {time.perf_counter() - t0:.1f} s")

    # --- Ana sonuç -----------------------------------------------------------
    results = {}
    for key, geo in geos.items():
        w = weathers[key]
        uv = w.uv()
        faces = evaluate(geo, w, uv)
        results[key] = {
            "placement": placements[key]["info"],
            "faces": faces_block(faces),
            "box": totals_block(faces),
            "missing_dsm": {
                "sky": int(sum(g.missing_dsm_sky for g in geo.values())),
                "sun": int(sum(g.missing_dsm_sun for g in geo.values())),
            },
        }
        unsh = evaluate({k: unshaded_geometry(g) for k, g in geo.items()}, w, uv)
        results[key]["box_unshaded"] = totals_block(unsh)

    rel = {
        "golgeli_vs_acik": relative_block(results["acik"]["box"], results["golgeli"]["box"]),
        "golgeli_cisimsiz_vs_acik": relative_block(
            results["acik"]["box"], totals_block(evaluate(geo_clear, weathers["golgeli"], weathers["golgeli"].uv()))
        ),
        "m7_en_az_vs_en_cok": relative_block(results["m7_en_cok"]["box"], results["m7_en_az"]["box"]),
    }

    # --- Duyarlılık (iki konum) ---------------------------------------------
    base = ThermalParams()
    variants = {
        "hc_x0.7": (replace(base, hc_scale=0.7), "steady", None),
        # 3A: doğrudan/difüz UV ayrımı yok, yüze UV = f_UV × yüz ışınımı (kullanıcı isteği).
        "uv_global_fraction_3A": (base, "steady", "3A"),
        "hc_x1.3": (replace(base, hc_scale=1.3), "steady", None),
        "eps_0.85": (replace(base, emissivity=0.85), "steady", None),
        "eps_0.97": (replace(base, emissivity=0.97), "steady", None),
        "lumped_5mm": (base, "lumped", None),
        "uv_clear_diffuse_0.40": (base, "steady", 0.40),
        "uv_clear_diffuse_0.50": (base, "steady", 0.50),
    }
    sens = {}
    for name, (thermal, model, cdf) in variants.items():
        t0 = time.perf_counter()
        block = {}
        for key in ("acik", "golgeli"):
            w = weathers[key]
            if cdf == "3A":
                faces = evaluate(geos[key], w, w.uv(), thermal, model, uv_mode="global_fraction")
            else:
                faces = evaluate(geos[key], w, w.uv(cdf), thermal, model)
            block[key] = totals_block(faces)
        block["golgeli_vs_acik"] = relative_block(block["acik"], block["golgeli"])
        sens[name] = block
        print(f"duyarlılık {name}: {time.perf_counter() - t0:.1f} s")

    # --- SVF azimut yakınsaması ---------------------------------------------
    conv = {}
    for key in ("acik", "golgeli"):
        dsm = placements[key]["dsm"]
        conv[key] = {}
        for k, g in geos[key].items():
            conv[key][k] = {str(n): _r(np.mean(points_sky_view_factor(dsm, g.points, g.normal_enu, n)[0]), 4) for n in AZIMUTH_CONVERGENCE}

    # --- Hava, UV, doğrulama -------------------------------------------------
    w = weathers["acik"]
    uv = w.uv()
    h = w.elevation_deg
    beam_h = np.where(h > 0, w.dni_w_m2 * np.sin(np.radians(np.maximum(h, 0))), 0.0)
    ghi_sum = float(np.sum(w.ghi_w_m2) / 1000)
    up = h > 0
    tau = time_constant_s(w.wind_speed_m_s, w.temp_air_c)
    day = w.ghi_w_m2 > 0
    weather = {
        "annual_kwh_m2": {
            "ghi": _r(ghi_sum),
            "dhi": _r(np.sum(w.dhi_w_m2) / 1000),
            "dni": _r(np.sum(w.dni_w_m2) / 1000),
            "diffuse_share_pct": _r(100 * np.sum(w.dhi_w_m2) / np.sum(w.ghi_w_m2), 1),
        },
        "horizontal_unshaded_beam_plus_dhi_vs_ghi_pct": _r(100 * (np.sum(beam_h) / 1000 + np.sum(w.dhi_w_m2[up]) / 1000 - ghi_sum) / ghi_sum, 3),
        "uva": {
            "global_h_kwh_m2": _r(np.sum(uv.global_h_w_m2) / 1000, 2),
            "global_fraction_mean_pct": _r(100 * np.nanmean(uv.fraction), 2),
            "global_fraction_energy_pct": _r(100 * np.sum(uv.global_h_w_m2) / np.sum(w.ghi_w_m2), 2),
            "beam_ratio_c_b_pct": _r(100 * uv.beam_ratio, 3),
            "diffuse_share_annual_pct": _r(100 * (1 - uv.beam_ratio * np.sum(beam_h) / np.sum(uv.global_h_w_m2)), 1),
            "clear_hours": uv.clear_hours,
            "kt_clipped_hours": uv.clipped_kt_hours,
            "negative_diffuse_hours": uv.negative_diffuse_hours,
        },
        "iso9223_tow_hours": iso9223_tow_hours(w.rel_humidity_pct, w.temp_air_c),
        "temp_air_c": {"mean": _r(np.mean(w.temp_air_c)), "max": _r(np.max(w.temp_air_c))},
        "wall_time_constant_5mm_min": {
            "daylight_median": _r(np.median(tau[day]) / 60),
            "daylight_p95": _r(np.percentile(tau[day], 95) / 60),
            "daylight_hours_over_30min_pct": _r(100 * np.mean(tau[day] > 1800), 1),
        },
    }

    solweig_block = None if args.no_solweig else solweig_svf_comparison(args.raw)

    evidence = {
        "solweig_svf_ground": solweig_block,
        "milestone": "M8",
        "decisions": ["K-033", "K-024", "K-022", "K-018", "K-017", "K-015", "K-011", "K-002", "K-004"],
        "inputs": {
            "tmy": tmy_path.name,
            "tmy_sha256": _sha(tmy_path),
            **site_window_inputs(args.raw),
            "input_evidence_sha256": input_evidence(Path("decisions/evidence/placement.json")),
            "clear_margin_m": CLEAR_MARGIN_M,
            "face_spacing_m": SPACING_M,
            "n_azimuth": N_AZIMUTH,
            "absorptance": MATERIAL.solar_absorptance,
            "thermal": asdict(base),
            "ea_kj_mol": list(EA_RANGE_KJ_MOL),
            "p_values": list(P_VALUES),
            "main_index": index_key(MAIN_EA, MAIN_P),
        },
        "weather": weather,
        "results": results,
        "relative": rel,
        "sensitivity": sens,
        "svf_azimuth_convergence": conv,
        "perez_vs_haydavies_unshaded": perez_vs_haydavies(w),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(evidence, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"-> {args.out}  ({time.perf_counter() - t_start:.0f} s)")
    for k in ("acik", "golgeli", "m7_en_az", "m7_en_cok"):
        b = results[k]["box"]
        print(k, {kk: b[kk] for kk in ("beam_kwh", "total_kwh", "uva_kwh", f"index[{index_key(MAIN_EA, MAIN_P)}]", "tow_surface_hours", "temp_max_c")})
    print("göreceli", rel)


if __name__ == "__main__":
    main()
