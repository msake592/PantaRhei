"""BGT (Basisregistratie Grootschalige Topografie) zemin sınıflarını indirme ve okuma.

Kaynak: PDOK OGC API Features. Koordinatlar RD New (EPSG:28992), metre.
Servis sona ermiş kayıtları da döndürür (`eind_registratie` dolu); bunlar ve
durumu "bestaand" olmayanlar okurken atılır, yoksa yıkılmış bir bina ya da
kaldırılmış bir yol bugünkü zemin sanılır.

Pencere tek bir JSON dosyasına yazılır; pencere sınırları dosyanın içindedir.
Eksik koleksiyon ya da yarım indirme "engel yok" sayılmaz, hata verir.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import requests
from shapely.geometry import box, shape
from shapely.geometry.base import BaseGeometry

PDOK_HOST = "https://api.pdok.nl/"
PDOK_BGT = PDOK_HOST + "lv/bgt/ogc/v1"
RD_NEW_URI = "http://www.opengis.net/def/crs/EPSG/0/28992"
COLLECTIONS = ("waterdeel", "pand", "spoor", "wegdeel")
PAGE_LIMIT = 1000
MAX_PAGES = 200  # sonsuz sayfalama döngüsüne karşı

Bounds = tuple[float, float, float, float]


@dataclass(frozen=True)
class GroundFeature:
    collection: str  # BGT koleksiyonu, ör. "wegdeel"
    functie: str | None  # yalnız bazı sınıflarda; yoksa None
    level: int | None  # relatieve_hoogteligging: 0 zemin, < 0 yer altı, > 0 üst geçit
    geometry: BaseGeometry  # RD New, metre


@dataclass(frozen=True)
class GroundWindow:
    bounds: Bounds  # indirilen pencere (x_min, y_min, x_max, y_max), RD metre
    features: tuple[GroundFeature, ...]


def _fetch_collection(collection: str, bounds: Bounds, timeout: float) -> list[dict[str, Any]]:
    url = f"{PDOK_BGT}/collections/{collection}/items"
    params: dict[str, Any] | None = {
        "f": "json",
        "limit": PAGE_LIMIT,
        "bbox": ",".join(f"{v:.3f}" for v in bounds),
        "bbox-crs": RD_NEW_URI,
        "crs": RD_NEW_URI,
    }
    out: list[dict[str, Any]] = []
    for _ in range(MAX_PAGES):
        response = requests.get(url, params=params, timeout=timeout)
        response.raise_for_status()
        crs = response.headers.get("content-crs", "")
        if "28992" not in crs:
            raise ValueError(f"BGT {collection}: RD New beklenirken CRS {crs!r} döndü")
        page = response.json()
        out.extend(page["features"])
        next_url = next((link["href"] for link in page.get("links", []) if link.get("rel") == "next"), None)
        if next_url is None:
            return out
        url = next_url
        if not url.startswith(PDOK_HOST):  # yol farklı olabilir: PDOK sayfaları kadaster/bgt altında verir
            raise ValueError(f"BGT {collection}: beklenmeyen sonraki sayfa adresi {url!r}")
        params = None  # sonraki sayfa bağlantısı bütün parametreleri taşır
    raise ValueError(f"BGT {collection}: {MAX_PAGES} sayfadan sonra bitmedi")


def download_window(bounds: Bounds, out_path: Path, timeout: float = 120) -> Path:
    """Penceredeki dört sınıfı indirir. Dosya varsa yeniden indirmez."""
    out_path = Path(out_path)
    if out_path.exists():
        return out_path
    data = {
        "source": PDOK_BGT,
        "retrieved_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "crs": RD_NEW_URI,
        "bounds": list(bounds),
        "collections": {c: _fetch_collection(c, bounds, timeout) for c in COLLECTIONS},
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, ensure_ascii=False))
    return out_path


def _is_current(props: dict[str, Any]) -> bool:
    return not props.get("eind_registratie") and not props.get("termination_date") and props["status"] == "bestaand"


def load_window(path: Path) -> GroundWindow:
    """İndirilen pencereyi okur; yalnız bugün geçerli kayıtlar kalır."""
    raw = json.loads(Path(path).read_text())
    if raw.get("crs") != RD_NEW_URI:
        raise ValueError(f"RD New (EPSG:28992) bekleniyordu: {raw.get('crs')!r}")
    missing = set(COLLECTIONS) - set(raw["collections"])
    if missing:
        raise ValueError(f"BGT dosyasında eksik koleksiyon: {sorted(missing)}")
    x0, y0, x1, y1 = (float(v) for v in raw["bounds"])
    window = box(x0, y0, x1, y1)
    features = []
    for collection in COLLECTIONS:
        for item in raw["collections"][collection]:
            props = item["properties"]
            if not _is_current(props):
                continue
            geometry = shape(item["geometry"])
            if not geometry.intersects(window):
                raise ValueError(f"BGT {collection}: kayıt pencerenin dışında; eksen sırası ya da CRS yanlış olabilir")
            level = props.get("relatieve_hoogteligging")
            features.append(
                GroundFeature(collection, props.get("functie"), None if level is None else int(level), geometry)
            )
    return GroundWindow((x0, y0, x1, y1), tuple(features))
