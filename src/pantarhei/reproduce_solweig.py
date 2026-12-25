"""M6: SOLWEIG ile çapraz doğrulama (K-005, K-020).

Kullanım:
    pip install -e ".[solweig]"
    python -m pantarhei.reproduce_solweig [--raw data/raw]
        [--out decisions/evidence/solweig_comparison.json] [--no-parity]

Karşılaştırılan büyüklük (K-004, yalnızca doğrudan): her konumun 10 m
çevresindeki zemin piksellerinde (DSM − DTM < 0,5 m) yıllık YATAY doğrudan
ışınım, H = Σ DNI · sin h · güneşli · 1 h / 1000 (kWh/m²). Kutu DSM'de
olmadığı için SOLWEIG kutu yüzlerini hesaplayamaz; zemin pikseli iki
modelin de aynı tanımla hesapladığı en yakın büyüklüktür. Alıcı yüksekliği
pikselin DSM değeridir (SOLWEIG'in tanımı).

Dört hesap:
- `ours_dda`: NOAA Güneşi + kırılma (K-013, K-017) + üretim nokta ışını,
  tam piksel geçişi (DDA, K-022). Pikseli tam sütun sayar.
- `ours_step`: aynı zincir, sabit adımlı (0,25 m) nokta ışını. SOLWEIG gibi
  noktasal örnekler: eşleşik ayrıklaştırma; KABUL bununla değerlendirilir.
- `solweig`: SOLWEIG'in SPA Güneşi + SOLWEIG (Rust) gölge maskesi. Uçtan
  uca bağımsız zincir; başlık karşılaştırması budur.
- `solweig_with_our_sun`: bizim Güneşimiz + SOLWEIG maskesi. Farkı Güneş
  ve gölge kaynaklarına ayırmak için tanılama.

Tanılamalar:
- Saat-piksel uyumu (`ours_step` vs `solweig_with_our_sun` maskesi; DDA
  için de ayrıca); uyuşmazlıkların kaçı gölge kenarının ±1 pikselinde, Güneş
  yüksekliği bandına göre.
- Güneş konumu farkı (h ≥ 5° ve 0 < h < 5°) ve gölgesiz yatay toplamlar.
- Zamanlama: PVGIS TMY'si SOLWEIG'in meteoroloji okuyucusuna olduğu gibi
  verilseydi Güneş damga − 30 dk'da hesaplanırdı (saat sonu varsayımı);
  bunun gölgesiz yatay toplama etkisi.
- Ayrıklaştırma duyarlılığı (her 10. ışın saati): nokta ışınının adımı
  (0,125 / 0,25 / 0,5 m) ve alıcıyı 5 cm yükseltmek sonucu ne kadar
  değiştiriyor? Zemindeki alıcıda ilk örnekler komşu zemin piksellerine
  düşer; AHN'nin cm düzeyindeki mikro-rölyefi alçak ışını kesebilir.
  SOLWEIG bir pikselden (0,5 m) başlayan tam piksel adımlarıyla ilerler.
  DDA bu adımların limitidir (komşu pikselin sütun duvarı alıcıdan ~0,25 m
  ötede başlar); DDA ile SOLWEIG farkı bu ayrıklaştırma modeli farkıdır.
- Eşdeğerlik (`--no-parity` ile atlanır): örnek saatlerde Rust maskesi ile
  UMEP resmi Python maskesi tüm rasterde piksel piksel.

Kabul ölçütü (K-020, K-022 ile yeniden tanımlandı): eşleşik örneklemeli
zincir (`ours_step`) ile SOLWEIG arasında her konumda yıllık ortalama farkı
≤ %2; "gölgeli, açıktan % daha az" farkı ≤ 1 puan; gölge kenarı dışında
saat-piksel uyumu ≥ %99. Bu, Güneş, zaman, koordinat ve ışın geometrisi
zincirini doğrular. Üretim çekirdeği DDA'nın SOLWEIG'den farkı kabul ölçütü
değildir, ayrıklaştırma modeli yayılımı olarak raporlanır; DDA'nın kendi
doğrulaması analitik testler ve sabit adımın limiti olmasıdır (M4, M5).

Süre: ~35 dk (4 çekirdek; Rust CPU kare başına ~0,12 s × ~6300 kare/konum,
nokta ışını ~1 dk/konum, duyarlılık ~1 dk/konum, eşdeğerlik ~2 dk/konum).
Çıktı deterministiktir; süreler yalnızca ekrana basılır.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from pantarhei import fetch
from pantarhei.config import SITES
from pantarhei.irradiance import TMY_OFFSET_MINUTES
from pantarhei.loaders import pvgis
from pantarhei.loaders.ahn import load_raster
from pantarhei.paths import ensure_repo_root
from pantarhei.shadow import point_sunlit, point_sunlit_step
from pantarhei.solar import tmy_solar_position
from pantarhei.solweig_compare import (
    SOLWEIG_VERSION,
    UMEP_SOLWEIG_COMMIT,
    ground_pixels,
    near_shadow_edge,
    prepare_dsm,
    rust_sunlit,
    solweig_sun,
    umep_sunlit,
)

HALF_SIZE_M = 300.0
RADIUS_M = 10.0
MAX_ABOVE_GROUND_M = 0.5
LOW_SUN_DEG = 5.0
PARITY_MONTHS = (3, 6, 9, 12)
PARITY_HOURS_UTC = (8, 11, 14)
PARITY_DAY = 21
SENSITIVITY_EVERY = 10  # her 10. ışın saati
SENSITIVITY_STEPS_M = (0.125, 0.25, 0.5)
SENSITIVITY_LIFT_M = 0.05
ACCEPT_ANNUAL_PCT = 2.0
ACCEPT_RELATIVE_PP = 1.0
ACCEPT_HOURLY_AGREEMENT = 0.99


def _r(value: float, ndigits: int = 1) -> float:
    return round(float(value), ndigits)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _masks(prep, elevation, azimuth, hours, rows, cols, with_edges: bool):
    """Her saat için SOLWEIG maskesi; nokta piksellerinde (saat, nokta) güneşli ve kenar bayrağı."""
    sun = np.zeros((hours.size, rows.size), dtype=bool)
    edge = np.zeros_like(sun) if with_edges else None
    for k, t in enumerate(hours):
        mask = rust_sunlit(prep, elevation[t], azimuth[t])
        sun[k] = mask[rows, cols]
        if with_edges:
            r0, r1 = rows.min() - 1, rows.max() + 2
            c0, c1 = cols.min() - 1, cols.max() + 2
            edge[k] = near_shadow_edge(mask[r0:r1, c0:c1])[rows - r0, cols - c0]
    return sun, edge


def _annual(dni, elevation, hours, sunlit) -> np.ndarray:
    """Piksel başına yıllık yatay doğrudan (kWh/m²); `sunlit` (saat, nokta)."""
    w = dni[hours] * np.sin(np.radians(elevation[hours]))  # W/m², yatay
    return (w[:, None] * sunlit).sum(axis=0) / 1000.0


def _pct(a: float, b: float) -> float:
    return 100.0 * (a - b) / b


def site_block(raw: Path, key: str, tmy: pd.DataFrame, timings: dict) -> tuple[dict, dict]:
    site = SITES[key]
    dsm_path = fetch.ahn_path(raw, key, "dsm_05m", HALF_SIZE_M)
    dtm_path = fetch.ahn_path(raw, key, "dtm_05m", HALF_SIZE_M)
    dsm, dtm = load_raster(dsm_path), load_raster(dtm_path)
    x, y = site.rd()
    pts = ground_pixels(dsm, dtm, x, y, RADIUS_M, MAX_ABOVE_GROUND_M)
    prep = prepare_dsm(dsm)

    times = pd.DatetimeIndex(tmy.index).tz_convert("UTC") + pd.Timedelta(minutes=TMY_OFFSET_MINUTES)
    ours_sun = tmy_solar_position(tmy.index, site.lat, site.lon, TMY_OFFSET_MINUTES)
    h_o, az_o = ours_sun.apparent_elevation_deg, ours_sun.azimuth_deg
    t0 = time.perf_counter()
    h_s, az_s = solweig_sun(times, site.lat, site.lon)
    timings[f"{key}_solweig_sun"] = time.perf_counter() - t0

    dni = tmy["dni_w_m2"].to_numpy(dtype=float)
    have = np.isfinite(dni) & (dni > 0)
    hours_o = np.flatnonzero(have & (h_o > 0))
    hours_s = np.flatnonzero(have & (h_s > 0))

    # Bizim zincir: sabit adımlı (eşleşik) ve DDA (üretim) nokta ışını.
    t0 = time.perf_counter()
    pt = np.zeros((hours_o.size, pts.x_m.size), dtype=bool)
    missing_dsm = 0
    for j in range(pts.x_m.size):
        res = point_sunlit_step(dsm, pts.x_m[j], pts.y_m[j], pts.z_m[j], h_o[hours_o], az_o[hours_o])
        pt[:, j] = res.sunlit
        missing_dsm += res.missing_samples
    timings[f"{key}_point_ray_step"] = time.perf_counter() - t0
    t0 = time.perf_counter()
    pd_ = np.zeros_like(pt)
    for j in range(pts.x_m.size):
        pd_[:, j] = point_sunlit(dsm, pts.x_m[j], pts.y_m[j], pts.z_m[j], h_o[hours_o], az_o[hours_o]).sunlit
    timings[f"{key}_point_ray_dda"] = time.perf_counter() - t0

    # SOLWEIG: kendi Güneşiyle (uçtan uca) ve bizim Güneşimizle (tanılama).
    t0 = time.perf_counter()
    sw, _ = _masks(prep, h_s, az_s, hours_s, pts.rows, pts.cols, with_edges=False)
    timings[f"{key}_solweig_own_sun"] = time.perf_counter() - t0
    t0 = time.perf_counter()
    so, so_edge = _masks(prep, h_o, az_o, hours_o, pts.rows, pts.cols, with_edges=True)
    timings[f"{key}_solweig_our_sun"] = time.perf_counter() - t0

    H_o = _annual(dni, h_o, hours_o, pt)
    H_d = _annual(dni, h_o, hours_o, pd_)
    H_s = _annual(dni, h_s, hours_s, sw)
    H_so = _annual(dni, h_o, hours_o, so)
    unshaded_o = float(_annual(dni, h_o, hours_o, np.ones((hours_o.size, 1), bool))[0])
    unshaded_s = float(_annual(dni, h_s, hours_s, np.ones((hours_s.size, 1), bool))[0])

    # Saat-piksel uyumu (aynı Güneş, iki gölge çekirdeği).
    low = (h_o[hours_o] < LOW_SUN_DEG)[:, None]
    mism = pt != so
    def band(sel):
        sel = np.broadcast_to(sel, mism.shape)
        n = int(sel.sum())
        m = int((mism & sel).sum())
        m_edge = int((mism & sel & so_edge).sum())
        n_interior = int((sel & ~so_edge).sum())
        return {
            "comparisons": n,
            "mismatches": m,
            "mismatches_at_shadow_edge_1px": m_edge,
            "agreement": _r(1 - m / n, 5) if n else None,
            "agreement_away_from_edge": _r(1 - (m - m_edge) / n_interior, 5) if n_interior else None,
            "ours_sunlit_solweig_shade": int((mism & sel & pt).sum()),
            "ours_shade_solweig_sunlit": int((mism & sel & ~pt).sum()),
        }

    hi_band = h_o[hours_o] >= LOW_SUN_DEG
    d_h = h_s - h_o
    d_az = (az_s - az_o + 180.0) % 360.0 - 180.0
    up_hi = (h_o >= LOW_SUN_DEG)
    up_lo = (h_o > 0) & (h_o < LOW_SUN_DEG)

    mean = {
        "ours_step": float(H_o.mean()),
        "ours_dda": float(H_d.mean()),
        "solweig": float(H_s.mean()),
        "solweig_with_our_sun": float(H_so.mean()),
    }
    dda_vs_so = pd_ != so
    block = {
        "input": {
            "dsm_file": dsm_path.name,
            "dsm_sha256": _sha(dsm_path),
            "dtm_file": dtm_path.name,
            "dtm_sha256": _sha(dtm_path),
            "dsm_nan_filled_with_min": prep.n_filled,
            "dsm_min_nap_m": _r(prep.offset_m, 3),
        },
        "ground_pixels": {
            "n": int(pts.x_m.size),
            "radius_m": RADIUS_M,
            "max_dsm_above_dtm_m": MAX_ABOVE_GROUND_M,
            "point_ray_missing_dsm_samples": missing_dsm,
        },
        "hours": {
            "beam_hours_ours": int(hours_o.size),
            "beam_hours_solweig": int(hours_s.size),
            "dni_missing": int((~np.isfinite(dni)).sum()),
            "only_ours_above_horizon": int(np.setdiff1d(hours_o, hours_s).size),
            "only_solweig_above_horizon": int(np.setdiff1d(hours_s, hours_o).size),
        },
        "horizontal_direct_kwh_m2": {
            "unshaded_ours": _r(unshaded_o, 2),
            "unshaded_solweig": _r(unshaded_s, 2),
            "unshaded_diff_pct": _r(_pct(unshaded_s, unshaded_o), 3),
            "mean_ours_step": _r(mean["ours_step"], 2),
            "mean_ours_dda": _r(mean["ours_dda"], 2),
            "mean_solweig": _r(mean["solweig"], 2),
            "mean_solweig_with_our_sun": _r(mean["solweig_with_our_sun"], 2),
            "diff_solweig_vs_ours_step_pct": _r(_pct(mean["solweig"], mean["ours_step"]), 2),
            "diff_solweig_vs_ours_dda_pct": _r(_pct(mean["solweig"], mean["ours_dda"]), 2),
            "diff_shadow_only_step_pct": _r(_pct(mean["solweig_with_our_sun"], mean["ours_step"]), 2),
            "diff_shadow_only_dda_pct": _r(_pct(mean["solweig_with_our_sun"], mean["ours_dda"]), 2),
            "diff_sun_only_pct": _r(_pct(mean["solweig"], mean["solweig_with_our_sun"]), 2),
            "pixel_diff_solweig_vs_ours_step_kwh_m2": {
                "min": _r((H_s - H_o).min(), 2),
                "p50": _r(np.median(H_s - H_o), 2),
                "max": _r((H_s - H_o).max(), 2),
            },
            "pixels_within_2pct": _r(np.mean(np.abs(H_s - H_o) <= 0.02 * H_o), 3),
        },
        "sunlit_hours_mean": {
            "ours_step": _r(pt.sum(axis=0).mean(), 1),
            "ours_dda": _r(pd_.sum(axis=0).mean(), 1),
            "solweig": _r(sw.sum(axis=0).mean(), 1),
        },
        "hourly_agreement_same_sun": {
            "all": band(np.ones((hours_o.size, 1), bool)),
            f"h_ge_{LOW_SUN_DEG:g}deg": band(hi_band[:, None]),
            f"h_lt_{LOW_SUN_DEG:g}deg": band(low),
        },
        "hourly_dda_vs_solweig_same_sun": {
            "comparisons": int(dda_vs_so.size),
            "mismatches": int(dda_vs_so.sum()),
            "mismatches_at_shadow_edge_1px": int((dda_vs_so & so_edge).sum()),
            "dda_shade_solweig_sunlit": int((dda_vs_so & ~pd_).sum()),
            "dda_sunlit_solweig_shade": int((dda_vs_so & pd_).sum()),
            "dda_shade_step_sunlit": int((pt & ~pd_).sum()),
            "dda_sunlit_step_shade": int((~pt & pd_).sum()),
        },
        "sun_position_solweig_minus_ours_deg": {
            f"h_ge_{LOW_SUN_DEG:g}": {
                "elevation_max_abs": _r(np.abs(d_h[up_hi]).max(), 4),
                "azimuth_max_abs": _r(np.abs(d_az[up_hi]).max(), 4),
            },
            f"h_0_to_{LOW_SUN_DEG:g}": {
                "elevation_max_abs": _r(np.abs(d_h[up_lo]).max(), 4),
                "elevation_mean": _r(d_h[up_lo].mean(), 4),
                "azimuth_max_abs": _r(np.abs(d_az[up_lo]).max(), 4),
            },
        },
    }
    # Zamanlama tanılaması: SOLWEIG okuyucusu damga − 30 dk kullanırdı.
    t0 = time.perf_counter()
    h_n, _ = solweig_sun(times - pd.Timedelta(minutes=60), site.lat, site.lon)
    timings[f"{key}_naive_timing_sun"] = time.perf_counter() - t0
    hours_n = np.flatnonzero(have & (h_n > 0))
    unshaded_n = float(_annual(dni, h_n, hours_n, np.ones((hours_n.size, 1), bool))[0])
    block["discretization_sensitivity"] = _sensitivity(dsm, pts, dni, h_o, az_o, hours_o, so, timings, key)
    block["timing_if_tmy_fed_to_solweig_reader"] = {
        "sun_instant": "stamp - 30 min (hour-ending assumption) instead of stamp + 30 min (K-015)",
        "unshaded_horizontal_kwh_m2": _r(unshaded_n, 2),
        "diff_vs_k015_pct": _r(_pct(unshaded_n, unshaded_s), 2),
    }
    return block, {"prep": prep, "tmy_index": tmy.index, "site": site, "means": mean}


def _sensitivity(dsm, pts, dni, h, az, hours, so, timings, key) -> dict:
    """Alt örnek saatlerde nokta ışını adımı ve alıcı yüksekliğine duyarlılık."""
    t0 = time.perf_counter()
    sub = np.arange(0, hours.size, SENSITIVITY_EVERY)
    hs = hours[sub]
    ref = _annual(dni, h, hs, so[sub]).mean()

    def run(step, lift):
        sun = np.array([
            point_sunlit(dsm, pts.x_m[j], pts.y_m[j], pts.z_m[j] + lift, h[hs], az[hs]).sunlit
            if step == "dda"
            else point_sunlit_step(dsm, pts.x_m[j], pts.y_m[j], pts.z_m[j] + lift, h[hs], az[hs], step_m=step).sunlit
            for j in range(pts.x_m.size)
        ]).T
        mean = _annual(dni, h, hs, sun).mean()
        return {
            "mean_kwh_m2_subset": _r(mean, 3),
            "diff_vs_solweig_pct": _r(_pct(mean, ref), 2),
            "mismatch_fraction": _r(np.mean(sun != so[sub]), 4),
        }

    out = {
        "hours_used": int(hs.size),
        "solweig_with_our_sun_mean_kwh_m2_subset": _r(ref, 3),
        "point_ray_step_m": {f"{st:g}": run(st, 0.0) for st in SENSITIVITY_STEPS_M},
        "point_ray_dda": run("dda", 0.0),
        f"receiver_lifted_{SENSITIVITY_LIFT_M * 100:g}cm_step_0.25": run(None, SENSITIVITY_LIFT_M),
    }
    timings[f"{key}_sensitivity"] = time.perf_counter() - t0
    return out


def parity_block(ctx: dict, timings: dict) -> dict:
    """Örnek saatlerde Rust ve UMEP resmi Python maskeleri, tüm raster."""
    prep, index, site = ctx["prep"], ctx["tmy_index"], ctx["site"]
    idx = pd.DatetimeIndex(index).tz_convert("UTC")
    frames = []
    t0 = time.perf_counter()
    for month in PARITY_MONTHS:
        for hour in PARITY_HOURS_UTC:
            rows = np.flatnonzero((idx.month == month) & (idx.day == PARITY_DAY) & (idx.hour == hour))
            if rows.size != 1:
                raise ValueError(f"TMY'de {month}/{PARITY_DAY} {hour}:00 UTC tek satır değil")
            sun = tmy_solar_position(index[rows], site.lat, site.lon, TMY_OFFSET_MINUTES)
            h, az = float(sun.apparent_elevation_deg[0]), float(sun.azimuth_deg[0])
            if h <= 0:
                continue
            r = rust_sunlit(prep, h, az)
            u = umep_sunlit(prep, h, az)
            frames.append({
                "time_utc": (idx[rows[0]] + pd.Timedelta(minutes=TMY_OFFSET_MINUTES)).isoformat(),
                "elevation_deg": _r(h, 2),
                "azimuth_deg": _r(az, 2),
                "pixels": int(r.size),
                "mismatches": int((r != u).sum()),
                "shade_fraction": _r(1 - r.mean(), 4),
            })
    timings[f"{site.key}_parity"] = time.perf_counter() - t0
    return {
        "frames": frames,
        "total_mismatches": sum(f["mismatches"] for f in frames),
        "total_pixels": sum(f["pixels"] for f in frames),
    }


def compute(raw: Path, parity: bool) -> tuple[dict, dict]:
    tmy_path = fetch.tmy_path(raw, False)
    tmy = pvgis.load_tmy(tmy_path).data
    timings: dict = {}
    sites, ctxs = {}, {}
    for key in SITES:
        sites[key], ctxs[key] = site_block(raw, key, tmy, timings)
        if parity:
            sites[key]["parity_rust_vs_umep_python"] = parity_block(ctxs[key], timings)

    a, b = ctxs["acik"]["means"], ctxs["golgeli"]["means"]
    rel = {k: 100 * (1 - b[k] / a[k]) for k in a}
    relative = {
        "golgeli_less_than_acik_pct": {k: _r(v, 2) for k, v in rel.items()},
        "solweig_minus_ours_step_pp": _r(rel["solweig"] - rel["ours_step"], 2),
        "solweig_minus_ours_dda_pp": _r(rel["solweig"] - rel["ours_dda"], 2),
    }
    annual_ok = all(
        abs(sites[k]["horizontal_direct_kwh_m2"]["diff_solweig_vs_ours_step_pct"]) <= ACCEPT_ANNUAL_PCT for k in sites
    )
    rel_ok = abs(relative["solweig_minus_ours_step_pp"]) <= ACCEPT_RELATIVE_PP
    hourly_ok = all(
        sites[k]["hourly_agreement_same_sun"]["all"]["agreement_away_from_edge"] >= ACCEPT_HOURLY_AGREEMENT
        for k in sites
    )
    result = {
        "description": "M6: yearly horizontal direct beam at ground pixels, ours vs SOLWEIG (K-020)",
        "quantity": "H = sum(DNI * sin(h) * sunlit) * 1 h / 1000, kWh/m2; direct beam only (K-004)",
        "models": {
            "ours_dda": "NOAA/Meeus sun + NOAA refraction (K-013, K-017), point ray, exact pixel traversal DDA (K-016, K-022); production",
            "ours_step": "same chain, fixed-step point ray 0.25 m (matched sampling; acceptance is evaluated on this)",
            "solweig": f"solweig {SOLWEIG_VERSION} (Rust, CPU): NREL SPA sun + SOLWEIG refraction, "
            "Ratti-Richens building shadow on the whole DSM as opaque surface, no canopy layer",
            "parity_reference": f"umep-solweig @ {UMEP_SOLWEIG_COMMIT[:12]} shadowingfunction_20",
        },
        "settings": {
            "sun_instant": f"TMY stamp + {TMY_OFFSET_MINUTES:g} min, source year (K-013, K-015), both models",
            "rust_min_sun_elev_deg": "set to current elevation (disables the 3 deg reach cap)",
            "nan_dsm": "filled with DSM minimum for SOLWEIG (cannot block); NaN is not an obstacle in ours",
            "raster_edge": "open sky in both (K-014); AHN half-size 300 m",
        },
        "acceptance": {
            "evaluated_on": "ours_step vs solweig (matched sampling, K-022); ours_dda difference reported, not gated",
            "annual_diff_max_pct": ACCEPT_ANNUAL_PCT,
            "relative_diff_max_pp": ACCEPT_RELATIVE_PP,
            "hourly_agreement_away_from_edge_min": ACCEPT_HOURLY_AGREEMENT,
            "annual_ok": annual_ok,
            "relative_ok": rel_ok,
            "hourly_ok": hourly_ok,
        },
        "sites": sites,
        "relative": relative,
    }
    return result, timings


def main() -> None:
    ensure_repo_root()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw", type=Path, default=Path("data/raw"))
    parser.add_argument("--out", type=Path, default=Path("decisions/evidence/solweig_comparison.json"))
    parser.add_argument("--no-parity", action="store_true", help="UMEP resmi Python eşdeğerlik kontrolünü atla")
    args = parser.parse_args()
    result, timings = compute(args.raw, parity=not args.no_parity)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    for k, v in timings.items():
        print(f"{k}: {v:.1f} s")
    print(json.dumps(
        {k: s["horizontal_direct_kwh_m2"] for k, s in result["sites"].items()} | {"relative": result["relative"],
         "acceptance": result["acceptance"]},
        indent=2, ensure_ascii=False,
    ))
    print(f"-> {args.out}")


if __name__ == "__main__":
    main()
