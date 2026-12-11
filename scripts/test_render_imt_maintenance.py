from hashlib import sha256
import unittest
from render_imt_maintenance import render, restore, Refused, LIVE_SHA

TOKEN="a"*24
PREFIX=b"upstream botnote_backend { server 192.0.2.31:8443; }\nserver { listen 18082; server_name imt.synthetic.test;\n proxy_ssl_verify on;\n"
LINE=b" location /example-N { proxy_pass https://botnote_backend; proxy_set_header X-BotNote-Client-Identity $botnote_client_identity; }\n"
BODY=b''.join(LINE.replace(b'example-N',f'example-{i}'.encode()) for i in range(8))
SITE=PREFIX+BODY+b"}\n"
SHA=sha256(SITE).hexdigest()

class RenderTests(unittest.TestCase):
    def ok(self,blob=SITE):
        return render(blob,sha256(blob).hexdigest(),TOKEN)
    def rejected(self,data,token=TOKEN,expected=None):
        with self.assertRaises(Refused):
            render(data,expected or sha256(data).hexdigest(),token)
    def test_exact_single_insertion_and_recovery(self):
        new,proof=self.ok()
        self.assertIn(b'if (!-f /run/imt-0033-maintenance-aaaaaaaaaaaaaaaaaaaaaaaa/admission-open)',new)
        self.assertEqual(proof.old_sha256,SHA)
        self.assertEqual(restore(new,SITE,proof,TOKEN),SITE)
        self.assertEqual(new.count(b'proxy_pass'),SITE.count(b'proxy_pass'))
    def test_production_sha_cannot_be_substituted(self):
        self.rejected(SITE,expected=LIVE_SHA)
    def test_drift(self):
        self.rejected(SITE+b'\n',expected=SHA)
    def test_invalid_token(self):
        for t in ("/tmp/control","a;}", "a"*23, ""): self.rejected(SITE,t)
    def test_wrong_site(self):
        self.rejected(SITE.replace(b'imt.synthetic.test',b'recipes.synthetic.test'))
    def test_missing_tls_verification(self):
        self.rejected(SITE.replace(b'proxy_ssl_verify on;',b'proxy_ssl_verify off;'))
    def test_proxy_route_drift(self):
        self.rejected(SITE.replace(b'proxy_pass https://botnote_backend;',b'proxy_pass https://different;',1))
    def test_identity_change(self):
        self.rejected(SITE.replace(b'$botnote_client_identity',b'$http_host',1))
    def test_each_proxy_location_owns_its_identity_header(self):
        header = b"proxy_set_header X-BotNote-Client-Identity $botnote_client_identity;"
        # Preserve the global count but leave one proxied location without a mapping.
        drift = SITE.replace(header, b"proxy_set_header Host $host;", 1)
        drift = drift.replace(b" proxy_ssl_verify", b" " + header + b" proxy_ssl_verify", 1)
        self.rejected(drift)

    def test_proxy_verification_must_be_scoped_to_the_server(self):
        drift = SITE.replace(b" proxy_ssl_verify on;", b"", 1)
        drift = drift.replace(b"{ proxy_pass", b"{ proxy_ssl_verify on; proxy_pass", 1)
        self.rejected(drift)

    def test_included_config_unproven(self):
        self.rejected(SITE.replace(b'proxy_ssl_verify on;',b'include /tmp/a; proxy_ssl_verify on;'))
    def test_two_proxy_blocks(self):
        self.rejected(SITE.replace(BODY[:len(LINE)],b"") + b"\n"+ PREFIX.split(b'\n',1)[1]+BODY[:len(LINE)]+b"}")
    def test_another_site_untouched(self):
        extra=b"server { listen 18082; server_name recipes.synthetic.test; return 200 \"recipes\"; }\n"
        new,proof=self.ok(SITE+extra)
        self.assertTrue(new.endswith(extra))
        self.assertEqual(restore(new,SITE+extra,proof,TOKEN),SITE+extra)
    def test_no_default_or_wildcard(self):
        self.rejected(SITE.replace(b'listen 18082;',b'listen 18082 default_server;'))
        self.rejected(SITE.replace(b'imt.synthetic.test',b'*.imt.synthetic.test'))
    def test_refuse_unrelated_names_on_same_server(self):
        self.rejected(SITE.replace(b'imt.synthetic.test;',b'imt.synthetic.test recipes.synthetic.test;'))
    def test_quotes_comments_and_nested(self):
        s=SITE.replace(b' proxy_ssl_verify',b' # server { marker fake }\n add_header X-Synthetic "text { }; # }";\n proxy_ssl_verify')
        new,proof=self.ok(s)
        self.assertEqual(restore(new,s,proof,TOKEN),s)
    def test_bad_tokens(self):
        self.rejected(SITE+b'}')
        self.rejected(SITE.replace(b'proxy_ssl_verify on;',b'proxy_ssl_verify "on;'))
        self.rejected(SITE+b'#\x00')
    def test_reject_already_rendered(self):
        data,_=self.ok()
        self.rejected(data)
    def test_restore_refuses_unrelated_live_changes(self):
        new,p=self.ok()
        for changed in (new+b'\n',SITE): 
            with self.assertRaises(Refused):restore(changed,SITE,p,TOKEN)
        with self.assertRaises(Refused):restore(new,SITE+b'\n',p,TOKEN)

if __name__=="__main__":unittest.main(verbosity=2)
