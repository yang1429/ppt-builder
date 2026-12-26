# 模板目录

所有模板共用同一套排版引擎和度量规则，只改 `theme.json` 与各页 `*.json`。
新增模板只需复制一个目录并改 JSON，不需要改 Python。

## 模板版本

| 版本 | 模板 | 位置 |
|---|---|---|
| 开源版内置 | quarterly-review / project-proposal / course-defense | `templates/` |
| Pro 模板包 | minimal-mono / mist-pastel / ink-wash | 宿主注入的 `PQ_TEMPLATE_DIRS` 目录（服务端 `host/templates/`） |

- 选模板前先跑 `python scripts/build.py templates`，按返回的实际列表选；
- 没注入 Pro 包时用 Pro 模板会返回 `UNKNOWN_TEMPLATE`；
- Pro 模板包会持续新增，`templates` 返回什么就用什么，不要凭记忆写 id。

## quarterly-review — 季度经营复盘（内置）

- **适用**：季度/年度复盘、经营分析、数据汇报。
- **风格**：白底、左对齐、数据前置；主色 `#185FA5`，强调色 `#BA7517`。
- **页型**：cover / content / data / compare / summary。
- **特点**：顶部主色细条 + 标题左侧竖条；data 页图表区域 12.13 × 4.6 in；compare 页双栏浅底面板。
- **不适配**：需要大量图片、或需要深色章节页的场景。

## project-proposal — 立项 / 方案建议书（内置）

- **适用**：项目立项、改造方案、投标/评审汇报。
- **风格**：深色封面 + 深色章节页，正文黑白灰；主色 `#2F3437`，强调色 `#D97706`。
- **页型**：cover / section / content / compare / summary。
- **特点**：封面左侧 4.7 in 深色块；section 页整页深底 + 72pt 橙色序号；正文标题 28pt。
- **不适配**：纯数据看板式汇报；深色页打印成本高。

## course-defense — 课程 / 答辩（内置）

- **适用**：课程报告、毕业答辩、课题汇报、单次授课。
- **风格**：浅灰底 `#F7F8FA` + 深蓝标题栏 `#1F3A5F`，白字标题；强调色 `#3C7DBF`；页边距 0.35 in（标题栏通栏占位）。
- **页型**：cover / section / content / compare / data / summary。
- **特点**：封面 40pt 标题 + 左侧竖脊；标题栏 27pt 白字、正文要点 20pt；表格深蓝表头 + 隔行浅底 + 柔和边框；配图自动套白色卡片；支持 `**关键词**` 强调与底部提示框 `tip`（标题栏 `tag` 标签已停用）。
- **section**：深蓝底过渡页，`kicker`（如 `1.1`）46pt + 标题 34pt，适合 90 分钟长课分节。
- **compare**：左右各一张白色卡片 + 强调色标签，适合对照讲解。
- **不适配**：信息密度极高的经营分析（单页容量仍低于 quarterly-review）。

## minimal-mono — 极简·灰度（Pro 模板包）

- **适用**：作品集、设计说明、咨询式汇报、需要克制观感的场合。
- **风格**：黑白灰、大留白、细线框；主色 `#1A1A1A`，强调色 `#8C8C8C`；页边距 0.7 in。
- **页型**：cover / section / content / compare / data / summary。
- **特点**：整页细线框；封面左侧浅灰面板 + 右侧灰块；section 页超大浅灰序号；正文左竖条 + 单栏要点；compare 双栏浅灰面板；全面板与图表均为灰度，适合黑白打印。
- **不适配**：需要彩色强调、图片主导、品牌色严格的场景。

## mist-pastel — 雾彩·淡雅（Pro 模板包）

- **适用**：品牌提案、策划案、生活方式/文化活动汇报、通识课程。
- **风格**：暖白底 + 莫兰迪色块；主色 `#3E454C`，强调色雾蓝 `#7F9FB2` 与珊瑚粉 `#D89C8C`；页边距 0.7 in。
- **页型**：cover / section / content / compare / data / summary。
- **特点**：封面双色块错落 + 腮红色面板；正文整块浅底面板、要点垂直居中；compare 双栏面板各配一条彩色顶线；图表用雾蓝—珊瑚—鼠尾草的低饱和序列。
- **不适配**：需要强对比、深色背景、严肃商务的场景。

## ink-wash — 水墨·留白（Pro 模板包）

- **适用**：文化主题、国学/通识课程、品牌故事、文旅推介。
- **风格**：宣纸白底 `#F6F2EA` + 墨色宋体标题 + 朱红印章 `#A63B32`；页边距 0.7 in。
- **页型**：cover / section / content / compare / data / summary。
- **特点**：标题用宋体营造书卷气；右上角朱红方印为固定识别符；section 页超大浅墨序号（壹/贰）；数据页图表落在浅米色纸面上；整体靠留白而非装饰。
- **不适配**：高信息密度、需要彩色数据强调（只有朱红一个彩色）的场景。

## 选型建议

| 场景 | 模板 | 版本 |
|---|---|---|
| 给老板看季度数字 | quarterly-review | 内置 |
| 说服评审通过一个项目 | project-proposal | 内置 |
| 20 分钟答辩，讲清一个课题 | course-defense | 内置 |
| 作品集 / 设计说明 / 克制风格汇报 | minimal-mono | Pro |
| 品牌提案 / 生活方式 / 策划案 | mist-pastel | Pro |
| 文化主题 / 国学课程 / 文旅推介 | ink-wash | Pro |

模板不支持的页型会被引擎直接拒绝（`UNSUPPORTED_PAGE_TYPE`），不要硬写。
需要新风格时复制现有目录，改 `meta.json` 的 `id`/`page_types` 和配色，
然后跑 `python scripts/build.py templates` 确认被识别。
