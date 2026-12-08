"""Builds the narrated BillBook guide video: docs/video/BillBook_guide.mp4 (+ .srt subtitles).

Each cue below is one spoken sentence: a picture (real screenshot or a drawn step), an optional
highlight box, the subtitle text and, when it should be read differently, what the voice says.

Needs: Windows (its built-in "Microsoft Heera" English (India) voice, or any English voice),
Microsoft Edge (to draw the slides) and ffmpeg:  pip install imageio-ffmpeg
Run from the project folder:  python tools/video/make_video.py
"""

import json
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
OUT = ROOT / "docs" / "video"
REPO = "github.com/neha24-code/billingApp"

# picture: "title", "features", "github", "python", "unzip", "build", "desktop", or img:<file in docs/img>
# hl: highlight box [left, top, width, height] in % of the picture
CUES = [
    ("Welcome", "title", None, "Welcome to BillBook, a simple GST billing app for Windows.", None),
    ("Welcome", "title", None, "In a few minutes you will install it from GitHub, add a desktop icon, "
     "and make your first invoice.", None),
    ("What it does", "features", None, "BillBook makes GST invoices, tracks payments, and keeps your "
     "customers, items and expenses in one place.", None),
    ("What it does", "features", None, "It works offline, and all your data stays on your own computer.", None),

    ("Step 1 · Download", "github", None, f"Step 1. Open the billing app page on GitHub: {REPO}",
     "Step 1. Open the billing app page on GitHub, at github dot com, slash neha 24 code, slash billing app."),
    ("Step 1 · Download", "github", None, "Click the green Code button, then click Download ZIP.", None),

    ("Step 2 · Python", "python", None, "Step 2. If you don't have Python, download it from python.org "
     "and run the installer.", "Step 2. If you don't have Python, download it from python dot org, "
     "and run the installer."),
    ("Step 2 · Python", "python", None, "Important: tick “Add python.exe to PATH”, then click Install Now.",
     "Important: tick, Add python dot exe to PATH. Then click Install Now."),

    ("Step 3 · Unzip", "unzip", None, "Step 3. In your Downloads folder, right-click the ZIP file and "
     "choose Extract All.", None),
    ("Step 3 · Unzip", "unzip", None, "Extract it into your Documents folder, so it stays in one place.", None),

    ("Step 4 · Build", "build", None, "Step 4. Open the extracted folder and double-click build_exe.bat.",
     "Step 4. Open the extracted folder, and double-click build exe."),
    ("Step 4 · Build", "build", None, "A black window works for a minute or two. When it says Done, close it.", None),
    ("Step 4 · Build", "build", None, "If Windows says it protected your PC, click More info, then Run anyway.", None),

    ("Step 5 · Desktop icon", "desktop", None, "Step 5. Double-click create_shortcut.bat. A BillBook icon "
     "appears on your desktop and in the Start menu.", "Step 5. Double-click create shortcut. "
     "A BillBook icon appears on your desktop, and in the Start menu."),
    ("Step 5 · Desktop icon", "desktop", None, "From now on, just double-click the icon to open BillBook.", None),

    ("Step 6 · Your business", "img:settings.png", [0.8, 51.6, 15.3, 6.6],
     "Step 6. When BillBook opens for the first time, click Settings.", None),
    ("Step 6 · Your business", "img:settings.png", [19.6, 19.6, 59, 24.4],
     "Enter your business name, GSTIN and state. The state decides CGST + SGST or IGST on each bill.",
     "Enter your business name, G S T I N, and state. The state decides whether bills charge "
     "C G S T and S G S T, or I G S T."),
    ("Step 6 · Your business", "img:settings.png", [86.4, 4.2, 11.8, 5.8],
     "Add your invoice prefix, bank details and terms, then click Save settings.", None),

    ("Items", "img:items.png", [71.4, 13.4, 26.4, 52],
     "Under Items, add what you sell once, with its HSN code, rate and GST %.",
     "Under Items, add what you sell, once, with its H S N code, rate, and G S T percent."),

    ("Make a bill", "img:new_invoice.png", [0.8, 17.9, 15.3, 6.6],
     "To make a bill, press Ctrl+N or click New invoice.", "To make a bill, press Control N, or click New invoice."),
    ("Make a bill", "img:new_invoice.png", [45.4, 12.6, 25, 6.8],
     "Pick the customer. Their GSTIN, phone and address fill in by themselves.",
     "Pick the customer. Their G S T I N, phone and address fill in by themselves."),
    ("Make a bill", "img:new_invoice.png", [18.6, 43, 53.6, 9.8],
     "Pick an item, enter the quantity and click Add line. Repeat for each item.", None),
    ("Make a bill", "img:new_invoice.png", [73.5, 2.5, 24.4, 35.4],
     "The bill summary shows the tax and the total as you type.", None),
    ("Make a bill", "img:new_invoice.png", [73.5, 58.4, 24.4, 6.4],
     "Click Save and print. A PDF copy of every saved bill is also kept for you.", None),
    ("The invoice", "img:printed_invoice.png", None,
     "This is the A4 tax invoice your customer receives.", None),

    ("Invoices", "img:invoices.png", [18.6, 28.2, 79.2, 55.4],
     "The Invoices screen lists every bill, with what has been received and what is still due.", None),
    ("Invoices", "img:invoices.png", [43, 90.8, 13.2, 6],
     "When a customer pays, select the bill and click Record payment.", None),
    ("Invoices", "img:invoices.png", [65.4, 90.8, 13, 6],
     "Use PDF or Excel to download a single bill.", None),
    ("Invoices", "img:invoices.png", [40.6, 21.5, 34, 5.6],
     "Export Excel and All as PDFs download every bill in the list, for example for your accountant.", None),

    ("Dashboard", "img:dashboard.png", [18.4, 13, 79.6, 15.4],
     "The Dashboard shows this month's sales, money received, expenses, and who still owes you.", None),
    ("Back up", "img:settings.png", [80.6, 36, 17.4, 34],
     "Back up every week: in Settings, click Back up now and keep the copy on a USB drive or cloud folder.", None),
    ("Done", "title", None, "That's it! For more help, open the user manual in the docs folder. Happy billing!",
     "That's it! For more help, open the user manual in the docs folder. Happy billing!"),
]

PAUSE = 0.45  # seconds of quiet after each sentence


def find_edge():
    for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"):
        if Path(p).is_file():
            return p
    sys.exit("Microsoft Edge is needed to draw the slides.")


def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        found = shutil.which("ffmpeg")
        if found:
            return found
    sys.exit("ffmpeg is needed:  pip install imageio-ffmpeg")


TTS_PS = r"""
param([string]$jobs)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.DataReader, Windows.Storage.Streams, ContentType = WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Wait-Op($op, [Type]$t) { $task = $asTask.MakeGenericMethod($t).Invoke($null, @($op)); $task.Wait(-1) | Out-Null; $task.Result }
$synth = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
$all = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices
$v = $all | Where-Object { $_.DisplayName -like '*Heera*' } | Select-Object -First 1
if (-not $v) { $v = $all | Where-Object { $_.Language -like 'en-*' } | Select-Object -First 1 }
$synth.Voice = $v
$synth.Options.SpeakingRate = 0.95
foreach ($j in (Get-Content -Raw -Encoding UTF8 $jobs | ConvertFrom-Json)) {
  $stream = Wait-Op ($synth.SynthesizeTextToStreamAsync($j.text)) ([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])
  $reader = New-Object Windows.Storage.Streams.DataReader($stream.GetInputStreamAt(0))
  $n = Wait-Op ($reader.LoadAsync([uint32]$stream.Size)) ([uint32])
  $bytes = New-Object byte[] $n; $reader.ReadBytes($bytes); [IO.File]::WriteAllBytes($j.path, $bytes)
}
Write-Output ("voice: " + $v.DisplayName)
"""


def srt_time(t):
    ms = round(t * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode:
        sys.exit(f"Failed: {cmd[0]}\n{r.stderr[-2000:]}")
    return r.stdout


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    ff, edge = ffmpeg_exe(), find_edge()
    with tempfile.TemporaryDirectory(prefix="bbvideo_") as tmp:
        tmp = Path(tmp)
        # 1. slides: one PNG per cue, drawn by Edge from slides.html
        cues_js = [dict(chip=c[0], pic=c[1], hl=c[2], sub=c[3], n=i + 1, total=len(CUES))
                   for i, c in enumerate(CUES)]
        (HERE / "cues.js").write_text("window.CUES = " + json.dumps(cues_js, ensure_ascii=False) + ";\n",
                                      encoding="utf-8")
        for i in range(len(CUES)):
            png = tmp / f"s{i:02d}.png"
            run([edge, "--headless", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                 f"--user-data-dir={tmp / 'edge'}", "--window-size=1920,1080", "--virtual-time-budget=3000",
                 f"--screenshot={png}", (HERE / "slides.html").as_uri() + f"?i={i}"])
            print(f"slide {i + 1}/{len(CUES)}", end="\r")
        shutil.copyfile(tmp / "s00.png", OUT / "poster.png")  # cover picture for the manual
        # 2. voice: one WAV per cue
        jobs = [dict(text=c[4] or c[3], path=str(tmp / f"a{i:02d}.wav")) for i, c in enumerate(CUES)]
        (tmp / "jobs.json").write_text(json.dumps(jobs), encoding="utf-8")
        (tmp / "tts.ps1").write_text(TTS_PS, encoding="utf-8-sig")
        print("\n" + run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                          str(tmp / "tts.ps1"), str(tmp / "jobs.json")]).strip())
        # 3. one video segment per cue, then join them
        t, srt, lst = 0.0, [], []
        for i, c in enumerate(CUES):
            with wave.open(str(tmp / f"a{i:02d}.wav")) as w:
                speech = w.getnframes() / w.getframerate()
            dur = round(speech + PAUSE + (1.0 if i == 0 else 0), 2)
            seg = tmp / f"v{i:02d}.mp4"
            run([ff, "-y", "-loop", "1", "-framerate", "25", "-i", str(tmp / f"s{i:02d}.png"),
                 "-i", str(tmp / f"a{i:02d}.wav"), "-af", f"adelay={1000 if i == 0 else 0}:all=1,apad",
                 "-t", str(dur), "-c:v", "libx264", "-tune", "stillimage", "-preset", "medium", "-crf", "24",
                 "-pix_fmt", "yuv420p", "-r", "25", "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
                 str(seg)])
            start = t + (1.0 if i == 0 else 0)
            srt.append(f"{i + 1}\n{srt_time(start)} --> {srt_time(start + speech + 0.2)}\n{c[3]}\n")
            lst.append(f"file '{seg.as_posix()}'")
            t += dur
            print(f"segment {i + 1}/{len(CUES)}", end="\r")
        (tmp / "list.txt").write_text("\n".join(lst), encoding="utf-8")
        srt_path = OUT / "BillBook_guide.srt"
        srt_path.write_text("\n".join(srt), encoding="utf-8")
        final = OUT / "BillBook_guide.mp4"
        run([ff, "-y", "-f", "concat", "-safe", "0", "-i", str(tmp / "list.txt"), "-i", str(srt_path),
             "-map", "0", "-map", "1", "-c", "copy", "-c:s", "mov_text", "-metadata:s:s:0", "language=eng",
             "-movflags", "+faststart", str(final)])
    print(f"\nDone: {final}  ({t / 60:.1f} min, {final.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
