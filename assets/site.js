/* TuGame landing page: ภาษา, รุ่นล่าสุดจาก version.json, ฉากเปิดตู้ตามการเลื่อน, คลิปวนเมื่อเห็นบนจอ ไม่มีการเรียกเว็บอื่น */
(function(){'use strict';
var D=document,R=D.documentElement,$=function(s,p){return(p||D).querySelector(s)},$$=function(s,p){return[].slice.call((p||D).querySelectorAll(s))};
var calm=matchMedia('(prefers-reduced-motion: reduce)'),net=navigator.connection||{},thrifty=!!net.saveData||/2g/.test(net.effectiveType||'');
var clamp=function(x,a,b){return Math.max(a,Math.min(b,x))},mix=function(a,b,t){return a+(b-a)*t},ease=function(x,a,b){x=clamp((x-a)/(b-a),0,1);return x*x*(3-2*x)};

/* ---------- ภาษา ---------- */
var TITLE={th:D.title,en:'TuGame: retro games and ported games on one shelf, for Android'};
var DESC={th:$('meta[name=description]').content,en:'A free Android app that turns your device into a game cabinet. Retro games and ported games share one shelf. Plays 20 systems inside the app, with 1,423 free games to download.'};
var ATTR=['alt','aria-label'];
ATTR.forEach(function(a){$$('[data-en-'+a+']').forEach(function(e){e.setAttribute('data-th-'+a,e.getAttribute(a))})});
var lang=R.getAttribute('data-lang')==='en'?'en':'th';
function setLang(l,keep){lang=l;R.lang=l;R.setAttribute('data-lang',l);D.title=TITLE[l];$('meta[name=description]').content=DESC[l];
  ATTR.forEach(function(a){$$('[data-en-'+a+']').forEach(function(e){e.setAttribute(a,e.getAttribute('data-'+l+'-'+a))})});
  $$('.lang a').forEach(function(a){a.getAttribute('data-set')===l?a.setAttribute('aria-current','true'):a.removeAttribute('aria-current')});
  if(keep)try{localStorage.setItem('tugame-lang',l)}catch(e){}
  showVersion()}
$$('.lang a').forEach(function(a){a.addEventListener('click',function(e){e.preventDefault();setLang(a.getAttribute('data-set'),true);layout&&layout()})});

/* ---------- รุ่นล่าสุด ---------- */
var V=null,HOME='https://github.com/astronien/TuGame/';
function esc(e,s){e.textContent=s}
function showVersion(){if(!V)return;var d=new Date(V.date+'T00:00:00'),day='';try{day=new Intl.DateTimeFormat(lang==='th'?'th-TH':'en-GB',{day:'numeric',month:'short',year:'numeric'}).format(d)}catch(e){day=V.date}
  var mb=Math.round(V.size/1e6)+' MB';$$('.ver').forEach(function(e){esc(e,lang==='th'?'รุ่น '+V.versionName+' ขนาด '+mb+' วันที่ '+day:'Version '+V.versionName+', '+mb+', '+day)});
  esc($('.sha-ver'),'(TuGame '+V.versionName+')')}
function good(v){return v&&!v.sample&&/^[\w.\-]+$/.test(v.versionName||'')&&typeof v.apkUrl==='string'&&v.apkUrl.toLowerCase().indexOf(HOME.toLowerCase())===0&&v.size>1e6&&/^\d{4}-\d\d-\d\d$/.test(v.date||'')}
if(window.fetch&&location.protocol!=='file:')fetch('version.json',{cache:'no-cache'}).then(function(r){if(!r.ok)throw 0;return r.json()}).then(function(v){if(!good(v))return;V=v;
  $$('a.dl').forEach(function(a){a.href=v.apkUrl});
  if(/^[0-9a-f]{64}$/i.test(v.sha256||'')&&!/^0+$/.test(v.sha256)){v.sha256=v.sha256.toLowerCase();esc($('#sha'),v.sha256);if(navigator.clipboard)$('.copy-sha').hidden=false;if(window.crypto&&crypto.subtle&&window.Blob&&Blob.prototype.arrayBuffer)$('.check').hidden=false}
  showVersion()}).catch(function(){});
$('.copy-sha').addEventListener('click',function(){var b=this;navigator.clipboard.writeText(V.sha256).then(function(){var k=$$('span',b).map(function(s){return s.textContent});$$('span',b).forEach(function(s){esc(s,s.lang==='th'?'คัดลอกแล้ว':'Copied')});setTimeout(function(){$$('span',b).forEach(function(s,i){esc(s,k[i])})},1600)})});
$('.check input').addEventListener('change',function(){var f=this.files[0],o=$('.result');if(!f||!V)return;var t=function(a,b){return lang==='th'?a:b};o.className='result';esc(o,t('กำลังตรวจ','Checking'));
  f.arrayBuffer().then(function(b){return crypto.subtle.digest('SHA-256',b)}).then(function(h){var s=[].map.call(new Uint8Array(h),function(x){return('0'+x.toString(16)).slice(-2)}).join('');var ok=s===V.sha256;o.className='result '+(ok?'ok':'bad');
    esc(o,ok?t('ตรงกัน ไฟล์ครบและเป็นรุ่น '+V.versionName,'It matches. The file is complete and is version '+V.versionName+'.'):t('ไม่ตรงกับรุ่น '+V.versionName+' ลบไฟล์นี้แล้วโหลดใหม่จากหน้านี้','It does not match version '+V.versionName+'. Delete this file and download it again from this page.'))}).catch(function(){o.className='result bad';esc(o,t('อ่านไฟล์ไม่ได้ ลองตรวจบนคอมพิวเตอร์แทน','The file could not be read. Try checking it on a computer.'))})});

/* ---------- วิดีโอเปิดตัว ---------- */
(function(){var v=$('.film video'),k=$('.knob');v.controls=false;k.hidden=false;
  k.addEventListener('click',function(){k.hidden=true;v.controls=true;v.classList.add('on');if(lang==='en'&&v.textTracks[0])v.textTracks[0].mode='showing';v.play().catch(function(){});v.focus()});
  v.addEventListener('ended',function(){v.classList.remove('on');v.controls=false;v.load();k.hidden=false})})();

/* ---------- คลิปวน ---------- */
(function(){var L=$$('video.loop'),narrow=matchMedia('(max-width:700px)').matches;
  L.forEach(function(v){if(narrow){v.poster=v.getAttribute('data-poster-p');v.removeAttribute('width');v.removeAttribute('height')}});
  function src(v){if(!v.src)v.src=v.getAttribute(narrow?'data-src-p':'data-src')}
  if(!('IntersectionObserver'in window)||calm.matches||thrifty){L.forEach(function(v){v.controls=true;src(v)});return}
  var near=new IntersectionObserver(function(E){E.forEach(function(e){if(e.isIntersecting){src(e.target);e.target.preload='auto';near.unobserve(e.target)}})},{rootMargin:'500px 0px'});
  var see=new IntersectionObserver(function(E){E.forEach(function(e){if(e.isIntersecting){src(e.target);var p=e.target.play();p&&p.catch(function(){e.target.controls=true})}else e.target.pause()})},{threshold:.3});
  L.forEach(function(v){near.observe(v);see.observe(v)})})();

/* ---------- เทียบภาษา ---------- */
(function(){var c=$('.compare'),i=$('input',c);i.addEventListener('input',function(){c.style.setProperty('--x',i.value+'%')})})();

/* ---------- ฉาก: เปิดตู้ เลือกตลับ เสียบเครื่อง เข้าจอ ---------- */
var layout=null;
(function(){var stage=$('.stage'),scene=$('.scene'),beats=$('.beats'),cv=$('canvas',stage),c=cv.getContext&&cv.getContext('2d');
  if(!c||calm.matches||thrifty||(navigator.deviceMemory&&navigator.deviceMemory<2)||!window.createImageBitmap)return;
  var N=90,FX=[.4,.4,.4,.4,.4,.4,.4,.4,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5,.5],SOFT=[52,54,56,58,60,62,64,66,68,70,72,74,76,78]; /* FX = จุดสนใจแนวนอนของภาพแนวตั้ง, SOFT = เฟรมที่คำนวณแทรก ไม่หยุดค้างที่เฟรมนี้ */
  var KEY=[[0,0],[0.13,0],[0.21,4],[0.25,6],[0.36,14],[0.4,17],[0.47,26],[0.58,46],[0.63,50],[0.72,60],[0.93,88],[1,89]],SAY=[[0.13,0.3],[0.45,0.59],[0.63,0.75],[0.87,1.01]];
  R.classList.add('scrub');stage.appendChild(beats);var li=$$('li',beats);
  var W,H,dpr,tall,set,img,bmp,want=0,cur=-1,shown=-1,last=0,raf=0,P=0,top=0,run=1,started=false,heavy=0,moved=0;
  function start(){if(started)return;started=true;load()}
  function snap(f){var r=Math.round(f);while(SOFT.indexOf(r)>=0&&r<N-1)r++;return r}
  function load(){img=[];bmp={};var my=set,order=[],seen={};[0,8,4,2,1].forEach(function(st,j){for(var i=0;i<N;i+=st||N)if(!seen[i]){seen[i]=1;order.push(i)}});
    var live=0;(function next(){while(live<4&&order.length){live++;(function(i){var m=new Image();m.onload=m.onerror=function(){live--;if(my!==set)return;if(m.naturalWidth){img[i]=m;kick()}next()};m.src='assets/scene/'+my+'/'+('0'+i).slice(-2)+'.webp'})(order.shift())}})()}
  function get(i){if(i<0||i>=N||bmp[i]||!img||!img[i])return;bmp[i]='wait';var my=set;createImageBitmap(img[i]).then(function(b){if(my!==set||bmp[i]!=='wait'){b.close();return}bmp[i]=b;kick()},function(){bmp[i]=null})}
  function isB(b){return b&&b!=='wait'}
  function near(i){for(var k=0;k<N;k++){if(isB(bmp[i-k]))return i-k;if(isB(bmp[i+k]))return i+k}return-1}
  function place(b,i){var s,h,w,x;if(tall){h=H*mix(.77,1,ease(P,.80,.93));s=Math.max(h/b.height,W/b.width);h=b.height*s;w=b.width*s;x=clamp(W/2-FX[i]*w,W-w,0);c.drawImage(b,x,0,w,h);return h}
    s=Math.max(W/b.width,H/b.height);w=b.width*s;h=b.height*s;c.drawImage(b,(W-w)*mix(.08,.5,ease(i,7,17)),(H-h)/2,w,h);return H}
  function draw(){if(!bmp)return;var a=Math.floor(cur),t=cur-a,i=isB(bmp[a])?a:near(a);if(i<0)return;var key=i+'|'+(heavy>6?0:t.toFixed(2))+'|'+(tall?P.toFixed(3):'')+isB(bmp[a+1]);if(key===shown)return;shown=key;
    var q=performance.now();c.globalAlpha=1;var h=place(bmp[i],i);if(i===a&&t>.04&&heavy<=6&&isB(bmp[a+1])){c.globalAlpha=t;place(bmp[a+1],a+1);c.globalAlpha=1}
    if(tall&&h<H-1){var g=c.createLinearGradient(0,h*.74,0,h);g.addColorStop(0,'rgba(23,10,7,0)');g.addColorStop(1,'#170a07');c.fillStyle=g;c.fillRect(0,h*.74,W,h*.26+1);c.fillStyle='#170a07';c.fillRect(0,h,W,H-h)}
    if(performance.now()-q>24)heavy++}
  function frameAt(p){for(var k=1;k<KEY.length;k++)if(p<=KEY[k][0])return mix(KEY[k-1][1],KEY[k][1],(p-KEY[k-1][0])/(KEY[k][0]-KEY[k-1][0]));return N-1}
  function tick(now){raf=0;var dt=Math.min(60,now-last);last=now;P=clamp((scrollY-top)/run,0,1);var rest=now-moved>150;want=frameAt(P);if(rest)want=snap(want);
    var o=ease(P,.015,.15);stage.style.setProperty('--o',o.toFixed(4));stage.style.setProperty('--f',ease(P,.06,.17).toFixed(4));stage.classList.toggle('open',o>=1);
    stage.style.setProperty('--l',(isB(bmp&&bmp[near(Math.round(cur))])?1-ease(P,.03,.11):1).toFixed(3));
    li.forEach(function(e,i){e.classList.toggle('on',P>=SAY[i][0]&&P<=SAY[i][1])});
    if(cur<0)cur=want;var d=want-cur;if(rest&&Math.abs(d)<.03){cur=want;d=0}
    cur+=d*(1-Math.exp(-dt/85));cur=clamp(cur,0,N-1);
    if(started){var m=Math.round(cur),dir=d<0?-1:1;for(var k=0;k<=5;k++){get(m+k*dir);if(k<3)get(m-k*dir)}for(var j in bmp)if(Math.abs(j-m)>9){isB(bmp[j])&&bmp[j].close();delete bmp[j]}draw()}
    if(!rest||Math.abs(want-cur)>.001)kick()}
  function kick(){if(!raf)raf=requestAnimationFrame(tick)}
  layout=function(){W=stage.clientWidth;H=stage.clientHeight;tall=W/H<.95;dpr=Math.min(window.devicePixelRatio||1,2,(tall?1100:1920)/W);cv.width=Math.round(W*dpr);cv.height=Math.round(H*dpr);c.setTransform(dpr,0,0,dpr,0,0);c.imageSmoothingQuality='high';shown=-1;
    top=scene.offsetTop;run=scene.offsetHeight-H;var s=tall?'p':'w';if(s!==set){set=s;if(started)load()}kick()};
  var w0=0;addEventListener('resize',function(){if(innerWidth===w0&&Math.abs(stage.clientHeight-H)<2)return;w0=innerWidth;layout()});addEventListener('scroll',function(){moved=performance.now();start();kick()},{passive:true});
  layout();if(scrollY>10)start();
  addEventListener('load',function(){layout();setTimeout(start,600)})})();
setLang(lang,false);
})();
