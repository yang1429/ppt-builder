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
  "template_id": "quarterly-review",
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
| template_id | 是 | 内置 `quarterly-review` / `project-proposal` / `course-defense`；宿主注入 Pro 模板包后可用 `minimal-mono` / `mist-pastel` / `ink-wash`，以 `build.py templates` 返回为准 |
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
    "style": "course-defense 浅色"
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
- `course-defense` 支持 compare，两栏各带一张浅色卡片，适合「文件系统 vs 数据库」这类对照。

## section

```json
{"type": "section", "headline": "项目背景：履约成本连续两季上升", "kicker": "01"}
```

- `project-proposal` 与 `course-defense` 支持；`course-defense` 的过渡页是深蓝底、大序号，适合 90 分钟长课分节停顿。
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