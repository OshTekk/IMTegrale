import unittest

from scripts.render_ct105_web_socket import render


class RenderSocketTest(unittest.TestCase):
    def test_exact_private_listener(self):
        self.assertEqual(
            render("10.13.5.10", "10.13.5.10", "10.13.5.10"),
            "[Socket]\nListenStream=\nListenStream=10.13.5.10:8443\n",
        )

    def test_no_default_public_or_unverified_interface(self):
        for addr in ("", "0.0.0.0", "127.0.0.1", "169.254.0.2", "8.8.8.8", "::", "100.64.0.2"):
            with self.subTest(addr=addr), self.assertRaises(ValueError):
                render(addr, addr, addr)

    def test_no_udp_hostnames_or_content_injection(self):
        for addr in ("host.local", "10.13.5.10:8443", "10.13.5.10\nListenStream=0.0.0.0:8443"):
            with self.subTest(addr=addr), self.assertRaises(ValueError):
                render(addr, addr, addr)

    def test_requires_text_not_integer(self):
        with self.assertRaises(ValueError):
            render(167772161, 167772161, 167772161)

    def test_three_distinct_proofs_must_agree(self):
        for args in (
            ("10.13.5.10", "10.13.5.11", "10.13.5.10"),
            ("10.13.5.10", "10.13.5.10", "10.13.5.11"),
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                render(*args)
