"""
Unit tests for Frontend Modular Code Splitting, Phone Panel System,
and Room State Machine in Niko Party Dashboard.
"""
from __future__ import annotations

import unittest

from fastapi.testclient import TestClient

from src.api.main import app


class TestFrontendModular(unittest.TestCase):
    def setUp(self):
        self.app = app
        self.client = TestClient(app)

    def test_index_page_loads(self):
        """Verify that index.html renders with 200 OK and expected structure"""
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        html = resp.text

        # Check title and charset
        self.assertIn("Niko Party", html)
        self.assertIn("dir=\"rtl\"", html)

        # Check RongCloud IM SDK
        self.assertIn("RongIMLib-5.9.5.prod.js", html)

    def test_all_css_files_served(self):
        """Verify all 5 modular CSS stylesheets are served with status 200"""
        css_files = [
            "base.css",
            "components.css",
            "layout.css",
            "rooms.css",
            "phone-panel.css",
        ]
        for css in css_files:
            resp = self.client.get(f"/static/css/{css}")
            self.assertEqual(resp.status_code, 200, f"CSS file failed: {css}")
            self.assertIn("text/css", resp.headers.get("content-type", ""))
            self.assertGreater(len(resp.content), 100, f"CSS file empty: {css}")

    def test_all_js_files_served(self):
        """Verify all 8 modular JavaScript files are served with status 200"""
        js_files = [
            "api.js",
            "state.js",
            "bots.js",
            "register.js",
            "chat.js",
            "phone-panel.js",
            "rooms.js",
            "app.js",
        ]
        for js in js_files:
            resp = self.client.get(f"/static/js/{js}")
            self.assertEqual(resp.status_code, 200, f"JS file failed: {js}")
            self.assertGreater(len(resp.content), 100, f"JS file empty: {js}")

    def test_tabs_integrity_in_html(self):
        """Verify all 6 core dashboard tabs exist in index.html"""
        resp = self.client.get("/")
        html = resp.text

        expected_tabs = [
            'id="tab-bots"',
            'id="tab-rooms"',
            'id="tab-chat"',
            'id="tab-register"',
            'id="tab-runner"',
            'id="tab-extractor"',
        ]
        for tab in expected_tabs:
            self.assertIn(tab, html, f"Missing tab container: {tab}")

    def test_room_state_machine_elements(self):
        """Verify elements for Progressive Disclosure Room State Machine (Idle -> Found -> In-Room)"""
        resp = self.client.get("/")
        html = resp.text

        # State 1 (Idle) & Search
        self.assertIn('id="room-search-query"', html)
        self.assertIn('id="btn-search-room"', html)
        self.assertIn('id="room-placeholder-view"', html)

        # State 2 (Room Found) & Enter
        self.assertIn('id="found-room-card"', html)
        self.assertIn('id="room-details-view"', html)
        self.assertIn('id="room-accounts-selector-card"', html)
        self.assertIn('id="btn-enter-room"', html)

        # State 3 (In-Room)
        self.assertIn('id="room-view-inroom"', html)
        self.assertIn('id="active-room-bar"', html)
        self.assertIn('id="phone-panels-container"', html)
        self.assertIn('id="btn-batch-send-gifts"', html)
        self.assertIn('id="room-seats-card"', html)
        self.assertIn('id="room-gifts-panel-card"', html)

    def test_phone_panel_container_and_batch_matrix(self):
        """Verify phone panel container, batch matrix button, and fast toast exist"""
        resp = self.client.get("/")
        html = resp.text

        self.assertIn('id="phone-panels-container"', html)
        self.assertIn('btn-batch-send-gifts', html)
        self.assertIn('id="fast-toast-box"', html)


if __name__ == "__main__":
    unittest.main()
