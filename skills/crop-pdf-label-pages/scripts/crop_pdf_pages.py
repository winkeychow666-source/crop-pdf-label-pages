#!/usr/bin/env python3
"""Crop PDF pages to a fixed page box size in points."""

from __future__ import annotations

import argparse
import math
import shutil
import sys
from typing import Any
from pathlib import Path

try:
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import RectangleObject
except ImportError as exc:  # pragma: no cover - exercised by missing envs
    raise SystemExit(
        "Missing dependency: pypdf. Use the Codex bundled Python runtime or install pypdf."
    ) from exc


ANCHORS = ("center", "top-left", "top-right", "bottom-left", "bottom-right")


def _is_black(value) -> bool:
    return value in (0, 0.0, (0,), (0.0,), [0], [0.0], (0, 0, 0), (0.0, 0.0, 0.0), [0, 0, 0], [0.0, 0.0, 0.0])


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Crop every page of a PDF to an exact width and height in points."
    )
    parser.add_argument("input_pdf", type=Path)
    parser.add_argument("output_pdf", type=Path)
    parser.add_argument("--width", type=float, required=True, help="Crop width in points.")
    parser.add_argument("--height", type=float, required=True, help="Crop height in points.")
    parser.add_argument(
        "--anchor",
        choices=ANCHORS,
        default="center",
        help="Initial placement of the crop rectangle.",
    )
    parser.add_argument(
        "--x-offset",
        type=float,
        default=0.0,
        help="Horizontal offset in points after anchoring; positive moves right.",
    )
    parser.add_argument(
        "--y-offset",
        type=float,
        default=0.0,
        help="Vertical offset in points after anchoring; positive moves up.",
    )
    parser.add_argument(
        "--pages",
        default="all",
        help="Pages to crop, 1-based. Use 'all', '1,3,5', or ranges like '1-4,7'.",
    )
    parser.add_argument(
        "--in-place",
        action="store_true",
        help="Allow output path to match input path by writing through a temporary file.",
    )
    parser.add_argument(
        "--auto-label",
        action="store_true",
        help=(
            "Detect one complete barcode label on each page, including its text, "
            "and center that content inside the requested crop size."
        ),
    )
    parser.add_argument(
        "--no-auto-label-verify",
        action="store_true",
        help="Disable source-to-output label correspondence checks for --auto-label.",
    )
    return parser.parse_args()


def parse_pages(spec: str, total_pages: int) -> set[int]:
    if spec == "all":
        return set(range(total_pages))

    pages: set[int] = set()
    for chunk in spec.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        if "-" in chunk:
            start_text, end_text = chunk.split("-", 1)
            start = int(start_text)
            end = int(end_text)
            if start > end:
                raise ValueError(f"Invalid descending page range: {chunk}")
            pages.update(range(start - 1, end))
        else:
            pages.add(int(chunk) - 1)

    invalid = sorted(page + 1 for page in pages if page < 0 or page >= total_pages)
    if invalid:
        raise ValueError(f"Page numbers out of range: {invalid}")
    return pages


def anchored_lower_left(
    page_width: float,
    page_height: float,
    crop_width: float,
    crop_height: float,
    anchor: str,
) -> tuple[float, float]:
    if crop_width > page_width or crop_height > page_height:
        raise ValueError(
            f"Crop size {crop_width:g} x {crop_height:g} pt exceeds "
            f"page size {page_width:g} x {page_height:g} pt"
        )

    if anchor == "center":
        return (page_width - crop_width) / 2, (page_height - crop_height) / 2
    if anchor == "top-left":
        return 0, page_height - crop_height
    if anchor == "top-right":
        return page_width - crop_width, page_height - crop_height
    if anchor == "bottom-left":
        return 0, 0
    if anchor == "bottom-right":
        return page_width - crop_width, 0
    raise ValueError(f"Unsupported anchor: {anchor}")


def group_nearby(values: list[dict[str, Any]], key, tolerance: float) -> list[list[dict[str, Any]]]:
    groups: list[list[dict[str, Any]]] = []
    for item in sorted(values, key=key):
        item_value = key(item)
        if not groups or abs(item_value - key(groups[-1][0])) > tolerance:
            groups.append([item])
        else:
            groups[-1].append(item)
    return groups


def barcode_clusters(page) -> list[dict[str, Any]]:
    bars = []
    for rect in page.rects:
        width = float(rect["x1"] - rect["x0"])
        height = float(rect["bottom"] - rect["top"])
        color = rect.get("non_stroking_color")
        if 15 <= height <= 60 and 0 < width <= 8 and (color is None or _is_black(color)):
            bars.append(rect)

    clusters: list[dict[str, Any]] = []
    for row in group_nearby(bars, lambda r: (float(r["top"]) + float(r["bottom"])) / 2, 8):
        row = sorted(row, key=lambda r: float(r["x0"]))
        current: list[dict[str, Any]] = []
        current_right = -math.inf
        for bar in row:
            gap = float(bar["x0"]) - current_right
            if current and gap > 12:
                clusters.append(cluster_bbox(current))
                current = []
            current.append(bar)
            current_right = max(current_right, float(bar["x1"]))
        if current:
            clusters.append(cluster_bbox(current))

    return [
        cluster
        for cluster in clusters
        if cluster["count"] >= 15
        and (cluster["x1"] - cluster["x0"]) >= 40
        and (cluster["bottom"] - cluster["top"]) >= 20
    ]


def barcode_signature(items: list[dict[str, Any]]) -> tuple[tuple[float, float], ...]:
    ordered = sorted(items, key=lambda item: (float(item["x0"]), float(item["x1"])))
    left = min(float(item["x0"]) for item in ordered)
    return tuple(
        (round(float(item["x0"]) - left, 2), round(float(item["x1"]) - float(item["x0"]), 2))
        for item in ordered
    )


def cluster_bbox(items: list[dict[str, Any]]) -> dict[str, Any]:
    ordered = sorted(items, key=lambda item: (float(item["x0"]), float(item["x1"])))
    return {
        "x0": min(float(item["x0"]) for item in items),
        "top": min(float(item["top"]) for item in items),
        "x1": max(float(item["x1"]) for item in items),
        "bottom": max(float(item["bottom"]) for item in items),
        "count": len(items),
        "signature": barcode_signature(ordered),
    }


def fit_interval(
    content_min: float,
    content_max: float,
    crop_size: float,
    page_size: float,
) -> float:
    content_size = content_max - content_min
    if content_size > crop_size:
        raise ValueError(
            f"Detected content size {content_size:g} pt exceeds crop size {crop_size:g} pt"
        )

    centered = (content_min + content_max - crop_size) / 2
    lower = max(0.0, content_max - crop_size)
    upper = min(page_size - crop_size, content_min)
    if lower > upper:
        return min(max(centered, 0.0), page_size - crop_size)
    return min(max(centered, lower), upper)


def label_words_for_cluster(page, cluster: dict[str, Any], next_row_top: float) -> list[dict[str, Any]]:
    return [
        word
        for word in page.extract_words(x_tolerance=1, y_tolerance=3, keep_blank_chars=False)
        if cluster["x0"] - 6 <= (float(word["x0"]) + float(word["x1"])) / 2 <= cluster["x1"] + 6
        and cluster["bottom"] - 1 <= float(word["top"]) < next_row_top - 2
    ]


def word_signature(words: list[dict[str, Any]]) -> tuple[str, ...]:
    return tuple(
        word["text"]
        for word in sorted(words, key=lambda word: (round(float(word["top"]), 2), float(word["x0"])))
    )


def detect_label_crop_top_origin(page, crop_width: float, crop_height: float) -> tuple[float, float, dict[str, Any]]:
    clusters = barcode_clusters(page)
    if not clusters:
        raise ValueError("No barcode-like vector clusters found on the page.")

    row_tops = sorted({round(cluster["top"], 3) for cluster in clusters})
    candidates = []

    for cluster in sorted(clusters, key=lambda c: (c["top"], c["x0"])):
        later_rows = [top for top in row_tops if top > cluster["top"] + 10]
        next_row_top = min(later_rows) if later_rows else float(page.height)
        text_items = label_words_for_cluster(page, cluster, next_row_top)
        if not text_items:
            continue

        x0 = min([cluster["x0"], *(float(word["x0"]) for word in text_items)])
        x1 = max([cluster["x1"], *(float(word["x1"]) for word in text_items)])
        top = min([cluster["top"], *(float(word["top"]) for word in text_items)])
        bottom = max([cluster["bottom"], *(float(word["bottom"]) for word in text_items)])
        if x1 - x0 <= crop_width and bottom - top <= crop_height:
            left = fit_interval(x0, x1, crop_width, float(page.width))
            crop_top = fit_interval(top, bottom, crop_height, float(page.height))
            fully_centered = (
                0 <= (x0 + x1 - crop_width) / 2 <= float(page.width) - crop_width
                and 0 <= (top + bottom - crop_height) / 2 <= float(page.height) - crop_height
            )
            candidates.append(
                {
                    "left": left,
                    "top": crop_top,
                    "content_x0": x0,
                    "content_top": top,
                    "content_x1": x1,
                    "content_bottom": bottom,
                    "fully_centered": fully_centered,
                    "barcode_signature": cluster["signature"],
                    "barcode_count": cluster["count"],
                    "text_signature": word_signature(text_items),
                }
            )

    if not candidates:
        raise ValueError("Found barcodes, but no complete barcode-and-text label fits inside the crop size.")

    candidates.sort(key=lambda c: (not c["fully_centered"], c["content_top"], c["content_x0"]))
    best = candidates[0]
    return best["left"], best["top"], best


def clusters_inside_crop(page, left: float, top: float, width: float, height: float) -> list[dict[str, Any]]:
    right = left + width
    bottom = top + height
    tolerance = 0.05
    return [
        cluster
        for cluster in barcode_clusters(page)
        if cluster["x0"] >= left - tolerance
        and cluster["x1"] <= right + tolerance
        and cluster["top"] >= top - tolerance
        and cluster["bottom"] <= bottom + tolerance
    ]


def words_inside_crop(page, left: float, top: float, width: float, height: float) -> list[dict[str, Any]]:
    right = left + width
    bottom = top + height
    tolerance = 0.05
    return [
        word
        for word in page.extract_words(x_tolerance=1, y_tolerance=3, keep_blank_chars=False)
        if float(word["x0"]) >= left - tolerance
        and float(word["x1"]) <= right + tolerance
        and float(word["top"]) >= top - tolerance
        and float(word["bottom"]) <= bottom + tolerance
    ]


def verify_label_selection(page, page_number: int, selection: dict[str, Any], width: float, height: float) -> None:
    left = float(selection["left"])
    top = float(selection["top"])
    visible_clusters = clusters_inside_crop(page, left, top, width, height)
    matching_clusters = [
        cluster
        for cluster in visible_clusters
        if cluster["signature"] == selection["barcode_signature"]
    ]
    if len(matching_clusters) != 1:
        raise ValueError(
            f"Auto-label verification failed on page {page_number}: "
            f"expected 1 matching source barcode in crop, found {len(matching_clusters)}."
        )
    if len(visible_clusters) != 1:
        raise ValueError(
            f"Auto-label verification failed on page {page_number}: "
            f"crop contains {len(visible_clusters)} complete source barcodes."
        )

    selected_text = selection["text_signature"]
    crop_text = word_signature(words_inside_crop(page, left, top, width, height))
    missing_text = [word for word in selected_text if word not in crop_text]
    if missing_text:
        raise ValueError(
            f"Auto-label verification failed on page {page_number}: "
            f"crop is missing selected text words {missing_text!r}."
        )


def verify_output_boxes(output_pdf: Path, expected_boxes: list[tuple[float, float, float, float]], width: float, height: float) -> None:
    reader = PdfReader(str(output_pdf))
    if len(reader.pages) != len(expected_boxes):
        raise ValueError(
            f"Output verification failed: expected {len(expected_boxes)} pages, found {len(reader.pages)}."
        )

    for page_number, (page, expected) in enumerate(zip(reader.pages, expected_boxes, strict=True), start=1):
        box = page.mediabox
        actual_width = float(box.width)
        actual_height = float(box.height)
        if round(actual_width, 3) != round(width, 3) or round(actual_height, 3) != round(height, 3):
            raise ValueError(
                f"Output verification failed on page {page_number}: "
                f"size is {actual_width:g} x {actual_height:g} pt, expected {width:g} x {height:g} pt."
            )
        actual = tuple(float(value) for value in (box.left, box.bottom, box.right, box.top))
        expected_values = tuple(float(value) for value in expected)
        if any(abs(actual_value - expected_value) > 0.01 for actual_value, expected_value in zip(actual, expected_values, strict=True)):
            raise ValueError(
                f"Output verification failed on page {page_number}: "
                f"media box {tuple(round(value, 3) for value in actual)} does not match "
                f"selected source box {tuple(round(value, 3) for value in expected_values)}."
            )


def auto_label_boxes(
    input_pdf: Path,
    width: float,
    height: float,
    verify: bool = True,
) -> list[tuple[float, float, float, float]]:
    try:
        import pdfplumber
    except ImportError as exc:  # pragma: no cover - exercised by missing envs
        raise SystemExit(
            "Missing dependency: pdfplumber. Use the Codex bundled Python runtime or install pdfplumber."
        ) from exc

    boxes: list[tuple[float, float, float, float]] = []
    with pdfplumber.open(str(input_pdf)) as pdf:
        for page_number, page in enumerate(pdf.pages, start=1):
            left, top, content = detect_label_crop_top_origin(page, width, height)
            if verify:
                verify_label_selection(page, page_number, content, width, height)
            bottom = float(page.height) - top - height
            boxes.append((left, bottom, left + width, bottom + height))
            print(
                "auto-label page "
                f"{page_number}: content "
                f"{content['content_x0']:.2f},{content['content_top']:.2f} "
                f"to {content['content_x1']:.2f},{content['content_bottom']:.2f}; "
                f"crop {left:.2f},{top:.2f} to {left + width:.2f},{top + height:.2f} top-origin"
            )
            if verify:
                text = " ".join(content["text_signature"])
                print(
                    "auto-label verify page "
                    f"{page_number}: source barcode bars={content['barcode_count']} text={text!r}"
                )
    return boxes


def crop_page_to_rect(page, rect_values: tuple[float, float, float, float]):
    rect = RectangleObject(rect_values)
    page.cropbox = rect
    page.mediabox = rect
    page.trimbox = rect
    page.artbox = rect
    page.bleedbox = rect


def crop_page(page, width: float, height: float, anchor: str, x_offset: float, y_offset: float):
    media = page.mediabox
    original_left = float(media.left)
    original_bottom = float(media.bottom)
    page_width = float(media.width)
    page_height = float(media.height)

    left, bottom = anchored_lower_left(page_width, page_height, width, height, anchor)
    left += original_left + x_offset
    bottom += original_bottom + y_offset
    right = left + width
    top = bottom + height

    page_bounds = (
        original_left,
        original_bottom,
        original_left + page_width,
        original_bottom + page_height,
    )
    if left < page_bounds[0] or bottom < page_bounds[1] or right > page_bounds[2] or top > page_bounds[3]:
        raise ValueError(
            "Crop rectangle falls outside the page after offsets: "
            f"[{left:g}, {bottom:g}, {right:g}, {top:g}]"
        )

    crop_page_to_rect(page, (left, bottom, right, top))


def main() -> int:
    args = parse_args()
    if args.width <= 0 or args.height <= 0:
        raise SystemExit("--width and --height must be positive.")
    if not args.input_pdf.exists():
        raise SystemExit(f"Input PDF not found: {args.input_pdf}")

    same_path = args.input_pdf.resolve() == args.output_pdf.resolve()
    if same_path and not args.in_place:
        raise SystemExit("Input and output paths match. Add --in-place to overwrite safely.")

    reader = PdfReader(str(args.input_pdf))
    pages_to_crop = parse_pages(args.pages, len(reader.pages))
    verify_auto_label = args.auto_label and not args.no_auto_label_verify
    detected_boxes = (
        auto_label_boxes(args.input_pdf, args.width, args.height, verify=verify_auto_label)
        if args.auto_label
        else []
    )
    writer = PdfWriter()

    for index, page in enumerate(reader.pages):
        if index in pages_to_crop:
            if args.auto_label:
                crop_page_to_rect(page, detected_boxes[index])
            else:
                crop_page(page, args.width, args.height, args.anchor, args.x_offset, args.y_offset)
        writer.add_page(page)

    target = args.output_pdf
    temp_target = target.with_suffix(target.suffix + ".tmp") if same_path else target
    temp_target.parent.mkdir(parents=True, exist_ok=True)
    with temp_target.open("wb") as output_file:
        writer.write(output_file)
    if same_path:
        shutil.move(str(temp_target), str(target))

    if verify_auto_label:
        verify_output_boxes(target, detected_boxes, args.width, args.height)
        print("auto-label output verification passed")

    print(f"Wrote {target}")
    for index, page in enumerate(PdfReader(str(target)).pages, start=1):
        box = page.mediabox
        print(f"page {index}: {float(box.width):g} x {float(box.height):g} pt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
