"""Descriptions of the investigator's tools."""
S_ = lambda **p: dict(type='object', properties=p, additionalProperties=False); T_ = lambda d: dict(type='string', description=d); I_ = lambda d: dict(type='integer', description=d); L_ = lambda d: dict(type='array', items=dict(type='string'), description=d)
def tool(name, desc, need=(), **p): return dict(name=name, description=desc, input_schema=dict(S_(**p), required=list(need)))
TOOLS = [
 tool('overview', '列出这篇论文的所有文件、数据表（编号 S1、S2…）、PDF 里读出的曲线、图注目录，以及没读成的文件。开始时先用它。表很多时用 page 翻页。', page=I_('第几页，从 1 开始，默认 1')),
 tool('auto_check', '看基础检查的结果。程序已经把全部数据查过一遍：种子随机数、整段复制、乘系数或加常数、倒推的重复测量、手打痕迹、论文表格里的算术，还会列出用了随机数的画图脚本。每条都有证据编号。它只看数字、不懂论文，里面有不少是正常情况，要逐条去核实。', kind=T_('只看某一类：随机数、复制、乘系数、倒推数据、手打痕迹、表格算术、脚本。不填就看全部')),
 tool('search_paper', '在论文、补充材料、Word 文件和脚本的文字里搜索，返回所在页码和前后文。用来找图注、实验方法、数据处理说明。', ['query'], query=T_('要找的词，例如 "Fig. 3d"、"simulat"、"noise"。可以用 | 分开多个词'), limit=I_('最多返回几处，默认 6')),
 tool('read_page', '读 PDF 某一页的全部文字，也能读 Word 文件（W1…）和脚本（C1…）的某一段。', ['pdf', 'page'], pdf=T_('文件编号，如 P1、W1、C1'), page=I_('页码，从 1 开始；Word 和脚本是第几段')),
 tool('look_at_page', '看 PDF 某一页的样子（图片）。用来核对发表的图和源数据是否一致。整页图里的小字看不清：核对图例、坐标轴、误差线、小图里的数字之前，先用 region 把那一块放大，会按高清晰度重新画。', ['pdf', 'page'], pdf=T_('PDF 编号，如 P1'), page=I_('页码，从 1 开始'), region=T_('要放大的区域，不填就是整页。可以写“左上”“右下”“上半”“中间”，或者左、上、右、下四个百分比，如 "50,0,100,40" 是右边一半、从顶到 40% 高')),
 tool('read_table', '读数据表里的一块，像看 Excel 一样，带列字母和行号。PDF 和 Word 里的表格也用它读，编号是 T1、T2…。', ['sheet'], sheet=T_('表编号，如 S3；PDF 里印的表格如 T1'), rows=T_('行范围，如 "1:30"，默认前 25 行，一次最多 120 行'), columns=T_('列范围，如 "A:H" 或 "B,D,F"，默认前 14 列')),
 tool('describe_columns', '统计列或曲线的基本情况：个数、范围、平均值、标准差、小数位数、末位数字分布、不同值的个数、是否平滑。', ['columns'], columns=L_('列地址，如 ["S3!B", "S3!D4:D104", "S9!#2"（# 开头的是 PDF 曲线，S9!#2:5:20 是它的第 5 到 20 点）]')),
 tool('compare', '比较两列：有多少个数完全相同、最长连续相同的一段（会自动找错位）、是不是一列乘系数再加常数、相关系数。', ['a', 'b'], a=T_('第一列地址，如 S3!B 或 S3!B10:B90；PDF 曲线写成 S8!#1（第 1 条）或 S8!#1:5:90'), b=T_('第二列地址')),
 tool('find_random', '把列或曲线和常用软件（MATLAB、NumPy、Python、R 等）的种子随机数比对，能指出是哪个种子、从第几个数开始。基础检查已经查过全部整列；想查某一段、两列之差、或去掉平均值后的残差时用它。', ['columns'], columns=L_('列地址'), minus=T_('可选：先减去这一列（或这几列的平均，用逗号分开）再比对。一次给出几条重复的曲线时，程序会自己两两相减再比')),
 tool('calculate', '用公式算数。可用 + - * / ** 比较运算，以及 mean, std, median, min, max, sum, abs, sqrt, log, log10, exp, diff, round, corr, count, sort, unique, where。例如用灵敏度和精确率重算 F1，再和表里的值相减。', ['formula'], formula=T_('公式，如 "max(abs(2*p*r/(p+r) - f))"'), variables=dict(type='object', description='变量名对应的列地址或数值列表，如 {"p": "S2!B3:B20", "r": [0.9, 0.8]}', additionalProperties=True)),
 tool('record_finding', '记一条结论。必须附上工具给出的证据编号，没有证据会被退回。同一件事只记一条。', ['title', 'level', 'what', 'where', 'evidence', 'paper_says', 'other_explanation'],
      title=T_('一句话说清异常，30 字以内，如 “24.7 mW 的电流正好是 15.3 mW 的 1.15 倍”'), level=dict(type='string', enum=['一级', '二级', '三级'], description='一级：对照过图注和方法仍解释不通。二级：异常明确，但可能是贴错、导出或没写明的处理。三级：笔误或影响很小'),
      what=T_('异常是什么，写清楚具体的数、行号和例子'), where=T_('哪个文件、哪张表、哪些单元格；PDF 写页码和图号'), evidence=L_('证据编号，如 ["E3", "E7"]'), paper_says=T_('论文对这组数据是怎么说的，尽量引用原文；没找到就写没找到'), other_explanation=T_('有没有正常的解释，为什么成立或不成立'), affects=T_('影响论文的哪一句结论'), ask_author=T_('需要作者提供什么')),
 tool('finish', '查完了，写总结。没有发现问题也要用它结束。', ['summary', 'verdict'], verdict=dict(type='string', enum=['有疑点', '没有发现问题', '数据不够，查不了'], description='总的结果'), summary=T_('给用户看的总结：查了什么，发现什么，哪些没能查。5 句以内')),
]
