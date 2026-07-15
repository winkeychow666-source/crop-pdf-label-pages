---
name: crop-pdf-label-pages
description: Crop or resize PDF page boxes for small label/sticker layouts, especially workflows like opening a PDF in PDFgear, choosing Crop Pages, setting width and height in points such as 150 pt by 75 pt, applying to all pages, and saving. Use when Codex needs to crop PDFs to exact label dimensions, batch-crop pages, or reproduce the demonstrated PDFgear crop-page workflow.
---

# Crop PDF Label Pages

## Overview

Use this skill to crop PDF pages to exact point dimensions for label and sticker output. Prefer the bundled script for reliable, repeatable edits; use PDFgear only when the crop region must be chosen visually.

The recorded workflow was: open a PDF from Finder/SynologyDrive, open it in PDFgear, click `剪裁页面` / Crop Pages, set width to `150 pt`, set height to `75 pt`, confirm/save, then return to Finder.

## Quick Start

Use the script when the requested crop size and placement are known.

For A4 sheets that contain repeated barcode labels, prefer `--auto-label`. It detects one complete barcode block plus its associated text and centers that detected label content inside the requested output size:

```bash
python3 <skill-directory>/scripts/crop_pdf_pages.py \
  原文.pdf 标签-原文.pdf --width 150 --height 75 --auto-label
```

When using `--auto-label`, name outputs as `标签-原文.pdf`. The script validates that the output media box maps back to the selected source barcode on the original A4 page, and that the selected barcode's associated text is included. Keep this validation enabled unless debugging a PDF parser issue.

For simple geometric crops, use an explicit anchor:

```bash
python3 <skill-directory>/scripts/crop_pdf_pages.py \
  input.pdf output.pdf --width 150 --height 75 --anchor center
```

Use `--anchor` to choose where the crop box is placed on each page: `center`, `top-left`, `top-right`, `bottom-left`, or `bottom-right`. Add `--x-offset` and `--y-offset` in points to nudge the crop region after anchoring.

## Workflow

1. Identify the input PDF and desired output path. Avoid overwriting the source unless the user explicitly asks.
2. Confirm dimensions are in PDF points. If the user gives inches, multiply by 72. If the user gives millimeters, multiply by `72 / 25.4`.
3. If the PDF is an A4 sheet of repeated barcode labels, set the output name to `标签-原文.pdf` and run `scripts/crop_pdf_pages.py` with `--auto-label` so the crop contains one complete barcode and the matching text. Otherwise run it with the requested width, height, anchor, and offsets.
4. For `--auto-label`, require the script to print `auto-label output verification passed`. This confirms the output box corresponds to the selected barcode region in the source A4 page and includes that label's text. For geometric crops, verify the resulting page boxes with the script output or a PDF inspection/rendering step when visual placement matters.
5. If the user wants the same PDFgear behavior demonstrated in the recording, use PDFgear only for manual visual placement: open the PDF, choose `剪裁页面`, set width/height fields, optionally check `应用于所有页`, click `好的`, and save.

## Script Notes

`scripts/crop_pdf_pages.py` uses `pypdf`; `--auto-label` also uses `pdfplumber`. If the active Python environment is missing either package, install the bundled requirements:

```bash
python3 -m pip install -r <skill-directory>/requirements.txt
```

When Codex Desktop exposes a bundled Python runtime, prefer that runtime, but discover its path on the current machine rather than assuming a user-specific absolute path. The script sets the crop box and media box to the requested rectangle, so downstream tools treat the page as the new label size.

The script prints the final dimensions for every processed page. Treat those printed dimensions as the first validation signal. For `--auto-label`, also treat `auto-label output verification passed` as required validation.
