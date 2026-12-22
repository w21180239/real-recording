<div align="center">

<img src="./repo-assets/logo.svg" width="96" alt="RealRecording logo">

# RealRecording

**用脚本录屏：真实的光标，真实的应用。你的鼠标还是你的。**

[快速开始](#快速开始) · [工作原理](#工作原理) · [检查什么](#检查什么) · [限制](#限制) · [文档](./docs/zh-cn/README.md) · [English](./README.md) | 简体中文

[![License](https://img.shields.io/badge/license-MIT%20OR%20Apache--2.0-blue.svg?style=flat)](#许可证)
[![CI](https://img.shields.io/github/actions/workflow/status/w21180239/real-recording/ci.yml?branch=main&style=flat&label=CI)](https://github.com/w21180239/real-recording/actions/workflows/ci.yml)
[![Stars](https://img.shields.io/github/stars/w21180239/real-recording.svg?style=flat)](https://github.com/w21180239/real-recording/stargazers)

</div>

你用一个简短的 Python 文件描述要录的内容：点这里，输入那个，等结果出来。一条命令就会在容器里用系统级的鼠标和键盘输入把它演一遍，以 1080p60 录下来，逐帧检查，录坏了就重录。你得到一个 MP4，录制期间照常干自己的活。

<p align="center">
  <img src="./repo-assets/demo.webp" width="900" alt="浏览器窗口：光标移到输入框，输入一件要修的东西，中间打错一处并改正，选好时间，预约出现在当天的列表里">
</p>

<p align="center"><sub>由工具自己录制，来自<a href="./examples/repair-desk/flow.py">这个 flow 文件</a>和<a href="./examples/repair-desk/index.html">这个示例页面</a>。这是一段脚本录制的录屏。</sub></p>

它既是命令行工具 `realrec`，也是一个 skill，所以 coding agent 可以替你写 flow 并录好片段。如果你打开相应功能，它还能[学习你的动作和打字习惯](#它能学习你的动作和打字习惯)，录出来的片段会越来越接近你自己的节奏。

**适合**：演示片段、bug 复现、修复前后对比，以及界面改动后还要再录一遍的录屏。

**不适合**：录你自己的操作，加缩放、字幕或配音，录 macOS 应用。这些请用别的工具。

## 为什么需要它

浏览器自动化录出来的视频，通常没有光标，或者光标是事后画到页面上的；文字整块出现，节奏也一模一样。手工录制看着自然，但每次改动后都得重录，录的时候还占着你的屏幕。

RealRecording 移动的是真实的系统光标，所以悬停效果、文本光标和原生菜单都和桌面上一样。光标会加速，会稍微偏一点再修正。打字有节奏，需要的话还会打错一处再改过来。它用的屏幕是容器里的虚拟屏幕。

## 快速开始

你需要一个正在运行的 [Docker](https://docs.docker.com/get-started/get-docker/)（2.5 GB 空闲内存、4 个核心），以及 Git 和 Python 3.12 或更高版本（3.10.12 和 3.11.4 也可以）。除此之外，你的机器上不用装别的。

在 Windows 上，Docker Desktop 和 WSL 里的 Docker 都可以，`realrec` 会自己找到。PowerShell、macOS 和 Linux 的 shell 用同样的命令：

```bash
git clone https://github.com/w21180239/real-recording.git
cd real-recording
python plugins/real-recording/skills/real-recording/scripts/realrec.py doctor
python plugins/real-recording/skills/real-recording/scripts/realrec.py examples/repair-desk/flow.py --out out
```

如果找不到 `python`，就用 `python3`。`doctor` 第一次会构建录制镜像，最多需要 10 分钟，之后只做检查。第二条命令会打印类似下面的内容，片段在 `out/clip.mp4`：

```text
DRY RUN ok in 7 s
TAKE seed 7: 14.03 s, all 13 checks ok
CLIP out/clip.mp4 14.03 s, 1920x1080, 60 fps, H.264, 0 repeated frames, result on screen for the last 2.7 s
LOOK ONCE AT out/sheet.png (first picture whole, the others cut to where things change)
PASS in 43 s
```

### 安装命令

用 [uv](https://docs.astral.sh/uv/) 或 [pipx](https://pipx.pypa.io/) 安装后，在任何目录都能运行 `realrec flow.py --out out`：

```bash
uv tool install git+https://github.com/w21180239/real-recording
# or
pipx install git+https://github.com/w21180239/real-recording
# 或者用 Node.js 安装（仍需要 Python 3.10+）
npm install -g real-recording
```

装好后如果 shell 找不到 `realrec`，运行 `uv tool update-shell` 或 `pipx ensurepath`，再开一个新的 shell。从 clone 安装时，用它的路径代替地址：`uv tool install ./real-recording`。

### 安装 skill

```text
# Claude Code
/plugin marketplace add w21180239/real-recording
/plugin install real-recording@real-recording
```

```bash
# the same from a shell; a local clone works too: marketplace add ./real-recording
claude plugin marketplace add w21180239/real-recording
claude plugin install real-recording@real-recording

# Codex, Cursor, Gemini CLI, OpenCode and other agents that read skills
npx skills add w21180239/real-recording
```

然后直接提需求："录一段在这个应用里新增客户的短演示"，或者"给这个 bug 修复做一段前后对比视频"。skill 用的是它自带的代码，不装命令也能用。

## flow 文件

把下面的内容存为 `flow.py`，放在你的页面旁边：

```python
URL = "index.html"          # a file, or http://...

def perform(ui):
    page = ui.page                                  # Playwright, only to find and to check
    ui.read()                                       # hold still for about a second
    ui.click(page.get_by_label("City"))
    ui.type("Wellington", fixes=(0, 1))             # at most one typo, corrected on screen
    ui.click(page.get_by_role("button", name="Search"))
    ui.wait_until(lambda: page.locator(".result").count())
    ui.mark("result")                               # this moment goes on the contact sheet
    ui.read(1.4, 1.9)                               # the result stays on screen
```

| 要录什么 | 怎么写 |
| --- | --- |
| 需要服务器的应用 | `SERVE = "npm start"`、`FILES = ["app"]`、`URL = "http://localhost:3000"` |
| 有自己镜像的应用 | 再加上 `BASE = "my-app"`（Debian 12 或更高） |
| bug 和修复后的并排对比 | `BEFORE = "old/index.html"`、`AFTER = "new/index.html"` |
| Linux 桌面程序 | `LAUNCH = ["mousepad"]`、`PACKAGES = ["mousepad"]`，用 `ui.widget("Save")` 找控件 |
| 64 位 Windows 程序 | 写法相同，通过 Wine 启动：[容器与 Wine](./docs/zh-cn/CONTAINER.md) |

`realrec flow.py --out out --look` 会显示 flow 看到的应用画面和控件名称。全部设置和调用见 [flow 文件参考](./docs/zh-cn/FLOW.md)。

## 工作原理

```mermaid
flowchart LR
    F[flow.py] --> L[静态检查]
    subgraph C[容器，自带虚拟屏幕]
        D[试演<br/>约 12 倍速，不录制] --> T[正式录制<br/>系统光标和按键，<br/>每秒抓 120 帧]
        T --> Q[裁成 60 fps<br/>并逐帧检查]
        Q -- "运气不好：重录，机器忙就放慢" --> T
    end
    L --> D
    Q -- 通过 --> O[clip.mp4、sheet.png、<br/>verdict.json]
    L -- flow 有错 --> X[FAIL：原因和下一步]
    D -- flow 有错 --> X
    Q -- flow 有错 --> X
```

试演能在几秒内发现写错的选择器或不成立的断言，这时还什么都没录。如果因为机器忙而掉了帧，就放慢时钟重录，成片仍是正常速度。如果是 flow 写错了，会立刻停下并指出是哪一行。

同一个 seed 得到同样的鼠标路径规划和打字规划。路径和节奏是怎么来的，见[动作模型](./docs/zh-cn/MOTION.md)。

## 它能学习你的动作和打字习惯

在你启动之前，这个功能一直是关闭的；这个版本的记录器只能在 Windows 上运行。

```bash
realrec learn start      # says what is stored and where, then asks
realrec learn show       # how close it is to you by now
realrec learn forget     # ends it and deletes everything
```

运行期间，它记录你的鼠标移动，并统计你按键的方式，记录到 200 次点击之后，这台机器上录的片段会重放你自己的真实动作，不再用计算出来的曲线，打字也按你的节奏来。盲测里，分类器几乎每次都能把预设和真人的移动分开（0.998，瞎猜是 0.5）；换成这个人自己的动作后降到 0.61 到 0.67。用 `realrec blind` 可以拿你自己的数据测。`--speed fast` 仍然使用原来的预设。

| | |
| --- | --- |
| 只存在你的机器上 | 鼠标位置、点击和滚轮以及它们的时间。键盘只有按类别（字母、数字、空格等）统计的间隔和按住时长，每次至少 500 个键 |
| 绝不保存 | 按了哪个键、任何文字、按键顺序。学习部分的代码不能联网 |
| 不计入 | 游戏、快捷键，以及程序发出的输入 |

杀毒软件可能会对监听输入的程序报警。如果有人知道你屏幕上当时是什么，鼠标日志可能让对方看出你点了什么。重放你动作的片段，会让看到它的人看到这几笔动作；它也仍然是脚本录制。在 clone 里，你可以把全部数据放进 `my-data` 文件夹，git 会忽略它。细节、文件格式和全部删除的方法见[学习](./docs/zh-cn/LEARNING.md)。

## 检查什么

13 项检查全部成立，片段才会得到 `PASS`。主要的几项：

| 检查 | 限值 |
| --- | --- |
| 光标快速移动中的重复帧 | 0 |
| 画面有变化时，抓帧的最长间隔 | 60 ms |
| 输入比计划晚 | 最多 40 ms |
| 光标移动的帧里能找到光标 | 80% 或以上 |
| 黑帧或空帧 | 0 |
| 除了静止的光标什么都没变的时段 | 最长 6 s |
| 最后一次变化留在画面上 | 0.8 s 或以上 |
| 其他窗口 | 没有，除非 flow 里写明 |

你自己写的 `assert` 和 `ui.wait_until` 也算数。完整列表和理由见[检查项](./docs/zh-cn/CHECKS.md)。程序还会生成一张关键帧拼图（contact sheet），请看一眼：检查项判断不了片段有没有把事情讲清楚。

## 实测

在一台笔记本上（AMD Ryzen 7 4800H，16 GB 内存，Windows 11，Docker 在 WSL 2 里）：

- 上面的示例用 seed 7 到 11 各录一次：五次都是第一遍就通过。12 到 15 s 的片段，从敲下命令到拿到文件用了 30 到 41 s。
- 录制镜像：没有缓存时构建用了 9 分 22 秒，占磁盘 2.6 GB。
- 其中一次录制期间，有个监视程序每 20 ms 采样一次 Windows 桌面。光标、前台窗口和键盘焦点都没有变化，也没有出现新窗口。
- 学习功能，用三个虚构用户测试：预设与他们的数值相差 16% 到 47%。见过 500 次点击和 10000 个键之后，规划相差 4% 到 7%；数据再多十倍，相差 3% 到 4%。

更多数据，包括由 agent 写 flow 的测试，见[基准测试](./docs/zh-cn/BENCHMARKS.md)。

## 限制

- 页面绘制不用 GPU。WebGL、视频和重动画达不到 60 fps。
- Wine 下只试过 PuTTY（64 位）。
- 我们没有在 macOS 上试过。在 Apple 芯片上，镜像按 ARM 构建，普通的 Windows 程序在那里无法通过 Wine 运行。
- 没有声音、缩放、字幕和剪辑。需要的话，拿 MP4 去视频编辑器里做。
- 光标和打字模仿的是人的节奏，但片段仍然是脚本录制的：`verdict.json` 里写明了这一点，有人问起怎么录的，你也应该这么说。
- 学习习惯需要在 Windows 上运行记录器。profile 可以在任何系统上生成和使用。目前只用虚构用户测试过，还没有用真人测试。
- [真实 Windows 桌面模式](./docs/zh-cn/WINDOWS-DESKTOP.md)会接管这台电脑的鼠标和键盘，录出来的内容也不做检查。只有加上 `--real-desktop` 才会启用。

## 与其他工具对比

2026 年 12 月 17 日按各项目自己的页面核对。

| | RealRecording | 带编辑器的录屏软件：[Screen Studio](https://screen.studio)、[OpenScreen](https://github.com/getopenscreen/openscreen)、[Cap](https://github.com/CapSoftware/Cap) | 给网页做演示的 agent 工具：[CueTake](https://github.com/levyxdev/cuetake)、[playwright-demo-video](https://github.com/dxdleady/playwright-demo-video) | Tech Leads Club 的 [demo skill](https://github.com/tech-leads-club/agent-skills/tree/main/packages/skills-catalog/skills/(web-automation)/demo) |
| --- | --- | --- | --- | --- |
| 谁来操作应用 | 脚本 | 你 | 脚本 | 脚本 |
| 光标 | 系统自己的 | 你的；Screen Studio 和 OpenScreen 事后可改样式 | 工具画的 | 系统自己的 |
| 能录什么 | 网页、Linux 程序、部分 Windows 程序 | 你屏幕上的任何东西 | 网页 | 网页 |
| 缩放、背景 | 无 | 有 | 两者都有缩放，CueTake 有背景 | 无 |
| 输出 | 1080p60 | 由编辑器决定 | 最高 4K60（CueTake） | 1440x900，30 fps |
| 录坏了怎么办 | 逐帧检查后重录 | 你看到后重录 | 各不相同；CueTake 会校验结果 | 脚本出错则整次失败 |

想自己出镜讲解并精修，选录屏软件。想在网页应用上加运镜，选 CueTake 或 playwright-demo-video。录终端用 [VHS](https://github.com/charmbracelet/vhs)。如果片段要像对真实应用的朴素录屏，又得在无人值守时录好，就用 RealRecording。

## 文档

| 主题 | 位置 |
| --- | --- |
| flow 文件：设置、调用、文字、节奏 | [FLOW.md](./docs/zh-cn/FLOW.md) |
| 命令、选项、输出文件、退出码 | [CLI.md](./docs/zh-cn/CLI.md) |
| 鼠标和打字模型 | [MOTION.md](./docs/zh-cn/MOTION.md) |
| `realrec learn` 记录什么、怎么学习、怎么删除 | [LEARNING.md](./docs/zh-cn/LEARNING.md) |
| 全部检查项，附限值和理由 | [CHECKS.md](./docs/zh-cn/CHECKS.md) |
| 容器、网络、你自己的镜像、Wine | [CONTAINER.md](./docs/zh-cn/CONTAINER.md) |
| 录制真实的 Windows 桌面 | [WINDOWS-DESKTOP.md](./docs/zh-cn/WINDOWS-DESKTOP.md) |
| `FAIL` 信息是什么意思 | [TROUBLESHOOTING.md](./docs/zh-cn/TROUBLESHOOTING.md) |
| 基准测试 | [BENCHMARKS.md](./docs/zh-cn/BENCHMARKS.md) |
| 会安装的第三方软件 | [THIRD-PARTY.md](./docs/zh-cn/THIRD-PARTY.md) |
| 更新日志 | [CHANGELOG.md](./docs/zh-cn/CHANGELOG.md) |

## 参与贡献

欢迎提 issue 和 pull request，见 [CONTRIBUTING.md](./CONTRIBUTING.md)。最有用的反馈是：一个本该通过却失败的 flow，或者一段通过了检查但看着不对的片段。

## 许可证

可在 [Apache License 2.0](./LICENSE-APACHE) 或 [MIT](./LICENSE-MIT) 中任选其一使用。

## 致谢

打字规划来自 [human-typing](https://github.com/w21180239/human-typing)，随仓库附带 0.2.0 版。录制部分建立在 [Xvfb](https://www.x.org/)、[FFmpeg](https://ffmpeg.org/)、[Chromium](https://www.chromium.org/)、[Playwright](https://playwright.dev/) 和 [Openbox](http://openbox.org/) 之上。
