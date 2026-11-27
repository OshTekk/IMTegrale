import unittest
from urllib.parse import urlsplit

from requests import Response
from requests.adapters import BaseAdapter

from app.services.imt import PASS_PROFILE_URL, ImtPassClient, PassProfile
from release_0033_business import fixture_response


class FixtureTransport(BaseAdapter):
    def __init__(self):
        self.requests = []

    def send(self, request, **kwargs):
        self.requests.append((request.method, request.url))
        target = urlsplit(request.url)
        fixture = fixture_response(target.netloc, target.path, request.headers.get("Cookie", ""))
        response = Response()
        response.url = request.url
        response.request = request
        response.status_code = 200 if fixture else 404
        body, mime = fixture or ("", "text/plain")
        response.headers["Content-Type"] = mime
        response.encoding = "utf-8"
        response._content = body.encode("utf-8")
        response._content_consumed = True
        return response

    def close(self):
        pass


class ReleaseBusinessTest(unittest.TestCase):
    def test_pass_client_loads_official_profile_from_same_origin_dossier(self):
        client = ImtPassClient()
        transport = FixtureTransport()
        with client.session as session:
            session.adapters.clear()
            session.mount("https://pass.imt-atlantique.fr/", transport)
            profile = client.fetch_profile_authenticated()

        self.assertEqual(profile, PassProfile(
            campus="Rennes", program="FIP", promotion_year=2028,
            first_name="Fixture", last_name="Student",
        ))
        self.assertEqual(len(transport.requests), 2)
        self.assertEqual(transport.requests[0], ("GET", PASS_PROFILE_URL))
        method, url = transport.requests[1]
        self.assertEqual(method, "GET")
        self.assertEqual(urlsplit(url)[:2], urlsplit(PASS_PROFILE_URL)[:2])
        self.assertTrue(urlsplit(url).path.endswith(".opx"))
