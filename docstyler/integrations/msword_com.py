from __future__ import annotations

from pathlib import Path
from typing import Optional

from docstyler.integrations.msword import MsWordUnavailable, get_word_app


def convert_doc_to_docx(input_path: str | Path, output_path: str | Path | None = None) -> Path:
    src = Path(input_path)
    if not src.exists():
        raise FileNotFoundError(str(src))
    if src.suffix.lower() != ".doc":
        raise ValueError("input must be a .doc file")

    dst = Path(output_path) if output_path is not None else src.with_suffix(".docx")
    if dst.suffix.lower() != ".docx":
        dst = dst.with_suffix(".docx")

    word = get_word_app()
    word.Visible = False
    try:
        doc = word.Documents.Open(str(src))
        try:
            wdFormatXMLDocument = 16
            doc.SaveAs(str(dst), FileFormat=wdFormatXMLDocument)
        finally:
            doc.Close(False)
    finally:
        word.Quit()

    return dst


def update_toc(docx_path: str | Path) -> None:
    p = Path(docx_path)
    if not p.exists():
        raise FileNotFoundError(str(p))
    if p.suffix.lower() != ".docx":
        raise ValueError("docx_path must be a .docx file")

    word = get_word_app()
    word.Visible = False
    try:
        doc = word.Documents.Open(str(p))
        try:
            tocs = doc.TablesOfContents
            if tocs.Count >= 1:
                for i in range(1, tocs.Count + 1):
                    tocs(i).Update()
            doc.Save()
        finally:
            doc.Close(False)
    finally:
        word.Quit()


def update_all_fields(docx_path: str | Path) -> None:
    p = Path(docx_path)
    if not p.exists():
        raise FileNotFoundError(str(p))
    if p.suffix.lower() != ".docx":
        raise ValueError("docx_path must be a .docx file")

    word = get_word_app()
    word.Visible = False
    try:
        doc = word.Documents.Open(str(p))
        try:
            try:
                doc.Fields.Update()
            except Exception:
                pass
            try:
                tocs = doc.TablesOfContents
                if tocs.Count >= 1:
                    for i in range(1, tocs.Count + 1):
                        tocs(i).Update()
            except Exception:
                pass
            doc.Save()
        finally:
            doc.Close(False)
    finally:
        word.Quit()


def ensure_toc(
    docx_path: str | Path,
    *,
    max_level: int = 3,
    title: str = "目录",
    generate_if_missing: bool = True,
) -> None:
    p = Path(docx_path)
    if not p.exists():
        raise FileNotFoundError(str(p))
    if p.suffix.lower() != ".docx":
        raise ValueError("docx_path must be a .docx file")

    word = get_word_app()
    word.Visible = False
    try:
        doc = word.Documents.Open(str(p))
        try:
            tocs = doc.TablesOfContents
            if tocs.Count >= 1:
                for i in range(1, tocs.Count + 1):
                    tocs(i).Update()
                doc.Fields.Update()
                doc.Save()
                return

            if not generate_if_missing:
                return

            insert_range = None
            try:
                for i in range(1, doc.Paragraphs.Count + 1):
                    t = (doc.Paragraphs(i).Range.Text or "").strip()
                    if t.replace("\r", "").replace("\n", "") == title:
                        insert_range = doc.Paragraphs(i).Range
                        break
            except Exception:
                insert_range = None

            if insert_range is None:
                r0 = doc.Range(0, 0)
                r0.InsertBefore(title + "\r")
                insert_range = doc.Paragraphs(1).Range

            r = insert_range.Duplicate
            r.Collapse(0)
            r.InsertAfter("\r")
            r.Collapse(0)
            doc.TablesOfContents.Add(Range=r, UseHeadingStyles=True, UpperHeadingLevel=1, LowerHeadingLevel=int(max_level))
            doc.Fields.Update()
            doc.Save()
        finally:
            doc.Close(False)
    finally:
        word.Quit()


def apply_multilevel_heading_numbering(
    docx_path: str | Path,
    *,
    max_level: int = 3,
    styles: Optional[list[str]] = None,
) -> None:
    p = Path(docx_path)
    if not p.exists():
        raise FileNotFoundError(str(p))
    if p.suffix.lower() != ".docx":
        raise ValueError("docx_path must be a .docx file")

    if styles is None:
        styles = [f"Heading {i}" for i in range(1, int(max_level) + 1)]

    word = get_word_app()
    word.Visible = False
    try:
        doc = word.Documents.Open(str(p))
        try:
            lt = doc.ListTemplates.Add(True)
            for lvl in range(1, int(max_level) + 1):
                try:
                    l = lt.ListLevels(lvl)
                    l.ResetOnHigher = lvl - 1
                    fmt = ".".join([f"%{i}" for i in range(1, lvl + 1)]) + " "
                    l.NumberFormat = fmt
                    l.TrailingCharacter = 0
                    l.NumberStyle = 0
                    l.NumberPosition = word.CentimetersToPoints(0)
                    l.TextPosition = word.CentimetersToPoints(0.75)
                    l.TabPosition = word.CentimetersToPoints(0.75)
                    l.LinkedStyle = styles[lvl - 1] if (lvl - 1) < len(styles) else f"Heading {lvl}"
                except Exception:
                    continue
            doc.Fields.Update()
            doc.Save()
        finally:
            doc.Close(False)
    finally:
        word.Quit()


def apply_caption_chapter_numbering(
    docx_path: str | Path,
    *,
    figure_label: str = "图",
    table_label: str = "表",
    chapter_heading_style: str = "Heading 1",
    separator: str = "-",
) -> None:
    p = Path(docx_path)
    if not p.exists():
        raise FileNotFoundError(str(p))
    if p.suffix.lower() != ".docx":
        raise ValueError("docx_path must be a .docx file")

    word = get_word_app()
    word.Visible = False
    try:
        doc = word.Documents.Open(str(p))
        try:
            try:
                import win32com.client  # type: ignore

                c = win32com.client.constants
            except Exception:
                c = None

            for label_name in ("Figure", "Table", figure_label, table_label):
                try:
                    lbl = word.CaptionLabels(label_name)
                    try:
                        lbl.IncludeChapterNumber = True  # type: ignore[attr-defined]
                    except Exception:
                        try:
                            word.Options.IncludeChapterNumber = True  # type: ignore[attr-defined]
                        except Exception:
                            pass
                    try:
                        lbl.ChapterStyleLevel = 1
                    except Exception:
                        pass
                    try:
                        lbl.Separator = separator  # type: ignore[attr-defined]
                    except Exception:
                        pass
                except Exception:
                    continue

            try:
                doc.Fields.Update()
            except Exception:
                pass
            try:
                for i in range(1, doc.TablesOfFigures.Count + 1):
                    doc.TablesOfFigures(i).Update()
            except Exception:
                pass
            doc.Save()
        finally:
            doc.Close(False)
    finally:
        word.Quit()


def apply_basic_section_pagination(
    docx_path: str | Path,
    *,
    split_at_text: str = "正文",
) -> None:
    p = Path(docx_path)
    if not p.exists():
        raise FileNotFoundError(str(p))
    if p.suffix.lower() != ".docx":
        raise ValueError("docx_path must be a .docx file")

    word = get_word_app()
    word.Visible = False
    try:
        doc = word.Documents.Open(str(p))
        try:
            import win32com.client  # type: ignore

            c = win32com.client.constants

            split_range = None
            for i in range(1, doc.Paragraphs.Count + 1):
                txt = (doc.Paragraphs(i).Range.Text or "").strip()
                if split_at_text and split_at_text in txt:
                    split_range = doc.Paragraphs(i).Range
                    break
            if split_range is not None:
                r = split_range.Duplicate
                r.Collapse(c.wdCollapseStart)
                r.InsertBreak(c.wdSectionBreakNextPage)

            if doc.Sections.Count >= 1:
                s1 = doc.Sections(1)
                s1.Headers(c.wdHeaderFooterPrimary).PageNumbers.RestartNumberingAtSection = True
                s1.Headers(c.wdHeaderFooterPrimary).PageNumbers.StartingNumber = 1
                s1.Headers(c.wdHeaderFooterPrimary).PageNumbers.NumberStyle = c.wdPageNumberStyleLowercaseRoman
                try:
                    s1.PageSetup.DifferentFirstPageHeaderFooter = True
                except Exception:
                    pass

            if doc.Sections.Count >= 2:
                s2 = doc.Sections(2)
                s2.Headers(c.wdHeaderFooterPrimary).PageNumbers.RestartNumberingAtSection = True
                s2.Headers(c.wdHeaderFooterPrimary).PageNumbers.StartingNumber = 1
                s2.Headers(c.wdHeaderFooterPrimary).PageNumbers.NumberStyle = c.wdPageNumberStyleArabic

            try:
                doc.Fields.Update()
            except Exception:
                pass
            doc.Save()
        finally:
            doc.Close(False)
    finally:
        word.Quit()
