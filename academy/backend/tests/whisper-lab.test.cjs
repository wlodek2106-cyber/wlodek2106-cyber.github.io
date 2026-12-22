const {test}=require('node:test');
const assert=require('node:assert/strict');
const {clock,toSrt}=require('../whisper-lab.js');
test('rounding to milliseconds and minute/hour boundaries',()=>{
 assert.equal(clock(59.9998),'00:01:00,000');
 assert.equal(clock(3661.001),'01:01:01,001');
});
test('clamp timestamps and overlapping cues',()=>{
 const s=toSrt([{timestamp:[-0.1,1.2],text:' first '},{timestamp:[1,3],text:'second'}],2);
 assert.equal(s,'1\n00:00:00,000 --> 00:00:01,200\nfirst\n\n2\n00:00:01,200 --> 00:00:02,000\nsecond\n');
});
test('missing final end uses file duration',()=>{
 assert.equal(toSrt([{timestamp:[3,null],text:'last'}],4),'1\n00:00:03,000 --> 00:00:04,000\nlast\n');
});
test('invalid cues and empty input cannot result in invalid SRT',()=>{
 assert.equal(toSrt([{timestamp:[NaN,2],text:'skip'},{timestamp:[8,9],text:'skip'},{timestamp:[1,1],text:'skip'},{timestamp:[1,2],text:''}],5),'');
 assert.equal(toSrt(null,5),'');
});
