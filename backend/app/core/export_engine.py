"""Multi-Format Office & Visual Export Engine for AI Workroom.

Exports any AI response (Markdown text + tables + bullet points) on demand into:
- Word (.docx)
- Excel (.xlsx)
- PowerPoint (.pptx)
- JPEG Image (.jpeg / .jpg) — Vietnamese Unicode rendered card
- Markdown (.md)
"""
from __future__ import annotations

import io
import re
import textwrap
from datetime import datetime
from pathlib import Path
from typing import Any


SUPPORTED_FORMATS = {
    "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", ".docx"),
    "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx"),
    "excel": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx"),
    "pptx": ("application/vnd.openxmlformats-officedocument.presentationml.presentation", ".pptx"),
    "powerpoint": ("application/vnd.openxmlformats-officedocument.presentationml.presentation", ".pptx"),
    "jpeg": ("image/jpeg", ".jpeg"),
    "jpg": ("image/jpeg", ".jpeg"),
    "md": ("text/markdown; charset=utf-8", ".md"),
    "markdown": ("text/markdown; charset=utf-8", ".md"),
}


def _safe_stem(title: str) -> str:
    stem = re.sub(r"[^a-zA-Z0-9_\-\u00C0-\u1EF9 ]+", "", (title or "AI_Workroom_Export").strip())
    stem = re.sub(r"\s+", "_", stem).strip("_")[:48]
    return stem or "AI_Workroom_Export"


def _parse_markdown_blocks(content: str) -> list[dict[str, Any]]:
    """Splits Markdown into headings, bullet lists, tables, and paragraphs."""
    blocks: list[dict[str, Any]] = []
    lines = (content or "").splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        stripped = line.strip()
        if not stripped:
            i += 1
            continue
        # Markdown Table
        if stripped.startswith("|") and stripped.endswith("|") and stripped.count("|") >= 2:
            tbl_lines: list[str] = []
            while i < len(lines) and lines[i].strip().startswith("|") and lines[i].strip().endswith("|"):
                tbl_lines.append(lines[i].strip())
                i += 1
            rows: list[list[str]] = []
            for tl in tbl_lines:
                cells = [c.strip() for c in tl.strip("|").split("|")]
                if all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in cells if c):
                    continue
                rows.append(cells)
            if rows:
                blocks.append({"type": "table", "rows": rows})
            continue
        # Heading
        m_h = re.match(r"^(#{1,4})\s+(.+)$", stripped)
        if m_h:
            blocks.append({"type": "heading", "level": len(m_h.group(1)), "text": m_h.group(2).strip()})
            i += 1
            continue
        # Bullet
        m_b = re.match(r"^[-*•]\s+(.+)$", stripped)
        if m_b:
            blocks.append({"type": "bullet", "text": m_b.group(1).strip()})
            i += 1
            continue
        # Normal paragraph
        blocks.append({"type": "paragraph", "text": stripped})
        i += 1
    return blocks


def _export_docx(title: str, content: str) -> bytes:
    from docx import Document  # type: ignore

    doc = Document()
    doc.add_heading(title, level=0)
    doc.add_paragraph(f"Xuất từ AI Workroom · {datetime.now().strftime('%d/%m/%Y %H:%M')}")

    for blk in _parse_markdown_blocks(content):
        btype = blk["type"]
        if btype == "heading":
            doc.add_heading(blk["text"], level=min(3, blk["level"]))
        elif btype == "bullet":
            doc.add_paragraph(blk["text"], style="List Bullet")
        elif btype == "table":
            rows = blk["rows"]
            ncols = max(len(r) for r in rows)
            table = doc.add_table(rows=len(rows), cols=ncols)
            table.style = "Table Grid"
            for r_idx, row in enumerate(rows):
                for c_idx in range(ncols):
                    val = row[c_idx] if c_idx < len(row) else ""
                    cell = table.cell(r_idx, c_idx)
                    cell.text = val
                    if r_idx == 0 and cell.paragraphs and cell.paragraphs[0].runs:
                        cell.paragraphs[0].runs[0].bold = True
        else:
            doc.add_paragraph(blk["text"])

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _export_xlsx(title: str, content: str) -> bytes:
    import openpyxl  # type: ignore
    from openpyxl.styles import Font, PatternFill  # type: ignore

    wb = openpyxl.Workbook()
    blocks = _parse_markdown_blocks(content)
    tables = [b["rows"] for b in blocks if b["type"] == "table"]

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="1F2937", end_color="1F2937", fill_type="solid")

    if tables:
        for idx, rows in enumerate(tables):
            ws = wb.active if idx == 0 else wb.create_sheet(title=f"Bang_{idx + 1}")
            if idx == 0:
                ws.title = "Bang_1"
            for r_idx, row in enumerate(rows, start=1):
                for c_idx, val in enumerate(row, start=1):
                    cell = ws.cell(row=r_idx, column=c_idx, value=val)
                    if r_idx == 1:
                        cell.font = header_font
                        cell.fill = header_fill
            for col in ws.columns:
                max_len = max((len(str(c.value or "")) for c in col), default=10)
                ws.column_dimensions[col[0].column_letter].width = min(52, max(12, max_len + 4))
        # Also include full text summary sheet
        ws_txt = wb.create_sheet(title="Noi_dung")
        ws_txt.cell(row=1, column=1, value=title).font = Font(bold=True, size=13)
        for line_idx, line in enumerate((content or "").splitlines(), start=3):
            ws_txt.cell(row=line_idx, column=1, value=line)
        ws_txt.column_dimensions["A"].width = 96
    else:
        ws = wb.active
        ws.title = "Bao_cao"
        ws.cell(row=1, column=1, value=title).font = Font(bold=True, size=13)
        ws.cell(row=2, column=1, value=f"Xuất lúc: {datetime.now().strftime('%d/%m/%Y %H:%M')}")
        for line_idx, line in enumerate((content or "").splitlines(), start=4):
            ws.cell(row=line_idx, column=1, value=line)
        ws.column_dimensions["A"].width = 96

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _export_pptx(title: str, content: str) -> bytes:
    from pptx import Presentation  # type: ignore
    from pptx.util import Inches, Pt  # type: ignore

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # Slide 1: Cover Slide
    cover = prs.slides.add_slide(prs.slide_layouts[0])
    if cover.shapes.title:
        cover.shapes.title.text = title
    if len(cover.placeholders) > 1:
        cover.placeholders[1].text = f"AI Workroom · {datetime.now().strftime('%d/%m/%Y %H:%M')}"

    blocks = _parse_markdown_blocks(content)
    # Group blocks into slides by headings or every 7 items
    sections: list[dict[str, Any]] = []
    current_sec: dict[str, Any] = {"title": title, "items": []}
    for blk in blocks:
        if blk["type"] == "heading":
            if current_sec["items"]:
                sections.append(current_sec)
            current_sec = {"title": blk["text"], "items": []}
        else:
            current_sec["items"].append(blk)
            if len(current_sec["items"]) >= 7:
                sections.append(current_sec)
                current_sec = {"title": f"{current_sec['title']} (tiếp)", "items": []}
    if current_sec["items"]:
        sections.append(current_sec)
    if not sections:
        sections.append({"title": title, "items": [{"type": "paragraph", "text": content[:800]}]})

    for sec in sections[:25]:
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        if slide.shapes.title:
            slide.shapes.title.text = sec["title"][:90]
        tf = slide.placeholders[1].text_frame if len(slide.placeholders) > 1 else None
        first_p = True
        for item in sec["items"]:
            if item["type"] == "table":
                rows = item["rows"][:8]
                ncols = max(len(r) for r in rows)
                tbl_shape = slide.shapes.add_table(
                    len(rows), ncols, Inches(0.7), Inches(3.8), Inches(11.9), Inches(2.8)
                )
                for r_i, r in enumerate(rows):
                    for c_i in range(ncols):
                        tbl_shape.table.cell(r_i, c_i).text = (r[c_i] if c_i < len(r) else "")[:120]
            elif tf is not None:
                p = tf.paragraphs[0] if first_p else tf.add_paragraph()
                first_p = False
                p.text = item["text"][:320]
                p.font.size = Pt(16)

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def _load_vn_font(size: int):
    from PIL import ImageFont  # type: ignore

    candidates = [
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        "/System/Library/Fonts/SFNS.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if Path(path).is_file():
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _export_jpeg(title: str, content: str) -> bytes:
    from PIL import Image, ImageDraw  # type: ignore

    width = 1280
    pad_x = 56
    title_font = _load_vn_font(34)
    meta_font = _load_vn_font(18)
    body_font = _load_vn_font(22)

    wrapped_lines: list[str] = []
    for raw_line in (content or "").splitlines():
        clean = raw_line.replace("**", "").replace("### ", "").replace("## ", "").replace("# ", "").strip()
        if not clean:
            wrapped_lines.append("")
            continue
        for wline in textwrap.wrap(clean, width=82):
            wrapped_lines.append(wline)
        if len(wrapped_lines) >= 65:
            wrapped_lines.append("... (Xem bản đầy đủ bằng định dạng DOCX / Markdown)")
            break

    line_h = 34
    height = max(720, 190 + len(wrapped_lines) * line_h + 70)
    img = Image.new("RGB", (width, height), color=(18, 17, 15))
    draw = ImageDraw.Draw(img)

    # Top accent bar & header
    draw.rectangle([0, 0, width, 10], fill=(182, 232, 120))
    draw.text((pad_x, 38), title[:72], fill=(243, 239, 232), font=title_font)
    draw.text(
        (pad_x, 88),
        f"AI Workroom · MacBook Pro M4 Pro · {datetime.now().strftime('%d/%m/%Y %H:%M')}",
        fill=(165, 198, 126),
        font=meta_font,
    )
    draw.line([(pad_x, 128), (width - pad_x, 128)], fill=(58, 52, 46), width=2)

    y = 152
    for line in wrapped_lines:
        if line:
            draw.text((pad_x, y), line, fill=(228, 223, 215), font=body_font)
        y += line_h

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92, optimize=True)
    return buf.getvalue()


def _export_markdown(title: str, content: str) -> bytes:
    header = f"# {title}\n\n> Xuất từ AI Workroom · {datetime.now().strftime('%d/%m/%Y %H:%M')}\n\n---\n\n"
    return (header + (content or "")).encode("utf-8")


def export_document(fmt: str, *, title: str, content: str) -> tuple[bytes, str, str]:
    """Returns (raw_bytes, mime_type, filename) for docx, xlsx, pptx, jpeg, or md."""
    key = (fmt or "md").strip().lower()
    if key not in SUPPORTED_FORMATS:
        raise ValueError(f"Định dạng '{fmt}' chưa hỗ trợ. Hỗ trợ: docx, xlsx, pptx, jpeg, md.")
    mime, ext = SUPPORTED_FORMATS[key]
    stem = _safe_stem(title)
    filename = f"{stem}{ext}"

    if key == "docx":
        data = _export_docx(title, content)
    elif key in ("xlsx", "excel"):
        data = _export_xlsx(title, content)
    elif key in ("pptx", "powerpoint"):
        data = _export_pptx(title, content)
    elif key in ("jpeg", "jpg"):
        data = _export_jpeg(title, content)
    else:
        data = _export_markdown(title, content)
    return data, mime, filename
