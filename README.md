# PPTQoder 开源版

开源、可离线运行的 PPTX 生成引擎：结构化大纲 JSON → 可编辑 PowerPoint 文件。
面向中文汇报场景，引擎本身不依赖网络、模型 API、服务器或 API Key；
大纲由宿主 Agent 写，那一步调用模型仍需要联网。

本目录是**完整功能的开源本地版**，免费、不限次，内置 3 套基础模板。另有一个付费云端版（PPTQoder Cloud），
卖点不是多出来的生成能力，而是免安装、AI 大纲、扫描件 OCR、更多模板和持续新增的模板包。

- 模型只负责写大纲，不写排版代码；
- 写大纲前先过“素材清单 + 简报卡”两道闸门，不让模型凭主题编内容；
- 渲染、折行、字号下降、表格/图表由固定 Python 代码完成；
- 生成前先做版式模拟，放不下就返回结构化错误，不会产出半页文字；
- 生成后自动做结构质检，可选的 PowerPoint COM 验收做真实几何检查；
- 支持页级自由排版 `layout`：渐变/图片背景、19 个内置矢量小图标、插画图、
  自定义坐标/字号/颜色，全部输出可编辑的原生 PPT 图形。

## 两个版本怎么选

| | 开源本地版（本目录） | 云端 Pro |
|---|---|---|
| 费用 | 免费，本地不限次 | 按成功生成的份数购买 |
| 运行位置 | 你的电脑 | 服务商服务器 |
| 环境 | Python 3.10+、python-pptx、Pillow | 不用装 Python，Agent 直接调用 |
| 大纲来源 | 宿主 Agent 用自有模型写 | 平台 AI：关键词、资料、PDF 都能生成 |
| 扫描版 PDF | 不支持 | 支持 OCR |
| 模板 | 3 套基础模板，可自行增改 | Pro 模板包（现 3 套，持续新增），服务端注入 |
| 改稿 | 改大纲 JSON 后重渲染 | 提交大纲由服务端重渲染；**不提供在线编辑 PPT** |
| 适合 | 要掌控、能装环境、可二次开发 | 开箱即用、不想碰环境 |

- 开源版仓库：https://github.com/yang1429/ppt-builder
- 云端版：`pptqoder-cloud`（客户侧技能）+ `host`（服务端），按次扣费。

## 安装到 Agent

把整个 `pptqoder/` 目录放进 Agent 的技能目录即可，`SKILL.md` 是入口，`engine/` 不要拆开。

- TRAE：放到 `~/.trae-cn/skills/pptqoder`（Windows 为 `C:\Users\<你>\.trae-cn\skills\pptqoder`）
- 其他 Agent：放到其 skills 目录，或只在当前项目内引用本目录

技能本身不需要联网；生成时由宿主的模型写大纲。

## 环境

- Python 3.10+（实测 3.12.7）
- `python-pptx` 1.0.2
- `Pillow` 10.4.0
- 测试：`pytest`（实测 7.4.4）
- 可选验收：Windows + Microsoft PowerPoint + `pywin32`

```bash
pip install python-pptx pillow pytest
```

Windows 上文本度量使用系统 `Microsoft YaHei`；Linux 服务器需要安装 CJK 字体
（`fonts-noto-cjk`）才能得到一致的字宽，详见 `assets/fonts/README.md`。

## 快速开始

```bash
python scripts/build.py templates
python scripts/build.py check tests/fixtures/清爽蓝白.json
python scripts/build.py build tests/fixtures/清爽蓝白.json -o out/清爽蓝白.pptx --confirm
python scripts/qa_com.py out/清爽蓝白.pptx --export-dir out/清爽蓝白-png
```

全部命令输出 JSON；非 0 退出码代表 `ok: false`。
`build` 会自动调用 `scripts/validate_pptx.py` 做结构自检。
`build` 不加 `--confirm` 时只返回 `CONFIRM_REQUIRED`，不写任何文件。

## 生成流程

0. **素材与简报**：有资料先跑 `python scripts/gather.py <素材目录> --out <交付目录>/.draft/<name>-sources.json`
   拿文件清单，宿主读正文后把“要点 → 出处”写进 `.draft/<name>-sources.md`；
   再把受众、场合、必含模块、页数、风格写成 `.draft/<name>-brief.json` 并请用户确认。
   没有资料时明说“只能写定性判断”，用户同意后才继续。规则见 `references/brief.md`；
1. 宿主 Agent 用**自己的模型额度**写大纲，存到 `<交付目录>/.draft/<name>.json`；
2. `check` 返回逐页可读大纲（`outline`）、页数、模板、`cost_if_confirmed`（当前未扣）和告警；
3. Agent 把每页标题/要点/图表列给用户，并以提问收尾（先改哪几页 / 是否生成），等明确回答；
4. `build ... --confirm` 才渲染，交付 PPTX 与 `<name>-png/` 图片文件夹；
5. `.draft/` 里的 JSON 是中间文件，不交付、不贴原文。

第 0 步的意义：素材决定说得对不对，简报决定讲给谁听，这两件事都发生在大纲之外。
跳过它直接写大纲，等于模型自己拟需求，后面返工比重写还贵。

`--confirm` 是流程闸门，不是计费器。本目录不联网、不记账、不存密钥。

### 次数落账（仅接入宿主平台时需要）

开源版本地使用免费、不限次，可以直接忽略 `charge` 字段。
只有把 skill 接入按次售卖的宿主平台时，平台才按 `build` 的最终 JSON 落账：

| build 结果 | 扣次 |
|---|---|
| `ok: true` 且 `deliverables` 非空 | 扣 1 次，返回 `"charge": {"credits": 1, "status": "due"}` |
| `CONFIRM_REQUIRED` / `QA_FAILED` / `INTERNAL` / 参数错误 | 不扣，`"charge": null` |

`check` 只返回 `cost_if_confirmed` 预告，从不产生 `charge`。平台按成功结果落账一次，
不要在用户确认时预扣。生成成功后不要再跑 `build` 导图（会再产生一次 `charge`），
图片用 `qa_com.py` 导出。

## 目录

```
engine/
  constants.py   画布、字数上限、行高常量（唯一事实来源）
  measure.py     CJK 字体解析与真实字宽测量
  fit.py         折行、字号下降、截断、多段块的高度预算
  layout.py      模板加载、安全区、槽位重叠校验、背景与槽位覆盖
  content.py     页型与字段的映射（渲染器和检查器共用）
  icons.py       19 个内置矢量小图标（原生自选图形拼成）
  elements.py    自由排版元素（text/rect/ellipse/line/icon/image）的校验与适配
  validate.py    大纲 JSON 校验与归一化
  checker.py     不写文件的版式模拟
  charts.py      图表选型、表格列宽/行高/单元格折行
  render.py      JSON → PPTX 字节流
  cli.py         check / build / templates 实现
scripts/
  build.py       SKILL 唯一入口，带确认闸门与 QA
  gather.py      素材目录扫描，输出文件清单 JSON（不抽正文）
  validate_pptx.py  零依赖 PPTX 结构检查
  qa_com.py      开发用 PowerPoint 几何验收 + PNG 导出
  calibrate.py   行高常量校准脚本
templates/       三套中文基础模板（简约深蓝 / 沉稳炭灰 / 清爽蓝白），纯 JSON（Pro 模板包由宿主经 PQ_TEMPLATE_DIRS 注入）
previews/        内置模板封面预览图（templates 命令 details[].preview 指向这里）
references/      大纲 schema、素材与简报、授课规则、文案规则、模板目录、示例
tests/           pytest + 三份端到端 fixture
```

## 工作原理

1. **校验**：`validate_outline` 检查 schema、字数、页型、图表/表格结构，归一化字段。
2. **版式模拟**：`check_outline` 用与渲染完全相同的度量、槽位和字号规则试排；
   溢出、整条丢弃、标题截断在写文件前就报错。
3. **渲染**：`render()` 返回 `bytes`，不落盘、不读环境变量、不联网。
4. **质检**：生成后跑 `validate_pptx.py`；开发机上可再跑 `qa_com.py` 检查真实几何。

### 折行与行高

- CJK 逐字换行，拉丁按词换行；收尾标点并回上一字，避免行首出现"逗号"。
- 可用宽度乘 `SAFE_RATIO = 0.97`，吸收字距误差。
- 单倍行高按 **1.2em** 计算，并用精确 `spcPts` 写入 PPTX。
  该值由 `scripts/calibrate.py` + PowerPoint COM 实测得出：20pt、140% 行距 → 每行 34pt。
- 放不下时逐级降字号（最低为设计字号的 60%），仍放不下才截断并报告。

### 表格

- 列宽按内容权重分配，单元格按可用宽度折行，最多两行。
- 行高显式写入，避免 PowerPoint 打开后自动撑高导致越界；行高会在可用区域内放大到 0.6 in 封顶，并整体垂直居中，避免"一条窄表浮在白纸上"。
- 表头深蓝底白字加粗、隔行浅底、四边 0.9pt 柔和边框（颜色取 `table_head` / `table_zebra` / `table_line`）；首列用主色，方便扫读维度。
- 单元格超长会被省略号截断并产生 `TABLE_TRUNCATED` warning。

### 视觉重量（v0.2）

- `**关键词**`：正文加粗 + 主题强调色，标题只加粗；标记不计入字数。
- `tag`：标题栏右侧小标签（考点/高频/易错），≤ 6 字；模板无槽位时给 `TAG_NOT_RENDERED` 警告。
- `tip`：底部色块提示框，`kind` 取 `exam`/`idea`/`warn` 决定配色，≤ 40 字、一行。
- 配图自动套白色圆角卡片 + 细边框 + 图注，扫描线稿不再直接贴在底色上。
- 装饰元素支持 `kind: "card"`（圆角 + 描边），用于 compare 双栏卡片。

### 自由排版（v1.5）

不想被模板槽位框住时，在页级写 `layout`（字段与示例见 `references/outline-schema.md`）：

- `bg`：纯色 / 2–4 色线性渐变（`{gradient: {colors, angle}}`）/ 背景图（`{image, overlay}`，cover 裁切）；
- `decor: false`：关闭模板自带装饰，整页自己设计；`page_number: false` 关闭自带页码；
  `hide` 隐藏模板槽位；`slots` 覆盖槽位坐标、字号、颜色、字体、行距；
- `elements`：`text` / `rect` / `ellipse` / `line` / `icon` / `image`，按数组顺序叠放，画布内自由定位；
- `icon`：19 个内置矢量小图标（`database document gear monitor user book share chart target lightbulb clock check list flag shield star cycle table pin`），
  由 PowerPoint 原生自选图形拼成，支持圆形/圆角底板（chip），可在 PPT 里直接改色、缩放；
- 自由元素也走同一套折行/测量：文本放不下先降字号到 60%，仍放不下报 `ELEMENT_OVERFLOW`，不截断；
- 模板侧 `decor` 同步支持 `ellipse` / `image` / `icon` / `text`（装饰文字、大编号），`bg` 支持渐变与背景图。

## 测试与验收

```bash
python -m pytest tests -q
```

覆盖度量、折行、模板几何、字段校验、三套内置模板（注入 Pro 包后六套）的端到端渲染。

真实渲染验收（可选，需要 PowerPoint）：

```bash
python scripts/qa_com.py out/清爽蓝白.pptx --export-dir out/png
```

检查项：形状是否在页面内、文本是否在形状内（容忍 4pt 字形边距）、导出 PNG 供肉眼检查。
验收前不要声称"视觉已验证"。

## 新增模板

复制 `templates/清爽蓝白/` 为新目录，然后：

1. 改 `meta.json` 的 `id` / `name` / `page_types`；
2. 改 `theme.json` 的配色、字体、页边距、行距；
3. 改各页 `*.json` 的槽位坐标；
4. 跑 `python scripts/build.py templates` 确认被识别；
5. 用 `check` 跑一遍 fixture，槽位越界/重叠会在加载时报 `TEMPLATE_INVALID`。

槽位规则：必须在 `margin_in` 安全区内、互不重叠、包含该页型必需槽位
（cover: title；content: title+points；data: title+chart；summary: title+points；
compare: title+left_points+right_points；section: title）。

content 页可选 `image_zone`（x/y/w/h 加 caption_h、gap、points_font_size、points_max_lines）：
有配图时 points 槽位自动收窄到图区左侧，并按图区声明的字号与行数排版。

模板 `bg` 可写纯色、`{"gradient": {"colors": [...], "angle": 90}}` 或
`{"image": "bg.png", "overlay": {"color": "#FFFFFF", "alpha": 0.6}}`（图片路径相对模板目录）；
`decor` 支持 `rect` / `card` / `ellipse` / `image` / `icon` / `text`，模板加载时会校验颜色、图标名与图片是否存在。

### Pro 模板包（宿主注入）

三套进阶模板（`极简·灰度` / `雾彩·淡雅` / `水墨·留白`）不在开源包里，由宿主平台
通过环境变量注入，客户端与开源版的 `templates/` 保持 3 套：

```
PQ_TEMPLATE_DIRS=D:\path\to\host\templates
```

- `python scripts/build.py templates` 会列出内置 + 注入目录里的全部模板，并在 `details` 里返回中文名、适用场景、封面预览图绝对路径 `preview` 与 `computer:///...` 链接 `preview_url`（内置模板图为 `previews/<id>.png`，Pro 模板为各自模板目录下的 `preview.png`）；选模板前必须用 Markdown 图片直接展示封面预览图，按实际返回选 `template_id`；
- 同 id 模板同时存在时，内置目录优先；
- 没有注入时用 Pro 模板会返回 `UNKNOWN_TEMPLATE`，`hint` 里列出当前可用模板。

## 已知边界

- 封面底行（`meta` 槽位）由 `audience` / `presenter` / `date` 三个顶层字段按固定顺序拼成
  `听众：信息22 · 讲解人：张三 · 时间：2026年12月16日`；`date` 省略时引擎自动取当天日期，
  `audience` / `presenter` 缺省则整段省略，`时间` 始终保留。
- 只支持中文排版标定；英文可混排，但版式按中文设计。
- 正文配图只在 content 页：`visual.kind="image"`，单页 1 张，PNG/JPEG，按比例放进右侧图区，
  图注 ≤ 40 字，要点自动收窄到左栏；另有页级 `layout` 支持渐变/图片背景、内置矢量图标库、
  插画图与自由排版。仍不支持动画、SmartArt、字体嵌入、SVG 与外部图标字体。
  演讲备注页可用（每页 `notes`，≤ 400 字）；备注要按 `references/writing-rules.md` 第七节写，
  引擎只校验长度与“配图在右却写左边的图”这类可检测的硬伤（`NOTES_VISUAL_SIDE` warning），
  事实与语义是否正确需要人工通读。
- 不嵌入字体：python-pptx 无此能力，换机器打开可能发生字体替换。
- 图表为 PowerPoint 原生图表，可编辑；但数据标签位置由 PowerPoint 决定。
- 不做内容改写：大纲写得空，排版救不回来。
- 素材清单、溯源表、简报卡都是 `.draft/` 里的过程文件，引擎不校验、不渲染；
  大纲顶层的 `brief` / `sources` 也会被忽略，只用于追溯。
- 本目录是完整开源版，只包含本地引擎与 3 套基础模板；网页工作台、AI 大纲、
  扫描件 OCR、模板商店等能力不在开源范围，见云端版 `pptqoder-cloud`。
  本地开源版不计费，`--confirm` 只是流程闸门；云端版按成功生成的份数计费。

## 开源协议

MIT，见 [LICENSE](LICENSE)。可商用、修改和再分发，保留版权声明即可。

## 验收记录

2026-11-24：三套模板共 33 页（13 / 10 / 10），PowerPoint COM 几何检查 0 违规，
33 页 PNG 全部导出并逐页目检；`pytest` 58 项通过。

2026-12-16：新增 content 页配图（`visual.kind="image"`），6 套模板补 `image_zone`；
14 页教材示例（6 图 + 1 表）COM 几何检查 0 违规；`pytest` 80 项通过。

2026-12-16：封面底行拆成 `audience` / `presenter` / `date` 三段拼接（`date` 缺省取当天日期），
不再把讲解人塞进 `audience`；6 套模板 meta 槽位未动，14 页示例重新生成并通过几何验收。

2026-12-16：开源包收敛为 3 套基础模板（清爽蓝白 / 沉稳炭灰 / 简约深蓝），
`极简·灰度` / `雾彩·淡雅` / `水墨·留白` 移到 Pro 模板包，由宿主经 `PQ_TEMPLATE_DIRS` 注入；
`pytest` 75 项通过（含 Pro 包注入用例）。

2026-12-20：新增 Step 0.5「素材与简报」闸门（`references/brief.md`）与素材扫描脚本
`scripts/gather.py`（零新依赖，只描述文件、不抽正文）；大纲顶层可带 `brief` / `sources`
追溯字段（引擎忽略）；`pytest` 80 项通过。

2026-12-20：新增「提炼不能失真」三条（定义限定词不删、对照表优先 table、图文要素一致）与
授课课件六条（`references/teaching-deck.md`，`purpose: teaching` 时必读）；
`pytest` 80 项通过。

2026-12-26：新增页级自由排版 `layout`（渐变/图片背景、19 个内置矢量图标、插画图、
自定义坐标/字号/颜色、隐藏模板装饰）与模板 `decor` 的 `ellipse`/`image`/`icon`/`text`；
3 页渐变+图标+插画示例经 PowerPoint COM 导出，几何检查 0 违规；`pytest` 104 项通过。