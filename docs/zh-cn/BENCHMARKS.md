# 基准测试

所有数字都来自同一台笔记本：AMD Ryzen 7 4800H（8 核 16 线程），16 GB 内存，Windows 11，WSL 2 里的 Docker 29，容器可用内存约 5 GB。样本都很小，在你的机器上数值会不同。

## 一条命令

本仓库的示例（`examples/repair-desk`），seed 7 到 11 各跑一次，镜像已构建好，2026 年 12 月 17 日：

| Seed | 录了几次 | 片段 | 从命令到成品文件 |
| --- | --- | --- | --- |
| 7 | 1 | 13.6 s | 34 s |
| 8 | 1 | 12.2 s | 32 s |
| 9 | 1 | 14.9 s | 41 s |
| 10 | 1 | 13.0 s | 34 s |
| 11 | 1 | 12.2 s | 30 s |

片段是实时录制的。其余时间用于试演（5 到 6 s）、启动两次应用，以及裁剪、编码和检查。

同一天，不用缓存构建录制镜像用了 9 分 22 秒。镜像占磁盘 2.6 GB。

## 会不会碰到桌面？

`tools/unnoticed.py` 运行一条命令，同时每 20 ms 采样一次 Windows 桌面：光标位置、前台窗口、键盘焦点、最近一次输入的时间，以及可见窗口。在录制一次示例期间（42 s，1965 次采样），这些都没有变化，也没有出现新窗口。

## 由 agent 写 flow

Claude Sonnet 5.5，medium effort，headless，只给 skill、一个示例应用和一段话的任务（`evals/`）。每个场景跑两次，用的是改名和打包之前的同一套代码，所以仅供参考：

| 场景 | 正确 | 模型调用 | 输出 token | API 价格 | 从开始到片段完成 |
| --- | --- | --- | --- | --- | --- |
| 页面上的表格和表单 | 2 次中 2 次 | 6 | 1966 | $0.08 | 58 s |
| 同一个 flow 录修复前后的两个版本 | 2 次中 1 次 | 7 | 3352 | $0.11 | 94 s |
| GTK 桌面程序 | 2 次中 2 次 | 6 | 2078 | $0.09 | 53 s |

均为两次的平均值。失败的那次，两段视频讲的故事都是对的；但示例页面还要求点击前有 20 个鼠标事件，而光标到按钮的路太短，没有达到。

这个 skill 就是对着这三个场景开发的。在一个它从没见过的待办页面上，两次都正确，用时 54 s 和 52 s。

## 画质

编码器是 x264，preset slow，CRF 17。与同一份素材的无损版本相比，SSIM 平均 0.9997，最差 0.9995。

## 自己跑一遍

```bash
realrec examples/repair-desk/flow.py --out out --seed 8
python tools/unnoticed.py -- realrec examples/repair-desk/flow.py --out out     # Windows
python evals/run.py --label mine --root ../realrec-runs --runs 2                # 会消耗模型额度
python evals/run.py --root ../realrec-runs --table mine
```
