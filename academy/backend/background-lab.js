(() => {
'use strict';
const $=id=>document.getElementById(id);
const source=$('source'),result=$('result'), photo=$('photo'), status=$('status'), progress=$('progress');
const run=$('run'), save=$('save'), cancel=$('cancel'), consent=$('consent'), device=$('device');
const allowed=new Set(['image/jpeg','image/png','image/webp']);
let worker=null,workerURL=null,timer=null,ready=false,busy=false,decoding=false,hasResult=false,epoch=0;
function note(message){status.textContent=message;}
function controls(){
 run.disabled=busy||decoding||!ready||!consent.checked||!('Worker' in window)||typeof WebAssembly==='undefined';
 cancel.disabled=!busy; save.disabled=busy||!hasResult; photo.disabled=busy||decoding; $('sample').disabled=busy||decoding;
 device.disabled=busy; consent.disabled=busy;
}
function clearResult(){result.width=result.height=1;hasResult=false;}
function stop(){if(worker){worker.terminate();worker=null;}if(workerURL){URL.revokeObjectURL(workerURL);workerURL=null;}clearTimeout(timer);timer=null;busy=false;progress.hidden=true;controls();}
function setReady(){ready=true;clearResult();note('Изображение готово. Подтверди загрузку модели и нажми «Удалить фон».');controls();}
photo.addEventListener('change',async()=>{
 const file=photo.files&&photo.files[0];if(!file)return;
 stop();ready=false;source.width=source.height=1;clearResult();decoding=true;const ticket=++epoch;controls();
 let url,image;
 try{
  if(!allowed.has(file.type)||file.size<1||file.size>12*1024*1024)throw Error('Выбери JPG, PNG или WebP не более 12 МБ.');
  url=URL.createObjectURL(file);image=new Image();
  await new Promise((resolve,reject)=>{image.onload=resolve;image.onerror=()=>reject(Error('Не удалось прочитать изображение.'));image.src=url;});
  if(ticket!==epoch)return;
  const w=image.naturalWidth,h=image.naturalHeight;
  if(!w||!h||w*h>24e6||Math.max(w,h)>10000)throw Error('Изображение слишком большое (до 24 Мп).');
  const scale=Math.min(1,1600/Math.max(w,h));source.width=Math.max(1,Math.round(w*scale));source.height=Math.max(1,Math.round(h*scale));
  source.getContext('2d').drawImage(image,0,0,source.width,source.height);
  setReady();
 }catch(e){if(ticket===epoch)note(e.message||'Не удалось открыть фото.');}
 finally{if(url)URL.revokeObjectURL(url);if(ticket===epoch){decoding=false;controls();}}
});
$('sample').addEventListener('click',()=>{
 ++epoch;stop();photo.value='';source.width=640;source.height=480;const c=source.getContext('2d');
 c.fillStyle='#ded9cc';c.fillRect(0,0,640,480);c.fillStyle='#a5a299';c.fillRect(0,340,640,140);
 c.fillStyle='#8c8a83';c.beginPath();c.ellipse(335,361,140,15,0,0,Math.PI*2);c.fill();
 c.fillStyle='#ad313a';c.fillRect(205,176,230,174);c.strokeStyle='#ad313a';c.lineWidth=28;c.beginPath();c.arc(430,244,56,-Math.PI/2,Math.PI/2);c.stroke();
 c.fillStyle='#f6d2b1';c.beginPath();c.ellipse(320,176,115,22,0,0,Math.PI*2);c.fill();c.fillStyle='#48281c';c.beginPath();c.ellipse(320,175,101,15,0,0,Math.PI*2);c.fill();
 setReady();
});
consent.addEventListener('change',controls);
if(!navigator.gpu)device.querySelector('[value=webgpu]').disabled=true;
function fail(message){stop();clearResult();controls();note(message);}
run.addEventListener('click',()=>{
 if(run.disabled)return; stop();clearResult();busy=true;controls();
 progress.hidden=false;progress.removeAttribute('value');
 note('Загрузка AI-модели. Это может занять несколько минут…');
 try{
  const {width:w,height:h}=source;
  const pixels=source.getContext('2d').getImageData(0,0,w,h).data;
  const workerSource=JSON.parse($('background-worker-source').textContent);
  workerURL=URL.createObjectURL(new Blob([workerSource],{type:'text/javascript'}));
  const current=new Worker(workerURL);worker=current;
  timer=setTimeout(()=>{if(worker===current)fail('Обработка не завершилась за 10 минут. Попробуй компьютер с большей памятью или WebGPU.');},10*60*1000);
  current.onmessage=async({data})=>{
   if(worker!==current)return;
   if(data.type==='verify-model'){
    try{
     if(!(data.bytes instanceof ArrayBuffer)||data.bytes.byteLength!==4574861||!crypto.subtle)throw Error('model verification unavailable');
     const digest=await crypto.subtle.digest('SHA-256',data.bytes);
     if(Array.from(new Uint8Array(digest),x=>x.toString(16).padStart(2,'0')).join('')!=='309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8')throw Error('model integrity');
     if(worker===current)current.postMessage({type:'verified-model',bytes:data.bytes},[data.bytes]);
    }catch{if(worker===current)fail('Не удалось проверить целостность модели. Обработка остановлена.');}
    return;
   }
   if(data.type==='loading'){if(Number.isFinite(data.progress)){progress.value=Math.max(0,Math.min(100,data.progress));}note('Модель загружается…');}
   if(data.type==='working'){progress.hidden=true;note('AI ищет границы объекта на твоём устройстве…');}
   if(data.type==='error'){fail('Не удалось выполнить обработку. Проверь интернет, память и совместимость браузера; если выбран BiRefNet, попробуй лёгкий режим U²-Netp.');}
   if(data.type==='result'){
    if(!(data.pixels instanceof ArrayBuffer)||data.pixels.byteLength!==w*h*4){fail('Неожиданный формат результата.');return;}
    result.width=w;result.height=h;result.getContext('2d').putImageData(new ImageData(new Uint8ClampedArray(data.pixels),w,h),0,0);
    hasResult=true;stop();note('Готово. Проверь границы и скачай PNG.');
   }
  };
  current.onerror=()=>{if(worker===current)fail('Локальный AI не запустился. Попробуй актуальный настольный браузер.');};
  current.postMessage({width:w,height:h,pixels:pixels.buffer,device:device.value},[pixels.buffer]);
 }catch{fail('Не удалось запустить локальную обработку. Попробуй актуальный браузер.');}
});
cancel.addEventListener('click',()=>{stop();note('Обработка отменена. Фото осталось только на устройстве.');});
$('clear').addEventListener('click',()=>{++epoch;stop();decoding=false;ready=false;photo.value='';source.width=source.height=1;clearResult();controls();note('Фото и результат очищены. Модель при следующем запуске может скачиваться заново.');});
save.addEventListener('click',()=>{if(!hasResult||busy)return;result.toBlob(blob=>{if(!blob){note('Не удалось создать PNG.');return;}const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='zer0life-transparent.png';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);},'image/png');});
window.addEventListener('pagehide',stop);
controls();
if(!('Worker' in window)||typeof WebAssembly==='undefined')note('Этот браузер не поддерживает локальный AI. Открой лабораторию на компьютере.');
})();
