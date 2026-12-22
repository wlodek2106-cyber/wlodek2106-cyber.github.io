// Browser-only inference: dedicated worker, no DOM, no upload endpoint.
'use strict';
const MODEL='onnx-community/BiRefNet_lite-ONNX';
const REV='de15b22ba131738a16dff04aab8bdf8dc32e3ac1';
const CDN='https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.8.1';
function toRGB(rgba){
 const rgb=new Uint8Array(rgba.length/4*3);
 for(let i=0,j=0;i<rgba.length;i+=4,j+=3){const a=rgba[i+3]/255;for(let k=0;k<3;k++)rgb[j+k]=Math.round(rgba[i+k]*a+255*(1-a));}
 return rgb;
}
function applyMask(rgba,alpha){
 if(alpha.length*4!==rgba.length)throw Error('invalid mask');
 for(let i=0;i<alpha.length;i++)rgba[i*4+3]=Math.round(rgba[i*4+3]*alpha[i]/255);
 return rgba;
}
// U2Netp is a small Apache-2.0 alternative for CPU and low-memory devices.
// Its weights are the rembg ONNX conversion. No photos leave this sandbox.
const U2NET_URL='https://huggingface.co/BritishWerewolf/U-2-Netp/resolve/7112208dbac3a3642496c8d54e2f0f9bb3dc1dc8/onnx/model.onnx';
const ORT_CDN='https://cdn.jsdelivr.net/npm/onnxruntime-web@1.22.0/dist/';
function interpolate(data,w,h,x,y,stride,channel) {
 x=Math.max(0,Math.min(w-1,x));y=Math.max(0,Math.min(h-1,y));
 const x0=Math.floor(x),y0=Math.floor(y),x1=Math.min(w-1,x0+1),y1=Math.min(h-1,y0+1),fx=x-x0,fy=y-y0;
 return (data[(y0*w+x0)*stride+channel]*(1-fx)+data[(y0*w+x1)*stride+channel]*fx)*(1-fy)
  +(data[(y1*w+x0)*stride+channel]*(1-fx)+data[(y1*w+x1)*stride+channel]*fx)*fy;
}
async function smallMask(rgba,w,h) {
 const ort=await import(ORT_CDN+'ort.wasm.min.mjs');
 ort.env.wasm.numThreads=1;ort.env.wasm.proxy=false;ort.env.wasm.wasmPaths=ORT_CDN;
 const response=await fetch(U2NET_URL,{credentials:'omit'});
 if(!response.ok)throw Error('model download failed');
 let bytes=await response.arrayBuffer();
 if(bytes.byteLength!==4574861)throw Error('model size mismatch');
 // Opaque-origin dedicated workers may lack SubtleCrypto. Ask only the
 // isolated parent document to verify these model bytes, never image bytes.
 bytes=await new Promise((resolve,reject)=>{
  modelVerification={resolve,reject};
  self.postMessage({type:'verify-model',bytes},[bytes]);
 });
 const session=await ort.InferenceSession.create(bytes,{executionProviders:['wasm']});
 self.postMessage({type:'working'});
 try {
  const N=320,pixels=toRGB(rgba),input=new Float32Array(3*N*N),means=[.485,.456,.406],stds=[.229,.224,.225];
  for(let y=0;y<N;y++)for(let x=0;x<N;x++)for(let c=0;c<3;c++)
   input[c*N*N+y*N+x]=(interpolate(pixels,w,h,(x+.5)*w/N-.5,(y+.5)*h/N-.5,3,c)/255-means[c])/stds[c];
  const outputs=await session.run({[session.inputNames[0]]:new ort.Tensor('float32',input,[1,3,N,N])});
  const mask=outputs[session.outputNames[0]].data;
  if(mask.length!==N*N)throw Error('unexpected mask shape');
  let low=Infinity,high=-Infinity;for(const value of mask){if(!Number.isFinite(value))throw Error('invalid mask');low=Math.min(low,value);high=Math.max(high,value);}
  if(!(high-low>1e-6))throw Error('empty mask');
  const alpha=new Uint8Array(w*h);
  for(let y=0;y<h;y++)for(let x=0;x<w;x++)alpha[y*w+x]=Math.round(255*Math.max(0,Math.min(1,(interpolate(mask,N,N,(x+.5)*N/w-.5,(y+.5)*N/h-.5,1,0)-low)/(high-low))));
  return alpha;
 } finally {await session.release();}
}
let started=false,modelVerification=null;
self.onmessage=async({data})=>{
 if(modelVerification&&data?.type==='verified-model'){const pending=modelVerification;modelVerification=null;if(data.bytes instanceof ArrayBuffer&&data.bytes.byteLength===4574861)pending.resolve(data.bytes);else pending.reject(Error('model integrity'));return;}
 if(started)return;started=true;
 try{
  const {width:w,height:h,pixels,device}=data;
  if(!Number.isInteger(w)||!Number.isInteger(h)||w<1||h<1||w>1600||h>1600||!(pixels instanceof ArrayBuffer)||pixels.byteLength!==w*h*4||!['u2netp','wasm','webgpu'].includes(device))throw Error('invalid input');
  if(device==='u2netp'){
   const rgba=new Uint8ClampedArray(pixels);applyMask(rgba,await smallMask(rgba,w,h));self.postMessage({type:'result',pixels:rgba.buffer},[rgba.buffer]);return;
  }
  const {AutoModel,AutoProcessor,RawImage,env}=await import(CDN);
  env.allowLocalModels=false;env.useBrowserCache=false;
  env.backends.onnx.wasm.numThreads=1;env.backends.onnx.wasm.proxy=false;
  env.backends.onnx.wasm.wasmPaths=CDN+'/dist/';
  const opts={revision:REV,progress_callback:p=>{if(p.status==='progress'&&Number.isFinite(p.progress))self.postMessage({type:'loading',progress:p.progress});}};
  const processor=await AutoProcessor.from_pretrained(MODEL,opts);
  const model=await AutoModel.from_pretrained(MODEL,{...opts,dtype:'fp32',device});
  self.postMessage({type:'working'});
  const rgba=new Uint8ClampedArray(pixels),image=new RawImage(toRGB(rgba),w,h,3);
  const {pixel_values}=await processor(image);
  const {output_image}=await model({input_image:pixel_values});
  const mask=await RawImage.fromTensor(output_image[0].sigmoid().mul(255).to('uint8')).resize(w,h);
  if(mask.channels!==1)throw Error('unexpected model output');
  applyMask(rgba,mask.data);
  self.postMessage({type:'result',pixels:rgba.buffer},[rgba.buffer]);
 }catch(e){console.warn('Local background inference failed:',String(e?.message||e));self.postMessage({type:'error'});}
};
