"""Run from the repository root with python -m arcfilm."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys

from .film import DEFAULT_BGM, load_board, render
from .h3 import run_jobs


def choose_mode(mode):
    if mode:
        return mode
    if not sys.stdin.isatty():
        return "local"
    choice = input("1 本地动效（默认）　2 视频片段 + 本地补齐　请选择 [1/2] ").strip()
    if choice not in ("", "1", "2"):
        raise ValueError("请输入 1 或 2")
    return "video" if choice == "2" else "local"


def main():
    cli = argparse.ArgumentParser(description="弧线匹配剪辑 · 本地动效与视频制作")
    commands = cli.add_subparsers(dest="action", required=True)
    init = commands.add_parser("init", help="新建茂名分镜工作区，或生成四镜演示")
    init.add_argument("--demo", action="store_true", help="生成自带底图的离线样例")
    film = commands.add_parser("render", help="选择制作模式并合成成片，不提交付费请求")
    film.add_argument("--mode", choices=["local", "video"])
    music = film.add_mutually_exclusive_group()
    music.add_argument("--audio", type=Path, default=DEFAULT_BGM, help="用音乐或视频音轨替换内置配乐")
    music.add_argument("--mute", dest="audio", action="store_const", const=None, help="导出静音视频")
    titles = film.add_mutually_exclusive_group()
    titles.add_argument("--font", type=Path, help="传入字体文件，开启弧形字幕")
    titles.add_argument("--clean", action="store_true", help="导出无字版（默认）")
    h3 = commands.add_parser("h3", help="预览分组计划，或明确授权后生成 H3 片段")
    h3.add_argument("--submit", action="store_true")
    h3.add_argument("--budget", help="本批次预计积分上限，含已提交任务")
    for parser in (init, film, h3):
        parser.add_argument("work", type=Path, help="工作区目录")
    args = cli.parse_args()
    work = args.work.resolve()
    if args.action == "init":
        if args.demo:
            from .demo import make_demo
            make_demo(work)
        else:
            (work / "frames_raw").mkdir(parents=True, exist_ok=True)
            template = Path(__file__).resolve().parents[1] / "examples" / "maoming.json"
            with (work / "storyboard.json").open("xb") as out:
                out.write(template.read_bytes())
        print(work / "storyboard.json")
    elif args.action == "h3":
        jobs = load_board(work)[2]
        if not jobs:
            cli.error("storyboard.json 里没有 jobs")
        if args.submit and not args.budget:
            cli.error("提交必须指定 --budget 积分上限")
        run_jobs(jobs, work, submit=args.submit, budget=args.budget)
    else:
        for tool in ("ffmpeg", "ffprobe"):
            if not shutil.which(tool):
                cli.error(f"找不到 {tool}，请安装 FFmpeg 并加入 PATH")
        if args.font and not args.font.is_file():
            cli.error("字体文件不存在")
        render(work, choose_mode(args.mode), args.font, args.audio.resolve() if args.audio else None)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.CalledProcessError) as exc:
        sys.exit(f"无法完成制作，{exc}")
