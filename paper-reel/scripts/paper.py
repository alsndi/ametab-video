"""Paper-collage reel: cream paper, the speaker as a tilted polaroid, torn-paper captions, stamps,
masking-tape labels, numbered steps, sticky notes, a drawn phone, paper-tear between scenes.

Usage: python paper.py paper.json [--still SECONDS] [--cover]

paper.json (paths relative to its folder; times in seconds of the source video)
{
  "source": "../video.mp4", "words": "words.json", "word_fixes": {"3": "آيفون"}, "line_breaks": [9],
  "keywords": ["البطارية"], "face_y": 0.3, "accent": "#E2382B",
  "scenes": [
    {"at_word": 0, "speaker": "big", "captionY": 620,
     "items": [{"type": "title", "text": "حركة", "highlight": "قوية", "x": 540, "y": 330}]},
    {"start": 9.7, "speaker": "none", "captionY": 1720,
     "items": [{"type": "phone", "src": "@source", "from": 9.7, "x": 360, "y": 900, "w": 560},
               {"type": "step", "n": 1, "title": "الإعدادات", "sub": "مدة استخدام الجهاز", "x": 1020, "y": 420, "at": 0.4}]},
    {"at_word": 72, "speaker": "small-right",
     "items": [{"type": "stamp", "text": "١٠٠٪", "x": 800, "y": 520, "at": 0.3}]}
  ],
  "cover": {"frame": 2.0, "title": "حركة", "highlight": "قوية", "stamp": "١٠٠٪", "tag": "آيفون"},
  "auto_sfx": true, "out": "paper.mp4"
}
speaker presets: big | big-left | small-right | small-left | none | {"x","y","w","h","rot"}.
item "at" = seconds after the scene starts. "src": "@source" puts the source video itself in a phone.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "..", "..", "motion-edit", "remotion")
sys.path.insert(0, os.path.join(HERE, "..", "..", "motion-edit", "scripts"))
import sfx_index  # noqa: E402

NPX = "npx.cmd" if os.name == "nt" else "npx"
NPM = "npm.cmd" if os.name == "nt" else "npm"
SPEAKERS = {
    "big": {"x": 150, "y": 760, "w": 780, "h": 900, "rot": -2},
    "big-left": {"x": 60, "y": 820, "w": 640, "h": 780, "rot": -2.5},
    "small-right": {"x": 700, "y": 1180, "w": 330, "h": 420, "rot": 3},
    "small-left": {"x": 50, "y": 1180, "w": 330, "h": 420, "rot": -3},
}


def ensure_project(work):
    if not os.path.exists(os.path.join(work, "package.json")):
        shutil.copytree(TEMPLATE, work, dirs_exist_ok=True)
    else:
        shutil.copytree(os.path.join(TEMPLATE, "src"), os.path.join(work, "src"), dirs_exist_ok=True)
    if not os.path.exists(os.path.join(work, "node_modules", "remotion")):
        print("npm install (first time only)...")
        subprocess.run([NPM, "install", "--no-fund", "--no-audit"], cwd=work, check=True)
    os.makedirs(os.path.join(work, "public"), exist_ok=True)
    fonts_src = os.path.join(HERE, "..", "..", "fonts")
    if os.path.isdir(fonts_src):
        shutil.copytree(fonts_src, os.path.join(work, "public", "fonts"), dirs_exist_ok=True)


def link_or_copy(src, dst):
    if os.path.exists(dst):
        os.remove(dst)
    try:
        os.link(src, dst)
    except OSError:
        shutil.copyfile(src, dst)


def duration_of(path):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                                capture_output=True, text=True, check=True).stdout)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--still", type=float)
    ap.add_argument("--cover", action="store_true", help="render only the paper cover")
    a = ap.parse_args()
    plan_path = os.path.abspath(a.plan)
    work = os.path.dirname(plan_path)
    p = lambda r: r if os.path.isabs(r) else os.path.join(work, r)  # noqa: E731
    plan = json.load(open(plan_path, encoding="utf-8"))
    proj = os.path.join(work, "motion")
    ensure_project(proj)
    pub = os.path.join(proj, "public")
    src = p(plan["source"])
    total = duration_of(src)
    out = p(plan.get("out", "paper.mp4"))

    if a.cover:
        c = plan["cover"]
        frame = os.path.join(pub, "cover_src.png")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(c.get("frame", 1.0)), "-i", src, "-frames:v", "1", frame],
                       check=True)
        props = {"image": "cover_src.png", "title": c["title"], "highlight": c.get("highlight"), "stamp": c.get("stamp"),
                 "tag": c.get("tag"), "faceY": plan.get("face_y", 0.3), "accent": plan.get("accent", "#E2382B")}
        pf = os.path.join(pub, "_paper_cover.json")
        json.dump({k: v for k, v in props.items() if v is not None}, open(pf, "w", encoding="utf-8"), ensure_ascii=False)
        cover = os.path.splitext(out)[0] + "_cover.png"
        subprocess.run([NPX, "remotion", "still", "src/index.ts", "PaperCover", cover, f"--props={pf}", "--log=error"],
                       cwd=proj, check=True)
        print(f"cover -> {cover}")
        return

    link_or_copy(src, os.path.join(pub, "source.mp4"))
    if a.still is None:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-vn", "-ac", "2", "-ar", "48000",
                        os.path.join(pub, "voice.wav")], check=True)

    words = []
    if plan.get("words"):
        words = json.load(open(p(plan["words"]), encoding="utf-8"))["words"]
        for i, w in plan.get("word_fixes", {}).items():
            words[int(i)]["w"] = w
        for i in plan.get("line_breaks", []):
            words[i]["brk"] = True

    def t_of(s):
        if "at_word" in s:
            return 0.0 if s["at_word"] == 0 else words[s["at_word"]]["s"]
        return float(s.get("start", 0.0))

    raw = sorted(plan["scenes"], key=t_of)
    scenes, n_img = [], 0
    for k, s in enumerate(raw):
        start = t_of(s)
        end = t_of(raw[k + 1]) if k + 1 < len(raw) else total
        sp = s.get("speaker", "big")
        speaker = None if sp == "none" else (SPEAKERS[sp] if isinstance(sp, str) else sp)
        items = []
        for it in s.get("items", []):
            it = dict(it)
            if it.get("src"):
                if it["src"] == "@source":
                    it["src"] = "source.mp4"
                else:
                    name = f"paper_{n_img:02d}{os.path.splitext(it['src'])[1]}"
                    shutil.copyfile(p(it["src"]), os.path.join(pub, name))
                    it["src"] = name
                    n_img += 1
            items.append(it)
        scene = {"start": round(start, 3), "end": round(end, 3), "speaker": speaker, "items": items}
        for key in ("captionY", "tear"):
            if key in s:
                scene[key] = s[key]
        scenes.append(scene)

    sfx = [dict(x) for x in plan.get("sfx", [])]
    if plan.get("auto_sfx", True):
        for k, s in enumerate(scenes):
            if k > 0 and s.get("tear", True):
                sfx.append({"role": "whoosh", "at": max(0.0, s["start"] - 0.05), "vol": 0.4})
            for it in s["items"]:
                at = s["start"] + float(it.get("at", 0))
                if it["type"] == "stamp":
                    sfx.append({"role": "impact", "at": at, "vol": 0.5})
                elif it["type"] in ("tape", "note", "step", "title", "photo"):
                    sfx.append({"role": "pop", "at": at + 0.03, "vol": 0.35})
    out_sfx = []
    index_path = plan.get("sfx_index", sfx_index.DEFAULT_INDEX)
    lib = {x["path"]: x for x in sfx_index.load(index_path)["sounds"]} if os.path.exists(index_path) else {}
    for k, s in enumerate(sfx):
        if s.get("role"):
            if not lib:
                continue
            seed = "" if s["role"] in ("pop", "click") else f"{s['at']:.2f}"
            picked = sfx_index.pick(s["role"], 1, seed, index_path)
            if not picked:
                continue
            path = picked[0]
            gain = 10 ** (max(-18, min(18, -8 - lib[path]["f"]["peak_db"])) / 20)
        else:
            path, gain = p(os.path.join(plan.get("sfx_dir", "sfx"), s["file"])), 1.0
        name = f"sfx_{k:02d}{os.path.splitext(path)[1]}"
        shutil.copyfile(path, os.path.join(pub, name))
        out_sfx.append({"src": name, "at": round(s["at"], 3), "vol": round(min(1.0, s.get("vol", 0.5) * gain), 4)})

    props = {"duration": round(total, 3), "video": "source.mp4", "audio": "voice.wav", "faceY": plan.get("face_y", 0.35),
             "words": [{k: w[k] for k in ("w", "s", "e", "brk") if k in w} for w in words],
             "keywords": plan.get("keywords", []), "scenes": scenes, "accent": plan.get("accent", "#E2382B"),
             "sfx": out_sfx}
    pf = os.path.join(pub, "_paper.json")
    json.dump(props, open(pf, "w", encoding="utf-8"), ensure_ascii=False)

    if a.still is not None:
        still = os.path.splitext(out)[0] + f"_still_{a.still:.1f}.png"
        subprocess.run([NPX, "remotion", "still", "src/index.ts", "Paper", still, f"--props={pf}",
                        f"--frame={int(a.still * 30)}", "--log=error"], cwd=proj, check=True)
        print(f"still -> {still}")
        return
    raw_out = os.path.splitext(out)[0] + "_raw.mp4"
    subprocess.run([NPX, "remotion", "render", "src/index.ts", "Paper", raw_out, f"--props={pf}", "--codec=h264",
                    "--crf=18", "--log=error", "--concurrency=50%"], cwd=proj, check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", raw_out, "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
                    "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out], check=True)
    os.remove(raw_out)
    print(f"done: {len(scenes)} scenes, {len(out_sfx)} sounds, {total:.1f}s -> {out}")


if __name__ == "__main__":
    main()
