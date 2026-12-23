"""python -m rawcheck: the window. python -m rawcheck help: the command line."""
import multiprocessing, sys
if __name__ == '__main__':
    multiprocessing.freeze_support()
    if sys.argv[1:]: from rawcheck import cli; cli.run()
    else: from rawcheck import app; app.main()
