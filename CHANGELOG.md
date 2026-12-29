# Changelog

## Unreleased

## 1.1.1 - 2026-12-29

- 修正：用 Codex 查时，中途断线但后来重新连上、已经查完的论文，会被说成“没有跑完：Reconnecting... 5/5”，并标成没查成
- 修正：删掉刚查完的论文再加一篇，新的那篇有时读到的还是旧论文的文件

- Fixed: with Codex, a paper whose check lost the connection, reconnected and finished was still reported as "did not finish: Reconnecting... 5/5" and marked as failed
- Fixed: after a paper that had just been checked was deleted, the next paper added sometimes read the files of the deleted one

## 1.1.0 - 2026-12-27

- 可以用英伟达显卡比对随机数，查长清单省约四成时间，结果不变。在“设置 → 批量和下载”里点一下就能装上组件（下载约 713 MB），命令行版是 `rawcheck gpu install`；没有显卡或出错时自动用处理器
- 命令行版能查一整份清单了：`rawcheck batch 清单.txt`，走的是和窗口同一个队列，`rawcheck wait` 等它查完并报进度
- 可以在另一台电脑或 Linux 服务器上查，再并回来：`rawcheck pack` 把查完的论文打成一个文件，`rawcheck merge` 合并进来，已有的结论不会被覆盖，合并前自动备份；两边的程序或设置不一样时会提醒
- `rawcheck config --save` 和 `--from` 可以把设置带到另一台电脑，`rawcheck free` 清掉没有异常的论文下载的文件
- 没有选 AI 时，只比对数字的清单也会把“没有异常”和“有异常”分开
- 修正：查过的论文自动下载到正文以后，新正文有时没有比对
- 信和附件只用一种语言，跟着收件人走，不跟界面走：写给国外期刊和 PubPeer 的，正文、证据 PDF、对照图、配图文件名全是英文；译不全时不出半成品，会说明原因，再点一次接着译
- 英文信里不再出现“第 60 页”这类程序自己起的表名；论文自己的中文文件名、列名照抄
- 给别人的附件不再带内部的级别、核对状态和清单备注
- 修正：PubPeer 的配图只有上半截；PDF 里对照图跨页时下半截被盖住；补图编号写成 “Figure S46 –” 时找不到原图
- 换了界面语言以后，以前用另一种语言写的结论可以一键翻译；程序自带的说明补齐了漏掉的英文
- 每条结论配一张对照图：标出问题在整条曲线的哪里，把两段叠在一起，再画比值、随机数对照、从小到大排好以后的样子，或者列出只改了前几位的数。坐标轴写真实的量和单位。导出的网页和发帖图也用它。以前查完的论文，打开时会自动补上；原来每份证据的图收在下面，点开还能看
- AI 可以自己安排对照图画什么、写哪句话，例如再放一组正常的数据作对照
- 随机数的图和说明里，“平滑的曲线”改叫“拟合曲线”
- 复制查得更全：同一条曲线乘系数或加减一个数以后只改几处、一段一段各乘一个系数、一段抬高后又贴一次、小表里一组乘 0.95 就成了另一组、整体加减以后再把个别点改整数，以前查不出或只报“中”，现在都能查
- 看着像换算单位、归一化的，不再直接略过，标成“中”或“弱”，并写明为什么可能是正常的；同类太多时，把其余的位置也列出来
- 随时间测的电压、温度，还有透过率，以前当成坐标或时间跳过，现在也查；两列都叫同一个量、上面写着不同样品时，会按不同样品来比
- 随机数查得更全：不管用哪种办法平滑过的（高斯、Savitzky-Golay、低通滤波等），还有加完以后截到 0、100 这类上下限的，以前对不上，现在都能查；三次重复的数据有截断时，避开截断的点再比
- 用 Claude Code 或 Codex 查时，模型和推理强度可以在设置里直接选，不用自己打名字；论文标题下面会写明是用哪个模型、哪一档查的
- 命令行版加了 `rawcheck config`，可以看和改设置，和窗口用的是同一套
- 总览分成几个标签页，不用一直往下拉；有疑点的论文按级别分开，每级都能收起
- 左边的列表可以按级别、最近动过的时间、发表时间、期刊排序，一、二、三级用不同颜色；论文有几千篇时也不卡
- 没查成的论文按具体原因分开列。AI 拒绝查的会写明是哪个模型、原话是什么，可以只给这一篇换个 AI 再查
- 统计可以只看有疑点的论文；期刊的缩写和全称算成同一个
- “先初筛”的批次，哪些交给 AI 在加这一批时选，默认有一点可疑就交
- 导出疑点清单时，按论文里最严重的疑点选级别，选中的论文整篇导出，较轻的疑点也带上；默认只勾一级
- 证据里可以放图片，导出的网页也带上
- 作者名以期刊登记的为准，改正数据库认错人的情况
- 修正：同时有二级和三级疑点的论文，总览里会算成三级
- 数据太多的论文，先估一下比对要多久，超过上限（默认 30 分钟）就不开始，写明数据有多大，可以多给时间再查；读文件太久或太占内存也会停
- 比对随机数快了很多：几篇论文合在一起比，每篇的结果和单独查时一样
- 出版社网站出故障时，论文放回队里，过一会儿自动再试，不再算成“没拿到文件”
- 修正：论文还在读文件时，点“停下”不管用；查完以后临时文件一直占着硬盘
- 修正：截断过的 Stata、SAS、Excel 随机数，有时认错种子而漏掉
- 缺正文的论文按“查出疑点”“没查出异常”“还没查完”分开，可以只补有疑点的；每篇写上期刊和日期
- 左边列表每一行更紧凑，写上年份和期刊
- “没发现问题”的论文写明查过哪几样，可以多选着筛：AI 读过正文、原始数据、正文的图和表、补充材料的图和表
- 左边列表和右边结论的宽度可以拖动调整，会记住；双击恢复
- 比对数字和让 AI 查分开排队：默认同时比对 4 篇、AI 查 6 篇，等 AI 的不再挡住后面的
- 总览里有疑点的、没发现问题的论文都可以按期刊、年份、核对进度筛选，可以搜索和排序
- 查过的论文补上正文，以前比对过的数据不再重比，只比对正文，然后直接让 AI 查
- 停下的论文单独一类，不再混在“没查成”里找不到
- 只做初筛的清单：有异常的单独列出来，可以挑着让 AI 查；没有异常的算进“没发现问题”
- 长清单不再一口气全下载：等着比对的有 60 篇就先停一停，免得占满硬盘
- 统计里加了三样：论文走到哪一步、期刊和年份对比、补正文带来了什么
- 没发现问题的论文写明初筛过什么、AI 有没有读过正文，带篇数和比例
- 统计可以选哪些级别算有疑点，默认不算三级
- 没有数据可以比对的论文，可以让 AI 识图深度调查：一张张看图、读数，再和正文、表格对
- 文件列表里点文件名就能看：PDF、图片、文本在新标签页打开，表格用 Excel 打开；拿不准是不是这篇的文件，可以先打开看再选
- 超过大小限制的文件会列在论文下面，可以选上照样下载
- 下载用的浏览器窗口关掉再打开，学校的登录还在；下载列表里显示正常的文件名
- 修正：在下载窗口里点下载的 PDF 被说成“读不出文字”
- 修正：付费论文的网页摘要会被当成正文，没有标“缺正文”

- An NVIDIA graphics card can do the search for random numbers, which saves about 40% of the time on long lists with the same results. One click under Settings, Batches and downloads installs the component (a download of 713 MB); on the command line it is `rawcheck gpu install`. Without a card, or if something goes wrong, the processor does the work
- The command line can check a whole list: `rawcheck batch list.txt` puts it into the same queue as the window, `rawcheck wait` waits for it and says how far it is
- Papers can be checked on another computer and brought back: `rawcheck pack` puts the results into one file, `rawcheck merge` brings them in. Findings you have are never overwritten, the data base is copied first, and you are told when the two sides had other versions or settings
- `rawcheck config --save` and `--from` carry the settings to another computer; `rawcheck free` deletes the downloaded files of papers with nothing odd
- Lists that are only compared, without an AI, are also divided into papers with and without unusual numbers
- Fixed: an article that was downloaded for a paper checked before was sometimes not compared
- Letters and attachments keep to one language, that of the reader and not that of the window: for foreign journals and PubPeer the text, the evidence PDF, the figures and the file names are all in English. If something could not be translated, no half-finished file is made; you see why, and a second click goes on
- Letters no longer contain table names that the program made up. File and column names of the paper stay as they are
- Attachments for others no longer show internal levels, review marks or list remarks
- Fixed: pictures for PubPeer showed only the upper half, figures across two pages of the PDF were cut off, and the original figure was not found when a number was written like "Figure S46 –"
- Findings written in the other language can be translated with one click after the language is changed
- Every finding comes with a comparison figure: where on the curve the problem is, the two stretches on top of each other, and then the ratio, the random numbers, the values sorted by size, or a table of values that differ only in the first digits. The axes carry the real quantities and units. Exported pages and post pictures use it too. Papers checked earlier get theirs when they are opened; the chart of each piece of evidence is still there, folded below
- The AI can choose what the figure shows and what is written above it, for example to add a normal case for comparison
- In charts and texts about random numbers, the “smooth curve” is now called the “fitted curve”
- Finds more kinds of copies: one curve times a factor or plus a constant with a few places changed, pieces that each have their own factor, a stretch raised and used again, a group in a small table that is another one times 0.95, and a constant added everywhere with single points changed by whole numbers. These were missed or marked as medium before
- What looks like a change of units or a normalization is no longer passed over. It is marked as medium or weak, with the normal reason it may have; when there are many of a kind, the places of the others are listed too
- Voltage or temperature measured over time, and transmission, used to be taken for axes and are now checked; columns with the same quantity under different sample names are compared as different samples
- Finds more random numbers: noise that was smoothed in whatever way (Gaussian, Savitzky-Golay, low-pass filters and others), and values that were cut off at limits such as 0 and 100. For repeats, the rows that stand at a limit are left out of the comparison
- With Claude Code or Codex, the model and the effort can now be picked from lists in the settings. The line under a paper's title says which model and effort it was checked with
- New command `rawcheck config`: see and change the settings, the same ones that the window uses
- The overview is divided into tabs, so there is no long page to scroll. Papers with findings are grouped by level, and each group folds
- The list on the left can be sorted by level, by latest activity, by date or by journal, and the three levels have different colours. It stays quick with thousands of papers
- Papers that were not checked are listed by the exact reason. When an AI refused, you see which model it was and what it said, and you can try another AI for that one paper
- The statistics can show only papers with findings; short and full journal names count as one journal
- For lists with a quick screen first, what goes to the AI is chosen when the list is added. By default anything slightly suspicious does
- The exported problem list picks papers by their worst finding, and a paper that is chosen comes with all its findings. Only level 1 is ticked at first
- Evidence can contain pictures, which also go into the exported page
- Authors' names follow what the publisher registered, which corrects people the database got wrong
- Fixed: a paper with both level 2 and level 3 findings was counted as level 3 in the overview
- With a mountain of data, the time is estimated first. Above the limit (30 minutes by default) the comparison does not start; you see how much data there is and can give it more time. Reading that takes too long or too much memory stops as well
- The search for random numbers is much faster: several papers are searched together, and each gets the same results as alone
- When a publisher's site is out of order, papers go back into the queue and are tried again later instead of being marked as having no files
- Fixed: a paper could not be stopped while its files were being read, and temporary files stayed on the disk after a check
- Fixed: random numbers of Stata, SAS and Excel that were cut off at a limit were sometimes given the wrong seed and missed
- Papers without their article are grouped into those with findings, those with nothing unusual and those not finished, so you can get the first ones only; each shows its journal and date
- The rows of the list on the left are tighter and show year and journal
- Papers without findings say what was checked, and you can filter by it: article read by the AI, original data, figures and tables in the article, figures and tables in the supplement
- The widths of the list and of the findings can be dragged and are remembered; a double-click resets them
- Comparing numbers and the AI have queues of their own: by default 4 papers are compared and 6 are with the AI at a time, and papers that wait for the AI no longer block the others
- In the overview, papers with findings and those with nothing found can be filtered by journal, year and progress, searched, and sorted
- When the article is added to a paper that was checked before, only the article is compared; the AI then starts right away
- Papers that you stopped have a group of their own and are no longer lost among those not checked
- Lists that only get the first check: papers with something unusual are listed by themselves, so you can pick which ones the AI reads
- A long list is no longer downloaded all at once: with 60 papers waiting to be compared, downloading pauses so the disk does not fill up
- Three new statistics: how far the papers got, journals and years side by side, and what adding the article brought
- Papers with nothing found show what the first check covered and whether the AI read the article, with numbers and shares
- Choose which levels count as findings in the statistics; Level 3 is left out by default
- Papers without data to compare: the AI can study the figures one by one, read the numbers, and compare them with text and tables
- Click a file's name to see it: PDFs, pictures and text open in a new tab, tables in Excel. A file that may not belong to the paper can be looked at before you choose
- Files above the size limit are listed with the paper, and you can download them anyway
- Your library sign-in is still there when the download window is closed and opened again, and its list of downloads shows proper file names
- Fixed: PDFs downloaded with a click in that window were said to have no readable text
- Fixed: the abstract page of a paper behind a paywall was taken for the article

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
