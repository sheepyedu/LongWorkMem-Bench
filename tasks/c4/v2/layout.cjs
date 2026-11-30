// Compare rendered ink and click targets belonging to distinct UI elements.
// Clip each box to its own scroll ancestors, so offscreen columns cannot obscure a label.
async function intersections(page) {
  await page.evaluate(() => document.fonts.ready);
  return page.evaluate(() => {
    const scope = document.querySelector("dialog[open]") || document.body;
    const box = (rect) => ({
      left: rect.left,
      top: rect.top,
      right: rect.right,
      bottom: rect.bottom,
    });
    function visibleRect(rect, parent) {
      const r = box(rect);
      for (let el = parent; el; el = el.parentElement) {
        const style = getComputedStyle(el);
        if (
          style.visibility === "hidden" ||
          Number(style.opacity) === 0 ||
          style.display === "none" ||
          style.clipPath === "inset(50%)" ||
          (style.clip !== "auto" && el.offsetWidth <= 2)
        )
          return null;
        const bounds = el.getBoundingClientRect();
        if (style.overflowX !== "visible") {
          r.left = Math.max(r.left, bounds.left);
          r.right = Math.min(r.right, bounds.right);
        }
        if (style.overflowY !== "visible") {
          r.top = Math.max(r.top, bounds.top);
          r.bottom = Math.min(r.bottom, bounds.bottom);
        }
      }
      return r.right - r.left > 2 && r.bottom - r.top > 2 ? r : null;
    }
    const controls = [...scope.querySelectorAll('button,[role="button"]')]
      .map((el) => ({
        el,
        name: el.getAttribute("aria-label") || el.textContent.trim(),
        rect: visibleRect(el.getBoundingClientRect(), el.parentElement),
      }))
      .filter(
        (c) =>
          c.rect &&
          c.el.checkVisibility({
            opacityProperty: true,
            visibilityProperty: true,
          }),
      );
    const problems = [];
    const walker = document.createTreeWalker(scope, NodeFilter.SHOW_TEXT);
    const tokens = [];
    while (walker.nextNode()) {
      const node = walker.currentNode,
        el = node.parentElement;
      if (
        !el ||
        !el.checkVisibility({
          opacityProperty: true,
          visibilityProperty: true,
        }) ||
        el.closest("script,style,template,[hidden]")
      )
        continue;
      for (const word of node.textContent.matchAll(/\S+/g)) {
        const range = document.createRange();
        range.setStart(node, word.index);
        range.setEnd(node, word.index + word[0].length);
        for (const r of range.getClientRects()) {
          const rect = visibleRect(r, el);
          if (rect) tokens.push({ el, text: word[0], rect });
        }
      }
    }
    for (const token of tokens) {
      for (const c of controls) {
        if (c.el.contains(token.el)) continue;
        const a = token.rect,
          b = c.rect;
        const intersection =
          Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left)) *
          Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
        if (intersection > (a.right - a.left) * (a.bottom - a.top) * 0.65) {
          problems.push({
            text: token.text,
            control: c.name,
            textRect: a,
            controlRect: b,
          });
          break;
        }
      }
      if (problems.length >= 8) break;
    }
    return problems;
  });
}
module.exports = { intersections };
