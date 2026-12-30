# 大纲 JSON Schema（schema_version 1.0）

引擎只接受这一份结构。字段超出约束会返回结构化错误，不会"猜"你的意思。

## 顶层

```json
{
  "schema_version": "1.0",
  "title": "2026 Q3 经营复盘",
  "audience": "管理层",
  "presenter": "张三",
  "date": "2026年12月16日",
  "language": "zh",
  "template_id": "清爽蓝白",
  "slides": []
}
```

| 字段 | 必填 | 约束 |
|---|---|---|
| schema_version | 是 | 固定 `"1.0"` |
| title | 是 | ≤ 40 字符 |
| audience | 否 | ≤ 30 字符，只写受众标签，如“信息22”“管理层” |
| presenter | 否 | ≤ 20 字符，只写讲解人姓名，如“张三” |
| date | 否 | ≤ 20 字符；省略时引擎自动取**当天**日期，写成 `2026年12月16日` |
| language | 否 | 默认 `zh`；其它值只给 warning，版式仍按中文标定 |
| template_id | 是 | 内置 `清爽蓝白` / `沉稳炭灰` / `简约深蓝`；宿主注入 Pro 模板包后可用 `极简·灰度` / `雾彩·淡雅` / `水墨·留白`，以 `build.py templates` 返回为准 |
| slides | 是 | 1–40 页 |

`index` 由引擎按数组顺序自动写入，不要手写。

### 封面底行（meta）

cover 模板的 `meta` 槽位由上面三个字段自动拼成一行，顺序固定：

```
听众：信息22 · 讲解人：张三 · 时间：2026年12月16日
```

- 不要把“讲解人 xxx”“时间”塞进 `audience`，会出现重复前缀。
- 缺 `audience` / `presenter` 时对应片段整段省略，`时间` 始终保留。
- 整行只有一行（`max_lines: 1`），超长会返回 `SLOT_TRUNCATED` warning，把受众或姓名压短。

### 素材与简报（可选，引擎忽略）

```json
{
  "brief": {
    "occasion": "第 1 次课，90 分钟",
    "purpose": "teaching",
    "must_include": ["数据库系统的组成", "三级模式两层映像"],
    "style": "简约深蓝 浅色"
  },
  "sources": ["教材.pdf 第 1.1.1 节", "实验数据.xlsx Sheet1"]
}
```

| 字段 | 必填 | 约束 |
|---|---|---|
| brief | 否 | 对象；约定 `occasion` / `purpose` / `must_include` / `style` 四个键，内容自由 |
| sources | 否 | 字符串数组；素材清单，无素材降级时写 `[]` |

- 引擎不校验、不渲染这两个字段，写错也不报错；但它们是"这份稿子依据什么写的"的唯一线索，不要省。
- **页级 `source` 是数据出处，顶层 `sources` 是素材清单**，两者不要混用。
- 生成规则见 `references/brief.md`。

## 通用页字段

| 字段 | 必填 | 约束 |
|---|---|---|
| type | 是 | `cover` `content` `data` `compare` `summary` `section`，且必须被模板支持 |
| headline | 是 | ≤ 24 字符，必须是结论句 |
| source | data 页必填 | ≤ 60 字符；content/compare/summary 建议填 |
| visual | 否 | data 页放图表/表格；content 页可放配图（`kind: "image"`），其它页不允许 |
| tag | 否 | ≤ 6 字符；**内置模板已停用**（白底胶囊像按钮），只有自定义模板自带 `tag` 槽位时才渲染 |
| tip | 否 | 字符串，或 `{"kind": "exam/idea/warn", "text": "…"}`；≤ 40 字符，渲染成底部色块提示框 |
| notes | 否 | 演讲备注，≤ 400 字符；渲染进 PPT 备注页，可直接照读 |

### 强调标记 `**…**`

`headline`、`points`、`tip` 里可以用 `**` 包住关键词：正文会加粗并换成主题强调色，标题只加粗不变色。

```json
{
  "type": "content",
  "headline": "**整体结构化**是它与文件系统的本质区别",
  "points": ["**物理独立性**：存储方式改变，程序不用改"],
  "tip": {"kind": "exam", "text": "独立性靠**二级映像**保证，机制后续展开"}
}
```

- 标记不占字数：长度按去掉 `**` 后的可见字符计算。
- 每页最多强调 3 处，全部加粗等于没有重点。
- 未闭合的单个 `**` 会被当成普通标记删掉，不产生强调。

### tag / tip 的渲染条件

- 模板的对应页型必须有 `tag` / `tip` 槽位，否则返回 `TAG_NOT_RENDERED` / `TIP_NOT_RENDERED` 警告。
- `tip.kind`：`exam`（浅黄，考点）、`idea`（浅蓝，思路）、`warn`（浅红，易错辨析）。


### notes（演讲备注）

```json
{
  "type": "content",
  "headline": "增长主要来自华东区新客户",
  "points": ["华东新增 42 家，占新增总数 58%"],
  "notes": "这一页先说结论：新增客户里六成来自华东。再看两条支撑：一是华东新增 42 家，二是……"
}
```

- 建议 60–150 字的口语讲稿，先讲本页结论，再展开要点；演示者视图可直接照读。
- 只复述本页内容，不要新增数字、机构或事实。
- 超过 400 字符返回 `FIELD_TOO_LONG`。

## 局部版式 layout（自由排版）

页级可选字段 `layout`，用来在不改模板的前提下做设计感版式：渐变/图片背景、小图标、插画、自定坐标/字号/颜色。
不写 `layout` 时完全按模板槽位渲染；写了以下字段则按字段生效（全部可选）：

| 字段 | 类型 | 说明 |
|---|---|---|
| `bg` | 字符串或对象 | 页面背景：`"#RRGGBB"`/主题色名；`{"gradient": {...}}`；`{"image": "...", "overlay": {...}}` |
| `decor` | 布尔 | `false` 不画模板自带装饰（色带/色块/卡片），默认 `true` |
| `page_number` | 布尔 | `false` 不画模板自带的右下角页码（自排页码时用），默认 `true` |
| `hide` | `true` 或字符串数组 | 隐藏模板槽位（如 `["points", "source"]`）；`true` 隐藏全部槽位 |
| `slots` | 对象 | 按槽位名覆盖坐标与字体：`{槽位名: {x,y,w,h,font_size,max_lines,bold,bullet,indent_in,align,anchor,color,fill,font,spacing}}` |
| `elements` | 数组 | 自由元素，≤ 40 个，按数组顺序叠放（后画的盖住先画的） |

坐标单位统一为英寸，画布 `13.333 × 7.5`（16:9）。所有槽位与元素都必须落在页面内（`x/y ≥ 0`、`x+w ≤ 13.333`、`y+h ≤ 7.5`）。

```json
{
  "type": "content",
  "headline": "数据与数据库：描述事物的符号及其存储仓库",
  "layout": {
    "bg": {"gradient": {"colors": ["#F1F7FF", "#FFFFFF"], "angle": 115}},
    "decor": false,
    "hide": ["points", "source"],
    "slots": {"title": {"x": 0.9, "y": 0.5, "w": 11.6, "h": 0.9, "font_size": 30, "color": "#1F3A5F"}},
    "elements": [
      {"kind": "rect", "x": 0.85, "y": 1.85, "w": 5.75, "h": 3.95,
       "fill": "#FFFFFF", "fill_alpha": 0.92, "radius": 0.18, "line": "#D5DCE5"},
      {"kind": "icon", "x": 1.15, "y": 2.1, "w": 0.56, "h": 0.56,
       "name": "document", "chip_color": "#E8F1FB", "color": "#2F6FB5"},
      {"kind": "text", "x": 1.15, "y": 2.95, "w": 5.15, "h": 2.6,
       "text": "描述事物的符号记录称为数据，可用 **关键词** 强调。",
       "font_size": 15, "color": "#243244", "line_spacing": 1.5, "bullet": true, "indent_in": 0.22},
      {"kind": "image", "x": 7.0, "y": 1.8, "w": 5.2, "h": 3.5,
       "path": "images/illus.png", "fit": "contain"}
    ]
  }
}
```

### bg 背景

- 纯色：`"bg": "#F7F8FA"` 或主题色名 `"primary"`。
- 渐变：`{"gradient": {"colors": ["#EAF3FF", "#FFFFFF"], "angle": 90}}`
  - `colors`：2–4 个颜色（`#RRGGBB` 或主题色名），均匀分布；
  - `angle`：0–360，顺时针角度，`0` 从左到右，`90` 从上到下（默认 90）。
- 背景图：`{"image": "images/bg.png", "overlay": {"color": "#FFFFFF", "alpha": 0.55}}`
  - `image` 路径相对大纲文件，PNG/JPEG，按 `cover` 裁切铺满整页；
  - `overlay` 可选，整页压一层半透明色，`alpha` 0–1，用于保证前景文字可读。

### 槽位覆盖 slots

- 可覆盖字段：`x` `y` `w` `h`（英寸，`w/h ≥ 0.05`）、`font_size`（6–96 整数）、`max_lines`（1–12）、
  `bold`/`bullet`（布尔）、`indent_in`（≥ 0 且小于半个宽度）、`align`（`left/center/right`）、
  `anchor`（`top/middle/bottom`）、`color`/`fill`（`#RRGGBB` 或主题色名）、`font`（主题字体角色
  `title`/`body` 或字体族名，如 `"Microsoft YaHei"`）、`spacing`（行距倍数 0.8–2.5）。
- 覆盖后的槽位仍然不能越出页面、不能相互重叠（重叠会报 `BAD_LAYOUT`，把冲突槽位写进 `hide` 即可）。
- 槽位名不存在会报 `UNKNOWN_SLOT`，可在模板对应的 `templates/<id>/<页型>.json` 里查。
- `content`/`summary` 页把 `points` 加入 `hide` 且不写 `points` 时，不再强制要求 2–5 条要点；
  `compare` 页同时隐藏 `left_points` 与 `right_points` 且不写 `compare` 时同理。

### 自由元素 elements

公共字段：`kind`（必填，`text / rect / ellipse / line / icon / image`）、`x` `y` `w` `h`（必填，英寸）。
自由元素之间允许叠放（文字压卡片），但每个元素都必须落在页面内（否则 `BAD_ELEMENT`）。

| kind | 必填 | 可选字段（默认值） |
|---|---|---|
| `text` | `text` | `font_size`(20)、`max_lines`(6)、`bold`(false)、`bullet`(false)、`indent_in`(0)、`align`(left)、`anchor`(top)、`color`(text)、`font`(body)、`line_spacing`(主题行距)、`fill`(无底色)、`radius`(0)、`fill_alpha`(1) |
| `rect` | `fill` | `radius`(0，圆角大小)、`line`(无描边)、`line_width`(1)、`fill_alpha`(1) |
| `ellipse` | 无 | `fill`(primary)、`line`(无)、`line_width`(1)、`fill_alpha`(1) |
| `line` | 无 | `color`(divider)，画成一条高 `h` 的色条（推荐 `h=0.02–0.06`） |
| `icon` | `name` | `chip`(true，圆形/圆角底板)、`chip_shape`(circle/round)、`chip_color`(primary)、`color`(chip 为 true 时 bg，否则 primary) |
| `image` | `path` | `fit`(contain / cover / stretch)，`path` 相对大纲文件 |

- `text`：`text` ≤ 160 字（去 `**` 后计），支持 `**关键词**` 强调（加粗 + 主题强调色）；
  写了 `fill` 时自动当卡片画底色，文字按 0.12in/0.08in 内缩，`radius` 为圆角半径（英寸）。
  放不下会先自动降字号到 60%，仍放不下或超过 `max_lines` 报 `ELEMENT_OVERFLOW`，不会悄悄截断。
- `icon`：内置 19 个矢量小图标（原生自选图形拼成，可在 PPT 里改色改大小，无需外部图片）：

  `database` `document` `gear` `monitor` `user` `book` `share` `chart` `target` `lightbulb`
  `clock` `check` `list` `flag` `shield` `star` `cycle` `table` `pin`

  别名：`db`→database、`doc`→document、`settings`→gear、`screen`→monitor、`person`→user、
  `network`→share、`idea`/`bulb`→lightbulb、`time`→clock、`done`→check、`safe`/`security`→shield、
  `refresh`→cycle、`grid`→table、`location`/`marker`→pin、`bar-chart`→chart。
- `image`：PNG/JPEG（支持透明 PNG），宽高按 `fit` 放进 `x/y/w/h`；`contain` 居中留白，`cover` 裁切铺满，
  `stretch` 直接拉伸。插画/背景素材需先放到大纲目录再引用。
- 颜色只能写 `#RRGGBB` 或模板 `theme.json` 里的颜色名（`primary`/`accent`/`text`/`muted`/`bg`/`surface`…），
  推荐颜色：主色 `#1F3A5F`、强调 `#2F6FB5`/`#3C7DBF`、正文 `#243244`、次要 `#6B7A8C`、浅底 `#EAF3FF`。

### 模板侧扩展（templates/\<id\>/\*.json）

模板作者也可以直接使用这些能力，AI 写大纲时一般不用改模板：

- 页面 `bg` 同样支持纯色 / `{gradient}` / `{image, overlay}`（背景图路径相对模板目录）。
- `decor` 支持 `kind`：`rect`（色块）、`card`（圆角卡片）、`ellipse`（圆形/椭圆）、
  `image`（插画/装饰图，`path` 相对模板目录，可选 `fit`）、`icon`（同大纲 icon 字段）、
  `text`（装饰文字：`text`/`font_size`/`bold`/`color`/`font`/`align`/`anchor`）。

### layout 相关错误码

| code | 含义 |
|---|---|
| `BAD_LAYOUT` | layout 结构、坐标越界、槽位冲突、未知字段 |
| `UNKNOWN_SLOT` | hide/slots 引用了模板不存在的槽位 |
| `BAD_BG` / `BAD_COLOR` | 背景结构错误 / 颜色 token 非法 |
| `BAD_ICON` | 图标名不在内置图标库 |
| `BAD_ELEMENT` | 元素类型、字段、尺寸、坐标非法 |
| `ELEMENT_OVERFLOW` | 自由文本放不下或超过 `max_lines` |
| `IMAGE_NOT_FOUND` / `BAD_IMAGE` | layout 的元素图片/背景图找不到或无法解码 |

## cover

```json
{
  "type": "cover",
  "headline": "Q3 营收同比增长 18%，毛利率承压",
  "sub": "2026 年第三季度经营复盘"
}
```

- `sub` ≤ 30 字符，可省略。
- cover 不能有 `points`。

## content / summary

```json
{
  "type": "content",
  "headline": "增长主要来自华东区新客户",
  "points": ["华东新增 42 家，占新增总数 58%", "客单价同比提升 9%"],
  "source": "CRM 2026-Q3"
}
```

- `points`：2–5 条（summary 同规则），每条 ≤ 28 字符。
- 一条要点只放一个事实。超过 5 条请拆页。

### content 页配图

```json
{
  "type": "content",
  "headline": "数据库系统由四部分组成",
  "points": ["数据库：提供数据的存储功能", "数据库管理员 DBA：负责全面管理"],
  "visual": {
    "kind": "image",
    "path": "images/fig1-1.png",
    "caption": "图 1.1 数据库系统（教材第 6 页）"
  },
  "source": "教材 1.1.1"
}
```

| 字段 | 必填 | 约束 |
|---|---|---|
| kind | 是 | 固定 `"image"` |
| path | 是 | 相对大纲文件所在目录，或绝对路径；仅 `.png` / `.jpg` / `.jpeg` |
| caption | 否 | ≤ 40 字符，写图号和图名；没有图注时图片占满图区 |

- 图片按比例缩放后放进右侧图区并居中，正文要点自动收窄到左栏、字号降到模板声明的图片版字号。
- 每页最多 1 张图；图片宽度 < 600px 会返回 `IMAGE_LOW_RES` 警告，不阻断生成。
- 模板没有图区时返回 `IMAGE_UNSUPPORTED`；`cover` / `section` / `compare` / `summary` / `data` 页不能配图（`VISUAL_NOT_ALLOWED`）。
- 需要表格时优先用 data 页的 `table`，不要把表格截图当配图，投影会糊。

## data

```json
{
  "type": "data",
  "headline": "华东贡献了六成新增客户",
  "visual": {
    "kind": "bar",
    "categories": ["华东", "华南", "华北", "其他"],
    "series": [{"name": "新增客户数", "values": [42, 18, 11, 2]}],
    "unit": "家"
  },
  "source": "CRM 2026-Q3"
}
```

`visual.kind` 取值：

| kind | 结构 | 约束 |
|---|---|---|
| `bar` | categories / series / unit | 2–12 个分类；1–3 组 series；每组 values 长度与 categories 相同 |
| `line` | 同上 | 同上；适合时间序列 |
| `pie` | 同上 | 只能 1 组 series，2–6 个分类，不能有负值 |
| `table` | header / rows | header 2–8 列、每列 ≤ 10 字符；rows 2–10 行，每行长度等于 header |

> `image` 只在 content 页使用，写法见上文「content 页配图」，不能放在 data 页。

- `unit` ≤ 8 字符，`%` 会渲染成百分比标签，其它单位拼在数值后面。
- 表格单元格可以是字符串或数字；数字右对齐并按数值处理，建议 ≤ 20 字符。
- 最多 12 个分类。超过就会挤；不要试图把 top 10 以外的数据塞进来。

## compare

```json
{
  "type": "compare",
  "headline": "改造后单均成本下降 11%",
  "compare": {
    "left": {"label": "现状", "points": ["单均成本 8.6 元", "时效 31 小时"]},
    "right": {"label": "目标", "points": ["单均成本 7.6 元", "时效 22 小时"]}
  },
  "source": "测算模型 v3"
}
```

- 左右各 1–4 条，每条 ≤ 28 字符；`label` ≤ 10 字符。
- 左右条数尽量对齐，读者会自动比较。
- `简约深蓝` 支持 compare，两栏各带一张浅色卡片，适合「文件系统 vs 数据库」这类对照。

## section

```json
{"type": "section", "headline": "项目背景：履约成本连续两季上升", "kicker": "01"}
```

- `沉稳炭灰` 与 `简约深蓝` 支持；`简约深蓝` 的过渡页是深蓝底、大序号，适合 90 分钟长课分节停顿。
- `kicker` ≤ 8 字符，通常是 `01` 这类序号。

## 引擎会返回什么

所有命令都输出 JSON：

```json
{
  "ok": false,
  "code": "BAD_POINTS_COUNT",
  "message": "要点数量为 1 条",
  "errors": [{"code": "BAD_POINTS_COUNT", "message": "...", "slide": 2, "slot": "points", "hint": "..."}],
  "warnings": []
}
```

- `errors` 非空时 `build` 不生成文件。
- `warnings` 不阻断构建：截断、缺来源、数字无出处会出现在这里。
- `qa` 字段是生成后的结构自检结果；`code: "QA_FAILED"` 表示文件已写出但不可交付。

完整字段与文案规则见 `writing-rules.md`。