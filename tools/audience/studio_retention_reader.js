const S=ms=>new Promise(r=>setTimeout(r,ms));
Object.defineProperty(document,'visibilityState',{get:()=>'visible',configurable:true});
Object.defineProperty(document,'hidden',{get:()=>false,configurable:true});
window.requestAnimationFrame=cb=>setTimeout(()=>cb(performance.now()),16);
document.dispatchEvent(new Event('visibilitychange'));
const ID=location.pathname.split('/')[2];
function ex(){
 const svg=[...document.querySelectorAll('svg')].find(s=>s.querySelector('path.line-series') && [...s.querySelectorAll('text')].some(t=>/^\d+%$/.test(t.textContent)));
 if(!svg) return {err:'no chart'};
 const p=svg.querySelector('path.line-series'); const pm=p.getCTM();
 const tk=[...svg.querySelectorAll('text')].filter(t=>t.textContent).map(t=>{const m=t.getCTM();return {t:t.textContent,x:m.e-pm.e,y:m.f-pm.f}});
 const ys=tk.filter(t=>/%$/.test(t.t)).map(t=>({v:parseFloat(t.t),y:t.y})); const xs=tk.filter(t=>/^\d+:\d\d(:\d\d)?$/.test(t.t)).map(t=>({v:t.t.split(':').reduce((a,b)=>a*60+ +b,0),x:t.x}));
 if(xs.length<2||ys.length<2) return {err:'axes'};
 const yA=ys[0],yB=ys[ys.length-1],xA=xs[0],xB=xs[xs.length-1];
 const pts=[...p.getAttribute('d').matchAll(/[ML]([\d.]+),([\d.]+)/g)].map(m=>[+(xA.v+(+m[1]-xA.x)*(xB.v-xA.v)/(xB.x-xA.x)).toFixed(1),+(yA.v+(+m[2]-yA.y)*(yB.v-yA.v)/(yB.y-yA.y)).toFixed(1)]);
 const main=[...document.querySelectorAll('main')].map(m=>m.innerText).find(t=>t.includes('Audience retention'))||''; const ar=main.split('Audience retention')[1]||'';
 const g=(s,re)=>s.match(re)?.[1];
 const side=document.body.innerText.match(/Your video\n([^\n]+)/)?.[1];
 return {id:ID,side_title:side,stayed:g(ar,/Stayed to watch\n([\d.]+)%/),avd:g(ar,/Average view duration\n([\d:]+)/),dur:xB.v,
  km:(ar.split('Key moments for audience retention')[1]||'').split('0:00 / 0:00')[0].trim().slice(0,300),notes:(ar.match(/\d+% of viewers[^\n]*/g)||[]).join(' | '),
  views:g(main,/\nViews\n([\d.,KM]+)\n/), engaged:g(main,/Engaged views\n([\d.,KM]+)/), pts};
}
await S(1500);
[...document.querySelectorAll('tp-yt-paper-icon-item, a')].find(e=>e.innerText?.trim()==='Details')?.click(); await S(3500);
[...document.querySelectorAll('tp-yt-paper-icon-item, a')].find(e=>e.innerText?.trim()==='Analytics')?.click(); await S(6000);
[...document.querySelectorAll('tp-yt-paper-tab, [role=tab]')].find(e=>e.innerText?.trim()==='Engagement')?.click(); await S(7000);
let r=ex(); if(r.err||!(r.pts?.length>5)){await S(6000); r=ex();}
r.captured_at=new Date().toISOString(); try{localStorage.setItem("boyd_ret_"+ID,JSON.stringify(r))}catch(e){}
ID+" "+(r.side_title||"").slice(0,30)+" stayed="+r.stayed+" avd="+r.avd+" dur="+r.dur+" n="+(r.pts||[]).length+" "+(r.err||"")
