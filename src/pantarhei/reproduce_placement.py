"""M7: parametrik yerleştirme — yıllık doz haritası, arama, en iyi/en kötü yerleşim.

Kullanım:
    python -m pantarhei.reproduce_placement [--config configs/m7_placement.toml]
        [--region configs/regions/<bölge>.toml]
        [--raw data/raw] [--out decisions/evidence/placement.json]
        [--map-out outputs/m7] [--workers N]

Yöntem (K-023: 1A iki aşamalı harita, 2A toplam dozu en aza indirme, 3A
ızgara tarama + ince arama):
1. Harita (tarama): alan ızgarasının (varsayılan 2 m) her noktasına sanal
   kutu, yaw = 0 (K-010), yalnız yüz merkezleri (5 nokta). Değer: kutu
   toplamı kWh/yıl (Σ alan · doz, alt yüz hariç); ayrıca yüz dozları ve en
   çok doz alan yüz. Geçersiz yerleşim (taban zemin değil, DTM yok) NaN.
2. Konumların haritadaki yeri: iki aday konumun (K-009) tarama değeri ve
   geçerli harita noktaları arasındaki yüzdelik sırası. Proje amacı konum
   karşılaştırması olduğundan bu, eniyiden daha önemli bir çıktıdır.
3. Tarama hatası: haritanın en düşük ve en yüksek `rank_check` noktası tam
   hesapla (0,25 m yüz ızgarası, K-018) yeniden hesaplanır; yüzde hata ve
   grup içi Spearman sıra korelasyonu raporlanır.
4. Arama: en düşük ve en yüksek `n_candidates` küme (aralarında en az
   `min_separation_m`); her kümenin çevresinde ince ızgara (tarama);
   kümenin en iyisi tam hesapla [0, 180) yönelimlerinde (`yaw_step_deg`).
   Toplam doz 180° dönüşte değişmez (yüz adları yer değiştirir).
   Yasaklı zemindeki (su, ray, araç yolu, bina; `ground`) ya da zemini
   bilinmeyen yerleşimler hiçbir aşamada seçilmez. Harita, yüzdelikler ve
   elle verilen konumlar bundan etkilenmez; onların yalnız durumu yazılır.
5. Tutarlılık: aynı konumda tam hesap M5 kanıtıyla (`annual_dose.json`)
   karşılaştırılır. Fark iki kaynaktan gelir: harita penceresi AHN ızgarasına
   hizalı, M5 pencereleri hizasız (PDOK en yakın komşu yeniden örnekler,
   ≤ 0,25 m) ve Güneş harita merkezinde tek kez hesaplanır (konumlar ~50 m
   uzakta, K-013: ~0,0005°).

Harita penceresi: iki konumun orta noktasında, AHN ızgarasına hizalı,
yarı kenar 360 m (`python -m pantarhei.fetch`). Harita sınırından pencere
kenarına en az `min_buffer_m` (K-014).

Çıktı: kanıt JSON deterministiktir (yuvarlanmış, sıralı); harita GeoTIFF
(bantlar: toplam, ust, guney, kuzey, dogu, bati) git dışı `outputs/m7/`.
Süreler yalnız ekrana basılır. Paralel/seri aynı sayıları verir.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from collections import Counter
from pathlib import Path

import numpy as np

from pantarhei import fetch, ground
from pantarhei.config import MAP_WINDOW_KEY, SITES
from pantarhei.dose import BOX
from pantarhei.irradiance import TMY_OFFSET_MINUTES
from pantarhei.loaders import pvgis
from pantarhei.loaders.ahn import load_raster
from pantarhei.paths import ensure_repo_root, input_evidence
from pantarhei.placement import DOSE_FACES, Placement, PlacementDose, evaluate_many, load_config
from pantarhei.region import load_region
from pantarhei.solar import tmy_solar_position

PILOT_KEY = "utrecht"
FACE_KEYS = tuple(f.key for f in DOSE_FACES)


def _r(v: float, n: int = 1) -> float | None:
    v = float(v)
    return None if not np.isfinite(v) else round(v, n)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _rank(a: np.ndarray) -> np.ndarray:
    order = np.argsort(a, kind="stable")
    r = np.empty(len(a))
    r[order] = np.arange(len(a))
    return r


def spearman(a, b) -> float:
    """Spearman sıra korelasyonu (bağ yok varsayımı; scipy gerektirmez)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    if len(a) < 3:
        return float("nan")
    return float(np.corrcoef(_rank(a), _rank(b))[0, 1])


def _pd_summary(r: PlacementDose) -> dict:
    p = r.placement
    out = {
        "x": _r(p.x, 2),
        "y": _r(p.y, 2),
        "yaw_deg": _r(p.yaw_deg, 1),
        "valid": r.check.valid,
        "ground_z_m": _r(r.check.ground_z, 3),
        "dtm_range_m": _r(r.check.dtm_range_m, 3),
        "max_object_m": _r(r.check.max_object_height_m, 3),
    }
    if r.check.valid:
        wf, wd = r.worst_face
        out.update(
            total_kwh=_r(r.total_kwh),
            worst_face=wf,
            worst_face_kwh_m2=_r(wd),
            faces_kwh_m2={k: _r(r.faces[k].shaded_kwh_m2) for k in FACE_KEYS},
        )
    else:
        out["reason"] = r.check.reason
    return out


def pick_clusters(xs, ys, values, n: int, min_sep: float, lowest: bool) -> list[int]:
    """Değere göre sıralı açgözlü seçim: seçilenler arası uzaklık ≥ min_sep."""
    ok = np.flatnonzero(np.isfinite(values))
    order = ok[np.argsort(values[ok] if lowest else -values[ok], kind="stable")]
    chosen: list[int] = []
    for i in order:
        if all(np.hypot(xs[i] - xs[j], ys[i] - ys[j]) >= min_sep for j in chosen):
            chosen.append(int(i))
            if len(chosen) == n:
                break
    return chosen


def allowed_only(values, allowed) -> np.ndarray:
    """Seçim için değerler: izin verilmeyen yerleşim NaN olur (0 değil)."""
    return np.where(np.asarray(allowed, dtype=bool), np.asarray(values, dtype=float), np.nan)


def main(argv: list[str] | None = None) -> None:
    ensure_repo_root()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", type=Path, default=Path("configs/m7_placement.toml"))
    parser.add_argument("--region", type=Path, help="bölge dosyası; verilmezse [map] region")
    parser.add_argument("--raw", type=Path, default=Path("data/raw"))
    parser.add_argument("--out", type=Path, help="varsayılan: pilot bölgede decisions/evidence/placement.json, diğerlerinde outputs/<bölge>/placement.json")
    parser.add_argument("--map-out", type=Path, help="varsayılan: outputs/m7 ya da outputs/<bölge>")
    parser.add_argument("--ground-rules", type=Path, default=ground.DEFAULT_RULES)
    parser.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    args = parser.parse_args(argv)
    t_all = time.perf_counter()

    cfg = load_config(args.config, load_region(args.region) if args.region else None)
    m, s, region = cfg.map, cfg.search, cfg.region
    # Pilot dışı bölge, Utrecht'in commit'li kanıtının üstüne yazmasın.
    pilot = region.key == PILOT_KEY
    out = args.out or (Path("decisions/evidence/placement.json") if pilot else Path("outputs") / region.key / "placement.json")
    map_out = args.map_out or (Path("outputs/m7") if pilot else Path("outputs") / region.key)
    raw = region.raw_dir(args.raw)
    print(f"bölge: {region.name}")
    tmy_path = fetch.tmy_path(raw, False)
    dsm_path = fetch.ahn_path(raw, MAP_WINDOW_KEY, "dsm_05m", m.window_half_size_m)
    dtm_path = fetch.ahn_path(raw, MAP_WINDOW_KEY, "dtm_05m", m.window_half_size_m)
    missing = [p for p in (tmy_path, dsm_path, dtm_path) if not p.exists()]
    if missing:
        raise SystemExit(f"Eksik veri: {missing}. Önce: python -m pantarhei.fetch{'' if pilot else f' --region {args.region}'}")
    tmy = pvgis.load_tmy(tmy_path).data
    dsm, dtm = load_raster(dsm_path), load_raster(dtm_path)

    # K-014: harita sınırı ile pencere kenarı arasında yeterli tampon.
    wx0, wy0, wx1, wy1 = dsm.bounds
    buffer_m = min(m.x_min - wx0, wx1 - m.x_max, m.y_min - wy0, wy1 - m.y_max)
    if buffer_m < m.min_buffer_m:
        raise SystemExit(f"Tampon {buffer_m:.0f} m < {m.min_buffer_m:.0f} m (K-014); pencereyi büyütün")

    lat, lon = region.lat, region.lon
    sun = tmy_solar_position(tmy.index, lat, lon, TMY_OFFSET_MINUTES)
    dni = tmy["dni_w_m2"].to_numpy()
    h, az = sun.apparent_elevation_deg, sun.azimuth_deg
    box, ped = cfg.box, cfg.pedestal_m

    def run(ps: list[Placement], spacing):
        return evaluate_many(dsm, dtm, ps, dni, h, az, spacing, workers=args.workers)

    # Yasaklı zemin: pencere, ince arama ve döndürülmüş taban için pay bırakır.
    rules = ground.load_rules(args.ground_rules)
    pad = s.refine_half_m + float(np.hypot(box.length_ew_m, box.width_ns_m)) / 2 + 1.0
    bgt_window = ground.load_or_download((m.x_min - pad, m.y_min - pad, m.x_max + pad, m.y_max + pad), args.raw / "bgt")

    def allowed(ps: list[Placement]) -> np.ndarray:
        return np.array([ground.check_ground(p, bgt_window, rules).status == ground.NOT_BANNED for p in ps])

    # 1. Harita (tarama).
    gx = np.arange(m.x_min, m.x_max + 1e-9, m.grid_m)
    gy = np.arange(m.y_max, m.y_min - 1e-9, -m.grid_m)  # satırlar güneye doğru (raster gibi)
    YY, XX = np.meshgrid(gy, gx, indexing="ij")
    xs, ys = XX.ravel(), YY.ravel()
    t0 = time.perf_counter()
    grid = run([Placement(float(x), float(y), 0.0, box, ped) for x, y in zip(xs, ys)], None)
    t_map = time.perf_counter() - t0
    total = np.array([r.total_kwh for r in grid])
    faces = {k: np.array([r.faces[k].shaded_kwh_m2 if r.check.valid else np.nan for r in grid]) for k in FACE_KEYS}
    worst = [r.worst_face[0] for r in grid if r.check.valid]
    reasons: dict[str, int] = {}
    for r in grid:
        if not r.check.valid:
            reasons[r.check.reason] = reasons.get(r.check.reason, 0) + 1
    valid = np.isfinite(total)
    tv = total[valid]
    unshaded_total = float(
        sum(grid[int(np.flatnonzero(valid)[0])].faces[k].unshaded_kwh_m2 * box.face_area_m2(f)
            for k, f in zip(FACE_KEYS, DOSE_FACES))
    )
    pct = [0, 5, 25, 50, 75, 95, 100]
    map_block = {
        "grid_m": m.grid_m,
        "extent_rd_m": [m.x_min, m.y_min, m.x_max, m.y_max],
        "n_points": int(total.size),
        "n_valid": int(valid.sum()),
        "invalid_reasons": dict(sorted(reasons.items())),
        "screen": "yüz merkezleri (5 nokta), yaw 0",
        "box_total_kwh_percentiles": {f"p{q}": _r(np.percentile(tv, q)) for q in pct},
        "unshaded_box_total_kwh": _r(unshaded_total),
        "worst_face_counts": {k: worst.count(k) for k in FACE_KEYS},
        "face_kwh_m2_p50": {k: _r(np.nanmedian(faces[k])) for k in FACE_KEYS},
        "map_sha256": hashlib.sha256(np.round(np.nan_to_num(total, nan=-1.0), 3).tobytes()).hexdigest(),
        "buffer_m": _r(buffer_m),
    }
    print(f"harita: {total.size} nokta, {valid.sum()} geçerli, {t_map:.0f} s")
    checks = [ground.check_ground(r.placement, bgt_window, rules) for r in grid]
    ok_ground = np.array([c.status == ground.NOT_BANNED for c in checks])
    ban_reasons = Counter(reason for c in checks for reason in c.reasons)
    ground_block = {
        "rules_sha256": _sha(args.ground_rules),
        "n_excluded": int((~ok_ground).sum()),
        "n_valid_excluded": int((valid & ~ok_ground).sum()),
        "n_valid_allowed": int((valid & ok_ground).sum()),
        "reasons": dict(sorted(ban_reasons.items())),
        "allowed_sha256": hashlib.sha256(np.packbits(ok_ground).tobytes()).hexdigest(),
    }
    print(f"zemin: geçerli noktaların {ground_block['n_valid_excluded']} tanesi yasaklı, aramaya {ground_block['n_valid_allowed']} nokta girer")
    if not ground_block["n_valid_allowed"]:
        raise SystemExit("Haritada yasaklı olmayan geçerli nokta yok; arama yapılamaz")

    # 2. Konumların (ve adlandırılmış yerleşimlerin) haritadaki yeri; tarama ve tam hesap.
    named = list(cfg.placements)
    scr = run([p for _, p in named], None)
    full = run([p for _, p in named], s.full_spacing_m)
    m5_path = Path("decisions/evidence/annual_dose.json")
    m5 = json.loads(m5_path.read_text()) if m5_path.exists() else None
    placements_block = {}
    for (name, p), rs, rf in zip(named, scr, full):
        gc = ground.check_ground(p, bgt_window, rules)
        blk = {"screen": _pd_summary(rs), "full": _pd_summary(rf),
               "ground": {"status": gc.status, "reasons": list(gc.reasons)}}
        if rs.check.valid:
            blk["map_percentile_screen"] = _r(100.0 * np.mean(tv <= rs.total_kwh), 1)
            blk["screen_error_pct"] = _r(100 * (rs.total_kwh / rf.total_kwh - 1), 2)
        site_key = name if name in SITES else None
        if m5 and site_key and p.yaw_deg == 0.0:
            ref = m5["sites"][site_key]["box"]["shaded_kwh_per_year"]
            blk["m5_box_total_kwh"] = ref
            blk["full_minus_m5_pct"] = _r(100 * (rf.total_kwh / ref - 1), 2)
        placements_block[name] = blk
        print(f"{name}: tarama {rs.total_kwh:.1f}, tam {rf.total_kwh:.1f} kWh/yıl")
    if "golgeli" in placements_block and "acik" in placements_block:
        a = placements_block["acik"]["full"]["total_kwh"]
        g = placements_block["golgeli"]["full"]["total_kwh"]
        placements_block["golgeli_vs_acik_less_pct"] = _r(100 * (1 - g / a), 2)

    # 3. Tarama hatası: haritanın uçları tam hesapla (tek toplu çağrı).
    ok = np.flatnonzero(valid)
    order = ok[np.argsort(total[ok], kind="stable")]
    groups = (("lowest", order[: s.rank_check]), ("highest", order[-s.rank_check:][::-1]))
    all_idx = np.concatenate([g for _, g in groups])
    all_full = np.array([r.total_kwh for r in run([grid[i].placement for i in all_idx], s.full_spacing_m)])
    rank_blocks = {}
    k0 = 0
    for label, idx in groups:
        sv, fv = total[idx], all_full[k0 : k0 + len(idx)]
        k0 += len(idx)
        err = 100 * (sv / fv - 1)
        rank_blocks[label] = {
            "n": int(len(idx)),
            "screen_error_pct": {"min": _r(err.min(), 2), "median": _r(np.median(err), 2), "max": _r(err.max(), 2)},
            "spearman": _r(spearman(sv, fv), 3),
            "full_kwh": {"min": _r(fv.min()), "max": _r(fv.max())},
        }
    rank_blocks["groups_separated"] = bool(
        rank_blocks["lowest"]["full_kwh"]["max"] < rank_blocks["highest"]["full_kwh"]["min"]
    )

    # 4. Arama: kümeler, ince ızgara (tarama), yönelim (tam). Her aşama tek toplu çağrı.
    t0 = time.perf_counter()
    offs = np.arange(-s.refine_half_m, s.refine_half_m + 1e-9, s.refine_step_m)
    yaws = np.arange(0.0, 180.0, s.yaw_step_deg)
    seeds = [(label, lowest, i) for label, lowest in (("best", True), ("worst", False))
             for i in pick_clusters(xs, ys, allowed_only(total, ok_ground), s.n_candidates, s.min_separation_m, lowest)]
    n_sub = offs.size**2
    sub_all = [Placement(float(xs[i] + dx), float(ys[i] + dy), 0.0, box, ped)
               for _, _, i in seeds for dy in offs for dx in offs]
    sub_res = run(sub_all, None)
    sub_ok = allowed(sub_all)
    refined = []
    for n, (label, lowest, i) in enumerate(seeds):
        sr = sub_res[n * n_sub : (n + 1) * n_sub]
        sv = np.array([r.total_kwh for r in sr])
        sel = allowed_only(sv, sub_ok[n * n_sub : (n + 1) * n_sub])
        j = int(np.nanargmin(sel) if lowest else np.nanargmax(sel))  # tohum geçerli ve serbest, en az bir sonlu değer var
        refined.append((label, lowest, i, sr[j].placement, sv, sel))
    yaw_all = [Placement(c.x, c.y, float(yw), box, ped) for _, _, _, c, _, _ in refined for yw in yaws]
    yaw_res = run(yaw_all, s.full_spacing_m)
    yaw_ok = allowed(yaw_all)
    search_block: dict[str, list] = {"best": [], "worst": []}
    for n, (label, lowest, i, _c, sv, sel) in enumerate(refined):
        fr = yaw_res[n * yaws.size : (n + 1) * yaws.size]
        fv = np.array([r.total_kwh for r in fr])
        yok = yaw_ok[n * yaws.size : (n + 1) * yaws.size]
        fsel = allowed_only(fv, yok)
        k = int(np.nanargmin(fsel) if lowest else np.nanargmax(fsel))
        search_block[label].append({
            "coarse": {"x": _r(xs[i], 2), "y": _r(ys[i], 2), "screen_kwh": _r(total[i])},
            "refined_screen_kwh": _r(np.nanmin(sel) if lowest else np.nanmax(sel)),
            "refine_valid": int(np.isfinite(sv).sum()),
            "refine_allowed": int(np.isfinite(sel).sum()),
            "yaw_excluded_deg": [float(yw) for yw, v, a in zip(yaws, fv, yok) if np.isfinite(v) and not a],
            "yaw_full_kwh": {f"{yw:g}": _r(v) for yw, v in zip(yaws, fv)},
            "yaw_spread_pct": _r(100 * (np.nanmax(fv) / np.nanmin(fv) - 1), 2),
            "chosen": _pd_summary(fr[k]),
        })
    search_block["best"].sort(key=lambda c: c["chosen"]["total_kwh"])
    search_block["worst"].sort(key=lambda c: -c["chosen"]["total_kwh"])
    t_search = time.perf_counter() - t0
    best = search_block["best"][0]["chosen"]
    worst_pl = search_block["worst"][0]["chosen"]
    summary = {
        "best_total_kwh": best["total_kwh"],
        "worst_total_kwh": worst_pl["total_kwh"],
        "best_vs_worst_less_pct": _r(100 * (1 - best["total_kwh"] / worst_pl["total_kwh"]), 2),
        "best": {k: best[k] for k in ("x", "y", "yaw_deg")},
        "worst": {k: worst_pl[k] for k in ("x", "y", "yaw_deg")},
    }
    print(f"arama: {t_search:.0f} s; en iyi {best['total_kwh']}, en kötü {worst_pl['total_kwh']} kWh/yıl")

    # Harita GeoTIFF (git dışı).
    map_out.mkdir(parents=True, exist_ok=True)
    try:
        import rasterio
        from rasterio.transform import from_origin

        tif = map_out / "placement_map.tif"
        bands = [total] + [faces[k] for k in FACE_KEYS]
        with rasterio.open(
            tif, "w", driver="GTiff", width=gx.size, height=gy.size, count=len(bands), dtype="float32",
            crs=dsm.crs, nodata=np.nan,
            transform=from_origin(m.x_min - m.grid_m / 2, m.y_max + m.grid_m / 2, m.grid_m, m.grid_m),
        ) as dst:
            for b, arr in enumerate(bands, start=1):
                dst.write(arr.reshape(gy.size, gx.size).astype("float32"), b)
            dst.descriptions = ("box_total_kwh",) + tuple(f"{k}_kwh_m2" for k in FACE_KEYS)
        np.savez_compressed(map_out / "placement_map.npz", x=gx, y=gy,
                            total=total.reshape(gy.size, gx.size),
                            ground_allowed=ok_ground.reshape(gy.size, gx.size),
                            **{k: v.reshape(gy.size, gx.size) for k, v in faces.items()})
        print(f"harita -> {tif}")
    except Exception as exc:  # pragma: no cover - yalnız çıktı dosyası
        print(f"harita dosyası yazılamadı: {exc}")

    evidence = {
        "milestone": "M7",
        "decisions": ["K-023", "K-022", "K-018", "K-014", "K-017", "K-015"],
        "inputs": {
            "config": str(args.config),
            "box_m": [box.length_ew_m, box.width_ns_m, box.height_m],
            "pedestal_m": ped,
            "default_box": box == BOX,
            "map_window_center_rd": list(region.center_rd),
            "map_window_half_size_m": m.window_half_size_m,
            "tmy_file": tmy_path.name,
            "tmy_sha256": _sha(tmy_path),
            "dsm_sha256": _sha(dsm_path),
            "dtm_sha256": _sha(dtm_path),
            "sun_at": [round(lat, 6), round(lon, 6)],
            "search": s.__dict__,
            "input_evidence_sha256": input_evidence(m5_path),
        },
        "map": map_block,
        "ground": ground_block,
        "placements": placements_block,
        "screen_vs_full": rank_blocks,
        "search": search_block,
        "summary": summary,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(evidence, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    print(f"kanıt -> {out} ({time.perf_counter() - t_all:.0f} s)")


if __name__ == "__main__":
    main()
