"""Double-click this on Windows to open the launcher without a console window. Same as: python f4m.py"""

import os
import sys

os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.getcwd())

try:
    from f4msetup import gui
    sys.exit(gui.run())
except Exception:                                   # no console to show a traceback in: put it in a box
    import traceback
    try:
        from tkinter import messagebox
        messagebox.showerror("Fallout 4 Co-op Launcher", traceback.format_exc())
    except Exception:
        pass
    sys.exit(1)
