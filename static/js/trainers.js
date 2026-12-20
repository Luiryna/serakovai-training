// Тренажёры: три калькулятора, которые считают прямо в браузере. Данные никуда не отправляются.
(function () {
  "use strict";

  function num(id) {
    var value = parseFloat(String(document.getElementById(id).value).replace(",", ".").replace(/\s/g, ""));
    return isFinite(value) ? value : NaN;
  }
  function fmt(value, digits) {
    return value.toFixed(digits).replace(".", ",");
  }
  function show(id, lines) {
    var box = document.getElementById(id);
    box.textContent = "";
    lines.forEach(function (line) {
      var p = document.createElement("p");
      if (line.strong) {
        var b = document.createElement("strong");
        b.textContent = line.strong;
        p.appendChild(b);
      }
      p.appendChild(document.createTextNode(line.text || ""));
      box.appendChild(p);
    });
    if (box.lastChild) { box.lastChild.style.marginBottom = "0"; }
  }
  function box(prefix) {
    return {x1: num(prefix + "-xtl"), y1: num(prefix + "-ytl"), x2: num(prefix + "-xbr"), y2: num(prefix + "-ybr")};
  }
  function valid(b) {
    return [b.x1, b.y1, b.x2, b.y2].every(function (v) { return !isNaN(v); }) && b.x2 > b.x1 && b.y2 > b.y1;
  }
  function area(b) { return (b.x2 - b.x1) * (b.y2 - b.y1); }
  function watch(ids, fn) {
    ids.forEach(function (id) { document.getElementById(id).addEventListener("input", fn); });
    fn();
  }

  // ---- IoU
  var SVG = "http://www.w3.org/2000/svg";
  function rect(b, stroke, fill) {
    var r = document.createElementNS(SVG, "rect");
    r.setAttribute("x", b.x1); r.setAttribute("y", b.y1);
    r.setAttribute("width", b.x2 - b.x1); r.setAttribute("height", b.y2 - b.y1);
    r.setAttribute("stroke", stroke); r.setAttribute("stroke-width", 3); r.setAttribute("fill", fill);
    return r;
  }
  function iou() {
    var a = box("a"), b = box("b"), canvas = document.getElementById("iou-canvas");
    canvas.textContent = "";
    if (!valid(a) || !valid(b)) {
      show("iou-result", [{text: "У каждой рамки правый край должен быть правее левого, а нижний — ниже верхнего."}]);
      return;
    }
    canvas.appendChild(rect(a, "#62ffd1", "rgba(98,255,209,.25)"));
    canvas.appendChild(rect(b, "#ffe05b", "rgba(255,224,91,.25)"));
    var w = Math.max(0, Math.min(a.x2, b.x2) - Math.max(a.x1, b.x1));
    var h = Math.max(0, Math.min(a.y2, b.y2) - Math.max(a.y1, b.y1));
    var inter = w * h, union = area(a) + area(b) - inter, value = inter / union;
    show("iou-result", [
      {strong: "IoU = " + fmt(value, 2), text: ""},
      {text: "Пересечение " + fmt(inter, 0) + " пикселей², объединение " + fmt(union, 0) + "."},
      {text: "Порог 0,50: " + (value >= 0.5 ? "пара проходит" : "пара не проходит") + ". Порог 0,75: " + (value >= 0.75 ? "пара проходит" : "пара не проходит") + "."}
    ]);
  }
  watch(["a-xtl", "a-ytl", "a-xbr", "a-ybr", "b-xtl", "b-ytl", "b-xbr", "b-ybr"], iou);

  // ---- форматы
  function formats() {
    var W = num("f-w"), H = num("f-h"), b = box("f"), cls = document.getElementById("f-cls").value;
    var names = ["car", "bus", "truck"];
    if (!(W > 0 && H > 0) || !valid(b)) {
      show("formats-result", [{text: "Проверьте размер кадра и углы рамки."}]);
      return;
    }
    if (b.x1 < 0 || b.y1 < 0 || b.x2 > W || b.y2 > H) {
      show("formats-result", [{text: "Рамка выходит за границы кадра. Такую разметку проверка формата не пропустит."}]);
      return;
    }
    var w = b.x2 - b.x1, h = b.y2 - b.y1, cx = (b.x1 + b.x2) / 2, cy = (b.y1 + b.y2) / 2;
    var yolo = [cls, (cx / W).toFixed(8), (cy / H).toFixed(8), (w / W).toFixed(8), (h / H).toFixed(8)].join(" ");
    show("formats-result", [
      {strong: "CVAT XML: ", text: "<box label=\"" + names[cls] + "\" xtl=\"" + b.x1 + "\" ytl=\"" + b.y1 + "\" xbr=\"" + b.x2 + "\" ybr=\"" + b.y2 + "\" />"},
      {strong: "COCO bbox: ", text: "[" + [b.x1, b.y1, w, h].join(", ") + "] — левый верхний угол, ширина, высота"},
      {strong: "YOLO: ", text: yolo},
      {text: "Обратная проверка: левая граница (" + (cx / W).toFixed(4) + " − " + (w / W).toFixed(4) + " / 2) × " + W + " = " + fmt(cx - w / 2, 1) + "."}
    ]);
  }
  watch(["f-w", "f-h", "f-cls", "f-xtl", "f-ytl", "f-xbr", "f-ybr"], formats);
  document.getElementById("f-cls").addEventListener("change", formats);

  // ---- выборка
  function sample() {
    var n = Math.round(num("s-n")), k = Math.round(num("s-k")), total = Math.round(num("s-total"));
    if (!(n > 0) || !(k >= 0) || k > n) {
      show("sample-result", [{text: "Проверено должно быть больше нуля, а ошибок не больше, чем проверено."}]);
      return;
    }
    var share = 100 * k / n, lines = [];
    if (k === 0) {
      var top = Math.min(100, 300 / n);
      lines.push({strong: "В выборке ошибок нет. ", text: "В партии их всё ещё может быть примерно до " + fmt(top, 1) + " %."});
      if (total > 0) { lines.push({text: "Для партии из " + total + " записей это до " + Math.round(total * top / 100) + " ошибочных."}); }
    } else {
      var margin = 100 / Math.sqrt(n), low = Math.max(0, share - margin), high = Math.min(100, share + margin);
      lines.push({strong: "Оценка доли ошибок: " + fmt(share, 1) + " %. ", text: "Грубые границы: от " + fmt(low, 1) + " до " + fmt(high, 1) + " %."});
      if (total > 0) { lines.push({text: "Для партии из " + total + " записей это около " + Math.round(total * share / 100) + " ошибочных, с тем же разбросом."}); }
      lines.push({text: "Чтобы разброс стал вдвое меньше, нужна выборка из " + (n * 4) + " записей."});
    }
    show("sample-result", lines);
  }
  watch(["s-n", "s-k", "s-total"], sample);
})();
