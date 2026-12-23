"""Generate a single-page A4 Word (.docx) resume matching the exact PDF layout and styling."""

from __future__ import annotations

import os
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

ROOT_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DOCX = ROOT_DIR / "public" / "Arya_Vardhan_Gelli_Resume.docx"
OUTPUT_DOCX_ROOT = ROOT_DIR / "Arya_Vardhan_Gelli_Resume.docx"

# A4 portrait (210mm x 297mm) matching @page { size: A4 portrait; margin: 8.5mm 12mm; }
PAGE_W = 11906
PAGE_H = 16838
MARGIN_TOP = 482       # 8.5mm
MARGIN_BOTTOM = 482    # 8.5mm
MARGIN_LEFT = 680      # 12mm
MARGIN_RIGHT = 680     # 12mm
CONTENT_W = PAGE_W - MARGIN_LEFT - MARGIN_RIGHT  # 10546 twips

FONT_SANS = "Segoe UI"
FONT_MONO = "Consolas"

INK_BLACK = "0A0A0A"
INK_DARK = "262626"     # neutral-800
INK_BODY = "171717"     # neutral-900
ACCENT_RED = "991B1B"   # red-800
CARD_BG = "FAFAFA"      # neutral-50
CARD_BORDER = "D4D4D4"  # neutral-300
RULE_HEADER = "0A0A0A"  # neutral-950
RULE_SECTION = "A3A3A3" # neutral-400


class RelRegistry:
    """Tracks external hyperlinks for word/_rels/document.xml.rels."""

    def __init__(self) -> None:
        self._rels: list[tuple[str, str]] = []

    def add_hyperlink(self, url: str) -> str:
        rid = f"rIdLink{len(self._rels) + 1}"
        self._rels.append((rid, url))
        return rid

    def to_xml(self) -> str:
        items = [
            '<Relationship Id="rIdNumbering" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering" '
            'Target="numbering.xml"/>',
            '<Relationship Id="rIdStyles" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
            'Target="styles.xml"/>',
        ]
        for rid, url in self._rels:
            items.append(
                f'<Relationship Id="{rid}" '
                'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" '
                f'Target="{escape(url)}" TargetMode="External"/>'
            )
        return (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(items)
            + "</Relationships>"
        )


def run_xml(
    text: str,
    *,
    font: str = FONT_SANS,
    size_pt: float = 9.0,
    bold: bool = False,
    color: str = INK_BODY,
    letter_spacing: int | None = None,
) -> str:
    sz = int(round(size_pt * 2))
    props = [
        f'<w:rFonts w:ascii="{font}" w:hAnsi="{font}" w:cs="{font}"/>',
        f'<w:color w:val="{color}"/>',
        f'<w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/>',
    ]
    if bold:
        props.append("<w:b/><w:bCs/>")
    if letter_spacing is not None:
        props.append(f'<w:spacing w:val="{letter_spacing}"/>')
    xml_space = ' xml:space="preserve"' if (text.startswith(" ") or text.endswith(" ") or "  " in text) else ""
    return f'<w:r><w:rPr>{"".join(props)}</w:rPr><w:t{xml_space}>{escape(text)}</w:t></w:r>'


def hyperlink_xml(
    rels: RelRegistry,
    label: str,
    url: str,
    *,
    font: str = FONT_SANS,
    size_pt: float = 8.0,
    bold: bool = False,
    color: str = INK_BODY,
) -> str:
    rid = rels.add_hyperlink(url)
    return (
        f'<w:hyperlink r:id="{rid}" w:history="1">'
        f'{run_xml(label, font=font, size_pt=size_pt, bold=bold, color=color)}'
        "</w:hyperlink>"
    )


def para_xml(
    inner: str,
    *,
    space_before: int = 0,
    space_after: int = 0,
    line: int = 240,
    line_rule: str = "auto",
    align: str = "left",
    border_bottom: tuple[str, int, int] | None = None,
    right_tab: bool = False,
    keep_next: bool = False,
    num_id: int | None = None,
    indent_left: int | None = None,
    indent_hanging: int | None = None,
) -> str:
    ppr = [f'<w:spacing w:before="{space_before}" w:after="{space_after}" w:line="{line}" w:lineRule="{line_rule}"/>']
    if align != "left":
        ppr.append(f'<w:jc w:val="{align}"/>')
    if right_tab:
        ppr.append(f'<w:tabs><w:tab w:val="right" w:pos="{CONTENT_W}"/></w:tabs>')
    if border_bottom is not None:
        color, sz, space = border_bottom
        ppr.append(f'<w:pBdr><w:bottom w:val="single" w:sz="{sz}" w:space="{space}" w:color="{color}"/></w:pBdr>')
    if keep_next:
        ppr.append("<w:keepNext/>")
    if num_id is not None:
        ppr.append(f'<w:numPr><w:ilvl w:val="0"/><w:numId w:val="{num_id}"/></w:numPr>')
    if indent_left is not None or indent_hanging is not None:
        ind_attrs = []
        if indent_left is not None:
            ind_attrs.append(f'w:left="{indent_left}"')
        if indent_hanging is not None:
            ind_attrs.append(f'w:hanging="{indent_hanging}"')
        ppr.append(f'<w:ind {" ".join(ind_attrs)}/>')
    return f'<w:p><w:pPr>{"".join(ppr)}</w:pPr>{inner}</w:p>'


def cell_xml(
    content_paragraphs: list[str],
    width: int,
    *,
    shading: str | None = None,
    border: tuple[str, int] | None = None,
    border_bottom: tuple[str, int] | None = None,
    pad: tuple[int, int, int, int] = (0, 0, 0, 0),  # top, right, bottom, left
    valign: str = "top",
) -> str:
    top_p, right_p, bottom_p, left_p = pad
    tcpr = [f'<w:tcW w:w="{width}" w:type="dxa"/>']
    if border is not None:
        c, sz = border
        tcpr.append(
            "<w:tcBorders>"
            f'<w:top w:val="single" w:sz="{sz}" w:space="0" w:color="{c}"/>'
            f'<w:left w:val="single" w:sz="{sz}" w:space="0" w:color="{c}"/>'
            f'<w:bottom w:val="single" w:sz="{sz}" w:space="0" w:color="{c}"/>'
            f'<w:right w:val="single" w:sz="{sz}" w:space="0" w:color="{c}"/>'
            "</w:tcBorders>"
        )
    elif border_bottom is not None:
        c, sz = border_bottom
        tcpr.append(
            "<w:tcBorders>"
            '<w:top w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
            '<w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
            f'<w:bottom w:val="single" w:sz="{sz}" w:space="0" w:color="{c}"/>'
            '<w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
            "</w:tcBorders>"
        )
    if shading is not None:
        tcpr.append(f'<w:shd w:val="clear" w:color="auto" w:fill="{shading}"/>')
    tcpr.append(
        f'<w:tcMar>'
        f'<w:top w:w="{top_p}" w:type="dxa"/>'
        f'<w:right w:w="{right_p}" w:type="dxa"/>'
        f'<w:bottom w:w="{bottom_p}" w:type="dxa"/>'
        f'<w:left w:w="{left_p}" w:type="dxa"/>'
        f'</w:tcMar>'
    )
    tcpr.append(f'<w:vAlign w:val="{valign}"/>')
    return f'<w:tc><w:tcPr>{"".join(tcpr)}</w:tcPr>{"".join(content_paragraphs)}</w:tc>'


def spacer_cell(width: int) -> str:
    return cell_xml([para_xml("", space_before=0, space_after=0, line=20, line_rule="exact")], width)


def table_xml(col_widths: list[int], row_cells: list[str], *, table_bottom_border: tuple[str, int] | None = None) -> str:
    total = sum(col_widths)
    grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in col_widths)
    b_bottom = f'<w:bottom w:val="single" w:sz="{table_bottom_border[1]}" w:space="0" w:color="{table_bottom_border[0]}"/>' if table_bottom_border else '<w:bottom w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
    tblpr = (
        f'<w:tblW w:w="{total}" w:type="dxa"/>'
        '<w:tblLayout w:type="fixed"/>'
        "<w:tblBorders>"
        '<w:top w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        f'{b_bottom}'
        '<w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:insideH w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:insideV w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        "</w:tblBorders>"
        '<w:tblCellMar>'
        '<w:top w:w="0" w:type="dxa"/>'
        '<w:right w:w="0" w:type="dxa"/>'
        '<w:bottom w:w="0" w:type="dxa"/>'
        '<w:left w:w="0" w:type="dxa"/>'
        "</w:tblCellMar>"
    )
    return f'<w:tbl><w:tblPr>{tblpr}</w:tblPr><w:tblGrid>{grid}</w:tblGrid><w:tr><w:trPr><w:cantSplit/></w:trPr>{"".join(row_cells)}</w:tr></w:tbl>'


def section_heading(title: str, *, space_before: int = 160) -> str:
    return para_xml(
        run_xml(title.upper(), font=FONT_MONO, size_pt=8.2, bold=True, color=INK_BLACK, letter_spacing=12),
        space_before=space_before,
        space_after=78,
        line=210,
        border_bottom=(RULE_SECTION, 6, 3),
        keep_next=True,
    )


def bullet_item(text: str, *, after: int = 24) -> str:
    return para_xml(
        run_xml(text, font=FONT_SANS, size_pt=8.65, color=INK_BODY),
        space_before=0,
        space_after=after,
        line=242,
        num_id=1,
        indent_left=260,
        indent_hanging=140,
    )


def role_block(title: str, dates: str, company_line: str, bullets: list[str], *, first: bool = False) -> list[str]:
    parts = [
        para_xml(
            run_xml(title + " ", font=FONT_SANS, size_pt=10.1, bold=True, color=INK_BLACK)
            + "<w:r><w:tab/></w:r>"
            + run_xml(dates, font=FONT_MONO, size_pt=8.1, color=INK_DARK),
            space_before=0 if first else 110,
            space_after=14,
            line=220,
            right_tab=True,
            keep_next=True,
        ),
        para_xml(
            run_xml(company_line, font=FONT_SANS, size_pt=8.55, bold=True, color=INK_DARK),
            space_before=0,
            space_after=34,
            line=215,
            keep_next=True,
        ),
    ]
    for idx, b in enumerate(bullets):
        parts.append(bullet_item(b, after=22 if idx < len(bullets) - 1 else 8))
    return parts


def build_document_xml(rels: RelRegistry) -> str:
    body: list[str] = []

    # ---- HEADER (exact PDF 2-column layout with bottom black rule) ----
    left_w = 6720
    right_w = CONTENT_W - left_w  # 3826 twips
    header_left = [
        para_xml(
            run_xml("ARYA VARDHAN GELLI", font=FONT_SANS, size_pt=24.0, bold=True, color=INK_BLACK, letter_spacing=4),
            space_before=0,
            space_after=36,
            line=220,
        ),
        para_xml(
            run_xml("Software Quality & IT Professional | Former PE Autonomous Vehicle SWQ", font=FONT_MONO, size_pt=7.8, bold=True, color=ACCENT_RED),
            space_before=0,
            space_after=24,
            line=220,
        ),
        para_xml(
            run_xml("Electronics & Communication Engineering • Software, Networking & Embedded Systems", font=FONT_SANS, size_pt=7.7, bold=False, color=INK_DARK),
            space_before=0,
            space_after=0,
            line=210,
        ),
    ]
    header_right = [
        para_xml(
            run_xml("Phone: ", font=FONT_MONO, size_pt=7.4, bold=True, color=INK_BLACK)
            + hyperlink_xml(rels, "+91 9381074100", "tel:+919381074100", font=FONT_MONO, size_pt=7.4, color=INK_BODY),
            space_before=0, space_after=14, line=205, align="right",
        ),
        para_xml(
            run_xml("Email: ", font=FONT_MONO, size_pt=7.4, bold=True, color=INK_BLACK)
            + hyperlink_xml(rels, "aryavardhan.gelli@outlook.com", "mailto:aryavardhan.gelli@outlook.com", font=FONT_MONO, size_pt=7.4, color=INK_BODY),
            space_before=0, space_after=14, line=205, align="right",
        ),
        para_xml(
            run_xml("LinkedIn: ", font=FONT_MONO, size_pt=7.4, bold=True, color=INK_BLACK)
            + hyperlink_xml(rels, "linkedin.com/in/gelli-arya-vardhan", "https://www.linkedin.com/in/gelli-arya-vardhan/", font=FONT_MONO, size_pt=7.4, color=INK_BODY),
            space_before=0, space_after=14, line=205, align="right",
        ),
        para_xml(
            run_xml("GitHub: ", font=FONT_MONO, size_pt=7.4, bold=True, color=INK_BLACK)
            + hyperlink_xml(rels, "github.com/Arya-vardhan", "https://github.com/Arya-vardhan", font=FONT_MONO, size_pt=7.4, color=INK_BODY),
            space_before=0, space_after=0, line=205, align="right",
        ),
    ]
    body.append(
        table_xml(
            [left_w, right_w],
            [
                cell_xml(header_left, left_w, pad=(0, 80, 120, 0), valign="bottom"),
                cell_xml(header_right, right_w, pad=(0, 0, 120, 40), valign="bottom"),
            ],
            table_bottom_border=(RULE_HEADER, 16),
        )
    )

    # ---- PROFESSIONAL SUMMARY ----
    body.append(section_heading("Professional Summary", space_before=165))
    body.append(
        para_xml(
            run_xml("Electronics and Communication Engineering graduate (B.Tech, 2022–2025) with industry experience in autonomous vehicle software quality assurance at ", font=FONT_SANS, size_pt=8.9, color=INK_BODY)
            + run_xml("Cognizant", font=FONT_SANS, size_pt=8.9, bold=True, color=INK_BLACK)
            + run_xml(" and Outside Plant (OSP) telecommunications infrastructure design at ", font=FONT_SANS, size_pt=8.9, color=INK_BODY)
            + run_xml("CADSYS", font=FONT_SANS, size_pt=8.9, bold=True, color=INK_BLACK)
            + run_xml(". Seeking software and IT roles to apply hands-on skills in software testing, regression validation, networking, Linux, Python, SQL, and embedded systems to deliver reliable, production-ready solutions.", font=FONT_SANS, size_pt=8.9, color=INK_BODY),
            space_before=0,
            space_after=20,
            line=270,
        )
    )

    # ---- WORK EXPERIENCE ----
    body.append(section_heading("Work Experience", space_before=160))
    body.extend(
        role_block(
            "PE Autonomous Vehicle SWQ",
            "Jan 2026 – Nov 2026",
            "Cognizant • Hyderabad, Telangana, India",
            [
                "Evaluated autonomous driving system behavior across enterprise client vehicle deployments to verify expected operational performance.",
                "Validated high-definition (HD) mapping data and reviewed multi-sensor telemetry datasets within structured quality assurance (QA) workflows.",
                "Executed regression testing and validation checks to uphold system safety, accuracy, and software reliability standards.",
            ],
            first=True,
        )
    )
    body.extend(
        role_block(
            "Junior Design Engineer",
            "Apr 2025 – Nov 2025",
            "CADSYS (India) Limited • Hyderabad, Telangana, India",
            [
                "Drafted Outside Plant (OSP) telecommunications infrastructure designs using Aramis-DT in accordance with engineering specifications.",
                "Performed utility pole sag and tension calculations to verify structural compliance with safety clearance standards.",
                "Routed optical fiber distribution networks and verified terminal address assignments for accurate client construction work prints.",
            ],
        )
    )
    body.extend(
        role_block(
            "Product Development Intern",
            "Jun 2024 – Aug 2024",
            "Vishnuspire • Bhimavaram, Andhra Pradesh, India",
            [
                "Prototyped a Reverse Vending Machine (RVM) powered by a Raspberry Pi 4 controller for automated bottle sorting and recycling.",
                "Integrated ultrasonic and infrared (IR) proximity sensors with dual-chute servo motor actuators for reliable object detection and routing.",
                "Developed an automated Python GPIO daemon for real-time item detection, tally logging, and sensor verification.",
            ],
        )
    )

    # ---- PROJECTS (full-width hardware card + 2-column web game cards) ----
    body.append(section_heading("Projects", space_before=150))
    proj_top_title_w = 7800
    proj_top_date_w = CONTENT_W - proj_top_title_w
    proj_top = [
        table_xml(
            [proj_top_title_w - 260, proj_top_date_w],
            [
                cell_xml(
                    [para_xml(run_xml("Health & Vitals Monitoring System", font=FONT_SANS, size_pt=9.1, bold=True, color=INK_BLACK), space_after=0, line=210)],
                    proj_top_title_w - 260,
                ),
                cell_xml(
                    [para_xml(run_xml("May 2023 – Jul 2023", font=FONT_MONO, size_pt=7.7, color=INK_DARK), space_after=0, line=210, align="right")],
                    proj_top_date_w,
                ),
            ],
        ),
        para_xml(run_xml("Embedded Hardware Project • Arduino, Pulse Oximetry & Temperature Sensors", font=FONT_MONO, size_pt=7.2, bold=True, color=ACCENT_RED), space_before=14, space_after=32, line=200),
        para_xml(
            run_xml(
                "Developed an analog and digital biological data acquisition node using Arduino microcontrollers, conditioning pulse oximetry and physiological temperature sensor inputs with ADC filtering algorithms to minimize ambient sensor noise.",
                font=FONT_SANS, size_pt=8.35, color=INK_DARK,
            ),
            space_after=0, line=238,
        ),
    ]
    body.append(
        table_xml(
            [CONTENT_W],
            [cell_xml(proj_top, CONTENT_W, shading=CARD_BG, border=(CARD_BORDER, 4), pad=(78, 120, 82, 120))],
        )
    )
    body.append(para_xml("", space_before=0, space_after=72, line=20, line_rule="exact"))

    p_gap = 120
    p_col = (CONTENT_W - p_gap) // 2
    p_col2 = CONTENT_W - p_gap - p_col
    proj_left = [
        para_xml(run_xml("Bored? — A Mystery Solving Game", font=FONT_SANS, size_pt=9.0, bold=True, color=INK_BLACK), space_after=18, line=210),
        para_xml(run_xml("AI-Generated Web Game • Built via Prompting", font=FONT_MONO, size_pt=7.1, bold=True, color=ACCENT_RED), space_after=30, line=200),
        para_xml(run_xml("Interactive web-based deduction game created using AI prompting, featuring narrative case files, suspect alibis, and evidence-based reasoning.", font=FONT_SANS, size_pt=8.3, color=INK_DARK), space_after=0, line=236),
    ]
    proj_right = [
        para_xml(run_xml("Mini-Games-Mania", font=FONT_SANS, size_pt=9.0, bold=True, color=INK_BLACK), space_after=18, line=210),
        para_xml(run_xml("AI-Generated Web Game • Prompting, Firebase Studio & Vercel", font=FONT_MONO, size_pt=6.9, bold=True, color=ACCENT_RED), space_after=30, line=200),
        para_xml(run_xml("Casual multiplayer party game platform created using AI prompting with Firebase Studio and deployed on Vercel.", font=FONT_SANS, size_pt=8.3, color=INK_DARK), space_after=0, line=236),
    ]
    body.append(
        table_xml(
            [p_col, p_gap, p_col2],
            [
                cell_xml(proj_left, p_col, shading=CARD_BG, border=(CARD_BORDER, 4), pad=(78, 120, 82, 120)),
                spacer_cell(p_gap),
                cell_xml(proj_right, p_col2, shading=CARD_BG, border=(CARD_BORDER, 4), pad=(78, 120, 82, 120)),
            ],
        )
    )

    # ---- EDUCATION (degree bold, college + subtle extracurricular underneath) ----
    body.append(section_heading("Education", space_before=155))
    body.append(
        para_xml(
            run_xml("Bachelor of Technology (B.Tech) in Electronics and Communication Engineering ", font=FONT_SANS, size_pt=9.5, bold=True, color=INK_BLACK)
            + "<w:r><w:tab/></w:r>"
            + run_xml("2022 – 2025", font=FONT_MONO, size_pt=8.1, color=INK_DARK),
            space_before=0, space_after=12, line=215, right_tab=True, keep_next=True,
        )
    )
    body.append(
        para_xml(
            run_xml("Vishnu Institute of Technology (Autonomous)", font=FONT_SANS, size_pt=8.55, color=INK_DARK),
            space_before=0, space_after=12, line=210, keep_next=True,
        )
    )
    body.append(
        para_xml(
            run_xml("Extracurricular: ", font=FONT_SANS, size_pt=8.25, bold=True, color=INK_BLACK)
            + run_xml("Co-Organizer, Engineering Project Expo — College Annual Technical Festival", font=FONT_SANS, size_pt=8.25, color=INK_DARK),
            space_before=0, space_after=72, line=210,
        )
    )
    body.append(
        para_xml(
            run_xml("Diploma in Electronics and Communication Engineering ", font=FONT_SANS, size_pt=9.5, bold=True, color=INK_BLACK)
            + "<w:r><w:tab/></w:r>"
            + run_xml("2019 – 2022", font=FONT_MONO, size_pt=8.1, color=INK_DARK),
            space_before=0, space_after=12, line=215, right_tab=True, keep_next=True,
        )
    )
    body.append(
        para_xml(
            run_xml("Smt. B. Seetha Polytechnic", font=FONT_SANS, size_pt=8.55, color=INK_DARK),
            space_before=0, space_after=14, line=210,
        )
    )

    # ---- ACCREDITED CERTIFICATIONS (balanced 2x2 shaded cards) ----
    body.append(section_heading("Accredited Certifications", space_before=145))
    c_gap = 120
    c_col = (CONTENT_W - c_gap) // 2
    c_col2 = CONTENT_W - c_gap - c_col

    cert_hr = [
        para_xml(
            run_xml("HackerRank ", font=FONT_SANS, size_pt=8.35, bold=True, color=INK_BLACK)
            + run_xml("• Dec 2026", font=FONT_MONO, size_pt=7.2, color=INK_DARK),
            space_after=12, line=205,
        ),
        para_xml(
            run_xml("Orchestrate — Built & Deployed an AI Agent (Rank #1173 / 4,459)", font=FONT_SANS, size_pt=8.0, color=INK_BODY),
            space_after=0, line=215,
        ),
    ]
    cert_htb = [
        para_xml(run_xml("Hack The Box Academy", font=FONT_SANS, size_pt=8.35, bold=True, color=INK_BLACK), space_after=12, line=205),
        para_xml(
            hyperlink_xml(
                rels,
                "Solid Basis: Network Foundations",
                "https://academy.hackthebox.com/achievement/badge/ba738bc3-efc1-11ef-864f-bea50ffe6cb4",
                font=FONT_SANS, size_pt=8.0, color=INK_BODY,
            ),
            space_after=0, line=215,
        ),
    ]
    cert_cisco_net = [
        para_xml(run_xml("Cisco Networking Academy", font=FONT_SANS, size_pt=8.35, bold=True, color=INK_BLACK), space_after=12, line=205),
        para_xml(
            hyperlink_xml(
                rels,
                "Networking Basics (Protocols & IP Addressing)",
                "https://www.credly.com/badges/0aa99b23-f8f8-4e09-b4ab-2ee9e76d9331",
                font=FONT_SANS, size_pt=8.0, color=INK_BODY,
            ),
            space_after=0, line=215,
        ),
    ]
    cert_cisco_it = [
        para_xml(run_xml("Cisco Networking Academy", font=FONT_SANS, size_pt=8.35, bold=True, color=INK_BLACK), space_after=12, line=205),
        para_xml(run_xml("IT Essentials (PC Hardware & OS Maintenance)", font=FONT_SANS, size_pt=8.0, color=INK_BODY), space_after=0, line=215),
    ]
    body.append(
        table_xml(
            [c_col, c_gap, c_col2],
            [
                cell_xml(cert_hr, c_col, shading=CARD_BG, border=(CARD_BORDER, 4), pad=(68, 115, 72, 115)),
                spacer_cell(c_gap),
                cell_xml(cert_htb, c_col2, shading=CARD_BG, border=(CARD_BORDER, 4), pad=(68, 115, 72, 115)),
            ],
        )
    )
    body.append(para_xml("", space_before=0, space_after=64, line=20, line_rule="exact"))
    body.append(
        table_xml(
            [c_col, c_gap, c_col2],
            [
                cell_xml(cert_cisco_net, c_col, shading=CARD_BG, border=(CARD_BORDER, 4), pad=(68, 115, 72, 115)),
                spacer_cell(c_gap),
                cell_xml(cert_cisco_it, c_col2, shading=CARD_BG, border=(CARD_BORDER, 4), pad=(68, 115, 72, 115)),
            ],
        )
    )

    # ---- TECHNICAL SKILLS (exact PDF 4-column layout) ----
    body.append(section_heading("Technical Skills", space_before=145))
    s_gap = 140
    s_col = (CONTENT_W - 3 * s_gap) // 4  # 2531
    s_col4 = CONTENT_W - 3 * s_gap - 3 * s_col
    skills = [
        ("Embedded & IoT", "Raspberry Pi, ESP32, Arduino, Sensors & Actuators, GPIO", s_col),
        ("Autonomous & QA", "AV SWQ, HD Mapping Tools, System Analysis, Regression Testing", s_col),
        ("Telecom & CAD", "Aramis-DT, Katapault, Sag Validation, Optical Fiber Routing", s_col),
        ("Networking & Code", "Python, Linux, TCP/IP, Vulnerability Analysis, SQL, Git", s_col4),
    ]
    skill_cells: list[str] = []
    skill_widths: list[int] = []
    for idx, (heading, items, w) in enumerate(skills):
        if idx > 0:
            skill_cells.append(spacer_cell(s_gap))
            skill_widths.append(s_gap)
        skill_cells.append(
            cell_xml(
                [
                    para_xml(run_xml(heading, font=FONT_MONO, size_pt=8.2, bold=True, color=INK_BLACK), space_after=28, line=210),
                    para_xml(run_xml(items, font=FONT_SANS, size_pt=8.2, color=INK_DARK), space_after=0, line=235),
                ],
                w,
                pad=(10, 20, 0, 0),
            )
        )
        skill_widths.append(w)
    body.append(table_xml(skill_widths, skill_cells))

    # ---- PROFILES & PORTFOLIO FOOTER STRIP (3-column clickable links) ----
    body.append(
        para_xml(
            "",
            space_before=115,
            space_after=65,
            line=20,
            line_rule="exact",
            border_bottom=(RULE_SECTION, 4, 1),
        )
    )
    f_gap = 120
    f_col = (CONTENT_W - 2 * f_gap) // 3
    f_col3 = CONTENT_W - 2 * f_gap - 2 * f_col
    footer_links = [
        ("PORTFOLIO", "arya-vardhan.github.io/Portfolio/index.html", "https://arya-vardhan.github.io/Portfolio/index.html", f_col),
        ("HACK THE BOX", "app.hackthebox.com/public/users/1947559", "https://app.hackthebox.com/public/users/1947559", f_col),
        ("TRYHACKME", "tryhackme.com/p/aryavardhan", "https://tryhackme.com/p/aryavardhan", f_col3),
    ]
    footer_cells: list[str] = []
    footer_widths: list[int] = []
    for idx, (label, text, url, w) in enumerate(footer_links):
        if idx > 0:
            footer_cells.append(spacer_cell(f_gap))
            footer_widths.append(f_gap)
        footer_cells.append(
            cell_xml(
                [
                    para_xml(run_xml(label, font=FONT_MONO, size_pt=6.8, bold=True, color=INK_BLACK, letter_spacing=10), space_after=14, line=185),
                    para_xml(hyperlink_xml(rels, text, url, font=FONT_MONO, size_pt=6.9, color=INK_DARK), space_after=0, line=195),
                ],
                w,
            )
        )
        footer_widths.append(w)
    body.append(table_xml(footer_widths, footer_cells))

    sect_pr = (
        "<w:sectPr>"
        f'<w:pgSz w:w="{PAGE_W}" w:h="{PAGE_H}"/>'
        f'<w:pgMar w:top="{MARGIN_TOP}" w:right="{MARGIN_RIGHT}" w:bottom="{MARGIN_BOTTOM}" '
        f'w:left="{MARGIN_LEFT}" w:header="240" w:footer="240" w:gutter="0"/>'
        "</w:sectPr>"
    )

    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document '
        'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<w:body>{"".join(body)}{sect_pr}</w:body>'
        "</w:document>"
    )


CONTENT_TYPES_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    '<Override PartName="/word/styles.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
    '<Override PartName="/word/numbering.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/>'
    '<Override PartName="/docProps/core.xml" '
    'ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
    '<Override PartName="/docProps/app.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>'
    "</Types>"
)

ROOT_RELS_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" '
    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
    'Target="word/document.xml"/>'
    '<Relationship Id="rId2" '
    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/metadata/core-properties" '
    'Target="docProps/core.xml"/>'
    '<Relationship Id="rId3" '
    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" '
    'Target="docProps/app.xml"/>'
    "</Relationships>"
)

STYLES_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
    "<w:docDefaults>"
    "<w:rPrDefault><w:rPr>"
    f'<w:rFonts w:ascii="{FONT_SANS}" w:hAnsi="{FONT_SANS}" w:cs="{FONT_SANS}"/>'
    '<w:sz w:val="18"/><w:szCs w:val="18"/>'
    f'<w:color w:val="{INK_BODY}"/>'
    '<w:lang w:val="en-US"/>'
    "</w:rPr></w:rPrDefault>"
    '<w:pPrDefault><w:pPr><w:spacing w:after="0" w:line="240" w:lineRule="auto"/></w:pPr></w:pPrDefault>'
    "</w:docDefaults>"
    '<w:style w:type="paragraph" w:default="1" w:styleId="Normal">'
    '<w:name w:val="Normal"/>'
    "</w:style>"
    '<w:style w:type="character" w:default="1" w:styleId="DefaultParagraphFont">'
    '<w:name w:val="Default Paragraph Font"/>'
    "</w:style>"
    "</w:styles>"
)

NUMBERING_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<w:numbering xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
    '<w:abstractNum w:abstractNumId="0">'
    '<w:multiLevelType w:val="singleLevel"/>'
    '<w:lvl w:ilvl="0">'
    '<w:start w:val="1"/>'
    '<w:numFmt w:val="bullet"/>'
    '<w:lvlText w:val="•"/>'
    '<w:lvlJc w:val="left"/>'
    '<w:pPr><w:ind w:left="260" w:hanging="140"/></w:pPr>'
    f'<w:rPr><w:rFonts w:ascii="{FONT_SANS}" w:hAnsi="{FONT_SANS}" w:cs="{FONT_SANS}"/><w:color w:val="{INK_BLACK}"/></w:rPr>'
    "</w:lvl>"
    "</w:abstractNum>"
    '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>'
    "</w:numbering>"
)

CORE_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<cp:coreProperties '
    'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
    'xmlns:dc="http://purl.org/dc/elements/1.1/" '
    'xmlns:dcterms="http://purl.org/dc/terms/" '
    'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
    "<dc:title>Arya Vardhan Gelli — Resume</dc:title>"
    "<dc:creator>Arya Vardhan Gelli</dc:creator>"
    "<dc:subject>Software Quality, IT, Networking &amp; Embedded Systems Resume</dc:subject>"
    "<cp:lastModifiedBy>Arya Vardhan Gelli</cp:lastModifiedBy>"
    "</cp:coreProperties>"
)

APP_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
    "<Application>Arya Vardhan Portfolio Resume Builder</Application>"
    "<Pages>1</Pages>"
    "</Properties>"
)


def main() -> None:
    os.makedirs(OUTPUT_DOCX.parent, exist_ok=True)
    rels = RelRegistry()
    document_xml = build_document_xml(rels)
    document_rels_xml = rels.to_xml()

    with zipfile.ZipFile(OUTPUT_DOCX, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", CONTENT_TYPES_XML)
        zf.writestr("_rels/.rels", ROOT_RELS_XML)
        zf.writestr("docProps/core.xml", CORE_XML)
        zf.writestr("docProps/app.xml", APP_XML)
        zf.writestr("word/document.xml", document_xml)
        zf.writestr("word/_rels/document.xml.rels", document_rels_xml)
        zf.writestr("word/styles.xml", STYLES_XML)
        zf.writestr("word/numbering.xml", NUMBERING_XML)

    OUTPUT_DOCX_ROOT.write_bytes(OUTPUT_DOCX.read_bytes())
    print(f"Generated {OUTPUT_DOCX.relative_to(ROOT_DIR)} and root copy ({OUTPUT_DOCX.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
