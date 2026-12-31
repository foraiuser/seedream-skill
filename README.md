# Seedream Skill

基于火山引擎方舟 **Doubao Seedream 5.5** 的图片生成与编辑技能，提供命令行和 Agent 技能两种使用方式。默认模型为 `doubao-seedream-5-5-261028`。

## 整体功能

- **文生图** 按提示词生成海报、商品图、插画等图片。可选 1K、1.5K、2K，或指定像素尺寸，例如 16:9 的 `3840x2160`。
- **图生图与多图融合** 用一张参考图改风格、改材质或替换元素，也可传入最多 10 张参考图合成一张图片。
- **原生透明 PNG** 直接生成带 Alpha 通道的贴纸、图标和素材。
- **交互编辑** 用点、框或手绘标记定位局部区域，按文字要求修改。
- **图层拆分与 OCR** 将单张图拆为底图和独立图层，保留图层坐标，并可识别文字图层的内容、位置和样式。

## 快速开始

需要 Python 3.10 或更新版本，以及开通了对应模型的火山方舟 API Key。脚本使用 Python 标准库。

```bash
git clone https://github.com/foraiuser/seedream-skill.git
cd seedream-skill
```

在 Bash 或 Zsh 中输入方舟 API Key。输入时终端隐藏密钥。

```bash
printf 'Ark API Key: '
IFS= read -r -s ARK_API_KEY
export ARK_API_KEY
printf '\n'
```

从一条文生图命令开始。需要透明背景时，加入 `--background transparent` 并使用 PNG 格式。

```bash
python3 scripts/seedream.py generate \
  --prompt '清晨山谷中，一座被薄雾围绕的木屋，摄影风格' \
  --size 2K --format png --output cabin.png
```

也可通过 `config --api-key` 将 Key 保存到本机配置目录。

## 交互编辑

命令行用 `--point` 或 `--bbox` 指定区域，坐标按原图归一化到 `0–999`。

```bash
python3 scripts/seedream.py generate --image shoe.png \
  --bbox 220,470,760,720 --prompt '把鞋底改成冰蓝色，保留鞋面和背景' \
  --format png --output shoe-edited.png
```

需要在画布上操作时，运行 `python3 scripts/seedream.py studio`，在本地首页 `http://127.0.0.1:8765/` 点击「图片编辑」。上传图片后可点选、框选，或用画笔和箭头标注。生成后可对照原图与结果图、下载图片，也可在结果图上继续编辑。

![图片编辑工作台，深色画布显示框选的跑鞋示例，右侧是编辑和生成设置](docs/images/image-editor.png)

<details>
<summary>工作台首页截图</summary>

![Seedream Studio 首页，两张入口卡片通往图片编辑和图层编辑器](docs/images/studio-home.png)

</details>

## 图层拆分与 OCR

传入一张 JPEG 或 PNG，可自动拆分整图，也可指定要拆出的对象或区域。输出包括底图、带透明通道的各层 PNG 和图层 JSON。`--max-images` 是包含底图的最大输出数。

```bash
python3 scripts/seedream.py generate --image poster.png --layer-decomposition \
  --max-images 8 --text-recognition --format png --output poster.png
```

在工作台首页点击「图层编辑器」，或运行 `python3 scripts/seedream.py studio --layers` 直接打开。拆分后可拖动、缩放和隐藏图层，修改 OCR 文字或重绘选中的图层。可导出合成 PNG，也可下载 ZIP 并在工作台重新载入编辑状态。

![图层编辑器，左侧显示图层列表，右侧画布选中了翠鸟图层](docs/images/layer-editor.png)

两个编辑器顶部的「工作台」可返回首页。需要自动选择可用端口时，运行 `python3 scripts/seedream.py studio --port 0`。

## 安装为 Agent 技能

将整个目录放入客户端的技能目录，目录名使用 `seedream-image`。功能说明与参数见 [SKILL.md](SKILL.md) 和 [API 参考](references/api.md)。
