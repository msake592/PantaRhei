"""Yasaklı zemin kuralı: nesnenin tabanı su, ray, araç yolu ya da binaya değiyor mu?

Üç sonuç vardır:
- "yasak": taban yasaklı bir zeminle alan olarak kesişiyor (yalnız kenardan
  değmek yasak değildir). Gerekçeler `reasons` içindedir.
- "bilinmiyor": taban BGT penceresinin dışına taşıyor ya da zeminin işlevi
  kural dosyasında yok.
- "yasak değil": kesin yasak bulunmadı. "Uygun" demek değildir; malzeme ve
  zemin uyumu değerlendirilmez.

Kural `configs/ground_bans.toml` dosyasındadır, kodda sınıf adı yoktur. Taban,
döndürülmüş dikdörtgenin tam geometrisiyle denetlenir (piksele yuvarlama yok).
Yükseklik denetiminden (`placement.check_site`) bağımsızdır ve doz hesabını
değiştirmez.

Yer altındaki kayıtlar (seviye < 0, ör. tünel) sayılmaz. Üst geçit altındaki
ve üstündeki zemin ayırt edilmez: seviye ≥ 0 olan her yasaklı zemin geçerlidir.

Kullanım (repo kökünden; BGT penceresi yoksa indirir, ağ gerekir):
    python -m pantarhei.ground --x 132584 --y 456327 [--yaw 30]
"""
from __future__ import annotations

import argparse
import tomllib
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from shapely.geometry import Polygon, box

from pantarhei.loaders import bgt
from pantarhei.loaders.bgt import GroundWindow
from pantarhei.paths import ensure_repo_root
from pantarhei.placement import Placement, rotate_enu

DEFAULT_RULES = Path("configs/ground_bans.toml")
MIN_OVERLAP_M2 = 1e-6  # kayan nokta payı: ortak kenar kesişim sayılmaz
BANNED, UNKNOWN, NOT_BANNED = "yasak", "bilinmiyor", "yasak değil"


@dataclass(frozen=True)
class BanRule:
    label: str
    banned_functie: frozenset[str] | None = None  # None: sınıfın tamamı yasak
    allowed_functie: frozenset[str] = frozenset()
    line_half_width_m: float = 0.0  # çizgi geometrisi için


@dataclass(frozen=True)
class GroundCheck:
    status: str
    reasons: tuple[str, ...] = ()


def load_rules(path: Path = DEFAULT_RULES) -> dict[str, BanRule]:
    """Kural dosyasını okur; her BGT sınıfı için tam bir kural ister."""
    with open(path, "rb") as f:
        raw = tomllib.load(f)
    if set(raw) != set(bgt.COLLECTIONS):
        raise ValueError(f"Kural dosyası şu sınıfları içermeli: {bgt.COLLECTIONS}; bulunan: {sorted(raw)}")
    rules = {}
    for name, r in raw.items():
        unknown_keys = set(r) - {"label", "banned_functie", "allowed_functie", "line_half_width_m"}
        if unknown_keys:
            raise ValueError(f"{name}: bilinmeyen alan {sorted(unknown_keys)}")
        banned = frozenset(r["banned_functie"]) if "banned_functie" in r else None
        allowed = frozenset(r.get("allowed_functie", ()))
        if banned is not None and banned & allowed:
            raise ValueError(f"{name}: işlev hem yasak hem serbest: {sorted(banned & allowed)}")
        rules[name] = BanRule(r["label"], banned, allowed, float(r.get("line_half_width_m", 0.0)))
    return rules


def footprint_polygon(p: Placement) -> Polygon:
    """Döndürülmüş taban dikdörtgeni, RD New metre."""
    u, w = p.box.length_ew_m / 2, p.box.width_ns_m / 2
    corners = rotate_enu(np.array([[-u, -w], [u, -w], [u, w], [-u, w]]), p.yaw_deg)
    return Polygon([(p.x + dx, p.y + dy) for dx, dy in corners])


def check_ground(p: Placement, window: GroundWindow, rules: dict[str, BanRule]) -> GroundCheck:
    """Tabanın değdiği en kısıtlayıcı zemin sonucu belirler: yasak > bilinmiyor > yasak değil."""
    footprint = footprint_polygon(p)
    banned: set[str] = set()
    unknown: set[str] = set()
    if not box(*window.bounds).covers(footprint):
        unknown.add("taban BGT penceresinin dışına taşıyor")
    for f in window.features:
        if f.level is not None and f.level < 0:
            continue
        rule = rules[f.collection]
        geometry = f.geometry
        if geometry.geom_type in ("LineString", "MultiLineString"):
            if rule.line_half_width_m <= 0:
                raise ValueError(f"{f.collection}: çizgi geometrisi için line_half_width_m gerekli")
            geometry = geometry.buffer(rule.line_half_width_m)
        if not geometry.intersects(footprint) or geometry.intersection(footprint).area <= MIN_OVERLAP_M2:
            continue
        if rule.banned_functie is None:
            banned.add(rule.label)
        elif f.functie in rule.banned_functie:
            banned.add(f"{rule.label} ({f.functie})")
        elif f.functie not in rule.allowed_functie:
            unknown.add(f"{f.collection} işlevi tanınmıyor: {f.functie}")
    if banned:
        return GroundCheck(BANNED, tuple(sorted(banned)))
    if unknown:
        return GroundCheck(UNKNOWN, tuple(sorted(unknown)))
    return GroundCheck(NOT_BANNED)


def main(argv: list[str] | None = None) -> None:
    ensure_repo_root()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--x", type=float, required=True, help="kutu merkezi, RD New metre")
    parser.add_argument("--y", type=float, required=True, help="kutu merkezi, RD New metre")
    parser.add_argument("--yaw", type=float, default=0.0, help="yönelim, derece (pusula yönünde)")
    parser.add_argument("--half-size", type=int, default=50, help="BGT penceresinin yarı kenarı, metre")
    parser.add_argument("--rules", type=Path, default=DEFAULT_RULES)
    parser.add_argument("--raw", type=Path, default=Path("data/raw/bgt"))
    args = parser.parse_args(argv)

    # Pencere merkezi tam metreye yuvarlanır ve dosya adına yazılır; başka bölge
    # aynı dosyayı kullanamaz.
    cx, cy, h = round(args.x), round(args.y), args.half_size
    path = bgt.download_window((cx - h, cy - h, cx + h, cy + h), args.raw / f"bgt_{cx}_{cy}_{h}m.json")
    result = check_ground(Placement(args.x, args.y, args.yaw), bgt.load_window(path), load_rules(args.rules))
    print(result.status + (f": {', '.join(result.reasons)}" if result.reasons else ""))


if __name__ == "__main__":
    main()
