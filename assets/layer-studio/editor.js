import {boxFromCorners, corners, drawLayer, layerFromResult, loadImage, place, resizeBox, updateLayerElement} from "./scene.js";

const $ = id => document.getElementById(id);
const stage = $("stage");
const frame = $("frame");
const viewport = $("viewport");
const assetRoot = "/studio/layers/assets/";
const png = "image/png";
let scene = null;
let source = null;
let selected = null;
let view = "composed";
let fitScale = 1;
let zoom = 1;
let busy = false;
let annotate = false;
let marks = [];
let gesture = null;
let selectionBox = null;
let markGroup = null;
let layerElements = new Map();

function status(message, error = false) {
  $("status").textContent = message;
  $("status").classList.toggle("error", error);
}

function refreshActions() {
  $("split").disabled = busy || !source;
  $("source-file").disabled = $("import-pack").disabled = busy;
  $("export-pack").disabled = $("export-image").disabled = $("reset").disabled = busy || !scene;
  $("download-layer").disabled = busy || !selected;
  $("repaint").disabled = busy || !selected || !$("repaint-prompt").value.trim();
  $("view-source").disabled = !source;
  $("view-composed").disabled = !scene;
  $("max-images").disabled = $("ocr-enabled").disabled = $("split-model").value !== "5.5";
  $("annotate").hidden = view !== "source" || !source;
  $("clear-marks").hidden = view !== "source" || !marks.length;
  $("annotate").setAttribute("aria-pressed", String(annotate));
  $("view-source").setAttribute("aria-pressed", String(view === "source"));
  $("view-composed").setAttribute("aria-pressed", String(view === "composed"));
  stage.classList.toggle("annotating", annotate);
}

async function run(label, action) {
  if (busy) return;
  busy = true;
  $("busy-label").textContent = label;
  $("busy").hidden = false;
  refreshActions();
  try {
    await action();
  } catch (error) {
    status(error.message || String(error), true);
  } finally {
    busy = false;
    $("busy").hidden = true;
    refreshActions();
  }
}

async function post(path, body) {
  const response = await fetch(path, {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(body),
  });
  const result = await response.json();
  if (!response.ok || !result.ok) throw new Error(result.error || "请求失败。");
  return result;
}

function currentSize() {
  if (view === "source" && source) return {width: source.image.naturalWidth, height: source.image.naturalHeight};
  return scene?.size;
}

function fitBoard() {
  const size = currentSize();
  if (!size) return;
  const width = Math.max(1, viewport.clientWidth - 44);
  const height = Math.max(1, viewport.clientHeight - 44);
  fitScale = Math.min(width / size.width, height / size.height, 1);
  const scale = fitScale * zoom;
  stage.style.width = size.width + "px";
  stage.style.height = size.height + "px";
  stage.style.transform = "scale(" + scale + ")";
  stage.style.setProperty("--board-stroke", Math.max(1, 2 / scale) + "px");
  stage.style.setProperty("--handle-size", Math.max(5, 9 / scale) + "px");
  frame.style.width = (size.width * scale) + "px";
  frame.style.height = (size.height * scale) + "px";
  $("zoom-label").textContent = Math.round(scale * 100) + "%";
  $("canvas-size").textContent = size.width + " × " + size.height;
}

function updateSelection() {
  if (!selectionBox) return;
  selectionBox.hidden = !selected?.visible;
  if (selected) place(selectionBox, selected.box);
}

function renderMarks(temporary) {
  if (!markGroup) return;
  const boxes = temporary ? [...marks, temporary] : marks;
  markGroup.replaceChildren(...boxes.map(box => {
    const marker = document.createElement("div");
    marker.className = box.width === 0 ? "mark-box mark-point" : "mark-box";
    place(marker, box);
    return marker;
  }));
}

function renderBoard() {
  layerElements = new Map();
  selectionBox = markGroup = null;
  const size = currentSize();
  frame.hidden = !size;
  $("empty").hidden = Boolean(size);
  stage.replaceChildren();
  if (size && view === "source") {
    const preview = source.image.cloneNode();
    preview.className = "reference-image";
    preview.alt = "参考图";
    markGroup = document.createElement("div");
    stage.append(preview, markGroup);
    renderMarks();
  } else if (size) {
    const artwork = document.createElement("div");
    artwork.className = "artwork";
    for (const layer of scene.layers) {
      const element = document.createElement("div");
      element.className = layer.z === 0 ? "board-layer base" : "board-layer";
      element.dataset.layer = String(layer.z);
      element.style.zIndex = String(layer.z);
      layer.image.alt = layer.name;
      updateLayerElement(layer, element);
      artwork.append(element);
      layerElements.set(layer.z, element);
    }
    selectionBox = document.createElement("div");
    selectionBox.className = "selection";
    for (const corner of ["nw", "ne", "sw", "se"]) {
      const handle = document.createElement("span");
      handle.className = "corner";
      handle.dataset.corner = corner;
      selectionBox.append(handle);
    }
    stage.append(artwork, selectionBox);
    updateSelection();
  }
  fitBoard();
  refreshActions();
}

function renderLayerList() {
  const layers = scene?.layers || [];
  $("layer-count").textContent = layers.length ? (layers.length - 1) + " 层 · 1 底图" : "";
  $("layer-list").replaceChildren(...[...layers].reverse().map(layer => {
    const row = document.createElement("li");
    row.className = "layer-row" + (layer === selected ? " active" : "");
    row.dataset.layer = String(layer.z);
    const pick = document.createElement("button");
    pick.type = "button";
    pick.className = "pick";
    const thumb = layer.image.cloneNode();
    thumb.alt = "";
    const caption = document.createElement("span");
    caption.className = "layer-caption";
    const name = document.createElement("strong");
    name.textContent = layer.name;
    name.title = layer.name;
    const detail = document.createElement("small");
    detail.textContent = layer.z === 0 ? "背景" : (layer.lines.length ? "文字图层" : "图层 " + layer.z);
    caption.append(name, detail);
    pick.append(thumb, caption);
    pick.disabled = layer.z === 0;
    pick.onclick = () => selectLayer(layer);
    const visibility = document.createElement("button");
    visibility.type = "button";
    visibility.className = "visibility";
    visibility.textContent = layer.visible ? "◉" : "○";
    visibility.setAttribute("aria-label", (layer.visible ? "隐藏" : "显示") + layer.name);
    visibility.onclick = () => {
      layer.visible = !layer.visible;
      if (layerElements.has(layer.z)) updateLayerElement(layer, layerElements.get(layer.z));
      updateSelection();
      renderLayerList();
    };
    row.append(pick, visibility);
    if (layer.z === 0) {
      const download = document.createElement("button");
      download.type = "button";
      download.className = "quiet";
      download.textContent = "↓";
      download.setAttribute("aria-label", "下载底图");
      download.onclick = () => downloadLayer(layer);
      row.append(download);
    }
    return row;
  }));
}

function updatePosition() {
  if (!selected) return;
  const b = selected.box;
  $("layer-position").textContent = "X " + Math.round(b.x) + "  Y " + Math.round(b.y) + "  ·  " + Math.round(b.width) + " × " + Math.round(b.height);
}

function renderInspector() {
  $("inspector").hidden = !selected || view !== "composed";
  if (!selected) return;
  $("selected-name").textContent = selected.name;
  updatePosition();
  $("ocr-panel").hidden = !selected.lines.length;
  $("text-mode").checked = selected.textMode;
  $("ocr-lines").replaceChildren(...selected.lines.map((line, index) => {
    const textarea = document.createElement("textarea");
    textarea.rows = 1;
    textarea.value = line.text;
    textarea.setAttribute("aria-label", "OCR 第 " + (index + 1) + " 行");
    textarea.oninput = () => {
      line.text = textarea.value;
      selected.textMode = true;
      $("text-mode").checked = true;
      refreshLayer(selected);
    };
    const field = document.createElement("label");
    field.className = "field";
    field.append(textarea);
    return field;
  }));
}

function selectLayer(layer) {
  if (busy) return;
  if (selected !== layer) {
    selected = layer;
    $("repaint-prompt").value = "";
    $("repaint-files").value = "";
  }
  view = "composed";
  annotate = false;
  if (!selectionBox) renderBoard();
  updateSelection();
  renderLayerList();
  renderInspector();
  refreshActions();
}

function refreshLayer(layer) {
  const element = layerElements.get(layer.z);
  if (element) updateLayerElement(layer, element);
  updateSelection();
  updatePosition();
}

function changeView(next) {
  view = next;
  annotate = false;
  zoom = 1;
  renderBoard();
  renderInspector();
}

function releaseImage(image) {
  if (image?.src.startsWith("blob:")) URL.revokeObjectURL(image.src);
}

function replaceSource(next) {
  releaseImage(source?.image);
  source = next;
  marks = [];
}

function replaceScene(next) {
  for (const layer of scene?.layers || []) releaseImage(layer.image);
  scene = next;
  selected = next.layers.find(layer => layer.lines.length) || next.layers.find(layer => layer.z !== 0) || null;
  $("repaint-prompt").value = "";
  $("repaint-files").value = "";
  changeView("composed");
  renderLayerList();
}

async function decodeLayers(items, assetUrl) {
  const base = items.find(item => item.z_index === 0);
  if (!base) throw new Error("当前结果缺少底图。");
  const image = await loadImage(assetUrl(base));
  const size = {width: image.naturalWidth, height: image.naturalHeight};
  const baseBox = {x: 0, y: 0, ...size};
  const ordered = [...items].sort((a, b) => a.z_index - b.z_index);
  const layers = await Promise.all(ordered.map(async item => {
    const layerImage = item === base ? image : await loadImage(assetUrl(item));
    return layerFromResult(item, layerImage, baseBox);
  }));
  return {size, layers};
}

function dataUrl(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(new Error("读取图像失败。"));
    reader.readAsDataURL(blob);
  });
}

async function getBlob(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error("读取结果图像失败。");
  return response.blob();
}

function normalizedMark(box) {
  const width = source.image.naturalWidth;
  const height = source.image.naturalHeight;
  const convert = (n, span) => Math.min(999, Math.max(0, Math.round(n * 1000 / span)));
  const [x, y, right, bottom] = corners(box);
  return [convert(x, width), convert(y, height), convert(right, width), convert(bottom, height)];
}

$("source-file").onchange = () => {
  const file = $("source-file").files[0];
  if (!file) return;
  run("正在打开参考图…", async () => {
    const url = URL.createObjectURL(file);
    try {
      const image = await loadImage(url);
      replaceSource({image, file});
      changeView("source");
      status(file.name);
    } catch (error) {
      URL.revokeObjectURL(url);
      throw error;
    }
  });
};

$("split").onclick = () => {
  if (!$("max-images").reportValidity()) return;
  run("正在生成图层…", async () => {
    const coordinates = marks.map(normalizedMark);
    const bboxes = coordinates.filter(([x, y, right, bottom]) => right > x && bottom > y).map(box => box.join(","));
    const points = coordinates.filter(([x, y, right, bottom]) => right === x && bottom === y).map(box => box.slice(0, 2).join(","));
    const input = source.file || await getBlob(source.image.src);
    const model = $("split-model").value;
    const body = {
      image: await dataUrl(input),
      prompt: $("split-prompt").value.trim(),
      size: $("split-size").value,
      model, output_format: $("base-format").value, bboxes, points,
    };
    if (model === "5.5") {
      body.max_images = $("max-images").valueAsNumber;
      body.text_recognition = $("ocr-enabled").checked;
    }
    const result = await post("/api/layers", body);
    const next = await decodeLayers(result.layers, layer => layer.preview_url);
    replaceScene(next);
    status("已生成 " + (scene.layers.length - 1) + " 个图层和 1 张底图。");
  });
};

function pointerInImage(event) {
  const rect = stage.getBoundingClientRect();
  const scale = fitScale * zoom;
  const {width, height} = currentSize();
  return {
    x: Math.max(0, Math.min(width, (event.clientX - rect.left) / scale)),
    y: Math.max(0, Math.min(height, (event.clientY - rect.top) / scale)),
  };
}

function boxBetween(start, end, near) {
  if (Math.hypot(start.x - end.x, start.y - end.y) < near) return {x: start.x, y: start.y, width: 0, height: 0};
  return {x: Math.min(start.x, end.x), y: Math.min(start.y, end.y), width: Math.abs(start.x - end.x), height: Math.abs(start.y - end.y)};
}

stage.onpointerdown = event => {
  if (busy || event.button !== 0) return;
  if (view === "source") {
    if (!annotate || marks.length >= 20) return;
    gesture = {start: pointerInImage(event), pointerId: event.pointerId};
  } else {
    const handle = event.target.dataset.corner;
    const element = event.target.closest(".board-layer");
    const layer = handle ? selected : scene?.layers.find(item => String(item.z) === element?.dataset.layer && item.z !== 0);
    if (!layer) {
      selectLayer(null);
      return;
    }
    selectLayer(layer);
    gesture = {layer, handle, box: {...layer.box}, x: event.clientX, y: event.clientY, pointerId: event.pointerId};
  }
  stage.setPointerCapture(event.pointerId);
  event.preventDefault();
};

stage.onpointermove = event => {
  if (gesture?.pointerId !== event.pointerId) return;
  const scale = fitScale * zoom;
  if (gesture.start) {
    renderMarks(boxBetween(gesture.start, pointerInImage(event), 4 / scale));
    return;
  }
  const {layer, box, handle, x, y} = gesture;
  const dx = (event.clientX - x) / scale;
  const dy = (event.clientY - y) / scale;
  if (handle) {
    const left = handle.endsWith("w");
    const top = handle.startsWith("n");
    const projected = (left ? -dx : dx) * box.width + (top ? -dy : dy) * box.height;
    const factor = 1 + projected / (box.width ** 2 + box.height ** 2);
    layer.box = resizeBox(box, {x: left ? 1 : 0, y: top ? 1 : 0}, factor);
  } else {
    layer.box = {...box, x: box.x + dx, y: box.y + dy};
  }
  refreshLayer(layer);
};

stage.onpointerup = event => {
  if (gesture?.pointerId !== event.pointerId) return;
  if (gesture.start) {
    marks.push(boxBetween(gesture.start, pointerInImage(event), 4 / (fitScale * zoom)));
    renderMarks();
    refreshActions();
  }
  gesture = null;
};

stage.onpointercancel = () => {
  gesture = null;
  renderMarks();
};

viewport.addEventListener("wheel", event => {
  if (!currentSize() || busy) return;
  const factor = Math.exp(-Math.max(-200, Math.min(200, event.deltaY)) * .002);
  if (event.ctrlKey || event.metaKey) {
    zoom = Math.min(4, Math.max(.25, zoom * factor));
    fitBoard();
  } else if (view === "composed" && selected?.visible && stage.contains(event.target)) {
    selected.box = resizeBox(selected.box, {x: .5, y: .5}, factor);
    refreshLayer(selected);
  } else {
    return;
  }
  event.preventDefault();
}, {passive: false});

$("view-source").onclick = () => changeView("source");
$("view-composed").onclick = () => changeView("composed");
$("annotate").onclick = () => {
  annotate = !annotate;
  if (annotate) status("在原图上单击选点，或拖动框选。");
  refreshActions();
};
$("clear-marks").onclick = () => { marks = []; renderMarks(); refreshActions(); };
$("split-model").onchange = refreshActions;
$("fit").onclick = () => { zoom = 1; fitBoard(); };
$("reset").onclick = () => {
  for (const layer of scene.layers) layer.box = {...layer.original};
  renderBoard();
  updatePosition();
  status("已恢复拆分时的位置和尺寸。");
};
$("text-mode").onchange = () => {
  if (!selected) return;
  selected.textMode = $("text-mode").checked;
  refreshLayer(selected);
};
$("reset-text").onclick = () => {
  if (!selected) return;
  for (const line of selected.lines) line.text = line.originalText;
  selected.textMode = false;
  refreshLayer(selected);
  renderInspector();
};
$("repaint-prompt").oninput = refreshActions;
new ResizeObserver(fitBoard).observe(viewport);

function canvasBlob(canvas) {
  return new Promise((resolve, reject) => {
    canvas.toBlob(blob => blob ? resolve(blob) : reject(new Error("无法导出这个尺寸的图片。")), png);
  });
}

function saveBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function extension(type) {
  if (type === "image/jpeg") return "jpg";
  if (type === "image/webp") return "webp";
  return "png";
}

function mediaType(path) {
  if (/\.jpe?g$/i.test(path)) return "image/jpeg";
  return /\.webp$/i.test(path) ? "image/webp" : png;
}

function downloadLayer(layer) {
  run("正在准备下载…", async () => {
    const blob = await getBlob(layer.image.src);
    saveBlob(blob, (layer.z === 0 ? "base" : "layer-" + layer.z) + "." + extension(blob.type));
  });
}

$("download-layer").onclick = () => downloadLayer(selected);
$("export-image").onclick = () => run("正在渲染合成图…", async () => {
  const canvas = document.createElement("canvas");
  canvas.width = scene.size.width;
  canvas.height = scene.size.height;
  const context = canvas.getContext("2d");
  for (const layer of scene.layers) drawLayer(context, layer);
  saveBlob(await canvasBlob(canvas), "seedream-composed.png");
  status("已导出合成图。");
});

$("repaint").onclick = () => run("正在重绘选中图层…", async () => {
  const layer = selected;
  const files = Array.from($("repaint-files").files);
  if (files.length > 9) throw new Error("最多添加 9 张额外参考图。");
  const reference = await getBlob(layer.image.src);
  const result = await post("/api/generate", {
    image: await dataUrl(reference),
    references: await Promise.all(files.map(dataUrl)),
    prompt: $("repaint-prompt").value.trim() + "。保持图层的构图和画面比例，输出单个独立元素，背景透明。",
    model: "5.5",
    size: "1K",
    output_format: "png",
    background: "transparent",
  });
  const image = await loadImage(result.preview_url);
  releaseImage(layer.image);
  layer.image = image;
  layer.lines = [];
  layer.textRecognition = undefined;
  layer.textMode = false;
  refreshLayer(layer);
  renderLayerList();
  renderInspector();
  status("已替换选中图层。");
});

function zipOperation(method, data, options) {
  return import("./vendor/fflate-0.8.2.js").then(zipLibrary => new Promise((resolve, reject) => {
    zipLibrary[method](data, options, (error, result) => {
      if (error) reject(error);
      else resolve(result);
    });
  }));
}

function serializeLayer(layer, file) {
  return {
    z_index: layer.z, name: layer.name, file,
    bounding_box: {absolute: corners(layer.original)},
    edited_box: corners(layer.box),
    visible: layer.visible,
    description: layer.description,
    text_recognition: layer.textRecognition,
    text_mode: layer.textMode,
    lines: layer.lines.map(line => line.text),
  };
}

$("export-pack").onclick = () => run("正在打包图层…", async () => {
  const files = {};
  const metadata = {version: 1, layers: []};
  for (const layer of scene.layers) {
    const blob = await getBlob(layer.image.src);
    const file = "images/layer-" + layer.z + "." + extension(blob.type);
    files[file] = new Uint8Array(await blob.arrayBuffer());
    metadata.layers.push(serializeLayer(layer, file));
  }
  if (source) {
    const blob = source.file || await getBlob(source.image.src);
    metadata.source = "images/reference." + extension(blob.type);
    files[metadata.source] = new Uint8Array(await blob.arrayBuffer());
  }
  files["layers.json"] = new TextEncoder().encode(JSON.stringify(metadata, null, 2));
  const archive = await zipOperation("zip", files, {level: 0});
  saveBlob(new Blob([archive], {type: "application/zip"}), "seedream-layers.zip");
  status("已下载图层结果包。");
});

function verifyArchive(metadata, files) {
  const layers = metadata?.layers;
  if (metadata?.version !== 1 || !Array.isArray(layers) || !layers.length || layers.length > 100) {
    throw new Error("请选择由此工作台导出的图层结果包。");
  }
  const validImage = file => typeof file === "string" && /^images\/(?:reference|layer-\d{1,2})\.(png|jpg|webp)$/.test(file) && files[file];
  const indices = new Set();
  for (const item of layers) {
    const z = item?.z_index;
    if (!Number.isInteger(z) || z < 0 || z > 99 || indices.has(z) || !validImage(item.file)) {
      throw new Error("结果包中的图层图片或顺序无效。");
    }
    indices.add(z);
  }
  if (!indices.has(0) || (metadata.source && !validImage(metadata.source))) throw new Error("结果包缺少图像文件。");
}

$("import-pack").onchange = () => {
  const input = $("import-pack");
  const file = input.files[0];
  input.value = "";
  if (!file) return;
  run("正在加载图层结果包…", async () => {
    let uncompressed = 0;
    const files = await zipOperation("unzip", new Uint8Array(await file.arrayBuffer()), {
      filter: entry => {
        if (entry.name !== "layers.json" && !/^images\/(?:reference|layer-\d{1,2})\.(png|jpg|webp)$/.test(entry.name)) return false;
        uncompressed += entry.originalSize;
        if (uncompressed > 1024 ** 3) throw new Error("结果包解压后超过 1 GB。");
        return true;
      },
    });
    if (!files["layers.json"]) throw new Error("结果包缺少 layers.json。");
    const metadata = JSON.parse(new TextDecoder().decode(files["layers.json"]));
    verifyArchive(metadata, files);
    const allocated = [];
    const imageUrl = path => {
      const url = URL.createObjectURL(new Blob([files[path]], {type: mediaType(path)}));
      allocated.push(url);
      return url;
    };
    try {
      const next = await decodeLayers(metadata.layers, item => imageUrl(item.file));
      const byZ = new Map(metadata.layers.map(item => [item.z_index, item]));
      for (const layer of next.layers) {
        const item = byZ.get(layer.z);
        layer.visible = item.visible !== false;
        layer.box = boxFromCorners(item.edited_box) || {...layer.original};
        layer.textMode = Boolean(item.text_mode && layer.lines.length);
        layer.lines.forEach((line, index) => {
          if (typeof item.lines?.[index] === "string") line.text = item.lines[index];
        });
      }
      const original = metadata.source ? {image: await loadImage(imageUrl(metadata.source))} : null;
      replaceSource(original);
      replaceScene(next);
      $("source-file").value = "";
      status("已加载图层及编辑状态。");
    } catch (error) {
      allocated.forEach(url => URL.revokeObjectURL(url));
      throw error;
    }
  });
};

run("正在加载示例…", async () => {
  const response = await fetch(assetRoot + "example/layers.json");
  if (!response.ok) throw new Error("示例加载失败，请上传参考图。");
  const example = await response.json();
  const location = assetRoot + "example/";
  const next = await decodeLayers(example.layers, item => location + item.file);
  replaceSource({image: await loadImage(location + example.source)});
  replaceScene(next);
  status("已载入示例。上传新图可重新拆分。");
});
