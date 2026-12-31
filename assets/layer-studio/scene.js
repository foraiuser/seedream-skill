export function loadImage(url) {
  const image = new Image();
  image.draggable = false;
  image.src = url;
  return image.decode().then(() => image);
}

export function boxFromCorners(box) {
  if (!Array.isArray(box) || box.length !== 4 || !box.every(Number.isFinite)) return null;
  const [x, y, right, bottom] = box;
  if (right <= x || bottom <= y) return null;
  return {x, y, width: right - x, height: bottom - y};
}

export function corners(box) {
  return [box.x, box.y, box.x + box.width, box.y + box.height];
}

export function place(element, box) {
  element.style.left = box.x + "px";
  element.style.top = box.y + "px";
  element.style.width = box.width + "px";
  element.style.height = box.height + "px";
}

export function resizeBox(box, anchor, factor) {
  const minFactor = Math.min(1, Math.max(8 / box.width, 8 / box.height));
  const safe = Math.min(20, Math.max(minFactor, factor));
  return {
    x: box.x + box.width * anchor.x * (1 - safe),
    y: box.y + box.height * anchor.y * (1 - safe),
    width: box.width * safe,
    height: box.height * safe,
  };
}

export function layerFromResult(item, image, baseBox) {
  const z = item.z_index;
  const absolute = boxFromCorners(item.bounding_box?.absolute);
  const normalized = boxFromCorners(item.bounding_box?.normalized);
  let initial = absolute;
  if (!initial && normalized) {
    initial = {
      x: normalized.x * baseBox.width / 1000,
      y: normalized.y * baseBox.height / 1000,
      width: normalized.width * baseBox.width / 1000,
      height: normalized.height * baseBox.height / 1000,
    };
  }
  if (z !== 0 && !initial) throw new Error("图层缺少可用的定位坐标。");
  const original = z === 0 ? baseBox : initial;
  const lines = (item.text_recognition?.lines || []).flatMap(line => {
    const box = boxFromCorners(line.unrotated_bounding_box?.absolute || line.bounding_box?.absolute);
    if (!box) return [];
    const originalText = line.runs?.map(run => run.text).join("") || line.text || "";
    return [{
      box, originalText,
      text: originalText,
      style: line.runs?.[0]?.style || {},
      angle: Number(line.rotation_angle) || 0,
    }];
  });
  return {
    z, name: z === 0 ? "底图" : item.name || "图层 " + z,
    original, box: {...original}, image, visible: true, textMode: false, lines,
    description: item.description,
    textRecognition: item.text_recognition,
  };
}

function textGeometry(layer, line) {
  const sx = layer.box.width / layer.original.width;
  const sy = layer.box.height / layer.original.height;
  const style = line.style;
  return {
    x: (line.box.x - layer.original.x) * sx,
    y: (line.box.y - layer.original.y) * sy,
    width: line.box.width * sx,
    height: line.box.height * sy,
    fontSize: Math.max(1, (Number(style.font_size) || line.box.height * .8) * sy),
    angle: line.angle,
    color: /^#[\da-f]{3,8}$/i.test(style.foreground_color || "") ? style.foreground_color : "#ffffff",
    family: String(style.similar_font_family || "Arial").replace(/[^\p{L}\p{N} _-]/gu, ""),
    bold: Boolean(style.bold), italic: Boolean(style.italic),
  };
}

export function updateLayerElement(layer, element) {
  place(element, layer.box);
  element.hidden = !layer.visible;
  if (!layer.textMode) {
    if (element.firstChild !== layer.image) element.replaceChildren(layer.image);
    return;
  }
  element.replaceChildren(...layer.lines.map(line => {
    const text = document.createElement("span");
    const geometry = textGeometry(layer, line);
    text.className = "ocr-line";
    text.textContent = line.text;
    place(text, geometry);
    Object.assign(text.style, {
      color: geometry.color,
      fontFamily: '"' + geometry.family + '", Arial, sans-serif',
      fontSize: geometry.fontSize + "px",
      lineHeight: geometry.height + "px",
      fontWeight: geometry.bold ? "700" : "400",
      fontStyle: geometry.italic ? "italic" : "normal",
      textDecoration: [line.style.underline && "underline", line.style.strikethrough && "line-through"].filter(Boolean).join(" "),
      transform: "rotate(" + geometry.angle + "deg)",
    });
    return text;
  }));
}

export function drawLayer(context, layer) {
  if (!layer.visible) return;
  const {x, y, width, height} = layer.box;
  if (!layer.textMode) {
    context.drawImage(layer.image, x, y, width, height);
    return;
  }
  for (const line of layer.lines) {
    const g = textGeometry(layer, line);
    context.save();
    context.translate(x + g.x, y + g.y + g.height / 2);
    context.rotate(g.angle * Math.PI / 180);
    context.fillStyle = g.color;
    context.font = (g.italic ? "italic " : "") + (g.bold ? "700 " : "") + g.fontSize + 'px "' + g.family + '", Arial, sans-serif';
    context.textBaseline = "middle";
    context.fillText(line.text, 0, 0);
    const lineWidth = context.measureText(line.text).width;
    if (line.style.underline) context.fillRect(0, g.fontSize * .43, lineWidth, Math.max(1, g.fontSize / 24));
    if (line.style.strikethrough) context.fillRect(0, 0, lineWidth, Math.max(1, g.fontSize / 24));
    context.restore();
  }
}
