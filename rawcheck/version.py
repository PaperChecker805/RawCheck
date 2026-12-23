"""The version number, in one place. The page, the program file and the takeover of older copies all read it here.

    python rawcheck/version.py            show it
    python rawcheck/version.py 0.9.0      start version 0.9.0: writes it here and heads the "Unreleased" part of CHANGELOG.md with it

MAJOR.MINOR.PATCH: PATCH for fixes, MINOR for new functions, MAJOR when older data can no longer be used."""
import os, re, sys, time

VERSION = '1.0.0'
HOME = 'https://github.com/PaperChecker805/RawCheck'
TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))                     # the folder of the repository; the program itself does not need it


def key(v):
    """'0.10' -> (0, 10, 0), so that versions can be compared."""
    n = [int(x) for x in re.findall(r'\d+', str(v))[:3]]; return tuple(n + [0] * (3 - len(n)))


def notes(v=VERSION):
    """What CHANGELOG.md says about a version, or ''."""
    s = open(os.path.join(TOP, 'CHANGELOG.md'), encoding='utf-8').read(); m = re.search(rf'^## {re.escape(v)}\b[^\n]*\n(.*?)(?=^## |\Z)', s, re.M | re.S); return m[1].strip() if m else ''


def relink(p, v):
    """Download links and file names carry the version."""
    s = open(p, encoding='utf-8').read(); s = re.sub(r'(releases/download/)v\d+\.\d+\.\d+/', rf'\1v{v}/', s); s = re.sub(r'(RawCheck-(?:cli-)?)\d+\.\d+\.\d+(\.exe|\.zip)', rf'\g<1>{v}\2', s); open(p, 'w', encoding='utf-8', newline='\n').write(s)


def bump(v):
    if not re.fullmatch(r'\d+\.\d+\.\d+', v) or key(v) <= key(VERSION): sys.exit(f'{v} has to look like 1.2.3 and be higher than {VERSION}')
    p = os.path.join(TOP, 'CHANGELOG.md'); s = open(p, encoding='utf-8').read(); m = re.search(r'^## Unreleased\s*\n(.*?)(?=^## )', s, re.M | re.S)
    if not m or not m[1].strip(): sys.exit('Write what is new under "## Unreleased" in CHANGELOG.md first')
    open(p, 'w', encoding='utf-8', newline='\n').write(s[:m.start()] + f'## Unreleased\n\n## {v} - {time.strftime("%Y-%m-%d")}\n\n{m[1].strip()}\n\n' + s[m.end():])
    p = os.path.abspath(__file__); s = open(p, encoding='utf-8').read(); open(p, 'w', encoding='utf-8', newline='\n').write(s.replace(f"VERSION = '{VERSION}'", f"VERSION = '{v}'", 1)); [relink(os.path.join(TOP, f), v) for f in ('README.md', 'README.en.md', os.path.join('website', 'template.html'))]; print(f'{VERSION} -> {v}. Next: website/build.py, then packaging/build.py')


if __name__ == '__main__': bump(sys.argv[1]) if len(sys.argv) > 1 else print(VERSION)
