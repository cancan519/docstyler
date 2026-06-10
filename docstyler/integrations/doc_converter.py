from __future__ import annotations

import logging
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

log = logging.getLogger(__name__)


def convert_doc_to_docx_fallback(input_path: Path, output_path: Optional[Path] = None) -> Optional[Path]:
    """
    Try pandoc -> LibreOffice soffice -> Word COM (msword_com).
    Returns output .docx path or None if all fail.
    """
    src = Path(input_path)
    if not src.exists():
        raise FileNotFoundError(str(src))
    if src.suffix.lower() != ".doc":
        return src
    dst = Path(output_path) if output_path is not None else src.with_suffix(".converted.docx")
    if dst.suffix.lower() != ".docx":
        dst = dst.with_suffix(".docx")

    # 1) pandoc
    try:
        subprocess.run(
            ["pandoc", str(src), "-o", str(dst)],
            capture_output=True,
            text=True,
            timeout=120,
            check=True,
        )
        if dst.is_file() and dst.stat().st_size > 0:
            return dst
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        log.info("doc_converter: pandoc failed: %s", e)

    # 2) LibreOffice headless
    soffice = _soffice_exe()
    if soffice:
        tmpd = Path(tempfile.mkdtemp(prefix="docstyler_lo_"))
        try:
            subprocess.run(
                [str(soffice), "--headless", "--convert-to", "docx", "--outdir", str(tmpd), str(src)],
                capture_output=True,
                text=True,
                timeout=180,
                check=False,
            )
            outs = list(tmpd.glob("*.docx"))
            if outs and outs[0].is_file() and outs[0].stat().st_size > 0:
                shutil.copy2(outs[0], dst)
                return dst
        except OSError as e:
            log.info("doc_converter: LibreOffice failed: %s", e)
        finally:
            try:
                for p in tmpd.glob("*"):
                    p.unlink(missing_ok=True)
                tmpd.rmdir()
            except OSError:
                pass

    # 3) Word COM
    try:
        from docstyler.integrations import msword_com

        return msword_com.convert_doc_to_docx(src, dst)
    except Exception as e:  # noqa: BLE001
        log.info("doc_converter: Word COM failed: %s", e)
    return None


def _soffice_exe() -> Optional[Path]:
    import shutil

    for name in ("soffice", "soffice.bin"):
        p = shutil.which(name)
        if p:
            return Path(p)
    return None
