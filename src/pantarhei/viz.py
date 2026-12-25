"""Gölge çekirdeklerinin görsel doğrulaması (M4, K-016): animasyon ve kutup diyagramı.

İsteğe bağlı modül: `pip install -e ".[viz]"` (matplotlib). Çekirdek
modüller bunu içe aktarmaz. Çıktılar (GIF/MP4/PNG) git dışı `outputs/`
klasörüne yazılır; sayısal kanıt `reproduce_shadow` ile JSON olarak tutulur.

Kullanım:
    python -m pantarhei.viz synthetic           # kule sahnesi + analitik gölge ucu
    python -m pantarhei.viz day --date 2025-06-21 [--site golgeli] [--minutes 15]
    python -m pantarhei.viz polar               # güneş yolu + ufuk profili (iki konum)
    python -m pantarhei.viz placement           # M7 yıllık doz haritası + dağılım (reproduce_placement sonrası)

Haritada yalnızca konum çevresindeki iç bölge gösterilir (varsayılan ±100 m);
hesap bütün 300 m'lik pencerede yapılır, kenar kuralı K-014. Uzantı .mp4
ise ffmpeg, değilse GIF (Pillow) kullanılır.

Gösterim yönü: imshow satır 0'ı üstte çizer; raster satırları güneye doğru
arttığı için üst = kuzey olur. Eksenler RD metre (extent ile), kuzey yukarı.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib import animation  # noqa: E402
from matplotlib.colors import ListedColormap  # noqa: E402
from rasterio.transform import from_origin  # noqa: E402

from pantarhei import fetch  # noqa: E402
from pantarhei.config import SITES  # noqa: E402
from pantarhei.horizon import horizon_profile  # noqa: E402
from pantarhei.loaders.ahn import Raster, load_raster  # noqa: E402
from pantarhei.paths import ensure_repo_root  # noqa: E402
from pantarhei.shadow import point_sunlit, shadow_map  # noqa: E402
from pantarhei.sites import site_window_paths  # noqa: E402
from pantarhei.solar import solar_position  # noqa: E402

OUT = Path("outputs")
RAW = Path("data/raw")
# Figür etiketleri İngilizce (config.SITES adları Türkçe kalır; kod/CLI çıktısı için).
SITE_LABEL = {"golgeli": "Partly shaded", "acik": "Open"}
SHADOW_CMAP = ListedColormap([(0, 0, 0, 0), (0.05, 0.1, 0.35, 0.55)])


def _writer(path: Path, fps: int):
    return animation.FFMpegWriter(fps=fps) if path.suffix == ".mp4" else animation.PillowWriter(fps=fps)


def _hillshade(z: np.ndarray, pixel_m: float) -> np.ndarray:
    """Basit tepe gölgelendirme (yalnızca arka plan için; kuzeybatıdan ışık)."""
    filled = np.where(np.isnan(z), np.nanmin(z), z)
    gy, gx = np.gradient(filled, pixel_m)
    slope = np.arctan(np.hypot(gx, gy))
    aspect = np.arctan2(-gx, gy)
    az, alt = np.radians(315.0), np.radians(45.0)
    return np.sin(alt) * np.cos(slope) + np.cos(alt) * np.sin(slope) * np.cos(az - aspect)


def _crop(r: Raster, x: float, y: float, half_m: float) -> tuple[slice, slice, list[float]]:
    r0, c0 = r.rowcol(x, y)
    k = int(half_m / min(r.pixel_size_m))
    rows = slice(max(r0 - k, 0), min(r0 + k, r.values.shape[0]))
    cols = slice(max(c0 - k, 0), min(c0 + k, r.values.shape[1]))
    x0, y0 = r.transform * (cols.start, rows.start)
    x1, y1 = r.transform * (cols.stop, rows.stop)
    return rows, cols, [x0, x1, y1, y0]


def _sun_arrow(ax, az_deg: float) -> None:
    a = np.radians(az_deg)
    ax.annotate(
        "", xy=(0.88 + 0.08 * np.sin(a), 0.88 + 0.08 * np.cos(a)), xytext=(0.88, 0.88),
        xycoords="axes fraction", arrowprops=dict(arrowstyle="->", color="orange", lw=2),
    )
    ax.text(0.88, 0.76, "Sun", color="orange", ha="center", transform=ax.transAxes, fontsize=8)


def synthetic(out: Path, fps: int = 4) -> Path:
    """Düz zemin + 20 m kule; gün boyu gölge ve analitik gölge ucu (H / tan h)."""
    size, pixel, height, half_w = 400, 0.5, 20.0, 2.0
    values = np.zeros((size, size))
    c = size // 2
    k = int(half_w / pixel)
    values[c - k : c + k, c - k : c + k] = height
    dsm = Raster(values=values, transform=from_origin(0.0, size * pixel, pixel, pixel), crs="EPSG:28992")
    xc, yc = c * pixel, (size - c) * pixel
    times = pd.date_range("2025-06-21 03:00", "2025-06-21 20:00", freq="30min", tz="UTC")
    lat, lon = SITES["acik"].lat, SITES["acik"].lon
    sun = solar_position(times, lat, lon)
    keep = sun.apparent_elevation_deg >= 10.0  # 10°'nin altında gölge pencereden taşar
    frames = list(zip(times[keep], sun.apparent_elevation_deg[keep], sun.azimuth_deg[keep]))

    fig, ax = plt.subplots(figsize=(6, 6))
    extent = [0, size * pixel, 0, size * pixel]

    def draw(i):
        t, h, az = frames[i]
        ax.clear()
        m = shadow_map(dsm, h, az)
        ax.imshow(np.where(values > 0, 1.0, 0.0), cmap="Greys", extent=extent, vmin=0, vmax=2)
        ax.imshow(m.shadow & (values == 0), cmap=SHADOW_CMAP, extent=extent, interpolation="nearest")
        # Analitik gölge: kulenin 4 köşesi Güneş'in tersine L kadar ötelenir.
        length = height / np.tan(np.radians(h))
        a = np.radians(az + 180.0)
        dx, dy = length * np.sin(a), length * np.cos(a)
        corners = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]]) * half_w + [xc, yc]
        for cx, cy in corners:
            ax.plot([cx, cx + dx], [cy, cy + dy], color="red", lw=0.8)
        ax.plot(*(corners + [dx, dy]).T.tolist() + [], "r.", ms=4)
        ax.set_title(f"Synthetic tower (H = 20 m) — {t:%H:%M} UTC, h = {h:.1f}°, az = {az:.0f}°\n"
                     "blue: map shadow, red: analytic H / tan h", fontsize=9)
        ax.set_xlabel("x (m, east →)")
        ax.set_ylabel("y (m, north ↑)")
        _sun_arrow(ax, az)

    anim = animation.FuncAnimation(fig, draw, frames=len(frames))
    out.parent.mkdir(parents=True, exist_ok=True)
    anim.save(out, writer=_writer(out, fps))
    plt.close(fig)
    return out


def day(date: str, site_key: str, out: Path, minutes: int = 15, view_half_m: float = 100.0, fps: int = 4) -> Path:
    """Bir günün gölge animasyonu, konum çevresinde (iç bölge), h ≥ 5°."""
    site = SITES[site_key]
    dsm = load_raster(site_window_paths(RAW)["dsm_05m"])
    dtm = load_raster(site_window_paths(RAW)["dtm_05m"])
    rows, cols, extent = _crop(dsm, *site.rd(), view_half_m)
    shade = _hillshade(dsm.values, min(dsm.pixel_size_m))[rows, cols]
    times = pd.date_range(f"{date} 00:00", periods=24 * 60 // minutes, freq=f"{minutes}min", tz="UTC")
    sun = solar_position(times, site.lat, site.lon)
    keep = sun.apparent_elevation_deg >= 5.0
    frames = list(zip(times[keep], sun.apparent_elevation_deg[keep], sun.azimuth_deg[keep]))

    markers = {}
    for key, s in SITES.items():
        x, y = s.rd()
        if dsm.contains(x, y):
            r, c = dtm.rowcol(x, y)
            markers[key] = (x, y, float(dtm.values[r, c]) + 1.5)

    fig, ax = plt.subplots(figsize=(7, 7))

    def draw(i):
        t, h, az = frames[i]
        ax.clear()
        m = shadow_map(dsm, h, az)
        ax.imshow(shade, cmap="Greys_r", extent=extent, vmin=-0.2, vmax=1.0)
        ax.imshow(m.shadow[rows, cols], cmap=SHADOW_CMAP, extent=extent, interpolation="nearest")
        for key, (x, y, z) in markers.items():
            lit = point_sunlit(dsm, x, y, z, h, az).sunlit[0]
            ax.plot(x, y, "o", ms=9, mfc="gold" if lit else "navy", mec="white")
            ax.annotate(SITE_LABEL[key], (x, y), xytext=(6, 6), textcoords="offset points", color="white", fontsize=8)
        local = t.tz_convert("Europe/Amsterdam")
        ax.set_title(f"Around the {SITE_LABEL[site_key].lower()} site — {local:%Y-%m-%d %H:%M} local, h = {h:.1f}°, az = {az:.0f}°\n"
                     "blue: map shadow; dot: box top face (yellow sunlit, navy shaded)", fontsize=9)
        ax.set_xlabel("RD x (m, east →)")
        ax.set_ylabel("RD y (m, north ↑)")
        ax.ticklabel_format(useOffset=False, style="plain")
        _sun_arrow(ax, az)

    anim = animation.FuncAnimation(fig, draw, frames=len(frames))
    out.parent.mkdir(parents=True, exist_ok=True)
    anim.save(out, writer=_writer(out, fps))
    plt.close(fig)
    return out


def polar(out: Path, days: tuple[str, ...] = ("2025-03-20", "2025-06-21", "2025-12-21")) -> Path:
    """Güneş yolu (görünür yükseklik) ve DSM ufuk profili, iki konum yan yana.

    Güneş yolu ufuk çizgisinin altına indiğinde nokta gölgededir; nokta
    ışınının sonucunu sezgisel olarak doğrulamanın en hızlı yolu.
    """
    fig, axes = plt.subplots(1, len(SITES), figsize=(12, 6), subplot_kw={"projection": "polar"})
    for ax, (key, site) in zip(np.atleast_1d(axes), SITES.items()):
        dsm = load_raster(site_window_paths(RAW)["dsm_05m"])
        dtm = load_raster(site_window_paths(RAW)["dtm_05m"])
        x, y = site.rd()
        r, c = dtm.rowcol(x, y)
        prof = horizon_profile(dsm, x, y, float(dtm.values[r, c]) + 1.5)
        th = np.radians(np.append(prof.azimuth_deg, 360.0))
        hz = np.append(prof.horizon_deg, prof.horizon_deg[0])
        ax.fill_between(th, 90.0 - np.clip(hz, 0, None), 90.0, color="dimgray", alpha=0.6, label="horizon (DSM)")
        for d in days:
            times = pd.date_range(f"{d} 00:00", periods=24 * 12, freq="5min", tz="UTC")
            sun = solar_position(times, site.lat, site.lon)
            up = sun.apparent_elevation_deg > 0
            ax.plot(np.radians(sun.azimuth_deg[up]), 90.0 - sun.apparent_elevation_deg[up], lw=1.5, label=d)
        ax.set_theta_zero_location("N")
        ax.set_theta_direction(-1)  # azimut saat yönünde
        ax.set_rlim(0, 90)
        ax.set_rticks([30, 60])
        ax.set_yticklabels(["60°", "30°"])  # yarıçap = 90° − yükseklik
        ax.set_title(SITE_LABEL[key], pad=18)
    np.atleast_1d(axes)[-1].legend(loc="lower right", bbox_to_anchor=(1.35, -0.1), fontsize=8)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return out


def _box_outline(ax, x: float, y: float, yaw_deg: float, length: float, width: float, **kw) -> None:
    c, s = np.cos(np.radians(yaw_deg)), np.sin(np.radians(yaw_deg))
    u = np.array([-1, 1, 1, -1, -1]) * length / 2
    w = np.array([-1, -1, 1, 1, -1]) * width / 2
    ax.plot(x + u * c + w * s, y + w * c - u * s, **kw)


def placement(out: Path, map_npz: Path = OUT / "m7" / "placement_map.npz",
              evidence: Path = Path("decisions/evidence/placement.json")) -> Path:
    """M7 haritası: kutu toplamı (kWh/yıl, tarama) + konumların dağılımdaki yeri."""
    import json

    from pantarhei.config import MAP_WINDOW_KEY

    d = np.load(map_npz)
    ev = json.loads(evidence.read_text())
    gx, gy, total = d["x"], d["y"], d["total"]
    g = float(gx[1] - gx[0])
    ext = [gx[0] - g / 2, gx[-1] + g / 2, gy[-1] - g / 2, gy[0] + g / 2]
    half = ev["inputs"]["map_window_half_size_m"]
    dsm = load_raster(fetch.ahn_path(Path("data/raw"), MAP_WINDOW_KEY, "dsm_05m", half))
    r0, c0 = dsm.rowcol(ext[0], ext[3])
    r1, c1 = dsm.rowcol(ext[1] - 1e-6, ext[2] + 1e-6)
    hs = _hillshade(dsm.values[r0 : r1 + 1, c0 : c1 + 1], min(dsm.pixel_size_m))
    box_l, box_w, _ = ev["inputs"]["box_m"]

    fig, (ax, axh) = plt.subplots(1, 2, figsize=(12, 7), gridspec_kw={"width_ratios": [1.1, 1]})
    ax.imshow(hs, cmap="gray", extent=ext, origin="upper")
    im = ax.imshow(np.ma.masked_invalid(total), cmap="magma", extent=ext, origin="upper", alpha=0.8)
    fig.colorbar(im, ax=ax, shrink=0.7, label="box total, kWh/yr (yaw 0, screening)")
    for key, site in SITES.items():
        x, y = site.rd()
        ax.plot(x, y, "o", mfc="none", mec="cyan", ms=12, mew=2)
        ax.text(x + 3, y + 3, SITE_LABEL[key], color="cyan", fontsize=9)
    for label, color in (("best", "lime"), ("worst", "red")):
        ch = ev["search"][label][0]["chosen"]
        _box_outline(ax, ch["x"], ch["y"], ch["yaw_deg"], box_l * 3, box_w * 3, color=color, lw=2)
        right = ch["x"] > (ext[0] + ext[1]) / 2  # metni haritanın içine doğru yaz
        ax.text(ch["x"] + (-4 if right else 4), ch["y"] - 6,
                f"{'lowest' if label == 'best' else 'highest'}: {ch['total_kwh']:.0f}",
                color=color, fontsize=9, ha="right" if right else "left")
    ax.set_title("Annual direct irradiation, box total\n(invalid: under trees/buildings/water; box outline drawn 3× enlarged)")
    ax.set_xlabel("RD x (m)")
    ax.set_ylabel("RD y (m)")

    tv = total[np.isfinite(total)]
    axh.hist(tv, bins=60, color="0.6")
    for key, color in (("golgeli", "tab:blue"), ("acik", "tab:orange")):
        pb = ev["placements"].get(key)
        if pb and pb["screen"]["valid"]:
            v = pb["screen"]["total_kwh"]
            axh.axvline(v, color=color, lw=2, label=f"{SITE_LABEL[key]}: {v:.0f} (percentile {pb['map_percentile_screen']:.0f})")
    axh.set_xlabel("box total, kWh/yr")
    axh.set_ylabel("number of map points")
    axh.set_title("Distribution over the map and the two candidate sites")
    axh.legend(fontsize=8)
    fig.tight_layout()
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return out


def main(argv: list[str] | None = None) -> None:
    ensure_repo_root()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("synthetic")
    p.add_argument("--out", type=Path, default=OUT / "shadow_synthetic.gif")
    p = sub.add_parser("day")
    p.add_argument("--date", default="2025-06-21")
    p.add_argument("--site", default="golgeli", choices=sorted(SITES))
    p.add_argument("--minutes", type=int, default=15)
    p.add_argument("--view-half", type=float, default=100.0)
    p.add_argument("--out", type=Path)
    p = sub.add_parser("polar")
    p.add_argument("--out", type=Path, default=OUT / "sun_path_horizon.png")
    p = sub.add_parser("placement")
    p.add_argument("--out", type=Path, default=OUT / "m7" / "placement_map.png")
    args = parser.parse_args(argv)
    if args.cmd == "placement":
        path = placement(args.out)
    elif args.cmd == "synthetic":
        path = synthetic(args.out)
    elif args.cmd == "day":
        out = args.out or OUT / f"shadow_{args.site}_{args.date}.gif"
        path = day(args.date, args.site, out, args.minutes, args.view_half)
    else:
        path = polar(args.out)
    print(f"-> {path}")


if __name__ == "__main__":
    main()
