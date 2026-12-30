import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from acl_factory import youtube_link as yt


class Consent(unittest.TestCase):
    def setUp(self):
        cookie, url = yt.begin("client")
        args = parse_qs(urlsplit(url).query)
        self.assertEqual(args["access_type"], ["offline"])
        self.assertEqual(args["redirect_uri"], [yt.URI])
        self.store = Mock()
        self.store.request.return_value = b'{"ok":true}'
        self.args = ["code=test&state=" + args["state"][0], cookie, "client",
                     "secret", "owner", self.store]
        self.token = dict(scope=" ".join(yt.SCOPES), access_token="test", refresh_token="mock")

    @patch.object(yt, "google")
    def test_success_and_replay(self, api):
        api.side_effect = [self.token, {"items": [{"id": "owner"}]}]
        yt.finish(*self.args)
        with self.assertRaises(KeyError):
            yt.finish(*self.args)
        self.store.request.assert_called_once()

    @patch.object(yt, "google")
    def test_wrong_channel(self, api):
        api.side_effect = [self.token, {"items": [{"id": "other"}]}]
        with self.assertRaises(ValueError):
            yt.finish(*self.args)
        self.store.request.assert_not_called()

    @patch.object(yt, "google")
    def test_partial(self, api):
        api.return_value = dict(self.token, scope="")
        with self.assertRaises(ValueError):
            yt.finish(*self.args)
        self.store.request.assert_not_called()

    @patch.object(yt, "google")
    def test_cookie(self, api):
        self.args[1] = "wrong"
        with self.assertRaises(ValueError):
            yt.finish(*self.args)
        api.assert_not_called()

    @patch.object(yt, "google")
    def test_extended_partial_does_not_replace_token(self, api):
        cookie, url = yt.begin("client", extended=True)
        state = parse_qs(urlsplit(url).query)["state"][0]
        self.args[:2] = ["code=test&state=" + state, cookie]
        api.return_value = self.token
        with self.assertRaises(ValueError):
            yt.finish(*self.args)
        self.store.request.assert_not_called()
