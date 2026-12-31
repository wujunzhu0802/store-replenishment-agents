"""End-to-end tests for the operational workbench APIs."""

import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from server import workbench as wb
from server.app import app


class WorkbenchApiTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._orig_db = wb.DB_PATH
        wb.DB_PATH = Path(self._tmp.name) / "workbench.sqlite3"
        wb.init_db()
        self.client = TestClient(app)

    def tearDown(self):
        wb.DB_PATH = self._orig_db
        self._tmp.cleanup()

    def test_meta_and_default_snapshot(self):
        r = self.client.get("/api/workbench/meta")
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(len(data["stores"]), 3)
        self.assertEqual(len(data["skus"]), 3)
        self.assertIn("SKU-1001", data["default_snapshot"]["sku_list"])

    def test_plan_confirm_and_export(self):
        meta = self.client.get("/api/workbench/meta").json()
        res = self.client.post("/api/plan", json={"snapshot": meta["default_snapshot"], "note": "周一补货"})
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["report"]["status"], "ready")
        task_id = body["task_id"]

        draft = body["report"]["sku_reports"]["SKU-1001"]["draft"]
        self.assertEqual(draft["action"], "邻店调拨")
        self.assertEqual(draft["transfer_qty"], 21)
        self.assertEqual(draft["purchase_qty"], 65)

        orders = self.client.post("/api/orders/confirm", json={
            "task_id": task_id, "sku": "SKU-1001", "decision": "confirm",
            "transfer_qty": draft["transfer_qty"], "purchase_qty": draft["purchase_qty"],
            "approver": "区域经理", "transfer_plan": draft["transfer_plan"],
            "target_store": "SH-A01",
        })
        self.assertEqual(orders.status_code, 200)
        self.assertEqual(len(orders.json()["orders"]), 3)

        listed = self.client.get("/api/orders").json()
        self.assertEqual(listed["total"], 3)
        self.assertEqual(len(listed["pending_drafts"]), 1)

        csv_resp = self.client.get("/api/orders/export?kind=all")
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("TR-", csv_resp.text)

    def test_master_data_upsert(self):
        r = self.client.post("/api/master/stores", json={
            "code": "SH-A04", "name": "上海 A 区四店", "role": "邻店", "transfer_group": "SH-A"})
        self.assertEqual(r.status_code, 200)
        r = self.client.post("/api/master/skus", json={
            "code": "SKU-1004", "name": "测试商品", "unit": "盒", "category": "日用",
            "transferable": False})
        self.assertEqual(r.status_code, 200)
        meta = self.client.get("/api/workbench/meta").json()
        self.assertTrue(any(s["code"] == "SH-A04" for s in meta["stores"]))
        self.assertTrue(any(s["code"] == "SKU-1004" and not s["transferable"] for s in meta["skus"]))

    def test_snapshot_mismatch_rejected_and_saved_in_history(self):
        meta = self.client.get("/api/workbench/meta").json()
        snap = meta["default_snapshot"]
        snap["neighbor_stock"]["snapshot_at"] = "2020-01-01T09:00:00+08:00"
        res = self.client.post("/api/plan", json={"snapshot": snap})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["report"]["status"], "rejected")
        tasks = self.client.get("/api/tasks").json()
        self.assertEqual(tasks["total"], 1)
        self.assertEqual(tasks["items"][0]["status"], "rejected")


if __name__ == "__main__":
    unittest.main()
