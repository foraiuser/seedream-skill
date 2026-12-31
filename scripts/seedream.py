#!/usr/bin/env python3
"""Seedream 5.5 / 5.0 pro 图片生成 CLI（火山引擎 Ark，纯标准库实现）。

功能：
    config    保存 / 查看 API Key（存到 ~/.trae/state/seedream-image/config.json）
    generate  文生图 / 图生图（单图或多图参考），同步返回，自动下载

图片生成是同步接口（不像视频要轮询）：一次请求，几秒~几十秒后直接返回图片 URL。

参考图（--image）支持：本地文件路径、http(s) URL、data base64。
本地文件会自动转成 base64 data URL。普通生图最多使用 10 张参考图，生成单张图片。

依赖：仅 Python 标准库。API Key 从配置文件或环境变量 ARK_API_KEY 读取。
"""

import argparse
import base64
import hmac
import struct
import html
import json
import os
import secrets
import shutil
import ssl
import sys
import time
import urllib.request
import urllib.error
import http.server
import socketserver
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

BASE_URL = "https://ark.cn-beijing.volces.com/api/v3"
MODEL_SEEDREAM_55 = "doubao-seedream-5-5-261028"
MODEL_SEEDREAM_50 = "doubao-seedream-5-0-pro-260628"
DEFAULT_MODEL = MODEL_SEEDREAM_55
MODEL_ALIASES = {
    "5.5": MODEL_SEEDREAM_55,
    "5.5-pro": MODEL_SEEDREAM_55,
    "seedream-5.5": MODEL_SEEDREAM_55,
    "seedream5.5": MODEL_SEEDREAM_55,
    MODEL_SEEDREAM_55: MODEL_SEEDREAM_55,
    "5.0": MODEL_SEEDREAM_50,
    "5.0-pro": MODEL_SEEDREAM_50,
    "seedream-5.0": MODEL_SEEDREAM_50,
    "seedream5.0": MODEL_SEEDREAM_50,
    MODEL_SEEDREAM_50: MODEL_SEEDREAM_50,
}


def resolve_model(value: str) -> str:
    """Resolve a friendly model alias; unknown values pass through."""
    v = (value or "").strip()
    return MODEL_ALIASES.get(v.lower(), v or DEFAULT_MODEL)


def validate_size_for_model(model: str, size: str, layer_mode: bool = False) -> None:
    s = (size or "").strip().lower()
    allowed = {"1k", "1.5k", "2k"}
    if layer_mode:
        if s not in allowed | {"auto"}:
            raise ValueError("图层拆分的 size 仅支持 1K、1.5K、2K 或 auto")
        return
    if model != MODEL_SEEDREAM_55:
        return
    if s in allowed:
        return
    if "x" in s:
        try:
            w, h = (int(x) for x in s.split("x", 1))
        except ValueError:
            raise ValueError(f"Seedream 5.5 的 size 格式无效：{size}（用 1K/1.5K/2K 或 WxH）")
        product = w * h
        if w <= 0 or h <= 0 or not (921600 <= product <= 8294400):
            raise ValueError(
                f"Seedream 5.5 的总像素范围是 921600~8294400，当前 {w}x{h}={product}"
            )
        if not (1 / 16 <= w / h <= 16):
            raise ValueError(f"Seedream 5.5 的宽高比范围是 1/16~16，当前 {w}x{h}")
        return
    raise ValueError(
        f"Seedream 5.5 不支持 size={size}。"
        "请用 1K/1.5K/2K 或有效 WxH；需要 16:9 4K 时用 3840x2160"
    )

STATE_DIR = os.path.join(
    os.environ.get("TRAE_STATE_HOME", os.path.expanduser("~/.trae/state")),
    "seedream-image",
)
CONFIG_PATH = os.path.join(STATE_DIR, "config.json")

IMAGE_MIME = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "gif": "image/gif",
    "webp": "image/webp",
}

MAX_ANNOTATIONS = 20

MARK_HTML_TEMPLATE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Seedream 标注页</title>
<style>
* { box-sizing: border-box; }
body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; color: #17202a; background: #f6f7f9; }
.app { display: grid; grid-template-columns: minmax(0, 1fr) 380px; min-height: 100vh; }
.stage { padding: 20px; display: flex; align-items: center; justify-content: center; overflow: auto; background: #eef1f5; }
.canvas-wrap { position: relative; max-width: 100%; max-height: calc(100vh - 40px); box-shadow: 0 8px 28px rgba(20, 30, 50, .12); background: white; }
img, canvas { display: block; max-width: min(100%, calc(100vw - 440px)); max-height: calc(100vh - 40px); }
canvas { position: absolute; inset: 0; cursor: crosshair; }
.panel { padding: 18px; background: white; border-left: 1px solid #e1e5ea; overflow: auto; }
h1 { margin: 0 0 14px; font-size: 18px; }
.row { display: flex; gap: 8px; margin: 10px 0; flex-wrap: wrap; }
button { border: 1px solid #cbd3dd; background: #fff; padding: 8px 10px; border-radius: 6px; cursor: pointer; font-size: 13px; }
button.active { border-color: #1f6feb; background: #eaf2ff; color: #0b57d0; }
textarea, input, pre, select { width: 100%; border: 1px solid #ccd4de; border-radius: 6px; padding: 9px; font: 13px ui-monospace, SFMono-Regular, Menlo, monospace; }
textarea { min-height: 92px; font-family: inherit; resize: vertical; }
label { display: block; margin: 12px 0 6px; font-size: 13px; color: #425466; }
pre { white-space: pre-wrap; word-break: break-all; background: #f8fafc; max-height: 220px; overflow: auto; }
.hint { font-size: 12px; color: #6b7785; line-height: 1.5; }
.pill { display: inline-block; margin: 2px 4px 2px 0; padding: 3px 7px; border-radius: 999px; background: #edf2f7; font-size: 12px; }
.danger { color: #b42318; }
@media (max-width: 900px) { .app { grid-template-columns: 1fr; } .panel { border-left: 0; border-top: 1px solid #e1e5ea; } img, canvas { max-width: calc(100vw - 40px); } }
</style>
</head>
<body>
<div class="app">
  <main class="stage">
    <div class="canvas-wrap" id="wrap">
      <img id="img" src="__IMAGE_DATA__" alt="source">
      <canvas id="canvas"></canvas>
    </div>
  </main>
  <aside class="panel">
    <h1>Seedream 标注编辑</h1>
    <label>编辑方式</label>
    <div class="row">
      <button id="coordModeBtn" class="active">坐标定位</button>
      <button id="markModeBtn">任意标记</button>
    </div>
    <div class="row">
      <button id="pointBtn" class="active">点选</button>
      <button id="bboxBtn">框选</button>
      <button id="brushBtn">画笔</button>
      <button id="arrowBtn">箭头</button>
      <button id="undoBtn">撤销</button>
      <button id="clearBtn">清空</button>
    </div>
    <div class="row" id="styleRow">
      <label style="flex:1;margin:0">颜色<input id="colorInput" type="color" value="#1f6feb"></label>
      <label style="flex:1;margin:0">线宽<input id="widthInput" type="range" min="2" max="40" value="8"></label>
    </div>
    <p class="hint" id="modeHint">坐标定位：点选/框选后输出 --point / --bbox。只生成命令，不会调用 API 或读取 Key。</p>

    <label>编辑要求</label>
    <textarea id="prompt">把框选区域里的物体替换成你想要的内容，保持光影和透视一致</textarea>

    <label>输出文件名</label>
    <input id="output" value="edited.png">

    <label>标注 / 说明</label>
    <pre id="annotations">（暂无）</pre>

    <label>复制这条命令执行</label>
    <pre id="command"></pre>
    <div class="row">
      <button id="copyCmd">复制命令</button>
      <button id="copyPrompt">复制 prompt</button>
      <button id="downloadMarked">下载标记图</button>
    </div>
    <p class="hint">图片路径：<span class="pill">__IMAGE_PATH__</span></p>
    <p class="hint danger" id="status"></p>
  </aside>
</div>
<script>
const imagePath = "__IMAGE_PATH_JS__";
const img = document.getElementById("img");
const canvas = document.getElementById("canvas");
const ctx = canvas.getContext("2d");
const promptInput = document.getElementById("prompt");
const outputInput = document.getElementById("output");
const annotationsEl = document.getElementById("annotations");
const commandEl = document.getElementById("command");
const statusEl = document.getElementById("status");
const modeHint = document.getElementById("modeHint");
const colorInput = document.getElementById("colorInput");
const widthInput = document.getElementById("widthInput");
const downloadMarkedBtn = document.getElementById("downloadMarked");
let mode = "coordinate";
let tool = "point";
let marks = [];
let dragStart = null;
let activePath = null;
const markedFileName = "seedream_marked_input.png";

function coord(v) { return Math.max(0, Math.min(999, Math.round(v * 1000))); }
function relPoint(evt) {
  const r = canvas.getBoundingClientRect();
  const x = (evt.clientX - r.left) / r.width;
  const y = (evt.clientY - r.top) / r.height;
  if (x < 0 || x > 1 || y < 0 || y > 1) return null;
  return { x, y };
}
function markToArg(m) {
  if (m.type === "point") return `--point ${m.x},${m.y}`;
  if (m.type === "bbox") return `--bbox ${m.x1},${m.y1},${m.x2},${m.y2}`;
  return "";
}
function markToTag(m) {
  if (m.type === "point") return `图1<point>${m.x} ${m.y}</point>`;
  if (m.type === "bbox") return `图1<bbox>${m.x1} ${m.y1} ${m.x2} ${m.y2}</bbox>`;
  if (m.type === "brush") return `画笔标记（${m.points.length}点）`;
  if (m.type === "arrow") return `箭头标记`;
  return "标记";
}
function shellQuote(s) {
  return "'" + String(s).replace(/'/g, "'\\\\''") + "'";
}
function resize() {
  const r = img.getBoundingClientRect();
  canvas.width = Math.round(r.width * devicePixelRatio);
  canvas.height = Math.round(r.height * devicePixelRatio);
  canvas.style.width = r.width + "px";
  canvas.style.height = r.height + "px";
  ctx.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0);
  draw();
}
function draw(temp) {
  const r = canvas.getBoundingClientRect();
  ctx.clearRect(0, 0, r.width, r.height);
  const drawOne = (m, color) => {
    ctx.save();
    ctx.strokeStyle = m.color || color;
    ctx.fillStyle = m.color || color;
    ctx.lineWidth = m.width || 3;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    if (m.type === "point") {
      const x = m.x / 999 * r.width, y = m.y / 999 * r.height;
      ctx.beginPath(); ctx.arc(x, y, 7, 0, Math.PI * 2); ctx.fill();
    } else if (m.type === "bbox") {
      const x1 = m.x1 / 999 * r.width, y1 = m.y1 / 999 * r.height;
      const x2 = m.x2 / 999 * r.width, y2 = m.y2 / 999 * r.height;
      ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);
    } else if (m.type === "brush") {
      ctx.beginPath();
      m.points.forEach((p, i) => {
        const x = p.x * r.width, y = p.y * r.height;
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      });
      ctx.stroke();
    } else if (m.type === "arrow") {
      const a = m.points[0], b = m.points[m.points.length - 1];
      const ax = a.x * r.width, ay = a.y * r.height, bx = b.x * r.width, by = b.y * r.height;
      ctx.beginPath(); ctx.moveTo(ax, ay); ctx.lineTo(bx, by); ctx.stroke();
      const angle = Math.atan2(by - ay, bx - ax), len = 18;
      ctx.beginPath();
      ctx.moveTo(bx, by);
      ctx.lineTo(bx - len * Math.cos(angle - Math.PI / 6), by - len * Math.sin(angle - Math.PI / 6));
      ctx.moveTo(bx, by);
      ctx.lineTo(bx - len * Math.cos(angle + Math.PI / 6), by - len * Math.sin(angle + Math.PI / 6));
      ctx.stroke();
    }
    ctx.restore();
  };
  marks.forEach(m => drawOne(m, "#1f6feb"));
  if (temp) drawOne(temp, "#d92d20");
}
function update() {
  annotationsEl.textContent = marks.length ? marks.map(markToTag).join("\\n") : "（暂无）";
  const coordinateMarks = marks.filter(m => m.type === "point" || m.type === "bbox");
  const args = coordinateMarks.map(markToArg).join(" \\\\\\n  ");
  const prompt = promptInput.value.trim() || "请根据标注区域完成编辑";
  const commandImage = mode === "mark" ? markedFileName : imagePath;
  const markPrompt = `请根据图1中的手绘草图、涂鸦、圈选、箭头或标记区域进行图片编辑。用户要求：${prompt}。仅修改标记所指区域；移除所有草图和标记线条；保持构图、人物身份和未标记区域与原图一致，使结果自然融合。`;
  commandEl.textContent = [
    "python3 scripts/seedream.py generate",
    `  --image ${shellQuote(commandImage)}`,
    mode === "coordinate" && args ? `  ${args}` : "",
    `  --prompt ${shellQuote(mode === "mark" ? markPrompt : prompt)}`,
    `  --output ${shellQuote(outputInput.value.trim() || "edited.png")}`
  ].filter(Boolean).join(" \\\\\\n");
  if (!marks.length) statusEl.textContent = mode === "mark" ? "请先添加画笔/箭头/框选等标记。" : "请先添加至少一个点或框。";
  else if (mode === "mark") statusEl.textContent = `执行命令前请先点击“下载标记图”，并把 ${markedFileName} 放在执行命令的目录。`;
  else statusEl.textContent = "";
  downloadMarkedBtn.disabled = mode !== "mark" || !marks.length;
}
canvas.addEventListener("pointerdown", e => {
  const p = relPoint(e); if (!p) return;
  if (marks.length >= 20) { statusEl.textContent = "最多支持 20 个标注。"; return; }
  canvas.setPointerCapture(e.pointerId);
  if (mode === "coordinate" && tool === "point") {
    marks.push({ type: "point", x: coord(p.x), y: coord(p.y) });
    draw(); update();
  } else if (tool === "brush") {
    activePath = { type: "brush", color: colorInput.value, width: Number(widthInput.value), points: [p] };
  } else {
    dragStart = p;
  }
});
canvas.addEventListener("pointermove", e => {
  const p = relPoint(e); if (!p) return;
  if (tool === "brush" && activePath) {
    activePath.points.push(p);
    draw(activePath);
    return;
  }
  if ((tool === "bbox" || tool === "arrow") && dragStart) {
    const temp = tool === "bbox"
      ? { type: "bbox", x1: coord(Math.min(dragStart.x, p.x)), y1: coord(Math.min(dragStart.y, p.y)), x2: coord(Math.max(dragStart.x, p.x)), y2: coord(Math.max(dragStart.y, p.y)), color: colorInput.value, width: Number(widthInput.value) }
      : { type: "arrow", points: [dragStart, p], color: colorInput.value, width: Number(widthInput.value) };
    draw(temp);
  }
});
canvas.addEventListener("pointerup", e => {
  const p = relPoint(e);
  if (tool === "brush" && activePath) {
    if (p) activePath.points.push(p);
    if (activePath.points.length > 1) marks.push(activePath);
    activePath = null; draw(); update(); return;
  }
  if ((tool !== "bbox" && tool !== "arrow") || !dragStart) return;
  if (!p) { dragStart = null; draw(); return; }
  const m = tool === "bbox"
    ? { type: "bbox", x1: coord(Math.min(dragStart.x, p.x)), y1: coord(Math.min(dragStart.y, p.y)), x2: coord(Math.max(dragStart.x, p.x)), y2: coord(Math.max(dragStart.y, p.y)), color: colorInput.value, width: Number(widthInput.value) }
    : { type: "arrow", points: [dragStart, p], color: colorInput.value, width: Number(widthInput.value) };
  dragStart = null;
  if (m.type === "bbox") { if (m.x1 < m.x2 && m.y1 < m.y2) marks.push(m); }
  else marks.push(m);
  draw(); update();
});
function setTool(next) {
  tool = next;
  for (const id of ["pointBtn", "bboxBtn", "brushBtn", "arrowBtn"]) document.getElementById(id).classList.remove("active");
  document.getElementById(next + "Btn").classList.add("active");
}
function setMode(next) {
  mode = next; marks = []; activePath = null; dragStart = null;
  coordModeBtn.classList.toggle("active", next === "coordinate");
  markModeBtn.classList.toggle("active", next === "mark");
  pointBtn.style.display = next === "coordinate" ? "" : "none";
  brushBtn.style.display = next === "mark" ? "" : "none";
  arrowBtn.style.display = next === "mark" ? "" : "none";
  styleRow.style.display = next === "mark" ? "" : "none";
  setTool(next === "coordinate" ? "point" : "brush");
  modeHint.textContent = next === "coordinate"
    ? "坐标定位：点选/框选后输出 --point / --bbox。只生成命令，不会调用 API 或读取 Key。"
    : "任意标记：画笔/框选/箭头会导出一张带标记的 PNG。先下载标记图，再执行命令。";
  draw(); update();
}
document.getElementById("coordModeBtn").onclick = () => setMode("coordinate");
document.getElementById("markModeBtn").onclick = () => setMode("mark");
document.getElementById("pointBtn").onclick = () => setTool("point");
document.getElementById("bboxBtn").onclick = () => setTool("bbox");
document.getElementById("brushBtn").onclick = () => setTool("brush");
document.getElementById("arrowBtn").onclick = () => setTool("arrow");
document.getElementById("undoBtn").onclick = () => { marks.pop(); draw(); update(); };
document.getElementById("clearBtn").onclick = () => { marks = []; draw(); update(); };
document.getElementById("copyCmd").onclick = async () => navigator.clipboard.writeText(commandEl.textContent);
document.getElementById("copyPrompt").onclick = async () => navigator.clipboard.writeText(annotationsEl.textContent);
document.getElementById("downloadMarked").onclick = () => {
  const exportCanvas = document.createElement("canvas");
  exportCanvas.width = img.naturalWidth; exportCanvas.height = img.naturalHeight;
  const ectx = exportCanvas.getContext("2d");
  ectx.drawImage(img, 0, 0);
  const scaleX = img.naturalWidth, scaleY = img.naturalHeight;
  for (const m of marks) {
    ectx.save();
    ectx.strokeStyle = m.color || "#1f6feb"; ectx.fillStyle = m.color || "#1f6feb";
    ectx.lineWidth = (m.width || 3) * Math.min(scaleX / canvas.clientWidth, scaleY / canvas.clientHeight);
    ectx.lineCap = "round"; ectx.lineJoin = "round";
    if (m.type === "point") {
      ectx.beginPath(); ectx.arc(m.x / 999 * scaleX, m.y / 999 * scaleY, ectx.lineWidth * 2, 0, Math.PI * 2); ectx.fill();
    } else if (m.type === "bbox") {
      const x1 = m.x1 / 999 * scaleX, y1 = m.y1 / 999 * scaleY, x2 = m.x2 / 999 * scaleX, y2 = m.y2 / 999 * scaleY;
      ectx.strokeRect(x1, y1, x2 - x1, y2 - y1);
    } else if (m.type === "brush") {
      ectx.beginPath();
      m.points.forEach((p, i) => { const x = p.x * scaleX, y = p.y * scaleY; if (i === 0) ectx.moveTo(x, y); else ectx.lineTo(x, y); });
      ectx.stroke();
    } else if (m.type === "arrow") {
      const a = m.points[0], b = m.points[m.points.length - 1];
      const ax = a.x * scaleX, ay = a.y * scaleY, bx = b.x * scaleX, by = b.y * scaleY;
      ectx.beginPath(); ectx.moveTo(ax, ay); ectx.lineTo(bx, by); ectx.stroke();
      const angle = Math.atan2(by - ay, bx - ax), len = ectx.lineWidth * 5;
      ectx.beginPath();
      ectx.moveTo(bx, by);
      ectx.lineTo(bx - len * Math.cos(angle - Math.PI / 6), by - len * Math.sin(angle - Math.PI / 6));
      ectx.moveTo(bx, by);
      ectx.lineTo(bx - len * Math.cos(angle + Math.PI / 6), by - len * Math.sin(angle + Math.PI / 6));
      ectx.stroke();
    }
    ectx.restore();
  }
  const a = document.createElement("a");
  a.download = markedFileName;
  a.href = exportCanvas.toDataURL("image/png");
  a.click();
};
promptInput.oninput = update;
outputInput.oninput = update;
img.onload = resize;
window.addEventListener("resize", resize);
setMode("coordinate");
update();
</script>
</body>
</html>
"""

# --------------------------------------------------------------------------- #
# 配置管理
# --------------------------------------------------------------------------- #
def load_config() -> dict:
    if os.path.isfile(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def save_config(cfg: dict) -> None:
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.chmod(CONFIG_PATH, 0o600)


def get_api_key(cli_key: str | None = None) -> str:
    key = cli_key or os.environ.get("ARK_API_KEY") or load_config().get("api_key")
    if not key:
        sys.exit(
            "❌ 未配置 API Key。请先运行：\n"
            "   python3 seedream.py config --api-key <你的火山方舟API Key>\n"
            "   或设置环境变量 ARK_API_KEY。\n"
            "   获取地址：https://console.volcengine.com/ark/region:ark+cn-beijing/apiKey"
        )
    return key


# --------------------------------------------------------------------------- #
# HTTP（标准库）
# --------------------------------------------------------------------------- #
def tls_context(insecure: bool) -> ssl.SSLContext:
    if insecure:
        return ssl._create_unverified_context()
    verify_paths = ssl.get_default_verify_paths()
    if (sys.platform == "darwin" and os.path.isfile("/etc/ssl/cert.pem")
            and not (verify_paths.cafile or verify_paths.capath)
            and not (os.environ.get("SSL_CERT_FILE") or os.environ.get("SSL_CERT_DIR"))):
        return ssl.create_default_context(cafile="/etc/ssl/cert.pem")
    return ssl.create_default_context()


def _http(method: str, path: str, api_key: str, body: dict | None = None,
          insecure: bool = False) -> dict:
    url = f"{BASE_URL}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {api_key}")
    req.add_header("Content-Type", "application/json")
    ctx = tls_context(insecure)
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=300) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")
        sys.exit(f"❌ HTTP {e.code} 请求失败：{detail}")
    except urllib.error.URLError as e:
        msg = str(e.reason)
        hint = ""
        if "CERTIFICATE_VERIFY_FAILED" in msg:
            hint = "（请检查系统 CA 证书或 SSL_CERT_FILE）"
        sys.exit(f"❌ 网络错误：{msg} {hint}")


# --------------------------------------------------------------------------- #
# 参考图 -> URL
# --------------------------------------------------------------------------- #
def to_url(item: str) -> str:
    if item.startswith(("http://", "https://", "data:")):
        return item
    if os.path.isfile(item):
        ext = os.path.splitext(item)[1].lstrip(".").lower()
        mime = IMAGE_MIME.get(ext, "image/jpeg")
        with open(item, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("utf-8")
        return f"data:{mime};base64,{b64}"
    sys.exit(f"❌ 参考图既不是有效 URL 也不是存在的本地文件：{item}")


# --------------------------------------------------------------------------- #
# 交互编辑坐标：point / bbox
# --------------------------------------------------------------------------- #
def _parse_pair(text: str, name: str) -> tuple[int, int]:
    parts = [p.strip() for p in text.replace("，", ",").split(",")]
    if len(parts) != 2:
        sys.exit(f"❌ {name} 需要格式 x,y，例如 500,420")
    try:
        return int(parts[0]), int(parts[1])
    except ValueError:
        sys.exit(f"❌ {name} 坐标必须是整数：{text}")


def _parse_bbox(text: str) -> tuple[int, int, int, int]:
    parts = [p.strip() for p in text.replace("，", ",").split(",")]
    if len(parts) != 4:
        sys.exit("❌ --bbox 需要格式 x1,y1,x2,y2，例如 120,300,620,760")
    try:
        x1, y1, x2, y2 = [int(p) for p in parts]
    except ValueError:
        sys.exit(f"❌ --bbox 坐标必须是整数：{text}")
    if x1 >= x2 or y1 >= y2:
        sys.exit(f"❌ --bbox 坐标必须递增：x1<x2 且 y1<y2，当前为 {text}")
    return x1, y1, x2, y2


def _parse_image_size(text: str) -> tuple[int, int]:
    parts = text.lower().replace("×", "x").split("x")
    if len(parts) != 2:
        sys.exit("❌ --image-size 需要格式 WxH，例如 1920x1080")
    try:
        width, height = int(parts[0]), int(parts[1])
    except ValueError:
        sys.exit(f"❌ --image-size 宽高必须是整数：{text}")
    if width <= 0 or height <= 0:
        sys.exit(f"❌ --image-size 宽高必须大于 0：{text}")
    return width, height


def _read_image_size(path: str) -> tuple[int, int]:
    ext = os.path.splitext(path)[1].lower()
    try:
        with open(path, "rb") as f:
            head = f.read(32)
            if ext == ".png" and head.startswith(b"\x89PNG\r\n\x1a\n"):
                return struct.unpack(">II", head[16:24])
            if ext in (".gif",) and head[:6] in (b"GIF87a", b"GIF89a"):
                return struct.unpack("<HH", head[6:10])
            if ext in (".webp",) and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
                if head[12:16] == b"VP8X":
                    f.seek(24)
                    data = f.read(6)
                    width = int.from_bytes(data[:3], "little") + 1
                    height = int.from_bytes(data[3:], "little") + 1
                    return width, height
                if head[12:16] == b"VP8 ":
                    f.seek(26)
                    data = f.read(4)
                    width, height = struct.unpack("<HH", data)
                    return width & 0x3FFF, height & 0x3FFF
                if head[12:16] == b"VP8L":
                    f.seek(21)
                    data = f.read(4)
                    bits = int.from_bytes(data, "little")
                    width = (bits & 0x3FFF) + 1
                    height = ((bits >> 14) & 0x3FFF) + 1
                    return width, height
            if ext in (".jpg", ".jpeg") and head[:2] == b"\xff\xd8":
                f.seek(2)
                while True:
                    marker_start = f.read(1)
                    if not marker_start:
                        break
                    if marker_start != b"\xff":
                        continue
                    marker = f.read(1)
                    while marker == b"\xff":
                        marker = f.read(1)
                    if marker in (b"\xc0", b"\xc1", b"\xc2", b"\xc3", b"\xc5", b"\xc6", b"\xc7",
                                  b"\xc9", b"\xca", b"\xcb", b"\xcd", b"\xce", b"\xcf"):
                        length = struct.unpack(">H", f.read(2))[0]
                        data = f.read(length - 2)
                        height, width = struct.unpack(">HH", data[1:5])
                        return width, height
                    if marker in (b"\xd8", b"\xd9"):
                        continue
                    length_data = f.read(2)
                    if len(length_data) != 2:
                        break
                    length = struct.unpack(">H", length_data)[0]
                    f.seek(length - 2, os.SEEK_CUR)
    except OSError as e:
        sys.exit(f"❌ 读取图片尺寸失败：{e}")
    sys.exit(f"❌ 无法识别图片尺寸：{path}。请改用 --image-size WxH 指定原图尺寸。")


def _coord_value(value: int, max_value: int) -> int:
    return max(0, min(999, round(value / max_value * 1000)))


def _validate_norm(value: int, name: str) -> int:
    if value < 0 or value > 999:
        sys.exit(f"❌ {name} 坐标必须在 0~999 范围内，当前为 {value}")
    return value


def build_coordinate_prompt(prompt: str, points: list[str], bboxes: list[str],
                            pixel_coords: bool, image: str | None,
                            image_size: str | None) -> str:
    if not points and not bboxes:
        return prompt
    annotations_count = len(points) + len(bboxes)
    if annotations_count > MAX_ANNOTATIONS:
        sys.exit(f"❌ 坐标标注最多 {MAX_ANNOTATIONS} 个，当前为 {annotations_count} 个")
    if not image:
        sys.exit("❌ 使用 --point/--bbox 交互编辑时，必须提供至少 1 张 --image 作为图1。")

    width = height = None
    if pixel_coords:
        if image_size:
            width, height = _parse_image_size(image_size)
        elif os.path.isfile(image):
            width, height = _read_image_size(image)
        else:
            sys.exit("❌ --pixel-coords 需要本地图片路径，或用 --image-size WxH 指定原图尺寸。")

    annotations = []
    for item in points:
        x, y = _parse_pair(item, "--point")
        if pixel_coords:
            x, y = _coord_value(x, width), _coord_value(y, height)  # type: ignore[arg-type]
        else:
            x, y = _validate_norm(x, "--point x"), _validate_norm(y, "--point y")
        annotations.append(f"图1<point>{x} {y}</point>")
    for item in bboxes:
        x1, y1, x2, y2 = _parse_bbox(item)
        if pixel_coords:
            x1 = _coord_value(x1, width)  # type: ignore[arg-type]
            y1 = _coord_value(y1, height)  # type: ignore[arg-type]
            x2 = _coord_value(x2, width)  # type: ignore[arg-type]
            y2 = _coord_value(y2, height)  # type: ignore[arg-type]
        else:
            x1, y1 = _validate_norm(x1, "--bbox x1"), _validate_norm(y1, "--bbox y1")
            x2, y2 = _validate_norm(x2, "--bbox x2"), _validate_norm(y2, "--bbox y2")
        if x1 >= x2 or y1 >= y2:
            sys.exit(f"❌ --bbox 量化后过小或顺序错误：{item} -> {x1},{y1},{x2},{y2}")
        annotations.append(f"图1<bbox>{x1} {y1} {x2} {y2}</bbox>")

    return (
        "请根据图1完成精准图片编辑。"
        f"交互坐标定位（相对于图1，坐标范围0至999）：{'；'.join(annotations)}。"
        "请严格以这些坐标定位编辑目标。"
        f"用户要求：{prompt}。"
        "仅修改坐标所指区域；保持构图、人物身份和未指定区域与原图一致，使结果自然融合。"
    )


def build_layer_prompt(prompt, points, bboxes, pixel_coords, image, image_size):
    """图层拆分的 prompt 组装。
    - 无 prompt 且无坐标 → 返回 None（模型自动全拆）。
    - 有坐标 → 拼成 <point>/<bbox> 标记，指示按坐标拆分对应元素。
    - 纯文字 prompt → 原样返回，模型按语义拆分。
    """
    points = points or []
    bboxes = bboxes or []
    if not points and not bboxes:
        return (prompt or "").strip() or None

    if len(points) + len(bboxes) > MAX_ANNOTATIONS:
        sys.exit(f"❌ 坐标标注最多 {MAX_ANNOTATIONS} 个。")
    if not image:
        sys.exit("❌ 使用 --point/--bbox 时必须提供 --image 作为待拆分图。")

    width = height = None
    if pixel_coords:
        if image_size:
            width, height = _parse_image_size(image_size)
        elif os.path.isfile(image):
            width, height = _read_image_size(image)
        else:
            sys.exit("❌ --pixel-coords 需要本地图片路径，或用 --image-size WxH 指定原图尺寸。")

    marks = []
    for item in points:
        x, y = _parse_pair(item, "--point")
        if pixel_coords:
            x, y = _coord_value(x, width), _coord_value(y, height)  # type: ignore[arg-type]
        else:
            x, y = _validate_norm(x, "--point x"), _validate_norm(y, "--point y")
        marks.append(f"<point>{x} {y}</point>")
    for item in bboxes:
        x1, y1, x2, y2 = _parse_bbox(item)
        if pixel_coords:
            x1 = _coord_value(x1, width)  # type: ignore[arg-type]
            y1 = _coord_value(y1, height)  # type: ignore[arg-type]
            x2 = _coord_value(x2, width)  # type: ignore[arg-type]
            y2 = _coord_value(y2, height)  # type: ignore[arg-type]
        else:
            x1, y1 = _validate_norm(x1, "--bbox x1"), _validate_norm(y1, "--bbox y1")
            x2, y2 = _validate_norm(x2, "--bbox x2"), _validate_norm(y2, "--bbox y2")
        if x1 >= x2 or y1 >= y2:
            sys.exit(f"❌ --bbox 量化后过小或顺序错误：{item} -> {x1},{y1},{x2},{y2}")
        marks.append(f"<bbox>{x1} {y1} {x2} {y2}</bbox>")

    head = (prompt or "").strip()
    return (
        (head + "。" if head else "")
        + "将图片进行精确图层分离，需分离元素的坐标为：" + "、".join(marks) + "。"
    )


def layer_metadata(item: dict, filename: str) -> dict:
    entry = {
        "z_index": item.get("z_index", 0),
        "size": item.get("size", ""),
        "output_format": item.get("output_format"),
        "file": filename,
        "url": item.get("url"),
    }
    for key in ("name", "description", "bounding_box", "text_recognition"):
        if item.get(key) is not None:
            entry[key] = item[key]
    return entry


def save_layer_outputs(data: list, args) -> None:
    """图层拆分结果落地：底图(z_index=0) + 各图层，并汇总元数据 JSON。"""
    base = args.output or f"seedream_layer_{time.strftime('%Y%m%d_%H%M%S')}.{args.output_format}"
    root, _ = os.path.splitext(base)
    base_ext = f".{args.output_format}"
    meta = []
    for item in data:
        z = item.get("z_index", 0)
        is_base = (z == 0)
        # 底图沿用 --format，各图层固定 png
        layer_ext = base_ext if is_base else ".png"
        tag = "base" if is_base else f"layer{z}"
        out = f"{root}_{tag}{layer_ext}"
        real_size = item.get("size", "")
        label = "底图" if is_base else f"图层 z={z}"
        name = item.get("name", "")
        print(f"{label} size={real_size} {name}".rstrip(), flush=True)
        if args.b64:
            b64 = item.get("b64_json")
            if b64:
                _save_b64(b64, out)
        else:
            url = item.get("url")
            if url:
                print(f"URL: {url}", flush=True)
                download(url, out, args.insecure)
        meta.append(layer_metadata(item, out))

    # 保留图层定位与 OCR 原始结构，供编辑工具使用。
    meta_path = f"{root}.layers.json"
    os.makedirs(os.path.dirname(os.path.abspath(meta_path)) or ".", exist_ok=True)
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump({"count": len(data), "layers": meta}, f, ensure_ascii=False, indent=2)
    print(f"✅ 图层元数据已保存：{meta_path}", flush=True)


def create_mark_page(image_path: str, output_path: str) -> str:
    if not os.path.isfile(image_path):
        sys.exit(f"❌ mark 仅支持本地图片文件：{image_path}")
    ext = os.path.splitext(image_path)[1].lstrip(".").lower()
    mime = IMAGE_MIME.get(ext)
    if not mime:
        sys.exit("❌ mark 支持 jpg/jpeg/png/gif/webp 图片")
    with open(image_path, "rb") as f:
        image_data = f"data:{mime};base64,{base64.b64encode(f.read()).decode('ascii')}"
    abs_image = os.path.abspath(image_path)
    html_text = (
        MARK_HTML_TEMPLATE
        .replace("__IMAGE_DATA__", image_data)
        .replace("__IMAGE_PATH__", html.escape(abs_image))
        .replace("__IMAGE_PATH_JS__", json.dumps(abs_image, ensure_ascii=False)[1:-1])
    )
    os.makedirs(os.path.dirname(os.path.abspath(output_path)) or ".", exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_text)
    return os.path.abspath(output_path)


def open_local_file(path: str) -> bool:
    if sys.platform == "darwin":
        chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        if os.path.exists(chrome):
            return os.system(f"{json.dumps(chrome)} --new-window {json.dumps(path)} >/dev/null 2>&1 &") == 0
        return os.system(f"open {json.dumps(path)}") == 0
    if sys.platform.startswith("linux"):
        return os.system(f"xdg-open {json.dumps(path)}") == 0
    if os.name == "nt":
        try:
            os.startfile(path)  # type: ignore[attr-defined]
            return True
        except OSError:
            return False
    return False


def run_studio(host: str, port: int, api_key: str | None = None, insecure: bool = False, *, layer_editor: bool = False) -> None:
    key = get_api_key(api_key)
    download_secret = secrets.token_bytes(32)
    studio_assets = Path(__file__).resolve().parent.parent / "assets"
    home_assets = studio_assets / "studio-home"
    image_assets = studio_assets / "image-studio"
    layer_assets = studio_assets / "layer-studio"

    def sign_download(query: str) -> str:
        return hmac.digest(download_secret, query.encode(), "sha256").hex()

    def studio_asset_links(url: str, filename: str) -> dict:
        if not isinstance(url, str) or not url.startswith("https://"):
            raise SystemExit("上游未返回可下载的图片链接")
        query = urlencode({"url": url, "name": filename})
        signed = f"{query}&signature={sign_download(query)}"
        return {
            "download_url": f"/api/layer-file?{signed}",
            "preview_url": f"/api/layer-preview?{signed}",
        }

    def studio_layer_list(data: list, base_format: str, prefix: str) -> list[dict]:
        layers = {}
        for item in data:
            z = item.get("z_index")
            url = item.get("url")
            if type(z) is not int or not 0 <= z <= 99 or z in layers:
                raise SystemExit("上游返回的图层顺序无效")
            filename = f"{prefix}_base.{base_format}" if z == 0 else f"{prefix}_layer{z}.png"
            entry = layer_metadata(item, filename)
            # Only issue download links for assets returned by Ark, never for a caller-supplied URL.
            entry.update(studio_asset_links(url, filename))
            layers[z] = entry
        if 0 not in layers:
            raise SystemExit("上游未返回底图")
        return [layers[z] for z in sorted(layers)]

    class StudioHandler(http.server.BaseHTTPRequestHandler):
        server_version = "SeedreamStudio/1.0"

        def log_message(self, fmt: str, *args) -> None:
            print(f"[studio] {self.address_string()} - {fmt % args}", flush=True)

        def log_request(self, code="-", size="-") -> None:
            self.log_message('"%s %s %s" %s %s', self.command, self.path.split("?", 1)[0], self.request_version, code, size)

        def _send_json(self, status: int, data: dict) -> None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _serve_layer_file(self, query: str, *, download: bool) -> None:
            asset, separator, signature = query.rpartition("&signature=")
            if not separator or not hmac.compare_digest(signature.encode(), sign_download(asset).encode()):
                self.send_error(404)
                return
            params = parse_qs(asset)
            url = params["url"][0]
            filename = params["name"][0]
            try:
                response = urllib.request.urlopen(url, context=tls_context(insecure), timeout=60)
            except (OSError, urllib.error.URLError):
                self._send_json(502, {"ok": False, "error": "图层下载失败，原链接可能已过期"})
                return
            with response:
                self.send_response(200)
                self.send_header("Content-Type", "image/png" if filename.endswith(".png") else "image/jpeg")
                if download:
                    self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
                self.send_header("Cache-Control", "no-store" if download else "private, max-age=300")
                self.send_header("X-Content-Type-Options", "nosniff")
                if length := response.headers.get("Content-Length"):
                    self.send_header("Content-Length", length)
                self.end_headers()
                try:
                    shutil.copyfileobj(response, self.wfile, length=65536)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        def _serve_studio_asset(self, root: Path, relative_path: str) -> None:
            path = (root / relative_path).resolve()
            mime = {
                ".html": "text/html; charset=utf-8",
                ".css": "text/css; charset=utf-8",
                ".js": "text/javascript; charset=utf-8",
                ".json": "application/json; charset=utf-8",
                ".png": "image/png",
                ".jpg": "image/jpeg",
            }.get(path.suffix)
            if not mime or not path.is_relative_to(root) or not path.is_file():
                self.send_error(404)
                return
            with path.open("rb") as asset:
                self.send_response(200)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(path.stat().st_size))
                self.send_header("Cache-Control", "no-cache")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                shutil.copyfileobj(asset, self.wfile)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/":
                self._serve_studio_asset(home_assets, "index.html")
                return
            if parsed.path == "/studio":
                self._serve_studio_asset(image_assets, "index.html")
                return
            if parsed.path in {"/studio/layers", "/studio/layers/"}:
                self._serve_studio_asset(layer_assets, "index.html")
                return
            if parsed.path.startswith("/studio/assets/"):
                self._serve_studio_asset(home_assets, parsed.path.removeprefix("/studio/assets/"))
                return
            if parsed.path.startswith("/studio/editor-assets/"):
                self._serve_studio_asset(image_assets, parsed.path.removeprefix("/studio/editor-assets/"))
                return
            if parsed.path.startswith("/studio/layers/assets/"):
                self._serve_studio_asset(layer_assets, parsed.path.removeprefix("/studio/layers/assets/"))
                return
            if parsed.path in {"/api/layer-file", "/api/layer-preview"}:
                self._serve_layer_file(parsed.query, download=parsed.path == "/api/layer-file")
                return
            self.send_error(404)

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path not in {"/api/generate", "/api/layers"}:
                self.send_error(404)
                return
            layer_mode = parsed.path == "/api/layers"
            try:
                origin = self.headers.get("Origin")
                if origin and urlparse(origin).netloc != self.headers.get("Host"):
                    self._send_json(403, {"ok": False, "error": "请从 Seedream Studio 页面提交请求"})
                    return
                if self.headers.get_content_type() != "application/json":
                    raise ValueError("请求必须是 application/json")
                length = int(self.headers.get("Content-Length", "0"))
                # 30 MiB of source image expands to 40 MiB in base64.
                if not 0 < length <= 42 * 1024 * 1024:
                    raise ValueError("请求为空或图片超过 30 MB")
                body = self.rfile.read(length)
                req = json.loads(body.decode("utf-8"))
                if not isinstance(req, dict):
                    raise ValueError("请求必须是 JSON 对象")
                prompt = str(req.get("prompt", "")).strip()
                image = str(req.get("image", "")).strip()
                if not image.startswith(("data:image/", "https://", "http://")):
                    raise ValueError("请上传图片或选用先前生成的结果图")
                references = req.get("references", [])
                if not isinstance(references, list) or len(references) > 9:
                    raise ValueError("最多添加 9 张额外参考图")
                if any(not isinstance(ref, str) or not ref.startswith("data:image/") for ref in references):
                    raise ValueError("额外参考图须为上传的图片")
                if layer_mode and image.startswith("data:") and not image.startswith(("data:image/png;base64,", "data:image/jpeg;base64,")):
                    raise ValueError("图层拆分需要一张 JPEG 或 PNG 图片")
                if not layer_mode and not prompt:
                    raise ValueError("编辑要求不能为空")
                points = req.get("points", [])
                bboxes = req.get("bboxes", [])
                if any(not isinstance(items, list) or any(not isinstance(item, str) for item in items) for items in (points, bboxes)):
                    raise ValueError("坐标须为点选或框选列表")
                build_prompt = build_layer_prompt if layer_mode else build_coordinate_prompt
                try:
                    prompt = build_prompt(prompt, points, bboxes, False, image, None)
                except SystemExit as e:
                    raise ValueError(str(e)) from e
                model = resolve_model(str(req.get("model") or DEFAULT_MODEL))
                payload = build_generation_payload(
                    prompt=prompt, images=[image, *references], size=str(req.get("size") or ("auto" if layer_mode else "2K")),
                    output_format=str(req.get("output_format") or "png"), model=model,
                    watermark=bool(req.get("watermark", False)), seed=None,
                    response_format="url", background=req.get("background"),
                    layer_decomposition=layer_mode, max_images=req.get("max_images"),
                    text_recognition=req.get("text_recognition") is True,
                )
                result = _http("POST", "/images/generations", key, payload, insecure)
                data = result.get("data") or []
                if layer_mode:
                    prefix = f"seedream-layers-{time.strftime('%Y%m%d_%H%M%S')}-{secrets.token_hex(4)}"
                    resp = {
                        "ok": True,
                        "layers": studio_layer_list(data, payload["output_format"], prefix),
                        "manifest_file": f"{prefix}.layers.json",
                    }
                else:
                    url = data[0].get("url") if data and isinstance(data[0], dict) else None
                    if not url:
                        self._send_json(502, {"ok": False, "error": "上游未返回图片 URL", "raw": result})
                        return
                    resp = {"ok": True, "url": url, "size": data[0].get("size"), "format": payload["output_format"]}
                    resp.update(studio_asset_links(url, f"seedream-result.{payload['output_format']}"))
                if req.get("debug"):
                    resp["debug"] = {"arkRequest": {**payload, "image": "<image-data-redacted>"}, "arkResponse": result}
                self._send_json(200, resp)
            except ValueError as e:
                self._send_json(400, {"ok": False, "error": str(e)})
            except SystemExit as e:
                self._send_json(502, {"ok": False, "error": str(e)})
            except Exception as e:
                self._send_json(500, {"ok": False, "error": str(e)})

    class ReusableTCPServer(socketserver.ThreadingTCPServer):
        allow_reuse_address = True

    with ReusableTCPServer((host, port), StudioHandler) as httpd:
        actual_port = httpd.server_address[1]
        page = "/studio/layers" if layer_editor else "/"
        url = f"http://{host}:{actual_port}{page}"
        print(f"✅ Seedream Studio 已启动：{url}", flush=True)
        open_local_url(url)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n已停止 Studio。", flush=True)


def open_local_url(url: str) -> bool:
    if sys.platform == "darwin":
        chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        if os.path.exists(chrome):
            return os.system(f"{json.dumps(chrome)} --new-window {json.dumps(url)} >/dev/null 2>&1 &") == 0
        return os.system(f"open {json.dumps(url)}") == 0
    if sys.platform.startswith("linux"):
        return os.system(f"xdg-open {json.dumps(url)}") == 0
    if os.name == "nt":
        try:
            os.startfile(url)  # type: ignore[attr-defined]
            return True
        except OSError:
            return False
    return False


# --------------------------------------------------------------------------- #
# 核心：生成
# --------------------------------------------------------------------------- #
def build_generation_payload(prompt: str, images: list[str], size: str, output_format: str,
                             model: str, watermark: bool, seed: int | None, response_format: str,
                             layer_decomposition: bool = False, *, background: str | None = None,
                             max_images: int | None = None, text_recognition: bool = False) -> dict:
    validate_size_for_model(model, size, layer_decomposition)
    size = size.strip()
    if size.lower() in {"1k", "1.5k", "2k"}:
        size = size.upper()
    elif layer_decomposition:
        size = "auto"
    elif model == MODEL_SEEDREAM_55:
        size = "x".join(str(int(part)) for part in size.lower().split("x"))
    if output_format not in {"jpeg", "png"}:
        raise ValueError("图片格式仅支持 jpeg 或 png")

    payload: dict = {
        "model": model,
        "size": size,
        "output_format": output_format,
        "response_format": response_format,
        "watermark": watermark,
    }
    # 图层拆分模式下 prompt 可选；不传即自动全拆
    if prompt:
        payload["prompt"] = prompt
    if layer_decomposition:
        if len(images) != 1:
            raise ValueError("图层拆分需要且仅需要一张参考图")
        if background is not None:
            raise ValueError("图层拆分不接收 --background，输出图层已有透明通道")
        payload["layer_decomposition"] = True
        options = {}
        if max_images is not None:
            if type(max_images) is not int or not 2 <= max_images <= 100:
                raise ValueError("--max-images 取值为 2~100，含底图")
            options["max_images"] = max_images
        if text_recognition:
            options["text_recognition"] = True
        if options:
            if model.startswith("doubao-seedream-5-0-"):
                raise ValueError("--max-images / --text-recognition 需要 Seedream 5.5")
            payload["layer_decomposition_options"] = options
    elif max_images is not None or text_recognition:
        raise ValueError("--max-images / --text-recognition 需要 --layer-decomposition")
    if background is not None:
        if background not in {"auto", "opaque", "transparent"}:
            raise ValueError("--background 仅支持 auto、opaque 或 transparent")
        if background == "transparent" and output_format != "png":
            raise ValueError("透明背景要求 PNG")
        if model.startswith("doubao-seedream-5-0-"):
            if background == "auto":
                raise ValueError("Seedream 5.0 的 --background 仅支持 opaque 或 transparent")
            if background == "transparent" and len(images) != 1:
                raise ValueError("Seedream 5.0 透明生成需要一张带 Alpha 通道的参考图")
        payload["background"] = background
    if seed is not None:
        payload["seed"] = seed

    # 单图 -> 字符串；多图 -> 数组
    urls = [to_url(x) for x in images]
    if len(urls) == 1:
        payload["image"] = urls[0]
    elif len(urls) > 1:
        payload["image"] = urls

    return payload


def generate(api_key: str, prompt: str, images: list[str], size: str,
             output_format: str, model: str, watermark: bool,
             seed: int | None, response_format: str,
             insecure: bool = False, layer_decomposition: bool = False, *,
             background: str | None = None, max_images: int | None = None,
             text_recognition: bool = False) -> dict:
    payload = build_generation_payload(
        prompt, images, size, output_format, model, watermark, seed, response_format,
        layer_decomposition, background=background, max_images=max_images,
        text_recognition=text_recognition,
    )
    return _http("POST", "/images/generations", api_key, payload, insecure)


def download(url: str, out_path: str, insecure: bool = False) -> None:
    ctx = tls_context(insecure)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    try:
        with urllib.request.urlopen(url, context=ctx, timeout=300) as resp, \
                open(out_path, "wb") as f:
            while True:
                chunk = resp.read(1 << 16)
                if not chunk:
                    break
                f.write(chunk)
    except (urllib.error.URLError, OSError) as e:
        sys.exit(f"❌ 下载失败：{e}")
    print(f"✅ 已保存：{out_path}", flush=True)


def _save_b64(b64: str, out_path: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(base64.b64decode(b64))
    print(f"✅ 已保存：{out_path}", flush=True)


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main() -> None:
    ap = argparse.ArgumentParser(description="Seedream 5.5 图片生成 CLI（兼容 5.0 Pro）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    # config
    pc = sub.add_parser("config", help="保存/查看 API Key")
    pc.add_argument("--api-key", help="要保存的火山方舟 API Key")
    pc.add_argument("--show", action="store_true", help="显示当前配置（脱敏）")

    # mark
    pm = sub.add_parser("mark", help="打开本地标注页，点选/框选后复制 generate 命令")
    pm.add_argument("--image", required=True, help="要标注的本地图片路径")
    pm.add_argument("--output", "-o", default=None,
                    help="HTML 输出路径，默认 seedream_mark_<时间>.html")
    pm.add_argument("--no-open", action="store_true", help="只生成 HTML，不自动打开浏览器")

    # studio
    ps = sub.add_parser("studio", help="启动本地网页工作台：上传/标注/生成/预览")
    ps.add_argument("--host", default="127.0.0.1", help="监听地址，默认 127.0.0.1")
    ps.add_argument("--port", type=int, default=8765, help="监听端口，默认 8765；0 表示自动选择")
    ps.add_argument("--layers", action="store_true", help="启动后直接打开图层编辑器")
    ps.add_argument("--api-key", help="临时指定 API Key")
    ps.add_argument("--insecure", action="store_true", help="跳过 TLS 证书校验")

    # generate
    pg = sub.add_parser("generate", help="文生图 / 图生图 / 图层拆分")
    pg.add_argument("--prompt", default=None,
                    help="提示词（建议 <300 汉字）；图层拆分模式下可选，不填即自动全拆")
    pg.add_argument("--image", action="append", default=[],
                    help="参考图，可重复：单张=单图生图，2~10 张=多图生图（本地路径或 URL）")
    pg.add_argument("--point", action="append", default=[],
                    help="交互编辑点选坐标 x,y；默认使用 0~999 归一化坐标，可重复")
    pg.add_argument("--bbox", action="append", default=[],
                    help="交互编辑框选坐标 x1,y1,x2,y2；默认使用 0~999 归一化坐标，可重复")
    pg.add_argument("--pixel-coords", action="store_true",
                    help="将 --point/--bbox 解释为原图像素坐标，并自动换算成 0~999")
    pg.add_argument("--image-size",
                    help="使用 --pixel-coords 且 --image 不是本地文件时指定原图尺寸，格式 WxH")
    pg.add_argument("--layer-decomposition", dest="layer_decomposition",
                    action="store_true",
                    help="图层拆分：5.5 最多 99 个图层，5.0 Pro 最多 16 个图层，另含一张底图")
    pg.add_argument("--max-images", type=int, help="5.5 图层拆分的最大输出图片数（含底图，2~100）")
    pg.add_argument("--text-recognition", action="store_true", help="5.5 图层拆分时返回富文本 OCR")
    pg.add_argument("--model", default="5.5",
                    help="模型：5.5（默认，doubao-seedream-5-5-261028）/ 5.0（doubao-seedream-5-0-pro-260628），"
                         "也可直接传模型 ID 或 Endpoint ID")
    pg.add_argument("--size", help="普通生图默认 2K，可用 1K/1.5K/2K 或有效 WxH，5.5 最大 3840x2160（16:9）；"
                                  "图层拆分用 1K/1.5K/2K/auto，默认 auto")
    pg.add_argument("--output", "-o", default=None,
                    help="下载到本地文件路径；不填则按时间戳自动命名并下载")
    pg.add_argument("--format", dest="output_format", choices=["jpeg", "png"],
                    help="图片格式，默认 jpeg；透明背景默认 png")
    pg.add_argument("--background", choices=["auto", "opaque", "transparent"],
                    help="指定普通生图的透明通道模式，默认由模型决定")
    pg.add_argument("--seed", type=int, default=None, help="兼容旧调用的随机种子，5.5 不保证复现")
    pg.add_argument("--watermark", action="store_true", help="添加水印（默认不加）")
    pg.add_argument("--b64", action="store_true",
                    help="用 b64_json 返回并直接落地（适合内网无法访问返回 URL 时）")
    pg.add_argument("--dry-run", action="store_true",
                    help="只打印最终请求体（图片 base64 脱敏），不真正调用")
    pg.add_argument("--api-key", help="临时指定 API Key")
    tls = pg.add_mutually_exclusive_group()
    tls.add_argument("--insecure", dest="insecure", action="store_true", help="跳过 TLS 证书校验")
    tls.add_argument("--secure", dest="insecure", action="store_false", help="开启 TLS 证书校验（默认）")
    pg.set_defaults(insecure=False)

    args = ap.parse_args()

    if args.cmd == "config":
        cfg = load_config()
        if args.api_key:
            cfg["api_key"] = args.api_key
            save_config(cfg)
            print(f"✅ 已保存到 {CONFIG_PATH}（权限 600）")
        if args.show or not args.api_key:
            source = "ARK_API_KEY" if os.environ.get("ARK_API_KEY") else "配置文件" if cfg.get("api_key") else "未配置"
            print(f"配置文件: {CONFIG_PATH}")
            print(f"api_key : {source}")
        return

    if args.cmd == "mark":
        out = args.output or f"seedream_mark_{time.strftime('%Y%m%d_%H%M%S')}.html"
        path = create_mark_page(args.image, out)
        print(f"✅ 标注页已生成：{path}")
        if not args.no_open:
            if open_local_file(path):
                print("✅ 已用默认浏览器打开")
            else:
                print("⚠️ 自动打开失败，请手动打开上面的 HTML 文件")
        return

    if args.cmd == "studio":
        run_studio(args.host, args.port, args.api_key, args.insecure, layer_editor=args.layers)
        return

    # generate
    model = resolve_model(args.model)
    if len(args.image) > 10:
        sys.exit("❌ 参考图最多 10 张（Seedream 5.5 / 5.0 pro）。")

    layer_mode = args.layer_decomposition
    args.size = args.size or ("auto" if layer_mode else "2K")
    args.output_format = args.output_format or ("png" if args.background == "transparent" else "jpeg")
    if layer_mode:
        if len(args.image) != 1:
            sys.exit("❌ 图层拆分需要且仅需要 1 张 --image 作为待拆分图。")
    else:
        if args.prompt is None:
            sys.exit("❌ --prompt 为必填（仅图层拆分 --layer-decomposition 模式下可省略）。")
    if (args.point or args.bbox) and len(args.image) != 1:
        sys.exit("❌ 交互坐标编辑需要且仅需要 1 张 --image 作为图1。")
    if layer_mode:
        final_prompt = build_layer_prompt(
            args.prompt, args.point, args.bbox, args.pixel_coords,
            args.image[0] if args.image else None, args.image_size,
        )
    else:
        final_prompt = build_coordinate_prompt(
            args.prompt,
            args.point,
            args.bbox,
            args.pixel_coords,
            args.image[0] if args.image else None,
            args.image_size,
        )

    response_format = "b64_json" if args.b64 else "url"
    try:
        payload = build_generation_payload(
            prompt=final_prompt, images=args.image, size=args.size, output_format=args.output_format,
            model=model, watermark=args.watermark, seed=args.seed, response_format=response_format,
            layer_decomposition=layer_mode, background=args.background, max_images=args.max_images,
            text_recognition=args.text_recognition,
        )
    except ValueError as e:
        sys.exit(f"❌ {e}")

    if layer_mode:
        mode = "图层拆分"
    else:
        mode = "坐标交互编辑" if (args.point or args.bbox) else "文生图" if not args.image else (
            "单图生图" if len(args.image) == 1 else f"多图生图({len(args.image)}张参考)")
    print(f"🎨 {mode} | 模型 {model} | size={payload['size']}", flush=True)

    if args.dry_run:
        if "image" in payload:
            image = payload["image"]
            if isinstance(image, list):
                payload["image"] = ["<data-url-redacted>" if src.startswith("data:") else src for src in image]
            elif image.startswith("data:"):
                payload["image"] = "<data-url-redacted>"
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return

    api_key = get_api_key(args.api_key)
    print(f"[{time.strftime('%H:%M:%S')}] 请求生成中…", flush=True)

    result = _http("POST", "/images/generations", api_key, payload, args.insecure)

    data = result.get("data") or []
    if not data:
        sys.exit(f"❌ 未返回图片，响应：{json.dumps(result, ensure_ascii=False)}")

    print("\n🎉 生成成功！", flush=True)
    usage = result.get("usage") or {}
    if usage:
        print(f"用量: {json.dumps(usage, ensure_ascii=False)}", flush=True)

    if layer_mode:
        save_layer_outputs(data, args)
        return

    default_output = args.output or f"seedream_{time.strftime('%Y%m%d_%H%M%S')}.{args.output_format}"
    for idx, item in enumerate(data):
        real_size = item.get("size", "")
        out = default_output
        if len(data) > 1:
            root, _ = os.path.splitext(default_output)
            out = f"{root}_{idx}.{args.output_format}"
        if args.b64:
            b64 = item.get("b64_json")
            print(f"图片[{idx}] size={real_size}", flush=True)
            if b64:
                _save_b64(b64, out)
        else:
            url = item.get("url")
            print(f"图片[{idx}] size={real_size}\nURL: {url}", flush=True)
            if url:
                download(url, out, args.insecure)


if __name__ == "__main__":
    main()
