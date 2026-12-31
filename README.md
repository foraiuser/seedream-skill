# Seedream Skill

基于火山引擎方舟 **Doubao Seedream 5.5** 的图片生成与编辑技能，附带本地浏览器工作台。可用命令行文生图、融合参考图、生成透明 PNG，也可在画布中圈选局部、重绘或拆分图层。

## 本地工作台

### 工作台首页

启动后打开 `http://127.0.0.1:8765/`。点击卡片进入「图片编辑」或「图层编辑器」，两个编辑器顶部均可返回首页。

![Seedream Studio 首页，两张入口卡片通往图片编辑和图层编辑器](docs/images/studio-home.png)

### 图片编辑

上传或拖入图片，在画布上点选、框选，或用画笔和箭头标记区域。填写编辑要求后生成结果，可切换原图与结果图、下载图片，或在结果图上继续标注。

![图片编辑工作台，深色画布显示框选的跑鞋示例，右侧是编辑和生成设置](docs/images/image-editor.png)

### 图层编辑器

上传图片即可拆分整图，也可指定元素或在原图上标注。拆出的底图和前景图层按原位置叠放，可拖拽、缩放、切换可见性、编辑识别出的文字，或重绘选中的图层。支持导出合成 PNG，也可下载 ZIP 并重新载入编辑状态。

![图层编辑器，左侧显示图层列表，右侧画布选中了翠鸟图层](docs/images/layer-editor.png)

## 启动

需要 Python 3.10 或更新版本、支持 Canvas 的现代浏览器，以及已开通对应模型的方舟 API Key。脚本使用 Python 标准库。

```bash
git clone https://github.com/foraiuser/seedream-skill.git
cd seedream-skill
```

在 Bash 或 Zsh 中输入方舟 API Key 并启动工作台。输入时终端隐藏密钥。

```bash
printf 'Ark API Key: '
IFS= read -r -s ARK_API_KEY
export ARK_API_KEY
printf '\n'
python3 scripts/seedream.py studio
```

也可通过 `config --api-key` 将 Key 保存到本机配置目录。工作台从服务端读取 Key。

```bash
python3 scripts/seedream.py studio --layers  # 直接打开图层编辑器
python3 scripts/seedream.py studio --port 0  # 自动选择可用端口
```

## CLI 示例

```bash
# 生成原生透明 PNG
python3 scripts/seedream.py generate --prompt '一枚银蓝色的纸飞机图标' \
  --size 1K --background transparent --output icon.png

# 拆出图层并保存 OCR 文本和位置
python3 scripts/seedream.py generate --image poster.png --layer-decomposition \
  --max-images 8 --text-recognition --format png --output poster.png
```

作为 Agent 技能安装时，将整个目录放入客户端的技能目录，目录名使用 `seedream-image`。功能说明与参数见 [SKILL.md](SKILL.md) 和 [API 参考](references/api.md)。
