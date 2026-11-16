# Uses Keynote (macOS) to turn a .pptx into .key, PDF, and per-slide PNGs for checking.
# Never clicks Keynote dialogs; if an import alert appears, it reports it for the user to close.
import argparse
import os
import shutil
import subprocess
import sys


def osa(script, timeout=420):
    r = subprocess.run(["osascript", "-"], input=script, capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout + r.stderr).strip()


def keynote_installed():
    # Keynote may be named "Keynote" or "Keynote Creator Studio"; the app id is what matters.
    code, out = osa('id of application "Keynote"', timeout=30)
    return code == 0 and "com.apple.Keynote" in out


def export(pptx, key=None, pdf=None, png=None):
    pptx = os.path.abspath(pptx)
    if png:
        shutil.rmtree(png, ignore_errors=True)
    steps = []
    if key:
        steps.append(f'save d in POSIX file "{os.path.abspath(key)}"')
    if pdf:
        steps.append(f'export d to POSIX file "{os.path.abspath(pdf)}" as PDF')
    if png:
        steps.append(f'export d to POSIX file "{os.path.abspath(png)}" as slide images '
                     'with properties {image format:PNG}')
    body = "\n    ".join(steps)
    script = f'''tell application "Keynote"
  with timeout of 120 seconds
    set d to open POSIX file "{pptx}"
  end timeout
  delay 2
  with timeout of 300 seconds
    {body}
  end timeout
  close d saving no
end tell
return "ok"'''
    return osa(script)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Convert a .pptx with Keynote.")
    ap.add_argument("pptx")
    ap.add_argument("--key", help="save a Keynote file here")
    ap.add_argument("--pdf", help="export a PDF here")
    ap.add_argument("--png", help="export one PNG per slide into this folder")
    a = ap.parse_args()
    if sys.platform != "darwin" or not keynote_installed():
        print("Keynote is not installed; .key and Keynote previews are unavailable.")
        sys.exit(3)
    code, out = export(a.pptx, a.key, a.pdf, a.png)
    if code or "ok" not in out:
        print("Keynote could not convert the file. If an alert is open in Keynote, read it, ask the")
        print("user to close it, fix the cause, and rebuild. Details:", out)
        sys.exit(1)
    print("exported:", ", ".join(p for p in (a.key, a.pdf, a.png) if p))
