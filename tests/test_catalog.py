import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx
import external_models as ext
import model_catalog as catalog


def response(payload):
    return httpx.Response(200, json=payload)


class Discovery(unittest.TestCase):
    def test_library(self):
        links = catalog.Links("")
        links.feed('<a href="/library/qwen3"></a><a href="/library/m:cloud"></a>')
        self.assertEqual(list(links.names), ["qwen3"])
        tags = catalog.Links("qwen3")
        tags.feed('<a href="/library/qwen3%3A8b"></a><a href="/library/qwen3:cloud"></a>'
                  '<a href="/library/qwen3:8b"></a><a href="/library/other:1b"></a>')
        self.assertEqual(list(tags.names), ["qwen3:8b"])
        with self.assertRaises(ValueError):
            catalog.library("../invalid")

    @patch.dict(os.environ, {"FARM_GEMINI_API_KEY": "google-key"})
    @patch("httpx.get")
    def test_google_pagination(self, get):
        get.side_effect = [response({"models": [], "nextPageToken": "token"}),
                           response({"models": [{"name": "models/test", "supportedGenerationMethods":
                                                  ["generateContent"]}, {"name": "models/embedding"}]})]
        self.assertEqual(catalog.discover("gemini"), (["test"], ""))
        self.assertEqual(get.call_args.kwargs["params"]["pageToken"], "token")
        self.assertEqual(get.call_args.kwargs["headers"], {"x-goog-api-key": "google-key"})

    @patch.dict(os.environ, {"FARM_GEMINI_API_KEY": "google-key"})
    @patch("httpx.get")
    def test_google_generate_content_is_not_always_text(self, get):
        names=["gemini-3.8-flash-lite-tts","gemini-flash","gemini-native-audio-preview",
               "text-embedding-004","imagen-4.0","gemini-vision-text"]
        get.return_value=response({"models":[{"name":"models/"+name,
                "supportedGenerationMethods":["generateContent"]} for name in names]})
        self.assertEqual(catalog.discover("gemini"),(["gemini-flash","gemini-vision-text"],""))

    @patch.dict(os.environ, {"FARM_CLAUDE_API_KEY": "secret", "FARM_EXTERNAL_BASE_URL": "https://example.org"})
    @patch("httpx.get")
    def test_anthropic(self, get):
        get.side_effect = [response({"data": [{"id": "a"}], "has_more": True, "last_id": "a"}),
                           response({"data": [{"id": "b"}, {"id": "<html>"}, {"id": "secret"}]})]
        self.assertEqual(catalog.discover("claude"), (["a", "b"], ""))
        self.assertEqual(get.call_args.args[0], "https://api.anthropic.com/v1/models")
        self.assertEqual(get.call_args.kwargs["params"], {"after_id": "a"})

    @patch.dict(os.environ, {"FARM_EXTERNAL_API_KEY": "private-key", "FARM_EXTERNAL_BASE_URL": "https://example.org/v1"})
    @patch("httpx.get")
    def test_credentials(self, get):
        get.return_value = httpx.Response(401, text="private-key")
        ids, error = catalog.discover("external")
        self.assertFalse(ids)
        self.assertNotIn("private-key", error)
        self.assertFalse(get.call_args.kwargs["follow_redirects"])
        with patch.dict(os.environ, {"FARM_FREEAI_API_KEY": ""}):
            self.assertIn("FARM_FREEAI_API_KEY", catalog.discover("freeai")[1])
        get.assert_called_once()

    @patch.dict(os.environ, {"FARM_MODEL_KEY": "operator", "FARM_ZERO_BUDGET": "0",
                             "FARM_CLAUDE_MODELS": "fixed"})
    def test_selection(self):
        import sys
        import sqlalchemy as s
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        import model_admin
        engine = s.create_engine("sqlite://", poolclass=s.pool.StaticPool,
                                 connect_args={"check_same_thread": False})
        mock = SimpleNamespace(s=s, engine=engine, meta=s.MetaData(),
            queue=SimpleNamespace(task=lambda **opts: lambda f: SimpleNamespace(delay=f)))
        with patch.dict(sys.modules, {"jobs": mock}), patch.object(ext, "saved_models"), \
                patch.object(catalog, "discover", return_value=(["demo"], "")):
            catalog.register(mock)
            mock.meta.create_all(engine)
            app = FastAPI()
            model_admin.mount(app)
            client = TestClient(app)
            url = "/catalog/claude/"
            self.assertEqual(client.post(url + "refresh").status_code, 403)
            client.headers.update({"X-Farm-Key": "operator"})
            self.assertEqual(client.post(url + "refresh").status_code, 200)
            self.assertEqual(client.post(url + "list").json()["names"], ["demo"])
            self.assertEqual(client.post(url + "enable?name=bogus").status_code, 422)
            self.assertEqual(client.post(url + "enable?name=demo").status_code, 200)
            self.assertIn(ext.CLAUDE + "demo", ext.models())
            self.assertNotIn(ext.CLAUDE + "demo", ext.models(True))
            with patch.dict(os.environ, {"FARM_ZERO_BUDGET": "1"}):
                self.assertEqual(client.post(url + "refresh").status_code, 403)
                self.assertNotIn(ext.CLAUDE + "demo", ext.models())
            self.assertEqual(client.post(url + "disable?name=demo").status_code, 200)
            self.assertNotIn(ext.CLAUDE + "demo", ext.models())
            self.assertEqual(client.post(url + "disable?name=fixed").status_code, 409)
        engine.dispose()
