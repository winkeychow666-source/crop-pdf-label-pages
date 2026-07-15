# Crop PDF Label Pages for Codex

A reusable Codex skill for cropping PDF pages to exact label dimensions. It supports fixed geometric crops and automatic detection of one barcode label plus its associated text on repeated-label A4 sheets.

## Repository layout

```text
skills/crop-pdf-label-pages/
├── SKILL.md
├── agents/openai.yaml
├── requirements.txt
└── scripts/crop_pdf_pages.py
```

## Install from this private repository

The GitHub account used on the target machine must have access to this repository.

The easiest option is to ask Codex:

```text
Use skill-installer to install crop-pdf-label-pages from the private GitHub repository
winkeychow666-source/crop-pdf-label-pages at path skills/crop-pdf-label-pages.
```

For a direct installation, authenticate GitHub first and force the installer's Git method:

```bash
gh auth login
gh auth setup-git

python3 ~/.codex/skills/.system/skill-installer/scripts/install-skill-from-github.py \
  --repo winkeychow666-source/crop-pdf-label-pages \
  --path skills/crop-pdf-label-pages \
  --method git
```

The skill is installed into `~/.codex/skills/crop-pdf-label-pages` and becomes available to Codex on the next turn.

## Manual installation

```bash
gh repo clone winkeychow666-source/crop-pdf-label-pages
mkdir -p ~/.codex/skills
cp -R crop-pdf-label-pages/skills/crop-pdf-label-pages ~/.codex/skills/
```

Install the Python dependencies if the selected Python runtime does not already provide them:

```bash
python3 -m pip install -r ~/.codex/skills/crop-pdf-label-pages/requirements.txt
```

## Example

```bash
python3 ~/.codex/skills/crop-pdf-label-pages/scripts/crop_pdf_pages.py \
  input.pdf output.pdf --width 150 --height 75 --anchor center
```

For repeated barcode labels on A4 pages:

```bash
python3 ~/.codex/skills/crop-pdf-label-pages/scripts/crop_pdf_pages.py \
  input.pdf output.pdf --width 150 --height 75 --auto-label
```
