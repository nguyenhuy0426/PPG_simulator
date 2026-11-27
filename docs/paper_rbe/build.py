"""Build manuscript.docx and manuscript.pdf from manuscript.md.

    python build.py --pandoc <pandoc> --tectonic <tectonic>

Needs pandoc (3.x), python-docx and, for the PDF, tectonic. The Word file follows the journal's text rules: A4,
2 cm margins, Times New Roman 12 pt, 1.5 line spacing, page numbers, no line numbers, unnumbered headings in
three levels (bold; bold italic; italic), equations as Word equations, tables made with the table function, figures
in the body of the text. Placeholders for the authors are highlighted in yellow.
"""
import argparse
import subprocess
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

HERE = Path(__file__).resolve().parent
FONT = "Times New Roman"
LINE_SPACING = 1.5       # body text; the journal pages do not agree on a value (see README.md)
WORD_TO_TEX = 13.8 / 14.5  # Word spaces 12 pt Times at 13.8 pt per single line, LaTeX at 14.5 pt: same line pitch in the PDF


def set_font(style, size=None, bold=None, italic=None):
    font = style.font
    font.name = FONT
    rpr = style.element.get_or_add_rPr()
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = OxmlElement("w:rFonts")
        rpr.append(fonts)
    for key in list(fonts.attrib):
        if "Theme" in key:
            del fonts.attrib[key]
    for name in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        fonts.set(qn(name), FONT)
    font.color.rgb = RGBColor(0, 0, 0)
    if size is not None:
        font.size = Pt(size)
    if bold is not None:
        font.bold = bold
    if italic is not None:
        font.italic = italic


def spacing(style, line, before=0, after=0, align=None, keep=None):
    fmt = style.paragraph_format
    fmt.line_spacing, fmt.space_before, fmt.space_after = line, Pt(before), Pt(after)
    if align is not None:
        fmt.alignment = align
    if keep is not None:
        fmt.keep_with_next = keep


def get_style(doc, name, kind=1, base="Normal"):
    try:
        return doc.styles[name]
    except KeyError:
        style = doc.styles.add_style(name, kind)
        if base:
            style.base_style = doc.styles[base]
        return style


def reference_doc(pandoc, path):
    path.write_bytes(subprocess.run([pandoc, "--print-default-data-file", "reference.docx"],
                                    check=True, capture_output=True).stdout)
    doc = Document(str(path))
    for style in doc.styles:
        if style.type in (1, 2) and style.element.find(qn("w:rPr")) is not None or style.name == "Normal":
            set_font(style)
    set_font(doc.styles["Normal"], 12)
    left = WD_ALIGN_PARAGRAPH.LEFT
    for name in ("Body Text", "First Paragraph"):
        set_font(get_style(doc, name), 12)
        spacing(doc.styles[name], LINE_SPACING, 0, 6, left)
    set_font(doc.styles["Title"], 14, bold=True)
    spacing(doc.styles["Title"], 1.5, 0, 12, left)
    for name, bold, italic in (("Heading 1", True, False), ("Heading 2", True, True), ("Heading 3", False, True)):
        set_font(doc.styles[name], 12, bold=bold, italic=italic)
        spacing(doc.styles[name], LINE_SPACING, 12, 0, left, keep=True)
    for name in ("Compact", "Table Caption", "Image Caption", "Caption"):
        style = get_style(doc, name)
        set_font(style, 10 if name == "Compact" else 11)
        spacing(style, 1.0 if name == "Compact" else 1.15, 2 if name == "Compact" else 6,
                2 if name == "Compact" else 8, left, keep=(name == "Table Caption") or None)
        style.font.italic = False
    ref = get_style(doc, "Reference", base="Body Text")
    set_font(ref, 10)
    spacing(ref, 1.15, 0, 3, left)
    ref.paragraph_format.left_indent, ref.paragraph_format.first_line_indent = Cm(1.0), Cm(-1.0)
    note = get_style(doc, "TableNote", base="Body Text")
    set_font(note, 9)
    spacing(note, 1.0, 2, 10, left)
    mark = get_style(doc, "Placeholder", kind=2, base=None)
    mark.font.highlight_color = WD_COLOR_INDEX.YELLOW
    for section in doc.sections:
        section.page_width, section.page_height = Cm(21.0), Cm(29.7)
        section.left_margin = section.right_margin = section.top_margin = section.bottom_margin = Cm(2.0)
    doc.save(str(path))


def border(parent, tag, edges):
    node = parent.find(qn(tag))
    if node is None:
        node = OxmlElement(tag)
        parent.append(node)
    for edge, size in edges.items():
        el = node.find(qn(f"w:{edge}"))
        if el is None:
            el = OxmlElement(f"w:{edge}")
            node.append(el)
        el.set(qn("w:val"), "single" if size else "nil")
        el.set(qn("w:sz"), str(size or 0))
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "000000")


def finish_docx(path):
    doc = Document(str(path))
    for table in doc.tables:
        border(table._tbl.tblPr, "w:tblBorders", dict(top=8, bottom=8, left=0, right=0, insideH=0, insideV=0))
        for cell in table.rows[0].cells:
            border(cell._tc.get_or_add_tcPr(), "w:tcBorders", dict(bottom=6))
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    run.font.bold = True
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    for run in paragraph.runs:
                        run.font.size = Pt(9.5)
    for section in doc.sections:
        section.page_width, section.page_height = Cm(21.0), Cm(29.7)
        section.left_margin = section.right_margin = section.top_margin = section.bottom_margin = Cm(2.0)
        paragraph = section.footer.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = paragraph.add_run()
        for kind, text in (("begin", None), (None, "PAGE"), ("end", None)):
            if kind:
                el = OxmlElement("w:fldChar")
                el.set(qn("w:fldCharType"), kind)
            else:
                el = OxmlElement("w:instrText")
                el.set(qn("xml:space"), "preserve")
                el.text = text
            run._r.append(el)
    doc.core_properties.author = ""
    doc.core_properties.last_modified_by = ""
    doc.save(str(path))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pandoc", default="pandoc")
    parser.add_argument("--tectonic", default="tectonic")
    parser.add_argument("--no-pdf", action="store_true")
    args = parser.parse_args()
    source = "markdown+autolink_bare_uris"
    reference = HERE/"reference.docx"
    reference_doc(args.pandoc, reference)
    common = [args.pandoc, "manuscript.md", "-f", source, "--lua-filter", "filters.lua", "--resource-path", "."]
    subprocess.run([*common, "-o", "manuscript.docx", "--reference-doc", str(reference)], check=True, cwd=HERE)
    finish_docx(HERE/"manuscript.docx")
    print("wrote manuscript.docx")
    if not args.no_pdf:
        subprocess.run([*common, "-o", "manuscript.pdf", "--pdf-engine", args.tectonic, "-H", "header.tex",
                        "-V", "documentclass=article", "-V", "fontsize=12pt", "-V", "geometry:a4paper,margin=2cm",
                        "-V", f"linestretch={LINE_SPACING * WORD_TO_TEX:.2f}", "-V", "mainfont=Liberation Serif", "-V", "colorlinks=true",
                        "-V", "linkcolor=black", "-V", "urlcolor=black", "-V", "citecolor=black"],
                       check=True, cwd=HERE)
        print("wrote manuscript.pdf")


if __name__ == "__main__":
    main()
