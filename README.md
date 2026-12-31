# Seedream Skill

基于火山引擎方舟 **Doubao Seedream 5.5** 的图片生成与编辑技能。默认模型为 `doubao-seedream-5-5-261028`。

## 图片生成

可以按文字提示生成商品图、海报、插画和封面，也可以从参考图生成新图。提示词用来明确主体、构图、材质、光影和画面中的文字。

### 准备环境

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

也可通过 `config --api-key` 将 Key 保存到本机配置目录。

### 文生图

用 `--prompt` 描述想要的画面。`--output` 指定本地保存路径。

```bash
python3 scripts/seedream.py generate \
  --prompt '深蓝色摄影棚里悬浮的银白跑鞋，半透明蓝紫气垫，写实产品摄影' \
  --size 1536x1024 --format jpeg --output sneaker.jpg
```

![Seedream 5.5 文生图示例：深蓝色摄影棚中悬浮的银白跑鞋](assets/studio-home/image-edit.jpg)

### 图生图与多图融合

传入一张 `--image` 时，可以保留参考图主体并调整风格、材质或场景。重复传入 `--image` 可以融合多张参考图，上限为 10 张。提示词里用「图1」「图2」明确各图的用途。

```bash
python3 scripts/seedream.py generate --image product.jpg --image background.jpg \
  --prompt '保留图1的产品形状和标签，放到图2的场景中，统一光影和透视' \
  --size 2K --format png --output product-scene.png
```

### 透明 PNG 和输出尺寸

使用 `--background transparent` 直接生成带 Alpha 通道的图标、贴纸或商品素材。5.5 支持 `1K`、`1.5K`、`2K` 档位，也可用 `--size` 指定像素，例如 16:9 的 `3840x2160`。

```bash
python3 scripts/seedream.py generate --prompt '一枚银蓝色纸飞机图标，边缘清晰' \
  --size 1K --background transparent --format png --output icon.png
```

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
