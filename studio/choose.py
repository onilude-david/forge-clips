"""Open this computer's own file picker and print what was chosen. The studio runs this; a web page cannot see file paths."""
import subprocess
import sys

KINDS = {"video": ("Choose the message", "Video", "mp4 mov mkv m4v avi mts m2ts webm"),
         "crowd": ("Choose a video of the congregation", "Video", "mp4 mov mkv m4v webm"),
         "logo": ("Choose the church's logo", "Picture", "png webp"),
         "flyer": ("Choose this week's flyer", "Picture", "jpg jpeg png webp")}


def mac(title, kinds):
    """What to ask a Mac. Its own picker, so nothing extra has to be installed."""
    types = ", ".join(f'"{k}"' for k in kinds.split())
    return ["osascript", "-e", "activate", "-e", f'POSIX path of (choose file with prompt "{title}" of type {{{types}}})']


def windows(title, what, kinds):
    import tkinter
    from tkinter import filedialog
    root = tkinter.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    return filedialog.askopenfilename(parent=root, title=title, filetypes=[(what, " ".join("*." + k for k in kinds.split()))])


if __name__ == "__main__":
    title, what, kinds = KINDS[sys.argv[1]]
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.platform == "darwin":                                 # nothing is printed when the person presses Cancel
        print(subprocess.run(mac(title, kinds), capture_output=True, text=True, encoding="utf-8").stdout.rstrip("\n"), end="")
    else:
        print(windows(title, what, kinds), end="")
