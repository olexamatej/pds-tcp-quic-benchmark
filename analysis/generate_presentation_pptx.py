#!/usr/bin/env python3
"""Generate a PowerPoint deck from the project presentation markdown."""

from __future__ import annotations

import argparse
import re
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt


COMMENT_RE = re.compile(r"<!--(.*?)-->", re.DOTALL)
CODE_BLOCK_RE = re.compile(r"```(?:\w+)?\n(.*?)\n```", re.DOTALL)
MARKDOWN_IMAGE_RE = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")
HTML_IMAGE_RE = re.compile(r'<img\s+src="([^"]+)"', re.IGNORECASE)

BACKGROUND = RGBColor(249, 247, 253)
TITLE_COLOR = RGBColor(55, 36, 93)
ACCENT = RGBColor(125, 92, 214)
SECONDARY_ACCENT = RGBColor(35, 132, 131)
TEXT_COLOR = RGBColor(38, 36, 46)
MUTED = RGBColor(103, 92, 122)
CODE_FILL = RGBColor(239, 234, 249)


@dataclass
class TableSpec:
    rows: list[list[str]]
    aligns: list[str] = field(default_factory=list)


@dataclass
class SlideSpec:
    title: str
    labels: list[str] = field(default_factory=list)
    plain_lines: list[str] = field(default_factory=list)
    bullets: list[str] = field(default_factory=list)
    tables: list[TableSpec] = field(default_factory=list)
    code_blocks: list[str] = field(default_factory=list)
    image_paths: list[Path] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        default="presentation.md",
        help="Path to the markdown presentation source.",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Path to the generated .pptx file. Defaults to the input filename with a .pptx suffix.",
    )
    return parser.parse_args()


def parse_presentation(path: Path) -> list[SlideSpec]:
    text = path.read_text(encoding="utf-8")
    raw_sections = [
        section.strip() for section in text.split("\n---\n") if section.strip()
    ]
    slides: list[SlideSpec] = []

    for section in raw_sections:
        comments = []
        for match in COMMENT_RE.finditer(section):
            note = normalize_note(match.group(1))
            note_key = note.upper()
            if note_key.startswith("INFO IBA PRE MŇA") or note_key.startswith(
                "INFO IBA PRE MNA"
            ):
                continue
            comments.append(note)
        section_without_comments = COMMENT_RE.sub("", section)
        code_blocks = [
            block.strip() for block in CODE_BLOCK_RE.findall(section_without_comments)
        ]
        section_without_code = CODE_BLOCK_RE.sub("", section_without_comments)

        title = ""
        labels: list[str] = []
        plain_lines: list[str] = []
        bullets: list[str] = []
        tables: list[TableSpec] = []
        image_paths = [
            resolve_asset(path.parent, match)
            for match in MARKDOWN_IMAGE_RE.findall(section_without_comments)
        ]
        image_paths.extend(
            resolve_asset(path.parent, match)
            for match in HTML_IMAGE_RE.findall(section_without_comments)
        )

        lines = section_without_code.splitlines()
        line_index = 0
        while line_index < len(lines):
            raw_line = lines[line_index]
            stripped = raw_line.strip()
            if not stripped:
                line_index += 1
                continue
            if is_markdown_table_start(lines, line_index):
                table, line_index = parse_markdown_table(lines, line_index)
                tables.append(table)
                continue
            if stripped.startswith("## "):
                title = stripped[3:].strip()
                line_index += 1
                continue
            if stripped in {"<p>", "</p>"}:
                line_index += 1
                continue
            if stripped.startswith("<img ") or stripped.startswith("!["):
                line_index += 1
                continue
            if stripped.startswith("- "):
                bullets.append(stripped[2:].strip())
                line_index += 1
                continue
            if (
                stripped.startswith("**")
                and stripped.endswith("**")
                and len(stripped) > 4
            ):
                labels.append(stripped[2:-2].strip())
                line_index += 1
                continue
            plain_lines.append(stripped)
            line_index += 1

        if not title:
            raise ValueError(f"Missing slide title in section:\n{section[:120]}")

        slides.append(
            SlideSpec(
                title=title,
                labels=labels,
                plain_lines=plain_lines,
                bullets=bullets,
                tables=tables,
                code_blocks=code_blocks,
                image_paths=image_paths,
                notes=[note for note in comments if note],
            )
        )

    return slides


def is_markdown_table_start(lines: list[str], index: int) -> bool:
    if index + 1 >= len(lines):
        return False
    header = lines[index].strip()
    separator = lines[index + 1].strip()
    return (
        header.startswith("|")
        and header.endswith("|")
        and separator.startswith("|")
        and separator.endswith("|")
        and all(re.fullmatch(r":?-{3,}:?", cell.strip()) for cell in split_table_row(separator))
    )


def parse_markdown_table(lines: list[str], index: int) -> tuple[TableSpec, int]:
    header = split_table_row(lines[index].strip())
    separator = split_table_row(lines[index + 1].strip())
    aligns = [parse_table_alignment(cell) for cell in separator]
    rows = [[clean_table_cell(cell) for cell in header]]
    index += 2

    while index < len(lines):
        stripped = lines[index].strip()
        if not (stripped.startswith("|") and stripped.endswith("|")):
            break
        cells = [clean_table_cell(cell) for cell in split_table_row(stripped)]
        if len(cells) < len(rows[0]):
            cells.extend([""] * (len(rows[0]) - len(cells)))
        rows.append(cells[: len(rows[0])])
        index += 1

    return TableSpec(rows=rows, aligns=aligns), index


def split_table_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def parse_table_alignment(cell: str) -> str:
    stripped = cell.strip()
    if stripped.startswith(":") and stripped.endswith(":"):
        return "center"
    if stripped.endswith(":"):
        return "right"
    return "left"


def clean_table_cell(cell: str) -> str:
    cleaned = cell.strip()
    cleaned = re.sub(r"`([^`]*)`", r"\1", cleaned)
    cleaned = re.sub(r"\*\*([^*]*)\*\*", r"\1", cleaned)
    return cleaned


def normalize_note(note: str) -> str:
    lines = [line.rstrip() for line in note.strip().splitlines()]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    normalized = "\n".join(lines).strip()
    normalized = re.sub(
        r"^(Speaker Note:|Backup Q&A notes:)\s*", "", normalized, flags=re.IGNORECASE
    )
    return normalized.strip()


def resolve_asset(base_dir: Path, asset: str) -> Path:
    asset_path = Path(asset)
    if asset_path.is_absolute():
        return asset_path
    return (base_dir / asset_path).resolve()


def configure_presentation() -> Presentation:
    presentation = Presentation()
    presentation.slide_width = Inches(13.333)
    presentation.slide_height = Inches(7.5)
    return presentation


def add_background(slide) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = BACKGROUND


def add_title(slide, title: str, is_backup: bool) -> None:
    box = slide.shapes.add_textbox(
        Inches(0.55), Inches(0.35), Inches(12.1), Inches(0.6)
    )
    frame = box.text_frame
    frame.clear()
    paragraph = frame.paragraphs[0]
    run = paragraph.add_run()
    run.text = title
    run.font.name = "Aptos Display"
    run.font.size = Pt(25 if is_backup else 28)
    run.font.bold = True
    run.font.color.rgb = TITLE_COLOR
    paragraph.alignment = PP_ALIGN.LEFT

    line = slide.shapes.add_shape(
        1,  # rectangle
        Inches(0.55),
        Inches(0.95),
        Inches(2.45 if not is_backup else 1.8),
        Inches(0.06),
    )
    line.line.fill.background()
    line.fill.solid()
    line.fill.fore_color.rgb = ACCENT

    marker = slide.shapes.add_shape(
        1,
        Inches(3.08 if not is_backup else 2.48),
        Inches(0.95),
        Inches(0.42),
        Inches(0.06),
    )
    marker.line.fill.background()
    marker.fill.solid()
    marker.fill.fore_color.rgb = SECONDARY_ACCENT


def add_slide_number(slide, slide_index: int, slide_count: int) -> None:
    box = slide.shapes.add_textbox(
        Inches(11.85), Inches(7.08), Inches(0.9), Inches(0.22)
    )
    frame = box.text_frame
    frame.clear()
    paragraph = frame.paragraphs[0]
    paragraph.alignment = PP_ALIGN.RIGHT
    run = paragraph.add_run()
    run.text = f"{slide_index} / {slide_count}"
    run.font.name = "Aptos"
    run.font.size = Pt(9)
    run.font.color.rgb = MUTED


def add_title_slide_content(slide, spec: SlideSpec) -> None:
    add_title(slide, spec.title, False)
    lines = spec.plain_lines + spec.bullets
    box = slide.shapes.add_textbox(
        Inches(0.72), Inches(1.42), Inches(11.9), Inches(5.0)
    )
    frame = box.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.vertical_anchor = MSO_ANCHOR.TOP

    for index, line in enumerate(lines):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.alignment = PP_ALIGN.LEFT
        if index == 2:
            paragraph.space_before = Pt(30)
        else:
            paragraph.space_before = Pt(5 if index else 0)
        paragraph.space_after = Pt(2)

        run = paragraph.add_run()
        run.text = line
        run.font.name = "Aptos Display"
        run.font.size = Pt(21 if index < 2 else 22)
        run.font.bold = True
        run.font.color.rgb = TITLE_COLOR


def add_top_text(slide, spec: SlideSpec, lower_visual_top: float) -> None:
    top = Inches(1.12)
    left = Inches(0.7)
    width = Inches(12.0)
    height = Inches(max(lower_visual_top - 1.2, 1.0))
    box = slide.shapes.add_textbox(left, top, width, height)
    frame = box.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.vertical_anchor = MSO_ANCHOR.TOP

    first_paragraph = True
    for label in spec.labels:
        paragraph = frame.paragraphs[0] if first_paragraph else frame.add_paragraph()
        paragraph.alignment = PP_ALIGN.LEFT
        run = paragraph.add_run()
        run.text = label
        run.font.name = "Aptos Display"
        run.font.size = Pt(20)
        run.font.bold = True
        run.font.color.rgb = TITLE_COLOR
        first_paragraph = False

    for line in spec.plain_lines:
        paragraph = frame.paragraphs[0] if first_paragraph else frame.add_paragraph()
        paragraph.alignment = PP_ALIGN.LEFT
        run = paragraph.add_run()
        run.text = line
        run.font.name = "Aptos"
        run.font.size = Pt(18)
        run.font.color.rgb = TEXT_COLOR
        first_paragraph = False

    for bullet in spec.bullets:
        paragraph = frame.paragraphs[0] if first_paragraph else frame.add_paragraph()
        paragraph.level = 0
        paragraph.bullet = True
        paragraph.space_before = Pt(2)
        paragraph.space_after = Pt(0)
        paragraph.alignment = PP_ALIGN.LEFT
        run = paragraph.add_run()
        run.text = bullet
        run.font.name = "Aptos"
        run.font.size = Pt(18 if spec.image_paths else 20)
        run.font.color.rgb = TEXT_COLOR
        first_paragraph = False


def add_code_block(
    slide, code_text: str, left: float, top: float, width: float, height: float
) -> None:
    shape = slide.shapes.add_shape(
        1, Inches(left), Inches(top), Inches(width), Inches(height)
    )
    shape.line.color.rgb = RGBColor(205, 195, 232)
    shape.fill.solid()
    shape.fill.fore_color.rgb = CODE_FILL

    box = slide.shapes.add_textbox(
        Inches(left + 0.18),
        Inches(top + 0.12),
        Inches(width - 0.36),
        Inches(height - 0.24),
    )
    frame = box.text_frame
    frame.clear()
    paragraph = frame.paragraphs[0]
    paragraph.alignment = PP_ALIGN.LEFT
    run = paragraph.add_run()
    run.text = code_text
    run.font.name = "Cascadia Mono"
    run.font.size = Pt(18)
    run.font.color.rgb = TITLE_COLOR


def add_table(
    slide, table_spec: TableSpec, left: float, top: float, width: float, height: float
) -> None:
    rows = len(table_spec.rows)
    cols = len(table_spec.rows[0])
    table_shape = slide.shapes.add_table(
        rows, cols, Inches(left), Inches(top), Inches(width), Inches(height)
    )
    table = table_shape.table
    row_height = Inches(height / rows)
    for row in table.rows:
        row.height = row_height

    column_widths = get_column_widths(table_spec, width)
    for index, column_width in enumerate(column_widths):
        table.columns[index].width = Inches(column_width)

    body_font_size = get_table_font_size(rows, cols, height)
    header_font_size = min(body_font_size + 1.5, 12.5)

    for row_index, row_values in enumerate(table_spec.rows):
        for col_index, value in enumerate(row_values):
            cell = table.cell(row_index, col_index)
            row_is_change = (
                row_index > 0 and row_values[0].strip().lower().startswith("zmena")
            )
            cell.margin_left = Inches(0.06)
            cell.margin_right = Inches(0.06)
            cell.margin_top = Inches(0.03)
            cell.margin_bottom = Inches(0.03)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE

            fill = cell.fill
            fill.solid()
            if row_index == 0:
                fill.fore_color.rgb = ACCENT
            elif row_is_change and col_index == 0:
                fill.fore_color.rgb = SECONDARY_ACCENT
            elif row_is_change:
                fill.fore_color.rgb = RGBColor(226, 246, 242)
            elif row_index % 2 == 0:
                fill.fore_color.rgb = RGBColor(245, 241, 252)
            else:
                fill.fore_color.rgb = RGBColor(255, 255, 255)

            text_frame = cell.text_frame
            text_frame.clear()
            text_frame.word_wrap = True
            paragraph = text_frame.paragraphs[0]
            paragraph.alignment = get_paragraph_alignment(table_spec, col_index)
            run = paragraph.add_run()
            run.text = value
            run.font.name = "Aptos"
            run.font.size = Pt(header_font_size if row_index == 0 else body_font_size)
            run.font.bold = row_index == 0 or (row_is_change and col_index == 0)
            run.font.color.rgb = (
                RGBColor(255, 255, 255)
                if row_index == 0 or (row_is_change and col_index == 0)
                else TEXT_COLOR
            )


def get_column_widths(table_spec: TableSpec, total_width: float) -> list[float]:
    cols = len(table_spec.rows[0])
    if cols == 2:
        weights = [0.34, 0.66]
    elif cols == 3:
        weights = [0.22, 0.39, 0.39]
    elif cols == 4:
        weights = [0.25, 0.21, 0.27, 0.27]
    elif cols == 5:
        weights = [0.22, 0.19, 0.19, 0.20, 0.20]
    else:
        weights = [1 / cols] * cols
    return [total_width * weight for weight in weights]


def get_table_font_size(rows: int, cols: int, height: float) -> float:
    row_space = height / rows
    if rows >= 12:
        return 8.2
    if rows >= 9 and row_space < 0.32:
        return 7.4
    if rows >= 8:
        return 8.6
    if cols >= 5:
        return 9.4
    return 10.8


def get_paragraph_alignment(table_spec: TableSpec, col_index: int):
    if col_index >= len(table_spec.aligns):
        return PP_ALIGN.LEFT
    alignment = table_spec.aligns[col_index]
    if alignment == "right":
        return PP_ALIGN.RIGHT
    if alignment == "center":
        return PP_ALIGN.CENTER
    return PP_ALIGN.LEFT


def add_image_fit(
    slide, path: Path, left: float, top: float, width: float, height: float
) -> None:
    if path.suffix.lower() == ".svg":
        png_fallback = path.with_suffix(".png")
        if png_fallback.exists():
            path = png_fallback

    with Image.open(path) as image:
        img_width, img_height = image.size

    target_ratio = width / height
    image_ratio = img_width / img_height

    if image_ratio > target_ratio:
        render_width = width
        render_height = width / image_ratio
        render_left = left
        render_top = top + (height - render_height) / 2
    else:
        render_height = height
        render_width = height * image_ratio
        render_top = top
        render_left = left + (width - render_width) / 2

    slide.shapes.add_picture(
        str(path),
        Inches(render_left),
        Inches(render_top),
        width=Inches(render_width),
        height=Inches(render_height),
    )


def add_visuals(slide, spec: SlideSpec) -> None:
    if spec.tables:
        table_top = 1.62
        table_rows = len(spec.tables[0].rows)
        if not spec.image_paths:
            table_height = 5.45
            image_top = 0
            image_height = 0
        elif len(spec.image_paths) == 1:
            table_height = 2.05 if table_rows > 5 else 1.82
            image_top = 3.38
            image_height = 3.35
        else:
            table_height = 2.35 if table_rows > 6 else 2.05
            image_top = 4.08
            image_height = 2.72
        add_table(slide, spec.tables[0], 0.65, table_top, 12.05, table_height)

        if spec.image_paths:
            if len(spec.image_paths) >= 3:
                add_image_fit(slide, spec.image_paths[0], 0.55, image_top, 4.05, image_height)
                add_image_fit(slide, spec.image_paths[1], 4.65, image_top, 4.05, image_height)
                add_image_fit(slide, spec.image_paths[2], 8.75, image_top, 4.05, image_height)
                return
            if len(spec.image_paths) >= 2:
                add_image_fit(slide, spec.image_paths[0], 0.75, image_top, 5.95, image_height)
                add_image_fit(slide, spec.image_paths[1], 6.75, image_top, 5.95, image_height)
                return
            add_image_fit(slide, spec.image_paths[0], 0.95, image_top, 11.45, image_height)
        return

    if spec.image_paths:
        if len(spec.image_paths) == 1:
            add_image_fit(slide, spec.image_paths[0], 0.65, 2.72, 12.05, 4.15)
            return
        if len(spec.image_paths) >= 3:
            add_image_fit(slide, spec.image_paths[0], 0.55, 3.2, 4.05, 3.35)
            add_image_fit(slide, spec.image_paths[1], 4.65, 3.2, 4.05, 3.35)
            add_image_fit(slide, spec.image_paths[2], 8.75, 3.2, 4.05, 3.35)
            return
        if len(spec.image_paths) >= 2:
            add_image_fit(slide, spec.image_paths[0], 0.75, 3.05, 5.95, 3.75)
            add_image_fit(slide, spec.image_paths[1], 6.75, 3.05, 5.95, 3.75)
            return

    if spec.code_blocks:
        add_code_block(slide, spec.code_blocks[0], 0.95, 3.25, 11.1, 1.55)


def add_notes(slide, notes: list[str]) -> None:
    if not notes:
        return

    try:
        notes_slide = slide.notes_slide
        text_frame = notes_slide.notes_text_frame
        text_frame.clear()
        first_paragraph = True
        for note in notes:
            for line in note.splitlines():
                stripped = line.strip()
                if not stripped:
                    continue
                paragraph = (
                    text_frame.paragraphs[0]
                    if first_paragraph
                    else text_frame.add_paragraph()
                )
                paragraph.text = stripped
                first_paragraph = False
    except Exception:
        # Speaker notes are optional; keep deck generation working even if the
        # local python-pptx version cannot edit notes slides.
        return


def build_slide(
    presentation: Presentation, spec: SlideSpec, slide_index: int, slide_count: int
) -> None:
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    add_background(slide)
    if slide_index == 1:
        add_title_slide_content(slide, spec)
        add_notes(slide, spec.notes)
        return
    add_title(slide, spec.title, spec.title.startswith(("Backup", "Záloha")))
    lower_visual_top = 1.55 if spec.tables else 3.0 if (spec.image_paths or spec.code_blocks) else 6.2
    add_top_text(slide, spec, lower_visual_top)
    add_visuals(slide, spec)
    add_slide_number(slide, slide_index, slide_count)
    add_notes(slide, spec.notes)


def generate_presentation(input_path: Path, output_path: Path) -> None:
    slides = parse_presentation(input_path)
    presentation = configure_presentation()
    for index, spec in enumerate(slides, 1):
        build_slide(presentation, spec, index, len(slides))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    presentation.save(output_path)


def main() -> None:
    args = parse_args()
    input_path = Path(args.input).resolve()
    output_path = (
        Path(args.output).resolve() if args.output else input_path.with_suffix(".pptx")
    )
    generate_presentation(input_path, output_path)
    print(f"Saved PowerPoint deck to {output_path}")


if __name__ == "__main__":
    main()
