<p align="center"><img src="docs/logo.svg" width="112" alt="RawCheck logo"></p>
<h1 align="center">RawCheck</h1>
<p align="center">Check whether the data in a paper adds up.</p>
<p align="center">
  <a href="https://paperchecker805.github.io/RawCheck/"><b>Website</b></a> ·
  <a href="README.md">中文</a> ·
  <a href="CHANGELOG.md">Changelog</a>
</p>

![RawCheck with the findings for the demo files](docs/img/screen-en.png)

Give RawCheck a paper and its source data. An AI investigator reads the text, runs the numbers through a set of checking programs, and lists what does not fit. Each finding comes with the cells, the chart and a script, so anyone can compute it again. You decide what it means.

**No source data? The PDF alone is enough to start.** RawCheck reads curves straight from the vector figures, takes apart the tables printed in the article and supplement, and checks whether text, captions and numbers agree. Curves in pixel images cannot be read, so there is less to check in those.

## What it finds

| Problem | What it looks like |
|---|---|
| **Seeded random numbers** | "Measurements" that are the output of MATLAB, NumPy, Python, R, Stata, SAS or Excel, down to the seed and position |
| **Copied data** | Columns and blocks that turn up again, shifted or in another order |
| **Rescaled data** | A series that is another one times a factor or plus a constant |
| **Worked-back replicates** | Repeats that keep the same pattern in every group |
| **Typed-in numbers** | Last digits that pile up, decimals that look chosen |
| **Repeated curves** | Two curves with exactly the same small wiggles, read straight from the figures in the PDF |
| **Tables that do not add up** | Averages and totals that do not follow from their values, a row that is another row plus or minus one number, changed means with copied error values |
| **Contradictions** | Text, captions, tables and source data that disagree |

## Test results

We tested it on data we generated ourselves:

| Tested on | Result |
|---|---|
| 76 columns made the way the [ETH cases](https://www.sri.inf.ethz.ch/blog/iclr2027-irregularities) were | All found |
| 960 clean columns and 700 clean tables | No false alarms |

## Which one to take

| | Desktop app | Command line |
|---|---|---|
| Best for | Looking and judging yourself | An AI agent, or your own scripts |
| Install | Download one exe and open it | Send a message to your AI; it downloads and installs everything |
| Who investigates | Claude Code, Codex or an API key, chosen in Settings | The AI you are talking to, as long as it can run commands |
| Charts, confirming and ruling out | ✓ | `rawcheck open` shows the same pages |
| Whole reading lists, letters, full reports | ✓ | In the pages it opens |

You can have both. They share the same papers and findings: what an AI finds from the command line is there to review when you open the window.

## Desktop app

1. **[Download RawCheck-1.1.1.exe](https://github.com/PaperChecker805/RawCheck/releases/download/v1.1.1/RawCheck-1.1.1.exe)** and open it. There is nothing to install.
2. **Choose the investigator** in Settings: Claude Code or Codex on your computer, or an API key from any provider.
3. **Add a paper**: paste its DOI, link or title and RawCheck finds the article, supplement and source data. Or drop in your own files.
4. **Review the findings**, then export them as a web page, PDF or Excel sheet. For a post, “Pictures for a post” under “More” turns the findings you confirmed into a set of pictures with a text.

Want to try it first? Drop in the files from [`demo/`](demo): a small made-up paper with seven planted problems and one clean data set. The picture above shows what comes out.

## Command line and skill

Copy this message to your AI and it does the rest. It has to be one that can run commands on your computer, such as Claude Code or Codex, not a chat in the browser:

```text
Open https://paperchecker805.github.io/RawCheck/install.txt and follow it to install the RawCheck command line and its skill for me. Then tell me how to use it.
```

Then tell it:

```text
Check the data in this paper with RawCheck: (files, a link or a DOI)
```

The AI collects the article, supplement and source data itself and hands them to RawCheck. The skill tells it how to investigate, what is normal and how to grade a finding. To install it yourself, run `irm https://paperchecker805.github.io/RawCheck/install.ps1 | iex` in PowerShell.

You can use it yourself, too:

```powershell
rawcheck check my-paper-folder
rawcheck list
rawcheck show 1
rawcheck open 1
rawcheck export 1
```

To see the charts, run `rawcheck open 1` once; the page updates itself while the AI goes on. It opens the same pages as the desktop app, with charts and page images, and you confirm or rule out findings there; no separate install is needed. `rawcheck export 1` writes a web page with the charts, to keep or pass on.

`rawcheck help` lists every command. Add `--json` for output that programs can read. Without files at hand, `rawcheck check 10.xxxx/xxxxx` looks for the open article and data.

## With or without AI

RawCheck also works without any AI. The basic checks still run and find random numbers, copies, rescaled data and the rest. They only see numbers, though, and cannot read the paper, so they often flag things that are perfectly normal, such as a unit conversion or a simulated curve. With an AI connected, each hit is compared with the captions and methods first, and contradictions in the text are checked as well.

| | Without AI | With AI |
|---|:---:|:---:|
| Checks the numbers | ✓ | ✓ |
| Reads the paper and rules out normal causes | | ✓ |
| Finds contradictions between text and data | | ✓ |
| Answers follow-up questions | | ✓ |
| False alarms | more | fewer |

## Check a whole reading list

Paste references or drop in a file from Zotero, EndNote, Web of Science, PubMed or CNKI. RawCheck finds the open-access papers and their data and by default has the AI check every one. At the end you get one report for the whole list. For long lists you can choose a quick screen first, with only the unusual papers going to the AI.

The command line can do it, too:

```powershell
rawcheck batch list.txt --wait
```

One DOI per line is enough; files exported from a reference manager work as well.

Papers checked on another computer can be packed with `rawcheck pack result.zip` and brought into your own RawCheck with `rawcheck merge result.zip`. Findings you already have are never overwritten. To let an AI run it on a Linux server, show it [`docs/server.txt`](docs/server.txt).

## Faster with a graphics card

With an NVIDIA card, the search for random numbers can run on the card, which saves time on long lists. For 17 papers searched together the processor took about 5 minutes 15 seconds and an RTX 5070 about 2.5 minutes, with exactly the same results.

1. Open "Settings, Batches and downloads" and click **Install the component**. RawCheck finds the card, downloads what it needs and tries it out; you do not have to install CUDA. On the command line: `rawcheck gpu install`.
2. From then on it is used by itself. Without a suitable card, or if something goes wrong, the processor takes over.

It takes a GTX 16, an RTX 20 or something newer with at least 4 GB of memory, driver 580 or later, and 64-bit Windows. The component is [CuPy](https://cupy.dev) with NVIDIA's libraries: a download of about 713 MB from PyPI, 1.1 GB once installed. You can delete it in the same place.

## Report a problem

RawCheck looks up who funded the paper and where the authors work, and drafts a letter from the findings you confirmed. It comes with 821 contacts of funders, universities, institutes, journals and publishers. You read the letter and send it yourself. The contacts can also be [looked up on the website](https://paperchecker805.github.io/RawCheck/channels/).

## Your data stays with you

Everything is stored on your computer, in a folder called `RawCheckData`. Only the parts the AI needs to read go to the AI service you picked.

## Run from source

Python 3.12 on 64-bit Windows:

```powershell
pip install -r requirements.txt
python -m rawcheck
```

The command line: `python -m rawcheck help`. To build, run `pip install pyinstaller` and `python packaging/build.py`; the desktop app and the command line end up in `dist/release`.

| Folder | What is in it |
|---|---|
| `rawcheck/` | The program: `papers/` finds papers and files, `ai/` runs the investigators, `engine/` checks the numbers (`card.py` does it on the graphics card), `reports/` writes letters and reports, `web/` holds the pages |
| `skills/` | The skill for AI agents |
| `demo/` | A made-up paper with its data |
| `website/` | Sources of the website, built into `docs/` |
| `packaging/` | The build script and the guides that come with the program |

## References

- [seedtrace](https://github.com/YottaLee/seedtrace): we learned from it how to check for random numbers made by Stata, SAS and Excel.
- [The ETH Zurich SRI Lab survey of ICLR 2027 submissions](https://www.sri.inf.ethz.ch/blog/iclr2027-irregularities): it showed us many ways data gets faked, such as smoothing random numbers and drawing them as a curve.
- [ai-gengtongxue](https://github.com/DEAlden/ai-gengtongxue): it turned the ETH ideas into a tool for AI agents, and we borrowed from how it does that.

<details>
<summary>How they compare with RawCheck</summary>

|  | RawCheck | seedtrace | ai-gengtongxue | ETH survey |
|---|---|---|---|---|
| Random numbers: seeds | 0–10000 and common seeds | 0–1999 and common seeds by default | 11 by default | — |
| Random numbers: software | MATLAB, NumPy, Python, R, Stata, SAS, Excel | The same, and SPSS | NumPy, Python | — |
| Random numbers that were smoothed or summed up | ✓ | ✗ | ✓ | ✓ |
| Copied and rescaled data | ✓ | ✗ | Partly | ✓ |
| Typed-in numbers, worked-back replicates | ✓ | ✗ | ✗ | — |
| Arithmetic in tables | ✓ | ✗ | ✓ | ✓ |
| Recomputes p values and confidence intervals | ✗ | ✗ | ✓ | — |
| Compares with cited papers | ✗ | ✗ | ✓ | ✓ |
| Reads scatter plots in pixel images | ✗ | ✓ | ✗ | — |
| AI reads the paper and judges | ✓ | ✗ | ✓ | ✓, then checked by people |
| Desktop window | ✓ | ✗ | ✗ | — |
| Letters to report a problem | ✓ | ✗ | ✗ | — |

“—” means that it does not apply or that the source does not say.

</details>

## License

[PolyForm Noncommercial 1.0.0](LICENSE.md): free to use, change and share for any noncommercial purpose.

