"""Stands in for the calendar part of Hostinger's Mail API in smoke-test.sh, on port 9000.

Follows the rules in the docs of the official SDK (npm: hostinger-mail-api-sdk). GET /all returns
everything, for the test to check.
"""

import json
import uuid
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

calendars, events = {}, {}


class Handler(BaseHTTPRequestHandler):
    def answer(self, status, data=None):
        self.send_response(status)
        self.end_headers()
        if status != 204:
            self.wfile.write(json.dumps({"data": data}).encode())

    def log_message(self, *args):
        pass

    def handle_request(self):
        url = urlparse(self.path)
        if url.path == "/all":
            return self.answer(200, list(events.values()))
        if self.headers["Authorization"] != "Bearer test-calendar-token":
            return self.answer(401)
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"] or 0)) or "{}")
        path = url.path.removeprefix("/api/v1").strip("/").split("/")
        if path == ["me"]:
            box = {"resourceId": "AC1", "address": "info@riccardozuliani.com"}
            return self.answer(200, {"mailboxes": [box]})
        if path[:3] != ["mailboxes", "AC1", "calendars"]:
            return self.answer(403)
        match self.command, path[3:]:
            case "GET", []:
                return self.answer(200, list(calendars.values()))
            case "POST", []:
                new = {"uuid": str(uuid.uuid4()), "displayName": body["displayName"], "readOnly": False}
                calendars[new["uuid"]] = new
                return self.answer(201, new)
            case _, [calendar, *_] if calendar not in calendars:
                return self.answer(404)
            case "GET", [_, "events"]:
                start, end = (datetime.fromisoformat(parse_qs(url.query)[k][0]) for k in ("start", "end"))
                if not timedelta(0) < end - start <= timedelta(days=32):
                    return self.answer(422)
                overlapping = [
                    {key: event[key] for key in ("uuid", "title", "start", "end")}
                    for event in events.values()
                    if datetime.fromisoformat(event["start"]) < end
                    and datetime.fromisoformat(event["end"]) > start
                ]
                return self.answer(200, overlapping)
            case "POST", [_, "events"]:
                if body["allDay"] or not body["timeZone"] or body["start"] > body["end"]:
                    return self.answer(422)
                event = body | {"uuid": str(uuid.uuid4())}
                events[event["uuid"]] = event
                return self.answer(201, event)
            case _, [_, "events", event] if event not in events:
                return self.answer(404)
            case "GET", [_, "events", event]:
                return self.answer(200, events[event])
            case "DELETE", [_, "events", event]:
                del events[event]
                return self.answer(204)
        self.answer(405)

    do_GET = do_POST = do_DELETE = handle_request


HTTPServer(("127.0.0.1", 9000), Handler).serve_forever()
