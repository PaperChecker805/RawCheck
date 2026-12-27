<p align="center"><img src="docs/logo.svg" width="112" alt="RawCheck 的标志"></p>
<h1 align="center">RawCheck</h1>
<p align="center">检查论文数据对不对得上</p>
<p align="center">
  <a href="https://paperchecker805.github.io/RawCheck/zh/"><b>官网</b></a> ·
  <a href="README.en.md">English</a> ·
  <a href="CHANGELOG.md">更新记录</a>
</p>

![RawCheck 查演示数据的结果](docs/img/screen-zh.png)

把论文和源数据交给 RawCheck。AI 像调查员一样读论文，用一组检查程序查数据，把对不上的地方一条条列出来。每条都附上单元格位置、对照图和复现脚本，谁都能重新算一遍。有没有问题，由你来定。

**没有源数据，只有 PDF 也能查。** RawCheck 会从 PDF 的矢量图里直接读出曲线，拆出印在正文和补充材料里的表格，再看文字、图注和数字前后对不对得上。截图那种位图读不出曲线，能查的会少一些。

## 能查出什么

| 问题 | 长什么样 |
|---|---|
| **种子随机数** | “测量数据”其实是 MATLAB、NumPy、Python、R、Stata、SAS 或 Excel 生成的，能指出是哪个种子、从第几个数开始 |
| **复制的数据** | 整列、整段又出现一次，挪了位置或打乱顺序也能认出来 |
| **乘了系数的数据** | 一组数乘个系数或加个常数，变成了另一组 |
| **倒推的重复测量** | 每一组重复的相对位置都一模一样 |
| **手打的数字** | 末位数字扎堆，小数像是挑出来的 |
| **重复的曲线** | 两条曲线连细小的抖动都一模一样，直接从 PDF 的图里读 |
| **算不对的表格** | 平均值、合计和各项对不上，一行正好是另一行加减同一个数，平均值改了误差却照抄 |
| **前后矛盾** | 正文、图注、表格和源数据对不上 |

## 测试效果

我们自己造了一批数据来考它：

| 测什么 | 结果 |
|---|---|
| 照 [ETH 案例](https://www.sri.inf.ethz.ch/blog/iclr2027-irregularities)的写法编的 76 列数 | 全部查出 |
| 960 列干净数据、700 张干净表格 | 没有误报 |

## 选哪一个

| | 窗口版 | 命令行版 |
|---|---|---|
| 适合 | 自己看、自己核对 | 让 AI 来用，或者写进脚本 |
| 安装 | 下载一个 exe，双击打开 | 把一段话发给你的 AI，它自己下载、自己装 |
| 谁来查 | 在“设置”里选 Claude Code、Codex 或 API key | 正在和你对话的那个 AI，只要它能运行命令 |
| 看证据图、确认或排除 | ✓ | `rawcheck open` 打开同样的页面 |
| 查整份清单、写举报信、出总报告 | ✓ | 在打开的页面里做 |

两个可以都装。论文和结论存在同一个地方，AI 在命令行里查出来的，打开窗口就能核对。

## 窗口版

1. **[下载 RawCheck-1.1.0.exe](https://github.com/PaperChecker805/RawCheck/releases/download/v1.1.0/RawCheck-1.1.0.exe)**，双击打开，不用安装。
2. 在“设置”里**选谁来查**：电脑上的 Claude Code 或 Codex，或者填任何一家的 API key。
3. **加论文**：贴上 DOI、网址或标题，RawCheck 会自动去找正文、补充材料和源数据。也可以把自己的文件拖进来。
4. **逐条核对**，再导出成网页、PDF 或 Excel。想发帖，点“更多”里的“做发帖图”，确认过的疑点会做成一组图，配好文案。

想先试试？把 [`demo/`](demo) 里的文件一起拖进去：一篇编的小论文，埋了七种问题，还有一组干净的数据。上面那张图就是查出来的结果。

## 命令行版和 skill

把这段话复制给你的 AI，它会自己下载、安装。Claude Code、Codex 这类能在你电脑上运行命令的都行，网页里聊天的 AI 不行：

```text
请打开 https://paperchecker805.github.io/RawCheck/install.txt ，按里面的说明帮我装好 RawCheck 的命令行版和 skill，装好后告诉我怎么用。
```

装好以后，对它说：

```text
用 RawCheck 查一下这篇论文的数据：（论文文件、网址或 DOI）
```

AI 会自己把正文、补充材料和源数据找齐，再交给 RawCheck 查。skill 会告诉它怎么查、哪些情况是正常的、怎么定级。想自己装，在 PowerShell 里运行 `irm https://paperchecker805.github.io/RawCheck/install.ps1 | iex`。

命令也可以自己用：

```powershell
rawcheck check 论文文件夹
rawcheck list
rawcheck show 1
rawcheck open 1
rawcheck export 1
```

想看图，运行一次 `rawcheck open 1`：会打开和窗口版一样的页面，对照图、原文截图都在，也在那里确认或排除，不用另外装窗口版。AI 接着查的时候，页面会自己更新。`rawcheck export 1` 导出一个带图的网页，可以存着或发给别人。

`rawcheck help` 列出全部命令，加上 `--json` 方便程序读取。手头没有文件时，`rawcheck check 10.xxxx/xxxxx` 也能去找公开的正文和数据。

## 不接 AI 也能用

没有 AI 大模型，RawCheck 照样能查：随机数、复制、乘系数这些基础检查都会跑。不过它们只看数字，读不懂论文，容易把正常情况也当成异常，比如换算单位、论文写明是仿真的曲线。接上 AI 以后，每条异常会先对照图注和方法再下结论，也会去找正文和数据之间的矛盾。

| | 不接 AI | 接上 AI |
|---|:---:|:---:|
| 检查数字 | ✓ | ✓ |
| 读论文，排除正常情况 | | ✓ |
| 找正文和数据的矛盾 | | ✓ |
| 可以追问 | | ✓ |
| 误判 | 较多 | 较少 |

## 一次查一整份清单

粘贴参考文献，或者拖进 Zotero、EndNote、Web of Science、PubMed、知网导出的文件。RawCheck 会自己去找公开的论文和数据，默认每篇都让 AI 查，最后给整份清单出一份总报告。论文很多时可以选“批量查”，先初筛，只把有异常的交给 AI。

命令行版也可以：

```powershell
rawcheck batch 清单.txt --wait
```

清单里每行一个 DOI 就行，文献软件导出的文件也认。

在另一台电脑上查完，用 `rawcheck pack 结果.zip` 打包，拿回来用 `rawcheck merge 结果.zip` 并进自己的 RawCheck。已有的结论不会被覆盖。想让 AI 在 Linux 服务器上跑，把 [`docs/server.txt`](docs/server.txt) 给它看。

## 用显卡加速

有英伟达显卡的话，比对随机数可以交给显卡，查长清单时省时间。17 篇论文一起比，处理器用了约 5 分 15 秒，RTX 5070 用了约 2 分半，结果完全一样。

1. 打开“设置 → 批量和下载”，点**装上显卡组件**。RawCheck 会自己找显卡、下载、试运行，不用另外装 CUDA。命令行版用 `rawcheck gpu install`。
2. 装好就会用上。没有合适的显卡，或者中途出错，会自动改用处理器。

要 GTX 16、RTX 20 系列或更新的显卡，显存 4 GB 以上，驱动 580 或更新，64 位 Windows。组件是 [CuPy](https://cupy.dev) 和英伟达的计算库，从 PyPI 下载约 713 MB，装好占 1.1 GB，在同一个地方可以删掉。

## 反映问题

RawCheck 会查出论文挂了哪些基金、作者在哪些单位，用你确认过的结论起草信件。里面带了 821 条基金、高校、研究所、期刊和出版社的联系方式。信由你看过，再自己发出去。这些联系方式也能[在官网上直接查](https://paperchecker805.github.io/RawCheck/zh/channels/)。

## 数据留在你手里

所有东西都存在你电脑上的 `RawCheckData` 文件夹里。只有 AI 需要读的部分，才会发给你选的 AI 服务。

## 从源代码运行

64 位 Windows，Python 3.12：

```powershell
pip install -r requirements.txt
python -m rawcheck
```

命令行版：`python -m rawcheck help`。打包：`pip install pyinstaller` 之后运行 `python packaging/build.py`，窗口版和命令行版都在 `dist/release` 里。

| 文件夹 | 里面是什么 |
|---|---|
| `rawcheck/` | 程序：`papers/` 找论文和文件，`ai/` 让 AI 查，`engine/` 查数字（用显卡的部分是 `card.py`），`reports/` 写信和报告，`web/` 页面 |
| `skills/` | 给 AI 用的 skill |
| `demo/` | 编的演示论文和数据 |
| `website/` | 官网的源文件，生成到 `docs/` |
| `packaging/` | 打包脚本和随程序附带的说明 |

## 参考

- [seedtrace](https://github.com/YottaLee/seedtrace)：怎么查 Stata、SAS、Excel 生成的随机数，是跟它学的。
- [ETH 苏黎世 SRI 实验室对 ICLR 2027 投稿的调查](https://www.sri.inf.ethz.ch/blog/iclr2027-irregularities)：很多造假的手法是从这里知道的，比如把随机数抹平，再画成曲线。
- [ai-gengtongxue](https://github.com/DEAlden/ai-gengtongxue)：它把 ETH 的思路做成了 AI 能用的工具，我们也参考了它的做法。

<details>
<summary>和 RawCheck 的对比</summary>

|  | RawCheck | seedtrace | ai-gengtongxue | ETH 调查 |
|---|---|---|---|---|
| 随机数：种子 | 0–10000，加常用种子 | 默认 0–1999，加常用种子 | 默认 11 个 | — |
| 随机数：软件 | MATLAB、NumPy、Python、R、Stata、SAS、Excel | 也是这些，另有 SPSS | NumPy、Python | — |
| 抹平、累加过的随机数 | ✓ | ✗ | ✓ | ✓ |
| 复制、乘系数 | ✓ | ✗ | 部分 | ✓ |
| 手打数字、倒推数据 | ✓ | ✗ | ✗ | — |
| 表格算术 | ✓ | ✗ | ✓ | ✓ |
| 复算 p 值、置信区间 | ✗ | ✗ | ✓ | — |
| 和被引论文对比 | ✗ | ✗ | ✓ | ✓ |
| 从截图里读散点 | ✗ | ✓ | ✗ | — |
| AI 读论文、下结论 | ✓ | ✗ | ✓ | ✓，最后人工核对 |
| 窗口界面 | ✓ | ✗ | ✗ | — |
| 举报信 | ✓ | ✗ | ✗ | — |

“—”是不适用，或者原文没写。

</details>

## 许可证

[PolyForm Noncommercial 1.0.0](LICENSE.md)：非商业用途可以自由使用、修改和分享。

