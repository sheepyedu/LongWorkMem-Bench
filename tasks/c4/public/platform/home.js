import {app,button,title} from './dom.js';
import {pairs,collapse,rankings} from '../games/cabinet.js';
import {mount} from '../games/tide.js';
export function home(){
  title('Harbour Arcade');
  button('Tideport',()=>mount(home));
  button('Signal pairs',()=>pairs(home));
  button('Buoy collapse',()=>collapse(home));
  button('Weekly board',()=>rankings(home));
  const link=document.createElement('a');link.href='./legacy/editor.html';link.textContent='Puzzle workshop';app.append(link);
  const studio=document.createElement('a');studio.href='./studio/index.html';studio.textContent='Sprite studio';app.append(studio);
}
home();
