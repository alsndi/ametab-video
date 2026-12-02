"""screen-zoom — a screen recording on top, your face below, and a smooth zoom onto the part that matters.

  python screenzoom.py plan.json              -> renders plan["out"]
  python screenzoom.py plan.json --still 6.7  -> one PNG frame (screenzoom_still.png) to check the layout

plan.json (times are seconds in the BASE reel; source rects are pixels of the SCREEN recording):
{
  "base": "reel.mp4", "screen": "screen.mp4", "out": "reel_screen.mp4",
  "bg": "#1A0F2E", "accent": "#FFD23F", "ink": "#1A0F2E",
  "box": {"x": 40, "y": 205, "w": 1000, "h": 562, "r": 26},
  "card_top": 900, "face_top": 0.2,
  "clips": [
    {"at": 2.52, "until": 7.39,
     "src": [[0.3, 2.77], [4.6, 7.9]],
     "zooms": [{"at": 4.55, "dur": 0.6, "rect": [960, 775, 480, 270]}],
     "chip": {"text": "Claude", "at": 4.57}}
  ],
  "sfx": "auto"
}
- src: pieces of the screen recording, played back to back and sped up/slowed down together to fill at..until.
  A piece may carry its own output length: [from, to, out_seconds].
- zooms: each one moves the view to rect (x, y, w, h) over dur seconds. rect "full" goes back to the whole screen.
  Keep rect at the box ratio (1000x562 ~ 16:9) so nothing is stretched.
- sfx: "auto" = a whoosh from the user's sound library at every clip start and every zoom; a list of
  {"role": "whoosh", "at": 4.55, "vol": 0.35} or {"file": "x.wav", "at": ...}; false = none.
"""
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:
        pass
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "motion-edit", "scripts"))
W, H, FPS = 1080, 1920, 30


def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height:format=duration", "-of", "json", path],
                         capture_output=True, text=True, check=True).stdout
    d = json.loads(out)
    s = d["streams"][0]
    return s["width"], s["height"], float(d["format"]["duration"])


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


class ScreenClip:
    """Decodes the retimed screen pieces of one clip as a sequential stream of frames."""

    def __init__(self, path, clip, sw, sh):
        self.sw, self.sh, self.n = sw, sh, 0
        span = clip["until"] - clip["at"]
        pieces = [list(p) for p in clip["src"]]
        fixed = sum(p[2] for p in pieces if len(p) > 2)
        free = sum(p[1] - p[0] for p in pieces if len(p) <= 2)
        left = max(0.05, span - fixed)
        parts = []
        for i, p in enumerate(pieces):
            out_len = p[2] if len(p) > 2 else (p[1] - p[0]) * left / max(free, 1e-6)
            k = out_len / (p[1] - p[0])
            parts.append(f"[0:v]trim={p[0]}:{p[1]},setpts=(PTS-STARTPTS)*{k:.6f}[p{i}]")
        graph = ";".join(parts) + ";" + "".join(f"[p{i}]" for i in range(len(pieces))) + \
            f"concat=n={len(pieces)}:v=1,fps={FPS},format=rgb24[v]"
        self.proc = subprocess.Popen(["ffmpeg", "-v", "error", "-i", path, "-filter_complex", graph, "-map", "[v]",
                                      "-f", "rawvideo", "-"], stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL)
        self.last = None

    def next(self):
        buf = self.proc.stdout.read(self.sw * self.sh * 3)
        if len(buf) == self.sw * self.sh * 3:
            self.last = Image.frombuffer("RGB", (self.sw, self.sh), buf)
        return self.last  # holds the last frame if the pieces run out early

    def close(self):
        self.proc.stdout.close()
        self.proc.kill()  # the pieces may be longer than the clip; stop the decoder
        self.proc.wait()


def view_rect(clip, t, sw, sh):
    full = [0, 0, sw, sh]
    cur = full
    for z in clip.get("zooms", []):
        tgt = full if z["rect"] == "full" else z["rect"]
        if t <= z["at"]:
            break
        k = ease((t - z["at"]) / max(z.get("dur", 0.6), 1e-3))
        cur = [a + (b - a) * k for a, b in zip(cur, tgt)]
    return cur


def rounded_mask(w, h, r):
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], r, fill=255)
    return m


def make_static(plan):
    """Layers that never change inside a clip: shadow under the box, the box mask, the border."""
    b = plan["box"]
    pad = 60
    sh = Image.new("RGBA", (b["w"] + 2 * pad, b["h"] + 2 * pad), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([pad, pad + 14, pad + b["w"], pad + b["h"] + 14], b["r"], fill=(0, 0, 0, 120))
    sh = sh.filter(ImageFilter.GaussianBlur(20))
    border = Image.new("RGBA", (b["w"], b["h"]), (0, 0, 0, 0))
    ImageDraw.Draw(border).rounded_rectangle([2, 2, b["w"] - 3, b["h"] - 3], b["r"], outline=hexrgb(plan["accent"]), width=5)
    return {"shadow": sh, "pad": pad, "mask": rounded_mask(b["w"], b["h"], b["r"]), "border": border}


def draw_chip(canvas, plan, clip, t):
    c = clip.get("chip")
    if not c or t < c["at"] or t > c.get("until", clip["until"]):
        return
    if any("؀" <= ch <= "ۿ" for ch in c["text"]):
        return  # Arabic needs shaping that PIL here lacks; keep chips to app names (Claude, CapCut, ChatGPT)
    k = ease((t - c["at"]) / 0.25)
    font = ImageFont.truetype(plan.get("font", os.path.join(ROOT, "fonts", "Alexandria-Variable.ttf")), 52)
    try:
        font.set_variation_by_name("Black")
    except Exception:
        pass
    star = c.get("star", True)
    ink = hexrgb(plan.get("ink", "#1A0F2E"))
    tw = font.getbbox(c["text"])[2]
    sw = 50 if star else 0  # a drawn sparkle; the fonts here have no ✦ glyph
    w, h = tw + sw + 80, 88
    chip = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(chip)
    d.rounded_rectangle([0, 0, w - 1, h - 1], h // 2, fill=hexrgb(plan["accent"]))
    if star:
        cx, cy, R, r = 40 + 16, h / 2, 17, 5
        d.polygon([(cx, cy - R), (cx + r, cy - r), (cx + R, cy), (cx + r, cy + r),
                   (cx, cy + R), (cx - r, cy + r), (cx - R, cy), (cx - r, cy - r)], fill=ink)
    d.text((40 + sw + tw / 2, h / 2 + 2), c["text"], font=font, fill=ink, anchor="mm")
    s = 0.92 + 0.08 * k
    chip = chip.resize((max(1, int(w * s)), max(1, int(h * s))), Image.LANCZOS)
    chip.putalpha(chip.getchannel("A").point(lambda a: int(a * k)))
    b = plan["box"]
    canvas.alpha_composite(chip, (int(W / 2 - chip.width / 2), int(b["y"] - chip.height / 2)))


def compose(plan, st, base_img, screen_img, clip, t):
    b = plan["box"]
    canvas = Image.new("RGBA", (W, H), hexrgb(plan["bg"]) + (255,))
    ct = plan.get("card_top", 900)
    y0 = int(plan.get("face_top", 0.2) * H)
    y0 = max(0, min(y0, H - (H - ct)))
    canvas.paste(base_img.crop((0, y0, W, y0 + H - ct)), (0, ct))
    canvas.alpha_composite(st["shadow"], (b["x"] - st["pad"], b["y"] - st["pad"]))
    if screen_img is not None:
        vx, vy, vw, vh = view_rect(clip, t, screen_img.width, screen_img.height)
        view = screen_img.crop((int(vx), int(vy), int(vx + vw), int(vy + vh))).resize((b["w"], b["h"]), Image.LANCZOS)
        canvas.paste(view, (b["x"], b["y"]), st["mask"])
    canvas.alpha_composite(st["border"], (b["x"], b["y"]))
    draw_chip(canvas, plan, clip, t)
    return canvas.convert("RGB")


def sfx_events(plan):
    mode = plan.get("sfx", "auto")
    if not mode:
        return []
    if mode == "auto":
        ev = []
        for c in plan["clips"]:
            ev.append({"role": "whoosh", "at": max(0.0, c["at"] - 0.05), "vol": 0.35})
            ev += [{"role": "whoosh", "at": z["at"], "vol": 0.3} for z in c.get("zooms", [])]
        mode = ev
    out = []
    for i, e in enumerate(mode):
        path = e.get("file")
        if not path:
            try:
                import sfx_index
                picked = sfx_index.pick(e.get("role", "whoosh"), 1, f"screenzoom{i}", plan.get("sfx_index", sfx_index.DEFAULT_INDEX))
                path = picked[0] if picked else None
            except Exception as err:  # no library yet -> silent, but say so
                print(f"sfx skipped ({err}); build the index with motion-edit/scripts/sfx_index.py build <folder>")
                return []
        if path:
            out.append((path, e["at"], e.get("vol", 0.35)))
    return out


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    plan_path = os.path.abspath(sys.argv[1])
    plan = json.load(open(plan_path, encoding="utf-8"))
    rel = lambda p: p if os.path.isabs(p) else os.path.join(os.path.dirname(plan_path), p)
    base, screen = rel(plan["base"]), rel(plan["screen"])
    bw, bh, dur = probe(base)
    if (bw, bh) != (W, H):
        sys.exit(f"base must be 1080x1920, got {bw}x{bh}")
    sw, sh, _ = probe(screen)
    plan.setdefault("box", {"x": 40, "y": 205, "w": 1000, "h": 562, "r": 26})
    plan.setdefault("accent", "#FFD23F")
    plan.setdefault("bg", "#1A0F2E")
    clips = sorted(plan["clips"], key=lambda c: c["at"])
    st = make_static(plan)

    if "--still" in sys.argv:
        t = float(sys.argv[sys.argv.index("--still") + 1])
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", base, "-frames:v", "1", "-f", "rawvideo",
                              "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
        base_img = Image.frombuffer("RGB", (W, H), raw)
        clip = next((c for c in clips if c["at"] <= t < c["until"]), None)
        if clip is None:
            base_img.save(rel("screenzoom_still.png"))
            print(f"{t}s is outside every clip -> plain base frame")
            return
        sc = ScreenClip(screen, clip, sw, sh)
        img = None
        for _ in range(int((t - clip["at"]) * FPS) + 1):
            img = sc.next()
        sc.close()
        compose(plan, st, base_img, img, clip, t).save(rel("screenzoom_still.png"))
        print("-> " + rel("screenzoom_still.png"))
        return

    out = rel(plan.get("out", "screenzoom.mp4"))
    silent = out + ".video.mp4"
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", base, "-vf", f"fps={FPS}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                           stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                            "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", silent],
                           stdin=subprocess.PIPE)
    n, active, sc = 0, None, None
    while True:
        buf = dec.stdout.read(W * H * 3)
        if len(buf) < W * H * 3:
            break
        t = n / FPS
        clip = next((c for c in clips if c["at"] <= t < c["until"]), None)
        if clip is not active:
            if sc:
                sc.close()
            sc = ScreenClip(screen, clip, sw, sh) if clip else None
            active = clip
        if clip:
            frame = compose(plan, st, Image.frombuffer("RGB", (W, H), buf), sc.next(), clip, t)
            enc.stdin.write(frame.tobytes())
        else:
            enc.stdin.write(buf)
        n += 1
    if sc:
        sc.close()
    dec.wait()
    enc.stdin.close()
    enc.wait()

    sfx = sfx_events(plan)
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", silent, "-i", base]
    for p, _, _ in sfx:
        cmd += ["-i", p]
    if sfx:
        chains = [f"[{i + 2}:a]adelay={int(at * 1000)}|{int(at * 1000)},volume={vol}[s{i}]" for i, (_, at, vol) in enumerate(sfx)]
        mix = "[1:a]" + "".join(f"[s{i}]" for i in range(len(sfx))) + f"amix=inputs={len(sfx) + 1}:duration=first:normalize=0," \
            "aresample=192000,alimiter=limit=0.66:level=false,aresample=48000[a]"  # whooshes must not clip the mix
        cmd += ["-filter_complex", ";".join(chains + [mix]), "-map", "0:v", "-map", "[a]"]
    else:
        cmd += ["-map", "0:v", "-map", "1:a?"]
    cmd += ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", out]
    subprocess.run(cmd, check=True)
    os.remove(silent)
    print(f"done: {len(clips)} screen clip(s), {len(sfx)} sound(s), {n / FPS:.1f}s -> {out}")


if __name__ == "__main__":
    main()
