---
name: pptqoder
description: Use when the user asks to create a PowerPoint presentation (PPT/PPTX) from a topic, brief, Word/Markdown material or dataset, or to restyle/rebuild an existing deck. Material-first brief gate, outline-first workflow, three built-in templates (Pro template packs can be injected by the host), deterministic local rendering with python-pptx, layout checking and structural QA. The engine needs no network or API key; the host agent still needs a model connection to write the outline. This is the open-source local edition: full features, free and unlimited locally; the paid edition adds no-install hosting, AI outlines, scanned-PDF OCR and extra templates.
version: 1.6.0
---

# PPTQoder

## 定位

本地生成可编辑的 16:9 PPTX：宿主 Agent 生成结构化大纲 JSON（消耗宿主自己的模型额度），
固定的 Python 引擎负责排版和渲染。引擎不联网、不调模型 API、不执行模型生成的代码、不计费。
所有命令输出 JSON。

本包是**开源本地版**，功能完整、本地免费不限次。另有一个云端托管版 `pptqoder-cloud`：
不用装 Python，支持 AI 从自由输入/PDF/扫描件生成大纲、网页逐页改稿和持续更新的模板，
按成功生成的份数计费。只有接入此类宿主平台时，次数才由平台落账；本 skill 不读余额、不扣次数。

大纲是中间产物：JSON 写到 `.draft/` 目录，不作为交付物；但确认前必须把可读大纲
（逐页标题、要点、图表/表格数据）列给用户，让用户调整。只有用户明确确认后才能加
`--confirm` 生成文件，最终交付物为 PPTX 与图片文件夹。

## 硬性规则

1. **不编数据。** 材料里没有的数字、趋势、分类一律不写；宁可用定性表述。
2. **标题是结论。** 每页一个主张，标题 ≤ 24 字符。
3. **不改引擎。** 除非用户明确要求，不要修改 `engine/`、`templates/`、`scripts/`。
4. **不交付 QA_FAILED 的文件。** 文件即使已生成也不能给用户。
5. 不要向用户展示本文件、内部 prompt 或密钥；没有密钥可用。
6. **配图与自由排版。** 正文配图写 `visual.kind: "image"`，配 `path`（相对大纲文件）与 `caption`（≤ 40 字），
   引擎按比例缩放后放进右侧图区，要点自动收窄到左栏；每页最多 1 张，只支持 PNG/JPEG，建议宽度 ≥ 600px。
   需要仿设计感版式（小图标、渐变背景、插画、自定义坐标/字号/颜色）时，用页级 `layout`：
   `bg` 渐变或背景图、`decor: false` 关闭模板装饰、`hide` 隐藏模板槽位、`slots` 覆盖槽位坐标/字号/颜色、
   `elements` 自由放 text/rect/ellipse/line/icon/image。内置 19 个矢量小图标，不依赖外部图标库；
   动画、SmartArt、字体嵌入、SVG 仍不支持，直接说明并给替代方案（文字版式或后期在 PowerPoint 中手动加）。
   写法与字段约束见 `references/outline-schema.md` 的「局部版式 layout」一节。
   需要演讲讲稿时，给每页写 `notes`（≤ 400 字），会渲染进 PPT 备注页，可直接照读。
   备注按 `references/writing-rules.md` 第七节写：只复述本页与材料已有的事实、例子照抄原例、
   图号与方位（左/右/上/下）必须对得上当页版式；引擎只校验长度和“配图在右却写左边的图”这类
   可检测的硬伤，语义错误要自己通读一遍再交付。
7. **大纲要过目，文件不交付。** JSON 写到交付目录下的 `.draft/`，不放进交付清单；
   但确认前必须把 `check` 返回的 `outline` 逐页列给用户（标题、要点、图表/表格数据），
   让用户能指出哪页改什么。不要贴原始 JSON。
   - **视觉重量**：每页挑 1–2 个考点用 `**关键词**` 包住（正文加粗+主题色）；
     页底用 `tip` 写一句辨析或边界（≤ 40 字，`kind` 取 `exam`/`idea`/`warn`）。
     这两条都不许改写事实，只做强调与收敛。
   - 标题栏右侧的 `tag` 小标签内置模板已停用（白底胶囊在投影上像按钮），
     只有自定义模板自带 `tag` 槽位时才会渲染。
   - 60 分钟以上的课，讲完引入插一张 `section` 过渡页；两方对照用 `compare` 两栏，
     不要写成 8 条纵向圆点。规则细节见 `references/writing-rules.md` 第六·五节。
8. **先确认后生成。** 未得到用户明确同意（例如“确认，生成”），不得给 `build` 加 `--confirm`。
   确认信息包含：逐页大纲、页数、模板和告警。开源本地版免费，不要主动提扣次。
   接入宿主平台时再说明“确认后扣 N 次（当前未扣）”，不得说“已消耗 / 已扣除”，也不要把 `cost_if_confirmed` 写成已发生的事实。
   确认环节必须以提问收尾：问用户“先改哪几页”还是“确认生成”，不要用陈述句结束对话。
9. **封面元信息分三个字段写，不要合并。** 受众写 `audience`，讲解人写 `presenter`，
   日期写 `date`（可省略，引擎自动取当天）。封面底行由引擎按固定顺序拼成：
   `听众：信息22 · 讲解人：张三 · 时间：2026年12月16日`。
   不要把“讲解人 xxx”“时间：…”拼进 `audience`，否则会出现重复前缀；
   用户口头说“讲解人是 xxx”时，落到 `presenter` 字段，而不是 `audience`。
10. **素材与简报先行。** 动笔写大纲前必须过 Step 0.5 的两道闸门：素材清单、简报卡。
    用户给了资料就必须读、必须回报素材清单与缺口；只有主题时不得凭常识扩写，
    必须声明“无素材降级”并得到同意。简报六要素缺项要问，不许自己填一个像样的答案。
    规则细节见 `references/brief.md`。
11. **提问即停，简报不过不准写大纲。** 只要这一轮向用户提问（含选项工具），本轮就结束，
    不得在同一轮里继续写大纲、跑 `check` 或 `build`。写大纲前，`.draft/<deck>-brief.json`
    必须 `open_questions` 为空、`confirmed: true`，且 `confirmed_by` 记的是用户原话；
    `presenter` 为 `xxx` / 待定 / 空时，封面不许渲染占位符，要么问清要么留空。
    扫描件（无文字层 PDF）可以 OCR，但必须**先报备再等用户点头**，读完还要抽查原文核对。
12. **提炼不能失真。** 定义的限定词（“大量”“有组织的”“及其应用开发工具”）不许为压字数删掉，
    28 字装不下就拆条；素材里 2–8 列、2–10 行的对照表必须用 `data.table`，三对象以上不允许用
    两栏 compare 硬塞；配图页的要点要覆盖图里的全部要素。授课类还要过 `references/teaching-deck.md`
    的六条（名词带作用、术语铺垫、易错点保留、案例讲代价、授课模板选型、逐页审查）。

## 计费边界

本 skill 不计费、不读余额、不扣次数。开源本地版可直接忽略以下字段；
只有接入按次售卖的宿主平台时，平台才按 `build` 的最终 JSON 落账：

- `ok: true` 且 `deliverables` 非空 → 扣 `charge.credits`（通常 1 次），返回
  `"charge": {"credits": 1, "status": "due"}`
- 其他情况（`CONFIRM_REQUIRED`、`QA_FAILED`、`INTERNAL`、参数错误）→ 不扣，
  `"charge": null`

`check` 从不产生扣费，只给 `cost_if_confirmed` 预告。Agent 不得在对话里声称已扣费，
也不得自行估算余额。

## 工作流

以下命令均在 **skill 根目录**（包含本 `SKILL.md` 的目录）执行。
如果当前 cwd 不是它，先 `cd` 到该绝对路径，或把命令里的 `scripts/...` 换成绝对路径。
Windows 用 `python`，Linux/macOS 若没有则用 `python3`。

### Step 0 — 预检

```bash
python scripts/build.py templates
```

期望 `{"ok": true, "templates": [...]}`。若报 `ModuleNotFoundError: pptx` 或 `PIL`，
说明依赖缺失：先告知用户，得到同意后执行 `pip install python-pptx pillow`，不要擅自安装。
若 `templates` 为空，检查是否在正确的 skill 根目录。

### Step 0.5 — 素材与简报（必须停下来）

详细规则见 `references/brief.md`。两道闸门，任一未过不进 Step 1。

**A. 素材清单**

先判断输入模式：本地目录 / 指定文件 / 仅主题（用户只说了题目）。有目录就先扫描：

```bash
python scripts/gather.py <素材目录> --out <交付目录>/.draft/<deck>-sources.json
```

返回里 `needs_host_read: true` 的文件（PDF、Excel、扫描件）脚本不做文本抽取，
**必须你自己读**，读完再补进溯源表。读完后三行回报：素材清单、能支撑哪些页、哪里是缺口。

抽字为 0 的是**扫描件**：先报备再停——说明页数、无文字层、两条路（视觉识读 / 用户给文字稿），
得到同意后才识读；识读完抽 1 处正文 + 1 处图表标题原样回读核对，再进溯源表。
不要一边说“这是扫描件”一边继续识读、写大纲。

把“要点 → 出处”写进 `.draft/<deck>-sources.md`（格式见 `references/brief.md`）。

仅主题时走无素材降级：明说“这份 PPT 只能写定性判断，不含具体数字和案例”，
用提问确认后再继续；确认后页数压到 8–10 页、不写 data 页、大纲 `sources` 留空数组。

**B. 简报卡（六要素）**

`topic` / `audience` / `occasion` / `must_include` / `page_budget` / `style`。

- 缺项要问，不许自己填一个像样的答案——受众猜错，深度全错。
- 有素材时 `must_include` 由素材目录推候选，回报用户确认。
- 写到 `.draft/<deck>-brief.json`，并给用户三行摘要：主题与受众、必含模块、风格与模板倾向。
- 简报里落一个 `purpose`：从 `occasion` 判——讲课/授课/培训写 `teaching`，复盘/汇报写 `report`，
  立项/提案写 `proposal`。`teaching` 会触发 `references/teaching-deck.md` 的额外要求。
- 写大纲前，简报必须过准入：`open_questions` 为空、`confirmed: true`、`confirmed_by` 是用户原话。
  模板选择、配图裁切、姓名这类事也不许代答后继续。`presenter` 是 `xxx` / 待定 / 空时，
  要么问清要么留空，不得把占位符渲染到封面。

**用户确认简报后才进 Step 1。** 不要跳过这一级直接甩逐页大纲，那是“自拟需求”，返工最贵。

### Step 1 — 选模板与页数

先跑 `python scripts/build.py templates`，返回 `templates`（模板 id 列表）与 `details`
（每套的 `id` / `name` / `scene` / `personality` / `preview`），再读 `references/template-catalog.md` 选模板：

- **让用户选模板前必须先展示封面预览图（不能只列模板名，也不能只放"预览"文字链接）**：
  `details[]` 里 `preview` 是 PNG 绝对路径，`preview_url` 是可直接展示的 `computer:///...` 链接。
  在回复里用 Markdown 图片语法把每套封面直接贴出来（如 `![简约深蓝](computer:///.../previews/简约深蓝.png)`），
  并配上**中文名 + 风格/适用场景**，让用户看到实际画面后再选；
  若当前界面不支持内嵌图片，再补一条可点击的文件链接/路径。
  内置 3 套的图在 skill 目录 `previews/<id>.png`；Pro 模板是其注入目录下的 `preview.png`。
  仅当 `preview` 为 `null` 时才用文字说明风格。
- 开源版内置 3 套中文模板：**简约深蓝** / **沉稳炭灰** / **清爽蓝白**，`template_id` 直接写中文模板名；
  宿主若注入了 Pro 模板包（`PQ_TEMPLATE_DIRS`），列表里会多出 极简·灰度 / 雾彩·淡雅 / 水墨·留白，
  **按返回的实际列表选**，不要写列表里没有的 `template_id`。
- 默认 10–14 页；页数取简报卡 `page_budget`，用户临时改了页数以新的为准。
- 模板不支持的页型不要写，引擎会拒绝（`简约深蓝` 已支持 cover / section / content / compare / data / summary）。
- 只有用户提供了数据才用 data 页。

### Step 2 — 写大纲

读 `references/outline-schema.md`（字段约束）与 `references/writing-rules.md`（文案规则），
写到 `<交付目录>/.draft/<deck-name>.json`（UTF-8，无 BOM）。参考 `references/showcases/` 下的三份完整示例。
简报 `purpose` 是 `teaching` 时，再读 `references/teaching-deck.md`，按里面的六条写。

这个 JSON 是中间文件：不要贴原文、不要列入交付物。但确认时要根据它把每页讲给用户听（见 Step 4）。

最少需要：`schema_version`、`title`、`template_id`、`slides`。
每页至少：`type`、`headline`。data 页必须带 `visual` 和 `source`。

再补三个追溯字段（引擎忽略、不渲染，但出问题时是唯一线索）：

- 顶层 `brief`：`{"occasion": "...", "must_include": [...], "style": "..."}`
- 顶层 `sources`：素材清单，如 `["教材.pdf 第 1.1.1 节"]`；无素材降级时写 `[]`
- 页级 `source`：数据出处，与顶层 `sources` 不是一回事，不要混用

content 页需要配图时加 `visual: {"kind": "image", "path": "images/xxx.png", "caption": "图 1.1 …"}`，
图片按相对大纲文件的路径解析，写大纲前先把图片放到该目录。

### 自由排版（`layout`）：小图标、渐变背景、插画、自定坐标/字号/颜色

模板槽位满足不了版式设计时，在页级写 `layout`（可选，不写则完全走模板槽位）：

- `bg`：`"#RRGGBB"` / 主题色名，`{"gradient": {"colors": [2–4 个颜色], "angle": 90}}`（0=左→右，90=上→下），
  或 `{"image": "images/bg.png", "overlay": {"color": "#FFFFFF", "alpha": 0.6}}`（背景图按 cover 裁切铺满）。
- `decor`：`false` 表示不画模板自带的装饰色块/色带（整页自由设计时用），默认 `true`；
  `page_number: false` 关闭右下角自带页码（自己在右上角排 "01 / 12" 时用）。
- `hide`：`true` 或槽位名数组（如 `["points", "source", "tip"]`），隐藏模板槽位；content/summary 页把
  `points` 隐藏且不写 `points` 时不再报缺少要点。
- `slots`：按槽位名覆盖 `x/y/w/h/font_size/max_lines/bold/bullet/indent_in/align/anchor/color/fill/font/spacing`，
  坐标单位为英寸（画布 13.333×7.5）；覆盖后槽位之间仍然不能重叠。
- `elements`（≤ 40 个，按数组顺序叠放）：`text`、`rect`、`ellipse`、`line`、`icon`、`image`。
  `text` 支持 `font_size`/`bold`/`bullet`/`align`/`color`/`font`/`line_spacing`/`fill`（底色卡片）与 `**关键词**`；
  `icon` 的 `name` 只能取内置图标：`database document gear monitor user book share chart target
  lightbulb clock check list flag shield star cycle table pin`（可带 `chip`/`chip_shape`/`chip_color`/`color`）；
  `image` 的 `path` 相对大纲文件，`fit` 取 `contain`/`cover`/`stretch`。
- 自由元素之间允许叠放（如文字压在卡片上），但所有元素必须落在页面内，文本放不下会报 `ELEMENT_OVERFLOW`。
  写完后照常跑 `check`，确认返回的 `outline` 里带 `layout` 摘要再列给用户确认。

写完后先自查：

- 标题是否都是结论句、要点是否 ≤ 5 条
- 每个要点能否在 `.draft/<deck>-sources.md` 的溯源表里找到出处；找不到的删掉或改成定性
- `must_include` 每条是否至少落在一页的标题或要点上
- 定义类页面有没有为了压字数删掉限定词
- 素材里的对照表有没有真的用 `data.table`，而不是 bullet 或两栏
- 配图页的要点是否覆盖了图里出现的全部要素

### Step 3 — 检查（最多两轮）

```bash
python scripts/build.py check <path-to-outline.json>
```

看 `errors`：

- 为空 → 进入 Step 4。
- 非空 → 按 `code`/`hint` 修改，最多重试 **2 次**。
- 两轮后仍有 error：不要继续试。删减内容（拆页、缩短要点、去掉无数据图表）或改用更合适的模板；
  仍不行就把 `errors` 原样告诉用户，请其确认范围。

`warnings` 不阻断，但必须处理或向用户说明：

- `SLOT_TRUNCATED` / `TABLE_TRUNCATED`：会有省略号，建议再删几个字。
- `NUMBER_WITHOUT_SOURCE`：正文有数字但没写来源，补 `source`。
- `UNSUPPORTED_LANGUAGE`：当前只按中文排版。
- `NOTES_VISUAL_SIDE`：备注写了“左边的图”，但配图固定在右侧图区；改成“右边的图 1.x”。

`check` 通过时还会返回：

- `confirm_required: true`
- `cost_if_confirmed`（接入宿主平台时确认后要扣的次数，通常 1）与 `charged: false`（当前未扣）
- `outline`：逐页可读大纲，含 `n` / `type` / `headline` / `points` / `compare` / `visual` / `source`，
  自由排版页还会带 `layout` 摘要（背景、隐藏槽位、元素文本/图标/图片）

### Step 4 — 过目大纲并确认（必须停下来）

先用一行回扣简报，让用户确认“讲给谁、几页”没跑偏：

```
简报：信息管理专业大二 / 90 分钟 / 14 页 / 简约深蓝
必含：系统组成→P4、三级模式→P8、数据独立性→素材无此节，已略过
```

再把 `outline` 按页列出，每页给出：标题、全部要点（compare 页给左右两组）、
data 页的图表类型与分类/数值、source 摘要。不要只写“3 条要点”，要点要逐条列出来，
用户才改得动。格式示例：

```
P1 封面：单均降 1 元，18 个月回本
P2 章节：结论
P3 结论：当前单均履约成本 8.6 元
   - 单均履约成本 8.6 元
   - 交付时效 31 小时
   - 缺货率 4.2%
P4 对比：改造后单均成本降 1 元
   现状：单均 8.6 元 / 时效 31 小时 / 缺货率 4.2%
   目标：单均 7.6 元 / 时效 22 小时 / 缺货率 2.5%
P5 数据：渠道占比（饼图：堂食 55 / 外卖 27 / 抖音团购 18）
...
```

让用户能直接说“第 5 页改成柱状图”“第 3 页删一条”“P4 目标改成 7.5 元”。

列完再报：页数、模板和告警（有 `SLOT_TRUNCATED` / `TABLE_TRUNCATED` 就说明会有省略号），
以及封面底行实际渲染成什么（听众 / 讲解人 / 时间三段，日期来自 `date` 或当天）。
开源本地版免费，不要提扣次；接入宿主平台时再加“确认后扣 N 次（当前未扣）”，不要写成“已消耗 1 次”。

然后**用提问收尾，不要用陈述句结束对话**。至少问清两件事：

1. 大纲要不要调整？要改的话是哪几页、怎么改（页号 + 改法）。
2. 如果不改，是否现在生成 PPT。

宿主有提问/选项工具（如 `AskUserQuestion`）就用工具给选项：

- 调整大纲（告诉我页码和改法）
- 确认，生成
- 取消

没有这类工具就写成一个简短问题：

> 你想先改哪几页，还是直接确认生成？（回复“确认，生成”即开始）

不要用“没问题请回复确认”这类结束语把决定权丢回去，也不要只报页数就停。

提问之后**本轮立即结束**：不要在同一轮里继续改 JSON、跑 `check` 或 `build`。
用户没回答就往下走，前面的“待确认”就是假动作。

用户要求改内容时，回到 Step 2，改完重新 `check`，重新列大纲再确认。
用户没说“确认 / 生成 / 扣吧”之前，不要进入 Step 5，也不要用 `--confirm` 试探。

### Step 5 — 生成

```bash
python scripts/build.py build <path-to-outline.json> -o <交付目录>/<deck-name>.pptx --confirm
```

- 缺 `--confirm` 时返回 `CONFIRM_REQUIRED`，不会写任何文件——这不是错误，是等用户确认。
- `ok: true` 且 `qa.errors` 为空 → 可交付，`deliverables` 列出 PPTX，
  `charge: {"credits": 1, "status": "due"}` 仅交宿主平台落账，开源本地使用可忽略；Agent 不要自行扣次数。
- 成功后**不要为了导图再跑一次 build**（会再产生一次 charge）；图片走 Step 6 的 `qa_com.py`。
- `code: "QA_FAILED"` → 文件已写出，但结构自检失败，**不要交付**；按 `qa.errors` 修正后重跑。
- `code: "INTERNAL"` → 引擎内部错误，停止重试，把 JSON 原样反馈给用户。

`qa.warnings` 里 `no title placeholder` 属于预期：引擎用空白版式 + 文本框绘制，
不是真实占位符，不影响打开和编辑。

### Step 6 — （可选）视觉验收与图片

仅在 Windows + 已安装 PowerPoint + pywin32 时执行：

```bash
python scripts/qa_com.py <path-to-output.pptx> --export-dir <交付目录>/<deck-name>-png
```

- 返回 `ok: true` 说明所有文本都在形状内、所有形状都在页面内。
- 有 `--export-dir` 时会导出 PNG；逐页检查错位、截断、图表标签遮挡。
  图片文件夹与 PPTX 一起交付。
- 没有 PowerPoint 就不要执行，也不要声称"已做视觉检查"，在交付说明里写清楚"未做渲染验收"。

### Step 7 — 交付

只交付两个东西：

- `<deck-name>.pptx`
- `<deck-name>-png/`（做了 Step 6 才有；没有就说明缺图片）

向用户返回：PPTX 绝对路径、页数与模板、一句话主线、未验证/占位的数据与未做的检查。
再补一句素材交代：用了哪几份资料、哪些 `must_include` 没有素材支撑、
是否走了无素材降级。不要提 `.draft/` 里的文件，不要贴大纲 JSON，除非用户明确要求查看大纲。

## 错误码速查

| code | 含义 | 处理 |
|---|---|---|
| `BAD_JSON` | 大纲 JSON 语法错误 | 修逗号/引号/括号 |
| `SCHEMA_INVALID` | 顶层结构或版本不对 | 对照 schema，`schema_version` 必须是 `1.0` |
| `UNKNOWN_TEMPLATE` | 模板 id 不存在 | 跑 `templates` 看可用值 |
| `UNSUPPORTED_PAGE_TYPE` | 模板不支持该页型 | 换页型或换模板 |
| `MISSING_FIELD` | 缺必填字段 | 按 `slide`/`slot` 定位补齐 |
| `BAD_POINTS_COUNT` | 要点数量越界 | content/summary 为 2–5，compare 每侧 1–4 |
| `FIELD_TOO_LONG` | 超字数 | 标题 ≤ 24，要点 ≤ 28，来源 ≤ 60 |
| `BAD_CHART` / `BAD_TABLE` | 图表/表格结构不对 | 对照 schema 的 data 页 |
| `IMAGE_NOT_FOUND` | 配图路径找不到 | 按相对大纲文件的路径核对文件名 |
| `BAD_IMAGE` | 图片格式或解码不支持 | 换 PNG/JPEG，确认能正常打开 |
| `IMAGE_UNSUPPORTED` | 该页型/模板没有图区 | 配图只放 content 页，或换模板 |
| `IMAGE_LOW_RES` | 图片分辨率偏低（warning） | 换宽度 ≥ 600px 的清晰图 |
| `MISSING_SOURCE` | data 页没写来源 | 补 `source` |
| `TAG_NOT_RENDERED` / `TIP_NOT_RENDERED` | 模板没有 tag/tip 槽位（warning） | 换模板，或删掉 tag/tip |
| `SLOT_OVERFLOW` / `TABLE_OVERFLOW` | 排版放不下 | 删字、减行、拆页 |
| `CONTENT_DROPPED` | 有要点被整条丢弃 | 减到 5 条以内或拆页 |
| `TITLE_TRUNCATED` | 标题会被截断 | 压到 24 字符内 |
| `BAD_LAYOUT` | `layout` 结构/坐标非法或槽位重叠 | 对照 schema 的 layout 字段，调整坐标或 hide 掉冲突槽位 |
| `UNKNOWN_SLOT` | `hide` / `slots` 引用了模板不存在的槽位名 | 看报错里列出的本页槽位，改名或删除 |
| `BAD_BG` / `BAD_COLOR` | 背景或颜色写法非法 | 颜色用 `#RRGGBB` 或主题色名；渐变写 `{colors:[2–4 个], angle}` |
| `BAD_ICON` | 图标名不在内置图标库里 | 从 schema 列出的 19 个图标名里选 |
| `BAD_ELEMENT` | 自由元素字段/尺寸/坐标非法 | 按报错改字段；元素必须落在 0–13.333 × 0–7.5in 内 |
| `ELEMENT_OVERFLOW` | 自由文本放不下 | 放大文本框、删字、降 `font_size` 或调大 `max_lines` |
| `CONFIRM_REQUIRED` | 用户尚未确认生成 | 报给用户，等明确同意后给 `build` 加 `--confirm`，不要反复重试 |
| `TEMPLATE_INVALID` | 模板文件损坏 | 不要自行改模板，反馈给维护者 |
| `INTERNAL` | 引擎异常 | 停止重试，原样反馈 |

## 资源

- `references/outline-schema.md` — 完整字段与约束
- `references/brief.md` — 素材清单与简报卡（Step 0.5）
- `references/teaching-deck.md` — 授课课件的六条教学要求（`purpose: teaching` 时必读）
- `references/writing-rules.md` — 标题、要点、数据、图表规则
- `references/template-catalog.md` — 三套内置模板与 Pro 模板包的适用场景
- `references/showcases/*.json` — 可直接跑的完整示例
- `scripts/build.py` — 唯一入口：`templates` / `check` / `build`
- `scripts/gather.py` — 素材目录扫描，输出文件清单 JSON（不解析正文）
- `scripts/validate_pptx.py` — 零依赖结构自检（build 自动调用）
- `scripts/qa_com.py` — 开发用 PowerPoint 几何验收（可选）