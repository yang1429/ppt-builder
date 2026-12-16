---
name: pptqoder
description: Use when the user asks to create a PowerPoint presentation (PPT/PPTX) from a topic, brief, Word/Markdown material or dataset, or to restyle/rebuild an existing deck. Outline-first workflow, three built-in templates (Pro template packs can be injected by the host), deterministic local rendering with python-pptx, layout checking and structural QA. The engine needs no network or API key; the host agent still needs a model connection to write the outline. This is the open-source local edition: full features, free and unlimited locally; the paid edition adds no-install hosting, AI outlines, scanned-PDF OCR and extra templates.
version: 1.2.0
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
6. **配图只放 content 页。** 需要插图时写 `visual.kind: "image"`，配 `path`（相对大纲文件）与 `caption`（≤ 40 字）：
   引擎按比例缩放后放进右侧图区，要点自动收窄到左栏；每页最多 1 张，只支持 PNG/JPEG，建议宽度 ≥ 600px。
   Logo、动画、SmartArt、字体嵌入仍不支持，直接说明并给替代方案（文字版式或后期在 PowerPoint 中手动加）。
   需要演讲讲稿时，给每页写 `notes`（≤ 400 字），会渲染进 PPT 备注页，可直接照读。
   备注按 `references/writing-rules.md` 第七节写：只复述本页与材料已有的事实、例子照抄原例、
   图号与方位（左/右/上/下）必须对得上当页版式；引擎只校验长度和“配图在右却写左边的图”这类
   可检测的硬伤，语义错误要自己通读一遍再交付。
7. **大纲要过目，文件不交付。** JSON 写到交付目录下的 `.draft/`，不放进交付清单；
   但确认前必须把 `check` 返回的 `outline` 逐页列给用户（标题、要点、图表/表格数据），
   让用户能指出哪页改什么。不要贴原始 JSON。
8. **先确认后生成。** 未得到用户明确同意（例如“确认，生成”），不得给 `build` 加 `--confirm`。
   确认信息包含：逐页大纲、页数、模板和告警。开源本地版免费，不要主动提扣次。
   接入宿主平台时再说明“确认后扣 N 次（当前未扣）”，不得说“已消耗 / 已扣除”，也不要把 `cost_if_confirmed` 写成已发生的事实。
   确认环节必须以提问收尾：问用户“先改哪几页”还是“确认生成”，不要用陈述句结束对话。
9. **封面元信息分三个字段写，不要合并。** 受众写 `audience`，讲解人写 `presenter`，
   日期写 `date`（可省略，引擎自动取当天）。封面底行由引擎按固定顺序拼成：
   `听众：信息22 · 讲解人：张三 · 时间：2026年12月16日`。
   不要把“讲解人 xxx”“时间：…”拼进 `audience`，否则会出现重复前缀；
   用户口头说“讲解人是 xxx”时，落到 `presenter` 字段，而不是 `audience`。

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

### Step 1 — 选模板与页数

先跑 `python scripts/build.py templates` 拿到当前可用模板列表，再读 `references/template-catalog.md` 选模板：

- 开源版内置 3 套（quarterly-review / project-proposal / course-defense）；宿主若注入了 Pro 模板包
  （`PQ_TEMPLATE_DIRS`），列表里会多出 minimal-mono / mist-pastel / ink-wash，**按返回的实际列表选**，
  不要写列表里没有的 `template_id`。
- 默认 10–14 页；用户给了页数就按用户的。
- 模板不支持的页型不要写，引擎会拒绝。
- 只有用户提供了数据才用 data 页。

### Step 2 — 写大纲

读 `references/outline-schema.md`（字段约束）与 `references/writing-rules.md`（文案规则），
写到 `<交付目录>/.draft/<deck-name>.json`（UTF-8，无 BOM）。参考 `references/showcases/` 下的三份完整示例。

这个 JSON 是中间文件：不要贴原文、不要列入交付物。但确认时要根据它把每页讲给用户听（见 Step 4）。

最少需要：`schema_version`、`title`、`template_id`、`slides`。
每页至少：`type`、`headline`。data 页必须带 `visual` 和 `source`。
content 页需要配图时加 `visual: {"kind": "image", "path": "images/xxx.png", "caption": "图 1.1 …"}`，
图片按相对大纲文件的路径解析，写大纲前先把图片放到该目录。

写完后先自查：标题是否都是结论句、要点是否 ≤ 5 条、数字是否有出处。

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
- `outline`：逐页可读大纲，含 `n` / `type` / `headline` / `points` / `compare` / `visual` / `source`

### Step 4 — 过目大纲并确认（必须停下来）

先把 `outline` 按页列出，每页给出：标题、全部要点（compare 页给左右两组）、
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
不要提 `.draft/` 里的文件，不要贴大纲 JSON，除非用户明确要求查看大纲。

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
| `SLOT_OVERFLOW` / `TABLE_OVERFLOW` | 排版放不下 | 删字、减行、拆页 |
| `CONTENT_DROPPED` | 有要点被整条丢弃 | 减到 5 条以内或拆页 |
| `TITLE_TRUNCATED` | 标题会被截断 | 压到 24 字符内 |
| `CONFIRM_REQUIRED` | 用户尚未确认生成 | 报给用户，等明确同意后给 `build` 加 `--confirm`，不要反复重试 |
| `TEMPLATE_INVALID` | 模板文件损坏 | 不要自行改模板，反馈给维护者 |
| `INTERNAL` | 引擎异常 | 停止重试，原样反馈 |

## 资源

- `references/outline-schema.md` — 完整字段与约束
- `references/writing-rules.md` — 标题、要点、数据、图表规则
- `references/template-catalog.md` — 三套内置模板与 Pro 模板包的适用场景
- `references/showcases/*.json` — 可直接跑的完整示例
- `scripts/build.py` — 唯一入口：`templates` / `check` / `build`
- `scripts/validate_pptx.py` — 零依赖结构自检（build 自动调用）
- `scripts/qa_com.py` — 开发用 PowerPoint 几何验收（可选）