# 容器与 Wine

录制器运行在 Debian 容器里，里面有 Xvfb（只存在于内存中的屏幕）、Openbox 窗口管理器、Chromium 和 ffmpeg。不挂载任何目录：文件复制进去，结果复制出来，所以容器看不到你机器上的其他东西，结束后也没有任何东西继续运行。

## 怎么连到你的应用

| 应用在哪里 | 怎么写 |
| --- | --- |
| 一个 HTML 文件 | `URL = "app/index.html"` |
| 你能启动的服务器 | `SERVE = "npm start"`、`FILES = ["app"]`、`URL = "http://localhost:3000"`。录制会等到 `URL` 有响应 |
| 你的应用镜像 | `BASE = "my-app"` 加 `SERVE`。录制器会加在它上面。Debian 12 或更高可用（`node:22` 和 `python:3.13` 都是）；Ubuntu 和 Alpine 不行 |
| 一个运行中的容器 | `NETWORK = "container:NAME"`。这时 `URL` 里的 `localhost` 就是那个容器 |
| Docker 所在的主机 | `NETWORK = "host"`。Docker 在 WSL 里时，指的是 WSL 内部；用 Docker Desktop 时，要先在设置里打开 host networking |
| 公网地址 | `URL = "https://..."` |
| Linux 程序 | `LAUNCH = ["mousepad"]`、`PACKAGES = ["mousepad"]` |
| 64 位 Windows 程序 | Wine，见下文 |

## 镜像

`realrec doctor` 会构建录制镜像，约占磁盘 2.6 GB。`BASE` 和 `PACKAGES` 在第一次使用时各会多一个镜像。镜像名是 `real-recording-` 加一个哈希。更新之后，`realrec doctor --prune` 会删掉旧的。

## 一次录制需要什么

2.5 GB 空闲内存和 4 个核心。一次只录一段。机器忙或性能弱时，片段照样干净，只是要多花时间，见下文。

## 机器跟不上时

丢了帧的录制会放慢时钟重来。一个小库（[pace.c](../../plugins/real-recording/skills/real-recording/container/pace.c)）让页面和显示都慢 2 倍、4 倍，最后 8 倍；输入和抓屏也按这个节奏进行，最后按正常速度合成。动画、定时器和页面自己的时钟都和成片一致。`--pace 2` 直接从慢 2 倍开始。

容器里的服务器和网络不会放慢，所以在片段里它们的响应比实际快。带音频或视频文件的页面没有试过。

## 和桌面电脑不一样的地方

- 页面绘制不用 GPU。WebGL 可以用，但整页的着色器在 CPU 上只有约 20 fps；这类页面会放慢时钟来录，成片是 60 fps。
- Linux 上的 Chromium 每格滚轮滚动 120 px。
- GTK 程序在你打字时会隐藏光标，和真实的 Linux 桌面一样。
- 字体有 DejaVu、Liberation 和 Noto CJK。页面需要别的字体，就得自己带上，或者把字体包写进 `PACKAGES`。

## 用 Wine 录 Windows 程序

用 64 位的 PuTTY 试过一次：一个对话框，有文本框、按钮和注册表操作。用了 39 s 得到一段通过检查的 1080p60 片段，其中 18 s 是试演，因为要创建 Wine prefix。带 Wine 的镜像构建用了约两分钟。

```python
import subprocess

ENV = "export WINEDEBUG=-all WINEDLLOVERRIDES=mscoree,mshtml= WINEPREFIX=/tmp/w/prefix; "
KEY = r"HKCU\Software\SimonTatham\PuTTY\Sessions"
LAUNCH = ["sh", "-c", "mkdir -p /tmp/w; " + ENV + "[ -d $WINEPREFIX ] || { DISPLAY= wine wineboot -i; wineserver -w; }; "
          f"wine reg delete '{KEY}' /f; exec wine /work/putty.exe"]
FILES = ["putty.exe"]
PACKAGES = ["wine"]


def saved():
    return subprocess.run(["runuser", "-u", "viewer", "--", "sh", "-c", ENV + f"wine reg query '{KEY}\\backup' /v HostName"],
                          capture_output=True, text=True).stdout


def perform(ui):
    ui.read()
    ui.click((903, 438, 192, 16))  # Host Name
    ui.type("backup.example.com")
    ui.click((903, 538, 192, 16))  # Saved Sessions
    ui.type("backup", typo=0, retype=0)
    ui.click((1106, 586, 57, 20))  # Save
    ui.mark("saved")
    assert "backup.example.com" in saved()
    ui.read(1.6, 2.0)
```

- 先在没有显示器的情况下运行 `wineboot`，再运行 `wineserver -w`。否则第一个窗口会是 Wine 自己的更新提示，或者根本没有窗口。
- prefix 从试演一直保留到正式录制。试演保存的东西要删掉，就像这里的 `reg delete`。
- `ui.widget()` 在 Wine 程序里什么也找不到。从 `look.png` 上读出框的位置（它宽 1280 px），再乘以 1.5。断言请针对文件或注册表。
- 固定大小的对话框会小小地待在黑色屏幕中央。
- 没试过：32 位程序（镜像里没有 wine32）、安装程序、.NET（上面用 `mscoree` 关掉了）、用 GPU 绘制的程序。
