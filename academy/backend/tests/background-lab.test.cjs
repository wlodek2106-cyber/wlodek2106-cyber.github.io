// Run with: node --test academy/backend/tests/background-lab.test.cjs
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const src=fs.readFileSync(path.join(__dirname,'../background-lab-worker.js'),'utf8');
const page=fs.readFileSync(path.join(__dirname,'../background-lab.js'),'utf8');
function fakeWorker(){
 const messages=[];const self={postMessage:m=>messages.push(m)};let imports=0;
 const fake={
 env:{backends:{onnx:{wasm:{}}}},
 RawImage:class{
  constructor(data,width,height,channels){Object.assign(this,{data,width,height,channels});}
  static fromTensor(){return {resize:async()=>({channels:1,data:Uint8Array.of(0,128,255,255)})};}
 },
 AutoProcessor:{from_pretrained:async(model,opts)=>{assert.equal(model,'onnx-community/BiRefNet_lite-ONNX');assert.equal(opts.revision,'de15b22ba131738a16dff04aab8bdf8dc32e3ac1');return async(image)=>({pixel_values:image.data});}},
 AutoModel:{from_pretrained:async(model,opts)=>async({input_image})=>{assert.equal(opts.dtype,'fp32');assert.equal(input_image.length,12);return {output_image:[{sigmoid(){return this},mul(){return this},to(){return this}}]};}}
 };
 // Mock only third-party inference: the production worker body is otherwise unchanged.
 new Function('self','importLibrary',src.replace('await import(CDN)','await importLibrary(CDN)'))(self,async(cdn)=>{imports++;assert.match(cdn,/@3\.8\.1$/);return fake;});
 return {self,messages,get imports(){return imports;}};
}
test('both scripts parse and no external script executes in the page',()=>{
 assert.doesNotThrow(()=>new Function(src));assert.doesNotThrow(()=>new Function(page));
 assert.doesNotMatch(page,/https?:\/\/|\bfetch\s*\(/);
});
test('synthetic mask keeps RGB and multiplies existing alpha; worker sends result only once',async()=>{
 const w=fakeWorker();
 const data={width:2,height:2,pixels:Uint8ClampedArray.of(12,34,56,255,11,22,33,255,10,20,30,128,1,2,3,0).buffer,device:'wasm'};
 await w.self.onmessage({data});await w.self.onmessage({data});
 assert.equal(w.imports,1);assert.deepEqual(w.messages.map(m=>m.type),['working','result']);
 assert.deepEqual([...new Uint8ClampedArray(w.messages[1].pixels)],[12,34,56,0,11,22,33,128,10,20,30,128,1,2,3,0]);
});
test('malformed pixel buffers fail before any model download',async()=>{
 const w=fakeWorker();await w.self.onmessage({data:{width:1601,height:1,pixels:new ArrayBuffer(4),device:'wasm'}});
 assert.equal(w.imports,0);assert.deepEqual(w.messages,[{type:'error'}]);
});
