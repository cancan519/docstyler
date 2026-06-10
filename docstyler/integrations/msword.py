from __future__ import annotations

from pathlib import Path
from typing import Optional


class MsWordUnavailable(RuntimeError):
    pass


def _require_windows() -> None:
    import platform

    if platform.system().lower() != "windows":
        raise MsWordUnavailable("Microsoft Word integration is only available on Windows.")


def get_word_app():
    _require_windows()
    try:
        import win32com.client  # type: ignore
    except Exception as e:  # noqa: BLE001
        raise MsWordUnavailable("pywin32 is required for Microsoft Word integration.") from e

    return win32com.client.Dispatch("Word.Application")


def resave_as_docx(input_path: str | Path, output_path: str | Path | None = None) -> Path:
    """
    Open a document in Word and re-save as .docx (repair path).
    """
    src = Path(input_path)
    if not src.exists():
        raise FileNotFoundError(str(src))

    dst = Path(output_path) if output_path is not None else src.with_suffix(".resaved.docx")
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


def locate_in_word(
    docx_path: str | Path,
    *,
    source: str,
    index: int,
    table_path: tuple[int, int, int] | None = None,
    preview: str | None = None,
) -> None:
    p = Path(docx_path)
    if not p.exists():
        raise FileNotFoundError(str(p))
    if p.suffix.lower() != ".docx":
        raise ValueError("docx_path must be a .docx file")

    word = get_word_app()
    word.Visible = True
    doc = None
    try:
        doc = word.Documents.Open(str(p))
        doc.Activate()

        def _try_find_in_range(rng, text: str) -> bool:  # noqa: ANN001
            try:
                find = rng.Find
                find.ClearFormatting()
                find.Text = text
                return bool(find.Execute())
            except Exception:
                return False

        pv = (preview or "").strip()
        pv_short = pv[:30] if pv else ""

        if str(source).lower() == "table" and table_path is not None:
            t_i, r_i, c_i = table_path
            try:
                table = doc.Tables(t_i + 1)
                cell = table.Cell(r_i + 1, c_i + 1)
                rng = cell.Range
                if pv_short and _try_find_in_range(rng, pv_short):
                    word.Selection.Range.Select()
                else:
                    rng.Select()
                return
            except Exception:
                pass

        if str(source).lower() == "body":
            try:
                if 0 <= int(index) < int(doc.Paragraphs.Count):
                    doc.Paragraphs(int(index) + 1).Range.Select()
                    return
            except Exception:
                pass

        if pv_short:
            try:
                rng = doc.Content
                if _try_find_in_range(rng, pv_short):
                    word.Selection.Range.Select()
                    return
            except Exception:
                pass
    finally:
        try:
            if doc is not None:
                doc.Activate()
        except Exception:
            pass
