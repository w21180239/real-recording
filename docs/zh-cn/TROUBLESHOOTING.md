# 故障排查

`realrec` 以 `PASS` 结束，或者以 `FAIL <原因>` 加下一步结束。如果什么都跑不起来，先运行 `realrec doctor`。本页列出这些信息和背后的原因。

## 什么都跑不起来

| 信息 | 原因和解决办法 |
| --- | --- |
| `no running Docker found` | 启动 Docker Desktop 或 Docker 服务。如果 Docker 在非默认的 WSL 发行版里，设置 `REALREC_DOCKER="wsl -d NAME -u root -e docker"`。在 Linux 上，把自己加入 `docker` 组 |
| `the image did not build` | 上面几行是构建的结尾，其余在 `out/build.log`。通常是没有网络，`BASE` 不是 Debian 12 或更高，或者 `PACKAGES` 里有写错的名字 |
| `Python ... is too old` | 使用 Python 3.10.12、3.11.4，或 3.12 及以上。`uv` 会自带一个 |
| `the container stopped early` | 看 `clip.log`。多半是内存：关掉其他容器，或调大 `--memory` |
| `MISSING ... MB free for containers` | 一次录制需要 2.5 GB。停掉其他容器，或给 Docker Desktop 或 WSL 更多内存 |

## flow 需要修改

| 信息 | 原因和解决办法 |
| --- | --- |
| `... does not exist beside flow.py` | 路径先在 flow 文件旁边找，再在当前文件夹找 |
| `nothing answers http://localhost... inside the container` | `localhost` 是容器自己。把 HTML 文件写成 `URL`，用 `SERVE` 启动应用，或用 `NETWORK = "host"` |
| `line N: .click() acts on the page without the pointer` | 用 `ui.click(locator)` 和 `ui.type(text)` |
| `perform() checks nothing` | 对结果加一个 `ui.wait_until(lambda: ...)` 或 `assert` |
| `perform() must end with ui.read(1.4, 1.9)` | 最后一行必须是 `ui.read`，长度不限，让结果停留在画面上 |
| `dry run: line N: ...` 并带有 timeout | locator 什么也没找到。`ON SCREEN` 那行列出了屏幕上有什么；`--look` 还会给一张图 |
| `dry run: line N: does not hold: assert ...` | 应用的状态和你预期的不同。记住试演很快：断言之前先用 `ui.wait_until` 等 |
| `no widget(...); on screen: ...` | 从那份列表里取名称和角色 |
| `this program shows no accessibility tree` | 用 `(x, y, w, h)` 的框代替 `ui.widget` |
| `another window came up` | 出现了对话框或弹窗。在 `prepare` 里关掉它；如果它属于故事，就把标题写进 `WINDOWS` |
| `nothing but the pointer changes for N s` | 观众得干等。缩短 `read`，或删掉这一步 |
| `nothing but the pointer changes` | flow 点了，但没有任何可见的变化 |
| `the last change is on screen too briefly` | 结尾用更长的 `ui.read`，或先等迟来的动画结束 |
| `the clip is N s long, not 5-60 s` | 删步骤，或把故事拆开 |
| `marks ... differ from the dry run's` | flow 走了另一条路。是不是容器之外残留了状态？在 `reset()` 里还原 |

## 没有一次录得够好

| 信息 | 原因和解决办法 |
| --- | --- |
| `N repeated frames in fast strokes` | 机器太忙，或者页面在光标每次移动时都整页重绘。关掉其他工作，换一个 `--seed` 再跑 |
| `the capture stood still for N ms` | 同上。常见原因是视频通话、编译和其他容器 |
| `input came N ms late` | 同上 |
| `the pointer is visible in N% of the frames` | 页面隐藏了光标（`cursor: none`），或者自己画了一个 |
| `N black or empty frames` | 有东西盖住了屏幕，或者页面闪黑 |

## 应用没有启动

| 信息 | 原因和解决办法 |
| --- | --- |
| `no answer from http://... after 120 s` | 服务器没起来。`apps.log` 里有它打印的内容。它监听的端口必须和 `URL` 里的一致 |
| `no window after 60 s` | 程序一启动就结束了。看 `apps.log`，常常是缺包 |

## 学习功能

| 信息或现象 | 原因和解决办法 |
| --- | --- |
| `The recorder runs only on Windows in this version` | 在其他系统上，可以使用在 Windows 上生成的 profile：`--profile FILE` |
| `NOT STARTED` | 没有人同意。在终端里运行 `realrec learn start` 并输入 yes |
| 杀毒软件对 `pythonw.exe` 或 `learn.py` 报警，或把它停掉 | 记录器在后台监听输入，和键盘记录木马的做法一样。它保存什么、怎么核实，见 [LEARNING.md](./LEARNING.md)。确实想用再放行 |
| `status` 显示 `NOT RUNNING` | 它被外部停掉，或者出错了。数据文件夹里的 `error.txt` 写了出错位置；`realrec learn start` 可以重新启动 |
| 更新或移动文件夹之后不再运行 | 自动启动项指向旧的那份。用新的那份运行一次 `realrec learn start` |
| 明明在运行，却显示 `No profile yet` | 鼠标数据在累计移动 10 分钟后才算数，键盘要两块、每块 500 个键。只使用 150 px 以上、以点击结束的移动 |
| `--speed me` 报 `this machine has none` | 同上；也可能记录时用的是 Microsoft Store 里的 Python，它有自己单独的一份文件夹。两边请用同一个 Python |
| flow 没改，片段却变了 | profile 重新拟合过。`--speed fast` 使用预设，`--profile out/verdict.json` 使用以前某段片段的 profile，`realrec learn rollback` 回到上一份 |

如果这里没有你看到的信息，请开一个 [issue](https://github.com/PettingFishV/real-recording/issues)，附上 flow 和打印出来的全部内容。
