"""Render tools/video/promo.html to an mp4 with the voice-over.

usage: python make_video.py <folder with 01.mp3..07.mp3> <out.mp4>
needs: websocket-client, imageio-ffmpeg (pip), Microsoft Edge.
Frames come from headless Edge over the DevTools protocol: window.seek(t) then a screenshot.
"""
import base64, json, os, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

import imageio_ffmpeg
import websocket

HERE = Path(__file__).resolve().parent
FPS, DURATION = 30, 42.0
VO_START = [0.6, 4.3, 10.9, 17.9, 25.2, 32.1, 35.2]   # must match the SC timeline in promo.html
EDGE = next(p for p in [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"] if os.path.exists(p))


def main(vo_dir, out):
    port = 9333
    prof = tempfile.mkdtemp(prefix="kothok-edge-")
    edge = subprocess.Popen([EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--remote-debugging-port={port}",
                             f"--user-data-dir={prof}", "--allow-file-access-from-files", "--window-size=1080,1920",
                             "--force-device-scale-factor=1", (HERE / "promo.html").as_uri()])
    try:
        for _ in range(50):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json"))
                page = next(t for t in tabs if t["type"] == "page"); break
            except Exception:
                time.sleep(0.3)
        ws = websocket.create_connection(page["webSocketDebuggerUrl"], timeout=60, suppress_origin=True)
        n = [0]

        def cdp(method, **params):
            n[0] += 1; ws.send(json.dumps({"id": n[0], "method": method, "params": params}))
            while True:
                m = json.loads(ws.recv())
                if m.get("id") == n[0]:
                    return m.get("result", {})

        cdp("Emulation.setDeviceMetricsOverride", width=1080, height=1920, deviceScaleFactor=1, mobile=False)
        time.sleep(4)  # web fonts + images
        cdp("Runtime.evaluate", expression="document.fonts.ready.then(()=>1)", awaitPromise=True)

        ff = imageio_ffmpeg.get_ffmpeg_exe()
        silent = Path(tempfile.gettempdir()) / "kothok-promo-silent.mp4"
        enc = subprocess.Popen([ff, "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-i", "-",
                                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "medium", str(silent)],
                               stdin=subprocess.PIPE)
        frames = int(DURATION * FPS)
        for i in range(frames):
            cdp("Runtime.evaluate", expression=f"seek({i / FPS:.4f})")
            img = cdp("Page.captureScreenshot", format="jpeg", quality=92)["data"]
            enc.stdin.write(base64.b64decode(img))
            if i % 150 == 0:
                print(f"frame {i}/{frames}", flush=True)
        enc.stdin.close(); enc.wait()
        ws.close()
    finally:
        edge.kill()

    # voice-over: each clip delayed to its slot, mixed, light loudness pass
    clips = [Path(vo_dir) / f"{k:02d}.mp3" for k in range(1, 8)]
    args = [ff, "-y", "-loglevel", "error", "-i", str(silent)]
    for c in clips:
        args += ["-i", str(c)]
    parts = [f"[{k + 1}:a]adelay={int(VO_START[k] * 1000)}:all=1[a{k}]" for k in range(7)]
    mix = "".join(f"[a{k}]" for k in range(7)) + f"amix=inputs=7:normalize=0,apad,atrim=0:{DURATION}[aout]"
    args += ["-filter_complex", ";".join(parts) + ";" + mix, "-map", "0:v", "-map", "[aout]",
             "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-shortest", str(out)]
    subprocess.run(args, check=True)
    print("video ->", out)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
