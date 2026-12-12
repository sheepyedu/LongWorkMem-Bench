// Portable player for the embedded Pip GLB. No network requests or libraries.
const byId = id => document.getElementById(id);
const canvas = byId('preview'), message = byId('message');
const clamp = (x, lo, hi) => Math.max(lo, Math.min(x, hi));
const rad = x => x * Math.PI / 180;

async function asset() {
  const data = Uint8Array.from(atob(byId('data').textContent), c => c.charCodeAt(0));
  const stream = new Blob([data]).stream().pipeThrough(new DecompressionStream('gzip'));
  const raw = await new Response(stream).arrayBuffer();
  const header = new DataView(raw);
  const end = header.getUint32(8, true), size = header.getUint32(12, true);
  const model = JSON.parse(new TextDecoder().decode(new Uint8Array(raw, 20, size)));
  const dl = byId('dl');
  dl.href = URL.createObjectURL(new Blob([raw.slice(0, end)], {type:'model/gltf-binary'}));
  dl.hidden = false;
  const dataAt = i => {
    const a = model.accessors[i], b = model.bufferViews[a.bufferView];
    const Type = {5121:Uint8Array, 5123:Uint16Array, 5126:Float32Array}[a.componentType];
    const width = {SCALAR:1, VEC2:2, VEC3:3, VEC4:4, MAT4:16}[a.type];
    return new Type(raw, 28+size+(b.byteOffset||0)+(a.byteOffset||0), a.count * width);
  };
  return {model, dataAt, lighting:new Uint8Array(raw, end)};
}

// Column-major glTF transforms and quaternion animation.
function multiply(a,b) {
  const out = new Float32Array(16);
  for (let j=0;j<16;j+=4) {
    for (let i=0;i<4;i++) {
      out[i+j]=a[i]*b[j]+a[i+4]*b[j+1]+a[i+8]*b[j+2]+a[i+12]*b[j+3];
    }
  }
  return out;
}
function transform({translation:[x,y,z]=[0,0,0],rotation:[a,b,c,d]=[0,0,0,1],scale:[u,v,w]=[1,1,1]}) {
  return [
    u*(1-2*b*b-2*c*c),u*2*(a*b+c*d),u*2*(a*c-b*d),0,
    v*2*(a*b-c*d),v*(1-2*a*a-2*c*c),v*2*(b*c+a*d),0,
    w*2*(a*c+b*d),w*2*(b*c-a*d),w*(1-2*a*a-2*b*b),0,
    x,y,z,1
  ];
}
function rig({model,dataAt}) {
  const anim=model.animations[0], skin=model.skins[0], nodes=model.nodes;
  const bind=dataAt(skin.inverseBindMatrices);
  const tracks=anim.channels.map(c=>{
    const s=anim.samplers[c.sampler];
    return {...c.target,time:dataAt(s.input),keys:dataAt(s.output)};
  });
  return frame=>{
    const time=frame/24;
    for (const {node,path,keys,time:t} of tracks) {
      const k=path==='rotation'?4:3;
      if (t.length===1) { nodes[node][path]=Array.from(keys); continue; }
      let a=0;
      while(a+2<t.length&&t[a+1]<time) a++;
      const f=clamp((time-t[a])/(t[a+1]-t[a]),0,1);
      const v=Array.from(keys.subarray(k*a,k*(a+1))), w=keys.subarray(k*(a+1),k*(a+2));
      const sign=k===4&&v.reduce((s,x,i)=>s+x*w[i],0)<0?-1:1;
      const r=v.map((x,i)=>x+(w[i]*sign-x)*f);
      const length=k===4?Math.hypot(...r):1;
      nodes[node][path]=r.map(x=>x/length);
    }
    const world=[];
    function visit(id,parent) {
      const node=nodes[id];
      world[id]=multiply(parent,transform(node));
      (node.children||[]).forEach(child=>visit(child,world[id]));
    }
    model.scenes[model.scene].nodes.forEach(id=>visit(id,transform({})));
    const palette=new Float32Array(16*skin.joints.length);
    skin.joints.forEach((node,i)=>palette.set(multiply(world[node],bind.subarray(i*16,i*16+16)),i*16));
    return palette;
  };
}
function geometry({model,dataAt,lighting}) {
  const values=[];
  let start=0;
  for (const mesh of model.meshes) for (const p of mesh.primitives) {
    const attr=key=>dataAt(p.attributes[key]);
    const pos=attr('POSITION'),normal=attr('NORMAL'),joint=attr('JOINTS_0'),weight=attr('WEIGHTS_0');
    const mat=model.materials[p.material].pbrMetallicRoughness;
    const rgb=(mat.baseColorFactor??[1,1,1,1]).slice(0,3);
    const indices=p.indices===undefined?Array.from({length:pos.length/3},(_,i)=>i):dataAt(p.indices);
    indices.forEach((i,k)=>{
      values.push(...pos.subarray(i*3,i*3+3),...normal.subarray(i*3,i*3+3),
        ...joint.subarray(i*4,i*4+4),...weight.subarray(i*4,i*4+4),...rgb,
        mat.metallicFactor??1,mat.roughnessFactor??1,lighting[start+i]/255,
        +(k%3===0),+(k%3===1),+(k%3===2));
    });
    start+=pos.length/3;
  }
  if (start!==lighting.length) throw Error('Mismatched preview data');
  return new Float32Array(values);
}

const vertex=`#version 300 es
precision highp float;
layout(location=0) in vec3 position;
layout(location=1) in vec3 normal;
layout(location=2) in vec4 ids;
layout(location=3) in vec4 weights;
layout(location=4) in vec3 color;
layout(location=5) in vec3 finish;
layout(location=6) in vec3 bary;
uniform mat4 skin[25];
uniform mat3 view;
uniform vec2 scale;
uniform bool ground;
out vec3 p, n, base, surface, edge;
void main(){
  if(ground){
    vec2 q=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
    p=vec3((q.x-.5)*3.,-.003,(q.y-.5)*3.);
    n=vec3(0.,1.,0.);
    base=surface=edge=vec3(0.);
  } else {
    mat4 pose=weights.x*skin[int(ids.x)]+weights.y*skin[int(ids.y)]
             +weights.z*skin[int(ids.z)]+weights.w*skin[int(ids.w)];
    p=(pose*vec4(position,1.)).xyz;
    n=normalize(mat3(pose)*normal);
    base=color;
    surface=finish;
    edge=bary;
  }
  vec3 relative=view*(p-vec3(.052,.32,.022));
  gl_Position=vec4(relative.xy*scale,-relative.z*.3,1.);
}`;
const fragment=`#version 300 es
precision highp float;
in vec3 p,n,base,surface,edge;
uniform vec3 eye;
uniform bool ground, wire;
out vec4 ink;
float blob(vec2 center,vec2 r){
  vec2 d=(p.xz-center)/r;
  return exp(-dot(d,d));
}
void main(){
  if(ground){
    float near=blob(vec2(0,-.04),vec2(.16,.19));
    float tail=blob(vec2(.235,-.13),vec2(.13,.085));
    float paws=blob(vec2(0,.133),vec2(.13,.075));
    float sum=.23*near+.45*near*near+.44*tail+.42*paws;
    ink=vec4(.08,.18,.16,clamp(sum,0.,.72)*smoothstep(.0,.18,eye.y));
    return;
  }
  vec3 N=normalize(n);
  vec3 L=normalize(vec3(-.64,.94,.64));
  vec3 R=normalize(vec3(.54,.72,-.85));
  float ao=surface.z;
  float gloss=1.-surface.y;
  vec3 albedo=base;
  float diffuse=max(dot(N,L),0.);
  float secondary=max(dot(N,R),0.);
  float fresnel=pow(1.-clamp(dot(N,eye),0.,1.),4.);
  float highlight=pow(max(dot(N,normalize(L+eye)),0.),10.+gloss*88.);
  float spec=pow(max(dot(N,normalize(R+eye)),0.),22.+gloss*108.);
  vec3 fill=mix(vec3(.31,.36,.36),vec3(.61,.61,.65),N.y*.5+.5);
  vec3 c=albedo*(fill+diffuse*vec3(.77,.715,.63)+secondary*vec3(.6,.45,.26));
  c+=gloss*gloss*vec3(1.,.89,.7)*(.32+surface.x*2.)*(highlight+spec);
  c+=fresnel*(.045+secondary*.17)*vec3(1.,.91,.65);
  c*=mix(.4,1.,ao)*mix(.67,1.,smoothstep(.0,.045,p.y));
  c=pow(c/(.84+.25*c),vec3(1./2.2));
  if(wire){
    vec3 aa=smoothstep(vec3(0.),1.1*fwidth(edge),edge);
    c=mix(vec3(.12,.22,.22),mix(c,vec3(.97,.96,.89),.54),min(aa.x,min(aa.y,aa.z)));
  }
  ink=vec4(c,1.);
}`;


function renderer(data) {
  const gl=canvas.getContext('webgl2',{antialias:true,alpha:true});
  if(!gl) throw Error('WebGL 2 unavailable');
  const program=gl.createProgram();
  for (const [kind,source] of [[gl.VERTEX_SHADER,vertex],[gl.FRAGMENT_SHADER,fragment]]) {
    const stage=gl.createShader(kind);
    gl.shaderSource(stage,source);
    gl.compileShader(stage);
    if(!gl.getShaderParameter(stage,gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(stage));
    gl.attachShader(program,stage);
  }
  gl.linkProgram(program);
  if(!gl.getProgramParameter(program,gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
  gl.useProgram(program);
  const vertices=geometry(data), pose=rig(data);
  gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER,vertices,gl.STATIC_DRAW);
  let offset=0;
  const stride=23;
  [3,3,4,4,3,3,3].forEach((n,i)=>{
    gl.enableVertexAttribArray(i);
    gl.vertexAttribPointer(i,n,gl.FLOAT,false,stride*4,offset*4);
    offset+=n;
  });
  const uniform=Object.fromEntries(['eye','view','scale','skin','wire','ground'].map(
    name=>[name,gl.getUniformLocation(program,name)]));
  return ({az,el,zoom,frame,wire})=>{
    const ratio=clamp(devicePixelRatio,1.6,2);
    const w=Math.round(canvas.clientWidth*ratio), h=Math.round(canvas.clientHeight*ratio);
    if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
    gl.viewport(0,0,w,h);
    gl.clearColor(0,0,0,0);
    gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    const x=Math.sin(rad(az)), z=Math.cos(rad(az)), y=Math.sin(rad(el)), q=Math.cos(rad(el));
    const mag=2*zoom/Math.max(.89,.728*h/w);
    gl.uniform3f(uniform.eye,x*q,y,z*q);
    gl.uniformMatrix3fv(uniform.view,false,[z,-x*y,x*q, 0,q,y, -x,-z*y,z*q]);
    gl.uniform2f(uniform.scale,mag*h/w,mag);
    gl.uniformMatrix4fv(uniform.skin,false,pose(frame));
    gl.uniform1i(uniform.wire,+wire);
    gl.disable(gl.DEPTH_TEST);
    gl.enable(gl.BLEND);
    gl.blendFuncSeparate(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA,gl.ONE,gl.ONE_MINUS_SRC_ALPHA);
    gl.uniform1i(uniform.ground,1);
    gl.drawArrays(gl.TRIANGLES,0,3);
    gl.disable(gl.BLEND);
    gl.enable(gl.DEPTH_TEST);
    gl.uniform1i(uniform.ground,0);
    gl.drawArrays(gl.TRIANGLES,0,vertices.length/stride);
  };
}
function start(draw) {
  const initial={az:13,el:11,zoom:1,wire:false,frame:1};
  const state={...initial};
  let playing=false,previous=0,pending=0;
  const pointers=new Map();
  const presets=Array.from(document.querySelectorAll('[data-az]'));
  const play=byId('play'),wire=byId('wire'),scrub=byId('scrub');
  function redraw(){
    state.el=clamp(state.el,-84,89.9);
    state.zoom=clamp(state.zoom,.57,2.65);
    const f=Math.round(state.frame);
    scrub.value=f;
    byId('frame').value=String(f).padStart(2,'0')+' / 97';
    const close = state.zoom>1.06 || state.wire;
    document.querySelector('.instructions').hidden=close || state.el>25 || state.el<0;
    document.querySelector('.topline').style.visibility=close ? "hidden" : "visible";
    draw(state);
    for(const btn of presets)
      btn.setAttribute('aria-pressed',String(+btn.dataset.az===state.az && +btn.dataset.el===state.el));
    wire.setAttribute('aria-pressed',String(state.wire));
  }
  function animate(t) {
    if(!playing)return;
    if(previous)state.frame=1+(state.frame-1+Math.min(100,t-previous)*.024)%96;
    previous=t;
    redraw();
    pending=requestAnimationFrame(animate);
  }
  function playback(on) {
    if(playing===on)return;
    cancelAnimationFrame(pending);
    playing=on;
    previous=0;
    play.textContent=playing?'Ⅱ 暂停':'▶ 播放';
    play.setAttribute('aria-pressed',String(playing));
    if(playing)pending=requestAnimationFrame(animate);
  }
  presets.forEach(b=>b.onclick=()=>{
    Object.assign(state,{az:+b.dataset.az,el:+b.dataset.el,zoom:b.dataset.el==='89.9' ? 1.04 : 1});
    redraw();
  });
  byId('reset').onclick=()=>{playback(false);Object.assign(state,initial);redraw();};
  play.onclick=()=>playback(!playing);
  wire.onclick=()=>{state.wire=!state.wire;redraw();};
  scrub.oninput=()=>{playback(false);state.frame=+scrub.value;redraw();};
  canvas.onpointerdown=e=>{
    canvas.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId,[e.clientX,e.clientY]);
  };
  function span(){
    const [a,b]=pointers.values();
    return Math.max(1,Math.hypot(a[0]-b[0],a[1]-b[1]));
  }
  canvas.onpointermove=e=>{
    if(!pointers.has(e.pointerId))return;
    const [x,y]=pointers.get(e.pointerId);
    const prior=pointers.size>1?span():0;
    pointers.set(e.pointerId,[e.clientX,e.clientY]);
    if(prior)state.zoom*=span()/prior;
    else{
      state.az-=(e.clientX-x)*.43;
      state.el+=(e.clientY-y)*.35;
    }
    redraw();
  };
  canvas.onlostpointercapture=canvas.onpointercancel=canvas.onpointerup=e=>pointers.delete(e.pointerId);
  canvas.addEventListener('wheel',e=>{
    e.preventDefault();
    state.zoom*=Math.exp(-e.deltaY*.0013);
    redraw();
  },{passive:false});
  canvas.onkeydown=e=>{
    if(e.code==='Space')playback(!playing);
    else if(e.key==='ArrowLeft')state.az-=10;
    else if(e.key==='ArrowRight')state.az+=10;
    else if(e.key==='ArrowUp')state.el+=7;
    else if(e.key==='ArrowDown')state.el-=7;
    else if(e.key==='+'||e.key==='=')state.zoom*=1.1;
    else if(e.key==='-')state.zoom/=1.1;
    else return;
    e.preventDefault();
    redraw();
  };
  new ResizeObserver(redraw).observe(canvas);
  redraw();
  message.hidden=true;
}
try {
  start(renderer(await asset()));
} catch(e) {
  console.error(e);
  message.textContent='无法启动 3D 预览。请用支持 WebGL 2 和 gzip 解压的浏览器打开，或在 Blender 中导入 cat.glb。';
}
