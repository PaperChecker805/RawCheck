# Changelog

## Unreleased

## 1.0.0 - 2026-12-23

- 随机数查得更全：先平滑过的、一步步累加的、围着平均线加上去的，还有程序先抽过别的随机数再画图的，以前查不出，现在都能查
- 随机数证据多了一个对照：换成别的种子就对不上（先排序再比的除外，换了种子也会很像）。证据图下面多画一行，复现脚本里也会列出来
- 能读 Word 补充材料（文字和表格）和画图脚本（Python、MATLAB、R、Jupyter）。以前直接跳过，也没有提示。脚本只读不运行；用了随机数的画图脚本会列出来
- 新增“论文表格里的算术”：平均值、合计和各项对不上，一行正好是另一行加减同一个数，平均值改了、误差却照抄。在设置里可以关
- 减少误报：很短的一段数凑巧像某个随机数时，不再标成“强”，会写明有可能是巧合
- AI 定级前要先查清三件事：论文有没有写明是示意或模拟，这张图是不是结论的唯一证据，图里的数和正文对不对得上。牵涉核心结论的，就算不是唯一证据，也按一级算
- 修正：第一次使用就同时查几篇论文时，有的会失败，提示“拒绝访问”

- Finds more random numbers: smoothed ones, running sums, noise added around a mean line, and series drawn after the program had used other random numbers. All of these were missed before
- Matches with random numbers now come with a comparison: with another seed it no longer fits (not for sorted columns, where other seeds look similar too). It is drawn below the chart and printed by the script
- Reads Word supplements (text and tables) and plotting scripts (Python, MATLAB, R, Jupyter). They used to be skipped without a word. Scripts are read, never run; those that plot with random numbers are listed
- New check, arithmetic in printed tables: averages and totals that do not add up, a row that is another row plus or minus one number, changed means with copied error values. Can be switched off in Settings
- Fewer false alarms: when a short stretch happens to resemble some random numbers, it is no longer marked as strong and the text says it may be a coincidence
- Before grading, the AI has to find out three things: whether the paper calls the figure schematic or simulated, whether it is the only evidence for a conclusion, and whether its values agree with the text. A problem that touches a main conclusion counts as Level 1 even when there is other evidence
- Fixed: when several papers were checked at once on first use, some of them failed with "access denied"

## 0.9.0 - 2026-12-23

- 新增“做发帖图”：把你确认过的疑点做成一组图（1080 × 1440），最后一张写怎么核对，再配一份文案。在论文标题下面的“更多”里；命令行是 `rawcheck post`。软件只做图，不会替你发
- 加一批论文时，默认改成每篇都让 AI 查；论文很多时可以选“批量查”，先初筛，有异常的再让 AI 查。三个选项的说明重写了，清单长时会先估算要用多少 token
- 举报渠道的公开平台加了 FakeReview
- 修正：两列数错开很多行时，证据图没有对齐，看起来对不上。结论没有受影响
- 改进：从 PDF 里读出的曲线，如果有一段用了两遍，证据图上会标出是哪两段

- New: pictures for a post. The findings you have confirmed become a set of pictures (1080 × 1440), with a last one that says how to check and a text to go with them. Under “More” at the top of a paper, or `rawcheck post` on the command line. Nothing is posted for you
- When you add a list, the AI now checks every paper by default. For long lists there is an option that screens first and hands only the odd ones to the AI. The three options are explained better, and long lists show an estimate of the tokens
- FakeReview is listed among the public platforms
- Fixed: when a copied block sat many rows further down in the other column, the chart did not line the two up. The findings were not affected
- When a curve read from a PDF uses one stretch twice, the chart now marks both

## 0.8.2 - 2026-12-23

- 界面换了一套配色，浅色和深色都改了
- 表示“还在查”的圆点从橙色改成蓝色
- 修正：英文界面里，级别标签会断成两行

- New colours, in light and in dark mode
- The dot that means papers are being checked is now blue instead of orange
- Fixed: in English, the level labels could break into two lines

## 0.8.1 - 2026-12-23

- 右下角有了小图标：有橙色圆点就是还在查，鼠标停上去能看到在查几篇；点一下打开窗口，右键可以暂停或退出
- 有新版时会提醒，并说明更新了什么。每天最多到官网看一次版本号，不发送任何信息，也不自动下载；设置里可以关掉，也能马上检查
- 旧版还在查论文时打开新版，会问你要不要现在换，不再只弹出旧窗口
- 新版放在哪个文件夹打开，都会接上原来的论文和结论
- 修正：通讯录里 7 家国外出版社放错了类

- An icon next to the clock: an orange dot means that papers are being checked, and pointing at it shows how many. Click it to open the window, right-click to pause or quit
- Tells you when there is a new version and what is in it. Looks up the version number on the website at most once a day, sends nothing about you and downloads nothing. Can be switched off or asked at once in Settings
- Opening a new version while an older one is still checking papers now asks whether to switch, instead of just showing the old window
- A new version finds your papers and findings, whatever folder it is opened from
- Fixed: seven international publishers were listed under Chinese ones in the directory

## 0.8.0 - 2026-12-23

**这一版有两个，按用法选：**

| | 下载哪个 | 适合 |
|---|---|---|
| **窗口版** | `RawCheck-0.8.0.exe`，双击打开 | 自己看、自己核对；查整份清单、写举报信、出总报告 |
| **命令行版** | 不用手动下载，把下面这段话发给你的 AI，它自己装 | 让 Claude Code、Codex 等能运行命令的 AI 来查，或者写进脚本；skill 会一起装好 |

```text
请打开 https://paperchecker805.github.io/RawCheck/install.txt ，按里面的说明帮我装好 RawCheck 的命令行版和 skill，装好后告诉我怎么用。
```

两个可以都装，论文和结论存在同一个地方。命令行版也能看图：`rawcheck open` 打开和窗口版一样的页面。

- 新增命令行版 `rawcheck` 和配套的 skill
- 没拿到正文的论文照样查，但处处标出“缺正文”，不再算进“没发现问题”；补上正文，或者你说看过正文，才写举报信
- “打开网页下载正文”：弹出单独的浏览器窗口，登录学校后点下载，文件自动归到这一篇，接着查。整份清单可以“一篇篇补”
- 短列多、排好序的列多的论文，检查快了很多；AI 在查一篇时，别的论文照样做基础检查
- 举报信：要求 AI 按固定格式回信，读不出来就再问一次，也能看到它当时说了什么
- 一级、二级、三级是什么意思，直接写在页面上
- 初筛没有异常的论文，可以批量让 AI 复核：按有没有正文和数据表来选，也能一篇篇挑，先告诉你大约要用多少 token
- 总览里加了统计：按通讯单位、基金、期刊、年份、国家和地区、问题类型，数出有疑点的论文；总报告和 Excel 里也有
- 修正：名字相近的学校会认错（例如把香港中文大学认成香港大学），举报信可能建议投错单位
- 修正：再找一次文件后个数显示成 0；论文更正过时，同一个文件下载两遍；浏览器窗口会自动登录 Windows 账号

**Two versions, depending on how you work:**

| | What to download | Best for |
|---|---|---|
| **Desktop app** | `RawCheck-0.8.0.exe`, just open it | Looking and judging yourself; whole reading lists, letters, full reports |
| **Command line** | Nothing by hand. Send the message below to your AI, and it installs everything | Claude Code, Codex or any AI that can run commands, and scripts. The skill is installed with it |

```text
Open https://paperchecker805.github.io/RawCheck/install.txt and follow it to install the RawCheck command line and its skill for me. Then tell me how to use it.
```

You can have both. They share the same papers and findings, and `rawcheck open` shows the same pages with the charts.

- New: the command line `rawcheck`, with a skill for AI agents
- Papers whose article could not be fetched are still checked, but marked "No article" everywhere. They no longer count as "nothing found", and no letter is written until the article is there or you say that you have read it
- "Open the page to download": a separate browser window opens at the paper. Sign in to your library and download there; the file is sorted into the paper by itself and the check goes on. "One by one" does this for a whole list
- Checking is much faster for papers with many short or sorted columns, and papers are checked while others are with the AI
- Letters: the AI is held to a fixed form and asked again when its answer cannot be read; what it said instead can be seen
- What the three levels mean is written on the page
- Papers that passed the quick screen can be sent to the AI in one go. Pick them by what is there to read, or one by one; the window says how many tokens it will take
- Statistics in the overview: papers with findings by corresponding institution, funder, journal, year, country and kind of problem. Also in the full report and its Excel file
- Fixed: some universities were mistaken for another with a similar name ("Chinese University of Hong Kong" for "University of Hong Kong"), so a letter could be suggested to the wrong one
- Fixed: the number of files was shown as 0 after a second search; files were downloaded twice when an article had been corrected; the browser window signed itself in with the Windows account

## 0.7.0 - 2026-12-23

First public version.

- Checks one paper or a whole reference list, with Claude Code, Codex or an API key as the investigator
- Finds seeded random numbers, copied and rescaled data, worked-back replicates, typed-in digits and curves in PDF figures that repeat each other
- Reads tables, archives and PDFs, and can zoom into a figure
- Exports findings as web page, PDF, Excel sheet and scripts, and drafts reports
- Chinese and English, following the language of Windows
- Add a paper by DOI, link or title; the article, supplement and source data are found automatically
- When only a PDF is added, the source data is looked for first
- Optional: papers behind a subscription are opened in a separate Edge window with your own library sign-in

第一个公开版本。

- 查一篇论文，或一整份参考文献清单；调查员可以用 Claude Code、Codex 或 API key
- 能查种子随机数、复制和乘系数的数据、倒推的重复测量、手打的数字、PDF 图里重复的曲线
- 能读表格、压缩包和 PDF，也能放大看图
- 结论可以导出成网页、PDF、Excel 和复现脚本，也能起草举报信
- 中文和英文，跟随 Windows 的语言
- 填 DOI、网址或标题就能加论文，正文、补充材料和源数据自动去找
- 只放了 PDF 时，先自动去补源数据
- 可选：要订阅的论文，用单独的 Edge 窗口和你自己的学校账号下载
