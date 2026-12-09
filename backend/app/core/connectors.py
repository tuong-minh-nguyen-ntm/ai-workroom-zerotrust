"""Approval-Gated Connectors (Google Workspace: Gmail + Google Calendar + Browser) for AI Workroom.
Policy (Option A):
- Read-only actions (read inbox, check calendar, read/summarize webpage) execute immediately for Admins.
- Write/Send/Create/Delete actions NEVER execute automatically: they create a pending approval draft
  stored in SQLite (15-minute expiry) and wait for explicit Admin approval from iPhone 16 Pro Max or Web."""
import base64
import html
import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from email.mime.text import MIMEText
from urllib.parse import urlencode

import httpx

APPROVAL_SCHEMA = """
CREATE TABLE IF NOT EXISTS pending_approvals (
  id TEXT PRIMARY KEY,
  connector TEXT NOT NULL,
  action TEXT NOT NULL,
  title TEXT NOT NULL,
  summary TEXT NOT NULL,
  payload_json TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending',
  result TEXT,
  created_by TEXT NOT NULL DEFAULT 'Agent',
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  resolved_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_approvals_status ON pending_approvals(status, created_at DESC);
"""

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/calendar.readonly",
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/userinfo.email",
]
REDIRECT_URI = "http://127.0.0.1:4173/api/v1/connectors/google/callback"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.isoformat()


def ensure_tables(db) -> None:
    with db.connect() as c:
        c.executescript(APPROVAL_SCHEMA)


def expire_stale_approvals(db) -> None:
    ensure_tables(db)
    now_iso = _iso(_now())
    db.execute(
        "UPDATE pending_approvals SET status='expired', resolved_at=? WHERE status='pending' AND expires_at < ?",
        (now_iso, now_iso),
    )


# ---------- Google Workspace OAuth Token Management ----------
def get_google_config(db) -> dict:
    return db.get_setting("google_workspace.config", {}) or {}


def save_google_config(db, client_id: str, client_secret: str) -> dict:
    cfg = {
        "client_id": client_id.strip(),
        "client_secret": client_secret.strip(),
        "redirect_uri": REDIRECT_URI,
    }
    db.set_setting("google_workspace.config", cfg)
    return cfg


def get_google_tokens(db) -> dict:
    return db.get_setting("google_workspace.tokens", {}) or {}


def save_google_tokens(db, tokens: dict) -> None:
    db.set_setting("google_workspace.tokens", tokens)


def disconnect_google(db) -> None:
    db.delete_setting("google_workspace.tokens")


def build_google_auth_url(db) -> str:
    cfg = get_google_config(db)
    cid = cfg.get("client_id", "").strip()
    if not cid:
        raise ValueError("Google OAuth Client ID is not configured yet.")
    params = {
        "client_id": cid,
        "redirect_uri": cfg.get("redirect_uri") or REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(GOOGLE_SCOPES),
        "access_type": "offline",
        "prompt": "consent",
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


async def exchange_google_code(db, code: str) -> dict:
    cfg = get_google_config(db)
    cid = cfg.get("client_id", "").strip()
    csec = cfg.get("client_secret", "").strip()
    if not cid or not csec:
        raise ValueError("Google OAuth Client ID & Client Secret must be configured first.")
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": cid,
                "client_secret": csec,
                "redirect_uri": cfg.get("redirect_uri") or REDIRECT_URI,
                "grant_type": "authorization_code",
            },
        )
        data = r.json()
        if r.status_code != 200 or "access_token" not in data:
            raise ValueError(data.get("error_description") or data.get("error") or f"Google OAuth HTTP {r.status_code}")

        email = ""
        try:
            u = await c.get(
                "https://www.googleapis.com/oauth2/v2/userinfo",
                headers={"Authorization": f"Bearer {data['access_token']}"},
            )
            if u.status_code == 200:
                email = u.json().get("email", "")
        except Exception:  # noqa: BLE001
            pass

        expires_at = _iso(_now() + timedelta(seconds=int(data.get("expires_in", 3500)) - 60))
        prev = get_google_tokens(db)
        tokens = {
            "access_token": data["access_token"],
            "refresh_token": data.get("refresh_token") or prev.get("refresh_token", ""),
            "expires_at": expires_at,
            "email": email or prev.get("email", ""),
            "connected_at": _iso(_now()),
        }
        save_google_tokens(db, tokens)
        return tokens


async def get_valid_google_token(db) -> str:
    tokens = get_google_tokens(db)
    access = tokens.get("access_token")
    if not access:
        raise PermissionError("Google Workspace is not connected yet. Open ☰ → Connectors & Approvals to connect your Google account.")
    exp_str = tokens.get("expires_at", "")
    needs_refresh = False
    if exp_str:
        try:
            needs_refresh = datetime.fromisoformat(exp_str) <= _now()
        except ValueError:
            needs_refresh = True
    if not needs_refresh:
        return access

    refresh = tokens.get("refresh_token")
    cfg = get_google_config(db)
    if not refresh or not cfg.get("client_id") or not cfg.get("client_secret"):
        return access

    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.post(
            GOOGLE_TOKEN_URL,
            data={
                "client_id": cfg["client_id"],
                "client_secret": cfg["client_secret"],
                "refresh_token": refresh,
                "grant_type": "refresh_token",
            },
        )
        data = r.json()
        if r.status_code == 200 and "access_token" in data:
            tokens["access_token"] = data["access_token"]
            tokens["expires_at"] = _iso(_now() + timedelta(seconds=int(data.get("expires_in", 3500)) - 60))
            save_google_tokens(db, tokens)
            return tokens["access_token"]
    return access


# ---------- Read-Only Connector Actions (Option A: Instant Execution) ----------
async def read_gmail_inbox(db, query: str = "in:inbox", max_results: int = 6) -> str:
    token = await get_valid_google_token(db)
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.get(
            "https://gmail.googleapis.com/gmail/v1/users/me/messages",
            headers=headers,
            params={"q": query, "maxResults": max(1, min(12, max_results))},
        )
        if r.status_code != 200:
            raise ValueError(f"Gmail API HTTP {r.status_code}: {r.text[:200]}")
        msgs = r.json().get("messages") or []
        if not msgs:
            return f"No emails found matching '{query}'."
        lines = []
        for idx, m in enumerate(msgs[:max_results], 1):
            mr = await c.get(
                f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{m['id']}",
                headers=headers,
                params={"format": "metadata", "metadataHeaders": ["From", "Subject", "Date"]},
            )
            if mr.status_code != 200:
                continue
            md = mr.json()
            hdrs = {h["name"].lower(): h["value"] for h in md.get("payload", {}).get("headers", [])}
            subj = hdrs.get("subject", "(No subject)")
            frm = hdrs.get("from", "Unknown")
            dt = hdrs.get("date", "")
            snip = html.unescape(md.get("snippet", ""))[:160]
            lines.append(f"{idx}. [{subj}] from {frm} ({dt})\n   {snip}")
        return f"Gmail Inbox ({len(lines)} emails · query: {query}):\n" + "\n".join(lines)


async def read_google_calendar(db, days: int = 7) -> str:
    token = await get_valid_google_token(db)
    headers = {"Authorization": f"Bearer {token}"}
    now = _now()
    time_min = now.isoformat().replace("+00:00", "Z")
    time_max = (now + timedelta(days=max(1, min(30, days)))).isoformat().replace("+00:00", "Z")
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.get(
            "https://www.googleapis.com/calendar/v3/calendars/primary/events",
            headers=headers,
            params={
                "timeMin": time_min,
                "timeMax": time_max,
                "singleEvents": "true",
                "orderBy": "startTime",
                "maxResults": 15,
            },
        )
        if r.status_code != 200:
            raise ValueError(f"Google Calendar API HTTP {r.status_code}: {r.text[:200]}")
        items = r.json().get("items") or []
        if not items:
            return f"No upcoming Google Calendar events in the next {days} days."
        lines = []
        for idx, ev in enumerate(items, 1):
            st = ev.get("start", {}).get("dateTime") or ev.get("start", {}).get("date") or "?"
            en = ev.get("end", {}).get("dateTime") or ev.get("end", {}).get("date") or ""
            loc = f" · @ {ev['location']}" if ev.get("location") else ""
            lines.append(f"{idx}. {ev.get('summary', '(Untitled)')} — {st} → {en}{loc}")
        return f"Google Calendar (next {days} days · {len(lines)} events):\n" + "\n".join(lines)


async def read_browser_url(url: str) -> str:
    clean = url.strip()
    if not clean:
        raise ValueError("Please provide a URL to read.")
    if not re.match(r"^https?://", clean, re.IGNORECASE):
        clean = "https://" + clean
    async with httpx.AsyncClient(timeout=15, follow_redirects=True, headers={"User-Agent": "AIWorkroom-Browser/1.0"}) as c:
        r = await c.get(clean)
        if r.status_code >= 400:
            raise ValueError(f"HTTP {r.status_code} when fetching {clean}")
        raw_html = r.text[:180000]
        title_m = re.search(r"<title[^>]*>(.*?)</title>", raw_html, re.IGNORECASE | re.DOTALL)
        title = html.unescape(re.sub(r"\s+", " ", title_m.group(1))).strip() if title_m else clean
        no_script = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", raw_html, flags=re.IGNORECASE | re.DOTALL)
        text = html.unescape(re.sub(r"<[^>]+>", " ", no_script))
        text = re.sub(r"\s+", " ", text).strip()[:2800]
        return f"Web Page [{title}] ({clean}):\n{text}"


# ---------- Approval-Gated Write Actions (Draft -> Approve on iPhone -> Execute) ----------
def create_approval_draft(
    db,
    connector: str,
    action: str,
    title: str,
    summary: str,
    payload: dict,
    created_by: str = "Agent",
) -> dict:
    ensure_tables(db)
    expire_stale_approvals(db)
    aid = str(uuid.uuid4())
    now = _now()
    exp = now + timedelta(minutes=15)
    db.execute(
        "INSERT INTO pending_approvals(id, connector, action, title, summary, payload_json, status, created_by, created_at, expires_at) "
        "VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?)",
        (aid, connector, action, title[:160], summary[:600], json.dumps(payload, ensure_ascii=False), created_by, _iso(now), _iso(exp)),
    )
    return {
        "id": aid,
        "connector": connector,
        "action": action,
        "title": title[:160],
        "summary": summary[:600],
        "payload": payload,
        "status": "pending",
        "created_by": created_by,
        "created_at": _iso(now),
        "expires_at": _iso(exp),
    }


def list_approvals(db, limit: int = 25) -> list[dict]:
    expire_stale_approvals(db)
    rows = db.query(
        "SELECT id, connector, action, title, summary, payload_json, status, result, created_by, created_at, expires_at, resolved_at "
        "FROM pending_approvals ORDER BY CASE WHEN status='pending' THEN 0 ELSE 1 END, created_at DESC LIMIT ?",
        (limit,),
    )
    out = []
    for r in rows:
        try:
            payload = json.loads(r["payload_json"])
        except Exception:  # noqa: BLE001
            payload = {}
        out.append({
            "id": r["id"],
            "connector": r["connector"],
            "action": r["action"],
            "title": r["title"],
            "summary": r["summary"],
            "payload": payload,
            "status": r["status"],
            "result": r["result"],
            "created_by": r["created_by"],
            "created_at": r["created_at"],
            "expires_at": r["expires_at"],
            "resolved_at": r["resolved_at"],
        })
    return out


async def approve_and_execute(db, approval_id: str, actor: str, edited_payload: dict | None = None) -> dict:
    expire_stale_approvals(db)
    rows = db.query("SELECT * FROM pending_approvals WHERE id=?", (approval_id,))
    if not rows:
        raise ValueError("Approval request not found.")
    row = rows[0]
    if row["status"] != "pending":
        raise ValueError(f"Approval is already '{row['status']}' and cannot be executed.")

    payload = edited_payload if isinstance(edited_payload, dict) else json.loads(row["payload_json"])
    connector = row["connector"]
    action = row["action"]

    try:
        if connector == "gmail" and action == "send_email":
            token = await get_valid_google_token(db)
            to_addr = str(payload.get("to", "")).strip()
            subject = str(payload.get("subject", "(No Subject)")).strip()
            body_text = str(payload.get("body", "")).strip()
            if not to_addr:
                raise ValueError("Recipient 'to' email address is required.")
            mime = MIMEText(body_text, "plain", "utf-8")
            mime["to"] = to_addr
            mime["subject"] = subject
            raw_b64 = base64.urlsafe_b64encode(mime.as_bytes()).decode("ascii")
            async with httpx.AsyncClient(timeout=20) as c:
                r = await c.post(
                    "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
                    headers={"Authorization": f"Bearer {token}"},
                    json={"raw": raw_b64},
                )
                if r.status_code not in (200, 201):
                    raise ValueError(f"Gmail Send HTTP {r.status_code}: {r.text[:220]}")
                result_msg = f"✔ Sent email to {to_addr} (Subject: '{subject}')."

        elif connector == "gcal" and action == "create_event":
            token = await get_valid_google_token(db)
            summary = str(payload.get("summary", "New Event")).strip()
            start_iso = str(payload.get("start", "")).strip()
            end_iso = str(payload.get("end", "")).strip()
            if not start_iso:
                st_dt = _now().astimezone() + timedelta(hours=1)
                start_iso = st_dt.replace(minute=0, second=0, microsecond=0).isoformat()
            if not end_iso:
                try:
                    end_iso = (datetime.fromisoformat(start_iso) + timedelta(hours=1)).isoformat()
                except ValueError:
                    end_iso = start_iso
            event_body = {
                "summary": summary,
                "location": str(payload.get("location", "")),
                "description": str(payload.get("description", "")),
                "start": {"dateTime": start_iso},
                "end": {"dateTime": end_iso},
            }
            async with httpx.AsyncClient(timeout=20) as c:
                r = await c.post(
                    "https://www.googleapis.com/calendar/v3/calendars/primary/events",
                    headers={"Authorization": f"Bearer {token}"},
                    json=event_body,
                )
                if r.status_code not in (200, 201):
                    raise ValueError(f"Google Calendar HTTP {r.status_code}: {r.text[:220]}")
                result_msg = f"✔ Created Google Calendar event '{summary}' ({start_iso})."

        elif connector == "browser" and action == "open_url":
            import asyncio
            from . import macos_controller

            url = str(payload.get("url", "")).strip()
            if not re.match(r"^https?://", url, re.IGNORECASE):
                url = "https://" + url
            await asyncio.create_subprocess_exec("/usr/bin/open", url, env=macos_controller.ENRICHED_ENV)
            result_msg = f"✔ Opened '{url}' in MacBook Pro browser."

        else:
            raise ValueError(f"Unsupported approval action: {connector}.{action}")

        ts = _iso(_now())
        db.execute(
            "UPDATE pending_approvals SET status='approved', result=?, payload_json=?, resolved_at=? WHERE id=?",
            (result_msg, json.dumps(payload, ensure_ascii=False), ts, approval_id),
        )
        db.audit(actor, f"connector.approve.{connector}.{action}", approval_id, result_msg)
        return {"id": approval_id, "status": "approved", "result": result_msg}
    except Exception as e:  # noqa: BLE001
        ts = _iso(_now())
        db.execute(
            "UPDATE pending_approvals SET status='failed', result=?, resolved_at=? WHERE id=?",
            (str(e)[:500], ts, approval_id),
        )
        db.audit(actor, f"connector.failed.{connector}.{action}", approval_id, str(e)[:500])
        raise ValueError(str(e))


def reject_approval(db, approval_id: str, actor: str) -> dict:
    ensure_tables(db)
    ts = _iso(_now())
    updated = db.execute(
        "UPDATE pending_approvals SET status='rejected', result='Rejected by Admin', resolved_at=? WHERE id=? AND status='pending'",
        (ts, approval_id),
    )
    if not updated:
        raise ValueError("Pending approval not found or already resolved.")
    db.audit(actor, "connector.reject", approval_id, "Rejected by Admin")
    return {"id": approval_id, "status": "rejected", "result": "Rejected by Admin"}


def get_connectors_status(db) -> dict:
    cfg = get_google_config(db)
    tokens = get_google_tokens(db)
    items = list_approvals(db, limit=25)
    pending_count = sum(1 for x in items if x["status"] == "pending")
    return {
        "google_configured": bool(cfg.get("client_id") and cfg.get("client_secret")),
        "google_connected": bool(tokens.get("access_token")),
        "google_email": tokens.get("email") or "",
        "redirect_uri": cfg.get("redirect_uri") or REDIRECT_URI,
        "client_id_preview": (cfg.get("client_id", "")[:18] + "…") if cfg.get("client_id") else "",
        "policy": "Option A: Read-only runs immediately; Write/Send/Create requires Admin approval from iPhone or Web.",
        "pending_count": pending_count,
        "approvals": items,
    }


async def handle_natural_connector_intent(db, prompt: str) -> tuple[list[str], list[str]]:
    """Detects natural-language Gmail/Calendar/Browser read & draft intents from any Agent prompt.
    Returns (read_context_blocks, draft_notification_blocks)."""
    raw = prompt.strip()
    low = raw.lower()
    read_blocks: list[str] = []
    draft_blocks: list[str] = []

    # 1. Approval-Gated WRITE: Send Email draft
    if any(w in low for w in ["gửi mail", "gửi email", "soạn mail", "soạn email", "send email", "send mail", "draft email"]):
        email_m = re.search(r"([a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,})", raw)
        to_addr = email_m.group(1) if email_m else ""
        subj_m = re.search(r"(?:tiêu đề|subject)\s*[:\-]?\s*([^\n,;]+)", raw, re.IGNORECASE)
        body_m = re.search(r"(?:nội dung|body|message)\s*[:\-]?\s*(.+)$", raw, re.IGNORECASE | re.DOTALL)
        subj = subj_m.group(1).strip() if subj_m else "Message from AI Workroom"
        body_txt = body_m.group(1).strip() if body_m else raw
        draft = create_approval_draft(
            db,
            connector="gmail",
            action="send_email",
            title=f"Send Email → {to_addr or '(Enter recipient)'}",
            summary=f"Subject: {subj}\nBody: {body_txt[:220]}",
            payload={"to": to_addr, "subject": subj, "body": body_txt},
            created_by="Agent",
        )
        draft_blocks.append(
            f"⏳ [Approval Required · Gmail] Drafted email to '{to_addr or 'TBD'}' (Subject: '{subj}'). "
            f"Open ☰ → Connectors & Approvals on iPhone to Approve & Send. (ID: {draft['id'][:8]})"
        )
        return read_blocks, draft_blocks

    # 2. Approval-Gated WRITE: Create Calendar Event draft
    if any(w in low for w in ["đặt lịch", "tạo lịch", "thêm sự kiện", "tạo sự kiện", "schedule meeting", "create event", "add to calendar"]):
        st_dt = _now().astimezone() + timedelta(hours=1)
        start_iso = st_dt.replace(minute=0, second=0, microsecond=0).isoformat()
        end_iso = (st_dt.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)).isoformat()
        draft = create_approval_draft(
            db,
            connector="gcal",
            action="create_event",
            title=f"Calendar Event: {raw[:60]}",
            summary=f"Start: {start_iso}\nEnd: {end_iso}\nRequest: {raw[:200]}",
            payload={"summary": raw[:90], "start": start_iso, "end": end_iso, "location": "", "description": raw},
            created_by="Agent",
        )
        draft_blocks.append(
            f"⏳ [Approval Required · Google Calendar] Drafted event '{raw[:60]}'. "
            f"Open ☰ → Connectors & Approvals on iPhone to Approve & Add. (ID: {draft['id'][:8]})"
        )
        return read_blocks, draft_blocks

    # 3. Read-Only (Option A: Instant): Read Gmail Inbox
    if any(w in low for w in ["đọc email", "đọc mail", "kiểm tra mail", "kiểm tra gmail", "hộp thư", "check email", "read email", "unread email"]):
        try:
            q = "is:unread" if any(w in low for w in ["chưa đọc", "unread"]) else "in:inbox"
            read_blocks.append(await read_gmail_inbox(db, query=q, max_results=6))
        except Exception as e:  # noqa: BLE001
            read_blocks.append(f"[Gmail Connector Notice] {e}")

    # 4. Read-Only (Option A: Instant): Read Google Calendar
    if any(w in low for w in ["xem lịch", "kiểm tra lịch", "lịch hôm nay", "lịch tuần này", "lịch họp", "check calendar", "my schedule", "upcoming events"]):
        try:
            days = 1 if ("hôm nay" in low or "today" in low) else 7
            read_blocks.append(await read_google_calendar(db, days=days))
        except Exception as e:  # noqa: BLE001
            read_blocks.append(f"[Google Calendar Notice] {e}")

    # 5. Read-Only (Option A: Instant): Read & Summarize Web Page URL
    if any(w in low for w in ["đọc trang", "tóm tắt trang", "tóm tắt link", "đọc link", "summarize url", "read webpage", "read url"]):
        url_m = re.search(r"(https?://[^\s]+)", raw)
        if url_m:
            try:
                read_blocks.append(await read_browser_url(url_m.group(1)))
            except Exception as e:  # noqa: BLE001
                read_blocks.append(f"[Browser Connector Notice] {e}")

    return read_blocks, draft_blocks
