import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from codetrace_backend.app import create_app
from codetrace_backend.config import Settings
from codetrace_backend.dashboard import DASHBOARD_CSP


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.build = self.root / "build"
        (self.build / "assets").mkdir(parents=True)
        (self.build / "index.html").write_text(
            '<html><script src="/assets/app.js"></script></html>'
        )
        (self.build / "assets" / "app.js").write_text('console.log("local");')
        (self.build / "assets" / "third-party-licenses.txt").write_text("React MIT fixture")
        settings = Settings(self.root / "state")
        self.origin = settings.origin
        app = create_app(settings, "a" * 43, dashboard_directory=self.build)
        self.client = self.enterContext(TestClient(app, base_url=settings.origin))

    def test_public_shell_and_assets_have_narrow_csp_and_no_cache(self):
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn("text/html", page.headers["content-type"])
        self.assertEqual(page.headers["content-security-policy"], DASHBOARD_CSP)
        self.assertNotIn("unsafe-inline", page.headers["content-security-policy"])
        asset = self.client.get("/assets/app.js")
        self.assertEqual(asset.status_code, 200)
        self.assertEqual(asset.headers["cache-control"], "no-store")
        self.assertEqual(asset.headers["cross-origin-resource-policy"], "same-origin")
        notice = self.client.get("/assets/third-party-licenses.txt")
        self.assertEqual(notice.status_code, 200)
        self.assertIn("text/plain", notice.headers["content-type"])
        self.assertEqual(notice.text, "React MIT fixture")
        api = self.client.get("/api/v1/health")
        self.assertEqual(
            api.headers["content-security-policy"], "default-src 'none'; frame-ancestors 'none'"
        )

    def test_build_is_optional_and_missing_index_has_actionable_error(self):
        (self.build / "index.html").unlink()
        response = self.client.get("/")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["error"]["code"], "DASHBOARD_NOT_BUILT")
        self.assertNotIn(str(self.root), response.text)
        self.assertEqual(self.client.get("/api/v1/health").status_code, 200)

    def test_assets_cannot_serve_files_outside_the_build_or_symlink_targets(self):
        secret = self.root / "secret.txt"
        secret.write_text("private fixture")
        (self.build / "assets" / "leak.txt").symlink_to(secret)
        for url in ("/assets/leak.txt", "/assets/%2e%2e/%2e%2e/secret.txt", "/secret.txt"):
            response = self.client.get(url)
            self.assertNotEqual(response.status_code, 200)
            self.assertNotIn("private fixture", response.text)

    def test_static_routes_do_not_mask_unknown_api_or_relax_origin_checks(self):
        self.assertEqual(self.client.get("/api/v1/missing").status_code, 404)
        self.assertEqual(
            self.client.get("/", headers={"Origin": "https://evil.test"}).status_code, 403
        )
        self.assertEqual(
            self.client.get("/assets/app.js", headers={"Host": "evil.test"}).status_code, 400
        )
        schema = self.client.get(
            "/api/v1/schema", headers={"Authorization": f"Bearer {'a' * 43}"}
        ).json()
        self.assertEqual(len(schema["paths"]), 46)
        self.assertNotIn("/", schema["paths"])

    def test_symlinked_index_is_not_served(self):
        (self.build / "index.html").unlink()
        other = self.root / "other.html"
        other.write_text("external content")
        (self.build / "index.html").symlink_to(other)
        self.assertEqual(self.client.get("/").status_code, 503)

    def test_fresh_checkout_without_build_directory_keeps_api_available(self):
        settings = Settings(self.root / "unbuilt-state")
        app = create_app(settings, "a" * 43, dashboard_directory=self.root / "unbuilt")
        with TestClient(app, base_url=settings.origin) as client:
            self.assertEqual(client.get("/").status_code, 503)
            self.assertEqual(client.get("/assets/missing.js").status_code, 404)
            self.assertEqual(client.get("/api/v1/health").status_code, 200)
