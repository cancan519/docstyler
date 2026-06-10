from __future__ import annotations

import io
import logging
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

log = logging.getLogger(__name__)

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
NUMBERING_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering"


def _w(tag: str) -> str:
    return f"{{{W_NS}}}{tag}"


def _rel(tag: str) -> str:
    return f"{{{REL_NS}}}{tag}"


def _ct(tag: str) -> str:
    return f"{{{CT_NS}}}{tag}"


def _lvl_text_for_ilvl(ilvl: int) -> str:
    parts = [f"%{i + 1}" for i in range(ilvl + 1)]
    return ".".join(parts) + "."


def _build_numbering_fragment(*, abstract_id: int, num_id: int, max_level: int) -> bytes:
    root = ET.Element(_w("numbering"))
    abst = ET.SubElement(root, _w("abstractNum"))
    abst.set(_w("abstractNumId"), str(abstract_id))
    ET.SubElement(abst, _w("multiLevelType")).set(_w("val"), "multilevel")
    for ilvl in range(max(1, min(max_level, 9))):
        lvl = ET.SubElement(abst, _w("lvl"))
        lvl.set(_w("ilvl"), str(ilvl))
        ET.SubElement(lvl, _w("start")).set(_w("val"), "1")
        ET.SubElement(lvl, _w("numFmt")).set(_w("val"), "decimal")
        ET.SubElement(lvl, _w("lvlText")).set(_w("val"), _lvl_text_for_ilvl(ilvl))
        ET.SubElement(lvl, _w("lvlJc")).set(_w("val"), "left")
        ppr = ET.SubElement(lvl, _w("pPr"))
        ind = ET.SubElement(ppr, _w("ind"))
        left = 720 * (ilvl + 1)
        ind.set(_w("left"), str(left))
        ind.set(_w("hanging"), str(360))

    num = ET.SubElement(root, _w("num"))
    num.set(_w("numId"), str(num_id))
    ET.SubElement(num, _w("abstractNumId")).set(_w("val"), str(abstract_id))

    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _next_num_ids(numbering_bytes: bytes | None) -> tuple[int, int]:
    if not numbering_bytes:
        return 1, 1
    try:
        root = ET.fromstring(numbering_bytes)
        max_abs = 0
        max_num = 0
        for el in root:
            tag = el.tag.split("}")[-1]
            if tag == "abstractNum":
                v = el.get(_w("abstractNumId"))
                if v and v.isdigit():
                    max_abs = max(max_abs, int(v))
            elif tag == "num":
                v = el.get(_w("numId"))
                if v and v.isdigit():
                    max_num = max(max_num, int(v))
        return max_abs + 1, max_num + 1
    except ET.ParseError:
        return 99, 99


def _merge_numbering(existing: bytes | None, fragment_root: ET.Element) -> bytes:
    if not existing:
        return ET.tostring(fragment_root, encoding="utf-8", xml_declaration=True)
    root = ET.fromstring(existing)
    for child in list(fragment_root):
        root.append(child)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _patch_styles_for_headings(styles_bytes: bytes, num_id: int, max_level: int) -> bytes:
    root = ET.fromstring(styles_bytes)
    targets: dict[str, int] = {}
    for ilvl in range(max_level):
        for sid, nm in (
            (f"Heading{ilvl + 1}", ilvl),
            (f"heading{ilvl + 1}", ilvl),
        ):
            targets[sid.lower()] = ilvl

    for st in root.findall(f".//{{{W_NS}}}style"):
        sid = st.get(_w("styleId"))
        if not sid:
            continue
        name_el = st.find(f"{{{W_NS}}}name")
        name_val = (name_el.get(_w("val")) if name_el is not None else "") or ""
        key = sid.lower()
        ilvl: int | None = None
        if key in targets:
            ilvl = targets[key]
        else:
            m = re.match(r"heading\s*(\d+)", name_val, re.I)
            if m:
                n = int(m.group(1))
                if 1 <= n <= max_level:
                    ilvl = n - 1
        if ilvl is None:
            continue
        ppr = st.find(f"{{{W_NS}}}pPr")
        if ppr is None:
            ppr = ET.SubElement(st, _w("pPr"))
        for old in ppr.findall(f"{{{W_NS}}}numPr"):
            ppr.remove(old)
        npr = ET.SubElement(ppr, _w("numPr"))
        ET.SubElement(npr, _w("ilvl")).set(_w("val"), str(ilvl))
        ET.SubElement(npr, _w("numId")).set(_w("val"), str(num_id))

    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _read_zip(path: Path) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    with zipfile.ZipFile(path, "r") as z:
        for n in z.namelist():
            if n.endswith("/"):
                continue
            out[n] = z.read(n)
    return out


def _write_zip(path: Path, files: dict[str, bytes]) -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in sorted(files.items()):
            z.writestr(name, data)
    path.write_bytes(buf.getvalue())


def _next_rid(rels_bytes: bytes) -> str:
    try:
        root = ET.fromstring(rels_bytes)
        mx = 0
        for rel in root.findall(f"{{{REL_NS}}}Relationship"):
            i = rel.get("Id") or ""
            m = re.match(r"rId(\d+)", i)
            if m:
                mx = max(mx, int(m.group(1)))
        return f"rId{mx + 1}"
    except ET.ParseError:
        return "rId10"


def apply_multilevel_numbering_xml(docx_path: str | Path, *, max_level: int = 3) -> bool:
    """
    Best-effort: append multilevel numbering definitions and link Heading 1..N styles.
    """
    p = Path(docx_path)
    if not p.suffix.lower() == ".docx" or not p.is_file():
        return False
    ml = max(1, min(int(max_level), 9))
    files = _read_zip(p)
    doc_rels_path = "word/_rels/document.xml.rels"
    ct_path = "[Content_Types].xml"
    num_path = "word/numbering.xml"
    styles_path = "word/styles.xml"

    if styles_path not in files:
        log.warning("numbering_builder: missing styles.xml")
        return False

    numbering_bytes = files.get(num_path)
    abs_id, num_id = _next_num_ids(numbering_bytes)
    frag = ET.fromstring(_build_numbering_fragment(abstract_id=abs_id, num_id=num_id, max_level=ml))
    new_num_bytes = _merge_numbering(numbering_bytes, frag)
    files[num_path] = new_num_bytes

    if doc_rels_path in files:
        rels = files[doc_rels_path]
        root = ET.fromstring(rels)
        has_num = any(
            (el.get("Type") == NUMBERING_REL) for el in root.findall(f"{{{REL_NS}}}Relationship")
        )
        if not has_num:
            rid = _next_rid(rels)
            rel = ET.SubElement(root, _rel("Relationship"))
            rel.set("Id", rid)
            rel.set("Type", NUMBERING_REL)
            rel.set("Target", "numbering.xml")
            files[doc_rels_path] = ET.tostring(root, encoding="utf-8", xml_declaration=True)

    if ct_path in files:
        ct_root = ET.fromstring(files[ct_path])
        override_exists = any(
            (el.get("PartName") == "/word/numbering.xml") for el in ct_root.findall(f"{{{CT_NS}}}Override")
        )
        if not override_exists:
            ov = ET.SubElement(ct_root, _ct("Override"))
            ov.set("PartName", "/word/numbering.xml")
            ov.set("ContentType", "application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml")
            files[ct_path] = ET.tostring(ct_root, encoding="utf-8", xml_declaration=True)

    try:
        files[styles_path] = _patch_styles_for_headings(files[styles_path], num_id=num_id, max_level=ml)
    except ET.ParseError:
        log.warning("numbering_builder: styles.xml parse failed")
        return False

    try:
        _write_zip(p, files)
    except OSError as e:
        log.warning("numbering_builder: write failed: %s", e)
        return False
    return True
