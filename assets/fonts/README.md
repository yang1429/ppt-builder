# 字体说明

## 默认策略：不打包字体

引擎按以下顺序找度量字体：

1. `assets/fonts/` 下的 Source Han Sans / Noto Sans SC（若手动放入）；
2. 系统字体：Windows `msyh.ttc`、macOS `PingFang.ttc`、Linux `NotoSansCJK`；
3. 都找不到时使用启发式字宽（CJK 1em、拉丁 0.55em），并给出 warning。

**度量字体 ≠ PPTX 里声明的字体。** 模板 `theme.json` 声明的是
`Microsoft YaHei`，这样在 Windows/Office 上打开最稳定。python-pptx 不能嵌入字体，
所以：

- 在 Windows 上生成、Windows 上打开：度量与显示同源，最准。
- 在 Linux 服务器生成、Windows 上打开：用 Noto 度量、用雅黑显示，字宽有 1–3% 漂移，
  `SAFE_RATIO = 0.97` 就是为此预留的余量。
- 用户主力环境是 LibreOffice/Linux 时，建议把模板 `theme.json` 的
  `fonts.title/body` 改成 `Source Han Sans SC` 或 `Noto Sans CJK SC`。

## 为什么不在仓库里放字体

- 一套 CJK 字体 15–30MB，会拖慢 skill 安装和每次加载；
- 字体许可需要逐份核对（思源黑体为 OFL，可再分发）；
- 没有字体也能跑，只是宽度退化为启发式，排版仍然可用。

## 需要在 Linux 上精确度量时

```bash
# Debian/Ubuntu
sudo apt install fonts-noto-cjk
```

或手动放字体到本目录：

```
assets/fonts/SourceHanSansSC-Regular.otf
assets/fonts/SourceHanSansSC-Bold.otf
```

也支持 `NotoSansSC-Regular.otf` / `NotoSansSC-Bold.otf`。
放入后运行：

```bash
python -c "from engine.measure import font_summary; print(font_summary())"
```

`origin` 显示 `bundled` 即生效。无需改代码。

## 粗体

优先使用独立粗体字重（`msyhbd.ttc`、`SourceHanSansSC-Bold`）。
找不到粗体时，按 1.06 的合成系数估算宽度，并给出 warning；
实际渲染仍由 PowerPoint 做伪粗体，宽度可能略宽，`SAFE_RATIO` 会吸收大部分差异。