"""Real-Time Web, Google, X (Twitter), and Facebook Research Engine powered by `qwen3:14b`.

Features:
- Fast multi-source web retrieval (Google News RSS + DuckDuckGo HTML with site:x.com / site:facebook.com filtering).
- Optional Gemini Google Search Grounding fallback when Keychain API key is configured and open web yields sparse results.
- Synthesizes clear Vietnamese summaries with clickable citation links using `qwen3:14b` (auto-unloads after 5m).
- Seamless handoff to Closed-Loop Vision Agent (`qwen2.5vl:7b`) for logged-in X / Facebook content directly on MacBook Safari/Chrome.
"""
from __future__ import annotations

import asyncio
import html
import re
import urllib.parse
import xml.etree.ElementTree as ET

import httpx

SEARCH_MODEL = "qwen3:14b"
GEMINI_GROUNDING_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent"

_X_RE = re.compile(r"\b(x\.com|twitter|tweet|tweets)\b|trên\s+x\b|bài\s+trên\s+x\b|tin\s+trên\s+x\b", re.I)
_FB_RE = re.compile(r"\b(facebook|fb\.com)\b|trên\s+fb\b|trên\s+facebook|bài\s+trên\s+fb\b", re.I)
_WEB_RE = re.compile(
    r"(?:\b(google|search\s+web|web\s+search|latest\s+news|news\s+about)\b|"
    r"tìm\s+kiếm|tra\s+google|tìm\s+google|tìm\s+trên\s+mạng|tìm\s+thông\s+tin|"
    r"tin\s+tức|tin\s+mới\s+nhất|cập\s+nhật\s+mới\s+nhất|giá\s+vàng|tỷ\s+giá|thời\s+tiết\s+hôm\s+nay|"
    r"tổng\s+hợp\s+tin|có\s+tin\s+gì\s+mới)",
    re.I,
)


def detect_web_search_intent(prompt: str) -> tuple[bool, str]:
    """Return (should_search, source): source in {'x', 'facebook', 'google', 'all'}."""
    raw = (prompt or "").strip()
    if not raw:
        return False, "all"
    # Don't hijack explicit macOS / Antigravity commands
    low = raw.lower()
    if "antigravity" in low and any(w in low for w in ("vào mục", "khung chat", "dán", "gửi đi", "chọn model")):
        return False, "all"
    if _X_RE.search(raw):
        return True, "x"
    if _FB_RE.search(raw):
        return True, "facebook"
    if _WEB_RE.search(raw):
        return True, "google"
    return False, "all"


def build_scoped_query(query: str, source: str = "all") -> str:
    clean = re.sub(
        r"^(?:hãy\s+)?(?:tìm\s+kiếm|tra\s+google|tìm\s+google|tìm\s+trên\s+mạng|tìm\s+thông\s+tin|tìm|search|google)\s+(?:về\s+|cho\s+tôi\s+|giúp\s+tôi\s+)?",
        "",
        (query or "").strip(),
        flags=re.IGNORECASE,
    ).strip()
    clean = clean or (query or "").strip()
    src = (source or "all").lower()
    if src == "x" and "site:x.com" not in clean.lower():
        return f"site:x.com {clean}"
    if src == "facebook" and "site:facebook.com" not in clean.lower():
        return f"site:facebook.com {clean}"
    return clean


async def _fetch_google_news_rss(client: httpx.AsyncClient, query: str, limit: int = 6) -> list[dict]:
    encoded = urllib.parse.quote_plus(query)
    url = f"https://news.google.com/rss/search?q={encoded}&hl=vi&gl=VN&ceid=VN:vi"
    try:
        r = await client.get(url, timeout=6.0)
        if r.status_code != 200:
            return []
        root = ET.fromstring(r.text)
        out: list[dict] = []
        for item in root.findall(".//item")[:limit]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub = (item.findtext("pubDate") or "").strip()
            src_el = item.find("source")
            publisher = (src_el.text or "").strip() if src_el is not None and src_el.text else "Google News"
            clean_title = title
            if publisher and clean_title.endswith(f" - {publisher}"):
                clean_title = clean_title[: -(len(publisher) + 3)].strip()
            if clean_title and link:
                out.append({
                    "title": clean_title,
                    "publisher": publisher,
                    "url": link,
                    "snippet": f"{publisher} · {pub[:16]}" if pub else publisher,
                    "origin": "google_news",
                })
        return out
    except Exception:  # noqa: BLE001
        return []


def _unwrap_ddg_url(href: str) -> str:
    if not href:
        return ""
    if href.startswith("//"):
        href = "https:" + href
    parsed = urllib.parse.urlparse(href)
    qs = urllib.parse.parse_qs(parsed.query)
    if "uddg" in qs and qs["uddg"]:
        return qs["uddg"][0]
    return href


async def _fetch_duckduckgo_html(client: httpx.AsyncClient, query: str, limit: int = 8) -> list[dict]:
    encoded = urllib.parse.quote_plus(query)
    url = f"https://html.duckduckgo.com/html/?q={encoded}"
    try:
        r = await client.get(url, timeout=6.5)
        if r.status_code != 200:
            return []
        body = r.text
        links = re.findall(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', body, re.S)
        snippets = re.findall(r'<a[^>]+class="result__snippet"[^>]*>(.*?)</a>|<div[^>]+class="result__snippet"[^>]*>(.*?)</div>', body, re.S)
        out: list[dict] = []
        for idx, (href, raw_title) in enumerate(links[:limit]):
            title = html.unescape(re.sub(r"<[^>]+>", "", raw_title)).strip()
            real_url = _unwrap_ddg_url(html.unescape(href))
            snip = ""
            if idx < len(snippets):
                raw_s = snippets[idx][0] or snippets[idx][1] or ""
                snip = html.unescape(re.sub(r"<[^>]+>", "", raw_s)).strip()
            if title and real_url.startswith("http"):
                host = urllib.parse.urlparse(real_url).netloc.replace("www.", "")
                out.append({
                    "title": title,
                    "publisher": host or "Web",
                    "url": real_url,
                    "snippet": snip[:220],
                    "origin": "web_search",
                })
        return out
    except Exception:  # noqa: BLE001
        return []


async def _fetch_gemini_grounding(client: httpx.AsyncClient, query: str) -> tuple[str, list[dict]]:
    """Optional Gemini Google Search Grounding fallback using Keychain Google AI Studio key."""
    try:
        from ..api.legacy import gemini_key
        key = gemini_key()
    except Exception:  # noqa: BLE001
        key = ""
    if not key:
        return "", []
    try:
        r = await client.post(
            GEMINI_GROUNDING_URL,
            headers={"x-goog-api-key": key},
            json={
                "contents": [{"parts": [{"text": f"Tìm kiếm thông tin mới nhất và tóm tắt ngắn gọn bằng tiếng Việt kèm nguồn: {query}"}]}],
                "tools": [{"google_search": {}}],
            },
            timeout=15.0,
        )
        if r.status_code != 200:
            return "", []
        d = r.json()
        cand = (d.get("candidates") or [{}])[0]
        parts = cand.get("content", {}).get("parts", [])
        text = "\n".join(p.get("text", "") for p in parts if p.get("text")).strip()
        chunks = cand.get("groundingMetadata", {}).get("groundingChunks", []) or []
        results: list[dict] = []
        for ch in chunks[:6]:
            w = ch.get("web") or {}
            if w.get("uri"):
                results.append({
                    "title": w.get("title") or w["uri"],
                    "url": w["uri"],
                    "snippet": "Verified via Google Search Grounding",
                    "origin": "gemini_grounding",
                })
        return text, results
    except Exception:  # noqa: BLE001
        return "", []


async def fetch_web_results(query: str, source: str = "all", max_results: int = 8) -> dict:
    scoped = build_scoped_query(query, source)
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15",
        "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8",
    }
    async with httpx.AsyncClient(headers=headers, follow_redirects=True) as client:
        tasks = [_fetch_duckduckgo_html(client, scoped, limit=max_results)]
        if source in ("all", "google"):
            tasks.append(_fetch_google_news_rss(client, query, limit=6))
        else:
            tasks.append(_fetch_google_news_rss(client, scoped, limit=4))

        gathered = await asyncio.gather(*tasks, return_exceptions=True)
        merged: list[dict] = []
        seen_urls: set[str] = set()
        for res in gathered:
            if isinstance(res, list):
                for item in res:
                    u = item.get("url", "")
                    if u and u not in seen_urls:
                        seen_urls.add(u)
                        merged.append(item)

        grounding_text = ""
        has_rich_web = any(it.get("origin") == "web_search" for it in merged)
        needs_fact_grounding = bool(
            re.search(r"(?:giá|bao\s+nhiêu|price|cost|thông\s+số|specs|cấu\s+hình|so\s+sánh|ra\s+mắt)", query, re.I)
        )
        if len(merged) < 2 or (needs_fact_grounding and not has_rich_web):
            grounding_text, g_items = await _fetch_gemini_grounding(client, scoped)
            for item in g_items:
                u = item.get("url", "")
                if u and u not in seen_urls:
                    seen_urls.add(u)
                    merged.append(item)

    merged = merged[:max_results]
    social_login_hint = source in ("x", "facebook") and len(merged) < 3
    return {
        "query": query,
        "scoped_query": scoped,
        "source": source,
        "results": merged,
        "grounding_text": grounding_text,
        "social_login_hint": social_login_hint,
    }


def _build_spoken_summary(text: str, max_chars: int = 180) -> str:
    """Extract 1-2 crisp, decisive spoken sentences without URLs, markdown, or clutter."""
    s = re.sub(r"https?://\S+", "", text or "")
    s = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", s)
    s = re.sub(r"\[\d+\]", "", s)
    s = re.sub(r"(?m)^\s*(?:🔎|💡|Nguồn tham khảo|Ghi chú).*$", "", s)
    s = re.sub(r"(?m)^\s*[-–•*]+\s*", "", s)
    s = re.sub(r"[#*_`•─—>|]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    if not s:
        return ""
    sentences = [p.strip() for p in re.split(r"(?<=[\.\!\?])\s+", s) if p.strip()]
    picked = ""
    for sent in sentences[:2]:
        cand = f"{picked} {sent}".strip() if picked else sent
        if len(cand) <= max_chars or not picked:
            picked = cand
        else:
            break
    if len(picked) > max_chars:
        picked = picked[:max_chars].rsplit(" ", 1)[0].rstrip(",;:") + "."
    return picked


async def search_and_synthesize(
    db,
    ollama,
    models,
    *,
    query: str,
    source: str = "all",
    use_vision_if_gated: bool = False,
    browser_app: str = "Safari",
    actor: str = "iPhone 16 Pro Max",
) -> dict:
    """Fetch live Web/Google/X/Facebook results and synthesize a concise Vietnamese answer with `qwen3:14b`.
    Never dumps raw long URLs into the readable summary; returns clean structured `sources` + crisp `spoken_summary`."""
    clean_q = (query or "").strip()
    if not clean_q:
        raise ValueError("Please enter a search query.")

    fetched = await fetch_web_results(clean_q, source=source, max_results=6)
    results = fetched["results"]
    clean_sources = [
        {
            "title": it.get("title", "")[:120],
            "publisher": it.get("publisher") or urllib.parse.urlparse(it.get("url", "")).netloc.replace("www.", "") or "Web",
            "url": it.get("url", ""),
        }
        for it in results[:5]
        if it.get("url")
    ]

    if use_vision_if_gated and fetched["social_login_hint"]:
        from . import vision_agent

        target_url = "https://x.com/search?q=" + urllib.parse.quote_plus(clean_q) if source == "x" else "https://www.facebook.com/search/top?q=" + urllib.parse.quote_plus(clean_q)
        vision_res = await vision_agent.run_goal(
            db,
            ollama,
            models,
            goal=f"Mở trang {target_url} trên {browser_app}, đọc các bài đăng mới nhất liên quan đến '{clean_q}' và tóm tắt ngắn gọn bằng tiếng Việt trong 2-3 câu.",
            target_app=browser_app,
            max_steps=5,
            actor=actor,
        )
        v_sum = vision_res.get("summary") or vision_res.get("last_action") or "Đã đọc xong nội dung trên Safari."
        return {
            "mode": "vision_social_handoff",
            "model": vision_agent.VISION_MODEL,
            "query": clean_q,
            "source": source,
            "summary": v_sum,
            "spoken_summary": _build_spoken_summary(v_sum),
            "results": results,
            "sources": clean_sources,
            "vision_status": vision_res,
            "social_login_hint": True,
        }

    # Pass ONLY compact titles + publishers + short snippets (NO giant base64 URLs -> 15x faster!)
    context_lines = [
        f"[{i}] ({it.get('publisher') or 'Web'}) {it['title']}"
        + (f" — {it['snippet']}" if it.get("snippet") and it["snippet"] != it.get("publisher") else "")
        for i, it in enumerate(results[:6], start=1)
    ]
    if fetched.get("grounding_text"):
        context_lines.append(f"[Grounding] {fetched['grounding_text'][:900]}")

    if not context_lines:
        fallback_msg = (
            f"Không tìm thấy dữ liệu công khai cho \"{clean_q}\"."
            + (" Bạn có thể bấm 👁 Read Safari để Vision Agent đọc trực tiếp trên trình duyệt đã đăng nhập."
               if source in ("x", "facebook") else "")
        )
        return {
            "mode": "web_search",
            "model": SEARCH_MODEL,
            "query": clean_q,
            "source": source,
            "summary": fallback_msg,
            "spoken_summary": f"Chưa tìm thấy thông tin công khai cho {clean_q}.",
            "results": [],
            "sources": [],
            "social_login_hint": source in ("x", "facebook"),
        }

    sys_prompt = (
        "Bạn là trợ lý tìm kiếm CHÍNH XÁC TUYỆT ĐỐI, ngắn gọn và dứt khoát bằng tiếng Việt.\n"
        "QUY TẮC BẮT BUỘC (KHÔNG ĐƯỢC BỊA ĐẶT):\n"
        "1. Chỉ lấy giá cả/số liệu thuộc CHÍNH XÁC sản phẩm hoặc đối tượng người dùng hỏi. BỎ QUA hoàn toàn các bài viết nói về sản phẩm khác (ví dụ bài 'iPhone rẻ nhất có iOS 27 như iPhone 18 Pro giá 3-4 triệu' KHÔNG phải giá của iPhone 18 Pro Max!).\n"
        "2. Phân biệt rõ 'MỨC GIẢM GIÁ' (giảm 1–4 triệu) với 'GIÁ BÁN NIÊM YẾT'. TUYỆT ĐỐI KHÔNG nhầm mức giảm giá thành giá bán.\n"
        "3. Nếu nguồn chỉ nêu mức giảm giá mà KHÔNG ghi rõ giá bán thực tế của đúng sản phẩm đó, phải nói thẳng: 'Nguồn hiện có chưa ghi rõ giá bán niêm yết cụ thể, chỉ ghi nhận ...'.\n"
        "4. Trả lời đúng 2–3 gạch đầu dòng siêu gọn (tối đa 65 từ). TUYỆT ĐỐI KHÔNG in đường link URL."
    )
    user_msg = f"Câu hỏi: {clean_q}\n\nDữ liệu mới nhất:\n" + "\n".join(context_lines)

    summary = ""
    used_model = SEARCH_MODEL
    for cand_model, timeout_s in [(SEARCH_MODEL, 32.0), ("qwen2.5vl:7b", 18.0)]:
        try:
            await models.ensure(cand_model)
            models.acquire(cand_model)
            try:
                opts = models.options_for(
                    cand_model,
                    {"temperature": 0.15, "max_tokens": 220, "think": False},
                )
                reply = await asyncio.wait_for(
                    ollama.chat(
                        cand_model,
                        [{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_msg}],
                        opts,
                    ),
                    timeout=timeout_s,
                )
                if reply and reply.strip():
                    summary = re.sub(r"https?://\S+", "", reply).strip()
                    used_model = cand_model
                    break
            finally:
                models.release(cand_model)
        except Exception:  # noqa: BLE001
            continue

    if not summary:
        # Clean concise fallback WITHOUT any raw URLs
        top_bullets = [f"• {it['title']} ({it.get('publisher', 'Web')})" for it in results[:3]]
        summary = "\n".join(top_bullets)

    spoken = _build_spoken_summary(summary)
    if fetched["social_login_hint"]:
        summary += "\n\n💡 Bấm 👁 Read Safari để đọc trực tiếp bài đăng cần đăng nhập."

    return {
        "mode": "web_search",
        "model": used_model,
        "query": clean_q,
        "source": source,
        "summary": summary.strip(),
        "spoken_summary": spoken,
        "results": results,
        "sources": clean_sources,
        "social_login_hint": fetched["social_login_hint"],
    }


async def stream_search_and_synthesize(
    db,
    ollama,
    models,
    *,
    query: str,
    source: str = "all",
    actor: str = "iPhone 16 Pro Max",
):
    """Async generator yielding live SSE events: status -> sources -> delta (token-by-token) -> done."""
    clean_q = (query or "").strip()
    if not clean_q:
        yield {"type": "error", "error": "Please enter a search query."}
        return

    yield {"type": "status", "text": f"Đang tìm nguồn {source.upper()}..."}
    fetched = await fetch_web_results(clean_q, source=source, max_results=6)
    results = fetched["results"]
    clean_sources = [
        {
            "title": it.get("title", "")[:120],
            "publisher": it.get("publisher") or urllib.parse.urlparse(it.get("url", "")).netloc.replace("www.", "") or "Web",
            "url": it.get("url", ""),
        }
        for it in results[:5]
        if it.get("url")
    ]
    yield {
        "type": "sources",
        "sources": clean_sources,
        "social_login_hint": fetched["social_login_hint"],
    }

    context_lines = [
        f"[{i}] ({it.get('publisher') or 'Web'}) {it['title']}"
        + (f" — {it['snippet']}" if it.get("snippet") and it["snippet"] != it.get("publisher") else "")
        for i, it in enumerate(results[:6], start=1)
    ]
    if fetched.get("grounding_text"):
        context_lines.append(f"[Grounding] {fetched['grounding_text'][:900]}")

    if not context_lines:
        msg = (
            f"Không tìm thấy dữ liệu công khai cho \"{clean_q}\"."
            + (" Bấm 👁 Read Safari để Vision Agent đọc trực tiếp trên trình duyệt." if source in ("x", "facebook") else "")
        )
        yield {"type": "delta", "text": msg}
        yield {
            "type": "done",
            "model": SEARCH_MODEL,
            "summary": msg,
            "spoken_summary": f"Chưa tìm thấy thông tin công khai cho {clean_q}.",
            "sources": [],
            "social_login_hint": source in ("x", "facebook"),
        }
        return

    sys_prompt = (
        "Bạn là trợ lý tìm kiếm CHÍNH XÁC TUYỆT ĐỐI, ngắn gọn và dứt khoát bằng tiếng Việt.\n"
        "QUY TẮC BẮT BUỘC (KHÔNG ĐƯỢC BỊA ĐẶT):\n"
        "1. Chỉ lấy giá cả/số liệu thuộc CHÍNH XÁC sản phẩm hoặc đối tượng người dùng hỏi. BỎ QUA hoàn toàn các bài viết nói về sản phẩm khác (ví dụ bài 'iPhone rẻ nhất có iOS 27 như iPhone 18 Pro giá 3-4 triệu' KHÔNG phải giá của iPhone 18 Pro Max!).\n"
        "2. Phân biệt rõ 'MỨC GIẢM GIÁ' (giảm 1–4 triệu) với 'GIÁ BÁN NIÊM YẾT'. TUYỆT ĐỐI KHÔNG nhầm mức giảm giá thành giá bán.\n"
        "3. Nếu nguồn chỉ nêu mức giảm giá mà KHÔNG ghi rõ giá bán thực tế của đúng sản phẩm đó, phải nói thẳng: 'Nguồn hiện có chưa ghi rõ giá bán niêm yết cụ thể, chỉ ghi nhận ...'.\n"
        "4. Trả lời đúng 2–3 gạch đầu dòng siêu gọn (tối đa 65 từ). TUYỆT ĐỐI KHÔNG in đường link URL."
    )
    user_msg = f"Câu hỏi: {clean_q}\n\nDữ liệu mới nhất:\n" + "\n".join(context_lines)

    acc: list[str] = []
    used_model = SEARCH_MODEL
    streamed_ok = False
    for cand_model in (SEARCH_MODEL, "qwen2.5vl:7b"):
        try:
            await models.ensure(cand_model)
            models.acquire(cand_model)
            try:
                opts = models.options_for(cand_model, {"temperature": 0.15, "max_tokens": 220, "think": False})
                async for ch in ollama.stream_chat(
                    cand_model,
                    [{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_msg}],
                    opts,
                ):
                    txt = ch.get("text")
                    if txt:
                        acc.append(txt)
                        yield {"type": "delta", "text": txt}
                if acc:
                    used_model = cand_model
                    streamed_ok = True
                    break
            finally:
                models.release(cand_model)
        except Exception:  # noqa: BLE001
            if acc:
                streamed_ok = True
                break
            continue

    if not streamed_ok:
        fallback = "\n".join(f"• {it['title']} ({it.get('publisher', 'Web')})" for it in results[:3])
        acc = [fallback]
        yield {"type": "delta", "text": fallback}

    full = re.sub(r"https?://\S+", "", "".join(acc)).strip()
    if fetched["social_login_hint"]:
        hint = "\n\n💡 Bấm 👁 Read Safari để đọc trực tiếp bài đăng cần đăng nhập."
        full += hint
        yield {"type": "delta", "text": hint}

    yield {
        "type": "done",
        "model": used_model,
        "summary": full,
        "spoken_summary": _build_spoken_summary(full),
        "sources": clean_sources,
        "social_login_hint": fetched["social_login_hint"],
    }
