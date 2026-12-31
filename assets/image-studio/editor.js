const $ = id => document.getElementById(id);
const viewport = $("viewport");
const frame = $("frame");
const overlay = $("overlay");
const context = overlay.getContext("2d");
const preview = $("active-image");
const prompt = $("prompt");
const modeButtons = Array.from(document.querySelectorAll("[data-mode]"));
const toolButtons = Array.from(document.querySelectorAll("[data-tool]"));
const operationInputs = ["file-input", "prompt", "model", "size", "format", "background", "watermark", "debug", "ink-color", "ink-width"].map($);
const supportedTypes = {png: "image/png", jpg: "image/jpeg", jpeg: "image/jpeg", webp: "image/webp", gif: "image/gif"};

let original = null;
let result = null;
let view = "original";
let mode = "coordinate";
let tool = "box";
let gesture = null;
let busy = false;
let zoom = 1;
let surface = {width: 0, height: 0};

const activeImage = () => view === "result" ? result : original;
const marks = () => activeImage()?.marks[mode] || [];

function status(message, failed = false) {
  $("status").textContent = message;
  $("status").classList.toggle("error", failed);
}

function refreshControls() {
  const active = activeImage();
  const count = marks().length;
  $("original-view").disabled = busy || !original;
  $("result-view").disabled = busy || !result;
  $("original-view").setAttribute("aria-pressed", String(view === "original"));
  $("result-view").setAttribute("aria-pressed", String(view === "result"));
  $("download").disabled = busy || !result;
  $("undo").disabled = $("clear").disabled = busy || count === 0;
  $("generate").disabled = busy || !active || !count || !prompt.value.trim();
  $("ink-options").hidden = mode !== "paint";
  $("mode-hint").textContent = mode === "coordinate" ? "单击选点，或拖动框选要编辑的区域。" : "把框、笔迹或箭头直接画到参考图上。";
  $("mark-details").hidden = count === 0;
  $("mark-list").textContent = marks().map(describeMark).join("\n");
  $("mark-count").textContent = active ? count + " 处标注" : "";
  $("image-info").textContent = active ? active.image.naturalWidth + " × " + active.image.naturalHeight : "";
  $("file-name").textContent = original?.name || "上传图片";
  $("canvas-status").hidden = !busy;
  for (const input of operationInputs) input.disabled = busy;
  for (const button of modeButtons) {
    button.disabled = busy;
    button.setAttribute("aria-pressed", String(button.dataset.mode === mode));
  }
  for (const button of toolButtons) {
    const family = button.dataset.tool;
    button.hidden = family === "point" ? mode !== "coordinate" : mode !== "paint" && family !== "box";
    button.disabled = busy || !active;
    button.setAttribute("aria-pressed", String(tool === family));
  }
}

async function run(message, action) {
  if (busy) return;
  gesture = null;
  busy = true;
  status("");
  $("busy-message").textContent = message;
  refreshControls();
  try {
    await action();
  } catch (error) {
    status(error.message || String(error), true);
  } finally {
    busy = false;
    refreshControls();
  }
}

function coordinate(point) {
  return [point.x, point.y].map(value => Math.min(999, Math.max(0, Math.round(value * 1000))));
}

function boxCoordinates(mark) {
  const [x1, y1] = coordinate(mark.start);
  const [x2, y2] = coordinate(mark.end);
  return [Math.min(x1, x2), Math.min(y1, y2), Math.max(x1, x2), Math.max(y1, y2)];
}

function describeMark(mark) {
  if (mark.type === "point") return "点选 " + coordinate(mark.start).join(", ");
  if (mark.type === "box") return "框选 " + boxCoordinates(mark).join(", ");
  return mark.type === "brush" ? "画笔" : "箭头";
}

function paintMark(ctx, mark, width, height, guides) {
  const [x, y] = [mark.start.x * width, mark.start.y * height];
  const lineWidth = guides ? 1.6 : Math.max(1, mark.stroke * Math.min(width, height));
  ctx.save();
  ctx.lineWidth = lineWidth;
  ctx.strokeStyle = ctx.fillStyle = guides ? "#c8bcff" : mark.color;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  if (guides) {
    ctx.shadowColor = "#a482ff";
    ctx.shadowBlur = 10;
  }
  if (mark.type === "point") {
    ctx.beginPath();
    ctx.arc(x, y, 8, 0, Math.PI * 2);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(x, y, 2.5, 0, Math.PI * 2);
    ctx.fill();
  } else if (mark.type === "box") {
    const left = Math.min(x, mark.end.x * width);
    const top = Math.min(y, mark.end.y * height);
    const w = Math.abs(mark.end.x * width - x);
    const h = Math.abs(mark.end.y * height - y);
    ctx.strokeRect(left, top, w, h);
    if (guides) {
      ctx.shadowBlur = 0;
      ctx.fillStyle = "#b3a1fa18";
      ctx.fillRect(left, top, w, h);
      ctx.lineWidth = 3;
      for (const [cx, cy, dx, dy] of [[left, top, 1, 1], [left + w, top, -1, 1],
        [left, top + h, 1, -1], [left + w, top + h, -1, -1]]) {
        const length = Math.min(12, w / 2, h / 2);
        ctx.beginPath();
        ctx.moveTo(cx, cy + dy * length);
        ctx.lineTo(cx, cy);
        ctx.lineTo(cx + dx * length, cy);
        ctx.stroke();
      }
    }
  } else if (mark.type === "brush") {
    ctx.beginPath();
    ctx.moveTo(x, y);
    for (const point of mark.path) ctx.lineTo(point.x * width, point.y * height);
    ctx.stroke();
  } else {
    const tx = mark.end.x * width;
    const ty = mark.end.y * height;
    const angle = Math.atan2(ty - y, tx - x);
    const size = Math.max(lineWidth * 3, Math.min(width, height) * .026);
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(tx, ty);
    for (const direction of [-1, 1]) {
      const flank = angle + direction * Math.PI / 6;
      ctx.moveTo(tx, ty);
      ctx.lineTo(tx - size * Math.cos(flank), ty - size * Math.sin(flank));
    }
    ctx.stroke();
  }
  ctx.restore();
}

function paint(temporary) {
  const {width, height} = surface;
  context.clearRect(0, 0, width, height);
  const pending = temporary ? [...marks(), temporary] : marks();
  for (const mark of pending) paintMark(context, mark, width, height, mode === "coordinate");
}

function fitImage() {
  const active = activeImage();
  if (!active) return;
  const style = getComputedStyle(viewport);
  const availableWidth = Math.max(1, viewport.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight));
  const availableHeight = Math.max(1, viewport.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom));
  const {naturalWidth, naturalHeight} = active.image;
  const scale = Math.min(availableWidth / naturalWidth, availableHeight / naturalHeight, 1) * zoom;
  surface = {width: Math.max(1, Math.round(naturalWidth * scale)), height: Math.max(1, Math.round(naturalHeight * scale))};
  frame.style.width = surface.width + "px";
  frame.style.height = surface.height + "px";
  const resolution = Math.min(window.devicePixelRatio || 1, 4096 / Math.max(surface.width, surface.height));
  overlay.width = Math.max(1, Math.round(surface.width * resolution));
  overlay.height = Math.max(1, Math.round(surface.height * resolution));
  context.setTransform(overlay.width / surface.width, 0, 0, overlay.height / surface.height, 0, 0);
  $("zoom-fit").textContent = Math.round(scale * 100) + "%";
  paint();
}

function show(next) {
  view = next;
  zoom = 1;
  gesture = null;
  const active = activeImage();
  frame.hidden = !active;
  $("empty").hidden = Boolean(active);
  if (active) preview.src = active.url;
  fitImage();
  refreshControls();
}

async function readImage(blob, name, format) {
  const url = URL.createObjectURL(blob);
  const image = new Image();
  image.src = url;
  try {
    await image.decode();
    return {blob, image, url, name, format, marks: {coordinate: [], paint: []}};
  } catch {
    URL.revokeObjectURL(url);
    throw new Error("无法读取图片，请检查文件格式。");
  }
}

async function fetchImage(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error("读取图像失败，请重试。");
  return response.blob();
}

function toDataUrl(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(new Error("读取参考图失败。"));
    reader.readAsDataURL(blob);
  });
}

function dispose(image) {
  if (image) URL.revokeObjectURL(image.url);
}

function useFile(file) {
  if (!file) return;
  run("正在打开图片…", async () => {
    const type = file.type || supportedTypes[file.name.split(".").pop().toLowerCase()];
    if (!Object.values(supportedTypes).includes(type)) throw new Error("请选择 PNG、JPEG、WebP 或 GIF。");
    const data = type === file.type ? file : new Blob([file], {type});
    const next = await readImage(data, file.name);
    dispose(original);
    dispose(result);
    original = next;
    result = null;
    if (prompt.value === examplePrompt) prompt.value = "";
    $("debug-output").hidden = true;
    show("original");
  });
}

function pointInCanvas(event) {
  const rect = overlay.getBoundingClientRect();
  const clamp = value => Math.max(0, Math.min(1, value));
  return {
    x: clamp((event.clientX - rect.left) / rect.width),
    y: clamp((event.clientY - rect.top) / rect.height),
  };
}

overlay.onpointerdown = event => {
  if (busy || !activeImage() || event.button !== 0 || gesture) return;
  if (marks().length >= 20) {
    status("最多可添加 20 处标注。", true);
    return;
  }
  const start = pointInCanvas(event);
  if (tool === "point") {
    marks().push({type: tool, start});
    paint();
    refreshControls();
    return;
  }
  const mark = {type: tool, start, end: start, color: $("ink-color").value,
    stroke: $("ink-width").valueAsNumber / Math.min(surface.width, surface.height)};
  if (tool === "brush") mark.path = [];
  gesture = {pointer: event.pointerId, mark};
  overlay.setPointerCapture(event.pointerId);
};

overlay.onpointermove = event => {
  if (gesture?.pointer !== event.pointerId) return;
  const point = pointInCanvas(event);
  const {mark} = gesture;
  if (mark.type === "brush") mark.path.push(point);
  mark.end = point;
  paint(mark);
};

overlay.onpointerup = event => {
  if (gesture?.pointer !== event.pointerId) return;
  const {mark} = gesture;
  mark.end = pointInCanvas(event);
  if (mark.type === "brush") mark.path.push(mark.end);
  if (mark.type === "box") {
    const [left, top, right, bottom] = boxCoordinates(mark);
    if (right > left && bottom > top) marks().push(mark);
  } else if (mark.type === "brush" ? mark.path.length > 1 : Math.hypot(mark.end.x - mark.start.x, mark.end.y - mark.start.y) > .004) {
    marks().push(mark);
  }
  gesture = null;
  paint();
  refreshControls();
};

overlay.onpointercancel = () => { gesture = null; paint(); };

for (const button of modeButtons) {
  button.onclick = () => {
    gesture = null;
    mode = button.dataset.mode;
    tool = mode === "coordinate" ? "box" : "brush";
    paint();
    refreshControls();
  };
}
for (const button of toolButtons) {
  button.onclick = () => { tool = button.dataset.tool; refreshControls(); };
}

$("file-input").onchange = event => {
  const file = event.target.files[0];
  event.target.value = "";
  useFile(file);
};
viewport.ondragover = event => {
  if (!event.dataTransfer.types.includes("Files")) return;
  event.preventDefault();
  viewport.classList.add("dragging");
};
viewport.ondragleave = event => {
  if (!viewport.contains(event.relatedTarget)) viewport.classList.remove("dragging");
};
viewport.ondrop = event => {
  event.preventDefault();
  viewport.classList.remove("dragging");
  useFile(event.dataTransfer.files[0]);
};
$("original-view").onclick = () => show("original");
$("result-view").onclick = () => show("result");
$("undo").onclick = () => { marks().pop(); paint(); refreshControls(); };
$("clear").onclick = () => { marks().length = 0; paint(); refreshControls(); };
prompt.oninput = refreshControls;
$("zoom-fit").onclick = () => { zoom = 1; fitImage(); };
$("zoom-out").onclick = () => { zoom = Math.max(.4, zoom / 1.25); fitImage(); };
$("zoom-in").onclick = () => { zoom = Math.min(4, zoom * 1.25); fitImage(); };
$("model").onchange = () => {
  $("uhd").disabled = $("model").value !== "5.5";
  if ($("uhd").disabled && $("size").value === "3840x2160") $("size").value = "2K";
};
$("background").onchange = () => {
  const transparent = $("background").value === "transparent";
  if (transparent) $("format").value = "png";
  $("format").options[1].disabled = transparent;
};
new ResizeObserver(fitImage).observe(viewport);

function markedImage(active) {
  const canvas = document.createElement("canvas");
  canvas.width = active.image.naturalWidth;
  canvas.height = active.image.naturalHeight;
  const ctx = canvas.getContext("2d");
  ctx.drawImage(active.image, 0, 0);
  for (const mark of marks()) paintMark(ctx, mark, canvas.width, canvas.height, false);
  return canvas.toDataURL("image/png");
}

$("generate").onclick = () => run("正在生成编辑结果…", async () => {
  const active = activeImage();
  const body = {
    prompt: prompt.value.trim(),
    model: $("model").value,
    size: $("size").value,
    output_format: $("format").value,
    background: $("background").value || undefined,
    watermark: $("watermark").checked,
    debug: $("debug").checked,
  };
  if (mode === "coordinate") {
    body.image = await toDataUrl(active.blob);
    body.points = marks().filter(mark => mark.type === "point").map(mark => coordinate(mark.start).join(","));
    body.bboxes = marks().filter(mark => mark.type === "box").map(mark => boxCoordinates(mark).join(","));
  } else {
    body.image = markedImage(active);
    body.prompt = "根据图1中的手绘标记定位编辑区域。用户要求：" + body.prompt +
      "。只修改标记所指的区域，去除标记笔迹，保持其他区域一致。";
  }
  const response = await fetch("/api/generate", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok || !data.ok) throw new Error(data.error || "生成失败，请重试。");
  const next = await readImage(await fetchImage(data.preview_url), "编辑结果", data.format);
  dispose(result);
  result = next;
  const debug = $("debug-output");
  debug.hidden = !data.debug;
  debug.textContent = data.debug ? JSON.stringify(data.debug, null, 2) : "";
  show("result");
  status("生成完成。可以在结果图上继续标注。");
});

$("download").onclick = () => {
  if (!result) return;
  const link = document.createElement("a");
  link.href = result.url;
  link.download = "seedream-edit." + result.format;
  link.click();
};

const examplePrompt = "把气垫鞋底改成半透明的冰蓝色，保留鞋面、光影和背景。";
run("正在载入示例图…", async () => {
  original = await readImage(await fetchImage("/studio/assets/image-edit.jpg"), "示例图 · 悬浮跑鞋");
  original.marks.coordinate.push({type: "box", start: {x: .225, y: .467}, end: {x: .76, y: .72}});
  prompt.value = examplePrompt;
  show("original");
});
