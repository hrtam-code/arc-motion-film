"""Frame-accurate assembly of mixed local motion and supplied video."""
import json
from pathlib import Path
import subprocess as sp

import cv2 as cv
import numpy as np
from PIL import Image, ImageOps

from . import motion
from .captions import caption
from .h3 import _check

SIZE = (motion.W, motion.H)
DEFAULT_BGM = Path(__file__).resolve().parents[1] / "assets" / "default.m4a"


def load_board(work):
    data = json.loads((work / "storyboard.json").read_text(encoding="utf-8-sig"))
    fps, shots = data.get("fps", 24), data["shots"]
    if type(fps) is not int or not 1 <= fps <= 120 or not shots:
        raise ValueError("需要有效的整数帧率和至少一个镜头")
    end = 0
    for i, shot in enumerate(shots, 1):
        start, stop = (round(shot[key] * fps) for key in ("start", "end"))
        if shot["index"] != i or start != end or stop <= start:
            raise ValueError(f"第 {i} 镜的编号或时间轴不连续")
        if shot.get("effect", "surface") not in motion.EFFECTS:
            raise ValueError(f"第 {i} 镜的 effect 不存在")
        shot["frames"] = stop - start
        end = stop
    if "total_duration" in data and round(data["total_duration"] * fps) != end:
        raise ValueError("总时长与末镜不符")
    taken = set()
    for job in data.get("jobs", []):
        _check(job, work.resolve())
        nums = job["shots"]
        for i in nums:
            if i > len(shots) or i in taken:
                raise ValueError(f"H3 任务引用了重复或不存在的镜头 {i}")
            taken.add(i)
        if "ranges" in job:
            if len(job["ranges"]) != len(nums):
                raise ValueError("每个镜头需要一个裁剪区间")
            for a, b in job["ranges"]:
                if not 0 <= a < b:
                    raise ValueError("无效的视频裁剪区间")
    return fps, shots, data.get("jobs", [])


def sources(work, mode, shots, jobs):
    video = {}
    if mode == "video":
        for job in jobs:
            path = work / "jobs" / job["name"] / "original.mp4"
            if path.is_file():
                n = len(job["shots"])
                for j, i in enumerate(job["shots"]):
                    span = job["ranges"][j] if "ranges" in job else None
                    video[i] = (path, span, j, n)
        for s in shots:
            i = s["index"]
            path = work / "clips_override" / f"shot_{i:02}.mp4"
            if path.is_file():
                video[i] = (path, None, 0, 1)
        if not video:
            raise ValueError("未找到视频，请先导入 clips_override/shot_01.mp4 或运行 h3 生成视频")
    missing = [s["index"] for s in shots if s["index"] not in video and not
               (work / "frames_raw" / f"shot_{s['index']:02}.png").is_file()]
    if missing:
        raise ValueError(f"frames_raw 缺少以下镜头的 PNG 底图 {missing}")
    return video


def plate(work, shot):
    path = work / "frames_raw" / f"shot_{shot['index']:02}.png"
    with Image.open(path) as raw:
        image = ImageOps.fit(ImageOps.exif_transpose(raw).convert("RGB"), SIZE, Image.Resampling.LANCZOS)
    if not shot.get("auto_align", True):
        return image
    # Arc Match Cut's central-column color distance, bounded to a 14% shift.
    w, h = SIZE
    rgb = np.asarray(image)
    band = rgb[:, int(.44*w):int(.56*w)].astype(np.float32)
    sky = np.median(band[int(.02*h):int(.18*h)], axis=(0,1))
    dist = np.linalg.norm(band.mean(axis=1) - sky, axis=1)
    threshold = max(18., np.percentile(dist[int(.03*h):int(.25*h)], 95) * 2.2 + 8.)
    for y in range(int(.30*h), int(.72*h)):
        if np.all(dist[y:y+6] > threshold):
            dy = int(np.clip(round(h*.505)-y, -int(h*.14), int(h*.14)))
            return Image.fromarray(rgb[np.clip(np.arange(h)-dy, 0, h-1)])
    return image


def clip_frames(path, span, part, parts, count):
    cap = cv.VideoCapture(str(path))
    try:
        rate, length = cap.get(cv.CAP_PROP_FPS), int(cap.get(cv.CAP_PROP_FRAME_COUNT))
        if not cap.isOpened() or rate <= 0 or length <= 0:
            raise ValueError(f"无法解码 {path}")
        if span:
            first, last = (round(seconds * rate) for seconds in span)
        else:
            first, last = round(part * length / parts), round((part+1) * length / parts)
        if first >= min(last, length) or last > length + 1:
            raise ValueError(f"裁剪区间超出视频范围 {path}")
        if first:
            cap.set(cv.CAP_PROP_POS_FRAMES, first)
        pos = first - 1
        for index in np.rint(np.linspace(first, min(last, length)-1, count)).astype(int):
            while pos < index:
                ok, frame = cap.read()
                if not ok:
                    raise ValueError(f"视频第 {pos+1} 帧解码失败 {path}")
                pos += 1
            image = Image.fromarray(cv.cvtColor(frame, cv.COLOR_BGR2RGB))
            if abs(image.width/image.height - 16/9) < .04:
                yield image.resize(SIZE, Image.Resampling.LANCZOS)
            else:
                yield ImageOps.fit(image, SIZE, Image.Resampling.LANCZOS)
    finally:
        cap.release()


def audio_args(path, duration):
    if not path:
        return ["-an"]
    if path == DEFAULT_BGM and not path.is_file():
        raise FileNotFoundError("缺少 assets/default.m4a，请重新解压完整安装包，或使用 --audio / --mute")
    info = sp.check_output(["ffprobe", "-v", "error", "-select_streams", "a:0", "-of", "json",
                            "-show_entries", "stream=codec_name,duration", str(path)])
    streams = json.loads(info)["streams"]
    if not streams:
        raise ValueError("指定的文件没有音轨")
    track = streams[0]
    args = ["-i", str(path), "-map", "0:v:0", "-map", "1:a:0"]
    if track["codec_name"] == "aac" and abs(float(track.get("duration", 0))-duration) < .02:
        return args + ["-c:a", "copy"]
    filters = f"apad,atrim=duration={duration}"
    if path == DEFAULT_BGM:
        # Loop on the exact 20-second edit grid, excluding any AAC padding.
        fade = min(.3, duration / 3)
        filters = (f"aloop=loop=-1:size=960000,atrim=duration={duration},"
                   f"afade=t=out:st={duration-fade:.6f}:d={fade:.6f}")
    return args + ["-af", filters, "-c:a", "aac", "-b:a", "192k"]


def render(work: Path, mode, font=None, audio=DEFAULT_BGM):
    fps, shots, jobs = load_board(work)
    videos = sources(work, mode, shots, jobs)
    print(f"视频镜头 {sorted(videos)}，本地动效 {len(shots)-len(videos)} 镜", flush=True)
    total = sum(s["frames"] for s in shots)
    out = work / "output"
    out.mkdir(exist_ok=True)
    name = mode if font else mode + "_clean"
    dest = out / (name + ".mp4")
    temp = out / (name + ".partial.mp4")
    args = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-s", "1366x768", "-pix_fmt", "rgb24",
            "-r", str(fps), "-i", "pipe:0", *audio_args(audio, total/fps), "-c:v", "libx264",
            "-preset", "fast", "-crf", "13", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(temp)]
    cols = min(5, len(shots))
    sheet = Image.new("RGB", (384*cols, 216*((len(shots)+cols-1)//cols)), "#101b20")
    with sp.Popen(args, stdin=sp.PIPE) as writer:
        for s in shots:
            i, length = s["index"], s["frames"]
            if i in videos:
                frames = clip_frames(*videos[i], length)
                if "video_split" in s:
                    s = dict(s, split_spire=s["video_split"])
            else:
                frames = motion.frames(plate(work, s), s, length, fps)
            fade = min(round(fps/3), length//3) if i == len(shots) else 0
            for k, frame in enumerate(frames):
                if font:
                    frame = caption(frame, s, k, length, font, fps)
                if k >= length-fade:
                    a = (length-1-k) / fade
                    frame = frame.point(lambda v: v*a*a*(3-2*a))
                if k == length//2:
                    sheet.paste(frame.resize((384,216), Image.Resampling.LANCZOS),
                                (((i-1)%cols)*384, ((i-1)//cols)*216))
                writer.stdin.write(frame.tobytes())
    if writer.returncode:
        raise RuntimeError("FFmpeg 编码失败")
    written = sp.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                               "stream=nb_frames", "-of", "csv=p=0", str(temp)])
    if int(written) != total:
        raise RuntimeError("输出帧数与分镜不一致")
    temp.replace(dest)
    sheet.save(out / (name + ".jpg"), quality=94)
    print(f"{dest}   {total} 帧 / {fps} fps / {total/fps:.3f} 秒")
    return dest
