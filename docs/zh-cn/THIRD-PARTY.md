# 第三方软件

## 本仓库包含的

| 内容 | 许可证 |
| --- | --- |
| `scripts/humantype.mjs`，来自 [human-typing](https://github.com/PettingFishV/human-typing) 0.2.0，commit `09e73fa`，未改动 | MIT 或 Apache-2.0，同一作者 |
| `repo-assets/demo.webp` 和静态图里可见的鼠标光标：DMZ-White，© 2007-2010 Novell, Inc. | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) |

## 下载到你机器上的

`realrec` 在你的电脑上构建 Docker 镜像。构建时从 Debian 和 PyPI 获取下列内容；本项目不分发它们。

| 内容 | 用途 | 许可证 |
| --- | --- | --- |
| [Debian](https://www.debian.org/) 13（slim） | 镜像的基础 | 多种自由许可证 |
| Xvfb、Openbox、xclip | 虚拟屏幕、窗口管理器、剪贴板 | MIT；GPL-2.0-or-later；GPL-2.0-or-later |
| [FFmpeg](https://ffmpeg.org/legal.html) 和 x264 | 抓屏和编码 | Debian 的构建为 GPL-2.0-or-later |
| [Chromium](https://www.chromium.org/) | 显示网页 | BSD-3-Clause 等 |
| Node.js | 运行打字规划 | MIT 等 |
| AT-SPI、D-Bus、PyGObject | 查找 Linux 程序的控件 | LGPL-2.1-or-later；AFL-2.1 或 GPL-2.0-or-later；LGPL-2.1-or-later |
| DMZ 光标主题 | 片段里的光标 | CC BY-SA 3.0 |
| DejaVu、Liberation 和 Noto CJK 字体 | 文字 | Bitstream Vera 和公有领域；OFL-1.1；OFL-1.1 |
| Python 包：playwright、python-xlib、numpy、opencv-python-headless、av | 查找元素、输入、检查、编码 | Apache-2.0；LGPL-2.1-or-later；BSD-3-Clause；Apache-2.0 等；BSD-3-Clause |
| Wine，仅在 flow 要求时安装 | Windows 程序 | LGPL-2.1-or-later |

你的片段里会出现这个光标和这些字体。如果光标主题的 CC BY-SA 条款对你的用途有影响，请换一个：`PACKAGES` 可以安装光标主题，`BASE` 镜像或修改过的 `Dockerfile` 可以设置 `XCURSOR_THEME`。

真实 Windows 桌面模式使用你自己安装的软件：[Virtual Display Driver](https://github.com/VirtualDrivers/Virtual-Display-Driver)（MIT）、Google Chrome、FFmpeg 和 PowerShell。
