#!/usr/bin/env python3.13
import sys
import os

# Allow imports from project root
sys.path.insert(0, os.path.dirname(__file__))

from ui.main_window import MainWindow

if __name__ == "__main__":
    app = MainWindow()
    app.mainloop()
