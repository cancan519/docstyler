import yaml
from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH


def pt_to_cm(pt):
    return round(pt * 0.0352778, 2)


def extract_page_settings(doc):
    section = doc.sections[0]

    return {
        "size": "A4",
        "orientation": "portrait",
        "margin": {
            "top": section.top_margin.pt,
            "bottom": section.bottom_margin.pt,
            "left": section.left_margin.pt,
            "right": section.right_margin.pt
        },
        "header": {
            "distance": section.header_distance.pt
        },
        "footer": {
            "distance": section.footer_distance.pt
        }
    }


def get_alignment_name(alignment):
    mapping = {
        WD_ALIGN_PARAGRAPH.LEFT: "left",
        WD_ALIGN_PARAGRAPH.CENTER: "center",
        WD_ALIGN_PARAGRAPH.RIGHT: "right",
        WD_ALIGN_PARAGRAPH.JUSTIFY: "justify"
    }
    return mapping.get(alignment, "left")


def extract_paragraph_format(style):

    pf = style.paragraph_format

    data = {}

    if pf.alignment:
        data["alignment"] = get_alignment_name(pf.alignment)

    if pf.line_spacing:
        try:
            data["line_spacing"] = float(pf.line_spacing)
        except:
            pass

    if pf.first_line_indent:
        data["first_line_indent_cm"] = pt_to_cm(pf.first_line_indent.pt)

    if pf.left_indent:
        data["left_indent_cm"] = pt_to_cm(pf.left_indent.pt)

    if pf.right_indent:
        data["right_indent_cm"] = pt_to_cm(pf.right_indent.pt)

    if pf.space_before:
        data["space_before_pt"] = pf.space_before.pt

    if pf.space_after:
        data["space_after_pt"] = pf.space_after.pt

    return data


def extract_font(style):

    font = style.font

    data = {}

    # 尝试获取中文字体名称
    try:
        # 从底层XML获取中文字体
        rPr = style.element.rPr
        if rPr is not None:
            # 查找所有rFonts元素
            rFonts_elements = rPr.findall('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}rFonts')
            for rFonts in rFonts_elements:
                east_asia = rFonts.get('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}eastAsia')
                if east_asia:
                    data["font"] = east_asia
                    break
                # 尝试获取其他字体设置
                ascii_font = rFonts.get('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}ascii')
                if ascii_font and "font" not in data:
                    data["font"] = ascii_font
                cs_font = rFonts.get('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}cs')
                if cs_font and "font" not in data:
                    data["font"] = cs_font
                h_ansi_font = rFonts.get('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}hAnsi')
                if h_ansi_font and "font" not in data:
                    data["font"] = h_ansi_font
    except Exception as e:
        pass

    # 如果没有中文字体，使用默认字体名称
    if "font" not in data and font.name:
        data["font"] = font.name

    # 处理字号
    if font.size:
        data["size"] = font.size.pt
    else:
        # 尝试从父样式继承字号
        try:
            if style.base_style:
                base_font = style.base_style.font
                if base_font.size:
                    data["size"] = base_font.size.pt
        except:
            pass

    # 处理粗体
    if font.bold:
        data["bold"] = True
    else:
        # 尝试从父样式继承粗体
        try:
            if style.base_style:
                base_font = style.base_style.font
                if base_font.bold:
                    data["bold"] = True
        except:
            pass

    # 添加默认字体设置
    style_name = style.name.lower()
    if "font" not in data:
        # 根据样式类型设置默认字体
        if any(keyword in style_name for keyword in ["heading", "title", "subtitle"]):
            data["font"] = "黑体"
        elif any(keyword in style_name for keyword in ["caption", "footer", "header"]):
            data["font"] = "宋体"
        else:
            data["font"] = "宋体"

    # 添加默认字号设置
    if "size" not in data:
        # 根据样式类型设置默认字号
        if "heading 1" in style_name:
            data["size"] = 16.0  # 小三
        elif "heading 2" in style_name:
            data["size"] = 14.0  # 四号
        elif "heading 3" in style_name:
            data["size"] = 12.0  # 小四
        elif any(keyword in style_name for keyword in ["caption", "footer", "header"]):
            data["size"] = 9.0  # 九号
        else:
            data["size"] = 12.0  # 小四

    return data


def extract_styles(doc):

    styles = {}

    for style in doc.styles:

        if style.type != 1:  # 1 = paragraph style
            continue

        style_name = style.name

        style_data = {}

        font = extract_font(style)
        para = extract_paragraph_format(style)

        if font:
            style_data.update(font)

        if para:
            style_data["paragraph"] = para

        if style_data:
            styles[style_name] = style_data

    # 尝试从文档段落中提取字体信息作为补充
    try:
        for paragraph in doc.paragraphs:
            for run in paragraph.runs:
                if run.font.name:
                    # 获取段落样式名称
                    style_name = paragraph.style.name
                    if style_name not in styles:
                        styles[style_name] = {}
                    if "font" not in styles[style_name]:
                        styles[style_name]["font"] = run.font.name
                    if "size" not in styles[style_name] and run.font.size:
                        styles[style_name]["size"] = run.font.size.pt
                    if "bold" not in styles[style_name] and run.font.bold:
                        styles[style_name]["bold"] = True
    except:
        pass

    return styles


def learn_template(docx_path):

    doc = Document(docx_path)

    dsl = {
        "metadata": {
            "version": "learned-2.0",
            "language": "zh-CN"
        },
        "page": extract_page_settings(doc),
        "styles": extract_styles(doc)
    }

    return dsl


def save_yaml(data, path):

    with open(path, "w", encoding="utf-8") as f:
        yaml.dump(
            data,
            f,
            allow_unicode=True,
            sort_keys=False
        )


if __name__ == "__main__":

    template = "template.docx"
    output = "template.dsl.yaml"

    dsl = learn_template(template)

    save_yaml(dsl, output)

    print("模板学习完成:", output)