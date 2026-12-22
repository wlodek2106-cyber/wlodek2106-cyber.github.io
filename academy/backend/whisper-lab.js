/* Local-only Whisper lab. No uploads, telemetry, provider key, or cloud inference. */
"use strict";
(() => {
  const REVISION = "5332fcc35e32a33b86612b9a57a89be7906102b1";
  const RUNTIME = "https://cdn.jsdelivr.net/npm/@xenova/transformers@2.17.2/dist/transformers.min.js";
  const MAX_BYTES = 64 * 1024 * 1024;
  const MAX_SECONDS = 180;
  const RATE = 16000;
  function clock(seconds) {
    const ms = Math.max(0, Math.round(seconds * 1000));
    const pad = (n, w=2) => String(n).padStart(w, "0");
    return pad(Math.floor(ms / 3600000)) + ":" + pad(Math.floor(ms / 60000) % 60) + ":" +
      pad(Math.floor(ms / 1000) % 60) + "," + pad(ms % 1000, 3);
  }
  function toSrt(chunks, duration) {
    if (!Array.isArray(chunks) || !Number.isFinite(duration) || duration <= 0) return "";
    const lines = [];
    let last = 0;
    for (const chunk of chunks) {
      const ts = chunk?.timestamp;
      const text = typeof chunk?.text === "string" ? chunk.text.trim().replace(/\r?\n/g, " ") : "";
      if (!Array.isArray(ts) || !Number.isFinite(ts[0]) || !text) continue;
      const start = Math.max(last, Math.max(0, ts[0]));
      const end = Math.min(duration, Number.isFinite(ts[1]) ? ts[1] : duration);
      if (end - start < 0.001) continue;
      lines.push(String(lines.length + 1) + "\n" + clock(start) + " --> " + clock(end) + "\n" + text);
      last = end;
    }
    return lines.join("\n\n") + (lines.length ? "\n" : "");
  }
  if (typeof module !== "undefined" && module.exports) { module.exports = {clock, toSrt}; return; }
  const $ = id => document.getElementById(id);
  const el = {load:$("load"), status:$("status"), progress:$("progress"), file:$("file"), language:$("language"),
    run:$("run"), clear:$("clear"), transcript:$("transcript"), subtitles:$("subtitles"), txt:$("download-txt"), srt:$("download-srt")};
  let recognizer = null, busy = false, stem = "transcript";
  function state() {
    el.load.disabled = busy || !!recognizer;
    el.file.disabled = busy || !recognizer;
    el.language.disabled = busy || !recognizer;
    el.run.disabled = busy || !recognizer || !el.file.files.length;
    el.clear.disabled = busy || !recognizer;
    el.transcript.disabled = busy || !recognizer;
    el.subtitles.disabled = busy || !recognizer;
    el.txt.disabled = busy || !el.transcript.value.trim();
    el.srt.disabled = busy || !el.subtitles.value.trim();
  }
  function say(message) { el.status.textContent = message; }
  async function load() {
    if (busy || recognizer) return;
    if (!window.WebAssembly || !(window.OfflineAudioContext || window.webkitOfflineAudioContext)) {
      say("Браузер не поддерживает локальную обработку. Попробуй современный Chrome/Edge/Firefox на компьютере."); return;
    }
    busy = true; state(); el.progress.hidden = false;
    say("Загрузка программы и модели…");
    try {
      const {pipeline, env} = await import(RUNTIME);
      env.allowLocalModels = false;
      env.useBrowserCache = false; // CSP sandbox creates opaque origin; CacheStorage unavailable.
      env.backends.onnx.wasm.numThreads = 1; // no SharedArrayBuffer/cross-origin isolation needed.
      env.backends.onnx.wasm.proxy = false;
      recognizer = await pipeline("automatic-speech-recognition", "Xenova/whisper-tiny", {
        revision: REVISION, quantized: true, progress_callback: p => {
          if (p.status === "progress" && Number.isFinite(p.progress)) {
            el.progress.value = Math.max(0, Math.min(1, p.progress/100)); 
            say("Загрузка компонентов модели… " + Math.floor(p.progress) + "% (текущий файл)");
          }
        }
      });
      say("Модель готова. Выбери запись.");
    } catch {
      say("Не удалось загрузить локальную модель. Проверь соединение, свободную память и попробуй снова на компьютере.");
    } finally {busy = false; el.progress.hidden = true; state();}
  }
  async function audio(file) {
    if (file.size > MAX_BYTES || !file.size) throw new RangeError("size");
    const Ctx = window.OfflineAudioContext || window.webkitOfflineAudioContext;
    const ctx = new Ctx(1, 1, RATE);
    const decoded = await ctx.decodeAudioData(await file.arrayBuffer());
    if (!Number.isFinite(decoded.duration) || decoded.duration > MAX_SECONDS || decoded.duration <= 0) throw new RangeError("duration");
    const samples = new Float32Array(decoded.length);
    for(let i=0;i<decoded.numberOfChannels;i++) {
      const data = decoded.getChannelData(i);
      for(let j=0;j<data.length;j++) samples[j] += data[j] / decoded.numberOfChannels;
    }
    // decodeAudioData resamples to OfflineAudioContext sampleRate, but guard unexpected implementations.
    if (decoded.sampleRate !== RATE) throw new Error("rate");
    return {samples,duration: decoded.duration};
  }
  async function run() {
    if (busy || !recognizer || !el.file.files.length) return;
    const file = el.file.files[0];
    busy = true; el.transcript.value = ""; el.subtitles.value = ""; state();
    say("Декодирование записи…");
    try {
      const {samples,duration} = await audio(file);
      stem = (file.name.replace(/\.[^.]*$/, "").replace(/[^\p{L}\p{N}_. -]/gu, "").slice(0,70) || "transcript");
      say("Локальное распознавание… Может занять несколько минут.");
      const options = {return_timestamps:true, chunk_length_s:30, stride_length_s:5, task:"transcribe"};
      if(el.language.value) options.language = el.language.value;
      const result = await recognizer(samples, options);
      el.transcript.value = typeof result?.text === "string" ? result.text.trim() : "";
      el.subtitles.value = toSrt(result?.chunks,duration);
      say(el.transcript.value ? (el.subtitles.value ? "Готово. Проверь текст и тайм-коды." : "Текст готов, но модель не вернула корректные тайм-коды.") : "Речь не распознана. Попробуй запись с более чётким звуком.");
    } catch(error) {
      say(error instanceof RangeError ? "Слишком большой или длинный файл: максимум 64 МБ и 3 минуты." : "Не удалось обработать запись. Попробуй короткий WAV или MP3; если устройство слабое, открой лабораторию на компьютере.");
    } finally {busy = false; state();}
  }
  function download(value, ext, type) {
    if (!value.trim() || busy) return;
    const url = URL.createObjectURL(new Blob([value], {type}));
    const a = document.createElement("a");
    a.href = url; a.download = stem + "." + ext; document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  }
  function clear() { if (busy) return; el.file.value = ""; el.transcript.value = ""; el.subtitles.value = ""; stem = "transcript"; say("Запись очищена. Модель готова."); state(); }
  el.load.addEventListener("click",load); el.run.addEventListener("click",run); el.clear.addEventListener("click",clear);
  el.file.addEventListener("change",()=>{el.transcript.value="";el.subtitles.value="";state();});
  el.transcript.addEventListener("input",state);el.subtitles.addEventListener("input",state);
  el.txt.addEventListener("click",()=>download(el.transcript.value,"txt","text/plain;charset=utf-8"));
  el.srt.addEventListener("click",()=>download(el.subtitles.value,"srt","application/x-subrip;charset=utf-8"));
  state();
})();
