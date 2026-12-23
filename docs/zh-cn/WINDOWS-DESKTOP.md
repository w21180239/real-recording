# 录制真实的 Windows 桌面

> [!WARNING]
> 这个模式会接管电脑的鼠标和键盘。录制期间谁都不能用这台电脑。请先征得正在用电脑的人同意。

只有当程序在 Linux 和 Wine 下都跑不了，或者画面里必须出现 Windows 时才用它。它默认关闭，只有加上 `--real-desktop` 才会运行：

```bash
realrec flow.py --out takes/1 --real-desktop
```

它会等到 5 分钟没人碰鼠标键盘，并且没有别的 ffmpeg 在运行，然后在虚拟显示器上打开程序，演出 flow 并录制。只要有人动了鼠标或按了键，它会立刻停下（`ABORTED`）并放手。结束时，它会关闭自己启动的程序，并还原光标位置、键盘布局和原来在前台的窗口。

这个模式没有试演，没有检查，也不会重录。请用三个或更多 seed 各录一次，运行 `realrec track takes/*/*.mp4`，留下重复帧最少的一段，并亲自看一遍。

## 需要什么

- [Virtual Display Driver](https://github.com/VirtualDrivers/Virtual-Display-Driver)，已安装并加入桌面（显示设置：扩展）。下面的命令会打印它的信息，或告诉你要修什么。请在本仓库的 clone 里运行：

  ```powershell
  pwsh -NoProfile -File plugins/real-recording/skills/real-recording/scripts/windows/find-vdd.ps1
  ```

- 可选：环境变量 `REALREC_SCREEN_COMMAND`。录制前会带 `on` 运行这条命令，录制后（失败也一样）带 `off` 运行。适合只想在录制时打开虚拟屏的情况。
- [PowerShell 7](https://learn.microsoft.com/powershell/scripting/install/installing-powershell-on-windows) 和 Node.js。
- 带 `ddagrab` 滤镜的 ffmpeg：`ffmpeg -h filter=ddagrab` 能看到它。
- 录网页需要 Google Chrome 和 Python 包 `playwright`。
- 保持唤醒且未锁定的桌面。显示器休眠后不会产生画面。

## 更多选项

`--real-desktop` 会把 `--seed`、`--speed` 和 `--url` 传下去。背后的录制脚本 `scripts/record.py` 还有：

| 选项 | 作用 |
| --- | --- |
| `--rehearse` | 除了录制，其余都做。它同样会移动光标，所以也会等 |
| `--idle SECONDS` | 电脑要多久没人用，默认 300 |
| `--max-wait MINUTES` | 等多久后放弃，默认 120 |
| `--again take.json --set NAME=value` | 只改一个值，再录同一段 |

请用配置干净的程序来输入文字。例如 Windows 11 的记事本会在镜头前重新打开你自己没保存的标签页。

这个模式来自工具的第一个版本，当时在一台 Windows 11 笔记本上使用。经过测试的是容器方式。
