export { acknowledgePublication } from "./publication.js";

export function dialog(row, horizon, apply, restore) {
  const pane = document.createElement("dialog");
  pane.setAttribute("aria-label","Voyage desk");
  pane.style.cssText = "max-width:95vw; overflow:auto; overflow-wrap:anywhere";
  const title = document.createElement("h2");
  title.textContent = row.id + " · " + row.start + "–" + row.end;
  pane.append(title);
  const fields = [];
  for (const key of ["start","end"]) {
    const label = document.createElement("label");
    label.textContent = key === "start" ? "Start minute" : "End minute";
    const field = document.createElement("input");
    field.type = "number";
    field.value = row[key];
    fields.push(field);
    label.append(field);
    pane.append(label);
  }
  const accept = document.createElement("button");
  accept.textContent = "Apply move";
  accept.onclick = () => {
    const [a,b] = fields.map(f => f.valueAsNumber);
    if (Number.isInteger(a) && Number.isInteger(b) && a >= 0 && b <= horizon && a < b) {
      apply(a,b);
      pane.close();
    }
  };
  pane.append(accept);
  pane.onclose = () => { pane.remove(); restore(); };
  document.body.append(pane);
  pane.showModal();
}
