"""Pre-delivery check for a reel: transcript, sound, format, and a safe-zone sheet to look at.

  python check.py REEL.mp4 [--words words.json --source SOURCE.mp4] [--lufs -14] [--max-mb 60] [--sheet out.jpg]
  python check.py --words words.json --source SOURCE.mp4            (transcript only, right after transcribe.py)

- transcript: words.json must belong to SOURCE (same timeline). Finds repeated lines, well-known Whisper
  hallucinations, and speech in the sound that has no words at all.
- sound: loudness within 1 LU of --lufs and true peak below -1 dBTP.
- format: 1080x1920, audio present and as long as the picture, file size.
- sheet: 6 frames with the Instagram/TikTok button areas marked in red. It does NOT judge them by itself:
  open the picture and make sure no caption or card text sits under the red.

Exit code 0 = clean, 3 = something needs a look.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:
        pass
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render  # noqa: E402

KNOWN = ["اشترك في القناة", "اشتركوا في القناة", "ترجمة نانسي قنقر", "شكرا للمشاهدة", "شكراً للمشاهدة",
         "thanks for watching", "subscribe to", "subtitles by"]
# (x0, y0, x1, y1) on 1080x1920: account name, bottom caption/buttons, like/comment/share column
ZONES = [(0, 0, 1080, 150), (0, 1620, 1080, 1920), (950, 1100, 1080, 1620)]


def norm(w):
    w = re.sub(r"[^\w]", "", w).lower()
    return re.sub("[أإآ]", "ا", re.sub(r"[\u064b-\u0652]", "", w))


def check_words(words_path, source):
    bad = []
    data = json.load(open(words_path, encoding="utf-8"))
    words = [w for w in data["words"] if norm(w["w"])]
    toks = [norm(w["w"]) for w in words]
    text = " ".join(toks)
    for k in KNOWN:
        if " ".join(norm(x) for x in k.split()) in text:
            bad.append(f"جملة مشهورة بهلوسة التفريغ: «{k}»")
    for i in range(len(toks) - 3):
        if len(set(toks[i:i + 4])) == 1 and (i == 0 or toks[i - 1] != toks[i]):
            bad.append(f"كلمة مكررة 4 مرات ورا بعض: «{words[i]['w']}» عند {words[i]['s']:.1f}ث")
    grams = Counter(tuple(toks[i:i + 3]) for i in range(len(toks) - 2) if len(set(toks[i:i + 3])) > 1)
    for g, n in grams.items():
        if n >= 3:
            bad.append(f"جملة مكررة {n} مرات: «{' '.join(g)}»")
    sil = render.find_silences(source, 0.3)
    if sil is None:
        print("ℹ️  الصوت فيه موسيقى أو ضجيج قوي، فما فحصت الكلام اللي طاح من التفريغ")
    else:
        dur = float(data["duration"])
        edges = [0.0] + [x for ab in sil for x in ab] + [dur]
        for a, b in zip(edges[::2], edges[1::2]):
            t = a  # walk the voiced stretch; whatever no word covers is suspicious
            for s, e in sorted((w["s"], w["e"]) for w in words if w["s"] < b and w["e"] > a) + [(b, b)]:
                if s - t >= 0.6:
                    bad.append(f"صوت بلا كلام مكتوب من {t:.1f} إلى {s:.1f}ث (كلام طاح، أو صوت مو كلام)")
                t = max(t, e)
    print(f"التفريغ: {len(words)} كلمة")
    return bad


def check_media(reel, lufs, max_mb):
    bad = []
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,duration,sample_rate:format=duration,size",
                                      "-of", "json", reel], capture_output=True, text=True, encoding="utf-8", check=True).stdout)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    mb = int(info["format"]["size"]) / 1e6
    if not v:
        return ["ما فيه صورة بالملف"]
    print(f"الملف: {v['width']}x{v['height']} · {float(info['format']['duration']):.1f}ث · {mb:.1f}MB")
    if (v["width"], v["height"]) != (1080, 1920):
        bad.append(f"المقاس {v['width']}x{v['height']} بدل 1080x1920")
    if mb > max_mb:
        bad.append(f"الحجم {mb:.0f}MB أكبر من {max_mb:.0f}MB")
    if not a:
        return bad + ["ما فيه صوت بالملف"]
    if "duration" in v and "duration" in a and abs(float(v["duration"]) - float(a["duration"])) > 0.25:
        bad.append(f"طول الصوت {float(a['duration']):.2f}ث يختلف عن الصورة {float(v['duration']):.2f}ث")
    if int(a["sample_rate"]) != 48000:
        bad.append(f"تردد الصوت {a['sample_rate']} بدل 48000")
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", reel, "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    loud = re.findall(r"^\s+I:\s+(-?[\d.]+) LUFS", err, re.M)
    peak = re.findall(r"^\s+Peak:\s+(-?[\d.]+) dBFS", err, re.M)
    if not loud or not peak:
        return bad + ["ما قدرت أقيس الصوت (ساكت أو تالف)"]
    i, p = float(loud[-1]), float(peak[-1])
    print(f"الصوت: {i:.1f} LUFS · الذروة {p:.1f} dBTP")
    if abs(i - lufs) > 1.0:
        bad.append(f"العلو {i:.1f} LUFS بعيد عن {lufs:g}")
    if p > -1.0:
        bad.append(f"الذروة {p:.1f} dBTP عالية (المطلوب أقل من -1)")
    return bad


def make_sheet(reel, out):
    dur = render_duration(reel)
    boxes = ",".join(f"drawbox=x={x0}:y={y0}:w={x1 - x0}:h={y1 - y0}:color=red@0.35:t=fill" for x0, y0, x1, y1 in ZONES)
    tmp = []
    for k in range(6):
        f = f"{os.path.splitext(out)[0]}_tmp{k}.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{dur * (k + 0.5) / 6:.2f}", "-i", reel, "-frames:v", "1",
                        "-vf", f"scale=1080:1920,{boxes},scale=300:-2", f], check=True)
        tmp.append(f)
    args = [x for f in tmp for x in ("-i", f)]
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args, "-filter_complex", "".join(f"[{k}]" for k in range(6)) + "hstack=6",
                    "-frames:v", "1", out], check=True)
    for f in tmp:
        os.remove(f)


def render_duration(path):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                                capture_output=True, text=True, check=True).stdout)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("reel", nargs="?")
    ap.add_argument("--words")
    ap.add_argument("--source")
    ap.add_argument("--lufs", type=float, default=-14)
    ap.add_argument("--max-mb", type=float, default=60)
    ap.add_argument("--sheet")
    a = ap.parse_args()
    if bool(a.words) != bool(a.source) or not (a.reel or a.words):
        ap.error("give REEL.mp4, or --words together with --source (or all three)")
    bad = []
    if a.words:
        bad += check_words(a.words, a.source)
    if a.reel:
        bad += check_media(a.reel, a.lufs, a.max_mb)
        sheet = a.sheet or os.path.splitext(a.reel)[0] + "_safe.jpg"
        make_sheet(a.reel, sheet)
        print(f"👀 افتح هالصورة وتأكد ما فيه كلام تحت الأحمر: {sheet}")
    for b in bad:
        print("❌ " + b)
    print("✅ الفحص الآلي نظيف" if not bad else f"⚠️ {len(bad)} شي يحتاج نظرة")
    sys.exit(3 if bad else 0)


if __name__ == "__main__":
    main()
