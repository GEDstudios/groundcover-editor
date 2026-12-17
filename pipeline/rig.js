// =====================================================================
// CursorRig: a deterministic, physics-flavoured animated cursor.
// Pose is a pure function of time t (seconds), from a compiled script.
//   const rig = CursorRig.create(steps, params, resolveTarget?)
//   rig.total               duration in seconds
//   rig.state(t)            {x, y, rot, press, tipX, tipY, down}
//   rig.transform(t, k=1)   CSS transform for an element at the stage origin (k = stage scale)
//   rig.draw(ctx, t, ox=0, oy=0, k=1)   draw on a canvas (3D press projected), for video export
//   CursorRig.mount(el)     put the cursor SVG into an element (origin = hotspot)
// =====================================================================
const CursorRig=(()=>{
  const PATH1='M13.815 21.6622C12.0603 16.2417 17.2392 11.0491 22.7126 12.8903L53.6268 23.2904C60.5686 25.6259 59.7153 35.7058 52.4796 36.8408L42.2643 38.4436C41.4093 38.5778 40.7375 39.2467 40.5998 40.1012L38.7232 51.7434C37.574 58.8659 27.7051 59.8031 25.2354 53.0242L13.9038 21.9208L13.815 21.6622Z';
  const PATH2='M18.6019 20.2096C18.0281 18.6346 19.53 17.0949 21.1188 17.6294L52.0327 28.0301C54.0161 28.6974 53.7723 31.5772 51.705 31.9015L37.9069 34.0661C37.0519 34.2002 36.3802 34.869 36.2424 35.7235L33.7871 50.947C33.4589 52.9821 30.6391 53.25 29.9335 51.3131L18.6019 20.2096Z';
  const HX=14, HY=20;                                   // hotspot (tip) inside the 62×61 SVG
  const PHI0=Math.atan2(52-21.7,40-13.8), TIP=PHI0+Math.PI;   // tip→tail axis; the way it points
  const DEFAULTS={moveSpeed:0.56,arc:0,moveEase:'0.7, 0, 0.3, 1',
    rotMax:31,rotFollow:0.03,rotReturn:0.2,vLow:360,vHigh:1500,vSmooth:0.06,
    clickHold:0.1,pressTilt:27,tiltAxis:47,depth:700,pressShrink:0,push:4,pressIn:0.08,release:0.33,
    pressEase:'0.001, 0, 0, 1',releaseEase:'0.7, 0, 0.15, 1',size:1,fill:'#EAB20B',stroke:'#FDF4D8'};
  const bz=(x1,y1,x2,y2)=>x=>{ if(x<=0) return 0; if(x>=1) return 1; let lo=0,hi=1;
    for(let i=0;i<32;i++){ const m=(lo+hi)/2, b=3*(1-m)*(1-m)*m*x1+3*(1-m)*m*m*x2+m*m*m; if(b<x) lo=m; else hi=m; }
    const t=(lo+hi)/2; return 3*(1-t)*(1-t)*t*y1+3*(1-t)*t*t*y2+t*t*t; };
  const curve=(s,d)=>{ const a=(Array.isArray(s)?s:String(s).split(/[ ,]+/)).map(Number).filter(n=>!isNaN(n)); return a.length===4?bz(...a):bz(...d); };
  const sstep=(a,b,x)=>{ if(b<=a) return x>=a?1:0; const k=Math.min(1,Math.max(0,(x-a)/(b-a))); return k*k*(3-2*k); };
  const RHZ=240;
  function create(steps,params={},resolve=null){
    const P={...DEFAULTS,...params};
    const E_MOVE=curve(P.moveEase,[0.7,0,0.3,1]), E_IN=curve(P.pressEase,[0.001,0,0,1]), E_OUT=curve(P.releaseEase,[0.7,0,0.15,1]);
    // ---- compile the script into moves and press windows ----
    let t=0, x=640, y=360, down=null; const MV=[], PR=[];
    const pt=v=>Array.isArray(v)?v:(resolve?resolve(v):[x,y]);
    for(const s of steps){
      if(s.start){ [x,y]=pt(s.start); continue; }
      if(s.wait){ t+=+s.wait; continue; }
      if(s.to!==undefined){ const [nx,ny]=pt(s.to), L=Math.hypot(nx-x,ny-y);
        if(L<0.5) continue;
        const dur=s.dur?+s.dur:Math.min(0.72,Math.max(0.3,0.27+L/1900))/Math.max(0.05,P.moveSpeed);
        const ux=(nx-x)/L, uy=(ny-y)/L; let px=-uy, py=ux; if(py>0){px=-px;py=-py;}
        MV.push({t0:t,t1:t+dur,x0:x,y0:y,x1:nx,y1:ny,L,px,py,drag:down!==null}); t+=dur; x=nx; y=ny; continue; }
      if(s.click){ PR.push([t,t+P.clickHold]); t+=P.clickHold; continue; }
      if(s.down){ down=t; continue; }
      if(s.up&&down!==null){ PR.push([down,t]); down=null; continue; }
    }
    if(down!==null) PR.push([down,t]);
    const total=t+Math.max(P.release,P.rotReturn*3);
    const startX=MV.length?MV[0].x0:x, startY=MV.length?MV[0].y0:y;
    const pos=t=>{ let lo=0,hi=MV.length-1,r=-1; while(lo<=hi){ const m=(lo+hi)>>1; if(MV[m].t0<=t){ r=m; lo=m+1; } else hi=m-1; }
      if(r<0) return [startX,startY]; const m=MV[r]; if(t>=m.t1) return [m.x1,m.y1];
      const e=E_MOVE((t-m.t0)/(m.t1-m.t0)), bx=m.x0+(m.x1-m.x0)*e, by=m.y0+(m.y1-m.y0)*e;
      if(m.drag||P.arc<=0) return [bx,by]; const o=P.arc*m.L*4*e*(1-e); return [bx+m.px*o,by+m.py*o]; };
    // ---- rotation: turn toward the heading on fast moves, settle back; filtered, never overshoots ----
    const N=Math.ceil(total*RHZ)+2, dt=1/RHZ, ROT=new Float32Array(N);
    { const av=1-Math.exp(-dt/Math.max(0.005,P.vSmooth)), af=1-Math.exp(-dt/Math.max(0.005,P.rotFollow)), ar=1-Math.exp(-dt/Math.max(0.02,P.rotReturn)), MAX=P.rotMax*Math.PI/180;
      let [qx,qy]=pos(0), vx=0, vy=0, th1=0, th=0, dec=0;
      for(let i=0;i<N;i++){ const [x,y]=pos(i*dt); vx+=((x-qx)/dt-vx)*av; vy+=((y-qy)/dt-vy)*av; qx=x; qy=y;
        const w=sstep(P.vLow,P.vHigh,Math.hypot(vx,vy));
        if(w>0.5) dec=th; else dec+=(0-dec)*ar;
        const tgt=w*MAX*Math.sin(Math.atan2(vy,vx)-TIP)+(1-w)*dec;
        th1+=(tgt-th1)*af; th+=(th1-th)*af; ROT[i]=th; } }
    const rotAt=t=>ROT[Math.max(0,Math.min(N-1,Math.round(t*RHZ)))];
    // ---- press: quick 3D press into the screen, slow smooth release ----
    const pressAt=t=>{ let p=0; for(const [a,b] of PR){ if(t<a) break; const peak=E_IN(Math.min(1,(b-a)/P.pressIn));
      if(t<b) p=Math.max(p,E_IN(Math.min(1,(t-a)/P.pressIn))); else if(t<b+P.release) p=Math.max(p,peak*(1-E_OUT((t-b)/P.release))); } return p; };
    const isDown=t=>PR.some(([a,b])=>t>=a&&t<b);
    function state(t){ const [x,y]=pos(t), rot=rotAt(t), press=pressAt(t), fa=PHI0+rot, fw=P.push*press;
      return {x,y,rot,press,down:isDown(t),tipX:x-Math.cos(fa)*fw,tipY:y-Math.sin(fa)*fw}; }
    function transform(t,k=1){ const s=state(t), sc=k*P.size*(1-P.pressShrink*s.press);
      return `translate(${(s.tipX*k).toFixed(2)}px,${(s.tipY*k).toFixed(2)}px) scale(${sc.toFixed(4)}) rotate(${(s.rot*180/Math.PI).toFixed(2)}deg) perspective(${P.depth}px) rotate(${P.tiltAxis}deg) rotateY(${(P.pressTilt*s.press).toFixed(2)}deg) rotate(${-P.tiltAxis}deg)`; }
    let POLY=null;
    function poly(){ if(POLY) return POLY; const ns='http://www.w3.org/2000/svg', svg=document.createElementNS(ns,'svg');
      svg.setAttribute('style','position:fixed;left:-9999px;top:0;width:62px;height:61px'); document.body.appendChild(svg);
      POLY=[PATH1,PATH2].map(d=>{ const p=document.createElementNS(ns,'path'); p.setAttribute('d',d); svg.appendChild(p);
        const L=p.getTotalLength(), out=[]; for(let i=0;i<=260;i++){ const q=p.getPointAtLength(L*i/260); out.push([q.x-HX,q.y-HY]); } return out; });
      svg.remove(); return POLY; }
    function draw(ctx,t,ox=0,oy=0,k=1){ const s=state(t), sc=k*P.size*(1-P.pressShrink*s.press), pm=new DOMMatrix(); pm.m34=-1/P.depth;
      const m=new DOMMatrix().translate(ox+s.tipX*k,oy+s.tipY*k).scale(sc).rotate(s.rot*180/Math.PI).multiply(pm).rotate(P.tiltAxis).rotateAxisAngle(0,1,0,P.pressTilt*s.press).rotate(-P.tiltAxis);
      const path=pts=>{ ctx.beginPath(); pts.forEach(([u,v],i)=>{ const q=m.transformPoint(new DOMPoint(u,v,0,1)); i?ctx.lineTo(q.x/q.w,q.y/q.w):ctx.moveTo(q.x/q.w,q.y/q.w); }); ctx.closePath(); };
      const [a,b]=poly(); ctx.save(); path(a); ctx.fillStyle=P.fill; ctx.fill(); path(b); ctx.fill(); ctx.strokeStyle=P.stroke; ctx.lineWidth=3*sc; ctx.lineJoin='round'; ctx.stroke(); ctx.restore(); }
    return {total,params:P,moves:MV,presses:PR,state,transform,draw};
  }
  function mount(el,params={}){ const P={...DEFAULTS,...params};
    el.innerHTML=`<svg width="62" height="61" viewBox="0 0 62 61" style="position:absolute;left:${-HX}px;top:${-HY}px;overflow:visible"><path d="${PATH1}" fill="${P.fill}"/><path d="${PATH2}" fill="${P.fill}" stroke="${P.stroke}" stroke-width="3"/></svg>`; }
  return {create,mount,DEFAULTS};
})();
const CURSOR_BASE={moveSpeed:0.56,arc:0,moveEase:'0.7, 0, 0.3, 1',
  rotMax:15,rotFollow:0.03,rotReturn:0.2,vLow:360,vHigh:1500,vSmooth:0.06,
  clickHold:0.06,pressTilt:20,tiltAxis:47,depth:700,pressShrink:0,push:2,pressIn:0.08,release:0.33,
  pressEase:'0.001, 0, 0, 1',releaseEase:'0.7, 0, 0.15, 1',size:0.6,fill:'#EAB20B',stroke:'#FDF4D8'};
const CURSOR_PRESETS={
  balanced:{...CURSOR_BASE},                                           // "50% Balanced"
  fun:{...CURSOR_BASE,rotMax:31,vHigh:1000,clickHold:0.1,pressTilt:27,push:4},    // "100% Fun". Full lean at 1000, so short hops lean too
  serious:{...CURSOR_BASE,rotMax:0,rotFollow:0.01,rotReturn:0.05,vLow:0,vHigh:200,vSmooth:0.01,   // "0% Serious"
    clickHold:0.1,pressTilt:5,tiltAxis:50,depth:1210,pressShrink:0.055,push:1,release:0.16,
    size:0.5}
};
// The cursor is yellow, or black when asked for. It no longer follows the intro's colour.
const CURSOR_COLOURS={yellow:{fill:'#EAB20B',stroke:'#FDF4D8'},black:{fill:'#000000',stroke:'#FFFFFF'}};
// project.json "cursor": {"colour": "yellow" | "black"}, yellow by default. Older projects with fill/stroke keep black
// if they had it; any other fill is drawn yellow.
function cursorColour(c={}){
  let name=c.colour;
  if(name===undefined){ const f=String(c.fill||'').toUpperCase(); name=f==='#000000'?'black':'yellow';
    if(f&&f!=='#EAB20B'&&f!=='#000000') console.error(`note: cursor fill ${f} is no longer used; drawing the yellow cursor`); }
  if(!CURSOR_COLOURS[name]) throw new Error(`cursor colour must be 'yellow' or 'black', not ${JSON.stringify(name)}`);
  return CURSOR_COLOURS[name];
}
if (typeof module !== 'undefined') module.exports = { CursorRig, CURSOR_PRESETS, CURSOR_COLOURS, cursorColour };
