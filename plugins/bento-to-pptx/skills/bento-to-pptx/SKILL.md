---
name: bento-to-pptx
description: Convert a bento/slides deck (*.bento.html) into a fully editable native PowerPoint (.pptx) — real text boxes, shapes, connectors, tables, native charts and speaker notes, plus PowerPoint Morph pairing for bento morph slides. Use when the user wants to export / save / deliver a bento presentation as PPTX (or asks "how do I get this into PowerPoint/Keynote"), or asks to turn any bento deck into a pptx. Also handles PPTX→PDF as a free byproduct via LibreOffice.
---

# bento → PPTX 导出

把一份 `*.bento.html`(bento/slides 文档)转成**元素级可编辑**的原生 PowerPoint 文件:文字是文本框、卡片是自选图形、连线是连接符、表格是表格、图表是原生图表对象(双击可改数据)、讲稿进备注栏。**不截图**,所以每一页都能在 PowerPoint / Keynote / WPS 里继续改。

脚本:`bento_to_pptx.py`(与本文档同目录)。依赖 `python-pptx`、`Pillow`(仅图片 letterbox 用)。

## 用法

```bash
python3 bento_to_pptx.py INPUT.bento.html [OUTPUT.pptx] \
    [--font-latin Segoe\ UI] [--font-display Georgia] [--font-ea Microsoft\ YaHei] \
    [--date "2026-08"]
```

- 不传 `OUTPUT` 时,与输入同目录、同名输出(`.bento.html` / `.html` 都识别)。
- `--font-*` 覆盖嵌入字体的映射(见「字体」)。
- `--date` 填入 `{{date}}` 令牌(bento 在放映时渲染,PPT 没有这机制,必须烤进去)。

退出码 0 = 全部转换成功;有任何元素无法映射会打印 `! 原因`,但仍输出完整 PPTX(不会因为一个元素丢整个文件)。

## 转换了什么

| bento 元素 | PPTX 产物 |
|---|---|
| `text` | 文本框;`b/i/u` 行内片段、`fontWeight`、`align/valign`、`lineHeight`、`letterSpacing` 都保留 |
| `shape` rect/ellipse/triangle/arrow | 原生自选图形;圆角、渐变、透明度、描边(实线/虚线)、旋转 |
| `shape` line(含 `from/to` 连接符) | 连接符,锚点在元素边框(与 bento `side:'auto'` 同规则),箭头、虚线、dash-march 简化 |
| `shape` path | 自由曲线(对贝塞尔采样成折线) |
| `image`(data: 或 `asset:`) | 嵌入位图;`fit:contain` 按 CSS object-fit letterbox |
| `table` | 原生表格:表头底色、斑马纹、单元格对齐、字体 |
| `chart`(bar/line/pie/scatter) | **原生图表对象**(带数据工作表,双击可改);透明底融入深色背景;调色板、图例、网格线 |
| `svg` / `media` | 无 PPTX 等价物 → 跳过并报告 |
| `stateOf` 隐藏态 | 不占页码(与 bento 一致) |
| `notes` | 进备注栏 |
| `transition:"morph"` | PowerPoint **平滑**转场,`!!<id>` 命名配对 |

## 平滑(Morph)是核心设计

bento 靠元素 `id` 跨页配对做 morph;PowerPoint 靠**形状名以 `!!` 开头**配对做平滑(byObject)。转换器对 morph 页上重复出现的元素统一命名 `!!<id>`——所以 bento 里会滑动的那几页,在 PowerPoint 里**同样会平滑过渡**。这个命名约定是刻意为之,不要改掉。

## 字体映射(必读)

bento 文档内嵌的 webfont(如 Fraunces/Instrument Sans)是 data URI,**无法随 PPTX 旅行**。默认映射:

- display/衬线 → `Georgia`
- 正文 → `Segoe UI`
- 等宽 → `Consolas`
- 东亚文字(CJK)→ `Microsoft YaHei`(`a:ea` 类型面;不设会让中英文并排时 CJK 落到衬线,与拉丁字体打架)

对非中文/非 Windows 的受众,用 `--font-*` 覆盖(如 Keynote 用户可换 `PingFang SC`)。

## TeX 公式

bento 文本里的 `$...$` 走 Temml 渲染;PPTX 里没有这个。转换器做**尽力而为的 inline TeX → Unicode**(分数 → `(a)/(b)`、`\pi→π`、`\hat{A}→Â`、去掉 `\mathrm/\big/\,` 等结构宏),可读且无需公式编辑器。复杂的分数、根式、矩阵仍会退化——**这是本 skill 最可能翻车的一处,导出后务必抽查公式页**。

## 验收循环(每次导出都要做)

1. **结构检查**:`python3 -c` 打开 PPTX,断言 slide 数、备注数、morph 配对数。
2. **渲染回看**:LibreOffice 把 PPTX 转 PDF,再抽页渲染成 PNG 目检——
   ```bash
   soffice --headless --convert-to pdf --outdir /tmp/check OUT.pptx
   python3 -c "import fitz; d=fitz.open('/tmp/check/OUT.pdf'); d[N].get_pixmap(dpi=95).save('/tmp/check/pN.png')"
   ```
   重点抽查:图表页(透明底)、表格页、公式页、封面。
3. **PDF 顺带交付**:上面转出的 PDF 就是现成的第二个交付物。

注意:LibreOffice 渲染 ≠ PowerPoint 渲染(字体、行距略有差异),只用来抓结构性错误(丢元素、错位、白框),不能替代真机打开。

## 已知折损(HTML → PPT 固有)

- **动效全部丢失**:count-up 数字、行进虚线、ken-burns、光晕漂移只在 bento 放映里有;PPT 里是静态的。
- **字体替换**:见上,嵌入字体不旅行。
- **line 的 `dash-march` 循环**:退化成静态虚线。
- **`svg` 元素**:跳过(bento 推荐用原生 shape 组合的原因之一)。
- 图表是 ECharts 形状的 JSON → 原生图表,**只有最通用的配置**(柱/线/饼、系列色、图例、双轴)能映射;花哨配置退化。

## 常见坑

- **空 `#bento-doc`**:`Bento_Slides.bento.html` 这类 shell 文件 doc 块是空的(内置 starter deck 在代码里,不在 JSON),无法转换——它本身也不是一份"文档"。要先在 bento 里打开、保存出一份带 JSON 的 deck。
- **加密 deck**:doc 块是 `bento/enc` 信封 → 拒绝并提示先在 bento 里解密保存。
- **`!!` 冲突**:如果原 deck 的元素 id 本身就带 `!!` 前缀会重名,PowerPoint 按插入顺序处理,一般无碍;不要在导出后手动改这些名字,会断掉 morph 配对。
- **中文乱码**:多半是目标机缺 `Microsoft YaHei`,用 `--font-ea` 换成目标平台字体。

## 与 deck 生成器配合

bento deck 常由生成器(如 `deck.mjs`)产出。保持**生成 → 转换**两步链:改内容改 `deck.mjs` → 重跑生成 → 重跑本转换,让 bento 版与 PPT 版始终一致。直接在 PPT 里改也能用,但下次重新生成会覆盖。
