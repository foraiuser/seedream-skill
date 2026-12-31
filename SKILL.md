---
name: seedream-image
description: Generate and edit images with 火山引擎方舟 Doubao Seedream 5.5 (doubao-seedream-5-5-261028). Use for 文生图、图生图、多图融合、海报、商品图、插画、头像、封面、坐标局部编辑、透明 PNG、图层拆分、文字图层 OCR or other Seedream image deliverables. Supports up to 10 reference images and exact pixel sizes. Save the generated image locally or return it through the configured image tool.
---

# Seedream 5.5 / 5.0 pro 图片生成

默认用火山引擎方舟 Seedream 5.5 生成和编辑图片。普通生图每次生成一张，最多支持 10 张参考图。使用同步接口，脚本通过 Python 标准库下载结果。

## 适用场景

只要用户要的是"一张图片成品"，都用本 skill 直接出图，包括但不限于：

- **文生图**：插画、概念图、场景图、头像、表情包、背景图等。
- **海报 / Banner / 封面**：活动海报、宣传海报、Banner、公众号/社媒封面、PPT 配图等——直接把版式、文案、配色、比例写进 prompt，让模型一次出成品图。
- **电商 / 商品图**：商品主图、场景图、白底图、促销配图。
- **图生图（单图）**：改风格、改材质、改配色、局部编辑、扩图重绘。
- **多图融合（2~10 张）**：换装、换背景、元素合成（如"把图1的服装换成图2的"）。

## 只做这一件事：出图并返回

这个 skill 的职责很单一——**把用户的提示词 + 参考素材填进 API，等结果返回，直接把图片给用户**。

- ✅ 组织好 prompt（含版式/文案/比例/风格）与 `--image` 参考图 → 调 `generate` → 拿到图片 → 交付给用户。
- ❌ 不要做额外的事：不写 HTML/网页、不做本地拼版合成、不裁切/加水印/后期修图（水印用 `--watermark`）、不生成截图脚本、不额外产出说明性文件。
- 需要"海报"时也是**直接让模型生成一张海报图片**，而不是去搭页面或用绘图库拼图。
- 若用户明确要求上述额外加工，可另行沟通，但默认不主动做。

## 第一步（独立 CLI 使用时必做）：配置 API Key

启动 Studio 或运行生成命令前，先在本机配置 API Key。

检查 / 配置：
```bash
python3 scripts/seedream.py config --show          # 查看配置来源
python3 scripts/seedream.py config --api-key <火山方舟API Key>   # 保存
```
- Key 存到 `~/.trae/state/seedream-image/config.json`（权限 600），也可用环境变量 `ARK_API_KEY`。与 Seedance 视频用同一套 Ark Key。
- 获取地址：https://console.volcengine.com/ark/region:ark+cn-beijing/apiKey
- 若未配置就调用生成，脚本会直接报错并给出上面的提示。**不要把 Key 写进代码或提交到仓库。**

若 `config --show` 显示未配置，请用户在本机设置 `ARK_API_KEY` 或执行 `config --api-key`，然后再继续。

## 快速开始

文生图（生成后下载到本地）：
```bash
python3 scripts/seedream.py generate \
  --prompt "一只戴着宇航头盔的橘猫，漂浮在星空中，电影级光影，超写实" \
  --size 2K --output out.png --format png
```
不填 `--output` 时也会自动下载，文件名为 `seedream_<时间戳>.<格式>`。

海报（把版式/文案/配色/比例直接写进 prompt，让模型一次出成品海报图）：
```bash
python3 scripts/seedream.py generate \
  --prompt "竖版活动海报，主标题「夏日焕新季」放在顶部居中、粗体大字，副标题「全场低至5折」在下方；\
暖色调橙黄渐变背景，中央是清凉饮品与水果的写实静物，底部留出促销信息条；\
现代扁平商业设计，构图留白干净，比例 3:4" \
  --size 2K --output poster.png --format png
```
把海报文案放在 prompt 的「」里。用自然语言描述比例，或用 `--size` 指定精确像素。16:9 4K 使用 `--size 3840x2160`。

生成原生透明 PNG，把对象、边缘和背景要求写进 prompt：

```bash
python3 scripts/seedream.py generate --size 1K --background transparent \
  --prompt "一枚红色纸鹤图标，主体居中，轮廓清晰，透明背景" --output crane.png
```

## 模型选择

| 模型 | `--model` | Model ID | 普通生图 size |
|------|-----------|----------|---------------|
| Seedream 5.5（默认） | `5.5` | `doubao-seedream-5-5-261028` | `1K` / `1.5K` / `2K`，或有效像素 |
| Seedream 5.0 pro | `5.0` | `doubao-seedream-5-0-pro-260628` | `1K` / `1.5K` / `2K`，或有效像素 |

- 不传 `--model` 时使用 5.5。
- 5.5 普通生图总像素范围 `[921600, 8294400]`。高分辨率使用有效的 `WxH`，例如 `2880x2880` 或 `3840x2160`。
- `--model` 也接受完整模型 ID 或 Endpoint ID。

打开标注网页（用于自然语言里的“这里/框选区域/左下角物体”等局部编辑）：
```bash
python3 scripts/seedream.py mark --image ./input.png
```
页面打开后有两种模式：
- **坐标定位**：点选/框选要改的位置，页面生成可复制的 `generate --point/--bbox ...` 命令。
- **任意标记**：画笔/框选/箭头直接画在图片上，先下载 `seedream_marked_input.png`，再执行页面生成的命令。

网页只做标注和命令生成，不读取 API Key、不直接调用模型。

本地工作台支持图片编辑和图层拆分：
```bash
python3 scripts/seedream.py studio
```
命令默认打开 `http://127.0.0.1:8765/` 的工作台首页。点击「图片编辑」进入 `/studio`，可在内置示例上试点选、框选，或上传自己的图片。默认选中 5.5，可切换模型、输出尺寸和背景。API Key 由本地 Python 服务端读取。生成后可切换原图与结果图、下载结果，或在结果图上继续标注和编辑。

点击「图层编辑器」进入 `/studio/layers`。页面会打开一张内置示例，可直接试拖动和缩放。上传 JPEG 或 PNG 后可自动拆分，也可填写拆分要求，或在「原图」视图点选、框选。5.5 支持设置输出上限和识别文字图层。

两个编辑器顶部的「工作台」可返回首页。运行 `python3 scripts/seedream.py studio --layers` 可直接打开图层编辑器。

在图层列表或合成画布上选择图层，拖动图层调整位置，拖拽角点或滚轮调整大小。用侧栏切换可见性、修改 OCR 文字或重绘选中图层。导出合成 PNG，或下载包含图层图片、位置信息和 OCR 编辑状态的 ZIP。可在此工作台重新打开导出的 ZIP。

## 生成模式

| 模式 | 参考图 | 说明 |
|------|--------|------|
| 文生图 | 无 | 纯文字生成一张图 |
| 单图生图 | `--image 1 张` | 基于一张图编辑/改风格/改材质等，生成一张图 |
| 多图生图 | `--image 2~10 张` | 多图融合（如"把图1的衣服换成图2的"），生成一张图 |
| 坐标交互编辑 | `--image 1 张` + `--point` / `--bbox` | 精准指定点/框区域，仅修改标注位置 |
| 图层拆分 | `--image 1 张` + `--layer-decomposition` | 5.5 产出 1 张底图和最多 99 个图层，可输出富文本 OCR |

单图/多图示例：
```bash
# 单图生图
python3 scripts/seedream.py generate \
  --prompt "保持人物姿势不变，把服装材质改成透明水流质感" \
  --image ./model.png --output edited.png --format png

# 多图融合
python3 scripts/seedream.py generate \
  --prompt "将图1人物的服装换为图2的服装" \
  --image ./person.png --image ./cloth.png --output fused.png --format png

# 坐标交互编辑（官方 0~999 坐标）
python3 scripts/seedream.py generate \
  --image ./room.png \
  --bbox 560,420,760,680 \
  --prompt "把框选区域里的椅子换成红色单人沙发，保持光影和透视一致" \
  --output edited.png --format png

# 像素坐标自动换算到 0~999（本地图片可自动读取尺寸）
python3 scripts/seedream.py generate \
  --image ./room.png --pixel-coords \
  --bbox 1200,800,1680,1260 \
  --prompt "把框选区域里的椅子换成红色单人沙发" \
  --output edited.png
```
5.5 和 5.0 Pro 都支持坐标交互编辑。`--point/--bbox` 默认使用 `0~999` 归一化坐标。加 `--pixel-coords` 时可输入原图像素坐标，脚本自动换算。坐标编辑使用 1 张 `--image` 作为图1。

若用户只用自然语言说“改这里/把左下角这个换掉/在这个位置加东西”但没有坐标，应先运行 `mark --image <图片>` 弹出标注页。需要精准定位时用“坐标定位”；需要涂鸦、圈选、箭头提示时用“任意标记”。
若用户希望在网页里直接上传图片、标注、点击生成并查看结果，应运行 `studio`，不要使用静态 `mark` 页面。

## 图层拆分（layer decomposition）

用 `--layer-decomposition` 把单张图拆成一张底图和多个图层。每层返回叠放顺序、边界框、名称和描述。

```bash
# 自动全拆（不传 prompt，模型识别所有主要元素）
python3 scripts/seedream.py generate \
  --image ./poster.png --layer-decomposition \
  --output poster_layers.png

# 自然语言指定要拆的元素
python3 scripts/seedream.py generate \
  --image ./poster.png --layer-decomposition \
  --max-images 6 --text-recognition \
  --prompt "把所有文字和那只鹦鹉各自拆成独立图层" \
  --output poster_layers.png

# 坐标精准拆分（复用 --point/--bbox，0~999 归一化坐标）
python3 scripts/seedream.py generate \
  --image ./poster.png --layer-decomposition \
  --bbox 180,64,812,198 --bbox 347,305,642,997 \
  --output poster_layers.png
```

要点：
- **输入 1 张 JPEG 或 PNG**（本地或 URL），不超过 30 MB，总像素 `[262144, 36000000]`，宽高比 `[1/16, 16]`。
- **prompt 可选**：不传=自动全拆；传自然语言=按语义拆；传 `--point/--bbox`=按坐标拆（可配合 `--pixel-coords`）。
- **`--size` 用图层拆分专属档位**：`1K` / `1.5K` / `2K` / `auto`，默认 `auto`（按输入图尺寸自适应）。
- **`--format` 只控制底图格式**；各图层固定输出 PNG（带透明通道）。
- 5.5 的 `--max-images` 取值 `2~100`，包含底图，省略时服务端默认 `30`。请求按该值预扣 IPM。5.0 Pro 最多输出 1 张底图和 16 个图层。
- 5.5 的 `--text-recognition` 返回规整文字的文本、位置和样式。艺术字、手写字和非文字图层通常无 OCR 字段。
- 输出自动下载。`--output x.png` 生成 `x_base.<底图格式>`、`x_layer1.png` 等，并将 `z_index`、`bounding_box`、`name`、`description` 和 `text_recognition` 等已返回字段写入 `x.layers.json`。
- 不支持组图生成、联网搜索、流式输出（传了会报错）。

## 生成参数（generate）

| 参数 | 默认 | 说明 |
|------|------|------|
| `--prompt` | 必填* | 提示词；建议 ≤300 汉字。*仅图层拆分模式下可省略 |
| `--image PATH_or_URL` | — | 参考图，可重复，最多 10 张（本地路径或 URL，本地自动转 base64） |
| `--layer-decomposition` | 关 | 图层拆分模式（仅 1 张 image；size 用 1K/1.5K/2K/auto） |
| `--point x,y` | — | 交互编辑/图层拆分点选坐标，可重复；默认 0~999 坐标 |
| `--bbox x1,y1,x2,y2` | — | 交互编辑/图层拆分框选坐标，可重复；默认 0~999 坐标 |
| `--pixel-coords` | 关 | 将 `--point/--bbox` 解释为原图像素坐标并换算到 0~999 |
| `--image-size WxH` | — | `--pixel-coords` 且图片不是本地文件时，手动指定原图尺寸 |
| `--model` | 5.5 | `5.5`（默认）/ `5.0`，也可传模型 ID 或 Endpoint ID |
| `--size` | 生图 `2K` / 拆分 `auto` | 生图用 `1K`、`1.5K`、`2K` 或有效 `WxH`。图层拆分用 `1K`、`1.5K`、`2K` 或 `auto` |
| `--output` / `-o` | 自动命名 | 下载到本地路径；不填按时间戳自动命名并下载；多图结果自动加 `_0/_1` 后缀 |
| `--format` | `jpeg` | `jpeg` / `png`，透明背景时默认 `png` |
| `--background` | 由模型决定 | 普通生图的 `auto`、`opaque` 或 `transparent`。5.0 Pro 支持 `opaque` 或带 Alpha 单图编辑的 `transparent` |
| `--max-images` | `30`（服务端） | 5.5 图层拆分的最大输出数，含底图 |
| `--text-recognition` | 关 | 5.5 图层拆分时返回富文本 OCR |
| `--seed` | — | 兼容历史调用。5.5 官方 API 未承诺种子复现 |
| `--watermark` | 关 | 加水印 |
| `--b64` | 关 | 用 base64 返回并直接落地（内网无法访问返回 URL 时用） |
| `--dry-run` | 关 | 打印最终请求体（图片 data URL 脱敏），不调用 API |
| `--insecure` | 关 | 显式跳过 TLS 证书校验 |
| `--secure` | 开 | 校验 TLS 证书 |

## 说明与排错

- 这是同步接口：`generate` 一步返回，不需要 submit/poll。响应含 `data[].url` 和 `usage`。
- 返回的 TOS 图片 URL 有时效，脚本默认会立即下载到本地；也可用 `--b64` 直接拿图片数据落地。
- 精确尺寸同时受总像素和宽高比约束。5.5 为 `[921600, 8294400]`，5.0 Pro 为 `[921600, 4624220]`，宽高比均为 `[1/16, 16]`。
- CLI 和 Studio 默认校验 TLS 证书。若证书校验失败，检查系统 CA 或 `SSL_CERT_FILE`。
- 提示词/输出需合规；触发 `PolicyViolation` 时弱化对特定 IP/真人的高相似度描述。
- 完整字段、端点、尺寸约束、响应结构见 `references/api.md`。
