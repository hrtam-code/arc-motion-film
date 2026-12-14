"""Optional Metaso MiniMax-H3 video generation. No paid requests by default."""
import base64
from decimal import Decimal, InvalidOperation
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import time
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import build_opener, HTTPRedirectHandler, Request, urlopen
import uuid


MODEL = "MiniMax-H3"
RESOLUTION = "768P"


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None  # Never forward the bearer token to a different host.


def _request(path, body=None, *, idempotency=None):
    key = os.environ.get("METASO_API_KEY", "").strip()
    if not key:
        raise RuntimeError("请设置 METASO_API_KEY 环境变量")
    headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json"}
    if idempotency:
        headers["Idempotency-Key"] = idempotency
    data = json.dumps(body, ensure_ascii=False).encode() if body else None
    req = Request("https://metaso.cn/api/minimax/v2/" + path, data=data, headers=headers)
    try:
        with build_opener(_NoRedirect).open(req, timeout=120) as response:
            return json.load(response, parse_float=Decimal)
    except HTTPError as exc:
        raise RuntimeError(f"秘塔请求失败 HTTP {exc.code}") from None


def _credits(value):
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        amount = Decimal("NaN")
    if not amount.is_finite() or amount <= 0:
        raise ValueError("积分预算和报价必须为有限正数")
    return amount


def _estimate(job):
    response = _request("credits/estimate", {
        "model": MODEL, "taskType": "GENERATION", "resolution": RESOLUTION,
        "outputVideoSeconds": job["seconds"], "inputVideoSeconds": 0,
        "inputImageCount": len(job["shots"]), "fastMode": False, "contextIrEnabled": False,
    })
    if response.get("errCode") != 0:
        raise RuntimeError("未能获得有效的秘塔报价")
    return _credits(response["data"]["totalCreditCost"])


def _check(job, work):
    name = job["name"]
    if (not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+", name)
            or re.fullmatch(r"con|prn|aux|nul|com[0-9]|lpt[0-9]", name, re.I)):
        raise ValueError("H3 任务名只能包含英文字母、数字、下划线和短横线，且不能是设备名")
    folder = work / "jobs" / name
    for filename in ("task.json", "task.tmp", "original.mp4", "original.part"):
        path = folder / filename
        if path.resolve() != path or (path.exists() and not path.is_file()):
            raise ValueError(f"{name} 输出路径不可使用符号链接")
    shots, seconds = job["shots"], job["seconds"]
    if not isinstance(shots, list) or not 1 <= len(shots) <= 9 or any(
            type(i) is not int or i <= 0 for i in shots):
        raise ValueError(f"{name} 需 1–9 个正整数镜头号")
    if type(seconds) is not int or not 4 <= seconds <= 15:
        raise ValueError(f"{name} 时长应为 4–15 整秒")
    if not isinstance(job["prompt"], str) or not job["prompt"].strip():
        raise ValueError(f"{name} 缺少视频提示词")
    return folder


def _payload(job, work):
    role = "first_frame" if len(job["shots"]) == 1 else "reference_image"
    content = [{"type": "text", "text": job["prompt"]}]
    size = 0
    for i in job["shots"]:
        plate = work / "frames_raw" / f"shot_{i:02}.png"
        if plate.resolve() != plate or not plate.is_file():
            raise ValueError(f"请检查分镜图 {plate.name}，需为 frames_raw 下的普通文件")
        size += plate.stat().st_size
        if size > 48 * 1024**2:
            raise ValueError("H3 参考图过大，请先压缩至总计 48 MiB 以下")
        encoded = base64.b64encode(plate.read_bytes()).decode("ascii")
        content.append({"type": "image_url", "role": role,
                        "image_url": {"url": "data:image/png;base64," + encoded}})
    body = {"model": MODEL, "content": content, "resolution": RESOLUTION, "ratio": "16:9",
            "duration": job["seconds"], "fast_mode": False, "context_ir_enabled": False,
            "generate_audio": False}
    raw = json.dumps(body, sort_keys=True).encode()
    if len(raw) > 64 * 1024**2:
        raise ValueError("H3 请求超过 64 MiB，请压缩分镜图")
    return body, hashlib.sha256(raw).hexdigest()


def _download(url, dest):
    if not url.startswith("https://"):
        raise RuntimeError("视频地址必须为 HTTPS")
    part = dest.with_suffix(".part")
    offset = part.stat().st_size if part.exists() else 0
    req = Request(url, headers={"Range": f"bytes={offset}-"} if offset else {})
    try:
        with urlopen(req, timeout=120) as response:
            partial = response.status == 206
            if partial:
                span = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", response.headers.get("Content-Range", ""))
                if not span or int(span[1]) != offset:
                    raise RuntimeError("远端视频分段不匹配")
            with part.open("ab" if partial else "wb") as file:
                shutil.copyfileobj(response, file)
            length = response.headers.get("Content-Length")
            received = part.stat().st_size - (offset if partial else 0)
            if not received or (length and received != int(length)) or (
                    partial and part.stat().st_size != int(span[3])):
                raise RuntimeError("视频下载不完整，请用原命令续传")
    except OSError:
        raise RuntimeError("视频下载失败，请用原命令续传") from None
    part.replace(dest)


def _collect(folder, task_id):
    for _ in range(450):
        task = _request("query/video_generation/" + quote(task_id, safe=""))["task"]
        status = task["status"]
        if status == "succeeded":
            _download(task["content"]["url"], folder / "original.mp4")
            return
        if status not in ("queued", "processing", "running"):
            raise RuntimeError(f"{folder.name} 生成失败，请在秘塔核实任务状态")
        time.sleep(8)
    raise TimeoutError(f"{folder.name} 仍在生成，稍后用原命令继续查询")


def run_jobs(jobs: list[dict], work: Path, *, submit: bool = False, budget=None) -> None:
    """Quote a batch or explicitly submit/resume it, counting prior quotes in its cap."""
    work = Path(work).resolve()
    if type(submit) is not bool:
        raise ValueError("submit 必须为布尔值")
    cap = _credits(budget) if submit else None
    has_key = bool(os.environ.get("METASO_API_KEY", "").strip())
    seen = set()
    total = new_cost = Decimal(0)
    pending, active = [], []
    for job in jobs:
        folder = _check(job, work)
        name = folder.name
        if name.lower() in seen:
            raise ValueError(f"重复的 H3 任务名 {name}")
        seen.add(name.lower())
        state, dest = folder / "task.json", folder / "original.mp4"
        record = json.loads(state.read_text(encoding="utf8")) if state.exists() else {}
        if state.exists() and not record.get("task_id"):
            raise RuntimeError(f"{name} 上次提交结果未知，请先到秘塔核实，已阻止重复提交")
        if record:
            if submit and record.get("digest") and _payload(job, work)[1] != record["digest"]:
                raise ValueError(f"{name} 的提示词或图片已更改，请保留旧任务并使用新任务名")
            total += _credits(record["quote"])
        if dest.is_file() and dest.stat().st_size:
            print(f"{name} 已有视频，跳过")
            continue
        print(f"{name}  {len(job['shots'])} 图  {job['seconds']} 秒  {RESOLUTION}")
        if not has_key:
            if submit:
                raise RuntimeError("提交或续传需设置 METASO_API_KEY")
            continue
        if record:
            active.append((folder, record["task_id"]))
            print("  已提交，复用任务")
            continue
        cost = _estimate(job)
        print(f"  预计 {cost} 积分")
        total += cost
        new_cost += cost
        if submit:
            digest = _payload(job, work)[1]
            pending.append((state, job, {"digest": digest, "quote": str(cost)}))

    if has_key:
        print(f"本批预计共 {total} 积分，其中新增 {new_cost} 积分")
    if not submit:
        print("仅预览，无扣费" if has_key else "离线预览，设置 METASO_API_KEY 后可询价")
        return
    if total > cap:
        raise ValueError(f"本批报价 {total} 超出总预算 {cap}，未提交新任务")
    if new_cost and _credits(_request("credits/balance")["balance"]) < new_cost:
        raise RuntimeError("秘塔余额不足，未提交新任务")

    for state, job, record in pending:
        # Rebuild one request at a time rather than retaining a whole film's images.
        body, digest = _payload(job, work)
        if digest != record["digest"]:
            raise ValueError("分镜图在提交前发生变化，请检查后重试")
        state.parent.mkdir(parents=True, exist_ok=True)
        # Reserve before posting. A lost acknowledgement must never trigger another payment.
        with state.open("x", encoding="utf8") as file:
            json.dump(record, file)
        result = _request("video_generation", body, idempotency=str(uuid.UUID(record["digest"][:32])))
        if not result.get("task_id"):
            raise RuntimeError("秘塔未返回任务编号，请在控制台核实")
        record["task_id"] = str(result["task_id"])
        temp = state.with_suffix(".tmp")
        temp.write_text(json.dumps(record), encoding="utf8")
        temp.replace(state)
        active.append((state.parent, record["task_id"]))
    for folder, task_id in active:
        _collect(folder, task_id)
