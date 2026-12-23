"""RawCheck: check whether the data in a paper adds up.

    app.py       the window: a local web page and its server          cli.py     the command line
    store.py     papers, findings and settings on disk                folders.py where everything is kept
    papers/      finding, downloading and sorting the files of a paper
    ai/          the queue, the investigators, what they are told and the tools they use
    reports/     letters, reports, counts, and the directory of contacts
    engine/      the checks themselves: reading tables and figures, random numbers, copies. Runs in a process of its own and imports nothing from the rest
    web/         the pages"""
import os, sys
ROOT = os.path.dirname(os.path.abspath(__file__))
if os.path.join(ROOT, 'engine') not in sys.path: sys.path.insert(0, os.path.join(ROOT, 'engine'))              # engine files, lang.py among them, are imported by their plain names
