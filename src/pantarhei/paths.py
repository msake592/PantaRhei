"""Repo kökü denetimi ve girdi kanıtlarının özeti (tekrar üretilebilirlik).

Betikler varsayılan yolları (`configs/`, `decisions/evidence/`, `data/raw`)
repo köküne göre göreli verir ve kanıta bu göreli metni yazar (makineden
bağımsız). Bu yüzden betikler repo kökünden çalıştırılmalıdır;
`ensure_repo_root` başka bir dizinden çalıştırınca sessizce yanlış dosya
aramak yerine açık bir hata verir.

Bir betik başka bir betiğin commit'li kanıtını girdi olarak okuyorsa
(ör. M10, M7'nin `placement.json` en az/en çok yerleşimini), o dosyanın
SHA-256'sı `input_evidence_sha256` altında kaydedilir. Girdi kanıt
değişip bu kanıt yeniden üretilmezse demo farkı yakalar.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

REPO_MARKERS = ("pyproject.toml", "configs", "decisions")


def repo_root_of_package() -> Path | None:
    """Düzenlenebilir kurulumda (src/pantarhei) repo kökü; bulunamazsa None."""
    root = Path(__file__).resolve().parents[2]
    return root if all((root / m).exists() for m in REPO_MARKERS) else None


def ensure_repo_root() -> None:
    """Çalışma dizini repo kökü değilse açık hata verir (göreli varsayılan yollar için)."""
    cwd = Path.cwd()
    if all((cwd / m).exists() for m in REPO_MARKERS):
        return
    root = repo_root_of_package()
    hint = f"cd {root}" if root else "repo kökünde (pyproject.toml'un olduğu klasör)"
    raise SystemExit(
        f"PantaRhei betikleri repo kökünden çalıştırılmalı; şu an: {cwd}. Önce: {hint}"
    )


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def input_evidence(*paths: Path) -> dict[str, str]:
    """Okunan commit'li kanıt dosyalarının {göreli yol: SHA-256} sözlüğü (olmayanlar atlanır)."""
    return {Path(p).as_posix(): sha256_file(p) for p in paths if Path(p).exists()}
