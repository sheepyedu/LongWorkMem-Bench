export const app = document.querySelector('#app');
export function button(label, act, parent=app) {
  const node=document.createElement('button');
  node.textContent=label;
  node.onclick=act;
  parent.append(node);
  return node;
}
export function title(text) {
  app.replaceChildren();
  const h=document.createElement('h1'); h.textContent=text; app.append(h);
}

