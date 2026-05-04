"""Update pre-sales PPTX with Windchill integration, document folders, and group permissions."""

from copy import deepcopy
from pptx import Presentation
from pptx.util import Inches, Pt, Emu, Cm
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml.ns import qn

SRC = "docs/superpowers/specs/Knowledge-Agent-Platform-售前方案.pptx"
DST = "docs/superpowers/specs/Knowledge-Agent-Platform-售前方案.pptx"

# --- Color scheme matching existing deck ---
DARK_BG = RGBColor(0x1A, 0x1A, 0x2E)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
LIGHT_GRAY = RGBColor(0xA0, 0xA0, 0xB0)
ACCENT_BLUE = RGBColor(0x00, 0x96, 0xD6)
ACCENT_GREEN = RGBColor(0x00, 0xC8, 0x53)
ACCENT_ORANGE = RGBColor(0xFF, 0x99, 0x00)
ACCENT_PURPLE = RGBColor(0x7C, 0x3A, 0xED)
DARK_CARD = RGBColor(0x25, 0x25, 0x45)
SECTION_BG = RGBColor(0x16, 0x16, 0x28)
CARD_BORDER = RGBColor(0x33, 0x33, 0x55)
TEXT_MAIN = RGBColor(0xE8, 0xE8, 0xF0)
TEXT_SECONDARY = RGBColor(0xA0, 0xA0, 0xB8)


def _emu(inches):
    return Emu(int(inches * 914400))


def _set_fill(shape, color):
    fill = shape.fill
    fill.solid()
    fill.fore_color.rgb = color


def _set_line(shape, color, width=Pt(1)):
    ln = shape.line
    ln.color.rgb = color
    ln.width = width


def add_tb(slide, l, t, w, h, text, sz=14, color=TEXT_MAIN, bold=False, align=PP_ALIGN.LEFT):
    txBox = slide.shapes.add_textbox(_emu(l), _emu(t), _emu(w), _emu(h))
    tf = txBox.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.size = Pt(sz)
    run.font.color.rgb = color
    run.font.bold = bold
    run.font.name = "Microsoft YaHei"
    return txBox


def add_mtb(slide, l, t, w, h, lines, sz=12, color=TEXT_MAIN):
    txBox = slide.shapes.add_textbox(_emu(l), _emu(t), _emu(w), _emu(h))
    tf = txBox.text_frame
    tf.word_wrap = True
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = PP_ALIGN.LEFT
        p.space_after = Pt(1)
        run = p.add_run()
        run.text = line
        run.font.size = Pt(sz)
        run.font.color.rgb = color
        run.font.name = "Microsoft YaHei"
    return txBox


def add_card(slide, l, t, w, h, fill=DARK_CARD, border=CARD_BORDER):
    shape = slide.shapes.add_shape(5, _emu(l), _emu(t), _emu(w), _emu(h))
    _set_fill(shape, fill)
    _set_line(shape, border, Pt(0.5))
    return shape


def add_code(slide, l, t, w, h, lines):
    bg = slide.shapes.add_shape(1, _emu(l), _emu(t), _emu(w), _emu(h))
    _set_fill(bg, RGBColor(0x0D, 0x0D, 0x1A))
    bg.line.fill.background()
    add_mtb(slide, l + 0.15, t + 0.08, w - 0.3, h - 0.15,
            lines, sz=9, color=RGBColor(0x66, 0xD9, 0xEF))


def add_title_bar(slide, title, subtitle=None):
    bar = slide.shapes.add_shape(1, 0, 0, _emu(13.33), _emu(1.1))
    _set_fill(bar, SECTION_BG)
    bar.line.fill.background()
    add_tb(slide, 0.8, 0.2, 10, 0.7, title, sz=28, color=WHITE, bold=True)
    if subtitle:
        add_tb(slide, 0.8, 0.65, 10, 0.4, subtitle, sz=14, color=LIGHT_GRAY)


def feature_card(slide, l, t, w, h, icon, title, desc_lines):
    add_card(slide, l, t, w, h)
    add_tb(slide, l + 0.2, t + 0.12, 0.5, 0.5, icon, sz=22)
    add_tb(slide, l + 0.65, t + 0.15, w - 0.85, 0.4, title, sz=16, color=WHITE, bold=True)
    add_mtb(slide, l + 0.2, t + 0.6, w - 0.4, h - 0.8, desc_lines, sz=11, color=TEXT_SECONDARY)


def set_bg(slide, color=RGBColor(0x12, 0x12, 0x24)):
    bg = slide.shapes.add_shape(1, 0, 0, _emu(13.33), _emu(7.5))
    _set_fill(bg, color)
    bg.line.fill.background()


# ============================================================
prs = Presentation(SRC)
blank = prs.slide_layouts[6]


def reorder_slides(new_order):
    """Reorder slides by indices list."""
    sldIdLst = prs.part._element.sldIdLst
    children = list(sldIdLst)
    # Build map: index -> element
    ordered = [children[i] for i in new_order]
    for el in ordered:
        sldIdLst.remove(el)
    for el in ordered:
        sldIdLst.append(el)


# ============================================================
# SLIDE A: Windchill PLM 集成 (after 图纸识别)
# ============================================================
s = prs.slides.add_slide(blank)
set_bg(s)
add_title_bar(s, "Windchill PLM 集成", "与 Windchill 双向同步，打通设计到知识管理的全链路")

feature_card(s, 0.6, 1.5, 5.8, 1.6, "🔄", "自动同步图纸",
             ["通过 Windchill REST API 自动读取 CAD 文档",
              "同步图纸标题栏信息：图号、图名、版本等"])

feature_card(s, 0.6, 3.3, 5.8, 1.6, "📋", "BOM 物料同步",
             ["同步设计 BOM 物料清单到平台",
              "BOM 条目自动匹配已有图纸，构建完整产品层级"])

feature_card(s, 0.6, 5.1, 5.8, 1.6, "⚙", "XML 配置驱动",
             ["通过修改 XML 配置文件即可对接，无需代码修改",
              "支持字段映射自定义、增量同步避免重复"])

add_tb(s, 7.0, 1.5, 5.5, 0.4, "配置示例：", sz=14, color=WHITE, bold=True)
add_code(s, 7.0, 2.0, 5.6, 4.2, [
    '<!-- windchill_config.xml -->',
    '<configuration>',
    '  <connection>',
    '    <url>http://server:8080/Windchill</url>',
    '    <auth type="basic">',
    '      <username>api_user</username>',
    '      <password>******</password>',
    '    </auth>',
    '  </connection>',
    '  <sync>',
    '    <drawing-folders>',
    '      <folder>/Default/Engineering/',
    '              Drawings</folder>',
    '    </drawing-folders>',
    '    <sync-bom>true</sync-bom>',
    '  </sync>',
    '  <mapping>',
    '    <drawing>',
    '      <field wc="number"',
    '             platform="drawing_number"/>',
    '    </drawing>',
    '  </mapping>',
    '</configuration>',
])
add_tb(s, 7.0, 6.3, 5.5, 0.4, "一键触发同步 | 增量去重 | 失败追踪 | 管理员权限控制",
       sz=10, color=ACCENT_BLUE)
add_tb(s, 0.6, 6.9, 12, 0.4,
       "实现方式：Windchill REST API → 数据映射 → 图纸/BOM 入库（含增量去重机制）",
       sz=10, color=LIGHT_GRAY)

wc_slide = s

# ============================================================
# SLIDE B: 文档分类与权限控制 (after 文档管理)
# ============================================================
s = prs.slides.add_slide(blank)
set_bg(s)
add_title_bar(s, "文档分类与权限控制", "精细化的文档组织和安全管控")

# Left - Folder management
add_card(s, 0.4, 1.3, 6.0, 5.8)
add_tb(s, 0.7, 1.5, 5.5, 0.4, "📂  文件夹分类管理", sz=18, color=WHITE, bold=True)
add_mtb(s, 0.7, 2.1, 5.4, 4.8, [
    "• 支持创建多层文件夹结构",
    "• 按项目、部门、文档类型分类组织",
    "",
    "示例结构：",
    "  知识库",
    "   ├─ A100 项目",
    "   │   ├─ 设计图纸",
    "   │   ├─ 工艺文件",
    "   │   └─ 检测报告",
    "   ├─ B205 项目",
    "   │   ├─ 设计图纸",
    "   │   └─ 技术规范",
    "   └─ 企业标准",
    "",
    "• 上传文档时选择或新建文件夹",
    "• 文件夹结构在文档管理页清晰展示",
], sz=11, color=TEXT_MAIN)

# Right top - Permissions
add_card(s, 6.8, 1.3, 6.0, 2.7)
add_tb(s, 7.1, 1.5, 5.5, 0.4, "🔐  文档权限设置", sz=18, color=WHITE, bold=True)
add_mtb(s, 7.1, 2.1, 5.4, 1.8, [
    "• 公开文档 — 所有用户可见、可检索",
    "• 指定用户组 — 仅组内成员可查看",
    "",
    '  绿色标签 "公开"  →  所有人可见',
    '  橙色标签 "指定用户组"  →  组内成员可见',
    "• 权限控制在 API 和 RAG 检索两个层面生效",
], sz=11, color=TEXT_MAIN)

# Right bottom - Groups
add_card(s, 6.8, 4.3, 6.0, 2.8)
add_tb(s, 7.1, 4.5, 5.5, 0.4, "👥  用户组管理", sz=18, color=WHITE, bold=True)
add_mtb(s, 7.1, 5.0, 5.4, 2.0, [
    "• 创建用户组，按部门/项目分组管理",
    "• 灵活添加/移除组成员",
    "",
    "使用场景：",
    '  • 创建"结构设计组"和"电气设计组"',
    "  • 结构图纸 → 仅结构设计组可见",
    "  • 电气设计组无法查阅无关内容",
    "",
    "注：管理员账户不受权限限制，可查看全部",
], sz=11, color=TEXT_MAIN)

perm_slide = s


# ============================================================
# Update deployment slide with PLM info
# ============================================================
for slide in prs.slides:
    for shape in slide.shapes:
        if shape.has_text_frame and "部署方式" in shape.text_frame.text:
            add_card(slide, 0.6, 5.8, 12.0, 1.0,
                     fill=RGBColor(0x1E, 0x3A, 0x2E),
                     border=RGBColor(0x00, 0x80, 0x40))
            add_tb(slide, 0.9, 5.9, 11.4, 0.8,
                   "🔄  新增 Windchill PLM 集成模块 | 通过 XML 配置连接 Windchill 服务器，自动同步图纸和 BOM 数据（需网络可达）",
                   sz=12, color=ACCENT_GREEN)
            break


# ============================================================
# Reorder slides: final desired order
#   0 封面, 1 痛点, 2 方案, 3 核心功能,
#   4 智能问答, 5 图纸识别, 6 Windchill (NEW),
#   7 文档管理, 8 文档分类 (NEW), 9 团队协作,
#   10 部署, 11 客户价值, 12 适用场景, 13 为什么选择我们,
#   14 合作流程, 15 谢谢
# ============================================================
# Current order: 0-13 original, then 14=Windchill, 15=权限
# We want: 0,1,2,3,4,5,14,6,15,7,8,9,10,11,12,13
# Actually simpler: just identify by content
slides_by_content = []
for slide in prs.slides:
    text = ""
    for shape in slide.shapes:
        if shape.has_text_frame:
            t = shape.text_frame.text.strip()
            if len(t) > 3:
                text = t[:30]
                break
    slides_by_content.append(text)

# Build index map for desired order
title_map = {}
for i, t in enumerate(slides_by_content):
    title_map[t[:20]] = i

print("=== Detected slide titles for matching ===")
for k, v in sorted(title_map.items()):
    print(f"  '{k}' -> idx {v}")

def find_key(prefix, mapping):
    """Find first key starting with prefix."""
    for k in mapping:
        if k.startswith(prefix):
            return k
    raise KeyError(f"No key starting with '{prefix}' in {list(mapping.keys())}")

desired_prefixes = [
    "KNOWLEDGE AGENT",
    "企业痛点",
    "解决方案",
    "核心功能",
    "智能问答场景",
    "图纸识别",
    "Windchill PLM",
    "文档管理与知识库",
    "文档分类与权限控制",
    "团队协作与权限管理",
    "部署方式",
    "客户价值",
    "适用场景",
    "为什么选择我们",
    "合作流程",
    "企业 AI 知识智能",
]

new_order = [title_map[find_key(d, title_map)] for d in desired_prefixes]
reorder_slides(new_order)

# ============================================================
prs.save(DST)
print(f"✅ Updated PPTX saved: {DST}")
print(f"   Total slides: {len(prs.slides)}")
for idx, slide in enumerate(prs.slides):
    text = ""
    for shape in slide.shapes:
        if shape.has_text_frame:
            t = shape.text_frame.text.strip()
            if len(t) > 3:
                text = t[:60]
                break
    print(f"  {idx+1}. {text}")
