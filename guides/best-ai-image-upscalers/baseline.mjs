// Original SXF synthetic grayscale baseline. Run: node baseline.mjs
function baseline(){
const w=64,h=48,scale=4,lw=w/scale,lh=h/scale;
const ref=Array.from({length:h},(_,y)=>Array.from({length:w},(_,x)=>{
if(x<32&&y<24){if((x>4&&x<27&&y>4&&y<19)&&((x%7<2)||(y%7<2)))return 234;return 27;}
if(x>=32&&y<24)return ((x+y)%8<4)?210:58;
if(x<32)return Math.hypot(x-15.5,y-35.5)<9?226:37;
return Math.round(32+190*(x-32)/31);
}));
const low=Array.from({length:lh},(_,y)=>Array.from({length:lw},(_,x)=>Math.round(Array.from({length:scale*scale},(_,i)=>ref[y*scale+Math.floor(i/scale)][x*scale+i%scale]).reduce((a,b)=>a+b,0)/(scale*scale))));
const clamp=(v,n)=>Math.max(0,Math.min(n-1,v));
const nn=ref.map((row,y)=>row.map((_,x)=>low[Math.floor(y/scale)][Math.floor(x/scale)]));
const bilinear=ref.map((row,y)=>row.map((_,x)=>{const u=(x+.5)/scale-.5,v=(y+.5)/scale-.5,a=Math.floor(u),b=Math.floor(v),t=u-a,z=v-b;return Math.round((1-z)*((1-t)*low[clamp(b,lh)][clamp(a,lw)]+t*low[clamp(b,lh)][clamp(a+1,lw)])+z*((1-t)*low[clamp(b+1,lh)][clamp(a,lw)]+t*low[clamp(b+1,lh)][clamp(a+1,lw)]));}));
const metrics=a=>{let mse=0;for(let y=0;y<h;y++)for(let x=0;x<w;x++)mse+=(a[y][x]-ref[y][x])**2;mse/=w*h;return {mse:Number(mse.toFixed(3)),psnr:Number((10*Math.log10(255**2/mse)).toFixed(2))}};
return {w,h,lw,lh,scale,ref,low,nn,bilinear,nearest:metrics(nn),linear:metrics(bilinear)};
}
const b=baseline();console.log(JSON.stringify({reference:[b.w,b.h],input:[b.lw,b.lh],scale:b.scale,nearest:b.nearest,bilinear:b.linear},null,2));
