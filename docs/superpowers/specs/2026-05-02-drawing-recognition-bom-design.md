# 图纸识别与 BOM 提取 — 设计文档

## 概述

在 Enterprise AI Knowledge Agent 平台中增加工程图纸管理能力：上传 CAD 导出的 PDF 图纸，自动识别明细栏/明细表，提取 BOM（物料清单），并按多层级递归展开到零件级。

## 架构

```
POST /api/drawings/upload (PDF)
        │
        ▼
  Celery Task: parse_drawing (queue=drawings, concurrency=2)
        │
        ├─ 1. PyMuPDF 提取带坐标文本 (word-level with bbox)
        ├─ 2. 检测标题栏 (右下角区域, 特征文本匹配)
        ├─ 3. 检测明细栏表头 (标题栏上方, "序号""代号""名称""数量"等)
        ├─ 4. 逐行提取 BOM 行 (按 y 坐标分组, x 坐标分列)
        ├─ 5. 提取图号/图名存入 Drawing 表
        ├─ 6. 存储 BOMItem 到数据库
        └─ 7. 根据图号匹配已有图纸 → 建立装配关系

GET /api/drawings/{id}/bom/tree
        │
        └─ 按需递归: 未解析的零件图纸 → 读取 PDF 解析明细栏
                         └─ 已解析的 → 从 DB 直接读取
```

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
| POST | /api/drawings/upload | 上传图纸(异步解析) |
| GET | /api/drawings | 图纸列表 |
| GET | /api/drawings/{id} | 图纸详情 |
| GET | /api/drawings/{id}/bom | 单层 BOM |
| GET | /api/drawings/{id}/bom/tree | 展开的多层 BOM 树 |
| POST | /api/drawings/scan | 扫描目录批量解析 |
| DELETE | /api/drawings/{id} | 删除图纸及 BOM 数据 |

### 性能保障

- 解析 → 专用 Celery 队列 `drawings`，concurrency=2
- 两阶段策略: 上传只解析自身，递归在查看 BOM 树时按需触发
- 已解析图纸标记 `status=parsed`，不重复解析
- 递归 visited 集合 + 深度限制防循环
- 标题栏提取 ~50ms/页，无 OCR 成本（矢量 PDF 直接读文字）
