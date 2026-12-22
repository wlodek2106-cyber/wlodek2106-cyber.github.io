"""Release smoke checks on an isolated local HTTP server. No DB or external APIs."""
import http.client
import json
import os
import threading
import unittest
from unittest.mock import patch
from server import Handler,BoundedHTTPServer

PRIVATE={
    "/support":"/support.js",
    "/command-center":"/command-center.js",
    "/agency":"/agency.js",
    "/creator-analytics":"/creator-analytics.js",
    "/client-portal":"/client-portal.js",
    "/graduate-showcase":"/graduate-showcase.js",
}
PUBLIC={
    "/creator-suite":"/creator-suite.js",
    "/marketplace":"/marketplace.js",
    "/hire":"/hire.js",
    "/free-ai":"/free-ai.js",
    "/production-cost":"/production-cost.js",
    "/ai-workspace":"/ai-workspace.js",
    "/local-media":"/local-media.js",
    "/voice-studio":"/voice-studio.js",
    "/design-studio":"/design-studio.js",
    "/animation-studio":"/animation-studio.js",
    "/music-studio":"/music-studio.js",
    "/website-builder":"/website-builder.js",
    "/automation-studio":"/automation-studio.js",
}

class ReleaseSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http=BoundedHTTPServer(("127.0.0.1",0),Handler)
        cls.worker=threading.Thread(target=cls.http.serve_forever,daemon=True)
        cls.worker.start()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()
        cls.worker.join(timeout=5)

    def request(self,path,method="GET",body=None,headers=None):
        conn=http.client.HTTPConnection("127.0.0.1",self.http.server_port,timeout=5)
        try:
            conn.request(method,path,body,headers or {})
            r=conn.getresponse()
            return r.status,{k.lower():v for k,v in r.getheaders()},r.read()
        finally:
            conn.close()

    def test_blender_lab_lessons_and_local_starter(self):
        code,headers,body=self.request("/blender-lab?lang=ru")
        self.assertEqual((code,headers["content-type"]),(200,"text/html; charset=utf-8"))
        self.assertIn("default-src 'none'",headers["content-security-policy"])
        self.assertIn("noindex",headers["x-robots-tag"])
        for anchor in (b'id="model"',b'id="light"',b'id="animation"',b'id="check"'):
            self.assertIn(anchor,body)
        self.assertIn(b'href="/blender-lab-start.blend"',body)
        self.assertIn(b'https://www.blender.org/download/',body)
        self.assertEqual(self.request("/blender-lab","HEAD")[2],b"")
        code,_,body=self.request("/creator-suite.js")
        self.assertEqual(code,200)
        self.assertIn(b'"Blender Lab","blender/blender"',body)
        self.assertIn(b'"/blender-lab"',body)
        code,headers,body=self.request("/blender-lab-start.blend")
        self.assertEqual((code,headers["content-type"]),(200,"application/octet-stream"))
        self.assertIn("attachment",headers["content-disposition"])
        self.assertEqual(len(body),int(headers["content-length"]))
        from pathlib import Path
        self.assertEqual(body,Path(__file__).with_name("blender-lab-start.blend").read_bytes())
        self.assertEqual(self.request("/blender-lab-start.blend","HEAD")[2],b"")
        self.http.startup_ready=False
        try:
            code,headers,body=self.request("/blender-lab",headers={"Accept":"text/html"})
            self.assertEqual((code,headers["content-type"]),(503,"text/html; charset=utf-8"))
            self.assertNotIn(b'id="model"',body)
        finally:
            self.http.startup_ready=True

    def test_local_ai_labs_public_static_and_isolated(self):
        for route in ("/whisper-lab","/background-lab","/local-ai-labs"):
            code,headers,body=self.request(route+"?lang=ru")
            self.assertEqual((code,headers["content-type"]),(200,"text/html; charset=utf-8"))
            self.assertIn("noindex",headers["x-robots-tag"])
            self.assertIn("frame-ancestors 'none'",headers["content-security-policy"])
            self.assertIn("form-action 'none'",headers["content-security-policy"])
            self.assertEqual(self.request(route,"HEAD")[2],b"")
            self.assertEqual(self.request(route,"POST",b"{}")[0],405)
        _,headers,_=self.request("/whisper-lab")
        self.assertIn("sandbox allow-scripts allow-downloads",headers["content-security-policy"])
        self.assertNotIn("allow-same-origin",headers["content-security-policy"])
        self.assertNotIn("connect-src 'self'",headers["content-security-policy"])
        _,headers,_=self.request("/background-lab")
        self.assertIn("sandbox allow-scripts allow-downloads",headers["content-security-policy"])
        self.assertNotIn("allow-same-origin",headers["content-security-policy"])
        self.assertNotIn("connect-src 'self'",headers["content-security-policy"])
        self.assertIn("worker-src blob:",headers["content-security-policy"])
        self.assertIn(b'id="background-worker-source"',self.request("/background-lab")[2])
        for route in ("/whisper-lab.js","/background-lab.js"):
            code,headers,body=self.request(route)
            self.assertEqual((code,headers["content-type"]),(200,"application/javascript; charset=utf-8"))
            self.assertTrue(body)
        code,headers,body=self.request("/local-ai-labs-starter.py")
        self.assertEqual((code,headers["content-type"]),(200,"text/plain; charset=utf-8"))
        self.assertIn("attachment",headers["content-disposition"])
        self.assertIn(b"127.0.0.1",body)
        self.assertEqual(self.request("/local-ai-labs-starter.py","HEAD")[2],b"")
        self.assertIn(b"creator-practice-lab",self.request("/free-ai.js")[2])
        for route in (b"/whisper-lab",b"/background-lab",b"/local-ai-labs#comfy",b"/free-ai#creator-practice-lab"):
            self.assertIn(route,self.request("/creator-suite.js")[2])
        self.http.startup_ready=False
        try:
            for route in ("/whisper-lab","/background-lab","/local-ai-labs"):
                code,headers,_=self.request(route,headers={"Accept":"text/html"})
                self.assertEqual((code,headers["content-type"]),(503,"text/html; charset=utf-8"))
                self.assertEqual(self.request(route,"HEAD")[0],503)
            self.assertEqual(self.request("/background-lab.js")[0],503)
        finally:
            self.http.startup_ready=True

    @patch.dict(os.environ,{"ACADEMY_PUBLIC_DOMAIN_READY":"false"})
    def test_public_discovery_and_indexing(self):
        import xml.etree.ElementTree as ET
        origin="https://zer0life-academy.onrender.com"
        languages=("en","ru","uk","pl")
        code,headers,body=self.request("/robots.txt")
        self.assertEqual(code,200)
        self.assertIn(("Sitemap: "+origin+"/sitemap.xml").encode(),body)
        self.assertIn(b"User-agent: *\\n",body)
        code,headers,body=self.request("/sitemap.xml")
        self.assertEqual(code,200)
        urls=[n.text for n in ET.fromstring(body).iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
        self.assertEqual(set(urls),{origin+"/learn/"+lang for lang in languages})
        for lang in languages:
            path="/learn/"+lang
            code,headers,body=self.request(path,headers={"Host":"untrusted.invalid"})
            self.assertEqual(code,200)
            self.assertNotIn("x-robots-tag",headers)
            self.assertIn(('lang="'+lang+'"').encode(),body)
            self.assertIn((origin+path).encode(),body)
            self.assertIn(('/signup?lang='+lang).encode(),body)
            self.assertNotIn(b"untrusted.invalid",body)
            for alt in languages: self.assertIn(('hreflang="'+alt+'"').encode(),body)
            code,head,payload=self.request(path,"HEAD")
            self.assertEqual((code,payload),(200,b""))
            self.assertEqual(head["content-length"],headers["content-length"])
        for path in ("/","/dashboard","/signup","/command-center","/support","/health"):
            code,headers,body=self.request(path)
            self.assertEqual(code,200)
            self.assertIn("noindex",headers["x-robots-tag"])

    @patch.dict(os.environ,{"ACADEMY_PUBLIC_DOMAIN_READY":"true"})
    def test_optional_marketing_domain(self):
        public="https://academy.zer0lifelabs.com"
        app="https://zer0life-academy.onrender.com"
        host={"Host":"academy.zer0lifelabs.com"}
        code,headers,body=self.request("/?lang=pl",headers=host)
        self.assertEqual((code,headers["location"],body),(302,"/learn/pl",b""))
        code,headers,body=self.request("/learn/pl",headers=host)
        self.assertEqual(code,200)
        self.assertIn((public+"/learn/pl").encode(),body)
        self.assertIn((app+"/signup?lang=pl").encode(),body)
        self.assertIn((app+"/dashboard?lang=pl").encode(),body)
        code,headers,body=self.request("/sitemap.xml",headers=host)
        self.assertEqual(code,200)
        self.assertIn((public+"/learn/en").encode(),body)
        self.assertNotIn(app.encode(),body)
        for route in ("/signup","/dashboard","/legal"):
            code,headers,body=self.request(route,headers=host)
            self.assertEqual((code,headers["location"],body),(302,app+route,b""))
        for route in ("/admin/launch-control","/exams/start","/register"):
            code,headers,body=self.request(route,"POST",b"{}",host)
            self.assertEqual((code,body),(404,b""))
        code,headers,body=self.request("/dashboard",headers={"Host":"zer0life-academy.onrender.com"})
        self.assertEqual(code,200)
        code,headers,body=self.request("/learn/en","HEAD",headers=host)
        self.assertEqual((code,body),(200,b""))

    @patch.dict(os.environ,{"ACADEMY_GOOGLE_SITE_VERIFICATION":"TestToken_abc-123"})
    def test_google_verification_meta(self):
        tag=b'<meta name="google-site-verification" content="TestToken_abc-123">'
        for path in ("/","/?view=classic","/learn/en","/learn/pl"):
            status,headers,body=self.request(path)
            self.assertEqual(status,200)
            self.assertEqual(body.count(tag),1)
            self.assertLess(body.index(b"<head>"),body.index(tag))
            self.assertLess(body.index(tag),body.index(b"</head>"))
            self.assertLess(body.index(b"</head>"),body.index(b"<body>"))
            self.assertLess(body.index(tag),body.index(b"<style>"))
        import gzip
        status,headers,body=self.request("/",headers={"Accept-Encoding":"gzip"})
        self.assertEqual(status,200)
        self.assertEqual(headers["content-encoding"],"gzip")
        body=gzip.decompress(body)
        self.assertIn(tag,body.split(b"<head>",1)[1].split(b"</head>",1)[0])
        self.http.startup_ready=False
        try:
            status,headers,body=self.request("/")
            self.assertEqual(status,200)
            self.assertIn(tag,body.split(b"<head>",1)[1].split(b"</head>",1)[0])
        finally:
            self.http.startup_ready=True
        for path in ("/dashboard","/signup","/command-center","/robots.txt","/sitemap.xml"):
            status,headers,body=self.request(path)
            self.assertEqual(status,200)
            self.assertNotIn(tag,body)
        for invalid in ("",'<script>alert(1)</script>',"a"*257):
            with patch.dict(os.environ,{"ACADEMY_GOOGLE_SITE_VERIFICATION":invalid}):
                for path in ("/","/learn/en"):
                    status,headers,body=self.request(path)
                    self.assertEqual(status,200)
                    self.assertNotIn(b'<meta name="google-site-verification"',body)

    @patch.dict(os.environ,{"ACADEMY_GA4_ENABLED":"false","ACADEMY_PUBLIC_DOMAIN_READY":"false"})
    def test_campaign_landing_attribution(self):
        ref="a"*24
        route="/learn/pl?utm_source=instagram&ref="+ref+"&gclid=discard-me"
        code,headers,body=self.request(route)
        self.assertEqual(code,200)
        self.assertEqual(headers["cache-control"],"no-store")
        self.assertIn(("/signup?lang=pl&amp;campaign=instagram&amp;ref="+ref).encode(),body)
        self.assertIn(("/learn/en?campaign=instagram&amp;ref="+ref).encode(),body)
        self.assertNotIn(b"discard-me",body)
        self.assertIn(b'rel="canonical" href="https://zer0life-academy.onrender.com/learn/pl"',body)
        code,_,body=self.request("/signup?lang=pl&utm_source=google")
        self.assertEqual(code,200)
        self.assertIn(b'name="campaign_source" value="other"',body)
        code,_,body=self.request("/learn/en?ref=invalid-ref&campaign=invalid-channel")
        self.assertEqual(code,200)
        self.assertNotIn(b"invalid-ref",body)
        self.assertNotIn(b"invalid-channel",body)
        with patch.dict(os.environ,{"ACADEMY_PUBLIC_DOMAIN_READY":"true"}):
            code,headers,body=self.request("/?lang=uk&utm_source=google&ref="+ref,headers={"Host":"academy.zer0lifelabs.com"})
            self.assertEqual(code,302)
            self.assertEqual(headers["location"],"/learn/uk?campaign=other&ref="+ref)
            code,headers,body=self.request("/signup?lang=uk&campaign=telegram&ref="+ref,headers={"Host":"academy.zer0lifelabs.com"})
            self.assertEqual(code,302)
            self.assertIn("campaign=telegram&ref="+ref,headers["location"])
            self.assertIn("lang=uk",headers["location"])

    @patch.dict(os.environ,{"ACADEMY_GA4_ENABLED":"true","ACADEMY_GA4_MEASUREMENT_ID":"G-TEST123456"})
    def test_optional_analytics_consent_markup(self):
        import hashlib,base64
        from server import GA4_SCRIPT
        for lang in ("en","ru","uk","pl"):
            code,headers,body=self.request("/learn/"+lang)
            self.assertEqual(code,200)
            self.assertIn(b'id="optionalAnalytics"',body)
            self.assertIn(b'id="allowAnalytics"',body)
            self.assertIn(b'id="denyAnalytics"',body)
            self.assertIn(b"yes.onclick=function()",body)
            self.assertIn(b"no.onclick=function()",body)
            self.assertIn(b"ad_personalization:'denied'",body)
            self.assertNotIn(b'<script src="https://www.googletagmanager.com',body)
            digest=base64.b64encode(hashlib.sha256(GA4_SCRIPT.encode()).digest()).decode()
            self.assertIn("'sha256-"+digest+"'",headers["content-security-policy"])
        for route in ("/learn/en?utm_source=google","/learn/en?ref="+"a"*24,"/dashboard","/signup","/command-center"):
            code,headers,body=self.request(route)
            self.assertEqual(code,200)
            self.assertNotIn(b'id="optionalAnalytics"',body)
            self.assertNotIn("googletagmanager.com",headers.get("content-security-policy",""))
        for env in ({"ACADEMY_GA4_ENABLED":"false"},{"ACADEMY_GA4_MEASUREMENT_ID":"invalid"}):
            with patch.dict(os.environ,env):
                code,headers,body=self.request("/learn/en")
                self.assertEqual(code,200)
                self.assertNotIn(b'id="optionalAnalytics"',body)
                self.assertNotIn("googletagmanager.com",headers["content-security-policy"])

    @patch.dict(os.environ,{"ACADEMY_PUBLIC_DOMAIN_READY":"false"})
    def test_zrl_presale_navigation(self):
        for route in ("/","/dashboard?lang=ru","/dashboard?view=classic&lang=pl"):
            code,headers,body=self.request(route)
            self.assertEqual(code,200)
            self.assertIn(b'id="zrlPresaleLink"',body)
            self.assertIn(b'href="/zrl-presale?lang=',body)
        for lang in ("en","ru","uk","pl"):
            code,headers,body=self.request("/zrl-presale?lang="+lang)
            self.assertEqual(code,200)
            self.assertIn(('lang="'+lang+'"').encode(),body)
            self.assertIn(b'href="https://zer0lifelabs.com/"',body)
            self.assertIn("noindex",headers["x-robots-tag"])
            self.assertIn("form-action 'none'",headers["content-security-policy"])
            self.assertEqual(headers["cache-control"],"no-store")
            self.assertNotIn(b"<form",body)
            self.assertNotIn(b"<script",body)
            code,_,body=self.request("/zrl-presale?lang="+lang,"HEAD")
            self.assertEqual((code,body),(200,b""))
        code,_,body=self.request("/zrl-presale","POST",b"{}")
        self.assertEqual(code,405)
        code,_,body=self.request("/sitemap.xml")
        self.assertEqual(code,200)
        self.assertNotIn(b"zrl-presale",body)

    def test_private_pages_and_assets(self):
        for path,script in PRIVATE.items():
            with self.subTest(page=path):
                code,headers,body=self.request(path+"?lang=ru")
                self.assertEqual(code,200)
                self.assertIn(script.encode(),body)
                self.assertIn("noindex",headers["x-robots-tag"])
                self.assertIn("connect-src 'self'",headers["content-security-policy"])
                self.assertIn("frame-ancestors 'none'",headers["content-security-policy"])
                self.assertEqual(headers["cache-control"],"no-store")
                code,headers,body=self.request(script)
                self.assertEqual(code,200)
                self.assertIn("javascript",headers["content-type"])
                self.assertGreater(len(body),100)
                self.assertTrue(headers.get("etag"))
                code,_,body=self.request(script,headers={"If-None-Match":headers["etag"]})
                self.assertEqual((code,body),(304,b""))
        code,_,body=self.request("/module-auth.js")
        self.assertEqual(code,200)
        self.assertIn(b"/passkeys/login/begin",body)
        self.assertNotIn(b"localStorage",body)

    def test_public_pages_and_assets(self):
        for path,script in PUBLIC.items():
            with self.subTest(page=path):
                code,headers,body=self.request(path)
                self.assertEqual(code,200)
                self.assertEqual(headers["cache-control"],"no-store")
                self.assertIn(script.encode(),body)
                code,headers,body=self.request(script)
                self.assertEqual(code,200)
                self.assertIn("javascript",headers["content-type"])
                self.assertGreater(len(body),100)
        code,headers,body=self.request("/dashboard")
        self.assertEqual(code,200)
        self.assertIn(b"academySidebar",body)
        self.assertIn("frame-ancestors 'none'",headers["content-security-policy"])

    def test_local_teacher_device_and_privacy_controls(self):
        code,_,body=self.request("/free-ai.js")
        self.assertEqual(code,200)
        for marker in (b'localTeacherClear',b'localTeacherStatus',b'loadedId!==$("model").value',
                       b'teacherContext&&q.length>4000',b'confirm(localW()[9])',
                       b'if(!navigator.gpu||!await navigator.gpu.requestAdapter())',
                       b'$("answer").textContent=""',b'localClear.disabled=busy'):
            self.assertIn(marker,body)
        self.assertIn("Локальная модель готова".encode(),body)

    def test_owner_launch_control_panel_asset(self):
        code,_,body=self.request("/command-center.js")
        self.assertEqual(code,200)
        for marker in (b'ownerLaunchControl',b'/admin/network-access',b'access.allowed===true',
                       b'/admin/launch-control',b'ownerSnapshot=null',b'certificate_queue',
                       b'm.registration_open',b'm.marketplace.enabled',b'q.support_required'):
            self.assertIn(marker,body)
        self.assertIn("Центр запуска владельца".encode(),body)

    def test_private_notification_and_session_ui_assets(self):
        code,_,body=self.request("/command-center.js")
        self.assertEqual(code,200)
        self.assertIn(b"data.marketplace_unread",body)
        self.assertIn(b"data?.support_unread",body)
        code,_,body=self.request("/support.js")
        self.assertEqual(code,200)
        self.assertIn(b"sec.active_sessions",body)
        self.assertIn(b"certificateDiagWords",body)

    def test_dashboard_shell_assets(self):
        from server import dashboard_shell,dashboard_csp
        original=b'<html><style>body{}</style><nav id="academyNav"></nav><script>let original=1;</script></html>'
        changed=dashboard_shell(original)
        self.assertIn(b'<script>let original=1;</script>',changed)
        self.assertIn(b'id="academyNav"',changed)
        self.assertEqual(dashboard_csp(original),dashboard_csp(changed))
        self.assertEqual(dashboard_shell(b'invalid'),b'invalid')
        code,headers,body=self.request("/dashboard")
        self.assertEqual(code,200)
        self.assertIn(b'/academy-shell.css',body)
        self.assertIn(b'/academy-shell.js',body)
        for asset,mime in (("/academy-shell.css","text/css"),("/academy-shell.js","javascript")):
            code,headers,body=self.request(asset)
            self.assertEqual(code,200)
            self.assertIn(mime,headers["content-type"])
            self.assertGreater(len(body),1000)
    def test_aurora_assets(self):
        from server import aurora_shell,dashboard_csp
        original=b'<html><style>body{}</style><script>let original=1;</script></html>'
        self.assertEqual(dashboard_csp(original),dashboard_csp(aurora_shell(original)))
        for path in ("/dashboard","/free-ai","/creator-suite","/support","/agency","/production-cost"):
            code,headers,body=self.request(path)
            self.assertEqual(code,200)
            self.assertIn(b'/academy-aurora.css',body)
            self.assertIn(b'/academy-aurora.js',body)
            if "content-security-policy" in headers:
                self.assertIn("style-src 'self'",headers["content-security-policy"])
        for asset,mime in (("/academy-aurora.css","text/css"),("/academy-aurora.js","javascript")):
            code,headers,body=self.request(asset)
            self.assertEqual(code,200)
            self.assertIn(mime,headers["content-type"])
            self.assertGreater(len(body),1000)
    def test_aurora_course_and_mobile_assets(self):
        code,_,script=self.request("/academy-aurora.js")
        self.assertEqual(code,200)
        for marker in (b"zCourseCards",b"zBottomNav",b"button[data-day]",b"dataset.state",b"panel.append(...items)",b"b.disabled"):
            self.assertIn(marker,script)
        code,_,style=self.request("/academy-aurora.css")
        self.assertEqual(code,200)
        for marker in (b"zCourseArt",b"zBottomItem",b"safe-area-inset-bottom",b"zDrawerOpen"):
            self.assertIn(marker,style)
    def test_aurora_public_auth_design(self):
        code,_,body=self.request("/dashboard?lang=ru")
        self.assertEqual(code,200)
        for marker in (b'id="auth"',b'id="login"',b'id="register"',b'id="passkeyLogin"',b'/academy-aurora.js'):
            self.assertIn(marker,body)
        code,_,script=self.request("/academy-aurora.js")
        self.assertEqual(code,200)
        for marker in (b"function authDesign()",b"zAuthArt",b"zAuthMode",b"authDesign();",b"zAuthMfaHint"):
            self.assertIn(marker,script)
        code,_,style=self.request("/academy-aurora.css")
        self.assertEqual(code,200)
        for marker in (b"zAuthHero",b"zAuthCard",b"zAuthMenu",b"zAuthSeal"):
            self.assertIn(marker,style)
    def test_aurora_profile_owner_assets(self):
        code,_,script=self.request("/academy-aurora.js")
        self.assertEqual(code,200)
        for marker in (b"profileDesign()",b"zProfileCard",b"zOwnerHub",b"zOwnerRail",b"owner.hidden",b"allowed(id)",b"accountBadge",b"zAdminMetric"):
            self.assertIn(marker,script)
        code,_,style=self.request("/academy-aurora.css")
        self.assertEqual(code,200)
        for marker in (b"zProfileAvatar",b"zOwnerHub[hidden]",b"zAdminMetric"):
            self.assertIn(marker,style)
    def test_aurora_learning_experience_assets(self):
        code,_,script=self.request("/academy-aurora.js")
        self.assertEqual(code,200)
        for marker in (b"function learningDesign()",b"zLearningMeter",b"zExamMeter",b"zPracticePanel",b"zTutorPanel",b"v.jump.hidden!==allAnswered",b"learningDesign();"):
            self.assertIn(marker,script)
        code,_,style=self.request("/academy-aurora.css")
        self.assertEqual(code,200)
        for marker in (b"zLearningGuide",b"zTeacherCard",b"zExamForm",b"zPracticePanel",b"zTutorPanel"):
            self.assertIn(marker,style)
    def test_aurora_production_center_assets(self):
        code,_,script=self.request("/academy-aurora.js")
        self.assertEqual(code,200)
        for marker in (b"function productionDesign()",b"zProductionHub",b"zLabFiltered",b"/openmvs-lab",b"/openmotion-lab",b"higgsfield",b"productionDesign();"):
            self.assertIn(marker,script)
        code,_,style=self.request("/academy-aurora.css")
        self.assertEqual(code,200)
        for marker in (b"zProductionGrid",b"zLabSearch",b"zLabFiltered"):
            self.assertIn(marker,style)
    def test_compact_launch_assets_and_csp_cache(self):
        from server import dashboard_csp
        original=b"<html><script>let a=1;</script></html>"
        changed=b"<html><script>let a=2;</script></html>"
        dashboard_csp.cache_clear()
        first=dashboard_csp(original)
        self.assertEqual(first,dashboard_csp(original))
        self.assertEqual(dashboard_csp.cache_info().hits,1)
        self.assertNotEqual(first,dashboard_csp(changed))
        self.assertLessEqual(dashboard_csp.cache_info().currsize,2)
        dashboard_csp.cache_clear()
        code,_,script=self.request("/academy-aurora.js")
        self.assertEqual(code,200)
        for marker in (b"compactOverview()",b"aria-controls",b"revealCreatorLabs()",b"zSocialHub",b"zAdminSwitch",b"zAdminReportNav"):
            self.assertIn(marker,script)
        code,_,style=self.request("/academy-aurora.css")
        self.assertEqual(code,200)
        for marker in (b"zCompactBody[hidden]",b"zLabsCollapsed",b"zAdminRail",b"zCommunitySearch"):
            self.assertIn(marker,style)
    def test_launch_registration_and_login_http_contract(self):
        import api
        from uuid import uuid4
        headers={"Content-Type":"application/json"}
        email="qa-"+uuid4().hex+"@example.invalid"
        data={"first_name":" Test ","last_name":" Student ","email":email.upper(),"password":"synthetic-password-123"}
        def post(path,value):
            code,h,body=self.request(path,"POST",json.dumps(value).encode(),headers)
            self.assertEqual(h["cache-control"],"no-store")
            return code,json.loads(body)
        with patch.dict(os.environ,{"ACADEMY_DATABASE_URL":"mock","ACADEMY_REGISTRATION_ENABLED":"false"}),patch.object(api,"ready",return_value=True),patch.object(api,"register",return_value=7001) as register:
            self.assertEqual(post("/register",data)[0],403)
            register.assert_not_called()
            with patch.dict(os.environ,{"ACADEMY_REGISTRATION_ENABLED":"true"}):
                self.assertEqual(post("/register",{**data,"password":"short"})[0],400)
                register.assert_not_called()
                self.assertEqual(post("/register",data),(201,{"id":7001}))
                register.assert_called_once_with(email,data["password"],"Test","Student",None,None,None)
                register.side_effect=ValueError("internal duplicate")
                code,response=post("/register",data)
                self.assertEqual(code,400)
                self.assertEqual(response["code"],"registration_unavailable")
                self.assertNotIn("internal duplicate",str(response))
            with patch.object(api,"login",return_value="synthetic-session") as login:
                self.assertEqual(post("/login",{"email":email,"password":data["password"]}),(200,{"token":"synthetic-session"}))
                login.assert_called_once_with(email,data["password"],None)

    def test_native_signup_http_contract(self):
        import api
        from urllib.parse import urlencode
        from uuid import uuid4
        email="signup-"+uuid4().hex+"@example.invalid"
        password="synthetic-password-123"
        referral="a"*24
        fields={"first_name":" Test ","last_name":" Student ","email":email.upper(),"password":password,"lang":"ru","referral":referral,"campaign_source":"telegram","hire_source":""}
        headers={"Content-Type":"application/x-www-form-urlencoded","Origin":"https://zer0life-academy.onrender.com"}
        code,h,body=self.request("/signup?lang=ru&ref="+referral+"&campaign=telegram")
        self.assertEqual(code,200)
        self.assertIn(b'method="post" action="/signup"',body)
        self.assertIn(referral.encode(),body)
        self.assertIn(b'name="campaign_source" value="telegram"',body)
        self.assertNotIn(b"<script",body)
        self.assertEqual(h["cache-control"],"no-store")
        self.assertIn("form-action 'self'",h["content-security-policy"])
        self.assertEqual(h["referrer-policy"],"same-origin")
        code,h,body=self.request("/dashboard?lang=ru&ref="+referral)
        self.assertEqual(code,200)
        self.assertEqual(h["referrer-policy"],"no-referrer")
        self.assertIn(b'/signup?lang=ru&amp;ref='+referral.encode(),body)
        self.assertIn(b'aria-describedby="loginRecoveryHint"',body)
        def post(data,custom=None):
            return self.request("/signup","POST",urlencode(data).encode(),headers if custom is None else custom)
        with patch.dict(os.environ,{"ACADEMY_DATABASE_URL":"mock","ACADEMY_REGISTRATION_ENABLED":"false"}),patch.object(api,"ready",return_value=True),patch.object(api,"register",return_value=7001) as register:
            self.assertEqual(post(fields)[0],403)
            register.assert_not_called()
            with patch.dict(os.environ,{"ACADEMY_REGISTRATION_ENABLED":"true"}):
                self.assertEqual(post(fields,{**headers,"Origin":"https://example.invalid"})[0],403)
                self.assertEqual(post({**fields,"password":"short"})[0],400)
                register.assert_not_called()
                code,h,body=post(fields)
                self.assertEqual(code,201)
                self.assertIn("Аккаунт создан".encode(),body)
                self.assertNotIn(password.encode(),body)
                self.assertEqual(h["cache-control"],"no-store")
                register.assert_called_once_with(email,password,"Test","Student",referral,None,"telegram")
                register.side_effect=ValueError("private database detail")
                code,_,body=post(fields)
                self.assertEqual(code,400)
                self.assertNotIn(b"private database detail",body)
                self.assertNotIn(password.encode(),body)
            with patch("server.auth_retry_after",return_value=20):
                self.assertEqual(post(fields)[0],429)

    def test_launch_checkout_flags_http_contract(self):
        import api
        import checkout
        from payment_policy import PRICES,course_amount
        headers={"Content-Type":"application/json","Authorization":"Bearer synthetic-session"}
        self.assertEqual(set(PRICES),{"starter","pro","vip","elite"})
        with patch.dict(os.environ,{"ACADEMY_DATABASE_URL":"mock"}),patch.object(api,"ready",return_value=True),patch.object(checkout,"create_invoice",return_value={"id":"fixture"}) as create:
            for ready,enabled in (("false","false"),("true","false"),("false","true")):
                with patch.dict(os.environ,{"ACADEMY_CHECKOUT_READY":ready,"ACADEMY_PAYMENTS_ENABLED":enabled}):
                    code,_,_=self.request("/checkout/create","POST",b'{"plan":"starter"}',headers)
                    self.assertEqual(code,503)
            create.assert_not_called()
            with patch.dict(os.environ,{"ACADEMY_CHECKOUT_READY":"true","ACADEMY_PAYMENTS_ENABLED":"true"}):
                for plan,price in PRICES.items():
                    self.assertEqual(course_amount(plan,False),price*1000000)
                    self.assertEqual(course_amount(plan,True),price*950000)
                    code,_,body=self.request("/checkout/create","POST",json.dumps({"plan":plan}).encode(),headers)
                    self.assertEqual(code,201)
                    self.assertEqual(json.loads(body),{"id":"fixture"})
                    create.assert_called_with("synthetic-session",plan,"USDC")
                code,_,body=self.request("/checkout/create","POST",b'{"plan":"starter","asset":"SOL"}',headers)
                self.assertEqual(code,201)
                create.assert_called_with("synthetic-session","starter","SOL")
            self.assertEqual(create.call_count,5)

    def test_owner_sol_pilot_http_contract(self):
        import api,sol_owner_pilot as pilot
        headers={"Content-Type":"application/json","Authorization":"Bearer synthetic-owner"}
        with patch.dict(os.environ,{"ACADEMY_DATABASE_URL":"mock"}),patch.object(api,"ready",return_value=True),patch.object(pilot,"owner",side_effect=PermissionError("Owner only")),patch.object(pilot,"mainnet_ready") as rpc:
            for method,route,body in (("GET","/admin/sol-pilot",None),("POST","/admin/sol-pilot/create",b'{"consent":true}'),("POST","/admin/sol-pilot/confirm",b'{}')):
                code,_,_=self.request(route,method,body,headers)
                self.assertEqual(code,403)
            rpc.assert_not_called()
        with patch.dict(os.environ,{"ACADEMY_DATABASE_URL":"mock"}),patch.object(api,"ready",return_value=True),patch.object(pilot,"owner",return_value=24),patch.object(pilot,"mainnet_ready") as rpc:
            for body in (b'{}',b'{"consent":false}',b'{"consent":"true"}'):
                code,_,_=self.request("/admin/sol-pilot/create","POST",body,headers)
                self.assertEqual(code,400)
            rpc.assert_not_called()
        code,_,body=self.request("/command-center.js")
        self.assertEqual(code,200)
        for marker in (b'/admin/sol-pilot/create',b'/admin/sol-pilot/confirm',b'consent:true',b'0.001 SOL'):
            self.assertIn(marker,body)

    def test_owner_sol_diagnostic_contract(self):
        import api,partners,sol_market_data
        code,_,body=self.request("/command-center.js")
        self.assertEqual(code,200)
        for marker in (b'/admin/sol-preflight',b'solDiagnosticPanel',b'invoice_issuance_enabled'):
            self.assertIn(marker,body)
        with patch.dict(os.environ,{"ACADEMY_DATABASE_URL":"mock"}),patch.object(api,"ready",return_value=True),patch.object(partners,"owner",side_effect=PermissionError("Owner required")),patch.object(sol_market_data,"release_diagnostic") as preflight:
            code,_,_=self.request("/admin/sol-preflight","POST",b"{}",{"Content-Type":"application/json"})
            self.assertEqual(code,403)
            preflight.assert_not_called()
        fixture={"available":True,"rate":"100","invoice_issuance_enabled":False}
        with patch.dict(os.environ,{"ACADEMY_DATABASE_URL":"mock"}),patch.object(api,"ready",return_value=True),patch.object(partners,"owner",return_value=24),patch.object(sol_market_data,"release_diagnostic",return_value=fixture):
            code,_,body=self.request("/admin/sol-preflight","POST",b"{}",{"Content-Type":"application/json","Authorization":"Bearer synthetic-owner"})
            self.assertEqual(code,200)
            self.assertEqual(json.loads(body),fixture)

    def test_dual_asset_checkout_ui_and_readiness(self):
        import api,checkout
        code,_,body=self.request("/dashboard?view=classic")
        self.assertEqual(code,200)
        for marker in (b'id="paymentAsset"',b'<option value="SOL" disabled',
                       b'id="invoiceCountdown"',b'formatAssetAmount',
                       b'asset==="SOL"?9:6',b'd.assets.includes("SOL")',
                       b'$("payLink").removeAttribute("href")'):
            self.assertIn(marker,body)
        with patch.dict(os.environ,{"ACADEMY_DATABASE_URL":"mock","ACADEMY_CHECKOUT_READY":"true","ACADEMY_PAYMENTS_ENABLED":"true"}),patch.object(api,"ready",return_value=True):
            code,_,body=self.request("/ready")
            self.assertEqual(code,200)
            self.assertEqual(json.loads(body)["assets"],["USDC"])
            with patch.object(checkout,"sol_issuance_ready",return_value=True):
                code,_,body=self.request("/ready")
                self.assertEqual(json.loads(body)["assets"],["USDC","SOL"])

    def test_launch_owner_permission_and_passkey_origin(self):
        import api
        import accounts
        with patch.dict(os.environ,{"ACADEMY_DATABASE_URL":"mock","ACADEMY_ADMIN_ENABLED":"true","ACADEMY_PARTNER_ADMIN_IDS":"7001"}),patch.object(api,"ready",return_value=True),patch.object(accounts,"authenticate") as authenticate:
            authenticate.side_effect=lambda token:{"synthetic-owner":7001,"synthetic-student":7002}.get(token)
            for token,allowed in ((None,False),("synthetic-student",False),("synthetic-owner",True)):
                h={"Authorization":"Bearer "+token} if token else {}
                code,_,body=self.request("/admin/network-access",headers=h)
                self.assertEqual(code,200)
                self.assertEqual(json.loads(body),{"allowed":allowed})
            with patch.dict(os.environ,{"ACADEMY_ADMIN_ENABLED":"false"}):
                code,_,body=self.request("/admin/network-access",headers={"Authorization":"Bearer synthetic-owner"})
                self.assertEqual(json.loads(body),{"allowed":False})
            for route in ("/passkeys/login/begin","/passkeys/login/finish"):
                code,_,_=self.request(route,"POST",b"{}",{"Content-Type":"application/json","Origin":"https://example.invalid"})
                self.assertEqual(code,403)

    def test_launch_exam_answer_contract(self):
        from assessment import prepare_attempt,grade_attempt
        bank=[{"id":str(i),"question":"Synthetic "+str(i),"options":["correct","wrong","other"],"correct":"correct"} for i in range(10)]
        public,key=prepare_attempt(bank)
        self.assertEqual(len(public["questions"]),10)
        self.assertNotIn("answer_key",public)
        for q in public["questions"]:
            self.assertEqual(set(q),{"id","question","options"})
            self.assertEqual(q["options"][key[q["id"]]],"correct")
        ids=list(key)
        for wrong,passed in ((0,True),(2,True),(3,False)):
            answers=dict(key)
            for k in ids[:wrong]:
                answers[k]=(key[k]+1)%3
            self.assertEqual(grade_attempt(answers,key),{"score":100-10*wrong,"passed":passed})
        with self.assertRaises(ValueError):
            grade_attempt({**key,ids[0]:True},key)
        with self.assertRaises(ValueError):
            grade_attempt({k:v for k,v in key.items() if k!=ids[0]},key)

    def test_classic_recovery_keeps_auth_and_csp(self):
        for path in ("/","/dashboard"):
            code,h,normal=self.request(path+"?lang=ru")
            self.assertEqual(code,200)
            self.assertIn(b'href="/dashboard?view=classic"',normal)
            self.assertIn(b"/academy-aurora.js",normal)
            code,h2,classic=self.request(path+"?view=classic&lang=ru")
            self.assertEqual(code,200)
            self.assertNotIn(b'/academy-aurora.js',classic)
            self.assertNotIn(b'/academy-aurora.css',classic)
            self.assertNotIn(b"/academy-shell.js",classic)
            self.assertNotIn(b"/academy-shell.css",classic)
            self.assertEqual(h["content-security-policy"],h2["content-security-policy"])
            self.assertEqual(h2["cache-control"],"no-store")
            for marker in (b'id="login"',b'id="register"',b'id="passkeyLogin"',b'id="academyNav"',b'id="days"'):
                self.assertIn(marker,classic)
        code,_,classic=self.request("/support?view=classic")
        self.assertEqual(code,200)
        self.assertIn(b"/support.js",classic)
        self.assertNotIn(b'/academy-aurora.js',classic)

    def test_startup_serves_page_and_blocks_sensitive_routes(self):
        self.http.startup_ready=False
        try:
            code,headers,body=self.request("/dashboard?lang=ru")
            self.assertEqual(code,200)
            self.assertIn(b"Starting Academy",body)
            self.assertIn(b'http-equiv="refresh"',body)
            self.assertEqual(headers["cache-control"],"no-store")
            for path in ("/health","/ready"):
                code,headers,body=self.request(path)
                self.assertEqual(code,503)
                self.assertEqual(headers["retry-after"],"8")
                self.assertFalse(json.loads(body)["ready"])
            for path in ("/login","/register","/checkout/create","/admin/directory"):
                code,_,body=self.request(path,"POST",b"{}",{"Content-Type":"application/json"})
                self.assertEqual(code,503)
                self.assertFalse(json.loads(body)["payments"])
            code,_,_=self.request("/health","HEAD")
            self.assertEqual(code,503)
        finally:
            self.http.startup_ready=True
        code,_,body=self.request("/dashboard")
        self.assertEqual(code,200)
        self.assertIn(b'id="login"',body)

    def test_deep_link_startup_keeps_browser_and_api_responses_distinct(self):
        self.http.startup_ready=False
        try:
            browser={"Sec-Fetch-Mode":"navigate","Sec-Fetch-Dest":"document"}
            for path,lang,title in (
                ("/signup?lang=ru&ref=0123456789abcdef01234567","ru","Академия запускается"),
                ("/command-center?lang=pl","pl","Akademia się uruchamia"),
                ("/signup?lang=uk","uk","Академія запускається"),
            ):
                code,headers,body=self.request(path,headers=browser)
                self.assertEqual((code,headers["content-type"]),(503,"text/html; charset=utf-8"))
                self.assertEqual(headers["cache-control"],"no-store")
                self.assertEqual(headers["retry-after"],"8")
                self.assertIn(f'<html lang="{lang}">'.encode(),body)
                self.assertIn(title.encode(),body)
                self.assertIn(b'window.location.reload()',body)
                self.assertIn(b'href=""',body)
                self.assertNotIn(b"0123456789abcdef01234567",body)
                self.assertNotIn(b'<form',body)
                self.assertIn("form-action 'none'",headers["content-security-policy"])
            for path in ("/ready","/health","/recovery/availability","/command-center.js"):
                code,headers,body=self.request(path,headers=browser)
                self.assertEqual((code,headers["content-type"]),(503,"application/json"))
                self.assertFalse(json.loads(body)["ready"])
            code,headers,body=self.request("/signup",headers={
                "Sec-Fetch-Mode":"cors","Sec-Fetch-Dest":"empty","Accept":"text/html"})
            self.assertEqual((code,headers["content-type"]),(503,"application/json"))
            code,headers,body=self.request("/signup","POST",b"lang=ru",browser)
            self.assertEqual((code,headers["content-type"]),(503,"application/json"))
            self.assertFalse(json.loads(body)["payments"])
            code,headers,body=self.request("/signup?lang=ru",headers={"Accept":"text/html"})
            self.assertTrue(headers["content-type"].startswith("text/html"))
        finally:
            self.http.startup_ready=True
        code,headers,body=self.request("/signup?lang=ru&ref=0123456789abcdef01234567",headers=browser)
        self.assertEqual(code,200)
        self.assertIn(b'name="referral" value="0123456789abcdef01234567"',body)
        self.assertIn("Создать аккаунт".encode(),body)

    def test_shell_observer_search_guard(self):
        code,_,script=self.request("/academy-shell.js")
        self.assertEqual(code,200)
        self.assertIn(b"if(clear.hidden!==hideClear)clear.hidden=hideClear",script)
        self.assertNotIn(b"clear.hidden=!q",script)

    def test_aurora_defers_private_dashboard_until_login(self):
        code,_,script=self.request("/academy-aurora.js")
        self.assertEqual(code,200)
        for marker in (b'if(started||panel?.hidden)return',b'observer?.disconnect()',b'enhance("auth"',b'enhance("production"',b'if(panel?.hidden)'):
            self.assertIn(marker,script)
        self.assertIn(b'function enhance(name,run)',script)

    def test_mobile_compression_and_versioned_ui(self):
        import gzip
        import hashlib
        import re
        code,headers,plain=self.request("/dashboard")
        self.assertEqual(code,200)
        code,packed_headers,packed=self.request("/dashboard",headers={"Accept-Encoding":"gzip"})
        self.assertEqual(code,200)
        self.assertEqual(packed_headers["content-encoding"],"gzip")
        self.assertEqual(packed_headers["vary"],"Accept-Encoding")
        self.assertEqual(packed_headers["cache-control"],"no-store")
        self.assertEqual(gzip.decompress(packed),plain)
        self.assertLess(len(packed),len(plain))
        self.assertEqual(headers["content-security-policy"],packed_headers["content-security-policy"])
        code,h,body=self.request("/dashboard",headers={"Accept-Encoding":"gzip;q=0, *;q=1"})
        self.assertEqual(code,200)
        self.assertNotIn("content-encoding",h)
        self.assertEqual(body,plain)
        for name in ("academy-shell.js","academy-shell.css","academy-aurora.js","academy-aurora.css"):
            match=re.search(rb"/"+re.escape(name.encode())+rb"\?v=([0-9a-f]{16})",plain)
            self.assertIsNotNone(match)
            code,_,asset=self.request(match.group(0).decode())
            self.assertEqual(code,200)
            self.assertEqual(match.group(1).decode(),hashlib.sha256(asset).hexdigest()[:16])
        code,_,classic=self.request("/dashboard?view=classic")
        self.assertEqual(code,200)
        for name in (b"/academy-shell.js",b"/academy-shell.css",b"/academy-aurora.js",b"/academy-aurora.css"):
            self.assertNotIn(name,classic)
        self.assertIn(b'id="login"',classic)
        self.assertIn(b'id="academyNav"',classic)

    def test_smart_onboarding_assets(self):
        code,_,script=self.request("/academy-aurora.js")
        self.assertEqual(code,200)
        for marker in (b"function onboardingDesign()",b'zOnboarding',b'b.dataset.state==="completed"',b'b.dataset.state==="open"',b'!b.disabled',b'!checkout.hidden',b'enhance("onboarding"'):
            self.assertIn(marker,script)
        code,_,style=self.request("/academy-aurora.css")
        self.assertEqual(code,200)
        self.assertIn(b"zOnboardingShortcut[hidden]",style)

    def test_personal_teacher_center_assets(self):
        code,_,script=self.request("/academy-aurora.js")
        self.assertEqual(code,200)
        for marker in (b'function teacherCenterDesign()',b'"/teacher/plan"',b'id!==requestId',b'accessible(f.day)',b'quiz summaries',b'enhance("teacher-center"'):
            self.assertIn(marker,script)
        code,_,style=self.request("/academy-aurora.css")
        self.assertEqual(code,200)
        self.assertIn(b"zTeacherTimeline",style)

    def test_discreet_recovery_controls(self):
        code,_,body=self.request("/dashboard")
        self.assertEqual(code,200)
        self.assertIn(b'id="zRecoveryLink"',body)
        self.assertIn(b'href="/dashboard?view=classic"',body)
        auth=body.split(b'<section id="auth">',1)[1].split(b'</section>',1)[0]
        self.assertNotIn(b'zRecoveryLink',auth)
        self.assertNotIn(b'Classic mode / Lite / Bez animacji',body)
        code,_,js=self.request("/academy-aurora.js")
        self.assertEqual(code,200)
        self.assertIn(b'b.setAttribute("aria-label",title)',js)
        self.assertIn(b'b.title=title',js)

    def test_project_mentor_assets(self):
        code,_,script=self.request("/academy-aurora.js")
        self.assertEqual(code,200)
        for marker in (b'function projectMentorDesign()',b'"/portfolio/draft-review"',b'd.ready_for_submission===true',b'confirm(w()[19])',b'accessible(approved.lesson)',b'enhance("project-mentor"'):
            self.assertIn(marker,script)
        code,_,style=self.request("/academy-aurora.css")
        self.assertEqual(code,200)
        self.assertIn(b"zMentorFields",style)

    def test_career_center_assets(self):
        code,_,script=self.request("/academy-aurora.js")
        self.assertEqual(code,200)
        for marker in (b'function careerCenterDesign()',b'"/career/accelerator"',b'"/career/estimate"',b'allowed("careerButton")',b'id!==quoteId',b'enhance("career-center"'):
            self.assertIn(marker,script)
        code,_,style=self.request("/academy-aurora.css")
        self.assertEqual(code,200)
        self.assertIn(b"zCareerCenter[hidden]",style)
        self.assertIn(b"zCareerInputs",style)

    def test_business_studio_assets(self):
        code,_,script=self.request("/academy-aurora.js")
        self.assertEqual(code,200)
        for marker in (b'function businessStudioDesign()',b'"/business/studio"',b'allowed("businessButton")',b'd.manual!==true',b'enhance("business-studio"'):
            self.assertIn(marker,script)
        code,_,style=self.request("/academy-aurora.css")
        self.assertEqual(code,200)
        self.assertIn(b"zStudioMetrics",style)

    def test_creator_command_dock_assets(self):
        code,_,script=self.request("/academy-aurora.js")
        self.assertEqual(code,200)
        for marker in (b'function commandDockDesign()',b'zCommandInactive',b'body.append(target)',b'available(selected)',b'aria-expanded',b'enhance("command-dock"'):
            self.assertIn(marker,script)
        code,_,style=self.request("/academy-aurora.css")
        self.assertEqual(code,200)
        self.assertIn(b"zCommandGrid",style)
        self.assertIn(b"zCommandInactive{display:none!important}",style)

    def test_agent_workforce_assets(self):
        code,_,script=self.request("/academy-aurora.js")
        self.assertEqual(code,200)
        for marker in (b'function workforceDesign()',b'"/agents/playbook"',b'd.external_request!==false',b'available(lesson)',b'["zWorkforce",13,"network",null]',b'enhance("workforce"'):
            self.assertIn(marker,script)
        code,_,style=self.request("/academy-aurora.css")
        self.assertEqual(code,200)
        self.assertIn(b"zWorkforceRoles",style)

    def test_agent_factory_assets(self):
        code,_,script=self.request("/academy-aurora.js")
        self.assertEqual(code,200)
        for marker in (b'function factoryDesign()',b'"/agents/team"',b'zer0life-agent-team.json',b'enhance("factory"',b'["zFactory",14,"workflow",null]'):
            self.assertIn(marker,script)
        code,_,engine=self.request("/local-ai-engine.py")
        self.assertEqual(code,200)
        self.assertIn(b"def run_team(",engine)
        self.assertIn(b"def validate_team(",engine)

    def test_lesson_navigation_after_render(self):
        code,_,script=self.request("/academy-aurora.js")
        self.assertEqual(code,200)
        for marker in (b'requestedLesson=true',b'!requestedLesson||panel.hidden||overview.hidden||lesson.hidden',b'lesson.scrollIntoView({block:"start",behavior:"auto"})'):
            self.assertIn(marker,script)

    def test_creator_evidence_assets(self):
        code,_,script=self.request("/academy-aurora.js")
        self.assertEqual(code,200)
        for marker in (b"function creatorEvidenceDesign(",b"/career/evidence",b"zCreatorEvidence",b"zer0life-creator-evidence.txt"):
            self.assertIn(marker,script)

    def test_creator_next_steps_assets(self):
        code,_,script=self.request("/academy-aurora.js")
        self.assertEqual(code,200)
        for marker in (b"function creatorNextSteps(x)",b"creatorNextWords[locale()]",b"zEvidenceNext",
                       b"nextList.replaceChildren()",b"steps.length?steps:[8]",b'window.addEventListener("pagehide",reset)',
                       b'window.addEventListener("pageshow",schedule)'):
            self.assertIn(marker,script)

    def test_delivery_center_assets(self):
        for path in ("/academy-aurora.js","/client-portal.js"):
            code,_,script=self.request(path)
            self.assertEqual(code,200)
            self.assertIn(b"function renderDeliveryCenter(",script)
            self.assertIn(b"zer0life-delivery-report.txt",script)

    def test_agent_project_assets(self):
        code,_,script=self.request("/academy-aurora.js")
        self.assertEqual(code,200)
        for marker in (b"/agents/project",b"zFactoryProject",b"projectSave.onclick",b"projectOpen.onclick"):
            self.assertIn(marker,script)

    def test_browser_agent_import_assets(self):
        code,_,script=self.request("/free-ai.js")
        self.assertEqual(code,200)
        for marker in (b"function validateAcademyTeam(",b"async function runAcademyTeam(",b"academy-team-import",b"await f.arrayBuffer()",b"academyRun.onclick"):
            self.assertIn(marker,script)
        code,_,script=self.request("/academy-aurora.js")
        self.assertEqual(code,200)
        self.assertIn(b"/free-ai#academy-team-import",script)

    def test_model_router_entrypoints(self):
        code,_,script=self.request("/academy-aurora.js")
        self.assertEqual(code,200)
        self.assertIn(b"/free-ai#model-hub",script)
        self.assertIn(b"/free-ai#model-router",script)
        code,_,script=self.request("/free-ai.js")
        self.assertEqual(code,200)
        self.assertIn(b'["#model-hub","#model-router","#academy-team-import"]',script)
        code,_,engine=self.request("/local-ai-engine.py")
        self.assertEqual(code,200)
        self.assertIn(b"def recommend_local_models(",engine)

    def test_mobile_accessibility_markup(self):
        for path in ("/support","/command-center","/agency","/client-portal","/creator-analytics","/graduate-showcase","/free-ai","/production-cost"):
            with self.subTest(page=path):
                code,_,body=self.request(path)
                self.assertEqual(code,200)
                for marker in (b"viewport-fit=cover",b"academy-mobile-accessibility-v1",b"prefers-reduced-motion",b"safe-area-inset-bottom"):
                    self.assertIn(marker,body)
                if path in ("/support","/command-center","/agency","/client-portal","/creator-analytics"):
                    self.assertIn(b'autocomplete="username" autocapitalize="none"',body)
                    self.assertIn(b'aria-live="polite" aria-atomic="true"',body)
                    self.assertIn(b'id="private" hidden tabindex="-1"',body)
    def test_offline_database_fails_closed(self):
        with patch.dict(os.environ,{"ACADEMY_DATABASE_URL":""}):
            code,_,body=self.request("/health")
            self.assertEqual(code,200)
            self.assertEqual(json.loads(body)["status"],"ok")
            for path in ("/support/diagnose","/admin/system-monitor","/admin/incidents/list","/admin/launch-control","/checkout/create"):
                with self.subTest(route=path):
                    code,headers,body=self.request(path,"POST",b"{}",{"Content-Type":"application/json"})
                    self.assertEqual(code,503)
                    self.assertEqual(headers["cache-control"],"no-store")
                    self.assertFalse(json.loads(body)["payments"])
