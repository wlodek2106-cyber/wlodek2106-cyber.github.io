// Run in Node after extracting addon from free-ai.js starting at the Creator Practice Lab comment.
const fs=require("node:fs"),assert=require("node:assert/strict");
const src=fs.readFileSync(process.argv[2],"utf8");
const addon=src.slice(src.indexOf("/* Creator Practice Lab:"));
assert(addon.startsWith("/* Creator Practice Lab:"));
const body=`
const map={};class N{constructor(t){this.t=t;this.children=[];this.style={};this.hidden=false;this.checked=false;this.disabled=false;this.value="";this.textContent="";this.options=this.children}append(n){this.children.push(n);n.parentElement=this;if(this.t==="select"&&!this.value)this.value=n.value}after(n){this.append(n);map[n.id]=n}setAttribute(){}addEventListener(){}get selectedOptions(){return this.children.filter(n=>n.value===this.value)}click(){this.onclick?.()}}
const document={createElement:t=>new N(t),getElementById:id=>map[id]};
const $=id=>map[id];map.lang=new N("select");map.lang.value="ru";map.answer=new N("pre");map.answer.parentElement=new N("section");map.model=new N("select");map.model.value="qwen";
const locales={ru:Array(18).fill("Стоп")};let busy=false,cancelled=false,loadedId=null,engine=null;function controls(){creatorPracticeControls()}const location={hash:""};function requestAnimationFrame(){}
`+addon+`
return (async()=>{assert(cpButtons.every(n=>n.disabled),"no model");assert(cpStatus.textContent.includes("Qwen"),"fallback");let received;engine={chat:{completions:{create:async opts=>{received=opts;return (async function*(){yield {choices:[{delta:{content:"Draft brief"}}]};})()}}},interruptGenerate(){}};loadedId="qwen";controls();assert(!cpButtons[0].disabled,"model ready");cpTrack.value="website";cpIdea.value="Portfolio";await cpRun("brief");assert.equal(cpBrief,"Draft brief");assert(cpComplete&&cpOutput.textContent==="Draft brief","streamed");assert(received.messages[0].content.includes("Russian"),"locale");cpDraft.value="My own work";cpDraft.oninput();await cpRun("review");assert(received.messages[1].content.includes("Draft brief"),"brief reference");assert(received.messages[1].content.includes("My own work"),"draft reference");assert(cpComplete,"review ready");cpReset.onclick();assert(!cpBrief&&!cpResult&&!cpDraft.value,"reset");await cpRun("review");assert(cpStatus.textContent.includes("черновик"),"empty input validation");for(let lang of ["en","ru","uk","pl"])assert.equal(creatorPracticeWords[lang].length,23);assert.throws(()=>creatorPracticeMessages("invalid","brief","","","","ru"));assert.throws(()=>creatorPracticeMessages("code","review","","","","ru"));assert.throws(()=>creatorPracticeMessages("code","brief","x".repeat(501),"","","ru"));console.log("Creator Practice Lab mock lifecycle passed");})()
`;
new Function(src);
new Function("assert",body)(assert).catch(e=>{console.error(e);process.exitCode=1;});
