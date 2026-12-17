# flow 文件参考

flow 是一个 Python 文件：顶部是几个设置，下面是演出片段的函数 `perform(ui)`。它在容器里运行。Playwright（`ui.page`）负责找东西和做检查，`ui` 负责移动光标和按键。

```python
URL = "index.html"
SCALE = 1.5

def prepare(ui):                                # optional, not recorded
    ui.page.wait_for_selector("#rows tr")

def perform(ui):
    page = ui.page
    ui.read()
    ui.click(page.get_by_label("Note"))
    ui.type("Recounted the back shelf", fixes=(1, 1))
    ui.click(page.get_by_role("button", name="Save"))
    ui.wait_until(lambda: "Saved" in page.locator("#state").inner_text())
    ui.mark("saved")
    ui.read(1.4, 1.9)
```

静态检查在运行之前就会要求：

- flow 里有 `URL`、`LAUNCH` 或 `BEFORE`，并且有 `perform(ui)`。
- `perform` 要检查点什么：一个 `assert` 或 `ui.wait_until`。
- 操作都通过 `ui`。`page.click()` 和 `page.fill()` 不经过光标，所以在 `perform` 里会被拒绝；在 `prepare` 里可以用。
- 不用 `time.sleep`。给观众看用 `ui.read`，等应用用 `ui.wait_until`。
- 最后一行是一个 `ui.read`，让结果停留在画面上。多长都行，只要结果能停留 0.8 s；`ui.read(1.4, 1.9)` 就很合适。
- 使用 `--before` 和 `--after` 时，至少有一个 `ui.mark(name)`。对比需要它才有画面可比。

## 设置

| 设置 | 含义 |
| --- | --- |
| `URL` | 一个地址，或 HTML 文件的路径，从 flow 文件或当前文件夹算起：`"index.html"`、`"site/index.html"`。这个路径最上层的文件夹会被复制并提供服务，所以 flow 可以放在页面文件夹之外 |
| `BEFORE`、`AFTER` | 对比用的两个版本，写法同 `URL`。两边演同一个 flow，所以只断言两边都成立的事 |
| `LAUNCH` | Linux 程序的启动命令（列表形式），用来代替页面。它以普通用户身份运行，home 目录为空，窗口最大化 |
| `SERVE` | 启动应用的命令。它在 `/work` 里运行，flow 和 `FILES` 都在那里；每次运行都会用干净的文件重新启动 |
| `FILES` | 要复制到 `/work` 的文件和文件夹 |
| `PACKAGES` | 要装到录制镜像上的 Debian 包，只装一次 |
| `BASE` | 你的应用镜像，Debian 12 或更高。录制器会加在它上面 |
| `NETWORK` | `"host"`，或者用 `"container:NAME"` 共用某个运行中容器的网络 |
| `SCALE` | 缩放。页面默认 1.25，程序默认 1。GTK 和 Qt 程序用 2 看得清楚 |
| `START` | 开始时光标停在哪里，`(x, y)` |
| `VALUES` | `{"NAME": "text"}`：`--set NAME=value` 可以改的内容。flow 里读 `VALUES["NAME"]` |
| `WINDOWS` | 属于这段故事的其他窗口的标题。出现别的窗口，这次录制就失败 |
| `def prepare(ui)` | 录制前运行，比如等页面加载或关掉面板 |
| `def reset()` | 每次运行前执行，用来处理容器之外的状态，比如另一个网络上的应用 |

读取这些设置时不会运行文件，所以请写成普通常量。

试演和每次录制都会重新启动应用。容器之外的状态不会重置，请在 `reset()` 里还原。

## 调用

| 调用 | 作用 |
| --- | --- |
| `ui.click(target, times=1)` | 移过去并点击。`times=2` 是双击 |
| `ui.move(target, loose=False)` | 移过去。大概到附近就行时用 `loose=True`：不紧不慢的一笔，不做修正 |
| `ui.drag(start, end, keys=())` | 按下、移动、松开。用来选中文字、拖动分隔条。`keys=("alt",)` 会按住修饰键 |
| `ui.type(text, fixes=None, park=None)` | 打字。`fixes=(0, 1)` 设定观众会看到几次改错。`park=target` 先把光标移开，不挡文字。`"\n"` 是 Enter，`"\t"` 是 Tab |
| `ui.type(text, typo=0, retype=0)` | 不出错地输入，用于数字和代码 |
| `ui.type(text, paste_code=True)` | 代码标识符从剪贴板粘贴，不逐字敲 |
| `ui.scroll(notches)` | 以不均匀的节奏滚动滚轮。正数向下。先把光标移到要滚动的区域上 |
| `ui.read(lo, hi)` | 停住，让观众看清。默认 0.8-1.2 s |
| `ui.wait_until(condition, timeout=15)` | 等到 `condition()` 为真，再稍停一下。condition 只读取状态 |
| `ui.mark(name)` | 给这一刻起名。它会出现在关键帧拼图上；录对比时，在 `pair.png` 里占一行 |
| `ui.hand.hotkey("ctrl", "s")` | 组合键 |
| `ui.widget(name, role, nth=0)` | Linux 程序里的控件，按无障碍名称和角色查找。用 `.text()`、`.checked()`、`.count()` 读取 |

target 可以是 Playwright locator、`ui.widget`、一个点 `(x, y)` 或一个框 `(x, y, w, h)`。页面上的数字是 CSS 像素，程序里是窗口像素。

试演的速度约是正式录制的 12 倍。等应用请用 `wait_until`，不要靠 `read` 的时长。condition 里可以用 Playwright 中任何不改动页面的功能，包括 `evaluate`：

```python
ui.click(page.get_by_role("button", name="New"))
ui.wait_until(lambda: page.get_by_role("dialog").is_visible())      # a dialog has opened
ui.wait_until(lambda: page.locator(".spinner").count() == 0)        # loading is over
```

## Linux 程序

```python
LAUNCH = ["python3", "labels/labels.py"]
FILES = ["labels"]
PACKAGES = ["python3-gi", "python3-gi-cairo", "gir1.2-gtk-3.0"]

def perform(ui):
    name = ui.widget(role="text")
    ui.read()
    ui.click(name)
    ui.type("Dried apricots, 500 g")
    ui.click(ui.widget("Make label"))
    ui.wait_until(lambda: ui.widget("Dried apricots").count())
    ui.mark("label")
    ui.read(1.6, 2.0)
```

名称和角色来自程序的无障碍树。猜错时，会回给你屏幕上的控件列表；`--look` 不录制，直接打印这份列表。没有无障碍树的程序，需要用窗口像素的框。

## 文字

- 中文按一到三个字一组出现，和输入法上屏的方式一样。候选窗不会显示。
- 在会自动缩进的编辑器里，`text` 中不要写自动产生的缩进。右括号和右引号照常覆盖输入。对最终文本做断言。
- `paste_code=True` 会在粘贴前等约 2 s，之后把剪贴板的原有文字放回去。

## 让画面好看

- 新内容越多，停得越久：开头 `ui.read(0.6, 0.9)`，出现一行输出后约 1 s，出现图表后 `ui.read(1.4, 1.9)`，只是移动焦点的点击之后不用停。
- 别让光标挡住正在输入的文字：点输入框右侧的空白处，或者传 `park`。
- 移动要有理由：去点击，去要滚动的区域，去正在看的东西。
- 大多数故事 20 到 40 s 就够。要加快，先删步骤。
- 录 bug 时，触发问题的那个操作必须看得见。
- 使用虚构的数据。
