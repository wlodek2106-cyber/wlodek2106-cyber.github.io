from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json, os, re, hashlib, base64, gzip
import time, threading
from collections import OrderedDict
from functools import lru_cache
_limits=OrderedDict()
_limit_lock=threading.Lock()
def allow_auth(key):
    now=time.monotonic()
    with _limit_lock:
        start,count=_limits.get(key,(now,0))
        if now-start>=60: start,count=now,0
        if count>=8: return False
        _limits[key]=(start,count+1)
        _limits.move_to_end(key)
        while len(_limits)>10000: _limits.popitem(last=False)
        return True
def auth_retry_after(path,email):
    """Separate account limits from a bounded service-wide budget.
    Check both counters atomically without consuming attempts when blocked.
    """
    now=time.monotonic()
    digest=hashlib.sha256(email.encode()).hexdigest()
    buckets=[(("auth-account",path,digest),8),(("auth-service",path),60)]
    with _limit_lock:
        pending=[]
        retry=0
        for key,limit in buckets:
            start,count=_limits.get(key,(now,0))
            if now-start>=60: start,count=now,0
            if count>=limit: retry=max(retry,max(1,int(60-(now-start))+1))
            pending.append((key,start,count))
        if retry: return retry
        for key,start,count in pending:
            _limits[key]=(start,count+1)
            _limits.move_to_end(key)
        while len(_limits)>10000: _limits.popitem(last=False)
    return 0
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, urlencode
from html import escape
@lru_cache(maxsize=4)
def versioned_ui_asset(name):
    # Deployment files are immutable; content hash prevents mixed UI revisions.
    digest=hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()[:16]
    return ("/"+name+"?v="+digest).encode("ascii")

@lru_cache(maxsize=4)
def compressed_page(body):
    return gzip.compress(body,compresslevel=5,mtime=0)

def accepts_gzip(value):
    choices={}
    for item in value.split(","):
        name,*params=item.strip().lower().split(";")
        quality=1.0
        for param in params:
            key,sep,val=param.strip().partition("=")
            if key=="q" and sep:
                try: quality=float(val)
                except ValueError: quality=0.0
        choices[name.strip()]=quality if 0<=quality<=1 else 0.0
    return choices.get("gzip",choices.get("*",0))>0

def dashboard_shell(body):
    if b'</style>' not in body or not body.rstrip().endswith(b'</html>'):
        return body
    body=body.replace(b'</style>',b'</style><link rel="stylesheet" href="'+versioned_ui_asset("academy-shell.css")+b'">',1)
    head,_,tail=body.rpartition(b'</html>')
    return head+b'<script src="'+versioned_ui_asset("academy-shell.js")+b'"></script></html>'+tail

AURORA_PAGES={"/","/dashboard","/free-ai","/creator-suite","/ai-workspace","/support","/command-center","/agency","/creator-analytics","/client-portal","/production-cost","/marketplace","/hire","/animation-studio","/music-studio","/website-builder","/automation-studio","/design-studio","/voice-studio","/local-media","/graduate-showcase"}

def aurora_shell(body):
    if b'</style>' not in body or not body.rstrip().endswith(b'</html>'):
        return body
    body=body.replace(b'</style>',b'</style><link rel="stylesheet" href="'+versioned_ui_asset("academy-aurora.css")+b'">',1)
    head,_,tail=body.rpartition(b'</html>')
    return head+b'<script src="'+versioned_ui_asset("academy-aurora.js")+b'"></script></html>'+tail

# The public static dashboard is identical for all visitors; cache only two content variants.
# The entire immutable HTML is the cache key, so edited scripts always get new hashes.
@lru_cache(maxsize=2)
def dashboard_csp(body):
    text=body.decode("utf-8").replace("\r\n","\n").replace("\r","\n")
    scripts=re.findall(r"<script>(.*?)</script>",text,re.S)
    hashes=["'sha256-"+base64.b64encode(hashlib.sha256(s.encode()).digest()).decode()+"'" for s in scripts]
    return "default-src 'none'; script-src 'self' "+" ".join(hashes)+"; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src blob:; connect-src 'self' https://*.amazonaws.com; manifest-src 'self'; worker-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'"

class BoundedHTTPServer(ThreadingHTTPServer):
    # One small service, bounded thread and database connection pressure.
    daemon_threads=True
    def __init__(self,*args,**kwargs):
        self.slots=threading.BoundedSemaphore(16)
        self.startup_ready=True
        super().__init__(*args,**kwargs)
    def service_actions(self):
        # BaseServer invokes this on its regular serve_forever polling loop.
        # No background worker, external service or additional paid resources.
        if self.startup_ready:
            from higgsfield_studio import prune_expired
            prune_expired()
        super().service_actions()
    def process_request(self,request,client_address):
        if not self.slots.acquire(blocking=False):
            from system_monitor import metrics
            metrics.record("system",503)
            try:
                request.settimeout(1)
                request.sendall(b"HTTP/1.1 503 Service Unavailable\r\nConnection: close\r\nCache-Control: no-store\r\nRetry-After: 2\r\nContent-Length: 0\r\n\r\n")
            except OSError:
                pass
            self.shutdown_request(request)
            return
        try:
            super().process_request(request,client_address)
        except BaseException:
            self.slots.release()
            raise
    def process_request_thread(self,request,client_address):
        try:
            super().process_request_thread(request,client_address)
        finally:
            self.slots.release()

# Public, static discovery pages; the authenticated application stays separate.
APP_ORIGIN="https://zer0life-academy.onrender.com"
MARKETING_ORIGIN="https://academy.zer0lifelabs.com"
def seo_origin():
    # Enable only after the owner has verified DNS and HTTPS in Render.
    return MARKETING_ORIGIN if os.getenv("ACADEMY_PUBLIC_DOMAIN_READY")=="true" else APP_ORIGIN
SEO_COPY={
    "en":("Learn AI from zero","Practical AI training in four languages. Start with a free first day.","Explore AI agents, digital humans, film production, website and app development, and freelance skills. The curriculum covers up to 45 days, depending on your plan.","Start free","Sign in","Terms and privacy","EN"),
    "ru":("Освой искусственный интеллект с нуля","Практическое обучение ИИ на четырёх языках. Первый день бесплатно.","Изучай AI-агентов, цифровых персонажей, создание фильмов, сайтов и приложений, навыки фриланса. Программа до 45 дней в зависимости от пакета.","Начать бесплатно","Войти","Условия и конфиденциальность","RU"),
    "uk":("Опануй штучний інтелект з нуля","Практичне навчання ШІ чотирма мовами. Перший день безкоштовно.","Вивчай AI-агентів, цифрових персонажів, створення фільмів, сайтів і застосунків, навички фрилансу. Програма до 45 днів залежно від пакета.","Почати безкоштовно","Увійти","Умови та конфіденційність","UK"),
    "pl":("Naucz się sztucznej inteligencji od podstaw","Praktyczna nauka AI w czterech językach. Pierwszy dzień za darmo.","Poznaj agentów AI, cyfrowe postacie, produkcję filmową, tworzenie stron i aplikacji oraz freelancing. Program trwa do 45 dni w zależności od pakietu.","Zacznij bezpłatnie","Zaloguj się","Warunki i prywatność","PL")
}
SEO_PATHS={"/learn/"+lang for lang in SEO_COPY}
SEO_RESOURCES=SEO_PATHS|{"/robots.txt","/sitemap.xml"}
PRESALE_SITE="https://zer0lifelabs.com/"
PRESALE_COPY={
    "en":("ZRL Presale","Participation is optional and separate from Academy enrollment. Visit the Zer0Life Labs website to check availability, eligibility, terms and risks. Token purchases can lose their entire value. No investment return is guaranteed. Academy does not process presale payments.","Open Zer0Life Labs","Back to Academy"),
    "ru":("ZRL Presale","Участие добровольное и не связано с оплатой обучения. На сайте Zer0Life Labs проверьте доступность, условия, ограничения и риски. Покупка токенов может привести к полной потере средств. Доход не гарантирован. Академия не принимает оплату за токены.","Перейти на Zer0Life Labs","Вернуться в академию"),
    "uk":("ZRL Presale","Участь добровільна й не пов’язана з оплатою навчання. На сайті Zer0Life Labs перевірте доступність, умови, обмеження та ризики. Купівля токенів може призвести до повної втрати коштів. Дохід не гарантовано. Академія не приймає оплату за токени.","Перейти на Zer0Life Labs","Повернутися до академії"),
    "pl":("ZRL Presale","Udział jest dobrowolny i niezależny od opłaty za naukę. Na stronie Zer0Life Labs sprawdź dostępność, warunki, ograniczenia i ryzyko. Zakup tokenów może prowadzić do utraty wszystkich środków. Zysk nie jest gwarantowany. Akademia nie przyjmuje płatności za tokeny.","Przejdź do Zer0Life Labs","Wróć do Akademii")
}
def presale_document(query):
    lang=query.get("lang",["en"])[0]
    if lang not in PRESALE_COPY: lang="en"
    title,description,cta,back=PRESALE_COPY[lang]
    nav=" ".join(f'<a href="/zrl-presale?lang={l}" lang="{l}">{l.upper()}</a>' for l in PRESALE_COPY)
    return f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>{title} | Zer0Life Academy AI</title><link rel="icon" href="/academy-icon.svg"><style>body{{margin:0;background:#0d0f19;color:#f5f4ff;font:18px/1.65 system-ui}}main{{max-width:680px;margin:auto;padding:28px}}a{{color:#c6b8ff}}nav a{{margin-right:16px}}.cta{{display:inline-block;background:#b9a6ff;color:#141123;padding:12px 24px;border-radius:12px;font-weight:700;text-decoration:none}}</style></head><body><main><nav>{nav}</nav><p>ZER0LIFE ECOSYSTEM</p><h1>{title}</h1><p>{escape(description)}</p><p><a class="cta" href="{PRESALE_SITE}" rel="noopener noreferrer">{escape(cta)}</a></p><p><a href="{APP_ORIGIN}/dashboard?lang={lang}">{escape(back)}</a></p></main></body></html>'.encode("utf-8")

def google_verification_tag():
    # The owner supplies only the public verification token through Render.
    token=os.getenv("ACADEMY_GOOGLE_SITE_VERIFICATION","").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,256}",token):
        return ""
    return '<meta name="google-site-verification" content="'+token+'">'
    
def explicit_dashboard_document(body, verification=""):
    """Emit real head/body boundaries before the first visible dashboard element."""
    opening=b'<html lang="en">'
    if not body.startswith(b'<!doctype html>'+opening):
        raise RuntimeError("Unexpected dashboard document opening")
    head,marker,rest=body.partition(b"<header>")
    if not marker or b"</style>" not in head:
        raise RuntimeError("Unexpected dashboard head boundary")
    head=head.replace(opening,opening+b"<head>"+verification.encode("ascii"),1)
    return head+b"</head><body>"+marker+rest.removesuffix(b"</html>")+b"</body></html>"

def landing_parameters(query):
    from acquisition import SOURCES
    aliases={"google":"other","googleads":"other","google_ads":"other","ig":"instagram","fb":"facebook"}
    def normalized(key):
        raw=query.get(key,[""])[0].lower()
        return aliases.get(raw,raw)
    source=normalized("campaign")
    if source not in SOURCES:
        source=normalized("utm_source")
    params={}
    if source in SOURCES: params["campaign"]=source
    ref=query.get("ref",[""])[0]
    if re.fullmatch(r"[0-9a-f]{24}",ref): params["ref"]=ref
    return params

def ga4_measurement_id():
    value=os.getenv("ACADEMY_GA4_MEASUREMENT_ID","").strip()
    return value if os.getenv("ACADEMY_GA4_ENABLED")=="true" and re.fullmatch(r"G-[A-Z0-9]{4,20}",value) else ""

ANALYTICS_COPY={
    "en":("Optional Google Analytics","Allow usage measurement with Google Analytics cookies. Advertising personalization stays disabled. You can decline and still use the site.","Allow analytics","Decline / withdraw"),
    "ru":("Необязательная аналитика Google","Разрешить измерение посещений с помощью cookies Google Analytics. Персонализация рекламы отключена. Отказ не ограничивает доступ к сайту.","Разрешить аналитику","Отказаться / отозвать"),
    "uk":("Необов’язкова аналітика Google","Дозвольте вимірювання відвідувань за допомогою cookies Google Analytics. Персоналізацію реклами вимкнено. Відмова не обмежує доступ.","Дозволити аналітику","Відхилити / відкликати"),
    "pl":("Opcjonalna analityka Google","Zezwól na pomiar odwiedzin za pomocą plików cookie Google Analytics. Personalizacja reklam jest wyłączona. Odmowa nie ogranicza dostępu.","Zezwól na analitykę","Odmów / wycofaj")
}
# No Google script or network requests before explicit opt-in on a public page.
GA4_SCRIPT="""(function(){
 const box=document.getElementById('optionalAnalytics'), id=box.dataset.measurement;
 const yes=document.getElementById('allowAnalytics'), no=document.getElementById('denyAnalytics');
 let loaded=false,allowed=false;
 yes.onclick=function(){
  if(allowed)return;
  allowed=true;yes.disabled=true;window['ga-disable-'+id]=false;
  window.dataLayer=window.dataLayer||[];window.gtag=function(){window.dataLayer.push(arguments)};
  if(!loaded){
   gtag('consent','default',{analytics_storage:'denied',ad_storage:'denied',ad_user_data:'denied',ad_personalization:'denied'});
   gtag('consent','update',{analytics_storage:'granted',ad_storage:'denied',ad_user_data:'denied',ad_personalization:'denied'});
   gtag('js',new Date());
   gtag('config',id,{send_page_view:false,allow_google_signals:false,allow_ad_personalization_signals:false,page_location:location.origin+location.pathname,page_referrer:'',cookie_domain:'none'});
   const script=document.createElement('script');script.async=true;script.src='https://www.googletagmanager.com/gtag/js?id='+encodeURIComponent(id);document.head.appendChild(script);loaded=true;
  }else{gtag('consent','update',{analytics_storage:'granted'});}
  gtag('event','page_view',{page_location:location.origin+location.pathname,page_referrer:''});
 };
 no.onclick=function(){
  allowed=false;yes.disabled=false;window['ga-disable-'+id]=true;
  if(loaded&&window.gtag)gtag('consent','update',{analytics_storage:'denied',ad_storage:'denied',ad_user_data:'denied',ad_personalization:'denied'});
  for(const entry of document.cookie.split(';')){
   const name=entry.trim().split('=')[0];
   if(/^_ga(?:_|$)/.test(name))document.cookie=name+'=; Max-Age=0; path=/; SameSite=Lax; Secure';
  }
 };
})();"""

def analytics_markup(lang,query,measurement):
    # No third-party tag on referral links or URLs containing query parameters.
    # First-party registration source attribution is still available.
    if not measurement or query: return ""
    title,description,allow,deny=ANALYTICS_COPY[lang]
    return (f'<section id="optionalAnalytics" data-measurement="{measurement}" aria-label="{escape(title,quote=True)}">'
            f'<h2>{escape(title)}</h2><p>{escape(description)}</p>'
            f'<button type="button" id="allowAnalytics">{escape(allow)}</button> '
            f'<button type="button" id="denyAnalytics">{escape(deny)}</button>'
            '</section><script>'+GA4_SCRIPT+'</script>')

def seo_document(path,query=None):
    query=query or {}
    params=landing_parameters(query)
    SEO_ORIGIN=seo_origin()
    if path=="/robots.txt":
        return "text/plain; charset=utf-8",("User-agent: *\\nAllow: /\\nSitemap: "+SEO_ORIGIN+"/sitemap.xml\\n").encode()
    if path=="/sitemap.xml":
        urls="".join("<url><loc>"+SEO_ORIGIN+"/learn/"+lang+"</loc></url>" for lang in SEO_COPY)
        return "application/xml; charset=utf-8",('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'+urls+"</urlset>").encode()
    lang=path.rsplit("/",1)[1]
    title,description,details,cta,login,legal,_=SEO_COPY[lang]
    alternates="".join(f'<link rel="alternate" hreflang="{l}" href="{SEO_ORIGIN}/learn/{l}">' for l in SEO_COPY)
    alternates+=f'<link rel="alternate" hreflang="x-default" href="{SEO_ORIGIN}/learn/en">'
    suffix=("?"+urlencode(params)) if params else ""
    nav=" ".join(f'<a href="/learn/{l}{escape(suffix,quote=True)}" lang="{l}">{w[6]}</a>' for l,w in SEO_COPY.items())
    signup_query=escape(urlencode({"lang":lang,**params}),quote=True)
    analytics=analytics_markup(lang,query,ga4_measurement_id())
    page=f'''<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(title)} | Zer0Life Academy AI</title>{google_verification_tag()}<meta name="description" content="{escape(description,quote=True)}"><link rel="canonical" href="{SEO_ORIGIN}{path}">{alternates}<link rel="icon" href="/academy-icon.svg"><meta property="og:title" content="{escape(title,quote=True)} | Zer0Life Academy AI"><meta property="og:description" content="{escape(description,quote=True)}"><meta property="og:url" content="{SEO_ORIGIN}{path}"><meta property="og:type" content="website"><style>body{{margin:0;background:#0d0f19;color:#f5f4ff;font:18px/1.65 system-ui}}main,header,footer{{max-width:780px;margin:auto;padding:28px}}header{{display:flex;justify-content:space-between;flex-wrap:wrap;gap:12px}}a{{color:#c6b8ff}}nav a{{margin-right:12px}}h1{{font-size:clamp(34px,7vw,64px);line-height:1.13}}.cta{{display:inline-block;background:#b9a6ff;color:#141123;padding:12px 24px;border-radius:12px;font-weight:700;text-decoration:none}}small{{color:#bcb8d0}}</style></head><body><header><strong>ZER0LIFE ACADEMY AI</strong><nav>{nav}</nav></header><main><small>EARLY ACCESS</small><h1>{escape(title)}</h1><p>{escape(description)}</p><p>{escape(details)}</p><p><a class="cta" href="{APP_ORIGIN}/signup?{signup_query}">{escape(cta)}</a> &nbsp; <a href="{APP_ORIGIN}/dashboard?lang={lang}">{escape(login)}</a></p>{analytics}</main><footer><a href="{APP_ORIGIN}/legal">{escape(legal)}</a></footer></body></html>'''
    return "text/html; charset=utf-8",page.encode("utf-8")

# Only actual Academy document routes can serve the startup page. API clients,
# subresource requests and form submissions keep the regular JSON response.
# Local AI pages use separate, narrow policies. Browser inference never needs
# Academy account, payment or support APIs. CDN access is limited to the
# isolated Whisper document and the image inference worker.
_LOCAL_MODEL_ORIGINS="https://cdn.jsdelivr.net https://huggingface.co https://*.huggingface.co https://*.hf.co"
_LOCAL_STATIC_POLICY="default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'"
_WHISPER_POLICY=("sandbox allow-scripts allow-downloads; default-src 'none'; "
    "script-src 'self' https://cdn.jsdelivr.net 'wasm-unsafe-eval'; style-src 'unsafe-inline'; "
    f"connect-src {_LOCAL_MODEL_ORIGINS}; worker-src blob:; media-src blob:; img-src data: blob:; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'")
_BACKGROUND_POLICY=("sandbox allow-scripts allow-downloads; default-src 'none'; "
    "script-src 'self' https://cdn.jsdelivr.net 'wasm-unsafe-eval'; style-src 'unsafe-inline'; "
    f"connect-src {_LOCAL_MODEL_ORIGINS}; worker-src blob:; img-src blob: data:; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'")
LOCAL_AI_DOCUMENTS={
    "/whisper-lab":("whisper-lab.html","text/html; charset=utf-8",_WHISPER_POLICY,None),
    "/background-lab":("background-lab.html","text/html; charset=utf-8",_BACKGROUND_POLICY,None),
    "/local-ai-labs":("local-ai-labs.html","text/html; charset=utf-8",_LOCAL_STATIC_POLICY,None),
}
LOCAL_AI_ASSETS={
    "/whisper-lab.js":("whisper-lab.js","application/javascript; charset=utf-8",None,None),
    "/background-lab.js":("background-lab.js","application/javascript; charset=utf-8",None,None),
    "/local-ai-labs-starter.py":("local-ai-labs-starter.py","text/plain; charset=utf-8",None,"local-ai-labs-starter.py"),
}
LOCAL_AI_RESOURCES=LOCAL_AI_DOCUMENTS | LOCAL_AI_ASSETS

STARTUP_BROWSER_PAGES=(AURORA_PAGES-{'/','/dashboard'}) | {
    '/signup','/legal','/downloads','/reviews','/veyra-lab','/openmvs-lab',
    '/openmotion-lab','/marketplace-preview','/zrl-presale','/blender-lab',
} | LOCAL_AI_DOCUMENTS.keys()
STARTUP_TEXT={
    'en':('Starting Academy','This page will open automatically when the Academy is ready.','Retry now','Still starting. You can try again below.'),
    'ru':('Академия запускается','Страница откроется автоматически, когда Академия будет готова.','Повторить сейчас','Запуск занимает больше времени. Попробуйте ещё раз.'),
    'uk':('Академія запускається','Сторінка відкриється автоматично, коли Академія буде готова.','Спробувати ще раз','Запуск триває довше. Спробуйте ще раз.'),
    'pl':('Akademia się uruchamia','Strona otworzy się automatycznie, gdy Akademia będzie gotowa.','Spróbuj teraz','Uruchamianie trwa dłużej. Spróbuj ponownie.'),
}
STARTUP_RETRY_SCRIPT="""let tries=0;
async function check(){
    const controller=new AbortController();
    const timeout=setTimeout(()=>controller.abort(),3000);
    try {
        const response=await fetch('/ready',{cache:'no-store',credentials:'omit',
            headers:{Accept:'application/json'},signal:controller.signal});
        if(response.ok && (await response.json()).database===true){
            window.location.reload();
            return;
        }
    } catch {}
    finally {clearTimeout(timeout);}
    if(++tries<12) setTimeout(check,4000);
    else document.getElementById('startup-status').textContent=document.body.dataset.waiting;
}
setTimeout(check,4000);
"""
STARTUP_RETRY_HASH=base64.b64encode(hashlib.sha256(STARTUP_RETRY_SCRIPT.encode()).digest()).decode()

class Handler(BaseHTTPRequestHandler):
    timeout=15
    def send_response(self,code,message=None):
        from system_monitor import metrics,group
        if self.command in ("GET","POST"):
            metrics.record(group(self.path),code)
        super().send_response(code,message)
    def log_request(self,code="-",size="-"):
        # Do not put query strings, referral codes or supplied path data in logs.
        self.log_message("request %s %s",self.command,code)
    def end_headers(self):
        # Only dedicated public discovery pages may be indexed. Robots is not access control.
        try: public=urlsplit(self.path).path in SEO_RESOURCES
        except ValueError: public=False
        if not public and not any(h.startswith(b'X-Robots-Tag:') for h in self._headers_buffer):
            self.send_header("X-Robots-Tag","noindex, nofollow")
        self.send_header("X-Content-Type-Options","nosniff")
        if not any(h.lower().startswith(b"referrer-policy:") for h in self._headers_buffer):
            self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Permissions-Policy","geolocation=(), camera=(), microphone=(), payment=(), usb=()")
        super().end_headers()
    def respond(self,status,data):
        body=json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type","application/json")
        if status==429 and type(data.get("retry_after")) is int:
            self.send_header("Retry-After",str(data["retry_after"]))
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def startup_browser_response(self):
        query=urlsplit(self.path).query
        try: lang=parse_qs(query,max_num_fields=64).get('lang',['en'])[0].lower()
        except ValueError: lang='en'
        if lang not in STARTUP_TEXT: lang='en'
        title,message,again,waiting=(escape(value,quote=True) for value in STARTUP_TEXT[lang])
        # Do not reflect the request URL or referral data into HTML or JS.
        # An empty same-document href and location.reload() keep path and query.
        body=(f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
              '<meta name="viewport" content="width=device-width, initial-scale=1">'
              f'<title>{title} | Zer0Life Academy</title>'
              '<style>body{margin:0;min-height:100vh;display:grid;place-items:center;'
              'background:#151121;color:#f0e7ff;font:16px system-ui}main{max-width:460px;'
              'padding:28px}h1{font-size:26px}p{line-height:1.6}a{color:#ccb2ff;'
              'display:inline-block;padding:12px 0}</style></head>'
              f'<body data-waiting="{waiting}"><main><small>Zer0Life Academy</small>'
              f'<h1>{title}</h1><p id="startup-status" role="status">{message}</p>'
              f'<a href="">{again}</a></main><script>{STARTUP_RETRY_SCRIPT}</script></body></html>').encode()
        self.send_response(503)
        self.send_header('Content-Type','text/html; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Retry-After','8')
        self.send_header('Vary','Accept, Sec-Fetch-Mode, Sec-Fetch-Dest')
        self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; "
            f"script-src 'sha256-{STARTUP_RETRY_HASH}'; connect-src 'self'; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def startup_response(self,path):
        if self.command=="GET" and path in ("/","/dashboard"):
            body=('<!doctype html><html lang="en"><head><meta charset="utf-8">'+
                  (google_verification_tag() if path=="/" else "")+
                  '<meta name="viewport" content="width=device-width,initial-scale=1">'
                  '<meta http-equiv="refresh" content="8"><title>Zer0Life Academy</title>'
                  '<style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#151121;color:#f0e7ff;font:16px system-ui}main{max-width:460px;padding:28px}h1{font-size:26px}p{line-height:1.6}a{color:#ccb2ff}small{color:#c2b2dd}</style>'
                  '</head><body><main><small>ZER0LIFE / ACADEMY</small><h1>Starting Academy</h1>'
                  '<p>Сервер запускается и проверяет безопасность. Страница обновится автоматически.</p>'
                  '<p>The server is starting and checking readiness. This page refreshes automatically.</p>'
                  '<a href="/dashboard?view=classic">Classic mode / Без 3D</a></main></body></html>').encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type","text/html; charset=utf-8")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.command=="GET" and path in STARTUP_BROWSER_PAGES:
            mode=self.headers.get("Sec-Fetch-Mode")
            dest=self.headers.get("Sec-Fetch-Dest")
            accepts_html=any(part.partition(";")[0].strip().lower()=="text/html"
                             for part in self.headers.get("Accept","").split(","))
            if (mode=="navigate" and dest=="document") or (not mode and not dest and accepts_html):
                return self.startup_browser_response()
        self.send_response(503)
        body=b'{"error":"Academy is starting","code":"starting","ready":false,"payments":false}'
        self.send_header("Content-Type","application/json")
        self.send_header("Cache-Control","no-store")
        self.send_header("Retry-After","8")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def signup_page(self, params, code=None, created=False, status=200):
        # A small native HTML form is independent of every dashboard script.
        lang=params.get("lang","en")
        words={
            "en":("Create account","First name","Last name","Email","Password (12–128 characters)","Sign in","Account created. You can now sign in.","Try again; check your details.","Registration is closed.","Too many attempts. Try again later.","Service temporarily unavailable. Try again later.","Invalid invitation link."),
            "ru":("Создать аккаунт","Имя","Фамилия","Email","Пароль (12–128 символов)","Войти","Аккаунт создан. Теперь можно войти.","Проверьте данные и повторите попытку. Если аккаунт уже создан, попробуйте войти.","Регистрация закрыта.","Слишком много попыток. Попробуйте позже.","Сервис временно недоступен. Попробуйте позже.","Некорректная ссылка приглашения."),
            "uk":("Створити акаунт","Ім’я","Прізвище","Email","Пароль (12–128 символів)","Увійти","Акаунт створено. Тепер можна увійти.","Перевірте дані та спробуйте ще раз.","Реєстрацію закрито.","Забагато спроб. Спробуйте пізніше.","Сервіс тимчасово недоступний.","Некоректне посилання запрошення."),
            "pl":("Utwórz konto","Imię","Nazwisko","E-mail","Hasło (12–128 znaków)","Zaloguj się","Konto utworzone. Możesz się zalogować.","Sprawdź dane i spróbuj ponownie.","Rejestracja zamknięta.","Za dużo prób. Spróbuj później.","Usługa chwilowo niedostępna.","Nieprawidłowy link zaproszenia.")
        }
        if lang not in words: lang="en"
        w=words[lang]
        message=w[6] if created else (w[{"registration_closed":8,"rate_limit":9,"service":10,"referral":11,"first_name":1,"last_name":2,"email":3,"password":4}.get(code,7)] if code else "")
        message_html='<p role="alert">'+escape(message)+'</p>' if message else ""
        hidden=''.join('<input type="hidden" name="'+key+'" value="'+escape(str(params.get(key,"")),quote=True)+'">' for key in ("lang","referral","campaign_source","hire_source"))
        fields=''.join('<label>'+escape(label)+'<input name="'+key+'" type="'+kind+'" autocomplete="'+auto+'" required maxlength="'+str(limit)+'"'+extra+'></label>' for label,key,kind,auto,limit,extra in (
            (w[1],"first_name","text","given-name",100,""),(w[2],"last_name","text","family-name",100,""),(w[3],"email","email","email",254,""),(w[4],"password","password","new-password",128,' minlength="12"')))
        form='' if created else '<form method="post" action="/signup" accept-charset="UTF-8">'+hidden+fields+'<button type="submit">'+escape(w[0])+'</button></form>'
        login='/dashboard?view=classic&amp;lang='+lang
        body=('<!doctype html><html lang="'+lang+'"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Zer0Life Academy</title><style>body{margin:0;background:#10101c;color:#f5f4ff;font:16px system-ui}main{max-width:440px;margin:48px auto;padding:24px}form,label{display:grid;gap:8px}form{gap:16px}input,button{box-sizing:border-box;width:100%;padding:14px;border:1px solid #62578a;border-radius:10px;font:inherit}input{background:#202034;color:white}button{background:#b1a1ff;color:#151125;font-weight:bold}a{color:#c6baff}p[role=alert]{padding:12px;border:1px solid #62578a;border-radius:10px}</style><main><small>ZER0LIFE / AI CREATOR ACADEMY</small><h1>'+escape(w[0])+'</h1>'+message_html+form+'<p><a href="'+login+'">'+escape(w[5])+'</a></p></main></html>').encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type","text/html; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        # Native same-origin POSTs need a non-opaque Origin. Do not send a referrer off-site.
        self.send_header("Referrer-Policy","same-origin")
        self.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def signup(self):
        sources={"direct","telegram","instagram","youtube","linkedin","facebook","tiktok","x","partner","other"}
        if self.command=="GET":
            q=parse_qs(urlsplit(self.path).query)
            get=lambda k:q.get(k,[""])[0]
            ref=get("ref")
            return self.signup_page({"lang":get("lang"),"referral":ref if re.fullmatch(r"[0-9a-f]{24}",ref) else "",
                "campaign_source":landing_parameters(q).get("campaign",""),
                "hire_source":(get("src") if get("src") in sources else "direct") if get("module")=="jobs" and get("intent")=="post" else ""})
        # Same-origin, bounded native POST; reuse the existing validation, release gate and rate limit.
        if self.headers.get("Origin")!=APP_ORIGIN and not (not self.headers.get("Origin") and self.headers.get("Sec-Fetch-Site")=="same-origin"):
            return self.signup_page({}, "service",status=403)
        if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length",[]))!=1 or self.headers.get_content_type()!="application/x-www-form-urlencoded":
            return self.signup_page({},"service",status=400)
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=16384: raise ValueError()
            raw=self.rfile.read(n)
            if len(raw)!=n: raise ValueError()
            data=parse_qs(raw.decode("utf-8"),keep_blank_values=True,strict_parsing=True,max_num_fields=12,errors="strict")
            if any(len(v)!=1 for v in data.values()): raise ValueError()
            body={k:v[0] for k,v in data.items() if k in ("first_name","last_name","email","password","lang","referral","campaign_source","hire_source")}
        except (ValueError,UnicodeError):
            return self.signup_page({},"service",status=400)
        params={k:body.get(k,"") for k in ("lang","referral","campaign_source","hire_source")}
        for k in ("campaign_source","hire_source"):
            body[k]=body.get(k) if body.get(k) in sources else None
        body["referral"]=body.get("referral") or None
        retry=auth_retry_after("/register",body.get("email","").strip().lower()[:254])
        if retry: return self.signup_page(params,"rate_limit",status=429)
        try:
            from api import dispatch
            status,data=dispatch("POST","/register",body,None)
        except Exception:
            return self.signup_page(params,"service",status=503)
        if status==201 and data.get("id"):
            return self.signup_page(params,created=True,status=201)
        return self.signup_page(params,data.get("code") or ("service" if status>=500 else "registration_unavailable"),status=status)
    def marketing_host(self,path):
        """Keep auth, API and passkeys on their original origin."""
        host=self.headers.get("Host","").lower()
        if seo_origin()!=MARKETING_ORIGIN or host not in ("academy.zer0lifelabs.com","academy.zer0lifelabs.com:443"):
            return False
        if self.command in ("GET","HEAD") and path in SEO_RESOURCES|{"/academy-icon.svg","/zrl-presale"}:
            return False
        if self.command in ("GET","HEAD") and path=="/":
            query=parse_qs(urlsplit(self.path).query)
            lang=query.get("lang",["en"])[0]
            if lang not in SEO_COPY: lang="en"
            params=landing_parameters(query)
            self.send_response(302)
            self.send_header("Location","/learn/"+lang+("?"+urlencode(params) if params else ""))
        elif self.command in ("GET","HEAD") and path in ("/dashboard","/signup","/legal"):
            query=parse_qs(urlsplit(self.path).query)
            params=landing_parameters(query)
            lang=query.get("lang",[""])[0]
            if lang in SEO_COPY: params["lang"]=lang
            self.send_response(302)
            self.send_header("Location",APP_ORIGIN+path+("?"+urlencode(params) if params else ""))
        else:
            self.send_response(404)
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Length","0")
        self.end_headers()
        return True
    def presale_page(self):
        body=presale_document(parse_qs(urlsplit(self.path).query))
        self.send_response(200)
        self.send_header("Content-Type","text/html; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        if self.command=="GET": self.wfile.write(body)
    def seo_page(self,path):
        query=parse_qs(urlsplit(self.path).query)
        mime,body=seo_document(path,query)
        self.send_response(200)
        self.send_header("Content-Type",mime)
        self.send_header("Cache-Control","no-store" if query else "public, max-age=300")
        csp="default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
        if path in SEO_PATHS and not query and ga4_measurement_id():
            digest=base64.b64encode(hashlib.sha256(GA4_SCRIPT.encode()).digest()).decode()
            csp=csp.replace("img-src 'self';","img-src 'self' https://*.google-analytics.com;")
            csp+="; script-src 'sha256-"+digest+"' https://www.googletagmanager.com; connect-src https://*.google-analytics.com https://*.analytics.google.com https://*.googletagmanager.com"
        self.send_header("Content-Security-Policy",csp)
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        if self.command=="GET": self.wfile.write(body)
    def blender_lab(self,path):
        starter=path=="/blender-lab-start.blend"
        filename="blender-lab-start.blend" if starter else "blender-lab.html"
        body=Path(__file__).with_name(filename).read_bytes()
        self.send_response(200)
        self.send_header("Content-Type","application/octet-stream" if starter else "text/html; charset=utf-8")
        self.send_header("Cache-Control","no-cache")
        self.send_header("Content-Length",str(len(body)))
        if starter:
            self.send_header("Content-Disposition",'attachment; filename="blender-lab-start.blend"')
        else:
            self.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        if self.command=="GET": self.wfile.write(body)
    def local_ai_resource(self,path):
        filename,mime,policy,download=LOCAL_AI_RESOURCES[path]
        body=Path(__file__).with_name(filename).read_bytes()
        if path=="/background-lab":
            # The worker is a blob inside the document's opaque sandbox origin;
            # it inherits this page's network allowlist, not the account origin.
            source=Path(__file__).with_name("background-lab-worker.js").read_text()
            data=json.dumps(source,ensure_ascii=True).replace("<","\\u003c").encode("ascii")
            body=body.replace(b"<!--BACKGROUND_WORKER_SOURCE-->",b'<script type="application/json" id="background-worker-source">'+data+b'</script>')

        self.send_response(200)
        self.send_header("Content-Type",mime)
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Length",str(len(body)))
        if policy:
            self.send_header("Content-Security-Policy",policy)
        if download:
            self.send_header("Content-Disposition",f'attachment; filename="{download}"')
        self.end_headers()
        if self.command=="GET": self.wfile.write(body)
    def handle_api(self):
        try: path=urlsplit(self.path).path
        except ValueError: return self.respond(400,{"error":"Invalid path"})
        if not self.server.startup_ready:
            return self.startup_response(path)
        if self.marketing_host(path): return
        if path=="/zrl-presale":
            if self.command=="GET": return self.presale_page()
            return self.respond(405,{"error":"Presale is external; no transactions accepted"})
        if self.command=="GET" and path in SEO_RESOURCES:
            return self.seo_page(path)
        if path in LOCAL_AI_RESOURCES:
            if self.command=="GET": return self.local_ai_resource(path)
            return self.respond(405,{"error":"Read-only local AI resource"})
        if path in ("/blender-lab","/blender-lab-start.blend") and self.command=="GET":
            return self.blender_lab(path)
        if path=="/signup" and self.command in ("GET","POST"):
            return self.signup()
        assets={"/academy-aurora.css":("academy-aurora.css","text/css; charset=utf-8"),"/academy-aurora.js":("academy-aurora.js","application/javascript; charset=utf-8"),"/academy-shell.css":("academy-shell.css","text/css; charset=utf-8"),"/academy-shell.js":("academy-shell.js","application/javascript; charset=utf-8"),"/support.js":("support.js","application/javascript; charset=utf-8"),"/module-auth.js":("module-auth.js","application/javascript; charset=utf-8"),"/command-center.js":("command-center.js","application/javascript; charset=utf-8"),"/agency.js":("agency.js","application/javascript; charset=utf-8"),"/creator-analytics.js":("creator-analytics.js","application/javascript; charset=utf-8"),"/client-portal.js":("client-portal.js","application/javascript; charset=utf-8"),"/production-cost.js":("production-cost.js","application/javascript; charset=utf-8"),"/graduate-showcase.js":("graduate-showcase.js","application/javascript; charset=utf-8"),"/local-ai-engine.py":("local-ai-engine.py","application/octet-stream"),"/veyra-lab.js":("veyra-lab.js","application/javascript; charset=utf-8"),"/openmvs-lab.js":("openmvs-lab.js","application/javascript; charset=utf-8"),"/openmvs-runner.py":("openmvs-runner.py","application/octet-stream"),"/openmotion-lab.js":("openmotion-lab.js","application/javascript; charset=utf-8"),"/marketplace-preview.js":("marketplace-preview.js","application/javascript; charset=utf-8"),"/hire.js":("hire.js","application/javascript; charset=utf-8"),"/marketplace.js":("marketplace.js","application/javascript; charset=utf-8"),"/ai-workspace.js":("ai-workspace.js","application/javascript; charset=utf-8"),"/automation-studio.js":("automation-studio.js","application/javascript; charset=utf-8"),"/website-builder.js":("website-builder.js","application/javascript; charset=utf-8"),"/music-studio.js":("music-studio.js","application/javascript; charset=utf-8"),"/animation-studio.js":("animation-studio.js","application/javascript; charset=utf-8"),"/design-studio.js":("design-studio.js","application/javascript; charset=utf-8"),"/voice-studio.js":("voice-studio.js","application/javascript; charset=utf-8"),"/local-media.js":("local-media.js","application/javascript; charset=utf-8"),"/creator-suite.js":("creator-suite.js","application/javascript; charset=utf-8"),"/free-ai.js":("free-ai.js","application/javascript; charset=utf-8"),"/manifest.webmanifest":("manifest.webmanifest","application/manifest+json"),"/academy-icon.svg":("academy-icon.svg","image/svg+xml"),"/academy-sw.js":("academy-sw.js","application/javascript")}
        if self.command=="GET" and path in assets:
            name,mime=assets[path]
            body=Path(__file__).with_name(name).read_bytes()
            etag='"'+hashlib.sha256(body).hexdigest()+'"'
            if self.headers.get("If-None-Match")==etag:
                self.send_response(304)
                self.send_header("ETag",etag)
                self.send_header("Cache-Control","no-cache")
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("ETag",etag)
            self.send_header("Content-Type",mime)
            if path=="/local-ai-engine.py": self.send_header("Content-Disposition",'attachment; filename="zer0life_local_ai.py"')
            if path=="/openmvs-runner.py": self.send_header("Content-Disposition",'attachment; filename="zer0life_openmvs.py"')
            self.send_header("Cache-Control","no-cache")
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path in ("/","/graduate-showcase","/veyra-lab","/openmvs-lab","/openmotion-lab","/dashboard","/downloads","/reviews","/free-ai","/legal","/creator-suite","/local-media","/voice-studio","/design-studio","/animation-studio","/music-studio","/website-builder","/automation-studio","/ai-workspace","/marketplace","/hire","/marketplace-preview","/production-cost","/client-portal","/creator-analytics","/agency","/command-center","/support") and self.command=="GET":
            body=Path(__file__).with_name("support.html" if path=="/support" else "command-center.html" if path=="/command-center" else "agency.html" if path=="/agency" else "creator-analytics.html" if path=="/creator-analytics" else "client-portal.html" if path=="/client-portal" else "production-cost.html" if path=="/production-cost" else "graduate-showcase.html" if path=="/graduate-showcase" else "veyra-lab.html" if path=="/veyra-lab" else "openmvs-lab.html" if path=="/openmvs-lab" else "openmotion-lab.html" if path=="/openmotion-lab" else "marketplace-preview.html" if path=="/marketplace-preview" else "hire.html" if path=="/hire" else "marketplace.html" if path=="/marketplace" else "ai-workspace.html" if path=="/ai-workspace" else "automation-studio.html" if path=="/automation-studio" else "website-builder.html" if path=="/website-builder" else "music-studio.html" if path=="/music-studio" else "animation-studio.html" if path=="/animation-studio" else "design-studio.html" if path=="/design-studio" else "voice-studio.html" if path=="/voice-studio" else "local-media.html" if path=="/local-media" else "creator-suite.html" if path=="/creator-suite" else "legal.html" if path=="/legal" else "free-ai.html" if path=="/free-ai" else "reviews.html" if path=="/reviews" else "downloads.html" if path=="/downloads" else "dashboard.html").read_bytes()
            classic=parse_qs(urlsplit(self.path).query).get("view")==["classic"]
            if path in ("/","/dashboard"):
                query=parse_qs(urlsplit(self.path).query)
                signup_params={k:query[k][0] for k in ("lang","src","module","intent") if k in query and len(query[k][0])<=254}
                signup_params.update(landing_parameters(query))
                signup_query=urlencode(signup_params)
                signup_url=escape("/signup"+("?" + signup_query if signup_query else ""),quote=True).encode("ascii")
                # Optional ecosystem link; no wallet or transaction data passes through Academy.
                presale_lang=query.get("lang",["en"])[0]
                if presale_lang not in PRESALE_COPY: presale_lang="en"
                nav_anchor=b'<button id="paymentHistory"'
                presale_link=(f'<a id="zrlPresaleLink" class="navItem" href="/zrl-presale?lang={presale_lang}" target="_blank" rel="noopener noreferrer"><span aria-hidden="true">◇</span><span>ZRL Presale</span></a>').encode("utf-8")
                body=body.replace(nav_anchor,presale_link+nav_anchor,1)
                # Native registration remains available even if the dashboard JS fails.
                body=body.replace(b'<form id="login">',b'<form id="login" method="post" action="/login">',1)
                body=body.replace(b'<form id="register" hidden novalidate>',b'<form id="register" hidden novalidate method="post" action="/register">',1)
                body=body.replace(b'<section id="auth">',b'<section id="auth"><p style="text-align:center"><a href="'+signup_url+'">Create account / Регистрация (simple form)</a></p>'.encode("utf-8"),1)
                if not classic: body=dashboard_shell(body)
                # Static recovery link stays usable even if optional UI JavaScript fails.
                recovery=(b'<p id="zRecoveryLink" style="text-align:center;font-size:12px;opacity:.78"><a href="/dashboard">Modern interface</a></p>' if classic else
                          b'<p id="zRecoveryLink" style="text-align:center;font-size:12px;opacity:.78"><a href="/dashboard?view=classic">Display options</a></p>')
                body=body.replace(b'</noscript></section><p style="text-align:center">',b'</noscript></section>'+recovery+b'<p style="text-align:center">',1)
            if path in AURORA_PAGES and not classic: body=aurora_shell(body)
            if path in ("/","/dashboard"):
                body=explicit_dashboard_document(body,google_verification_tag() if path=="/" else "")
            self.send_response(200)
            self.send_header("Content-Type","text/html; charset=utf-8")
            if path in ("/","/dashboard"):
                self.send_header("Content-Security-Policy",dashboard_csp(body))
            elif path in ("/graduate-showcase","/client-portal","/creator-analytics","/agency","/command-center","/support"):
                self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
                self.send_header("X-Robots-Tag","noindex, nofollow")
            elif path in ("/marketplace-preview","/production-cost"):
                self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'")
            self.send_header("Cache-Control","no-store")
            self.send_header("Vary","Accept-Encoding")
            if len(body)>=4096 and accepts_gzip(self.headers.get("Accept-Encoding","")):
                body=compressed_page(body)
                self.send_header("Content-Encoding","gzip")
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path=="/health":
            return self.respond(200,{"status":"ok","service":"academy"})
        if not os.getenv("ACADEMY_DATABASE_URL"):
            return self.respond(503,{"ready":False,"payments":False,"error":"Database unavailable"})
        try:
            from api import dispatch
            body={}
            if self.command=="POST":
                if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length",[]))!=1:
                    return self.respond(400,{"error":"Invalid body framing"})
                n=int(self.headers.get("Content-Length","0"))
                if not 0<n<=16384:
                    return self.respond(400,{"error":"Invalid body length"})
                raw=self.rfile.read(n)
                if len(raw)!=n:
                    return self.respond(400,{"error":"Incomplete body"})
                body=json.loads(raw)
                if not isinstance(body,dict):
                    raise ValueError()
            auth=self.headers.get("Authorization","")
            token=auth[7:] if auth.startswith("Bearer ") else None
            if token is not None and len(token)>128:
                return self.respond(403,{"error":"Access denied"})
            if self.command=="POST" and path in ("/account/recovery/enroll","/account/recovery/verify","/recovery/request","/recovery/reset"):
                if self.headers.get("Origin") != APP_ORIGIN or self.headers.get_content_type() != "application/json":
                    return self.respond(403,{"error":"Access denied"})
                if path.startswith("/account/") and not token:
                    return self.respond(403,{"error":"Access denied"})
                if path.startswith("/account/"):
                    key = hashlib.sha256(token.encode()).hexdigest()
                elif path=="/recovery/reset":
                    raw_code = str(body.get("code",""))[:128]
                    key = hashlib.sha256(raw_code.encode(errors="replace")).hexdigest()
                else:
                    key = str(body.get("email","")).strip().lower()[:254]
                retry = auth_retry_after(path,key)
                if retry:
                    return self.respond(429,{"error":"Too many attempts; retry later","retry_after":retry})
            if self.command=="POST" and path in ("/login","/register"):
                email=str(body.get("email","")).strip().lower()[:254]
                if path=="/login": email=email.removeprefix("@")
                retry=auth_retry_after(path,email)
                if retry:
                    return self.respond(429,{"error":"Too many attempts; retry later","code":"rate_limit","retry_after":retry})
            if self.command=="POST" and path in ("/passkeys/login/begin","/passkeys/login/finish","/account/passkeys/begin","/account/passkeys/finish","/account/passkeys/disable"):
                if self.headers.get("Origin")!="https://zer0life-academy.onrender.com":
                    return self.respond(403,{"error":"Access denied"})
                retry=auth_retry_after(path,"passkeys" if path.startswith("/passkeys/") else hashlib.sha256((token or "").encode()).hexdigest())
                if retry: return self.respond(429,{"error":"Too many attempts; retry later","retry_after":retry})
            if self.command=="POST" and path in ("/account/password","/account/mfa/begin","/account/mfa/confirm","/account/mfa/disable","/privacy/export","/privacy/request","/account/passkeys/begin","/account/passkeys/finish","/account/passkeys/disable"):
                from hashlib import sha256
                if not token or not allow_auth((path,sha256(token.encode()).hexdigest())) or not allow_auth((path,"global")):
                    return self.respond(429,{"error":"Too many attempts; retry later"})
            if path.startswith("/marketplace-pay/request/") or path in ("/marketplace-pay/settle","/marketplace-pay/reconcile","/marketplace-pay/admin-reconcile","/marketplace-pay/treasury-preflight"):
                if not allow_auth(("marketplace-payment", "global")):
                    return self.respond(429,{"error":"Too many requests; retry later"})
            status,data=dispatch(self.command,path,body,token)
            return self.respond(status,data)
        except PermissionError:
            return self.respond(403,{"error":"Access denied"})
        except (ValueError,KeyError,TypeError,AttributeError):
            return self.respond(400,{"error":"Invalid request"})
        except Exception:
            return self.respond(503,{"error":"Service unavailable"})
    def do_HEAD(self):
        try: path=urlsplit(self.path).path
        except ValueError:
            self.send_response(400)
            self.end_headers()
            return
        if self.server.startup_ready and self.marketing_host(path): return
        if self.server.startup_ready and path=="/zrl-presale": return self.presale_page()
        if self.server.startup_ready and path in LOCAL_AI_RESOURCES:
            return self.local_ai_resource(path)
        if self.server.startup_ready and path in ("/blender-lab","/blender-lab-start.blend"):
            return self.blender_lab(path)
        if self.server.startup_ready and path=="/academy-icon.svg":
            body=Path(__file__).with_name("academy-icon.svg").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type","image/svg+xml")
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            return
        if self.server.startup_ready and path in SEO_RESOURCES:
            return self.seo_page(path)
        if not self.server.startup_ready and (path in ("/health","/blender-lab","/blender-lab-start.blend") or path in SEO_RESOURCES or path in LOCAL_AI_RESOURCES):
            self.send_response(503)
            self.send_header("Retry-After","8")
            self.end_headers()
            return
        self.send_response(200 if path in ("/","/signup","/health","/graduate-showcase","/veyra-lab","/openmvs-lab","/openmotion-lab","/dashboard","/downloads","/reviews","/free-ai","/legal","/creator-suite","/local-media","/voice-studio","/design-studio","/animation-studio","/music-studio","/website-builder","/automation-studio","/ai-workspace","/marketplace","/hire","/marketplace-preview","/production-cost","/client-portal","/creator-analytics","/agency","/command-center","/support") else 404)
        self.end_headers()
    do_GET=handle_api
    do_POST=handle_api
def release_db_verified():
    commit=os.getenv("RENDER_GIT_COMMIT")
    proof=Path(__file__).with_name(".academy-db-release-check")
    return bool(commit and proof.is_file() and proof.read_text().strip()==commit)

def run_release_db_checks():
    from migrate import prepare_release_schema
    prepare_release_schema()
    import unittest
    from test_accounts_integration import AccountIntegration
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(AccountIntegration))
    if not result.wasSuccessful() or result.testsRun!=1 or result.skipped:
        raise RuntimeError("Account integration check failed")
    from test_checkout_integration import CheckoutIntegration
    checkout_result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(CheckoutIntegration))
    if not checkout_result.wasSuccessful() or checkout_result.testsRun!=1 or checkout_result.skipped:
        raise RuntimeError("Checkout integration check failed")
    from test_launch_integration import LaunchIntegration
    launch_result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(LaunchIntegration))
    if not launch_result.wasSuccessful() or launch_result.testsRun<1 or launch_result.skipped:
        raise RuntimeError("Launch integration check failed")

def initialize():
    from security import security_writes_enabled
    if security_writes_enabled():
        from mfa_storage import _cipher
        _cipher()  # Fail before touching production data if the encryption key is missing or malformed.
    if os.getenv("ACADEMY_DATABASE_URL"):
        import subprocess, sys
        if not (os.getenv("RENDER")=="true" or os.getenv("RENDER_SERVICE_NAME")=="zer0life-academy"):
            subprocess.check_call([sys.executable,"-m","pip","install","-r",str(Path(__file__).with_name("requirements.txt"))])
        from migrate import migrate
        migrate()
        import unittest
        from test_passkeys import PasskeyTests
        passkey_result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(PasskeyTests))
        if not passkey_result.wasSuccessful() or passkey_result.testsRun<5:
            raise RuntimeError("Passkey security checks failed")
        from test_payment_policy import PaymentPolicyTests
        payment_result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(PaymentPolicyTests))
        if not payment_result.wasSuccessful() or payment_result.testsRun<6:
            raise RuntimeError('Payment policy check failed')
        # A successful build-stage DB regression is valid only for this exact release.
        # If Render did not expose the DB during build, keep the full startup gate.
        if not release_db_verified():
            run_release_db_checks()
        else:
            print("Database release checks verified during build",flush=True)
        from database import ready
        if not ready():
            raise RuntimeError("Database readiness check failed")
    from account_recovery import configured as recovery_configured, run as recovery_worker
    if recovery_configured():
        threading.Thread(target=recovery_worker,daemon=True,name="account-recovery").start()
    from certificate_mail import configured,run
    if configured():
        threading.Thread(target=run,daemon=True,name="certificate-email").start()
if __name__=="__main__":
    with BoundedHTTPServer(("0.0.0.0",int(os.environ.get("PORT","10000"))),Handler) as http:
        http.startup_ready=False
        worker=threading.Thread(target=http.serve_forever,daemon=True,name="academy-http")
        worker.start()
        print("Academy HTTP bound; startup checks in progress",flush=True)
        try:
            initialize()
            http.startup_ready=True
            print("Academy startup checks complete; API ready",flush=True)
            from launch_control import log_startup_summary
            log_startup_summary()
            from sol_market_data import log_release_diagnostic
            log_release_diagnostic()
            from sol_owner_pilot import audit_configured_transfer
            audit_configured_transfer()
            worker.join()
        finally:
            http.shutdown()
            worker.join(timeout=5)
