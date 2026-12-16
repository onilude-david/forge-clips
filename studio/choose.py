"""Open this computer's own file picker and print what was chosen. The studio runs this; a web page cannot see file paths."""
import sys
import tkinter
from tkinter import filedialog

KINDS = {"video": ("Choose the message", [("Video", "*.mp4 *.mov *.mkv *.m4v *.avi *.mts *.m2ts *.webm")]),
         "crowd": ("Choose a video of the congregation", [("Video", "*.mp4 *.mov *.mkv *.m4v *.webm")]),
         "flyer": ("Choose this week's flyer", [("Picture", "*.jpg *.jpeg *.png *.webp")])}

title, types = KINDS[sys.argv[1]]
root = tkinter.Tk()
root.withdraw()
root.attributes("-topmost", True)
sys.stdout.reconfigure(encoding="utf-8")
print(filedialog.askopenfilename(parent=root, title=title, filetypes=types), end="")
