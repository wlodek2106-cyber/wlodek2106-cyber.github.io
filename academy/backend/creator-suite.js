"use strict";
const projects=[["Blender Lab","blender/blender","GPL-3.0-or-later","local","/blender-lab",["Free Russian beginner lessons: model a product, light and render it, then create a short 3D animation in desktop Blender. Starter scene included.","Бесплатная практика на русском: модель, свет, рендер и короткая анимация в настольном Blender. Есть стартовая сцена.","Безоплатна практика російською: модель, світло, рендер і коротка анімація в настільному Blender. Є стартова сцена.","Bezpłatne lekcje po rosyjsku: model, światło, render i krótka animacja w desktopowym Blenderze. Scena startowa w zestawie."]],["Veyra NRVideo","Likely7/Veyra-NRVideo","GPL-3.0","local","/veyra-lab",["Windows GPU video enhancement workflow, local before/after player and QC report. Install Veyra separately.","Обработка видео на GPU Windows, локальное сравнение до/после и отчёт. Veyra устанавливается отдельно.","Обробка відео на GPU Windows, локальне порівняння і звіт. Veyra встановлюється окремо.","Obróbka wideo na GPU Windows, lokalne porównanie i raport. Veyra instalowana osobno."]],["OpenMVS","cdcseacave/openMVS","AGPL-3.0","local","/openmvs-lab",["Photo/video to textured 3D: local reconstruction launcher, capture checklist, GLB portfolio task. Install OpenMVS separately.","Фото/видео в текстурированную 3D-модель: локальный лаунчер, чек-лист съёмки, задание GLB. OpenMVS устанавливается отдельно.","Фото/відео у текстуровану 3D-модель: локальний лаунчер, чекліст, завдання GLB. OpenMVS встановлюється окремо.","Zdjęcia/wideo do teksturowanego 3D: lokalny launcher, checklista i zadanie GLB. OpenMVS instalowany osobno."]],["OpenMotion","nexu-io/openmotion","Apache-2.0","local","/openmotion-lab",["Academy motion lab: storyboard, local preview and Motion.md planning export. Official OpenMotion Studio is separate and requires authorization.","Лаборатория Academy: раскадровка, локальный предпросмотр и экспорт брифа Motion.md. Оригинальная студия OpenMotion отдельная и требует авторизации.","Лабораторія Academy: розкадрування, локальний перегляд та експорт брифу Motion.md. Офіційна студія потребує авторизації.","Laboratorium Akademii: storyboard, lokalny podgląd i eksport briefu Motion.md. Oficjalne Studio wymaga autoryzacji."]],["AppFlowy","AppFlowy-IO/AppFlowy","AGPL-3.0","local","https://github.com/AppFlowy-IO/AppFlowy/releases",["Notes and course wiki. Install desktop release, create a local workspace, write lesson notes and export Markdown. AI setup is optional.","Конспекты и учебная Wiki. Установи настольный релиз, создай локальное пространство, веди конспекты и экспортируй Markdown. AI — необязательно.","Конспекти й навчальна Wiki. Встанови настільний реліз, створи локальний простір, веди нотатки та експортуй Markdown. ШІ необов’язковий.","Notatki i wiki kursu. Zainstaluj wydanie desktopowe, utwórz lokalną przestrzeń, zapisuj notatki i eksportuj Markdown. AI opcjonalne."]],["OpenProject","opf/openproject","GPL-3.0","server","https://www.openproject.org/docs/installation-and-operations/installation/",["Project and Gantt planning. Community edition needs separate infrastructure (recommended starting RAM 4 GB). Use Academy's existing planner until a local server is available.","Проекты и диаграммы Ганта. Community Edition требует отдельной инфраструктуры (ориентир 4 ГБ RAM). Пока используй планировщик академии.","Проєкти й діаграми Ганта. Community Edition потребує окремої інфраструктури (орієнтир 4 ГБ RAM). Поки користуйся планувальником академії.","Projekty i wykresy Gantta. Community Edition wymaga oddzielnej infrastruktury (orientacyjnie 4 GB RAM). Na razie korzystaj z planera Akademii."]],["OpenWhispr","OpenWhispr/openwhispr","MIT","local","https://github.com/OpenWhispr/openwhispr/releases",["Install a compatible desktop release and select local speech recognition. Download Whisper/Parakeet where supported. Dictate lesson notes into the notebook; disable cloud processing.","Установи совместимый релиз, выбери локальное распознавание. Загрузи Whisper/Parakeet, если поддерживается. Диктуй конспекты в редактор; отключи облачную обработку.","Встанови сумісний реліз, обери локальне розпізнавання. Завантаж Whisper/Parakeet за підтримки. Диктуй нотатки в редактор; вимкни хмарну обробку.","Zainstaluj zgodne wydanie, wybierz lokalne rozpoznawanie mowy. Pobierz Whisper/Parakeet, jeśli obsługiwane. Dyktuj do notatnika; wyłącz chmurę."]],["Cap","CapSoftware/Cap","AGPL-3.0 / MIT components","local","https://github.com/CapSoftware/Cap/releases",["Record lesson demos using local recording mode. Save files locally, avoid paid cloud sharing. The browser recorder below is an independent Academy tool, not Cap.","Записывай демонстрации в локальном режиме. Сохраняй файлы на устройстве, без платного облака. Встроенная запись ниже — собственный инструмент академии, не Cap.","Записуй демонстрації локально. Зберігай файли на пристрої, без платної хмари. Запис нижче — власний інструмент академії, не Cap.","Nagrywaj demonstracje lokalnie. Zapisuj pliki na urządzeniu, bez płatnej chmury. Rejestrator poniżej to niezależne narzędzie Akademii, nie Cap."]],["VoiceStudio","debpalash/VoiceStudio","AGPL-3.0 + model licenses","local","https://github.com/debpalash/VoiceStudio/releases",["Use a supported local release and compatible TTS model for narration/dubbing. Clone only voices with permission. Verify separate model and output licenses before commercial work.","Используй совместимый локальный релиз и TTS-модель для озвучки/дубляжа. Клонируй голос только с разрешения. Проверь лицензии модели и результата перед коммерческой работой.","Використовуй сумісний локальний реліз і TTS-модель для озвучення. Клонуй голос лише з дозволу. Перевір ліцензії моделей і результатів перед продажем.","Użyj zgodnego lokalnego wydania i modelu TTS do narracji/dubbingu. Klonuj głosy wyłącznie za zgodą. Sprawdź licencje modeli i wyników przed pracą komercyjną."]],["Chatwoot","chatwoot/chatwoot","MIT community / enterprise terms","server","https://www.chatwoot.com/deploy",["Customer inbox needs separate hosting, PostgreSQL and Redis. Community edition does not make every channel or AI feature free. Keep Academy support tickets for now.","Единый inbox требует отдельного хостинга, PostgreSQL и Redis. Community Edition не делает все каналы и AI-функции бесплатными. Пока используй обращения академии.","Єдина скринька потребує окремого хостингу, PostgreSQL і Redis. Community Edition не робить усі канали та ШІ безплатними. Поки користуйся зверненнями академії.","Wspólna skrzynka wymaga osobnego hostingu, PostgreSQL i Redis. Community Edition nie oznacza darmowych wszystkich kanałów i AI. Na razie używaj zgłoszeń Akademii."]],["Open Generative AI","Anil-matcha/Open-Generative-AI","MIT (check model licenses)","local","https://github.com/Anil-matcha/Open-Generative-AI/releases",["Install compatible desktop release and download supported local models. Choose local generation only; cloud models require paid credits/API keys. GPU/RAM requirements vary.","Установи совместимый настольный релиз и скачай поддерживаемые локальные модели. Выбирай только локальную генерацию; облачные модели требуют API/кредитов. Требования к GPU/RAM зависят от модели.","Встанови сумісний настільний реліз і завантаж підтримувані локальні моделі. Лише локальна генерація; хмарні моделі потребують API/кредитів. Вимоги GPU/RAM залежать від моделі.","Zainstaluj zgodne wydanie desktopowe i pobierz modele lokalne. Wybieraj tylko generowanie lokalne; chmura wymaga API/kredytów. Wymagania GPU/RAM zależą od modelu."]],["OpenSEO","every-app/open-seo","MIT","blocked","https://github.com/every-app/open-seo/blob/main/docs/DATAFORSEO_API_KEY.md",["Not activated: SEO data requires DataForSEO. Use the manual SEO brief below at zero API cost; it does not measure rankings or backlinks.","Не активирован: данные SEO требуют DataForSEO. Используй бесплатный ручной SEO-бриф ниже; он не измеряет позиции и обратные ссылки.","Не активовано: SEO-дані потребують DataForSEO. Використовуй безплатний ручний SEO-бриф нижче; він не вимірює позиції та зворотні посилання.","Nie aktywowano: dane SEO wymagają DataForSEO. Użyj bezpłatnego ręcznego briefu poniżej; nie mierzy pozycji ani linków zwrotnych."]]];
const labels={"en":["Open Source Creator Suite","Local tools • no paid API","External projects are not installed on Academy servers. Download only from official sources; review licenses and device requirements. No automatic connection or data transfer.","Local installation","Separate hosting — deferred","Paid data API — disabled","GitHub","Setup / releases","Creator Notebook","Write notes or a brief. Text remains in this page until you export it; no automatic saving.","Document title","Markdown notes","Download Markdown","SEO brief template","Local screen recorder","Desktop browser support required. Select a screen/window/tab yourself. No microphone, no upload; maximum 60 seconds or 50 MB (approximate).","Start capture","Stop","Download recording","Ready","Recording","Stopped","Capture unavailable","Clear notes","Confirm clear?"],"ru":["Open Source Creator Suite","Локальные инструменты • без платных API","Внешние проекты не установлены на сервер академии. Скачивай только из официальных источников; проверяй лицензии и требования к устройству. Автоматического подключения и передачи данных нет.","Локальная установка","Отдельный хостинг — отложено","Платный API данных — отключено","GitHub","Установка / релизы","Конспекты Creator Notebook","Пиши конспект или бриф. Текст остаётся на этой странице до экспорта; автосохранения нет.","Название документа","Конспект Markdown","Скачать Markdown","Шаблон SEO-брифа","Локальная запись экрана","Нужен совместимый настольный браузер. Самостоятельно выбери экран/окно/вкладку. Без микрофона и загрузки на сервер; максимум 60 секунд или около 50 МБ.","Начать запись","Остановить","Скачать запись","Готово","Запись","Остановлено","Запись недоступна","Очистить конспект","Очистить конспект?"],"uk":["Open Source Creator Suite","Локальні інструменти • без платних API","Зовнішні проєкти не встановлено на сервері академії. Завантажуй лише з офіційних джерел; перевіряй ліцензії й вимоги. Автоматичного підключення та передачі даних немає.","Локальне встановлення","Окремий хостинг — відкладено","Платний API даних — вимкнено","GitHub","Встановлення / релізи","Нотатник Creator Notebook","Пиши конспект або бриф. Текст залишається на сторінці до експорту; автозбереження немає.","Назва документа","Конспект Markdown","Завантажити Markdown","Шаблон SEO-брифу","Локальний запис екрана","Потрібен сумісний настільний браузер. Самостійно обери екран/вікно/вкладку. Без мікрофона та завантаження на сервер; максимум 60 секунд або близько 50 МБ.","Почати запис","Зупинити","Завантажити запис","Готово","Запис","Зупинено","Запис недоступний","Очистити нотатки","Очистити нотатки?"],"pl":["Open Source Creator Suite","Narzędzia lokalne • bez płatnego API","Zewnętrzne projekty nie są zainstalowane na serwerze Akademii. Pobieraj tylko z oficjalnych źródeł; sprawdzaj licencje i wymagania urządzenia. Bez automatycznych połączeń i przesyłania danych.","Instalacja lokalna","Osobny hosting — odłożone","Płatne API danych — wyłączone","GitHub","Instalacja / wydania","Notatnik Creator Notebook","Zapisuj notatki lub brief. Tekst pozostaje na stronie do eksportu; bez automatycznego zapisu.","Tytuł dokumentu","Notatki Markdown","Pobierz Markdown","Szablon briefu SEO","Lokalne nagrywanie ekranu","Wymagana zgodna przeglądarka desktopowa. Sam wybierz ekran/okno/kartę. Bez mikrofonu i wysyłania plików; maks. 60 sekund lub ok. 50 MB.","Rozpocznij nagranie","Zatrzymaj","Pobierz nagranie","Gotowe","Nagrywanie","Zatrzymano","Nagrywanie niedostępne","Wyczyść notatki","Wyczyścić notatki?"]};
const $=id=>document.getElementById(id);
const langs=["en","ru","uk","pl"];
const candidate=new URLSearchParams(location.search).get("lang");
$("lang").value=langs.includes(candidate)?candidate:"en";
const words=()=>labels[$("lang").value];
let phase=19,stream=null,recorder=null,timer=null,blob=null,previewURL=null,starting=false;
function render(){
 const lang=$("lang").value,w=words(),i=langs.indexOf(lang);document.documentElement.lang=lang;
 for(const [id,k] of Object.entries({title:0,subtitle:1,notice:2,noteTitle:8,noteHint:9,docLabel:10,textLabel:11,saveNote:12,seo:13,recTitle:14,recHint:15,start:16,stop:17,download:18,clear:23}))$(id).textContent=w[k];
 $("status").textContent=w[phase];
 const grid=$("projects");grid.replaceChildren();
 const add=(host,tag,t)=>{const e=document.createElement(tag);e.textContent=t;host.append(e);return e};
 for(const [name,repo,license,mode,setup,desc] of projects){
  const c=add(grid,"article","");add(c,"div",w[{local:3,server:4,blocked:5}[mode]]).className="tag";add(c,"h3",name);add(c,"small",license);add(c,"p",desc[i]);const a=add(c,"a",w[6]);a.href="https://github.com/"+repo;a.target="_blank";a.rel="noopener noreferrer";add(c,"span"," · ");const b=add(c,"a",w[7]);b.href=setup.startsWith("/")?setup+"?lang="+encodeURIComponent(lang):setup;b.target="_blank";b.rel="noopener noreferrer";
 }
}
function save(blob,name){const u=URL.createObjectURL(blob);const a=document.createElement("a");a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),1500)}
$("saveNote").onclick=()=>{const title=$("doc").value.trim();save(new Blob([(title?"# "+title.replace(/[\r\n]/g," ")+"\n\n":"")+$("notes").value],{type:"text/markdown;charset=utf-8"}),"zer0life-notebook.md")};
const briefs={en:["SEO brief","Page URL","Audience and intent","Primary keyword hypothesis","Title and description","Headings and content","Internal links","Accessibility and mobile","Measurement plan (manual)"],ru:["SEO-бриф","URL страницы","Аудитория и намерение","Гипотеза ключевой фразы","Заголовок и описание","Структура и контент","Внутренние ссылки","Доступность и мобильная версия","План ручной проверки"],uk:["SEO-бриф","URL сторінки","Аудиторія і намір","Гіпотеза ключової фрази","Заголовок та опис","Структура й контент","Внутрішні посилання","Доступність і мобільна версія","План ручної перевірки"],pl:["Brief SEO","Adres strony","Odbiorcy i intencja","Hipoteza słowa kluczowego","Tytuł i opis","Nagłówki i treść","Linki wewnętrzne","Dostępność i mobilność","Plan ręcznego pomiaru"]};
$("seo").onclick=()=>{const b=briefs[$("lang").value];if(!$("doc").value)$("doc").value=b[0];const template=b.slice(1).map(x=>"## "+x+"\n\n").join("\n");if($("notes").value.length+template.length<=100000)$("notes").value+=($("notes").value?"\n\n":"")+template;$("notes").focus()};
$("clear").onclick=()=>{if(confirm(words()[24])){$("doc").value="";$("notes").value=""}};
const supported=()=>!!(navigator.mediaDevices?.getDisplayMedia&&window.MediaRecorder);
function update(p){phase=p;$("status").textContent=words()[p];$("start").disabled=starting||!!stream||!supported();$("stop").disabled=!recorder||recorder.state!=="recording";$("download").disabled=!blob}
function stop(){clearTimeout(timer);if(recorder&&recorder.state==="recording")recorder.stop();if(stream)stream.getTracks().forEach(t=>t.stop())}
$("start").onclick=async()=>{
 if(starting||stream||!supported())return;starting=true;update(19);
 try{
  stream=await navigator.mediaDevices.getDisplayMedia({video:{frameRate:{ideal:15,max:30}},audio:false});
  const chunks=[];let size=0;
  const mime=["video/webm;codecs=vp8","video/webm","video/mp4"].find(m=>MediaRecorder.isTypeSupported(m));
  recorder=new MediaRecorder(stream,{...(mime?{mimeType:mime}:{}),videoBitsPerSecond:2000000});
  blob=null;if(previewURL)URL.revokeObjectURL(previewURL);previewURL=null;$("preview").removeAttribute("src");$("preview").hidden=true;
  recorder.ondataavailable=e=>{if(e.data.size){chunks.push(e.data);size+=e.data.size;if(size>=50*1024*1024)stop()}};
  recorder.onstop=()=>{clearTimeout(timer);stream?.getTracks().forEach(t=>t.stop());blob=chunks.length?new Blob(chunks,{type:recorder.mimeType||chunks[0].type}):null;stream=null;recorder=null;if(blob){previewURL=URL.createObjectURL(blob);$("preview").src=previewURL;$("preview").hidden=false}update(21)};
  recorder.onerror=()=>stop();stream.getVideoTracks()[0].addEventListener("ended",stop,{once:true});recorder.start(1000);timer=setTimeout(stop,60000);update(20);
 }catch(e){stream?.getTracks().forEach(t=>t.stop());stream=null;recorder=null;update(22)}finally{starting=false;update(phase)}
};
$("stop").onclick=stop;$("download").onclick=()=>{if(blob)save(blob,"zer0life-screen."+(blob.type.includes("mp4")?"mp4":"webm"))};
window.addEventListener("pagehide",()=>{stop();if(previewURL)URL.revokeObjectURL(previewURL)});
$("lang").onchange=render;render();update(supported()?19:22);

;(() => {
  // Prepare briefs locally. The Studio link never contains student data.
  const entries = [
    {url:"https://app.optimai.studio/video", names:["Video","Видео","Відео","Wideo"], prompts:[
      "Create a 15-second vertical clip. Subject: [ ]. Opening image: [ ]. Three shots: hook, action, result. Camera movement: [ ]. Add no music or on-screen text.",
      "Создай вертикальный клип на 15 секунд. Тема: [ ]. Первый кадр: [ ]. Три плана: крючок, действие, результат. Движение камеры: [ ]. Без музыки и надписей.",
      "Створи вертикальний кліп на 15 секунд. Тема: [ ]. Перший кадр: [ ]. Три плани: гачок, дія, результат. Рух камери: [ ]. Без музики й написів.",
      "Stwórz pionowy klip na 15 sekund. Temat: [ ]. Pierwszy kadr: [ ]. Trzy ujęcia: zaciekawienie, akcja, wynik. Ruch kamery: [ ]. Bez muzyki i napisów."
    ]},
    {url:"https://app.optimai.studio/audio", names:["Music / voice","Музыка / голос","Музика / голос","Muzyka / głos"], prompts:[
      "Create a 20-second original instrumental. Mood: [ ]. Tempo: [ ]. Leave space for narration and finish with a clean ending.",
      "Создай оригинальный инструментал на 20 секунд. Настроение: [ ]. Темп: [ ]. Оставь место для диктора, заверши без резкого обрыва.",
      "Створи оригінальний інструментал на 20 секунд. Настрій: [ ]. Темп: [ ]. Залиш місце для диктора, закінчи без різкого обриву.",
      "Stwórz oryginalny utwór instrumentalny na 20 sekund. Nastrój: [ ]. Tempo: [ ]. Zostaw miejsce na lektora i zakończ bez nagłego urwania."
    ]},
    {url:"https://app.optimai.studio/story", names:["Stories","Истории","Історії","Historie"], prompts:[
      "Plan a four-panel illustrated story. Hero: [ ]. Goal: [ ]. Show a setup, obstacle, choice and outcome. Keep the hero recognizable across panels.",
      "Придумай историю из четырёх иллюстраций. Герой: [ ]. Цель: [ ]. Покажи начало, препятствие, выбор и финал. Сохрани внешность героя во всех кадрах.",
      "Придумай історію з чотирьох ілюстрацій. Герой: [ ]. Мета: [ ]. Покажи початок, перешкоду, вибір і фінал. Збережи зовнішність героя.",
      "Zaplanuj historię z czterech ilustracji. Bohater: [ ]. Cel: [ ]. Pokaż początek, przeszkodę, wybór i wynik. Zachowaj wygląd bohatera."
    ]},
    {url:"https://app.optimai.studio/websites", names:["Websites","Сайты","Сайти","Strony WWW"], prompts:[
      "Draft a responsive portfolio for [ ]. Include an opening section, three example projects and a contact section. Use placeholders instead of personal details.",
      "Собери адаптивное портфолио для [ ]. Добавь первый экран, три примера работ и блок контактов. Вместо личных данных оставь заглушки.",
      "Збери адаптивне портфоліо для [ ]. Додай перший екран, три приклади робіт і контакти. Замість особистих даних залиш заглушки.",
      "Przygotuj responsywne portfolio dla [ ]. Dodaj wstęp, trzy przykładowe projekty i kontakt. Nie wpisuj prywatnych danych."
    ]}
  ];
  const words = [
    ["External workspace: use your own OptimAI account. Generation can cost credits. Academy does not send your brief, files or login details; paste the brief manually.","Project type","Editable brief","Copy brief","Open OptimAI Studio","Copied","Select and copy the brief manually."],
    ["Это внешний сервис: нужен свой аккаунт OptimAI, а генерация может расходовать кредиты. Академия не передаёт бриф, файлы и данные входа. Вставь бриф самостоятельно.","Тип проекта","Бриф для редактирования","Копировать бриф","Открыть OptimAI Studio","Скопировано","Скопируй выделенный бриф вручную."],
    ["Це зовнішній сервіс: потрібен власний акаунт OptimAI, а генерація може витрачати кредити. Академія не передає бриф, файли чи дані входу. Встав бриф самостійно.","Тип проєкту","Бриф для редагування","Копіювати бриф","Відкрити OptimAI Studio","Скопійовано","Скопіюй виділений бриф вручну."],
    ["To zewnętrzna usługa. Użyj własnego konta OptimAI; generowanie może zużywać kredyty. Akademia nie przesyła briefu, plików ani danych logowania. Wklej brief samodzielnie.","Typ projektu","Brief do edycji","Kopiuj brief","Otwórz OptimAI Studio","Skopiowano","Skopiuj zaznaczony brief ręcznie."]
  ];
  const block = document.createElement("section");
  block.id = "optimai-studio";
  const make = (tag, id) => {
    const element = document.createElement(tag);
    if (id) element.id = id;
    block.append(element);
    return element;
  };
  make("h2").textContent = "OptimAI Studio";
  const explanation = make("p");
  const kindLabel = make("label"); kindLabel.htmlFor = "optimai-kind";
  const kind = make("select", "optimai-kind");
  const entryLabel = make("label"); entryLabel.htmlFor = "optimai-brief";
  const area = make("textarea","optimai-brief"); area.rows=5; area.maxLength=3500;
  const copy = make("button"); copy.type = "button";
  const open = make("a"); open.target="_blank"; open.rel="noopener noreferrer"; open.referrerPolicy="no-referrer";
  const status = make("p"); status.setAttribute("role","status");
  const drafts = new Map();
  let selected = 0;
  const language = () => Math.max(0, langs.indexOf($("lang").value));
  const refresh = () => {
    const i = language(), labels = words[i];
    explanation.textContent=labels[0]; kindLabel.textContent=labels[1]; entryLabel.textContent=labels[2];
    copy.textContent=labels[3]; open.textContent=labels[4];
    kind.replaceChildren(...entries.map((entry,j) => {
      const o=document.createElement("option"); o.value=j; o.textContent=entry.names[i]; return o;
    }));
    kind.value = selected;
    area.value=drafts.get(selected) ?? entries[selected].prompts[i];
    open.href=entries[selected].url;
    status.textContent="";
  };
  kind.onchange=() => { selected=Number(kind.value); refresh(); };
  area.oninput=() => drafts.set(selected,area.value);
  copy.onclick=async () => {
    const labels=words[language()];
    try { await navigator.clipboard.writeText(area.value); status.textContent=labels[5]; }
    catch { area.focus(); area.select(); status.textContent=labels[6]; }
  };
  document.getElementById("projects").after(block);
  $("lang").addEventListener("change",refresh);
  refresh();
})();
