# 图纸识别与 BOM 提取 — 设计文档

## 概述

在 Enterprise AI Knowledge Agent 平台中增加工程图纸管理能力。支持两条处理路径：

- **通路 A (PDF 解析)**：上传 CAD 导出的 PDF 图纸，只读前 1-2 页提取标题栏和明细栏，获得 BOM
- **通路 B (Excel 匹配)**：上传已有 Excel BOM 表，按图号匹配图纸 PDF，直接建立关联

## 架构

### 通路 A: PDF 解析

```
POST /api/drawings/upload (PDF)
        │
        ▼
  Celery Task: parse_drawing (queue=drawings, concurrency=2)
        │
        ├─ 1. fitz.open → 获取 page_count, 只读前 1-2 页
        ├─ 2. 检测标题栏 (右下角区域, 特征文本匹配) → 图号+图名
        ├─ 3. 检测明细栏表头 (标题栏上方)
        ├─ 4. 逐行提取 BOM 行 (按 y 分组, x 分列)
        ├─ 5. 存入 Drawing + BOMItem 表
        ├─ 6. 根据图号匹配已有图纸 → 建立装配关系
        └─ 7. doc.close() 立即释放内存
```

### 通路 B: Excel BOM 匹配

```
POST /api/drawings/bom/upload (Excel .xlsx/.csv)
        │
        ▼
  Celery Task: parse_excel_bom
        │
        ├─ 1. pandas/openpyxl 解析 BOM 行
        ├─ 2. 构建组件 → 零件的层级关系
        ├─ 3. 按图号/代号 匹配 Drawing 表
        │     匹配规则: 文件名前缀匹配 → 标题栏图号匹配
        ├─ 4. 有匹配 → 写入 BOMItem.child_drawing_id
        │     无匹配 → 创建占位 Drawing(仅图号, 无文件)
        └─ 5. 标记 Excel 中未匹配的图号 → 提示上传

GET /api/drawings/{id}/bom/tree
        │
        └─ 通路 A+B 统一输出: 已解析(DB读取) + 未解析(按需递归)
```

### 优化: PDF 只读前 N 页

只处理包含标题栏和明细栏的页面（通常第 1 页，BOM 过长时到第 2 页），图纸内容页完全跳过：

```python
def parse_drawing_metadata(file_path: str, max_pages: int = 2):
    doc = fitz.open(file_path)
    for page_num in range(min(max_pages, doc.page_count)):
        page = doc[page_num]
        # 只提取文字坐标，不渲染图像
        words = page.get_text("words")
        # ...
    doc.close()
```

这样大 PDF（上百页图纸集）也只加载 1-2 页，内存占用从几十 MB 降到几百 KB。

### 坐标自适应策略

不硬编码绝对坐标：

1. 页面宽高归一化为百分比
2. 右下角区域 (`x_norm > 60%, y_norm > 70%`) 定位标题栏
3. 从标题栏顶部向上扫描，检测表头关键词并记录各列 x 坐标范围
4. 从表头向上遍历各行，按 y 分组、按 x 分列提取
5. 支持跨页 BOM 自动合并检测

### 多层级递归规则

- BOM 中每个图号 → 搜索图纸库中对应 PDF
- 找到 PDF → 解析其内容 → 若有明细栏则递归展开
- 无对应 PDF 或无明细栏 → 作为末级零件终止
- 环路保护: visited 集合 + 最大深度 10 层

### 数据库模型

```python
class Drawing(Base):
    __tablename__ = "drawings"
    id = Column(UUID, primary_key=True, default=uuid4)
    filename = Column(String(255))
    drawing_number = Column(String(100))    # 图号 (栏)
    drawing_name = Column(String(255))      # 图名
    file_path = Column(String(500))
    has_bom = Column(Boolean, default=False)
    page_count = Column(Integer, default=0)
    status = Column(String(20), default="parsing")  # parsing, parsed, failed
    created_at = Column(DateTime, default=datetime.utcnow)

class BOMItem(Base):
    __tablename__ = "bom_items"
    id = Column(UUID, primary_key=True, default=uuid4)
    drawing_id = Column(UUID, nullable=False)         # FK → Drawing.id
    child_drawing_id = Column(UUID, nullable=True)     # FK → Drawing.id
    item_no = Column(Integer)                          # 序号
    part_number = Column(String(100))                  # 图号/代号
    part_name = Column(String(255))                    # 名称
    quantity = Column(Integer, default=1)              # 数量
    material = Column(String(100), default="")         # 材料
    remark = Column(String(255), default="")           # 备注
    level = Column(Integer, default=0)                 # BOM 层级
```

### API 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | /api/drawings/upload | 上传图纸 PDF (异步解析标题栏+明细栏) |
| POST | /api/drawings/bom/upload | 上传 Excel BOM (匹配图纸或创建占位) |
| GET | /api/drawings | 图纸列表 |
| GET | /api/drawings/{id} | 图纸详情 |
| GET | /api/drawings/{id}/bom | 单层 BOM |
| GET | /api/drawings/{id}/bom/tree | 展开的多层 BOM 树 |
| POST | /api/drawings/scan | 扫描目录批量解析 |
| DELETE | /api/drawings/{id} | 删除图纸及 BOM 数据 |

### 图号匹配逻辑 (Excel → PDF)

1. 精确匹配: `excel 图号 == drawing.drawing_number`
2. 文件名前缀匹配: `excel 图号出现在 PDF 文件名的前缀`
3. 模糊匹配: 去除分隔符(`-`/`_`/空格)后对比
4. 无匹配 → 创建占位 Drawing 记录, `status=no_file`, 前端提示用户补充上传

### 性能保障

- 解析 → 专用 Celery 队列 `drawings`，concurrency=2
- 两阶段策略: 上传只解析自身，递归在查看 BOM 树时按需触发
- 已解析图纸标记 `status=parsed`，不重复解析
- 递归 visited 集合 + 深度限制防循环
- 标题栏提取 ~50ms/页，无 OCR 成本（矢量 PDF 直接读文字）
