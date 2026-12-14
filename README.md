# 弧线电影 · Arc Motion Film

让荔枝的红壳切到白玉果肉，再把果肉的弧顶接到整座山。按音乐节拍切换画面，弧线留在原位。

![用仓库自带的程序生成底图渲染的荔枝、山雾、海浪和渔舟](examples/demo.jpg)

可直接用 Python 运行，也可以作为 [Agent Skill](SKILL.md) 使用。附带一套可编辑的 [茂名 38 镜分镜](examples/maoming.json)，包含底图提示词、双语标题、切点、动效和 H3 分组。输出为 1366 × 768 横屏 H.264 视频，默认 24 fps。

## 选择制作方式

| 方式 | 适合的镜头 | 需要的素材 | 视频生成费用 |
| --- | --- | --- | --- |
| 1 · 本地动效 | 果皮露珠、山雾、树影、灯火、海浪 | 每镜一张无字图 | 无视频 API 费用 |
| 2 · 视频生产 | 行船、人物、复杂位移 | 自带视频或选用秘塔 MiniMax-H3，未覆盖的镜头用底图 | 导入已有视频免费，H3 按服务端计费 |

在终端运行 `python -m arcfilm render work` 即可选择。自动化环境未指定模式时走本地。**render 只读取本机文件，选择视频也不会自动付费。**

## 六秒试片

使用 Python 3.10+，需要在 PATH 中找到 FFmpeg 和 ffprobe，FFmpeg 需包含 libx264。在项目根目录运行下面三条命令。

```bash
python -m pip install -r requirements.txt
python -m arcfilm init work/demo --demo
python -m arcfilm render work/demo --mode local
```

打开 `work/demo/output/local_clean.mp4`。示例画面由程序绘制，默认带配乐、无字幕。要预览排字，加上 `--font "你的字体文件.otf"`。需要本机 OpenGL 3.3 才能使用全部动效，缺少可用设备时会提示并退回 CPU 轻推镜。Linux 无桌面环境会尝试 EGL。

## 制作自己的短片

### 1. 准备分镜

```bash
python -m arcfilm init work/my-city
```

编辑生成的 `work/my-city/storyboard.json`。可以直接使用茂名模板，也能修改城市、镜头数量和总时长。模板提供生成图片的文字提示，原片和字体需自行准备。下例是单个镜头。

```json
{
  "index": 1, "start": 0, "end": 1.5, "title": "大雾岭",
  "caption_cn": "大雾岭 · 云海初晴",
  "caption_en": "DAWULING · ABOVE THE CLOUDS",
  "text_color": "dark", "effect": "mist", "auto_align": true
}
```

- 时间单位为秒。镜头从 1 开始，按顺序无缝相接。首镜从 0 开始。修改片长时同步更新 total_duration，删除该字段也能按最后一镜计算。
- 无字图按 `frames_raw/shot_01.png`、`shot_02.png` 依次保存，画幅建议 16∶9。上半留白，弧线中央在 50.5% 高度，两侧落至 62% 到 65%。自动对齐只调整高度，无法从平直轮廓造出圆弧。已调好位置时使用 `auto_align: false`。
- `text_color` 可为 dark、light 或 auto。指定 `split_spire` 可沿中央间隔号拆成两翼，给主体留出空间。只想让视频镜头拆分时使用 `video_split`。末镜设置 `is_finale: true` 可让城市名渐显。
- 动效按画面材质选择。露珠与果实可用 dew、juice、condensation、zest、surface。山水可用 leaves、mist、ridge、lake、shore、surf、sea。其他可用 metal、lantern、nod、drum、steam、crab、scales、sway。动效是基于底图和预设的渲染，换图后请检查位置，尤其是浪线和露珠。通用 sea 会做水面动效，不会自动分割船体。

### 2. 制作本地动效版

```bash
python -m arcfilm render work/my-city --mode local --font "NotoSerifSC-Bold.otf"
```

两种制作模式都默认使用[青岛篇配乐](assets/default.m4a)，无需联网。20 秒成片直接复制 AAC 音轨，短片从头截取并在片尾淡出，长片按 20 秒循环。音乐来源见[第三方说明](THIRD_PARTY_NOTICES)，项目的 MIT 代码许可不包含音乐授权。发布或商用前请核实授权，或换用自己的配乐。

| 想要的效果 | 渲染时的参数 |
| --- | --- |
| 使用内置配乐 | 无需添加音频参数 |
| 换音乐或取用视频的音轨 | `--audio "music.wav"` 或 `--audio "reference.mp4"`，过长裁短，过短补静音 |
| 静音 | `--mute` |
| 保留音乐，去掉字幕 | `--clean`，省略 `--font` |

字体请使用有相应语种字形的本地文件。

### 3. 制作视频版

**已有视频**可以直接放进 `work/my-city/clips_override/shot_01.mp4` 等位置。只准备部分镜头也可以，程序会列出使用视频的镜头号。若全部镜头都提供视频，则无需底图。

**可选 H3 生成**使用 [秘塔 H3 接口](https://metaso.cn/minimax-h3/api-docs)。在本机配置环境变量 `METASO_API_KEY`。不要把密钥写入分镜或提交到 Git。没有密钥时可离线看计划。

```bash
python -m arcfilm h3 work/my-city
```

先核对 jobs。每个任务的 name 应唯一，shots 指向 1 至 9 张图，seconds 为 4 至 15 的整数，prompt 描述动作与时间段。模板把开头三镜合成一次 4 秒请求，片尾单独请求 4 秒。单图按首帧提交，多图按参考图提交。新项目请删掉不需要的任务，尤其是已有自备视频的镜头。**h3 以 jobs 为准，不会根据 clips_override 自动取消请求。**

只有准备好上传这些图文且接受报价后，才执行下方的付费命令。将 LIMIT 换成本批次可接受的总积分。预算检查按接口的预估值执行，最终以服务端结算为准。

```bash
python -m arcfilm h3 work/my-city --submit --budget LIMIT
```

任务和原片在 `jobs/<name>/`。保留 task.json，原命令可继续查询和下载，已有任务的报价计入本批上限。提交后未拿到任务号时请先在秘塔控制台核实，避免重复扣费。

检查原片中的实际切点。多镜任务的 ranges 按原片秒数填写每段的起止，如 `[[0,1.4],[1.5,2.7],[2.8,4]]`，可跳过叠影，省略时均分。片段按分镜帧数重新采样。最后执行合成。

```bash
python -m arcfilm render work/my-city --mode video --font "NotoSerifSC-Bold.otf"
```

镜头优先级依次是手工导入的片段、已下载的生成视频、本地动效。输出位于工作区的 output 子目录，含 MP4 与分镜预览 JPG。再次制作相同模式和字幕版本会更新同名输出。

## 在智能体里使用

把整个仓库放到智能体的技能目录，保留目录名 `arc-motion-film` 和入口 [SKILL.md](SKILL.md)，按上面说明安装运行依赖。可以这样描述需求。

> 用 $arc-motion-film 做一条茂名城市短片。先给我看 38 镜分镜，配弧形双语字幕。我想选本地动效或视频制作，先别提交付费任务。

## 测试和许可

在仓库根目录运行 `python -m unittest discover -s tests -v`。H3 测试使用模拟请求，不会消耗积分。

代码按 [MIT](LICENSE) 许可发布。复用部分的许可说明见 [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES)。使用自己的图片、音乐和字体时，请确认相应使用权限。
