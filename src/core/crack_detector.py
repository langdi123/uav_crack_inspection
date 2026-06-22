"""Baseline crack detection and quantification.

This module provides a lightweight, fully automated baseline that can run
without a trained neural network. It is intended as the first working crack
inspection stage before replacing the detector with U-Net/Attention U-Net.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from pathlib import Path
from random import Random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


@dataclass(frozen=True)
class CrackMetrics:
    area_px: int
    length_px: int
    average_width_px: float
    max_width_px: int
    component_count: int
    severity_level: str


@dataclass(frozen=True)
class CrackDetectionResult:
    image_path: Path
    original_rgb: np.ndarray
    mask: np.ndarray
    skeleton: np.ndarray
    metrics: CrackMetrics


class CrackDetector:
    """Detect dark, thin crack-like regions on concrete or wall surfaces."""

    def __init__(
        self,
        min_component_area: int = 80,
        threshold_scale: float = 1.05,
        max_image_side: int | None = 1200,
    ) -> None:
        self.min_component_area = min_component_area
        self.threshold_scale = threshold_scale
        self.max_image_side = max_image_side

    def detect(self, image_path: str | Path) -> CrackDetectionResult:
        image_path = Path(image_path)
        original = Image.open(image_path).convert("RGB")
        if self.max_image_side and max(original.size) > self.max_image_side:
            original.thumbnail((self.max_image_side, self.max_image_side))
        gray = original.convert("L")

        mask = self._extract_crack_mask(gray)
        mask = self._remove_small_components(mask, min_area=self.min_component_area)
        skeleton = self._skeletonize(mask)
        metrics = self._calculate_metrics(mask, skeleton)

        return CrackDetectionResult(
            image_path=image_path,
            original_rgb=np.asarray(original),
            mask=mask,
            skeleton=skeleton,
            metrics=metrics,
        )

    def quantify_mask(
        self,
        image_path: str | Path,
        mask_path: str | Path | None = None,
        mask: np.ndarray | None = None,
        clean_mask: bool = True,
    ) -> CrackDetectionResult:
        """Quantify a model-provided crack mask with the baseline metrics."""
        if mask_path is None and mask is None:
            raise ValueError("Either mask_path or mask must be provided.")

        image_path = Path(image_path)
        original = Image.open(image_path).convert("RGB")
        if self.max_image_side and max(original.size) > self.max_image_side:
            original.thumbnail((self.max_image_side, self.max_image_side))

        binary_mask = self._load_external_mask(
            mask_path=Path(mask_path) if mask_path is not None else None,
            mask=mask,
            target_size=original.size,
        )
        if clean_mask:
            binary_mask = self._remove_small_components(binary_mask, min_area=self.min_component_area)
        skeleton = self._skeletonize(binary_mask)
        metrics = self._calculate_metrics(binary_mask, skeleton)

        return CrackDetectionResult(
            image_path=image_path,
            original_rgb=np.asarray(original),
            mask=binary_mask,
            skeleton=skeleton,
            metrics=metrics,
        )

    def ensure_demo_image(self, output_path: str | Path) -> Path:
        """Create a repeatable concrete-wall crack image if no sample exists."""
        output_path = Path(output_path)
        if output_path.exists():
            return output_path

        output_path.parent.mkdir(parents=True, exist_ok=True)
        rng = Random(42)
        width, height = 900, 560

        base = np.full((height, width), 178, dtype=np.float32)
        noise = np.array([[rng.gauss(0, 9) for _ in range(width)] for _ in range(height)], dtype=np.float32)
        gradient_x = np.linspace(-12, 10, width, dtype=np.float32)
        gradient_y = np.linspace(8, -8, height, dtype=np.float32)[:, None]
        texture = np.clip(base + noise + gradient_x + gradient_y, 90, 235).astype(np.uint8)

        image = Image.fromarray(texture, mode="L").convert("RGB")
        draw = ImageDraw.Draw(image)

        # Main crack and small branches, shaped like a wall-surface structural crack.
        main_crack = [
            (120, 95),
            (185, 135),
            (240, 205),
            (330, 245),
            (410, 320),
            (520, 350),
            (615, 430),
            (760, 490),
        ]
        draw.line(main_crack, fill=(34, 34, 34), width=7, joint="curve")
        draw.line(main_crack, fill=(10, 10, 10), width=3, joint="curve")

        branches = [
            [(245, 205), (220, 275), (185, 340)],
            [(410, 320), (430, 255), (470, 205)],
            [(520, 350), (585, 315), (655, 285)],
            [(615, 430), (590, 485), (550, 525)],
        ]
        for branch in branches:
            draw.line(branch, fill=(45, 45, 45), width=4, joint="curve")
            draw.line(branch, fill=(15, 15, 15), width=2, joint="curve")

        # Light stains and construction texture.
        for _ in range(90):
            x = rng.randint(0, width - 1)
            y = rng.randint(0, height - 1)
            radius = rng.randint(2, 9)
            shade = rng.randint(135, 205)
            draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=(shade, shade, shade))

        image = image.filter(ImageFilter.GaussianBlur(radius=0.35))
        image.save(output_path)
        return output_path

    def _extract_crack_mask(self, gray: Image.Image) -> np.ndarray:
        background = gray.filter(ImageFilter.GaussianBlur(radius=11))
        gray_arr = np.asarray(gray, dtype=np.float32)
        bg_arr = np.asarray(background, dtype=np.float32)
        dark_response = bg_arr - gray_arr

        threshold = dark_response.mean() + dark_response.std() * self.threshold_scale
        dark_limit = np.percentile(gray_arr, 42)
        mask = (dark_response > threshold) & (gray_arr < dark_limit)

        mask_img = Image.fromarray((mask * 255).astype(np.uint8), mode="L")
        mask_img = mask_img.filter(ImageFilter.MaxFilter(size=3))
        mask_img = mask_img.filter(ImageFilter.MinFilter(size=3))
        return np.asarray(mask_img, dtype=np.uint8) > 0

    @staticmethod
    def _load_external_mask(
        mask_path: Path | None,
        mask: np.ndarray | None,
        target_size: tuple[int, int],
    ) -> np.ndarray:
        if mask_path is not None:
            mask_image = Image.open(mask_path).convert("L")
        else:
            mask_array = np.asarray(mask)
            if mask_array.ndim == 3:
                mask_array = mask_array.max(axis=2)
            mask_image = Image.fromarray(mask_array.astype(np.uint8), mode="L")

        if mask_image.size != target_size:
            mask_image = mask_image.resize(target_size, resample=Image.NEAREST)
        return np.asarray(mask_image, dtype=np.uint8) > 0

    def _remove_small_components(self, mask: np.ndarray, min_area: int) -> np.ndarray:
        height, width = mask.shape
        visited = np.zeros_like(mask, dtype=bool)
        cleaned = np.zeros_like(mask, dtype=bool)

        for y in range(height):
            for x in range(width):
                if visited[y, x] or not mask[y, x]:
                    continue

                component: list[tuple[int, int]] = []
                queue: deque[tuple[int, int]] = deque([(y, x)])
                visited[y, x] = True

                while queue:
                    cy, cx = queue.popleft()
                    component.append((cy, cx))
                    for ny in range(max(0, cy - 1), min(height, cy + 2)):
                        for nx in range(max(0, cx - 1), min(width, cx + 2)):
                            if not visited[ny, nx] and mask[ny, nx]:
                                visited[ny, nx] = True
                                queue.append((ny, nx))

                if len(component) >= min_area and self._is_crack_like_component(component):
                    for cy, cx in component:
                        cleaned[cy, cx] = True

        return cleaned

    @staticmethod
    def _is_crack_like_component(component: list[tuple[int, int]]) -> bool:
        ys = [point[0] for point in component]
        xs = [point[1] for point in component]
        height = max(ys) - min(ys) + 1
        width = max(xs) - min(xs) + 1
        long_side = max(width, height)
        short_side = max(1, min(width, height))
        aspect_ratio = long_side / short_side
        fill_ratio = len(component) / (width * height)
        return aspect_ratio >= 2.2 or fill_ratio <= 0.35

    def _skeletonize(self, mask: np.ndarray) -> np.ndarray:
        image = mask.copy().astype(np.uint8)
        changed = True

        while changed:
            changed = False
            for step in (0, 1):
                to_remove: list[tuple[int, int]] = []
                for y in range(1, image.shape[0] - 1):
                    for x in range(1, image.shape[1] - 1):
                        if image[y, x] == 0:
                            continue

                        p2 = image[y - 1, x]
                        p3 = image[y - 1, x + 1]
                        p4 = image[y, x + 1]
                        p5 = image[y + 1, x + 1]
                        p6 = image[y + 1, x]
                        p7 = image[y + 1, x - 1]
                        p8 = image[y, x - 1]
                        p9 = image[y - 1, x - 1]
                        neighbors = [p2, p3, p4, p5, p6, p7, p8, p9]
                        neighbor_count = sum(neighbors)
                        transitions = sum(
                            neighbors[i] == 0 and neighbors[(i + 1) % 8] == 1
                            for i in range(8)
                        )

                        if not (2 <= neighbor_count <= 6 and transitions == 1):
                            continue
                        if step == 0:
                            if p2 * p4 * p6 == 0 and p4 * p6 * p8 == 0:
                                to_remove.append((y, x))
                        else:
                            if p2 * p4 * p8 == 0 and p2 * p6 * p8 == 0:
                                to_remove.append((y, x))

                if to_remove:
                    changed = True
                    for y, x in to_remove:
                        image[y, x] = 0

        return image.astype(bool)

    def _calculate_metrics(self, mask: np.ndarray, skeleton: np.ndarray) -> CrackMetrics:
        area_px = int(mask.sum())
        length_px = int(skeleton.sum())
        average_width_px = area_px / length_px if length_px else 0.0
        max_width_px = self._estimate_max_width(mask, skeleton)
        component_count = self._count_components(mask)
        severity_level = self._classify_severity(length_px, average_width_px, component_count)

        return CrackMetrics(
            area_px=area_px,
            length_px=length_px,
            average_width_px=average_width_px,
            max_width_px=max_width_px,
            component_count=component_count,
            severity_level=severity_level,
        )

    def _estimate_max_width(self, mask: np.ndarray, skeleton: np.ndarray) -> int:
        if not skeleton.any():
            return 0
        max_width = 1
        points = np.argwhere(skeleton)
        for y, x in points[:: max(1, len(points) // 500)]:
            radius = 1
            while radius < 30:
                y0 = max(0, y - radius)
                y1 = min(mask.shape[0], y + radius + 1)
                x0 = max(0, x - radius)
                x1 = min(mask.shape[1], x + radius + 1)
                window = mask[y0:y1, x0:x1]
                if not window.all():
                    break
                radius += 1
            max_width = max(max_width, radius * 2 - 1)
        return max_width

    def _count_components(self, mask: np.ndarray) -> int:
        height, width = mask.shape
        visited = np.zeros_like(mask, dtype=bool)
        count = 0
        for y in range(height):
            for x in range(width):
                if visited[y, x] or not mask[y, x]:
                    continue
                count += 1
                queue: deque[tuple[int, int]] = deque([(y, x)])
                visited[y, x] = True
                while queue:
                    cy, cx = queue.popleft()
                    for ny in range(max(0, cy - 1), min(height, cy + 2)):
                        for nx in range(max(0, cx - 1), min(width, cx + 2)):
                            if not visited[ny, nx] and mask[ny, nx]:
                                visited[ny, nx] = True
                                queue.append((ny, nx))
        return count

    @staticmethod
    def _classify_severity(length_px: int, average_width_px: float, component_count: int) -> str:
        if length_px > 650 or average_width_px > 6.0 or component_count >= 5:
            return "重度"
        if length_px > 300 or average_width_px > 3.0 or component_count >= 3:
            return "中度"
        if length_px > 0:
            return "轻度"
        return "未检出"
