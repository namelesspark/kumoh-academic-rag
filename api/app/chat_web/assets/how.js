(function(){
'use strict';
const $=id=>document.getElementById(id);
const stage=$('stage'),canvas=$('gl'),layer=$('labels'),head=$('head'),hbox=$('hbox'),tryEl=$('try'),card=$('card'),cardIn=$('cardIn'),bar=$('bar'),dock=$('dock');
const cNum=$('cNum'),cName=$('cName'),cBody=$('cBody'),cTag=$('cTag');
const bPrev=$('bPrev'),bNext=$('bNext'),bAuto=$('bAuto'),bHome=$('bHome');
const cells=[].slice.call(document.querySelectorAll('.cell'));
const NAMES=['질문','갈래 나누기','낱말로 나누기','조문 찾기','다섯 조각 고르기','AI가 답 쓰기','다듬어 보여 주기'];
const BODY=[
 '학생이 평소 말로 묻습니다. 웹 화면이나 앱이 질문을 서버로 보냅니다.',
 '서버가 무엇을 물었는지 먼저 가릅니다. 내 기록이나 식단은 AI에게 답을 맡기지 않고 서버가 바로 답하고, 학교 규정은 조문을 찾으러 갑니다.',
 '질문을 낱말과 두 글자 조각으로 나눕니다. 「군대」\u2060는 「군입대\u2060·\u2060병역\u2060·\u2060군복무」\u2060로도 찾도록 비슷한말을 더합니다.',
 '세 규정의 조문마다 점수를 매깁니다. 질문과 같은 낱말이 많을수록, 그\u00A0낱말이 드물수록 점수가 높습니다. 이 방식의 이름이 BM25입니다.',
 '점수가 높은 조문을 최대 다섯 조각, 모두 합쳐 3,000자까지만 고릅니다.',
 '답하는 규칙, 고른 조문, 질문을 AI에게 함께 보냅니다. AI는 조문에 적힌 내용으로만 답하고, 근거가 된 조 번호를 밝힙니다.',
 '서버가 답을 짧게 다듬어 답, 근거 조문, 공식 원문 링크를 함께 보여 줍니다. 근거 조문은 AI가 쓴 글이 아니라 찾은 조문 그대로입니다.'];
const TAG=['','','찾기','찾기','찾기','붙이기 → 쓰기',''];
const STEP_MS=[0,2600,4600,4800,4800,5800,8200,6600];

// ---------------------------------------------------------------- 셈 도구
const clamp=(v,a,b)=>v<a?a:v>b?b:v,c01=v=>v<0?0:v>1?1:v,lerp=(a,b,t)=>a+(b-a)*t,rad=d=>d*Math.PI/180;
const ease=t=>{t=c01(t);return t<.5?4*t*t*t:1-Math.pow(-2*t+2,3)/2;};
const smooth=t=>{t=c01(t);return t*t*t*(t*(t*6-15)+10);};
const seg=(p,a,b)=>c01((p-a)/(b-a));
const bump=(p,a,b)=>Math.sin(seg(p,a,b)*Math.PI);
const mix3=(a,b,t)=>[lerp(a[0],b[0],t),lerp(a[1],b[1],t),lerp(a[2],b[2],t)];
function mul(a,b){const o=new Array(16);for(let c=0;c<4;c++)for(let r=0;r<4;r++)o[c*4+r]=a[r]*b[c*4]+a[4+r]*b[c*4+1]+a[8+r]*b[c*4+2]+a[12+r]*b[c*4+3];return o;}
function T(){let m=arguments[0];for(let i=1;i<arguments.length;i++)m=mul(m,arguments[i]);return m;}
const tr=(x,y,z)=>[1,0,0,0,0,1,0,0,0,0,1,0,x,y,z,1];
const sc=(x,y,z)=>[x,0,0,0,0,y,0,0,0,0,z,0,0,0,0,1];
const rx=a=>{const c=Math.cos(a),s=Math.sin(a);return[1,0,0,0,0,c,s,0,0,-s,c,0,0,0,0,1];};
const ry=a=>{const c=Math.cos(a),s=Math.sin(a);return[c,0,-s,0,0,1,0,0,s,0,c,0,0,0,0,1];};
const rz=a=>{const c=Math.cos(a),s=Math.sin(a);return[c,s,0,0,-s,c,0,0,0,0,1,0,0,0,0,1];};
const shxy=k=>[1,0,0,0,k,1,0,0,0,0,1,0,0,0,0,1];
function P3(M,x,y,z){return M?[M[0]*x+M[4]*y+M[8]*z+M[12],M[1]*x+M[5]*y+M[9]*z+M[13],M[2]*x+M[6]*y+M[10]*z+M[14]]:[x,y,z];}
function persp(fy,asp,n,f){const t=1/Math.tan(fy/2);return[t/asp,0,0,0,0,t,0,0,0,0,(f+n)/(n-f),-1,0,0,2*f*n/(n-f),0];}
function look(e,t){let zx=e[0]-t[0],zy=e[1]-t[1],zz=e[2]-t[2];let l=Math.hypot(zx,zy,zz);zx/=l;zy/=l;zz/=l;let xx=zz,xy=0,xz=-zx;l=Math.hypot(xx,xz)||1;xx/=l;xz/=l;const yx=zy*xz-zz*xy,yy=zz*xx-zx*xz,yz=zx*xy-zy*xx;
  return[xx,yx,zx,0,xy,yy,zy,0,xz,yz,zz,0,-(xx*e[0]+xy*e[1]+xz*e[2]),-(yx*e[0]+yy*e[1]+yz*e[2]),-(zx*e[0]+zy*e[1]+zz*e[2]),1];}

// ---------------------------------------------------------------- WebGL
let gl=null;
try{const o={antialias:true,alpha:false,depth:true,stencil:false,powerPreference:'high-performance'};gl=canvas.getContext('webgl',o)||canvas.getContext('experimental-webgl',o);}catch(e){gl=null;}
function noGL(){stage.classList.add('nogl');window.__rag={go:function(n){return Promise.resolve(n);},step:1,ready:true,webgl:false};}
if(!gl){noGL();return;}
const VS='attribute vec3 aPos;attribute vec3 aNor;attribute vec4 aCol;attribute vec2 aMat;uniform mat4 uVP;varying vec3 vPos;varying vec3 vNor;varying vec4 vCol;varying vec2 vMat;void main(){vPos=aPos;vNor=aNor;vCol=aCol;vMat=aMat;gl_Position=uVP*vec4(aPos,1.0);}';
const FS='#ifdef GL_FRAGMENT_PRECISION_HIGH\nprecision highp float;\n#else\nprecision mediump float;\n#endif\n'+
'uniform vec3 uEye;uniform vec3 uL;uniform vec3 uBg;uniform vec4 uFoc;uniform vec3 uFog;uniform float uMode;varying vec3 vPos;varying vec3 vNor;varying vec4 vCol;varying vec2 vMat;'+
'void main(){vec3 v=normalize(uEye-vPos);vec3 n=normalize(vNor);if(dot(n,v)<0.0)n=-n;'+
'float ndl=max(dot(n,uL),0.0);float hemi=0.5+0.5*n.y;'+
'vec3 amb=mix(vec3(0.20,0.27,0.40),vec3(0.52,0.63,0.78),hemi);'+
'float nd2=max(dot(n,normalize(vec3(0.72,0.28,-0.63))),0.0);'+
'vec3 lit=vCol.rgb*(amb+vec3(1.0,0.97,0.92)*ndl*0.78+vec3(0.35,0.62,1.0)*nd2*0.20);'+
'vec3 h=normalize(uL+v);float sp=pow(max(dot(n,h),0.0),28.0)*vMat.y*0.55;float fr=pow(1.0-max(dot(n,v),0.0),3.0)*vMat.y*0.22;'+
'vec3 c=mix(lit,vCol.rgb,vMat.x)+(sp+fr)*vec3(0.62,0.84,1.0);'+
'float d=distance(uEye,vPos);float f=clamp((d-uFog.x)/(uFog.y-uFog.x),0.0,1.0)*0.92;'+
'float fd=smoothstep(uFoc.w,uFoc.w*2.0,distance(vPos,uFoc.xyz))*uFog.z;'+
'float k=1.0-(1.0-f)*(1.0-fd);'+
'if(uMode>1.5){gl_FragColor=vec4(c*vCol.a*(1.0-k),1.0);}else{gl_FragColor=vec4(mix(c,uBg,k),vCol.a);}}';
function shader(type,src){const s=gl.createShader(type);gl.shaderSource(s,src);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS)){console.error(gl.getShaderInfoLog(s));return null;}return s;}
const vs=shader(gl.VERTEX_SHADER,VS),fs=shader(gl.FRAGMENT_SHADER,FS);
if(!vs||!fs){noGL();return;}
const prog=gl.createProgram();gl.attachShader(prog,vs);gl.attachShader(prog,fs);
gl.bindAttribLocation(prog,0,'aPos');gl.bindAttribLocation(prog,1,'aNor');gl.bindAttribLocation(prog,2,'aCol');gl.bindAttribLocation(prog,3,'aMat');
gl.linkProgram(prog);
if(!gl.getProgramParameter(prog,gl.LINK_STATUS)){console.error(gl.getProgramInfoLog(prog));noGL();return;}
gl.useProgram(prog);
const U={};['uVP','uEye','uL','uBg','uFoc','uFog','uMode'].forEach(n=>U[n]=gl.getUniformLocation(prog,n));
for(let i=0;i<4;i++)gl.enableVertexAttribArray(i);

class Mesh{
  constructor(cap){this.d=new Float32Array(cap*12);this.n=0;this.b=gl.createBuffer();}
  reset(){this.n=0;}
  need(k){if((this.n+k)*12>this.d.length){const nd=new Float32Array(Math.max(this.d.length*2,(this.n+k)*12));nd.set(this.d);this.d=nd;}}
  v(p,nx,ny,nz,c,e,g){const d=this.d,o=this.n*12;d[o]=p[0];d[o+1]=p[1];d[o+2]=p[2];d[o+3]=nx;d[o+4]=ny;d[o+5]=nz;d[o+6]=c[0];d[o+7]=c[1];d[o+8]=c[2];d[o+9]=c.length>3?c[3]:1;d[o+10]=e;d[o+11]=g;this.n++;}
  tri(a,b,c,col,e,g){this.need(3);e=e||0;g=g||0;const ux=b[0]-a[0],uy=b[1]-a[1],uz=b[2]-a[2],vx=c[0]-a[0],vy=c[1]-a[1],vz=c[2]-a[2];let nx=uy*vz-uz*vy,ny=uz*vx-ux*vz,nz=ux*vy-uy*vx;const l=Math.hypot(nx,ny,nz)||1;nx/=l;ny/=l;nz/=l;this.v(a,nx,ny,nz,col,e,g);this.v(b,nx,ny,nz,col,e,g);this.v(c,nx,ny,nz,col,e,g);}
  quad(a,b,c,d,col,e,g){this.tri(a,b,c,col,e,g);this.tri(a,c,d,col,e,g);}
  quadC(a,b,c,d,ca,cb,cc,cd){this.need(6);this.v(a,0,1,0,ca,1,0);this.v(b,0,1,0,cb,1,0);this.v(c,0,1,0,cc,1,0);this.v(a,0,1,0,ca,1,0);this.v(c,0,1,0,cc,1,0);this.v(d,0,1,0,cd,1,0);}
  up(usage){gl.bindBuffer(gl.ARRAY_BUFFER,this.b);gl.bufferData(gl.ARRAY_BUFFER,this.d.subarray(0,this.n*12),usage);}
  draw(){if(!this.n)return;gl.bindBuffer(gl.ARRAY_BUFFER,this.b);gl.vertexAttribPointer(0,3,gl.FLOAT,false,48,0);gl.vertexAttribPointer(1,3,gl.FLOAT,false,48,12);gl.vertexAttribPointer(2,4,gl.FLOAT,false,48,24);gl.vertexAttribPointer(3,2,gl.FLOAT,false,48,40);gl.drawArrays(gl.TRIANGLES,0,this.n);}
}
const GS={},GD={};
['O','D','S','T','A'].forEach(k=>{GS[k]=new Mesh(k==='O'?22000:3000);GD[k]=new Mesh(k==='O'?9000:3000);});

// ---------------------------------------------------------------- 도형 만들기
function clipPoly(poly,CL){const out=[],n=poly.length,ax=CL.ax,lim=CL.lim;for(let i=0;i<n;i++){const a=poly[i],b=poly[(i+1)%n];const ia=CL.less?a[ax]<=lim:a[ax]>=lim,ib=CL.less?b[ax]<=lim:b[ax]>=lim;if(ia)out.push(a);if(ia!==ib){const t=(lim-a[ax])/(b[ax]-a[ax]);out.push([a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t]);}}return out;}
function prism(ms,M,poly,z0,z1,cf,cs,e,g){const n=poly.length;if(n<3)return;const f=[],b=[];for(let i=0;i<n;i++){f.push(P3(M,poly[i][0],poly[i][1],z1));b.push(P3(M,poly[i][0],poly[i][1],z0));}
  for(let i=1;i<n-1;i++){ms.tri(f[0],f[i],f[i+1],cf,e,g);ms.tri(b[0],b[i+1],b[i],cs,e,g);}
  for(let i=0;i<n;i++){const j=(i+1)%n;ms.quad(f[i],b[i],b[j],f[j],cs,e,g);}}
function box(ms,M,x0,y0,z0,x1,y1,z1,c,e,g,cf){prism(ms,M,[[x0,y0],[x1,y0],[x1,y1],[x0,y1]],z0,z1,cf||c,c,e||0,g||0);}
function rect(ms,M,x0,y0,x1,y1,z,c,e,g){ms.quad(P3(M,x0,y0,z),P3(M,x1,y0,z),P3(M,x1,y1,z),P3(M,x0,y1,z),c,e==null?1:e,g||0);}
function crect(ms,M,x0,y0,x1,y1,z,c,e,CL){if(CL){if(CL.ax===0){if(CL.less)x1=Math.min(x1,CL.lim);else x0=Math.max(x0,CL.lim);if(x1-x0<.004)return;}else{if(CL.less)y1=Math.min(y1,CL.lim);else y0=Math.max(y0,CL.lim);if(y1-y0<.004)return;}}rect(ms,M,x0,y0,x1,y1,z,c,e,0);}
function polyXY(ms,M,poly,z,c,e){const p=poly.map(q=>P3(M,q[0],q[1],z));for(let i=1;i<p.length-1;i++)ms.tri(p[0],p[i],p[i+1],c,e,0);}
function frect(ms,x0,z0,x1,z1,y,c,e){ms.quad([x0,y,z1],[x1,y,z1],[x1,y,z0],[x0,y,z0],c,e==null?1:e,0);}
function fpoly(ms,poly,y,c,e,g){for(let i=1;i<poly.length-1;i++)ms.tri([poly[0][0],y,poly[0][1]],[poly[i][0],y,poly[i][1]],[poly[i+1][0],y,poly[i+1][1]],c,e==null?1:e,g||0);}
function slab(ms,poly,y0,y1,cs,ct,e,g){fpoly(ms,poly,y1,ct,e||0,g||0);const n=poly.length;for(let i=0;i<n;i++){const a=poly[i],b=poly[(i+1)%n];ms.quad([a[0],y0,a[1]],[b[0],y0,b[1]],[b[0],y1,b[1]],[a[0],y1,a[1]],cs,e||0,g||0);}}
function offsetPoly(p,d){const n=p.length;let A=0;for(let i=0;i<n;i++){const a=p[i],b=p[(i+1)%n];A+=a[0]*b[1]-b[0]*a[1];}const s=A>0?1:-1,out=[];
  for(let i=0;i<n;i++){const a=p[(i+n-1)%n],b=p[i],c=p[(i+1)%n];let e1x=b[0]-a[0],e1y=b[1]-a[1],e2x=c[0]-b[0],e2y=c[1]-b[1];let l=Math.hypot(e1x,e1y)||1;e1x/=l;e1y/=l;l=Math.hypot(e2x,e2y)||1;e2x/=l;e2y/=l;
    const n1x=-e1y*s,n1y=e1x*s,n2x=-e2y*s,n2y=e2x*s,k=d/(1+n1x*n2x+n1y*n2y);out.push([b[0]+(n1x+n2x)*k,b[1]+(n1y+n2y)*k]);}return out;}
function outline(ms,poly,y,inset,wd,c,e){const a=offsetPoly(poly,inset),b=offsetPoly(poly,inset+wd),n=poly.length;for(let i=0;i<n;i++){const j=(i+1)%n;ms.quad([a[i][0],y,a[i][1]],[a[j][0],y,a[j][1]],[b[j][0],y,b[j][1]],[b[i][0],y,b[i][1]],c,e,0);}}
const SHC=[.008,.03,.07];
function shadow(ms,poly,y,al,spread){const o=offsetPoly(poly,-spread),n=poly.length,ci=[SHC[0],SHC[1],SHC[2],al],co=[SHC[0],SHC[1],SHC[2],0];
  fpoly(ms,poly,y,ci,1);for(let i=0;i<n;i++){const j=(i+1)%n;ms.quadC([poly[i][0],y,poly[i][1]],[poly[j][0],y,poly[j][1]],[o[j][0],y,o[j][1]],[o[i][0],y,o[i][1]],ci,ci,co,co);}}
const shRect=(ms,x0,z0,x1,z1,y,al,sp)=>shadow(ms,[[x0,z1],[x1,z1],[x1,z0],[x0,z0]],y,al,sp);
const chamAt=(cx,cy,w,h,c)=>[[cx-w/2,cy-h/2],[cx+w/2,cy-h/2],[cx+w/2,cy+h/2-c],[cx+w/2-c,cy+h/2],[cx-w/2,cy+h/2]];
const SEGS={0:'abcdef',1:'bc',2:'abged',3:'abgcd',4:'fgbc',5:'afgcd',6:'afgedc',7:'abc',8:'abcdefg',9:'abcdfg'};
function digit(ms,M,n,x,y,w,h,t,c,e,z,CL){const hh=h/2,g=t*.16,r={a:[x+t+g,y+h-t,x+w-t-g,y+h],d:[x+t+g,y,x+w-t-g,y+t],g:[x+t+g,y+hh-t/2,x+w-t-g,y+hh+t/2],f:[x,y+hh+g/2,x+t,y+h],b:[x+w-t,y+hh+g/2,x+w,y+h],e:[x,y,x+t,y+hh-g/2],c:[x+w-t,y,x+w,y+hh-g/2]};
  const s=SEGS[n];for(let i=0;i<s.length;i++){const q=r[s[i]];crect(ms,M,q[0],q[1],q[2],q[3],z||0,c,e,CL);}}

// ---------------------------------------------------------------- 장면의 치수
const K=.35,TOP=.36,ROAD=.39,IY=1.7,ITOP=IY+TOP,IROAD=ITOP+.03;
const C={bg:[.039,.145,.251],plateS:[.05,.19,.34],plateT:[.085,.285,.47],road:[.0,.357,.588],sky:[0,.639,.851],sky2:[.22,.741,.973],white:[1,1,1],ice:[.93,.97,1],yellow:[1,.82,0],dark:[.03,.085,.15],steel:[.15,.27,.41],ink:[.04,.15,.26]};
const PL=[null,
 {x0:-2.5,x1:2.5,z0:-2.2,z1:2.2,zr:0,y:0},{x0:4.6,x1:9.2,z0:-2.2,z1:2.2,zr:0,y:0},{x0:11.1,x1:16.1,z0:-2.2,z1:2.2,zr:0,y:0},
 {x0:17.5,x1:25.6,z0:-4.9,z1:2.2,zr:0,y:0},{x0:27.4,x1:33.0,z0:-2.2,z1:2.2,zr:0,y:0},
 {x0:36.8,x1:44.6,z0:-6.7,z1:-2.5,zr:-4.6,y:IY},{x0:48.4,x1:53.4,z0:-2.2,z1:2.2,zr:0,y:0}];
const para=p=>[[p.x0-K*(p.z1-p.zr),p.z1],[p.x1-K*(p.z1-p.zr),p.z1],[p.x1-K*(p.z0-p.zr),p.z0],[p.x0-K*(p.z0-p.zr),p.z0]];
const JX=6.6,LANE=rad(54),GX3=12.4,GX7=49.4,F3=14.45,F4=24.4;
const QW=1.9,QH=1.15,QY=ROAD+.18+QH/2;
const CAB=[20.0,22.1,24.2],CZ=-3.3;
const CARTX=30.2,DOCKX=38.9,BX0=41.0,BX1=42.7,BZ0=-5.4,BZ1=-3.8,BH=1.72,IZ=-4.6;
const PW=.46,PH=.66,AW=1.5,AH=1.0;
const M1=T(tr(-.7,TOP,-1.35),rx(rad(-7))),M7=T(tr(52.2,TOP,-1.45),ry(rad(-24)),rx(rad(-7)));
const RXN=rx(-Math.PI/2),SHK=shxy(K);
const BR1=[[33.0,ROAD,0],[36.8,IROAD,IZ]],BR2=[[44.6,IROAD,IZ],[48.4,ROAD,0]];
// 수레와 답 카드가 가는 길. 모퉁이를 둥글게 돌고, 앞바퀴와 뒷바퀴가 저마다 길바닥을 따라갑니다.
// 그래서 탈것은 늘 가는 쪽을 보고, 다리에서는 비탈만큼 기웁니다.
function roundPath(pts,ds){const out=[pts[0]];
  for(let i=1;i<pts.length-1;i++){const p=pts[i],a=pts[i-1],b=pts[i+1],la=Math.hypot(p[0]-a[0],p[1]-a[1]),lb=Math.hypot(b[0]-p[0],b[1]-p[1]),d=ds[i-1],A=[p[0]+(a[0]-p[0])/la*d,p[1]+(a[1]-p[1])/la*d],B=[p[0]+(b[0]-p[0])/lb*d,p[1]+(b[1]-p[1])/lb*d];
    for(let k=0;k<=20;k++){const u=k/20,w0=(1-u)*(1-u),w1=2*u*(1-u),w2=u*u;out.push([A[0]*w0+p[0]*w1+B[0]*w2,A[1]*w0+p[1]*w1+B[1]*w2]);}}
  out.push(pts[pts.length-1]);const L=[0];for(let i=1;i<out.length;i++)L.push(L[i-1]+Math.hypot(out[i][0]-out[i-1][0],out[i][1]-out[i-1][1]));return{pts:out,L:L,len:L[L.length-1]};}
function routeAt(p,s){s=clamp(s,0,p.len);let i=1;while(i<p.pts.length-1&&s>p.L[i])i++;const a=p.pts[i-1],b=p.pts[i],u=(s-p.L[i-1])/((p.L[i]-p.L[i-1])||1);return[lerp(a[0],b[0],u),lerp(a[1],b[1],u)];}
const WB=2.64,SWB=.8;
const CROUTE=roundPath([[CARTX-WB/2,0],[BR1[0][0],0],[BR1[1][0],IZ],[DOCKX+WB/2,IZ]],[1.2,.75]);
const SROUTE=roundPath([[43.55-SWB/2,IZ],[BR2[0][0],IZ],[BR2[1][0],0],[50.75+SWB/2,0]],[.6,1.0]);
const B1X=BR1[1][0]-BR1[0][0],B1Z=BR1[1][2]-BR1[0][2],B1L=B1X*B1X+B1Z*B1Z,B2X=BR2[1][0]-BR2[0][0],B2Z=BR2[1][2]-BR2[0][2],B2L=B2X*B2X+B2Z*B2Z;
// 다리의 어디쯤인가(0~1). 길바닥의 높이는 이것으로 정합니다.
const ramp1=(x,z)=>((x-BR1[0][0])*B1X+(z-BR1[0][2])*B1Z)/B1L,ramp2=(x,z)=>((x-BR2[0][0])*B2X+(z-BR2[0][2])*B2Z)/B2L;
const roadY=(x,z)=>lerp(ROAD,IROAD,c01(ramp1(x,z))),road2Y=(x,z)=>lerp(IROAD,ROAD,c01(ramp2(x,z)));
// 천천히 떠나서 고르게 달리고 천천히 섭니다
const drive=t=>{const a=.3;t=c01(t);return t<a?t*t/(2*a*(1-a)):t>1-a?1-(1-t)*(1-t)/(2*a*(1-a)):(t-a/2)/(1-a);};
function rideAt(R,wb,yf,u){const s=wb/2+u*(R.len-wb),r=routeAt(R,s-wb/2),f=routeAt(R,s+wb/2),ya=yf(r[0],r[1]),yb=yf(f[0],f[1]),dx=f[0]-r[0],dz=f[1]-r[1],x=(r[0]+f[0])/2,y=(ya+yb)/2,z=(r[1]+f[1])/2,yaw=Math.atan2(-dz,dx),pitch=Math.atan2(yb-ya,Math.hypot(dx,dz));
  return{x:x,y:y,z:z,deck:y+.40,yaw:yaw,pitch:pitch,run:u*(R.len-wb),M:T(tr(x,y,z),ry(yaw),rz(pitch))};}
const cartAt=u=>rideAt(CROUTE,WB,roadY,u),sledAt=u=>rideAt(SROUTE,SWB,road2Y,u);
const CART0=cartAt(0),CART_END=.44,SLED_END=.56;
// 서랍: 보관함 셋 × (가로 3 × 세로 4). 점수는 보기용입니다.
const SCORE={};const setS=(c,col,row,v)=>{SCORE[c*100+col*10+row]=v;};
setS(1,0,2,1);setS(0,1,3,.86);setS(1,2,1,.74);setS(0,2,1,.63);setS(1,1,3,.54);
setS(0,0,2,.30);setS(0,1,0,.14);setS(1,1,0,.20);setS(1,2,3,.33);setS(2,0,3,.26);setS(2,1,1,.17);setS(2,2,2,.12);setS(0,0,0,.10);setS(2,1,3,.08);
const DR=[];for(let c=0;c<3;c++)for(let col=0;col<3;col++)for(let row=0;row<4;row++)DR.push({x:CAB[c]+(col-1)*.6,y:TOP+.5+row*.56,score:SCORE[c*100+col*10+row]||0,open:0,glow:0});
const TOP5=DR.filter(d=>d.score>.5).sort((a,b)=>b.score-a.score);
// 낱말 칩이 서는 자리 [길 방향, 앞뒤, 높이]: 「군대」 위로 비슷한말 셋이 한 기둥에 쌓이고, 「휴학」은 옆에 따로 섭니다.
const CHIP=[[-.7,.3,.78],[.7,.3,.78],[-.7,.3,1.37],[-.7,.3,1.95],[-.7,.3,2.53]];
// 4번 걸음에서 길을 따라갈 때의 작은 대형
const PACK=[[-.34,.3,.5],[.34,.3,.5],[-.68,-.3,.8],[0,-.3,.8],[.68,-.3,.8]];

// ---------------------------------------------------------------- 움직이지 않는 것
function gateFrame(x){const O=GS.O,D=GS.D;
  box(O,null,x-.09,TOP,-1.12,x+.09,TOP+2.05,-.94,C.steel,0,.6);box(O,null,x-.09,TOP,.94,x+.09,TOP+2.05,1.12,C.steel,0,.6);
  prism(O,T(tr(x,0,0),ry(Math.PI/2)),[[-1.22,TOP+2.05],[1.22,TOP+2.05],[1.22,TOP+2.19],[1.08,TOP+2.33],[-1.22,TOP+2.33]],-.12,.12,[.17,.31,.47],[.13,.25,.39],0,.6);
  for(const s of[-1,1]){const xx=x+s*.124;D.quad([xx,TOP+2.13,-1.05],[xx,TOP+2.13,1.05],[xx,TOP+2.17,1.05],[xx,TOP+2.17,-1.05],C.sky2,.95,0);}
  frect(D,x-.05,-.94,x+.05,.94,ROAD+.005,[.1,.6,.85],.8);
  shRect(GS.S,x-.2,-1.2,x+.2,-.86,TOP+.004,.35,.18);shRect(GS.S,x-.2,.86,x+.2,1.2,TOP+.004,.35,.18);}
function screenBody(M){const O=GS.O,D=GS.D;
  box(O,M,-.62,0,-.28,.62,.1,.28,C.dark,0,.5);box(O,M,-.1,.1,-.1,.1,.2,.02,C.steel,0,.4);
  prism(O,M,chamAt(0,1.6,2.1,2.86,.3),-.07,.07,[.03,.10,.18],[.18,.32,.48],0,1);
  polyXY(D,M,chamAt(0,1.6,1.92,2.68,.24),.075,[.05,.165,.285],.75);
  rect(D,M,-.82,2.66,.28,2.78,.08,[.13,.36,.56],.85);rect(D,M,.42,2.66,.58,2.78,.08,[.0,.55,.78],.9);}
function signPost(x,z){const O=GS.O,D=GS.D,M=tr(x,0,z);
  box(O,M,-.04,TOP,-.04,.04,TOP+.92,.04,C.steel,0,.5);
  prism(O,M,chamAt(0,TOP+1.16,1.3,.52,.15),-.04,.04,[.05,.19,.33],[.17,.31,.47],.2,.5);
  rect(D,M,-.5,TOP+1.19,.2,TOP+1.26,.046,[.55,.8,.95],.9);rect(D,M,-.5,TOP+1.05,-.05,TOP+1.11,.046,[.25,.55,.78],.9);
  shRect(GS.S,x-.3,z-.15,x+.3,z+.15,TOP+.004,.3,.2);}
function buildStatic(){
  const O=GS.O,D=GS.D,Sh=GS.S;
  // 바닥: 길 가까이는 조금 밝고, 멀어지면 바탕색에 녹아듭니다
  (function(){const x0=-50,x1=104,z0=-76,z1=60,nx=56,nz=48,sg=[[-2.5,0,53.4,0],[33,0,36.8,IZ],[36.8,IZ,44.6,IZ],[44.6,IZ,48.4,0]];
    const col=(x,z)=>{let d=1e9;for(const s of sg){const vx=s[2]-s[0],vz=s[3]-s[1],t=c01(((x-s[0])*vx+(z-s[1])*vz)/(vx*vx+vz*vz));d=Math.min(d,Math.hypot(x-s[0]-vx*t,z-s[1]-vz*t));}const k=Math.exp(-d*d/150);return[lerp(C.bg[0],.058,k),lerp(C.bg[1],.20,k),lerp(C.bg[2],.335,k),1];};
    for(let i=0;i<nx;i++)for(let j=0;j<nz;j++){const xa=lerp(x0,x1,i/nx),xb=lerp(x0,x1,(i+1)/nx),za=lerp(z0,z1,j/nz),zb=lerp(z0,z1,(j+1)/nz);O.quadC([xa,0,zb],[xb,0,zb],[xb,0,za],[xa,0,za],col(xa,zb),col(xb,zb),col(xb,za),col(xa,za));}})();
  // 바닥의 가는 띠 (전시대 표시선)
  frect(Sh,-16,5.55,74,5.61,.004,[.22,.74,.97,.16]);frect(Sh,-16,5.82,74,6.1,.004,[.0,.45,.75,.10]);frect(Sh,-16,-9.1,74,-9.04,.004,[.22,.74,.97,.10]);
  // 승강장
  for(let i=1;i<=7;i++){const p=PL[i],poly=para(p);slab(O,poly,p.y,p.y+TOP,C.plateS,C.plateT,0,.3);outline(D,poly,p.y+TOP+.004,.1,.035,[.16,.6,.86],.7);
    if(p.y>0)shadow(Sh,poly,.006,.34,2.4);else shadow(Sh,poly,.006,.5,.9);}
  slab(O,para({x0:39.2,x1:42.2,z0:-5.6,z1:-3.6,zr:IZ}),0,IY,[.04,.14,.25],[.04,.14,.25],0,.3);
  for(const s of[1,-1]){const p={x0:8.2,x1:10.2,z0:s*3.5-.8,z1:s*3.5+.8,zr:s*3.5,y:0},poly=para(p);slab(O,poly,0,TOP,C.plateS,C.plateT,0,.3);outline(D,poly,TOP+.004,.08,.03,[.16,.6,.86],.7);shadow(Sh,poly,.006,.45,.7);
    box(O,T(tr(JX,0,0),ry(-s*LANE)),.5,ROAD-.14,-.28,3.5,ROAD,.28,[.0,.27,.46],0,.3);signPost(9.45,s*3.5+.2);}
  // 길
  const roadC=[.0,.33,.55];
  box(O,null,-1.5,TOP-.12,-.45,33.0,ROAD,.45,roadC,0,.35);box(O,null,36.8,IY+TOP-.12,IZ-.45,BX0,IROAD,IZ+.45,roadC,0,.35);box(O,null,BX1,IY+TOP-.12,IZ-.45,44.6,IROAD,IZ+.45,roadC,0,.35);box(O,null,48.4,TOP-.12,-.45,51.1,ROAD,.45,roadC,0,.35);
  for(const z of[.37,-.41]){frect(D,-1.5,z,33.0,z+.04,ROAD+.004,[.1,.62,.88],.75);frect(D,36.8,IZ+z,BX0,IZ+z+.04,IROAD+.004,[.1,.62,.88],.75);frect(D,BX1,IZ+z,44.6,IZ+z+.04,IROAD+.004,[.1,.62,.88],.75);frect(D,48.4,z,51.1,z+.04,ROAD+.004,[.1,.62,.88],.75);}
  for(const gx of[3.55,10.15,16.8,26.5])for(let j=0;j<3;j++){const x=gx-.36+j*.3;fpoly(D,[[x-.3,.28],[x-.18,.28],[x+.38,-.28],[x+.26,-.28]],ROAD+.005,[.3,.78,.98],.9);}
  shRect(Sh,2.6,-.5,4.5,.5,.006,.3,.3);shRect(Sh,9.3,-.5,11.0,.5,.006,.3,.3);shRect(Sh,16.2,-.5,17.4,.5,.006,.3,.3);shRect(Sh,25.7,-.5,27.3,.5,.006,.3,.3);
  // 1 · 7: 학생의 화면
  screenBody(M1);rect(D,M1,-.82,2.18,.0,2.42,.08,[.11,.29,.46],.85);rect(D,M1,-.82,1.78,-.22,2.02,.08,[.11,.29,.46],.85);rect(D,M1,-.82,.36,.52,.6,.08,[.085,.23,.38],.85);rect(D,M1,-.72,.455,-.1,.505,.084,[.2,.42,.62],.85);polyXY(D,M1,chamAt(.72,.48,.24,.24,.07),.08,[.0,.58,.82],.9);
  screenBody(M7);polyXY(D,M7,chamAt(.42,2.36,.8,.26,.08),.08,[.16,.42,.62],.85);
  for(const m of[[-.7,-1.35],[52.2,-1.45]])shRect(Sh,m[0]-.75,m[1]-.35,m[0]+.75,m[1]+.4,TOP+.004,.4,.3);
  // 2: 돌림판 받침
  (function(){const oct=[];for(let i=0;i<8;i++){const a=rad(22.5+i*45);oct.push([JX+Math.cos(a)*.66,Math.sin(a)*.66]);}slab(O,oct,ROAD,ROAD+.055,[.12,.25,.39],[.16,.31,.47],0,.6);})();
  // 3 · 7: 문틀
  gateFrame(GX3);gateFrame(GX7);
  // 4: 규정 보관함 세 줄
  for(const cx of CAB){box(O,null,cx-.98,TOP,CZ-.9,cx+.98,TOP+2.62,CZ,[.055,.16,.28],0,.35);
    prism(O,null,[[cx-.98,TOP+2.62],[cx+.98,TOP+2.62],[cx+.98,TOP+2.80],[cx+.80,TOP+2.98],[cx-.98,TOP+2.98]],CZ-.9,CZ+.05,[.0,.34,.57],[.0,.30,.50],.1,.5);
    rect(D,null,cx-.84,TOP+2.74,cx-.16,TOP+2.80,CZ+.056,[.75,.9,1],.95);rect(D,null,cx-.84,TOP+2.84,cx-.5,TOP+2.88,CZ+.056,[.3,.7,.92],.95);
    rect(D,null,cx-.98,TOP+.02,cx+.98,TOP+.2,CZ+.004,[.035,.11,.2],.2);
    shRect(Sh,cx-1.0,CZ-.95,cx+1.0,CZ+.5,TOP+.004,.42,.35);}
  // 6: AI 상자
  prism(O,null,[[BX0,ITOP],[BX1,ITOP],[BX1,ITOP+BH-.4],[BX1-.4,ITOP+BH],[BX0,ITOP+BH]],BZ0,BZ1,[.045,.125,.225],[.06,.16,.28],0,1);
  rect(D,null,BX0+.14,ITOP+.14,BX1-.14,ITOP+.17,BZ1+.006,[.1,.6,.86],.9);rect(D,null,BX0+.14,ITOP+1.28,BX0+.62,ITOP+1.31,BZ1+.006,[.1,.6,.86],.9);rect(D,null,BX0+.14,ITOP+1.36,BX0+.4,ITOP+1.39,BZ1+.006,[.1,.6,.86],.9);
  frect(D,BX0+.12,IZ-.07,BX0+1.12,IZ+.07,ITOP+BH+.006,[.02,.07,.13],.6);
  shRect(Sh,BX0-.1,BZ0-.1,BX1+.15,BZ1+.45,ITOP+.004,.45,.4);
  for(const k in GS)GS[k].up(gl.STATIC_DRAW);
}

// ---------------------------------------------------------------- 걸음과 카메라의 상태
let W=1,H=1,dpr=1,portrait=false,fitHalf=300,ctrX=0,ctrY=0,ui=[];
let cur=1,tt=0,phase='idle',tween=null,touched=false,swayPh=0,timeMs=0,auto=false,autoTimer=0,justDone=false,resolvers=[];
const swayOff=()=>Math.sin(swayPh)*rad(7)*smooth(swayPh/.45);
let reduce=false;const mq=window.matchMedia?window.matchMedia('(prefers-reduced-motion: reduce)'):null;if(mq)reduce=mq.matches;
const hl=[0,0,0,0,0,0,0,0];
const FOV=rad(32);
const POSE=[
 {t:[25.6,.2,-1.9],yaw:-41,pitch:28,R:17,m:{t:[27,.2,-1.6],yaw:-72,pitch:30,R:14.5}},
 {t:[.25,1.25,-.45],yaw:-24,pitch:20,R:3.8,m:{R:3.3}},
 {t:[7.8,.5,0],yaw:-33,pitch:40,R:5.4,m:{R:4.9,yaw:-40}},
 {t:[14.2,1.05,0],yaw:-27,pitch:25,R:3.7,m:{R:2.6,t:[14.35,1.15,0]}},
 {t:[22.1,1.65,-2.3],yaw:-18,pitch:25,R:4.7,m:{R:4.3,yaw:-13,t:[22.1,1.7,-2.2]}},
 {t:[27.7,1.25,-1.2],yaw:-30,pitch:26,R:4.8,m:{R:3.4,yaw:-34,t:[30.1,1.2,-.3]}},
 {t:[41.3,1.55,-2.7],yaw:-30,pitch:30,R:6.1,m:{R:5.6,t:[41.0,1.8,-3.3]}},
 {t:[51.1,1.55,-.5],yaw:-37,pitch:20,R:4.0,m:{R:3.6,t:[51.7,1.55,-.6]}}];
function poseFor(n){const p=POSE[n],m=portrait&&p.m?p.m:{},t=m.t||p.t;return{tx:t[0],ty:t[1],tz:t[2],yaw:rad(m.yaw!=null?m.yaw:p.yaw),pitch:rad(m.pitch!=null?m.pitch:p.pitch),R:m.R||p.R,zoom:1};}
let cam={tx:0,ty:0,tz:0,yaw:0,pitch:.4,R:10,zoom:1};
// 6 · 7번 걸음: 카메라가 수레와 답 카드를 따라갑니다. 다 가면 그 걸음의 자리에 닿습니다.
const RIDE={6:{end:CART_END,from:5,at:cartAt,k:.35},7:{end:SLED_END,from:6,at:sledAt,k:0}};
let follow=false,freeLook=false,progShown=-1,shown=0;
function followCam(n,t){const F=RIDE[n],e=seg(t,0,F.end),w=smooth(e),c=F.at(drive(e)),c0=F.at(0),c1=F.at(1),a=poseFor(F.from),b=poseFor(n);
  return{tx:c.x+lerp(a.tx-c0.x,b.tx-c1.x,w),ty:c.y+lerp(a.ty-c0.y,b.ty-c1.y,w),tz:c.z+lerp(a.tz-c0.z,b.tz-c1.z,w),yaw:lerp(a.yaw,b.yaw,w)+c.yaw*F.k,pitch:lerp(a.pitch,b.pitch,w),R:lerp(a.R,b.R,w),zoom:1};}
const riding=()=>follow&&!!RIDE[cur]&&phase==='anim'&&tt<RIDE[cur].end;
let VP=null,EYE=[0,0,0],CR=[1,0,0],CU=[0,1,0];

function compute(){
  const P=s=>cur>s?1:cur===s?tt:0,p1=P(1),p2=P(2),p3=P(3),p4=P(4),p5=P(5),p6=P(6),p7=P(7);
  const S={p1:p1,p2:p2,p3:p3,p4:p4,p5:p5,p6:p6,p7:p7};
  // 수레
  const cart=p6>0?cartAt(drive(seg(p6,0,CART_END))):CART0;S.cart=cart;S.rolling=cur===6&&tt>0&&tt<CART_END;
  const slide=smooth(seg(p6,.63,.84))*4.02;S.slide=slide;
  const qslot=[cart.x+1.22,cart.deck+.02+QH*.45/2,cart.z+.05];
  // 질문 카드
  const q={vis:false,x:.9,y:QY,z:0,s:1,cl:null,sled:true,M:null,top:null};
  if(p5<=0){
    if(p3<1&&p1>.05){q.vis=true;const u=ease(seg(p1,.1,.92)),a=P3(M1,.4,1.24,.16),b=[.15,TOP+1.85,.5],c=[.9,QY,0],w0=(1-u)*(1-u),w1=2*u*(1-u),w2=u*u;
      q.x=a[0]*w0+b[0]*w1+c[0]*w2;q.y=a[1]*w0+b[1]*w1+c[1]*w2;q.z=a[2]*w0+b[2]*w1+c[2]*w2;q.s=lerp(.44,1,u);q.sled=u>.97;
      if(p2>0){q.x=lerp(.9,5.25,smooth(seg(p2,0,.30)));q.x=lerp(q.x,8.5,smooth(seg(p2,.74,1)));}
      if(p3>0){q.x=lerp(8.5,13.5,smooth(seg(p3,0,.58)));q.cl={ax:0,lim:GX3-q.x,less:true};if(q.cl.lim<-QW/2+.02)q.vis=false;}}
  }else{const g=ease(seg(p5,.07,.19));if(g>.02){q.vis=true;q.sled=false;q.s=.45*g;{const lx=1.22+slide,ly=.42+QH*q.s/2,w=P3(cart.M,lx,ly,.05);q.x=w[0];q.y=w[1];q.z=w[2];q.M=T(cart.M,tr(lx,ly,.05),sc(q.s,q.s,q.s));q.top=P3(cart.M,lx,ly+QH*q.s/2+.04,.05);}
      if(p6>0){q.cl={ax:0,lim:(BX0-q.x)/q.s,less:true};if(q.cl.lim<-QW/2+.02)q.vis=false;}}}
  S.q=q;S.qTop=q.top||[q.x,q.y+QH*q.s/2+.04,q.z];
  // 돌림판과 세 갈래
  let ang=lerp(0,-54,ease(seg(p2,.30,.39)));ang=lerp(ang,54,ease(seg(p2,.46,.57)));ang=lerp(ang,0,ease(seg(p2,.63,.72)));S.sw=rad(ang);
  S.gA=bump(p2,.33,.49);S.gB=bump(p2,.50,.66);S.gM=ease(seg(p2,.68,.80))*(cur===2?1:.55);
  // 낱말 칩
  const fx=lerp(F3,F4,smooth(seg(p4,.03,.97)));S.fx=fx;S.scan=lerp(17.7,25.6,(fx-F3)/(F4-F3));
  const mg=smooth(seg(p5,0,.17));S.chips=[];
  for(let i=0;i<5;i++){const a=i<2?ease(seg(p3,.36+i*.1,.55+i*.1)):ease(seg(p3,.67+(i-2)*.1,.80+(i-2)*.1)),o=CHIP[i],pk=PACK[i],slot=[fx+o[0],ROAD+o[2],o[1]],src=i<2?[GX3,QY,0]:[fx+CHIP[0][0],ROAD+CHIP[0][2],CHIP[0][1]-.02];
    const tk=smooth(seg(p4,0,.12));slot[0]=fx+lerp(o[0],pk[0],tk);slot[1]=ROAD+lerp(o[2],pk[2],tk);slot[2]=lerp(o[1],pk[1],tk);
    let x=lerp(src[0],slot[0],a),y=lerp(src[1],slot[1],a),z=lerp(src[2],slot[2],a),s=lerp(.3,1,a)*lerp(1,.5,tk)*(1+.14*Math.sin(Math.PI*seg(a,.5,1)));
    if(mg>0){x=lerp(x,qslot[0],mg);y=lerp(y,qslot[1],mg)+Math.sin(mg*Math.PI)*.5;z=lerp(z,qslot[2],mg);s*=1-mg*.92;}
    S.chips.push({vis:a>.03&&mg<.985,a:a,x:x,y:y,z:z,s:s,rest:a>.9&&mg<.01});}
  // 서랍
  for(const d of DR){const f=cur>4?1:cur<4?0:ease(seg(S.scan,d.x-.2,d.x+.7));d.open=d.score>0?f*(.1+.58*d.score):0;d.glow=f*d.score;}
  const b=TOP5[0];S.best=[b.x,b.y+.28,CZ+b.open+.03];S.bestOn=b.glow>.8;
  // 고른 조각 다섯
  S.pieces=[];
  for(let k=0;k<5;k++){const d=TOP5[k],v=smooth(seg(p5,.21+k*.154,.21+(k+1)*.154)),from=[d.x,d.y+.1,CZ+d.open-.2],lx=-1.62+k*.52+slide,to=P3(cart.M,lx,.42+PH/2,.05);
    const ar=Math.sin(v*Math.PI),pc={vis:d.glow>.35,x:lerp(from[0],to[0],v),y:lerp(from[1],to[1],v)+ar*.9,z:lerp(from[2],to[2],v)+ar*.7,s:lerp(.78,1,v),cl:null,k:k,v:v,M:null,from:from,to:to};
    if(p6>0){pc.M=T(cart.M,tr(lx,.42+PH/2,.05));pc.cl={ax:0,lim:BX0-pc.x,less:true};if(pc.cl.lim<-PW/2+.01)pc.vis=false;}
    S.pieces.push(pc);}
  for(let k=0;k<5;k++){const v=smooth(seg(p5,.21+k*.154,.21+(k+1)*.154));TOP5[k].glow*=1-.6*v;}
  S.cargoOn=p5>.2&&slide<2.4;S.cargoTop=P3(cart.M,-.58+slide*.45,.42+PH+.06,.05);
  // 규칙
  const rd=ease(seg(p6,.53,.63)),ry0=ITOP+BH+.62;S.rules={x:BX0+.62,y:ry0-rd*1.02,z:IZ,cl:{ax:1,lim:(ITOP+BH)-(ry0-rd*1.02),less:false},vis:rd<.99};S.rulesTop=[BX0+.62,ry0+.34,IZ];
  // AI 상자의 빛
  S.ai=bump(p6,.84,.95);S.aiIn=Math.max(bump(p6,.53,.65),bump(p6,.63,.86))*.8;
  // 답 카드
  const an={vis:p6>.895,x:43.55,y:0,z:IZ,h:AH,s:1,tilt:0,yaw:0,pitch:0,cl:null,sled:true,land:0,SM:null};
  const rv=ease(seg(p6,.90,1));an.x=lerp(BX0+.85,43.55,rv);an.base=IROAD;
  if(p6<1)an.cl={ax:0,lim:BX1-an.x,less:false};
  let sm=tr(an.x,an.base,an.z);S.sled=null;
  if(p7>0){const r=sledAt(drive(seg(p7,0,SLED_END)));S.sled=r;sm=r.M;an.base=r.y;an.yaw=r.yaw;an.pitch=r.pitch;an.h=lerp(AH,.6,smooth(seg(r.x,48.7,50.0)));}
  an.SM=sm;{const c=P3(sm,0,.18+an.h/2,0);an.x=c[0];an.y=c[1];an.z=c[2];}
  if(p7>.6){const u=ease(seg(p7,.62,.86)),tg=P3(M7,-.2,1.9,.125);an.x=lerp(an.x,tg[0],u);an.y=lerp(an.y,tg[1],u)+Math.sin(u*Math.PI)*.35;an.z=lerp(an.z,tg[2],u)+Math.sin(u*Math.PI)*.5;an.s=lerp(1,.9,u);an.tilt=rad(-7)*u;an.yaw=lerp(an.yaw,rad(-24),u);an.pitch=lerp(an.pitch,0,u);an.sled=u<.02;an.land=u;}
  S.ans=an;S.ansTop=[an.x,an.y+an.h/2+.04,an.z];S.trim=bump(p7,.38,.56);
  S.v7=seg(p7,.86,1);
  return S;
}

// ---------------------------------------------------------------- 움직이는 것 그리기
function cardItem(M,w,h,c,th,face,side,emi,CL){let poly=chamAt(0,0,w,h,c);if(CL)poly=clipPoly(poly,CL);if(poly.length<3)return false;prism(GD.O,M,poly,-th/2,th/2,face,side,emi,.35);return true;}
function bridge(a,b,hw,br,pos,kk){const Tm=GD.T,A=GD.A,dx=b[0]-a[0],dz=b[2]-a[2],L=Math.hypot(dx,dz),ux=dx/L,uz=dz/L,nx=-uz,nz=ux,dy=b[1]-a[1];
  const at=(s,o,up)=>[a[0]+ux*s*L+nx*o,a[1]+dy*s+(up||0),a[2]+uz*s*L+nz*o];
  Tm.quad(at(0,-hw),at(0,hw),at(1,hw),at(1,-hw),[.0,.5,.82,.20+.16*br],1,0);
  for(const o of[-1,1]){const e=o*hw,i=o*(hw-.07);A.quad(at(0,i),at(0,e),at(1,e),at(1,i),[.22,.74,.97,.55+.4*br],1,0);
    const c0=[.1,.62,.95,.20+.22*br],c1=[.1,.62,.95,0];A.quadC(at(0,e),at(1,e),at(1,e,.75),at(0,e,.75),c0,c0,c1,c1);}
  const n=Math.round(L/.55);for(let i=1;i<n;i++){const s=i/n,w=.035/L*2;A.quad(at(s-w,-hw+.1),at(s+w,-hw+.1),at(s+w+.5/L,hw-.1),at(s-w+.5/L,hw-.1),[.22,.74,.97,.16+.12*br+(pos>-9?.6*kk*Math.exp(-Math.pow((s-pos-.05)*L/1.5,2)):0)],1,0);}}
// 탈것의 그림자와 밑빛: 길바닥의 높이를 따라 깔립니다(다리에서는 비탈에 붙습니다)
function rideShadow(ms,M,x0,z0,x1,z1,yf,al,sp,col){col=col||SHC;const ci=[col[0],col[1],col[2],al],co=[col[0],col[1],col[2],0],n=Math.max(1,Math.round((x1-x0)/.6)),g=(lx,lz)=>{const w=P3(M,lx,0,lz);return[w[0],yf(w[0],w[2])+.007,w[2]];};
  for(let i=0;i<n;i++){const a=lerp(x0,x1,i/n),b=lerp(x0,x1,(i+1)/n);ms.quadC(g(a,z1),g(b,z1),g(b,z0),g(a,z0),ci,ci,ci,ci);ms.quadC(g(a,z1),g(b,z1),g(b,z1+sp),g(a,z1+sp),ci,ci,co,co);ms.quadC(g(a,z0),g(b,z0),g(b,z0-sp),g(a,z0-sp),ci,ci,co,co);}
  ms.quadC(g(x0,z1),g(x0,z0),g(x0-sp,z0),g(x0-sp,z1),ci,ci,co,co);ms.quadC(g(x1,z1),g(x1,z0),g(x1+sp,z0),g(x1+sp,z1),ci,ci,co,co);
  for(const[cx,sx]of[[x0,-sp],[x1,sp]])for(const[cz,sz]of[[z0,-sp],[z1,sp]])ms.quadC(g(cx,cz),g(cx+sx,cz),g(cx+sx,cz+sz),g(cx,cz+sz),ci,co,co,co);}
// 강조: 바닥에 퍼지는 고리, 마름모 고리
function ringXZ(x,y,z,r,w,col,al){const A=GD.A,n=28,c1=[col[0],col[1],col[2],al],c0=[col[0],col[1],col[2],0],ri=Math.max(0,r-w),p=(a,rr)=>[x+Math.cos(a)*rr,y,z+Math.sin(a)*rr];
  for(let i=0;i<n;i++){const a0=i/n*6.2832,a1=(i+1)/n*6.2832;A.quadC(p(a0,ri),p(a1,ri),p(a1,r),p(a0,r),c0,c0,c1,c1);A.quadC(p(a0,r),p(a1,r),p(a1,r+w*.35),p(a0,r+w*.35),c1,c1,c0,c0);}}
function diaRing(M,cx,cy,z,r,w,col,al){const A=GD.A,c=[col[0],col[1],col[2],al],d=rr=>[[cx-rr,cy],[cx,cy-rr],[cx+rr,cy],[cx,cy+rr]],a=d(r),b=d(r+w);
  for(let i=0;i<4;i++){const j=(i+1)%4;A.quadC(P3(M,a[i][0],a[i][1],z),P3(M,a[j][0],a[j][1],z),P3(M,b[j][0],b[j][1],z),P3(M,b[i][0],b[i][1],z),c,c,c,c);}}
function glowDisc(c,r,col,al){const A=GD.A,n=18,ci=[col[0],col[1],col[2],al],co=[col[0],col[1],col[2],0];for(let i=0;i<n;i++){const a0=i/n*6.2832,a1=(i+1)/n*6.2832,p0=[c[0]+(CR[0]*Math.cos(a0)+CU[0]*Math.sin(a0))*r,c[1]+(CR[1]*Math.cos(a0)+CU[1]*Math.sin(a0))*r,c[2]+(CR[2]*Math.cos(a0)+CU[2]*Math.sin(a0))*r],p1=[c[0]+(CR[0]*Math.cos(a1)+CU[0]*Math.sin(a1))*r,c[1]+(CR[1]*Math.cos(a1)+CU[1]*Math.sin(a1))*r,c[2]+(CR[2]*Math.cos(a1)+CU[2]*Math.sin(a1))*r];
    A.need(3);A.v(c,0,1,0,ci,1,0);A.v(p0,0,1,0,co,1,0);A.v(p1,0,1,0,co,1,0);}}
function buildDyn(S){
  for(const k in GD)GD[k].reset();
  const O=GD.O,D=GD.D,Sh=GD.S,Tm=GD.T,A=GD.A;
  // 바닥판의 큰 번호 (지금 걸음만 노랑)
  for(let i=1;i<=7;i++){const p=PL[i],zf=p.z1-.42,M=T(tr(p.x0+.46-K*(zf-p.zr),p.y+TOP+.008,zf),RXN,SHK),h=hl[i];digit(D,M,i,0,0,.5,.95,.13,[lerp(.27,1,h),lerp(.55,.82,h),lerp(.80,0,h)],lerp(.6,1,h));
    if(h>.02)outline(D,para(p),p.y+TOP+.007,.1,.035,mix3([.16,.6,.86],[.62,.9,1],h),1);
    // 새 걸음에 닿으면 승강장 둘레에서 테가 한 번 퍼져 나갑니다
    if(i===cur&&h>.03&&h<.97)outline(A,para(p),p.y+TOP+.012,-(.12+h*1.05),-.07,[.22,.74,.97,.5*Math.sin(h*Math.PI)],1);}
  // 지금 걸음의 승강장 둘레 바닥을 은은하게 밝힙니다
  for(let i=1;i<=7;i++){if(hl[i]<.02)continue;const p=PL[i],cz=(p.z0+p.z1)/2,cx=(p.x0+p.x1)/2-K*(cz-p.zr),r=Math.max(p.x1-p.x0,p.z1-p.z0)*.98,ci=[.07,.40,.78,.2*hl[i]],co=[.07,.40,.78,0];
    for(let k=0;k<28;k++){const a0=k/28*6.2832,a1=(k+1)/28*6.2832;A.need(3);A.v([cx,.012,cz],0,1,0,ci,1,0);A.v([cx+Math.cos(a0)*r,.012,cz+Math.sin(a0)*r*.82],0,1,0,co,1,0);A.v([cx+Math.cos(a1)*r,.012,cz+Math.sin(a1)*r*.82],0,1,0,co,1,0);}}
  // 1: 화면 속 질문 말풍선
  {const bq=1-ease(seg(S.p1,.06,.32));polyXY(D,M1,chamAt(.4,1.24,.86,.5,.14),.08,[lerp(.10,.95,bq),lerp(.28,.97,bq),lerp(.46,1,bq)],.85);}
  // 1: 질문 카드가 길에 놓일 때 바닥에 고리가 퍼집니다
  {const e=seg(S.p1,.84,1);if(cur===1&&e>0&&e<1)ringXZ(.9,ROAD+.03,0,lerp(.5,1.75,e),.32,C.sky2,.6*Math.sin(Math.PI*e)*(1-e*.4));}
  // 2: 돌림판 화살표와 갈래의 빛
  {const M=T(tr(JX,ROAD+.062,0),ry(S.sw),RXN);polyXY(D,M,[[-.36,-.07],[.12,-.07],[.12,.07],[-.36,.07]],0,C.white,.95);polyXY(D,M,[[.12,-.22],[.46,0],[.12,.22]],0,C.white,.95);
    const dimc=[.03,.36,.58],lane=(g,s)=>{const Ml=T(tr(JX,0,0),ry(-s*LANE)),c=mix3(dimc,C.sky2,g),p=[P3(Ml,.75,ROAD+.006,.13),P3(Ml,3.45,ROAD+.006,.13),P3(Ml,3.45,ROAD+.006,-.13),P3(Ml,.75,ROAD+.006,-.13)];D.quad(p[0],p[1],p[2],p[3],c,lerp(.55,1,g),0);
      if(g>.02)A.quadC(P3(Ml,.75,ROAD+.02,.34),P3(Ml,3.45,ROAD+.02,.34),P3(Ml,3.45,ROAD+.02,-.34),P3(Ml,.75,ROAD+.02,-.34),[.22,.74,.97,.22*g],[.22,.74,.97,.22*g],[.22,.74,.97,.22*g],[.22,.74,.97,.22*g]);};
    lane(S.gA,1);lane(S.gB,-1);
    const gm=S.gM,c=mix3(dimc,C.sky2,gm);frect(D,JX+.75,-.13,GX3-.12,.13,ROAD+.006,c,lerp(.55,1,gm));
    if(gm>.02){const ca=[.22,.74,.97,.2*gm];A.quadC([JX+.75,ROAD+.02,.36],[GX3-.12,ROAD+.02,.36],[GX3-.12,ROAD+.02,-.36],[JX+.75,ROAD+.02,-.36],ca,ca,ca,ca);}
    // 고른 갈래를 따라 빛줄기가 먼저 달려갑니다
    {const u=seg(S.p2,.62,.86);if(cur===2&&u>0&&u<1){const xs=lerp(JX+.9,GX3-.15,smooth(u)),x0=Math.max(JX+.75,xs-1.7),y=ROAD+.03,c1=[.55,.88,1,.75*Math.sin(Math.PI*u)],c0=[.22,.74,.97,0];A.quadC([x0,y,.16],[xs,y,.16],[xs,y,-.16],[x0,y,-.16],c0,c1,c1,c0);}}}
  // 문틀의 빛막
  {const cur3=.09+.08*hl[3]+.42*bump(S.p3,.26,.66),cur7=.09+.08*hl[7]+.42*S.trim,g=(x,al,col)=>{const c0=[col[0],col[1],col[2],al],c1=[col[0],col[1],col[2],al*.35];A.quadC([x,TOP+.04,-.94],[x,TOP+.04,.94],[x,TOP+2.05,.94],[x,TOP+2.05,-.94],c0,c0,c1,c1);};g(GX3,cur3,C.sky2);g(GX7,cur7,[.75,.9,1]);}
  // 질문 카드
  const q=S.q;
  if(q.vis){const M=q.M||T(tr(q.x,q.y,q.z),sc(q.s,q.s,q.s)),CL=q.cl;
    if(cardItem(M,QW,QH,.32,.07,[.96,.98,1],[.62,.76,.9],.5,CL)){const z=.041;crect(D,M,-.74,.2,.46,.3,z,C.ink,.3,CL);crect(D,M,-.74,-.02,.62,.08,z,C.ink,.3,CL);crect(D,M,-.74,-.24,.02,-.14,z,C.ink,.3,CL);crect(D,M,.12,-.24,.3,-.14,z,C.sky,.8,CL);
      if(q.sled){const x1=CL?Math.min(q.x+.62,GX3):q.x+.62;if(x1>q.x-.62){box(O,null,q.x-.62,ROAD+.04,-.2,x1,ROAD+.18,.2,[.1,.22,.36],0,.5);shRect(Sh,q.x-.9,-.3,Math.max(x1,q.x-.5)+.25,.3,ROAD+.006,.38,.25);}}}}
  // 낱말 칩
  for(let i=0;i<5;i++){const ch=S.chips[i];if(!ch.vis)continue;const M=T(tr(ch.x,ch.y,ch.z),sc(ch.s,ch.s,ch.s));
    if(i<2){prism(O,M,chamAt(0,0,1.16,.48,.13),-.03,.03,[.95,.98,1],[.6,.76,.9],.55,.3);}
    else{prism(O,M,chamAt(0,0,1.22,.54,.15),-.03,.018,C.sky2,[.1,.5,.75],.8,0);prism(O,M,chamAt(0,0,1.16,.48,.13),-.025,.03,[.05,.2,.35],[.1,.5,.75],.35,.3);}
    if(ch.rest){box(O,null,ch.x-.012,ROAD,ch.z-.012,ch.x+.012,ch.y-.24*ch.s,ch.z+.012,[.3,.5,.68],.3,0);frect(D,ch.x-.07,ch.z-.07,ch.x+.07,ch.z+.07,ROAD+.006,[.3,.78,.98],.9);}}
  // 4: 훑는 빛 (칩이 지나가는 자리)
  if(cur===4&&tt>0&&tt<1){const x=S.scan,al=Math.min(1,Math.sin(tt*Math.PI)*3)*seg(x,18.3,19.0)*(1-seg(x,25.2,25.6));if(al>.01){const c0=[.22,.74,.97,.55*al],c1=[.22,.74,.97,0];
      A.quadC([x-.03,TOP+.05,CZ+.07],[x+.03,TOP+.05,CZ+.07],[x+.03,TOP+2.6,CZ+.07],[x-.03,TOP+2.6,CZ+.07],c0,c0,c0,c0);
      A.quadC([x-.5,TOP+.05,CZ+.07],[x,TOP+.05,CZ+.07],[x,TOP+2.6,CZ+.07],[x-.5,TOP+2.6,CZ+.07],c1,[.22,.74,.97,.2*al],[.22,.74,.97,.2*al],c1);
      A.quadC([S.fx-.05,TOP+.012,-.47],[S.fx+.05,TOP+.012,-.47],[x+.05,TOP+.012,CZ],[x-.05,TOP+.012,CZ],c1,c1,[.22,.74,.97,.45*al],[.22,.74,.97,.45*al]);}}
  // 서랍
  for(const d of DR){const g=d.glow,zf=CZ+.035+d.open,fc=mix3([.105,.255,.41],[.30,.80,1],Math.min(1,g*1.05));
    box(O,null,d.x-.27,d.y-.25,CZ-.55+d.open,d.x+.27,d.y+.25,zf,mix3([.07,.19,.32],[.1,.45,.7],g),lerp(.05,.55,g),.3,fc);
    rect(D,null,d.x-.1,d.y-.025,d.x+.1,d.y+.025,zf+.005,mix3([.42,.62,.8],[1,1,1],g),.9);
    }
  // 4 · 5: 점수 높은 서랍 다섯에 은은한 빛, 찾기가 끝나면 1위 서랍에 마름모 테
  if(cur===4||cur===5){for(let k=0;k<5;k++){const d=TOP5[k];if(d.glow>.3)glowDisc([d.x,d.y,CZ+d.open+.08],.52,C.sky2,.13*d.glow*hl[cur]);}
    const e=seg(S.p4,.9,1);if(cur===4&&e>0&&e<1){const b=TOP5[0];diaRing(null,b.x,b.y,CZ+b.open+.045,lerp(.2,.64,e),.05,[.75,.93,1],.85*Math.sin(Math.PI*e));}}
  // 고른 조각
  for(const pc of S.pieces){if(!pc.vis)continue;const M=pc.M||T(tr(pc.x,pc.y,pc.z),sc(pc.s,pc.s,pc.s)),CL=pc.cl;
    // 5: 날아가는 조각 뒤에 빛 꼬리, 수레에 놓일 때 작은 고리
    if(cur===5){if(pc.v>0&&pc.v<1){const v0=Math.max(0,pc.v-.17),ar0=Math.sin(v0*Math.PI),f=pc.from,g=pc.to,p0=[lerp(f[0],g[0],v0),lerp(f[1],g[1],v0)+ar0*.9,lerp(f[2],g[2],v0)+ar0*.7],hh=PH*.34*pc.s,c1=[.45,.85,1,.5*Math.sin(Math.PI*pc.v)],c0=[.22,.74,.97,0];
        A.quadC([p0[0],p0[1]-hh*.35,p0[2]],[pc.x,pc.y-hh,pc.z],[pc.x,pc.y+hh,pc.z],[p0[0],p0[1]+hh*.35,p0[2]],c0,c1,c1,c0);}
      const tl=.21+(pc.k+1)*.154,e=seg(S.p5,tl-.045,tl+.02);if(e>0&&e<1)ringXZ(pc.to[0],S.cart.deck+.03,pc.to[2],lerp(.12,.5,e),.13,C.sky2,.6*Math.sin(Math.PI*e));}
    if(cardItem(M,PW,PH,.1,.05,[.74,.9,1],[.25,.6,.85],.5,CL)){const z=.031;crect(D,M,-.23,.15,.13,.33,z,[.0,.357,.588],.7,CL);digit(D,M,pc.k+1,-.185,.175,.075,.13,.024,C.white,1,z+.004,CL);
      crect(D,M,-.17,.03,.17,.075,z,C.ink,.3,CL);crect(D,M,-.17,-.075,.12,-.03,z,C.ink,.3,CL);crect(D,M,-.17,-.18,.16,-.135,z,C.ink,.3,CL);crect(D,M,-.17,-.285,.02,-.24,z,C.ink,.3,CL);}}
  // 짐수레
  {const c=S.cart,M=c.M,wa=-c.run/.17;
    box(O,M,-1.9,.26,-.62,1.9,.40,.62,[.15,.29,.45],0,.6);box(O,M,-1.7,.12,-.42,1.7,.26,.42,[.05,.12,.21],0,.3);box(O,M,-1.9,.40,-.62,1.9,.60,-.54,[.12,.24,.38],0,.5);
    rect(D,M,-1.86,.31,1.86,.35,.625,C.sky2,.95);D.quad(P3(M,-1.78,.404,.5),P3(M,1.78,.404,.5),P3(M,1.78,.404,-.46),P3(M,-1.78,.404,-.46),[.10,.215,.345],.15,0);
    const oct=[];for(let i=0;i<8;i++){const a=rad(22.5+i*45);oct.push([Math.cos(a)*.17,Math.sin(a)*.17]);}
    for(const wx of[-1.32,1.32])for(const wz of[-.6,.6]){const Mw=T(M,tr(wx,.17,wz),rz(wa));prism(O,Mw,oct,-.06,.06,[.03,.075,.13],[.09,.18,.29],0,.5);rect(D,Mw,-.05,-.05,.05,.05,wz>0?.066:-.066,C.sky,.9);}
    rideShadow(Sh,M,-1.95,-.68,1.95,.68,roadY,.4,.3);
    // 6: 달리는 동안 수레 밑에 빛이 깔립니다
    if(S.rolling)rideShadow(A,M,-1.75,-.5,1.75,.5,roadY,.2*Math.sin(Math.PI*seg(tt,0,CART_END)),.55,C.sky2);}
  // 다리, 지름길
  bridge(BR1[0],BR1[1],.8,hl[6]*(.55+.45*bump(S.p6,0,CART_END+.02)),S.rolling?ramp1(S.cart.x,S.cart.z):-99,seg(tt,0,.04)*seg(CART_END-tt,0,.03));bridge(BR2[0],BR2[1],.62,hl[7]*(.55+.45*bump(S.p7,.05,.42)),cur===7&&tt>0&&S.sled&&S.p7<SLED_END?ramp2(S.sled.x,S.sled.z):-99,seg(tt,0,.04)*seg(SLED_END-tt,0,.03));
  {const h6=hl[6],c=mix3([.02,.30,.50],C.sky2,h6*.9);for(let x=33.5;x<48.1;x+=.92){fpoly(D,[[x-.07,.26],[x+.47,.26],[x+.47+.18,-.26],[x-.07+.18,-.26]],ROAD-.02,c,lerp(.55,1,h6));}
    for(let x=33.5;x<48.1;x+=.92)shRect(Sh,x-.05,-.28,x+.66,.28,.007,.16,.3);
    if(h6>.02){for(let k=0;k<5;k++){const x=39.3+k*.5,M=tr(x,ROAD+.5,0);prism(Tm,M,chamAt(0,0,PW*.86,PH*.86,.09),-.02,.02,[.5,.82,1,.42*h6],[.3,.66,.9,.3*h6],1,0);}}}
  // 규칙
  if(S.rules.vis){const r=S.rules,M=tr(r.x,r.y,r.z),CL=r.cl;if(cardItem(M,.95,.6,.14,.05,[.94,.97,1],[.6,.75,.9],.5,CL)){const z=.031;crect(D,M,-.4,.14,.1,.22,z,C.road,.7,CL);for(let i=0;i<3;i++){const y=.02-i*.12;crect(D,M,-.4,y-.03,-.34,y+.03,z,C.sky,.85,CL);crect(D,M,-.27,y-.022,[.32,.18,.28][i],y+.022,z,C.ink,.3,CL);}}}
  // AI 상자의 빛나는 곳
  {const g=S.ai,fl=g*(.78+.22*Math.sin(timeMs*.011)),idle=.3+.25*hl[6],cx=(BX0+BX1)/2,cy=ITOP+.74,r=.34*(1+.1*fl),z=BZ1+.008,dm=(rr,zz,c,e)=>polyXY(D,null,[[cx-rr,cy],[cx,cy-rr],[cx+rr,cy],[cx,cy+rr]],zz,c,e);
    dm(r,z,mix3(mix3([.0,.3,.5],C.sky,idle),C.white,fl*.85),1);dm(r*.62,z+.004,[.04,.12,.22],.4);dm(r*.3,z+.008,mix3(C.sky2,C.white,fl),1);
    const ci=mix3([.0,.32,.52],C.sky2,Math.min(1,S.aiIn+fl*.5+idle*.4)),co=mix3([.0,.32,.52],[.8,.95,1],Math.min(1,fl+seg(S.p6,.89,.965)*(1-seg(S.p6,.99,1))*.9+idle*.3));
    D.quad([BX0-.006,ITOP+.25,IZ-.45],[BX0-.006,ITOP+.25,IZ+.45],[BX0-.006,ITOP+1.25,IZ+.45],[BX0-.006,ITOP+1.25,IZ-.45],ci,.95,0);
    D.quad([BX1+.006,ITOP+.25,IZ-.45],[BX1+.006,ITOP+.25,IZ+.45],[BX1+.006,ITOP+1.18,IZ+.45],[BX1+.006,ITOP+1.18,IZ-.45],co,.95,0);
    frect(D,BX0+.16,IZ-.035,BX0+1.08,IZ+.035,ITOP+BH+.009,mix3([.0,.35,.55],C.sky2,Math.min(1,bump(S.p6,.44,.65)+idle*.4)),.95);
    for(let i=0;i<4;i++)for(let j=0;j<2;j++){const tw=fl>0?.5+.5*Math.sin(timeMs*.013+i*1.7+j*2.3):0;frect(D,BX0+.2+i*.26,BZ0+.28+j*.3,BX0+.38+i*.26,BZ0+.46+j*.3,ITOP+BH+.009,mix3([.03,.2,.34],C.sky2,idle*.35+fl*tw*.65),.95);}
    if(fl>.01||idle>.31)glowDisc([cx,cy,BZ1+.1],1.0+.5*fl,C.sky2,.10*hl[6]+.42*fl);
    // 6: 답을 쓰는 동안 마름모 테가 퍼집니다
    {const e=seg(S.p6,.83,.96);if(cur===6&&e>0&&e<1)for(let k=0;k<2;k++){const ph=(e*2.2+k*.5)%1;diaRing(null,cx,cy,z+.012,.36+ph*.38,.028,C.sky2,.8*(1-ph)*Math.sin(Math.PI*e));}}}
  // 답 카드
  const an=S.ans;
  if(an.vis){const M=T(tr(an.x,an.y,an.z),ry(an.yaw),rz(an.pitch),rx(an.tilt),sc(an.s,an.s,an.s)),CL=an.cl,h=an.h;
    if(cardItem(M,AW,h,.26,.06,C.white,[.62,.76,.9],.55,CL)){const z=.036;for(let i=0;i<4;i++){const y=h/2-.2-i*.16;if(y<-h/2+.27)break;crect(D,M,-.58,y-.035,[.44,.54,.3,.5][i],y+.035,z,C.ink,.3,CL);}
      crect(D,M,-.58,-h/2+.1,-.2,-h/2+.19,z,C.sky,.85,CL);
      if(an.sled){const SM=an.SM,x0=CL?Math.max(-.5,CL.lim):-.5;if(.5>x0){box(O,SM,x0,.04,-.2,.5,.18,.2,[.1,.22,.36],0,.5);rideShadow(Sh,SM,x0-.2,-.3,.75,.3,road2Y,.38,.25);}}}}
  // 7: 화면에 놓이는 것
  {const v=S.v7,bg=[.05,.165,.285],a=ease(seg(v,0,.45)),b2=ease(seg(v,.3,.75)),c2=ease(seg(v,.55,1)),z=.08;
    const slot=mix3(bg,[.09,.24,.38],1-S.ans.land*.999);if(S.ans.land<1)polyXY(D,M7,chamAt(-.2,1.9,1.36,.56,.22),z,slot,.8);
    for(const x of[-.87,.03]){const tc=mix3(bg,[.62,.85,1],a);polyXY(D,M7,chamAt(x+.41,1.1,.82,.58,.12),z,tc,.8);if(a>.3){const ic=mix3([.62,.85,1],C.ink,seg(a,.3,1));rect(D,M7,x+.1,1.22,x+.42,1.28,z+.004,mix3([.62,.85,1],C.road,seg(a,.3,1)),.7);rect(D,M7,x+.1,1.08,x+.7,1.13,z+.004,ic,.4);rect(D,M7,x+.1,.96,x+.62,1.01,z+.004,ic,.4);rect(D,M7,x+.1,.86,x+.46,.9,z+.004,ic,.4);}}
    {const lc=mix3(bg,C.sky2,b2),x0=-.87,x1=.32,y0=.3,y1=.54,t=.03;rect(D,M7,x0,y0,x1,y0+t,z,lc,.9);rect(D,M7,x0,y1-t,x1,y1,z,lc,.9);rect(D,M7,x0,y0,x0+t,y1,z,lc,.9);rect(D,M7,x1-t,y0,x1,y1,z,lc,.9);rect(D,M7,x0+.12,.395,x0+.72,.445,z,mix3(bg,[.8,.93,1],b2),.9);polyXY(D,M7,[[x1-.26,.36],[x1-.12,.42],[x1-.26,.48]],z,lc,.9);}
    // 7: 답이 화면에 놓일 때 화면이 한 번 밝아지고, 빛 띠가 한 번 지나갑니다
    {const e=seg(S.p7,.80,.96);if(cur===7&&e>0&&e<1)polyXY(A,M7,chamAt(0,1.6,1.92,2.68,.24),.09,[.22,.74,.97,.17*Math.sin(Math.PI*e)],1);
      const sw=seg(v,.25,.85);if(cur===7&&sw>0&&sw<1){const x=lerp(-1.7,.95,sw);let band=[[x-.16,.28],[x+.1,.28],[x+.62,2.92],[x+.36,2.92]];band=clipPoly(clipPoly(band,{ax:0,lim:.94,less:true}),{ax:0,lim:-.94,less:false});if(band.length>2)polyXY(A,M7,band,.095,[.6,.9,1,.17*Math.sin(Math.PI*sw)],1);}}
    S.scrA=P3(M7,.5,1.9,.1);S.scrB=P3(M7,.85,1.1,.1);S.scrC=P3(M7,.32,.42,.1);S.c2=c2;S.b2=b2;S.a2=a;}
  for(const k in GD)GD[k].up(gl.DYNAMIC_DRAW);
}

// ---------------------------------------------------------------- 이름표
const labs=[];
function mkLab(text,cls,steps,anchor,dir,len,when,dimIn){const el=document.createElement('div');el.className='lab'+(cls?' '+cls:'');const sp=document.createElement('span');sp.textContent=text;el.appendChild(sp);const stem=document.createElement('i');stem.className='stem';const dot=document.createElement('i');dot.className='dot';layer.appendChild(stem);layer.appendChild(dot);layer.appendChild(el);
  labs.push({el:el,stem:stem,dot:dot,steps:steps,anchor:anchor,dir:dir,len:len,when:when||null,dimIn:dimIn||[],hot:cls==='hot',w:0,h:0,choice:-1,on:false});}
mkLab('「군대 가면 휴학은 어떻게 해요?」','hot',[1],S=>S.qTop,'u',16,S=>S.q.vis&&S.p1>.5);
mkLab('학생의 화면','',[1],()=>P3(M1,-.2,3.04,0),'u',18);
mkLab('학교 규정 → 조문 찾기','hot',[2],()=>[10.4,ROAD,0],'u',46);
mkLab('내 기록 → 서버가 바로 답','',[2],()=>[9.45,TOP+1.44,3.7],'u',14);
mkLab('식단 → 서버가 바로 답','',[2],()=>[9.45,TOP+1.44,-3.3],'u',14);
// 칩의 글자 다섯 개는 늘 같은 모습입니다. 1: 칩 위에 바로 얹은 글자, 2: 상자 이름표(돌려서 칩이 좁게 보일 때), 0: 숨김(이름표끼리 닿을 만큼 작게 보일 때)
const chipLabs=[];
['군대','휴학','+ 군입대','+ 병역','+ 군복무'].forEach((t,i)=>{mkLab(t,i<2?'word':'syn',[3],S=>{const c=S.chips[i];return[c.x,c.y,c.z+.04];},'c',0,S=>S.chips[i].a>.9);
  const l=labs[labs.length-1];l.chip=true;l.tw=0;l.fb=14;l.fs=14;l.w0=0;l.h0=0;chipLabs.push(l);});
// 돌려주는 값: [모습, 글자 크기]. 글자 크기는 칩이 보이는 높이와 폭에 맞춥니다(12~24px).
function chipMode(){const p=[];let fsW=99,hpx=0;
  for(let i=0;i<5;i++){const o=CHIP[i],x=F3+o[0],y=ROAD+o[2],z=o[1]+.04,c=project([x,y,z]),a=project([x-.55,y,z]),b=project([x+.55,y,z]),L=chipLabs[i];if(!c||!a||!b||!L.tw)return[0,0];p.push(c);fsW=Math.min(fsW,(b.x-a.x-14)*L.fb/L.tw);
    if(!i){const t=project([x,y+.24,z]),u=project([x,y-.24,z]);hpx=t&&u?u.y-t.y:0;}}
  if(fsW>=12)return[1,clamp(Math.floor(Math.min(fsW,hpx*.38)*2)/2,12,24)];
  for(let i=0;i<5;i++)for(let j=i+1;j<5;j++){const A=chipLabs[i],B=chipLabs[j];if(Math.abs(p[i].x-p[j].x)<(A.w0+B.w0)/2+5&&Math.abs(p[i].y-p[j].y)<(A.h0+B.h0)/2+5)return[0,0];}
  return[2,0];}
['학칙','학사운영 규정','장학금 규정'].forEach((t,i)=>mkLab(t,'',[4,5],()=>[CAB[i]-.1,TOP+2.98,CZ-.45],'u',16,null,[5]));
mkLab('점수가 높을수록 많이 열립니다','hot',[4],()=>[CAB[1],TOP+.03,CZ+.1],'d',18,S=>S.bestOn);
mkLab('질문의 낱말','',[4],S=>[S.fx,ROAD+.02,.38],'d',16,S=>S.p4>.1);
mkLab('점수 높은 순 · 최대 다섯 조각','hot',[5],S=>S.cargoTop,'u',20,S=>S.p5>.3);
mkLab('질문','',[5],S=>[S.q.x+QW*S.q.s/2+.02,S.q.y,S.q.z],'r',18,S=>S.q.vis&&S.p5>.3);
mkLab('AI 모델 · 만든 사람의 컴퓨터','hot',[6],()=>[(BX0+BX1)/2,ITOP+.1,BZ1+.02],'d',34);
mkLab('답하는 규칙','',[6],S=>S.rulesTop,'u',14,S=>S.rules.vis&&S.p6<.56);
mkLab('고른 조문 · 질문','',[6],S=>S.cargoTop,'u',18,S=>S.cargoOn&&S.p6>.43&&S.slide<.3);
mkLab('답','',[6],S=>S.ansTop,'u',14,S=>S.p6>=.995);
mkLab('AI가 쉴 때 · 찾은 조문 그대로','',[6],()=>[40.3,ROAD,.26],'d',22);
const edge7=y=>S=>{const a=project(P3(M7,y[0],y[1],.1)),b=project(P3(M7,1.05,y[1],.1));return a&&b?Math.max(12,b.x-a.x+18):30;};
mkLab('답','hot',[7],S=>S.scrA,'r',edge7([.5,1.9]),S=>S.ans.land>=.999);
mkLab('근거 조문','',[7],S=>S.scrB,'r',edge7([.85,1.1]),S=>S.a2>.6);
mkLab('공식 원문 보기','',[7],S=>S.scrC,'r',edge7([.32,.42]),S=>S.b2>.6);
mkLab('짧게 다듬기','',[7],()=>[GX7,TOP+2.33,0],'u',14);
mkLab('학생의 화면','',[7],()=>P3(M7,-.2,3.04,0),'u',18);
function measureLabs(){for(const l of labs){if(l.chip)l.el.style.fontSize='';l.w=l.el.offsetWidth;l.h=l.el.offsetHeight;if(l.chip){const cs=getComputedStyle(l.el.firstChild);l.tw=l.w-2-(parseFloat(cs.paddingLeft)||0)-(parseFloat(cs.paddingRight)||0);l.fb=parseFloat(getComputedStyle(l.el).fontSize)||14;l.fs=l.fb;l.w0=l.w;l.h0=l.h;}}}
const ORD={u:['u','d','r','l'],d:['d','u','r','l'],r:['r','l','u','d'],l:['l','r','u','d']};
function cands(l,S){if(l.dir==='c')return[['c',0]];const o=[],base=typeof l.len==='function'?l.len(S):l.len;for(const d of ORD[l.dir])for(let i=0;i<4;i++)o.push([d,base+i*24]);return o;}
function rectFor(l,c,ax,ay){const w=l.w,h=l.h,d=c[0],len=c[1];let x,y;
  if(d==='c'){x=ax-w/2;y=ay-h/2;}else if(d==='u'){x=ax-w/2;y=ay-len-h;}else if(d==='d'){x=ax-w/2;y=ay+len;}else if(d==='r'){x=ax+len;y=ay-h/2;}else{x=ax-len-w;y=ay-h/2;}
  if(d==='u'||d==='d'){const nx=clamp(x,8,W-8-w);if(ax<nx+10||ax>nx+w-10)return null;x=nx;}else if(x<8||x+w>W-8)return null;
  if(y<8||y+h>H-8)return null;return{x:Math.round(x),y:Math.round(y),w:w,h:h};}
function hit(a,b,m){return a.x<b.x+b.w+m&&b.x<a.x+a.w+m&&a.y<b.y+b.h+m&&b.y<a.y+a.h+m;}
function project(p){const x=VP[0]*p[0]+VP[4]*p[1]+VP[8]*p[2]+VP[12],y=VP[1]*p[0]+VP[5]*p[1]+VP[9]*p[2]+VP[13],w=VP[3]*p[0]+VP[7]*p[1]+VP[11]*p[2]+VP[15];if(w<=.01)return null;return{x:(x/w*.5+.5)*W,y:(1-(y/w*.5+.5))*H};}
function placeLabs(S){const placed=[],active=!tween&&!riding(),far=.92*fitHalf/(cam.R*cam.zoom)<(portrait?24:40),cmv=active&&cur===3&&!far?chipMode():[0,0],cm=cmv[0];
  if(cm)for(const l of chipLabs){const fs=cm===1?cmv[1]:l.fb;if(l.fs!==fs){l.fs=fs;l.el.style.fontSize=fs===l.fb?'':fs+'px';l.w=l.el.offsetWidth;l.h=l.el.offsetHeight;}}
  for(const l of labs){let r=null,ax=0,ay=0,cd=null;
    if(active&&l.steps.indexOf(cur)>=0&&(!far||l.hot)&&(!l.when||l.when(S))&&(!l.chip||cm>0)){const pr=project(l.anchor(S));
      if(pr&&pr.x>4&&pr.x<W-4&&pr.y>4&&pr.y<H-4&&!ui.some(u=>pr.x>u.x&&pr.x<u.x+u.w&&pr.y>u.y&&pr.y<u.y+u.h)){ax=pr.x;ay=pr.y;const cs=cands(l,S),order=[];if(l.choice>=0&&l.choice<cs.length)order.push(l.choice);for(let i=0;i<cs.length;i++)if(i!==l.choice)order.push(i);
        for(const i of order){const rr=rectFor(l,cs[i],ax,ay);if(!rr)continue;if(ui.some(u=>hit(rr,u,8))||placed.some(p=>hit(rr,p,cs[i][0]==='c'?3:5)))continue;r=rr;cd=cs[i];l.choice=i;break;}}}
    if(r){placed.push(r);l.el.style.transform='translate('+r.x+'px,'+r.y+'px)';const dim=l.dimIn.indexOf(cur)>=0;if(!l.on){l.on=true;l.el.classList.add('on');}l.el.classList.toggle('dim',dim);if(l.chip)l.el.classList.toggle('box',cm===2);
      if(cd[0]==='c'){l.stem.classList.remove('on');l.dot.classList.remove('on');}
      else{let sx,sy,sw=1,sh=1;if(cd[0]==='u'){sx=ax-.5;sy=r.y+r.h;sh=Math.max(0,ay-sy);}else if(cd[0]==='d'){sx=ax-.5;sy=ay;sh=Math.max(0,r.y-ay);}else if(cd[0]==='r'){sx=ax;sy=ay-.5;sw=Math.max(0,r.x-ax);}else{sx=r.x+r.w;sy=ay-.5;sw=Math.max(0,ax-sx);}
        l.stem.style.transform='translate('+sx.toFixed(1)+'px,'+sy.toFixed(1)+'px) scale('+sw.toFixed(1)+','+sh.toFixed(1)+')';l.dot.style.transform='translate('+ax.toFixed(1)+'px,'+ay.toFixed(1)+'px) rotate(45deg)';l.stem.classList.add('on');l.dot.classList.add('on');}}
    else if(l.on){l.on=false;l.choice=-1;l.el.classList.remove('on');l.stem.classList.remove('on');l.dot.classList.remove('on');}
    else l.choice=-1;}}

// ---------------------------------------------------------------- 화면 짜임
function fitCard(){cardIn.style.minHeight='';const g=card.cloneNode(true);g.removeAttribute('id');g.removeAttribute('aria-live');g.classList.add('ghost');g.style.width=card.offsetWidth+'px';dock.appendChild(g);const nm=g.querySelector('.cname'),bd=g.querySelector('.card-body'),tg=g.querySelector('.rtag'),inn=g.querySelector('.card-in');inn.removeAttribute('id');inn.style.minHeight='';let mx=0;
  for(let i=0;i<7;i++){nm.textContent=NAMES[i];bd.textContent=BODY[i];tg.textContent=TAG[i];tg.hidden=!TAG[i];mx=Math.max(mx,inn.offsetHeight);}dock.removeChild(g);cardIn.style.minHeight=mx+'px';}
function layout(){W=stage.clientWidth||1;H=stage.clientHeight||1;portrait=W<900;dpr=Math.min(window.devicePixelRatio||1,2);
  const cw=Math.max(1,Math.round(W*dpr)),ch=Math.max(1,Math.round(H*dpr));if(canvas.width!==cw||canvas.height!==ch){canvas.width=cw;canvas.height=ch;}
  fitCard();measureLabs();measureUI();}
function measureUI(){const sr=stage.getBoundingClientRect(),R=el=>{const r=el.getBoundingClientRect();return{x:r.left-sr.left,y:r.top-sr.top,w:r.width,h:r.height};};
  const rh=R(portrait?head:hbox),rc=R(card),rb=R(bar);ui=[rh,rc,rb,R(tryEl)];
  let y0,y1;if(portrait){y0=rh.y+rh.h+4;y1=rc.y-4;ctrX=W/2;ctrY=(y0+y1)/2;}else{y0=20;y1=rb.y-12;ctrX=W*.47;ctrY=(y0+y1)/2;}
  fitHalf=Math.max(70,Math.min(W/2,(y1-y0)/2));}
function updateUI(){cells.forEach((b,i)=>{if(i+1===cur)b.setAttribute('aria-current','step');else b.removeAttribute('aria-current');b.classList.toggle('done',i+1<cur);});
  cNum.textContent=cur;cName.textContent=NAMES[cur-1];cBody.textContent=BODY[cur-1];cTag.textContent=TAG[cur-1];cTag.hidden=!TAG[cur-1];
  bPrev.disabled=cur===1;bNext.disabled=cur===7;$('emFind').classList.toggle('on',cur>=3&&cur<=5);$('emAdd').classList.toggle('on',cur===6);$('emWrite').classList.toggle('on',cur===6);
  if(shown!==cur){shown=cur;progShown=-1;cells[cur-1].style.setProperty('--p',0);if(!reduce){card.classList.remove('swap');void card.offsetWidth;card.classList.add('swap');}}
  if(W>1)measureUI();}
// 지금 걸음의 움직임이 얼마나 지났는지를 걸음 칸의 윗줄에 알립니다
function setProg(){const v=Math.round((phase==='wait'?0:tt)*200)/200;if(v!==progShown){progShown=v;cells[cur-1].style.setProperty('--p',v);}}

// ---------------------------------------------------------------- 그리기
function render(){
  const f=(H/2)/Math.tan(FOV/2),dist=cam.R*f/(.92*fitHalf)*cam.zoom;
  const yaw=cam.yaw+((touched||reduce||tween)?0:swayOff()),cp=Math.cos(cam.pitch);
  EYE=[cam.tx+dist*Math.sin(yaw)*cp,cam.ty+dist*Math.sin(cam.pitch),cam.tz+dist*Math.cos(yaw)*cp];
  const V=look(EYE,[cam.tx,cam.ty,cam.tz]),Pm=persp(FOV,W/H,Math.max(.4,dist*.05),dist+260);
  Pm[8]=-(ctrX-W/2)/(W/2);Pm[9]=(ctrY-H/2)/(H/2);
  VP=mul(Pm,V);CR=[V[0],V[4],V[8]];CU=[V[1],V[5],V[9]];
  const S=compute();buildDyn(S);
  gl.viewport(0,0,canvas.width,canvas.height);gl.clearColor(C.bg[0],C.bg[1],C.bg[2],1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
  gl.uniformMatrix4fv(U.uVP,false,new Float32Array(VP));gl.uniform3f(U.uEye,EYE[0],EYE[1],EYE[2]);
  const ll=Math.hypot(-.42,.82,.5);gl.uniform3f(U.uL,-.42/ll,.82/ll,.5/ll);gl.uniform3f(U.uBg,C.bg[0],C.bg[1],C.bg[2]);
  const fa=c01((15-cam.R)/6)*.62*c01(1.8-cam.zoom);
  gl.uniform4f(U.uFoc,cam.tx,cam.ty,cam.tz,cam.R*1.05+1.2);gl.uniform3f(U.uFog,dist+cam.R*1.3,dist+cam.R*1.3+75,fa);
  gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);gl.disable(gl.CULL_FACE);
  gl.disable(gl.BLEND);gl.depthMask(true);gl.disable(gl.POLYGON_OFFSET_FILL);gl.uniform1f(U.uMode,0);GS.O.draw();GD.O.draw();
  gl.enable(gl.POLYGON_OFFSET_FILL);gl.polygonOffset(-1,-2);GS.D.draw();GD.D.draw();
  gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);gl.depthMask(false);gl.uniform1f(U.uMode,1);gl.polygonOffset(-2,-4);GS.S.draw();GD.S.draw();
  gl.disable(gl.POLYGON_OFFSET_FILL);GS.T.draw();GD.T.draw();
  gl.blendFunc(gl.ONE,gl.ONE);gl.uniform1f(U.uMode,2);GS.A.draw();GD.A.draw();
  gl.depthMask(true);gl.disable(gl.BLEND);
  placeLabs(S);
}
let raf=0,last=0,lost=false;
function kick(){if(!raf&&!document.hidden&&!lost)raf=requestAnimationFrame(frame);}
function frame(now){raf=0;if(document.hidden||lost)return;let dt=last?Math.min(100,now-last):16;if(dt<0)dt=16;last=now;timeMs+=dt;
  if(tween){tween.t+=dt/tween.dur;const u=ease(tween.t),a=tween.from,b=tween.to;for(const k in b)cam[k]=lerp(a[k],b[k],u);if(tween.t>=1){const th=tween.then;tween=null;if(th)th();}}
  else if(phase==='anim'){tt+=dt/STEP_MS[cur];if(tt>=1){tt=1;phase='idle';justDone=true;}}
  if(follow&&!tween&&RIDE[cur]){const f=followCam(cur,tt);cam.tx=f.tx;cam.ty=f.ty;cam.tz=f.tz;cam.R=f.R;if(!freeLook){cam.yaw=f.yaw;cam.pitch=f.pitch;}}
  setProg();
  const sway=!touched&&!reduce&&!tween&&phase==='idle';if(sway)swayPh+=dt*.00022;
  let moving=false;for(let i=1;i<=7;i++){const g=i===cur?1:0;if(reduce)hl[i]=g;else if(Math.abs(hl[i]-g)>.004){hl[i]+=(g-hl[i])*Math.min(1,dt*.006);moving=true;}else hl[i]=g;}
  render();
  if(!api.ready)api.ready=true;
  if(justDone&&phase==='idle'&&!tween){justDone=false;const r=resolvers.splice(0);r.forEach(fn=>fn(cur));if(!auto&&cur<7){bNext.classList.remove('ready');void bNext.offsetWidth;bNext.classList.add('ready');}if(auto){clearTimeout(autoTimer);autoTimer=setTimeout(autoNext,reduce?2600:1500);}}
  if(tween||phase==='anim'||sway||moving||dragging)kick();else last=0;
}
function startTween(to,dur,then){const from={};for(const k in to)from[k]=cam[k];tween={from:from,to:to,t:0,dur:dur,then:then};}
function go(n){n=clamp(Math.round(+n)||1,1,7);clearTimeout(autoTimer);const old=resolvers.splice(0);old.forEach(fn=>fn(cur));
  cur=n;follow=false;freeLook=false;bNext.classList.remove('ready');updateUI();const ride=!reduce&&RIDE[n]?followCam(n,0):null,p=ride||poseFor(n);
  if(!touched&&!reduce){cam.yaw+=swayOff();}swayPh=0;
  if(reduce){for(const k in p)cam[k]=p[k];tween=null;tt=1;phase='idle';justDone=true;}
  else{tt=0;phase='wait';const d=Math.hypot(p.tx-cam.tx,p.tz-cam.tz),near=d<.6&&Math.abs(p.yaw-cam.yaw)<.25&&Math.abs(p.R-cam.R)<.8&&Math.abs(cam.zoom-1)<.05;
    startTween(p,near?340:clamp(760+d*34,900,1700),()=>{phase='anim';follow=!!ride;});}
  const pr=new Promise(res=>resolvers.push(res));kick();return pr;}
// 시험용: n번 걸음의 움직임을 t(0~1) 지점에서 멈춰 보여 줍니다
function seek(n,t){n=clamp(Math.round(+n)||1,1,7);clearTimeout(autoTimer);const old=resolvers.splice(0);old.forEach(fn=>fn(cur));cur=n;follow=false;freeLook=false;bNext.classList.remove('ready');updateUI();tt=c01(+t);const p=RIDE[n]?followCam(n,tt):poseFor(n);for(const k in p)cam[k]=p[k];tween=null;swayPh=0;touched=true;phase='idle';justDone=false;for(let i=1;i<=7;i++)hl[i]=i===cur?1:0;kick();
  return new Promise(res=>requestAnimationFrame(()=>requestAnimationFrame(()=>res(cur))));}
function autoNext(){if(!auto)return;if(cur>=7){setAuto(false);return;}go(cur+1);}
function setAuto(on){auto=on;bAuto.setAttribute('aria-pressed',on?'true':'false');bAuto.textContent=on?'재생 멈춤':'자동 재생';clearTimeout(autoTimer);
  if(on){if(cur>=7)go(1);else if(phase==='idle'&&!tween)autoTimer=setTimeout(autoNext,600);}}
function home(){follow=false;const p=poseFor(0);if(!touched&&!reduce)cam.yaw+=swayOff();swayPh=0;touched=false;
  if(reduce){for(const k in p)cam[k]=p[k];tween=null;if(phase==='wait'){phase='idle';tt=1;justDone=true;}}
  else{const keep=phase==='wait';startTween(p,1300,keep?()=>{phase='anim';}:null);}kick();}

// ---------------------------------------------------------------- 조작
let dragging=false;const pts=new Map();let pinch=0;
function touch(){if(!touched){cam.yaw+=reduce?0:swayOff();touched=true;}if(tween){const th=tween.then;tween=null;if(th)th();follow=false;}else if(follow&&phase==='idle')freeLook=true;}
canvas.addEventListener('pointerdown',e=>{if(e.pointerType==='mouse'&&e.button!==0)return;try{canvas.setPointerCapture(e.pointerId);}catch(_){}pts.set(e.pointerId,{x:e.clientX,y:e.clientY,sx:e.clientX,sy:e.clientY});touch();dragging=true;canvas.classList.add('drag');
  if(pts.size===2){const a=[...pts.values()];pinch=Math.hypot(a[0].x-a[1].x,a[0].y-a[1].y);}kick();e.preventDefault();});
canvas.addEventListener('pointermove',e=>{const p=pts.get(e.pointerId);if(!p)return;const dx=e.clientX-p.x,dy=e.clientY-p.y;p.x=e.clientX;p.y=e.clientY;
  if(pts.size===1){if(follow&&!tween&&!freeLook&&Math.hypot(p.x-p.sx,p.y-p.sy)>4)freeLook=true;cam.yaw-=dx*.005;cam.pitch=clamp(cam.pitch+dy*.0045,rad(10),rad(80));}
  else if(pts.size===2){const a=[...pts.values()],d=Math.hypot(a[0].x-a[1].x,a[0].y-a[1].y);if(pinch>0&&d>0)cam.zoom=clamp(cam.zoom*pinch/d,.4,2.2);pinch=d;}kick();});
const up=e=>{pts.delete(e.pointerId);if(pts.size===2){const a=[...pts.values()];pinch=Math.hypot(a[0].x-a[1].x,a[0].y-a[1].y);}else pinch=0;for(const q of pts.values()){q.sx=q.x;q.sy=q.y;}if(!pts.size){dragging=false;canvas.classList.remove('drag');}};
canvas.addEventListener('pointerup',up);canvas.addEventListener('pointercancel',up);canvas.addEventListener('lostpointercapture',up);
canvas.addEventListener('wheel',e=>{e.preventDefault();touch();const dy=e.deltaMode===1?e.deltaY*32:e.deltaY;cam.zoom=clamp(cam.zoom*Math.exp(dy*.0013),.4,2.2);kick();},{passive:false});
canvas.addEventListener('contextmenu',e=>e.preventDefault());
cells.forEach(b=>b.addEventListener('click',()=>go(+b.dataset.n)));
bPrev.addEventListener('click',()=>{if(cur>1)go(cur-1);});bNext.addEventListener('click',()=>{if(cur<7)go(cur+1);});
bAuto.addEventListener('click',()=>setAuto(!auto));bHome.addEventListener('click',home);
window.addEventListener('keydown',e=>{if(e.altKey||e.ctrlKey||e.metaKey)return;const tg=e.target&&e.target.tagName;
  if(e.key==='ArrowRight'){if(cur<7)go(cur+1);e.preventDefault();}else if(e.key==='ArrowLeft'){if(cur>1)go(cur-1);e.preventDefault();}
  else if(e.key===' '||e.code==='Space'){if(tg==='BUTTON')return;setAuto(!auto);e.preventDefault();}});
document.addEventListener('visibilitychange',()=>{if(document.hidden){if(raf){cancelAnimationFrame(raf);raf=0;}last=0;}else kick();});
let rsz=0;window.addEventListener('resize',()=>{layout();kick();clearTimeout(rsz);rsz=setTimeout(()=>{layout();kick();},160);});
if(mq){const on=()=>{reduce=mq.matches;if(reduce&&(tween||phase!=='idle')){const p=poseFor(cur);if(tween||follow){for(const k in p)cam[k]=p[k];tween=null;}follow=false;tt=1;phase='idle';justDone=true;}kick();};if(mq.addEventListener)mq.addEventListener('change',on);else if(mq.addListener)mq.addListener(on);}
canvas.addEventListener('webglcontextlost',e=>{e.preventDefault();lost=true;if(raf){cancelAnimationFrame(raf);raf=0;}stage.classList.add('nogl');});
canvas.addEventListener('webglcontextrestored',()=>{window.location.reload();});

// ---------------------------------------------------------------- 시작
const api={go:go,seek:seek,ready:false,webgl:true};Object.defineProperty(api,'step',{get:()=>cur,enumerable:true});window.__rag=api;
buildStatic();layout();updateUI();
{const p=poseFor(0);for(const k in p)cam[k]=p[k];}
if(reduce){const p=poseFor(1);for(const k in p)cam[k]=p[k];tt=1;phase='idle';}
else{tt=0;phase='wait';setTimeout(()=>{if(phase!=='wait'||tween||cur!==1)return;if(touched){phase='anim';kick();}else go(1);},1700);}
if(document.fonts&&document.fonts.ready)document.fonts.ready.then(()=>{layout();kick();});
kick();
})();
