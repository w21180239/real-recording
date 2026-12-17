# 更新日志

## 0.1.0

首个公开版本。

- `realrec flow.py --out out`：静态检查、快速试演、最多录 5 次、13 项检查，得到 1080p60 的 H.264 片段、关键帧拼图和 `verdict.json`。
- 可录网页、带服务器的应用、有自己镜像的应用、Linux 桌面程序，以及 Wine 下的 64 位 Windows 程序（用 PuTTY 试过）。
- 用同一个 flow 录修复前后对比，并生成并排图。
- 鼠标动作和打字都有规划，同一个 seed 可以重现，有两档速度。
- `realrec doctor`、`track`、`pair` 和 `measure`。
- `realrec learn`，默认关闭：在 Windows 上记录你的动作和打字方式，不含任何按键内容，并拟合出个人 profile 供片段使用（`--speed me`、`--profile`）。
- agent skill 和 Claude Code 插件，使用同一份代码。
- 可选录制真实的 Windows 桌面，会接管鼠标和键盘。
