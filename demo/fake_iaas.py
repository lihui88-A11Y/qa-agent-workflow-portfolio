"""Local-only synthetic VM API. It does not connect to any cloud platform."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
from uuid import uuid4


class FakeCloud(ThreadingHTTPServer):
    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.vms = {}
        self.tasks = {}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, _format, *_args):
        pass

    def send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/vms":
            return self.send_json(404, {"error": "unknown path"})
        length = int(self.headers.get("Content-Length", "0"))
        request = json.loads(self.rfile.read(length) or b"{}")
        vm_id = uuid4().hex
        mode = request.get("mode", "running")
        self.server.vms[vm_id] = {
            "uuid": vm_id,
            "state": "Pending",
            "nicState": "Unallocated",
            "cleanupMode": "stuck" if mode == "cleanup_stuck" else "stuck_once" if mode == "cleanup_recovered" else "normal",
            "cleanupAttempts": 0,
        }
        task_id = uuid4().hex
        self.server.tasks[task_id] = {"uuid": vm_id, "operation": "create", "mode": mode, "polls": 0, "state": "InProgress"}
        self.send_json(202, {"uuid": vm_id, "taskUuid": task_id, "taskState": "InProgress"})

    def do_GET(self):
        path = urlparse(self.path).path
        if path.startswith("/tasks/"):
            task_id = path.removeprefix("/tasks/")
            task = self.server.tasks.get(task_id)
            if not task:
                return self.send_json(404, {"error": "task not found"})
            task["polls"] += 1
            if task["state"] == "InProgress" and task["polls"] >= 2 and task["mode"] not in ("pending", "stuck"):
                vm = self.server.vms[task["uuid"]]
                if task["operation"] == "create":
                    task["state"] = "Failed" if task["mode"] == "failed" else "Success"
                    vm["state"] = "Error" if task["mode"] == "failed" else "Running"
                    vm["nicState"] = "Released" if task["mode"] == "failed" else "Allocated"
                else:
                    task["state"] = "Success"
                    vm["state"] = "Destroyed"
                    vm["nicState"] = "Released"
            return self.send_json(200, {"uuid": task_id, "state": task["state"]})
        if not path.startswith("/vms/"):
            return self.send_json(404, {"error": "unknown path"})
        vm_id = path.removeprefix("/vms/")
        vm = self.server.vms.get(vm_id)
        public_vm = {key: vm[key] for key in ("uuid", "state", "nicState")} if vm else None
        self.send_json(200 if vm else 404, public_vm or {"error": "VM not found"})

    def do_DELETE(self):
        vm_id = urlparse(self.path).path.removeprefix("/vms/")
        vm = self.server.vms.get(vm_id)
        if not vm:
            return self.send_json(404, {"error": "VM not found"})
        if vm["state"] == "Destroyed":
            return self.send_json(200, {"uuid": vm_id, "taskState": "AlreadyDestroyed"})
        vm["cleanupAttempts"] += 1
        vm["state"] = "Destroying"
        task_id = uuid4().hex
        mode = "stuck" if vm["cleanupMode"] == "stuck_once" and vm["cleanupAttempts"] == 1 else vm["cleanupMode"]
        self.server.tasks[task_id] = {"uuid": vm_id, "operation": "cleanup", "mode": mode, "polls": 0, "state": "InProgress"}
        self.send_json(202, {"uuid": vm_id, "taskUuid": task_id, "taskState": "InProgress"})
