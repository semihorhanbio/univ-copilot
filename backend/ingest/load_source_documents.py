"""Load university Markdown documents from data/ into source_documents."""

from __future__ import annotations

import argparse
import re
from datetime import UTC, date, datetime
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database.models import SourceDocument

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
DEFAULT_INSTITUTION = "Anadolu Teknik Üniversitesi"

_MONTHS_TR = {
    "ocak": 1,
    "şubat": 2,
    "subat": 2,
    "mart": 3,
    "nisan": 4,
    "mayıs": 5,
    "mayis": 5,
    "haziran": 6,
    "temmuz": 7,
    "ağustos": 8,
    "agustos": 8,
    "eylül": 9,
    "eylul": 9,
    "ekim": 10,
    "kasım": 11,
    "kasim": 11,
    "aralık": 12,
    "aralik": 12,
}

_CATEGORY_RULES: list[tuple[str, str]] = [
    ("akademik-takvim", "akademik"),
    ("ucret", "ucret"),
    ("mufredat", "mufredat"),
    ("burs", "burs"),
    ("yurt", "yurt"),
    ("sinav", "sinav"),
    ("erasmus", "erasmus"),
    ("mezuniyet", "mezuniyet"),
    ("kutuphane", "kutuphane"),
    ("kulup", "kulup"),
]


def category_from_slug(slug: str) -> str:
    for needle, category in _CATEGORY_RULES:
        if needle in slug:
            return category
    return "genel"


def parse_turkish_date(value: str) -> date | None:
    match = re.search(
        r"(\d{1,2})\s+([A-Za-zÇĞİÖŞÜçğıöşü]+)\s+(\d{4})",
        value,
    )
    if not match:
        return None
    day = int(match.group(1))
    month = _MONTHS_TR.get(match.group(2).casefold())
    year = int(match.group(3))
    if month is None:
        return None
    return date(year, month, day)


def parse_markdown_document(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    title = path.stem
    document_number: str | None = None
    published_at: date | None = None

    for line in lines[:30]:
        stripped = line.strip()
        if stripped.startswith("# "):
            title = stripped[2:].strip()
            continue
        if "**Belge no:**" in stripped or stripped.startswith("**Belge no:**"):
            document_number = re.sub(r".*\*\*Belge no:\*\*\s*", "", stripped).strip()
            continue
        if "Yayımlanma tarihi" in stripped or "Yürürlük" in stripped:
            published_at = parse_turkish_date(stripped) or published_at

    slug = path.stem
    return {
        "title": title,
        "slug": slug,
        "category": category_from_slug(slug),
        "institution": DEFAULT_INSTITUTION,
        "document_number": document_number or None,
        "published_at": published_at,
        "source_path": f"data/{path.name}",
        "markdown_content": text,
        "ingested_at": datetime.now(UTC),
    }


def iter_markdown_files(data_dir: Path = DATA_DIR) -> list[Path]:
    if not data_dir.is_dir():
        raise FileNotFoundError(f"Missing data directory: {data_dir}")
    files = sorted(data_dir.glob("*.md"))
    if not files:
        raise FileNotFoundError(f"No markdown files found in {data_dir}")
    return files


def load_source_documents(*, skip_existing: bool = True, force: bool = False) -> dict[str, int]:
    engine = create_engine(settings.sqlalchemy_database_url)
    counts = {"inserted": 0, "skipped": 0, "updated": 0}

    with Session(engine) as session:
        for path in iter_markdown_files():
            fields = parse_markdown_document(path)
            slug = fields["slug"]
            existing = session.scalar(
                select(SourceDocument).where(SourceDocument.slug == slug)
            )

            if existing and skip_existing and not force:
                print(f"Skipping existing {slug}")
                counts["skipped"] += 1
                continue

            if existing:
                print(f"Updating {slug}...")
                for key, value in fields.items():
                    setattr(existing, key, value)
                counts["updated"] += 1
            else:
                print(f"Inserting {slug}...")
                session.add(SourceDocument(**fields))
                counts["inserted"] += 1

        session.commit()

    return counts


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--skip-existing",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Skip documents that already exist (default: true)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Update existing documents even when --skip-existing is set",
    )
    return parser


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()
    result = load_source_documents(skip_existing=args.skip_existing, force=args.force)
    print(
        "Loaded source documents: "
        f"{result['inserted']} inserted, "
        f"{result['updated']} updated, "
        f"{result['skipped']} skipped"
    )


if __name__ == "__main__":
    main()
