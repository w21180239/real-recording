# 命令参考

`realrec` 是一个没有依赖的 Python 程序（Python 3.10.12、3.11.4，或 3.12 及以上）。用 `uv tool install` 或 `pipx install` 安装，或者直接运行 skill 里的那份：

```bash
python plugins/real-recording/skills/real-recording/scripts/realrec.py flow.py --out out
```

| 命令 | 作用 |
| --- | --- |
| `realrec flow.py --out out` | 静态检查、试演、录制、检查：得到一段成品 |
| `realrec flow.py --out out --look` | 只显示 `perform` 看到的应用：`look.png` 和控件名称 |
| `realrec flow.py --out out --dry` | 只做静态检查和试演 |
| `realrec doctor [--prune]` | 检查 Docker、内存和核心数，并构建录制镜像。`--prune` 删除旧版本的镜像 |
| `realrec learn start`、`stop`、`show` 等 | 学习你的动作和打字习惯。启动之前一直关闭；全部命令见 [LEARNING.md](./LEARNING.md) |
| `realrec track out/clip.mp4` | 在每一帧里找光标，打印每次移动的时长、修正次数、弯曲程度、峰值速度和重复帧 |
| `realrec pair flow.py --before URL --after URL --out pair` | 每个版本录一次，不做检查，并把画面并排放。想要有检查的版本，请在 flow 里写 `BEFORE` 和 `AFTER` |
| `realrec pair --sheet a/take.json b/take.json --out sheet.png` | 把两次录制的标记时刻并排放 |
| `realrec measure [--texts sentences.json]` | 打印鼠标和打字规划在各档速度下的数据。不发送任何输入 |
| `realrec blind` | 让分类器分辨各档速度和你记录的真实移动，见 [MOTION.md](./MOTION.md) |
| `realrec --version` | 版本号 |

`track`、`pair` 和 `measure` 需要本机有 numpy 和 OpenCV：安装 `real-recording[tools]`，例如 `uv tool install "real-recording[tools] @ git+https://github.com/w21180239/real-recording"`。`track` 和 `pair` 还需要 ffmpeg，`measure --texts` 需要 Node.js。

## 选项

| 选项 | 默认值 | 作用 |
| --- | --- | --- |
| `--out` | 必填 | 存放结果的文件夹 |
| `--seed` | 7 | 同一个 seed，同样的动作和打字规划 |
| `--tries` | 5 | 最多录几次。机器太忙时，同一次录制会放慢重来；其他运气问题换下一个 seed，录对比时 seed 不变 |
| `--speed` | `realrec learn` 数据够了就是 `me`，否则是 `fast` | `me` 重放你自己记录的动作，或用你的 profile；`fast` 是预设。见 [MOTION.md](./MOTION.md) |
| `--pace` | 1 | 放慢 2、4 或 8 倍来演和抓屏，成片仍是正常速度。用于很重的页面和性能弱的机器。丢帧时会自动调高，见 [CONTAINER.md](./CONTAINER.md) |
| `--profile FILE` | 这台机器的 | 别处的 profile，或以前某段片段的 `verdict.json` |
| `--set NAME=VALUE` | 无 | 修改 flow 的 `VALUES` 中的一项。可重复 |
| `--url`、`--before`、`--after`、`--serve`、`--base`、`--network` | 取自 flow | 覆盖同名设置 |
| `--with PATH` | 无 | 在 `FILES` 之外，再把它复制到 `/work`。可重复 |
| `--size` | `1920x1080` | 屏幕和视频的尺寸 |
| `--fps` | 60 | 视频每秒帧数 |
| `--grab` | `--fps` 的两倍 | 每秒抓屏次数 |
| `--memory` | `2500m` | 容器的内存上限 |
| `--keep-raw` | 关 | 把每次录制和它的原始素材也保留在 `takes/` 里 |
| `--real-desktop` | 关 | 录制真实的 Windows 桌面，并**接管它的鼠标和键盘**，见 [WINDOWS-DESKTOP.md](./WINDOWS-DESKTOP.md) |

`--size` 和 `--fps` 可以改，但这里的一切都是在 1920x1080、60 fps 下调校和测量的。

## 输出文件

| 文件 | 内容 |
| --- | --- |
| `clip.mp4` | 成品：H.264，yuv420p，浏览器可直接播放。录对比时是 `before.mp4` 和 `after.mp4` |
| `sheet.png` | 关键帧拼图：第一张是全图，其余裁到有变化的区域。录对比时是 `pair.png` |
| `verdict.json` | 每次录制的每项检查、seed、标记时刻、速度、所用 profile 的数值（如果用了），以及一行 `origin`，写明这是脚本录制 |
| `take/clip/` | 规划好的动作（`actions.json`）、设置和标记（`take.json`）、光标图样（`cursors.npz`） |
| `clip.log`、`apps.log`、`build.log` | 完整日志；各程序打印的内容，失败时保留；最近一次镜像构建 |

## 退出码

| 退出码 | 含义 | 怎么办 |
| --- | --- | --- |
| 0 | `PASS` | 看一眼关键帧拼图 |
| 1 | flow 需要修改 | 信息里写了是哪一行或哪项检查 |
| 2 | 调用方式不对，或静态检查发现错误 | 按它说的改 |
| 3 | 没有一次录得够好 | 机器太忙：换一个 `--seed` 再跑一次 |
| 4 | Docker、镜像或应用没有启动 | 先 `realrec doctor`，再看 `clip.log` 和 `apps.log` |
| 5 | 在真实桌面上录完 | 那个模式没有检查：请自己看结果 |

## 环境变量

`REALREC_DOCKER` 指定 Docker 命令，例如 `wsl -d Ubuntu -u root -e docker`。没有设置时，先用 PATH 上的 `docker`，再用默认 WSL 发行版里的 Docker。

`REALREC_DATA` 指定 `realrec learn` 存放数据的文件夹。如果 clone 里有 `my-data` 文件夹就用它，git 会忽略它，见 [LEARNING.md](./LEARNING.md)。

## 只改一个值，再录同一段

```bash
realrec flow.py --out out2 --seed 7 --set NAME=value
```

seed 取自 `verdict.json`。如果那段片段用了 profile，再加上 `--profile out/verdict.json`：你的 profile 可能已经重新拟合过。
