"use strict";

// Small bar charts, one measure each, so every chart has a single honest scale.
const Charts = (() => {
  const SVG = "http://www.w3.org/2000/svg";
  const HEIGHT = 160, TOP = 8, BOTTOM = 24, LEFT = 56;

  function svg(name, attributes, parent) {
    const element = document.createElementNS(SVG, name);
    for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, value);
    if (parent) parent.append(element);
    return element;
  }

  // Round up to a simple multiple of a power of ten, so the axis has tidy labels.
  function tidy(value) {
    if (value <= 2) return 2;
    const power = 10 ** Math.floor(Math.log10(value));
    return [1, 2, 3, 4, 5, 6, 8, 10].map((step) => step * power).find((step) => step >= value);
  }

  function bar(x, width, top, base) {
    const radius = Math.min(4, width / 2, base - top);
    return `M${x},${base}V${top + radius}Q${x},${top} ${x + radius},${top}H${x + width - radius}` +
      `Q${x + width},${top} ${x + width},${top + radius}V${base}Z`;
  }

  // Place every chart before drawing any, because each one added changes the width of the others.
  function drawAll(parent, charts) {
    const placed = charts.map(({ title, points }) => [place(parent, title), title, points]);
    for (const [figure, title, points] of placed) draw(figure, title, points);
  }

  function place(parent, title) {
    const figure = document.createElement("div");
    figure.className = "chart";
    const heading = document.createElement("h3");
    heading.textContent = title;
    figure.append(heading);
    parent.append(figure);
    return figure;
  }

  function draw(figure, title, points) {
    const width = Math.max(figure.clientWidth, 240);
    const total = points.reduce((sum, point) => sum + point.value, 0);
    const image = svg("svg", { viewBox: `0 0 ${width} ${HEIGHT}`, role: "img",
      "aria-label": `${title}. Total ${total.toLocaleString()}. Values are in the table below.` }, figure);
    const top = tidy(Math.max(...points.map((point) => point.value)));
    const base = HEIGHT - BOTTOM;
    const y = (value) => base - (value / top) * (base - TOP);
    for (const value of [0, top / 2, top]) {
      svg("line", { class: "grid", x1: LEFT, x2: width, y1: y(value), y2: y(value) }, image);
      svg("text", { class: "tick", x: LEFT - 8, y: y(value) + 4, "text-anchor": "end" }, image).textContent =
        value.toLocaleString(undefined, { notation: "compact" });
    }

    const tip = document.createElement("div");
    tip.className = "tip";
    tip.hidden = true;
    figure.append(tip);

    const slot = (width - LEFT) / points.length;
    const thick = Math.min(24, slot - 2);
    const every = Math.ceil(points.length / Math.max(2, Math.floor((width - LEFT) / 80)));
    points.forEach((point, index) => {
      const x = LEFT + index * slot;
      if (point.value > 0) svg("path", { class: "mark", d: bar(x + (slot - thick) / 2, thick, Math.min(y(point.value), base - 1), base) }, image);
      if (index % every === 0) {
        svg("text", { class: "tick", x: x + slot / 2, y: HEIGHT - 6, "text-anchor": "middle" }, image).textContent = point.label;
      }
      const hit = svg("rect", { class: "hit", x, y: TOP, width: slot, height: base - TOP }, image);
      hit.addEventListener("pointerenter", () => {
        tip.textContent = `${point.label}: ${point.value.toLocaleString()}`;
        tip.hidden = false;
        tip.style.left = `${Math.max(0, Math.min(x + slot / 2 - tip.offsetWidth / 2, figure.clientWidth - tip.offsetWidth))}px`;
      });
      hit.addEventListener("pointerleave", () => { tip.hidden = true; });
    });
  }

  return { drawAll };
})();
