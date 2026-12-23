# 更新日志

## 未发布

- `--real-desktop`：可以用 `REALREC_SCREEN_COMMAND` 在录制前打开虚拟屏，录完关掉。
- `--real-desktop`：合上盖子、你自己的窗口也在虚拟屏上时能正常录制；也能打开本地 `file:` 网页。

## 0.1.1

- 可以用 `npm install -g real-recording` 安装 `realrec` 命令，仍需要 Python 3.10 或更高版本。

## 0.1.0

首个公开版本。

- `realrec flow.py --out out`：静态检查、快速试演、最多录 5 次、13 项检查，得到 1080p60 的 H.264 片段、关键帧拼图和 `verdict.json`。
- 可录网页、带服务器的应用、有自己镜像的应用、Linux 桌面程序，以及 Wine 下的 64 位 Windows 程序（用 PuTTY 试过）。
- 用同一个 flow 录修复前后对比，并生成并排图。
- 鼠标动作和打字都有规划，同一个 seed 可以重现。
- 机器跟不上时放慢时钟，所以电脑忙、性能弱或 WebGL 页面也能得到 60 fps（`--pace`）。
- `realrec doctor`、`track`、`pair`、`measure` 和 `blind`。
- `realrec learn`，默认关闭：在 Windows 上记录你的动作和打字方式，不含任何按键内容，之后片段会重放你自己的鼠标动作，并按你的节奏打字（`--speed me`）。所有数据只留在你的机器上。
- agent skill 和 Claude Code 插件，使用同一份代码。
- 可选录制真实的 Windows 桌面，会接管鼠标和键盘。
