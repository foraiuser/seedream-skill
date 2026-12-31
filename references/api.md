# Seedream 5.5 图片生成 API 参考

火山引擎 Ark（方舟）图片生成接口。`scripts/seedream.py` 已封装以下调用，通常无需手写。

官方资料见 [图片生成 API](https://docs.volcengine.com/docs/ark/image-generation-api?lang=zh) 和 [Seedream 5.5 教程](https://docs.volcengine.com/docs/ark/seedream-5-5?lang=zh)。

## 目录
- [认证与配置](#认证与配置)
- [端点](#端点)
- [模型](#模型)
- [请求体字段](#请求体字段)
- [尺寸 size](#尺寸-size)
- [参考图传入方式](#参考图传入方式)
- [本地标注页 mark](#本地标注页-mark)
- [本地工作台 studio](#本地工作台-studio)
- [交互坐标编辑](#交互坐标编辑)
- [图层拆分 layer_decomposition](#图层拆分-layer_decomposition)
- [响应结构](#响应结构)
- [常见错误](#常见错误)

## 认证与配置
- 认证方式：`Authorization: Bearer <ARK_API_KEY>`（Header）。与 Seedance 视频用同一套 Ark API Key。
- API Key 获取：https://console.volcengine.com/ark/region:ark+cn-beijing/apiKey
- Key 存储：`~/.trae/state/seedream-image/config.json`（权限 600），或环境变量 `ARK_API_KEY`。
- Base URL：`https://ark.cn-beijing.volces.com/api/v3`

## 端点
| 操作 | 方法 | 路径 | 说明 |
|------|------|------|------|
| 生成图片 | POST | `/images/generations` | **同步**接口，直接返回图片 URL，无需轮询 |

## 模型
| 模型 ID | 说明 |
|---------|------|
| `doubao-seedream-5-5-261028` | Seedream 5.5（本 skill 默认） |
| `doubao-seedream-5-0-pro-260628` | Seedream 5.0 pro（`--model 5.0` 可选） |

5.5 / 5.0 pro 能力：文生图、单图生图、多图生图（2~10 张参考）——**均生成单张图**。
不支持组图生成（`sequential_image_generation`）、联网搜索、流式输出（那些是 5.0 lite / 4.5 / 4.0 的能力）。

## 请求体字段
```json
{
  "model": "doubao-seedream-5-5-261028",
  "prompt": "提示词",
  "image": "https://.../ref.png",
  "size": "2K",
  "output_format": "jpeg",
  "response_format": "url",
  "watermark": false
}
```

| 字段 | 类型 | 必选 | 说明 |
|------|------|------|------|
| `model` | string | 是 | 模型 ID |
| `prompt` | string | 是 | 提示词，中英文均可；建议 ≤300 汉字/600 英文单词，过长模型易忽略细节 |
| `image` | string 或 array | 否 | 参考图。**单图=字符串，多图（2~10）=字符串数组**。不传即纯文生图 |
| `size` | string | 否 | 普通生图默认 `2K`，图层拆分默认 `auto` |
| `output_format` | string | 否 | `jpeg` 或 `png`。5.5 API 默认 PNG，本 CLI 普通生图默认 JPEG |
| `background` | string | 否 | `auto` 按提示词和格式判断，`opaque` 为不透明，`transparent` 输出 RGBA PNG。仅普通生图允许 |
| `response_format` | string | 否 | `url`（默认，返回有效期 24 小时的下载链接）或 `b64_json` |
| `watermark` | boolean | 否 | 本 CLI 默认传 `false` |

Seedream 5.5 支持透明文生图和最多 10 张参考图的透明图生图。5.0 Pro 要求单张带 Alpha 通道的参考图。CLI 的 `--background transparent` 自动选 PNG，显式指定 JPEG 会报错。`--seed` 为历史调用保留，5.5 官方接口未提供可复现保证。

## 本地标注页 mark

当用户不知道坐标、只说“这里/这个位置/框选区域”时，先打开标注页：
```bash
python3 scripts/seedream.py mark --image ./input.png
```

`mark` 会生成一个自包含 HTML 并尝试用浏览器打开。页面支持：
- 点选：输出 `--point x,y`
- 框选：输出 `--bbox x1,y1,x2,y2`
- 画笔/箭头/任意标记：导出带标记的 `seedream_marked_input.png`
- 自动生成完整 `python3 scripts/seedream.py generate ...` 命令

页面不调用 API、不读取 API Key。坐标定位模式把用户标注转换成官方 `0~999` 坐标；任意标记模式会把标记画到图片上，再用标记图作为 `--image`。当前仅支持本地 jpg/jpeg/png/gif/webp。

## 本地工作台 studio

需要在网页里直接生成并预览结果时，启动本地工作台：
```bash
python3 scripts/seedream.py studio
```

行为：
- 监听 `127.0.0.1:8765`，默认打开工作台首页 `/`。首页链接到图片编辑 `/studio` 和图层编辑器 `/studio/layers`，两页的「工作台」链接返回首页。
- 浏览器负责上传图片、点选/框选/画笔/箭头、参数选择和结果展示。
- Python 本地服务读取 `~/.trae/state/seedream-image/config.json` 或 `ARK_API_KEY`，再调用 Ark；API Key 不下发到浏览器。
- 支持原图/结果图切换，继续在结果图上标注再生成。
- 「图层编辑器」位于 `/studio/layers`。支持整图、描述或点选/框选拆分，再按图层边界框在画布上合成。5.5 提供输出数上限、OCR 和透明图层重绘。可导出合成 PNG，或用结果 ZIP 保存并恢复图层图片、位置、可见性和文字编辑。
- Debug 开关会在页面展示脱敏后的 Ark 请求和原始响应。

可选参数：
```bash
python3 scripts/seedream.py studio --port 0      # 自动选择端口
python3 scripts/seedream.py studio --port 8787   # 指定端口
```

## 交互坐标编辑

Seedream 5.5 和 5.0 Pro 支持通过点选/框选坐标做局部编辑。坐标相对于图1，范围为 `0~999`，左上角为 `0,0`，右下角接近 `999,999`。

两类标记：
```text
图1<point>500 420</point>
图1<bbox>120 300 620 760</bbox>
```

`scripts/seedream.py` 封装了这套 prompt 模板：
```bash
python3 scripts/seedream.py generate \
  --image ./input.png \
  --point 500,420 \
  --bbox 120,300,620,760 \
  --prompt "把框选区域里的杯子替换成透明玻璃花瓶"
```

最终会拼成类似：
```text
请根据图1完成精准图片编辑。交互坐标定位（相对于图1，坐标范围0至999）：
图1<point>500 420</point>；图1<bbox>120 300 620 760</bbox>。
请严格以这些坐标定位编辑目标。
用户要求：把框选区域里的杯子替换成透明玻璃花瓶。
仅修改坐标所指区域；保持构图、人物身份和未指定区域与原图一致，使结果自然融合。
```

参数说明：
- `--point x,y`：点选标记，可重复。
- `--bbox x1,y1,x2,y2`：框选标记，可重复，要求 `x1<x2` 且 `y1<y2`。
- 默认坐标就是官方 `0~999` 归一化坐标。
- 加 `--pixel-coords` 后，`--point/--bbox` 解释为原图像素坐标，脚本会按图片尺寸换算到 `0~999`。
- 本地 jpg/jpeg/png/gif/webp 可自动读取尺寸；若 `--image` 是 URL 或 data URL，可用 `--image-size WxH` 指定原图尺寸。
- 坐标编辑要求且仅支持 1 张 `--image` 作为图1，最多 20 个标注。

## 图层拆分 layer_decomposition

在 `POST /images/generations` 里传 `layer_decomposition: true`，或用 `generate --layer-decomposition`。5.5 输出 1 张底图和最多 99 个图层，5.0 Pro 输出 1 张底图和最多 16 个图层。

请求体（图层拆分特有/差异字段）：

| 字段 | 类型 | 必选 | 说明 |
|------|------|------|------|
| `layer_decomposition` | boolean | 否 | 传 `true` 开启图层拆分 |
| `image` | string | 是 | 一张 JPEG 或 PNG（base64 或 URL），≤30 MB，总像素 `[262144, 36000000]`，宽高比 `[1/16, 16]` |
| `prompt` | string | 否 | 省略时自动拆分。也可按语义或 `<point>` / `<bbox>` 坐标拆分 |
| `size` | string | 否 | `1K`、`1.5K`、`2K` 或 `auto`（默认） |
| `output_format` | string | 否 | 控制底图格式 `jpeg` 或 `png`，各图层固定为透明 PNG |
| `layer_decomposition_options.max_images` | integer | 否 | 仅 5.5，含底图的输出上限 `2~100`，默认 `30`。对应 CLI `--max-images` |
| `layer_decomposition_options.text_recognition` | boolean | 否 | 仅 5.5，默认 `false`。对应 CLI `--text-recognition` |

图层输出已有透明通道。请求体应省略 `background`、`sequential_image_generation`、`sequential_image_generation_options`、`tools` 和 `stream`。

响应（图层拆分新增字段）：`data` 数组第一个元素为底图（`z_index=0`，不含 bounding_box/name/description），其余按 `z_index` 递增为各图层。

| 字段 | 说明 |
|------|------|
| `data[].z_index` | 叠放顺序，0=底图（最底层），越大越上层 |
| `data[].bounding_box.absolute` | `[x1,y1,x2,y2]` 底图坐标系绝对像素坐标（左上角原点）|
| `data[].bounding_box.normalized` | `[x1,y1,x2,y2]` 归一化到 `[0,1000]` 的整数坐标 |
| `data[].name` | 图层名称（模型生成）|
| `data[].description` | 图层详细描述 |
| `data[].text_recognition` | 开启 OCR 后，规整文字图层会返回 `text`、`lines[]` 和每行的 `runs[]`，含位置与样式 |

`scripts/seedream.py` 自动落地全部结果。底图存 `<root>_base.<fmt>`，各图层存 `<root>_layer<z>.png`，图层信息和 OCR 原始结构写入 `<root>.layers.json`。未传 `--output` 时使用 `seedream_layer_<时间戳>` 作为 `<root>`。

请求示例：
```bash
python3 scripts/seedream.py generate \
  --image ./poster.png --layer-decomposition \
  --bbox 180,64,812,198 --bbox 347,305,642,997 \
  --size 2K --max-images 6 --text-recognition --format png --output poster.png
```

## 尺寸 size
两种方式，二选一：
1. **指定分辨率档位** + 在 prompt 里用自然语言描述宽高比/形状/用途，由模型判断实际大小：
   - Seedream 5.5：`1K`、`1.5K`、`2K`
   - Seedream 5.0 Pro：`1K`、`1.5K`、`2K`
2. **指定精确宽高像素**，格式 `WxH`。总像素与宽高比须同时满足约束。
   - Seedream 5.5 总像素 `[921600, 8294400]`，支持 `2880x2880` 或 16:9 4K `3840x2160`。
   - Seedream 5.0 Pro 总像素 `[921600, 4624220]`。
   - 宽高比均为 `[1/16, 16]`。图层拆分使用独立的尺寸档位。

## 参考图传入方式
`scripts/seedream.py` 的 `--image` 支持三种输入，自动归一化：
1. **本地文件路径** —— 自动读取转 `data:<mime>;base64,...`。
2. **公网 http(s) URL** —— 直接传入（需公网可达）。
3. **已是 `data:` 的 URL** —— 原样传入。

支持本地类型：jpg/jpeg/png/gif/webp。
- 传 1 张 → `image` 为字符串（单图生图，如改材质/改风格/局部编辑）。
- 传 2~10 张 → `image` 为数组（多图生图/融合，如"把图1的服装换成图2的"）。

## 响应结构
非流式响应：
```json
{
  "model": "doubao-seedream-5-5-261028",
  "created": 1757323224,
  "data": [
    { "url": "https://...", "size": "1760x2368" }
  ],
  "usage": { "generated_images": 1, "output_tokens": 16280, "total_tokens": 16280 }
}
```
- `data[].url`：图片链接（`response_format=url` 时），TOS 链接有时效，建议尽快下载。
- `data[].b64_json`：base64 图片（`response_format=b64_json` 时）。
- `output_tokens` 计费逻辑：`sum(图片长*宽)/256` 取整。

CLI 默认落地规则：
- 普通生成未传 `--output`：自动保存为 `seedream_<时间戳>.<格式>`。
- 图层拆分未传 `--output`：自动保存底图、全部 PNG 图层及 `seedream_layer_<时间戳>.layers.json`。
- `--output` 只用于覆盖输出文件名/前缀，不再控制是否下载。

## 常见错误
| 现象 | 原因 | 处理 |
|------|------|------|
| HTTP 401 / API key format is incorrect | Key 缺失或错误 | 重新 `config --api-key` 或检查 `ARK_API_KEY` |
| `CERTIFICATE_VERIFY_FAILED` | 本机 TLS 证书问题 | 检查系统 CA 或 `SSL_CERT_FILE` |
| size 相关报错 | size 档位无效或尺寸越界 | 使用 `1K`、`1.5K`、`2K` 或有效的 `WxH`，图层可用 `auto` |
| 内容审核 / PolicyViolation | 提示词或输出触发合规策略 | 调整提示词，弱化对特定 IP/真人的高相似度描述 |
| 参考图报"不是有效 URL 也不是本地文件" | 路径拼写错误 | 确认本地路径存在或换成 http(s) URL |
