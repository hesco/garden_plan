"""On the desktop, the app's code and garden's package come from the checkout; on the phone Briefcase installs them."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for folder in (os.path.join(HERE, "..", "src"), os.path.join(HERE, "..", "..")):
    if os.path.isdir(folder) and folder not in sys.path:
        sys.path.insert(0, os.path.abspath(folder))
