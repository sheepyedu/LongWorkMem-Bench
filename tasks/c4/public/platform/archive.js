// Deployed v1 reader used by the old cabinets. Preserve opaque fields across reads.
export function readSlot(raw, defaults){
  const value=JSON.parse(raw);
  return {...defaults,...value,phase:value.phase || defaults.phase};
}
const recentCharts=new Map();
export function recentChart(id,revision,fetchRevision){
  if(!recentCharts.has(id))recentCharts.set(id,fetchRevision(id,revision));
  return recentCharts.get(id);
}
