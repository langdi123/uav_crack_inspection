"""Download a few public wall/concrete crack photos for local demos."""

from __future__ import annotations

import csv
import json
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "images" / "raw" / "wall_cracks"
MANIFEST_PATH = PROJECT_ROOT / "data" / "manifests" / "image_sources.csv"


COMMONS_API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "uav-crack-inspection-demo/0.1 (local research demo)"


@dataclass(frozen=True)
class CommonsSource:
    title: str
    filename: str
    description: str


SOURCES = [
    CommonsSource(
        title="File:A crack in the wall, Newbridge on Usk - geograph.org.uk - 1253041.jpg",
        filename="wall_crack_newbridge_01.jpg",
        description="真实建筑墙体裂缝照片",
    ),
    CommonsSource(
        title="File:Crack in the wall (44892).jpg",
        filename="wall_crack_44892_02.jpg",
        description="真实墙体裂缝近景照片",
    ),
    CommonsSource(
        title="File:Concrete wall cracking as steel reinforcing corrodes and swells 9058.jpg",
        filename="concrete_rebar_corrosion_crack_03.jpg",
        description="钢筋锈胀导致混凝土墙体开裂",
    ),
    CommonsSource(
        title="File:Detail of vertical crack in concrete retaining wall at Medway Park Sports Centre, Gillingham, Kent, England.jpg",
        filename="concrete_retaining_wall_vertical_crack_04.jpg",
        description="混凝土挡墙竖向裂缝细节",
    ),
]


def request_json(url: str) -> dict:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=45) as response:
        return json.loads(response.read().decode("utf-8"))


def get_commons_image_info(title: str) -> dict:
    query = urlencode(
        {
            "action": "query",
            "titles": title,
            "prop": "imageinfo",
            "iiprop": "url|extmetadata",
            "format": "json",
        }
    )
    data = request_json(f"{COMMONS_API}?{query}")
    page = next(iter(data["query"]["pages"].values()))
    if "missing" in page:
        raise RuntimeError(f"Commons file not found: {title}")
    return page["imageinfo"][0]


def download_file(url: str, output_path: Path) -> None:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=60) as response:
        output_path.write_bytes(response.read())


def with_retry(operation, attempts: int = 3):
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            return operation()
        except Exception as error:  # noqa: BLE001 - keep downloader resilient.
            last_error = error
            if attempt < attempts:
                time.sleep(2 * attempt)
    raise RuntimeError(f"Operation failed after {attempts} attempts: {last_error}")


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)

    rows = []
    for source in SOURCES:
        output_path = RAW_DIR / source.filename
        info = with_retry(lambda source=source: get_commons_image_info(source.title))
        direct_url = info["url"]
        metadata = info.get("extmetadata", {})
        license_name = metadata.get("LicenseShortName", {}).get("value", "Unknown")
        source_page = metadata.get("ObjectName", {}).get("value", source.title)
        commons_page = "https://commons.wikimedia.org/wiki/" + source.title.replace("File:", "File:").replace(" ", "_")

        if not output_path.exists():
            with_retry(lambda direct_url=direct_url, output_path=output_path: download_file(direct_url, output_path))
        rows.append(
            {
                "filename": str(output_path.relative_to(PROJECT_ROOT)),
                "source_page": commons_page,
                "direct_url": direct_url,
                "license": license_name,
                "description": source.description,
            }
        )

    with MANIFEST_PATH.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=["filename", "source_page", "direct_url", "license", "description"],
        )
        writer.writeheader()
        writer.writerows(rows)

    print(f"Downloaded {len(rows)} images to {RAW_DIR}")
    print(f"Manifest saved to {MANIFEST_PATH}")


if __name__ == "__main__":
    main()
