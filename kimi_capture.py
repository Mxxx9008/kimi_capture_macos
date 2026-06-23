#!/usr/bin/env python3
"""
Capture Kimi chat — fully automated.
Send a message → wait for AI reply → save structured JSON.

Usage:
  python3 kimi_capture.py "你的问题"                   # 快速模式 (default)
  python3 kimi_capture.py "思考" "你的问题"              # 思考模式
  python3 kimi_capture.py "你的问题" --frida            # with URL capture
  python3 kimi_capture.py "思考" "问题" --frida         # 思考 + URL
  python3 kimi_capture.py "问题" /path/to/out.json --frida
  python3 kimi_capture.py --frida                       # manual capture

Setup (one-time):
  pip install uiautomator2
  python3 -m uiautomator2 init
"""

import subprocess
import time
import json
import os
import re
import sys
import secrets
import html as _html

# ── uiautomator2 ──────────────────────────────────────────────
try:
    import uiautomator2 as u2
    _HAS_U2 = True
except ImportError:
    _HAS_U2 = False

# ── Configuration ──────────────────────────────────────────────
ADB = os.path.expanduser("~/Library/Android/sdk/platform-tools/adb")
DEVICE = "19161FDEE0J82D"
OUTPUT = os.path.expanduser("~/Desktop/kimi_capture.json")
TIMEOUT = 240
PACKAGE = "com.moonshot.kimichat"

# ── Frida WebView URL hook ─────────────────────────────────────
FRIDA_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "frida_webview_url.js")
_frida_proc = None
_frida_output = "/tmp/frida_kimi_output.txt"


def _start_frida():
    global _frida_proc

    # Kill stale Frida host processes
    subprocess.run(["pkill", "-9", "-f", "frida.*kimi"], capture_output=True)
    time.sleep(0.5)

    # Restart frida-server
    subprocess.run([ADB, "-s", DEVICE, "shell",
                    "su", "-c", "killall frida-server-17 2>/dev/null; true"],
                   capture_output=True)
    time.sleep(0.5)
    subprocess.run([ADB, "-s", DEVICE, "shell",
                    "su", "-c", "nohup /data/local/tmp/frida-server-17 &"],
                   capture_output=True)
    time.sleep(1.5)

    # Ensure Kimi is running (use am start, not monkey)
    subprocess.run([ADB, "-s", DEVICE, "shell",
                    "am", "start", "-n", f"{PACKAGE}/.MainActivity"],
                   capture_output=True)
    time.sleep(4)
    _ensure_unlocked()

    # Retry PID detection
    pid = ""
    for attempt in range(5):
        result = subprocess.run([ADB, "-s", DEVICE, "shell", "pidof", PACKAGE],
                                capture_output=True, text=True)
        pid = result.stdout.strip().split()[0] if result.stdout.strip() else ""
        if pid:
            break
        time.sleep(2)

    if not pid:
        print("  [!] App didn't start after 5 attempts")
        return False

    with open(_frida_output, 'w') as f:
        _frida_proc = subprocess.Popen(
            ["frida", "-D", DEVICE, "-p", pid, "-l", FRIDA_SCRIPT],
            stdout=f, stderr=subprocess.STDOUT
        )

    for _ in range(20):
        time.sleep(1)
        try:
            with open(_frida_output) as f:
                content = f.read()
                if 'All hooks installed' in content:
                    global _d
                    _d = None
                    return True
                if 'Process terminated' in content or 'Failed to load script' in content:
                    print("  [!] Frida attach failed")
                    return False
        except Exception:
            pass
    return False


def _stop_frida():
    global _frida_proc
    if _frida_proc:
        _frida_proc.terminate()
        try:
            _frida_proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            _frida_proc.kill()
        _frida_proc = None


def _read_frida_output():
    try:
        with open(_frida_output) as f:
            return f.read()
    except Exception:
        return ""


def _parse_new_urls(baseline_text, new_text):
    old_urls = set(re.findall(
        r'\[WebView\.loadUrl\] (?!javascript:)(.+?)(?:\n|$)',
        baseline_text
    ))
    new_urls = re.findall(
        r'\[WebView\.loadUrl\] (?!javascript:)(.+?)(?:\n|$)',
        new_text
    )
    return [u for u in new_urls
            if u not in old_urls and 'seclink.bytedance.com' not in u]


# ── uiautomator2 handle ────────────────────────────────────────
_d = None


def _get_d():
    global _d
    if _d is None:
        if not _HAS_U2:
            print("[!] uiautomator2 not installed.")
            sys.exit(1)
        _d = u2.connect(DEVICE)
    try:
        _d.info
    except Exception:
        _d = u2.connect(DEVICE)
    return _d


# ── ADB helpers ────────────────────────────────────────────────

def _adb_swipe(x1, y1, x2, y2, duration_ms=200):
    subprocess.run(
        [ADB, "-s", DEVICE, "shell", "input", "swipe",
         str(x1), str(y1), str(x2), str(y2), str(duration_ms)],
        capture_output=True)


def _adb_tap(x, y):
    subprocess.run(
        [ADB, "-s", DEVICE, "shell", "input", "tap", str(x), str(y)],
        capture_output=True)


def _element_center(el):
    info = el.info
    bounds = info.get('bounds', {})
    cx = (bounds.get('left', 0) + bounds.get('right', 0)) // 2
    cy = (bounds.get('top', 0) + bounds.get('bottom', 0)) // 2
    return cx, cy


def _ensure_unlocked():
    """Dismiss lock screen AND notification shade."""
    subprocess.run([ADB, "-s", DEVICE, "shell", "input", "keyevent", "82"],
                   capture_output=True)
    time.sleep(0.3)
    subprocess.run([ADB, "-s", DEVICE, "shell", "input", "swipe",
                    "540", "2300", "540", "500", "300"],
                   capture_output=True)
    time.sleep(0.5)
    subprocess.run([ADB, "-s", DEVICE, "shell", "wm", "dismiss-keyguard"],
                   capture_output=True)
    # Swipe UP from bottom to dismiss notification shade (just in case)
    subprocess.run([ADB, "-s", DEVICE, "shell", "input", "swipe",
                    "540", "2900", "540", "100", "300"],
                   capture_output=True)
    time.sleep(0.5)


def restart_app():
    """Ensure Kimi is running and in foreground. NEVER force-stop (breaks ATX)."""
    # Use am start (clean launch, no random events like monkey)
    subprocess.run([ADB, "-s", DEVICE, "shell",
                    "am", "start", "-n", f"{PACKAGE}/.MainActivity"],
                   capture_output=True, text=True)
    time.sleep(3)
    _ensure_unlocked()
    global _d
    _d = None


# ── UI text extraction ─────────────────────────────────────────

def get_texts():
    global _d
    for attempt in range(3):
        try:
            d = _get_d()
            raw = d.dump_hierarchy()
            break
        except Exception:
            _d = None
            if attempt == 2:
                raise
            time.sleep(2)

    texts = re.findall(r'text="([^"]*)"', raw)
    descs = re.findall(r'content-desc="([^"]*)"', raw)
    result = []
    seen = set()
    for t in texts:
        t = _html.unescape(t).strip()
        if t and t not in seen:
            seen.add(t)
            result.append(t)
    for desc in descs:
        desc = _html.unescape(desc).strip()
        if desc and desc not in seen:
            seen.add(desc)
            result.append(desc)
    return result


# ── Answer detection ───────────────────────────────────────────

def find_answer(before, after, question=""):
    """Detect AI answer. Kimi splits across multiple nodes like DeepSeek."""
    before_set = set(before)
    skip_words = [
        "K2.6", "K1.5", "快速响应", "多轮搜索思考",
        "Agent", "PPT", "Kimi Claw", "Agent 集群",
        "尽管问，带图也行", "发送讯息", "切换至语音输入",
        "更多输入方式", "开启新会话", "开启语音播报",
        "导航按钮", "内容由 AI 生成", "嗨  登月者",
        "今天要和 Kimi 一起做点什么", "预测冠军队",
        "升级订阅", "Kimi API 如何计费",
        "觉得回答不错", "read_aloud", "复制", "分享",
        "正在充电", "已充满电", "China Telecom", "中国电信",
        "信号满格", "USB 调试", "点按即可", "Android 系统通知",
    ]
    candidates = []
    for t in after:
        t = t.strip()
        if not t or t in before_set:
            continue
        if t == question:
            continue
        if any(w in t for w in skip_words) and len(t) < 25:
            continue
        if re.match(r'^\d{1,2}:\d{2}$', t):
            continue
        if re.match(r'^\d{1,2}\.$', t):  # "1." "2."
            continue
        if t in ("1.", "2.", "3.", "4.", "5."):
            continue
        # Skip search query text ("搜索...关键词..." or standalone search terms)
        if len(t) < 100 and any(k in t for k in ['搜索 202', '搜索202', '搜索关键词']):
            continue
        # Kimi thinking mode: first output is search queries, skip them
        if re.match(r'^搜索\d{4}年\d{1,2}月', t) or re.match(r'^[^ ]+ \d{4}年\d{1,2}月 [^ ]+ \d{4}', t):
            continue
        if len(t) >= 15:
            candidates.append(t)

    if not candidates:
        return None

    deduped = []
    for c in candidates:
        if not deduped or c != deduped[-1]:
            deduped.append(c)

    answer = "\n".join(deduped)
    return answer if len(answer) >= 40 else None


# ── Reference extraction ───────────────────────────────────────

def extract_search_info(texts):
    """Extract search summary from Kimi's UI.

    Kimi shows search results as "参考 N 篇资料" or similar.
    """
    search_summary = ""
    for t in texts:
        if re.search(r'参考\s*\d+\s*篇', t):
            search_summary = t
            break

    total_refs = 0
    for t in texts:
        m = re.search(r'参考\s*(\d+)\s*篇', t)
        if m:
            total_refs = max(total_refs, int(m.group(1)))

    return search_summary, total_refs


# ── Domain → sitename ──────────────────────────────────────────

_DOMAIN_SITENAME_MAP = {
    "iesdouyin.com": "抖音", "douyin.com": "抖音",
    "m.toutiao.com": "今日头条", "toutiao.com": "今日头条",
    "m.weibo.cn": "微博", "weibo.com": "微博",
    "36kr.com": "36氪", "zhihu.com": "知乎",
    "bilibili.com": "哔哩哔哩",
    "xinhuanet.com": "新华网", "people.com.cn": "人民网",
    "gmw.cn": "光明网", "huanqiu.com": "环球网",
    "chinanews.com": "中国新闻网", "china.com.cn": "中国网",
    "youth.cn": "中国青年网", "ifeng.com": "凤凰网",
    "sina.com.cn": "新浪", "sina.com": "新浪",
    "qq.com": "腾讯新闻", "163.com": "网易新闻",
    "sohu.com": "搜狐", "thepaper.cn": "澎湃新闻",
    "csdn.net": "CSDN", "gov.cn": "中国政府网",
    "cctv.com": "央视网", "stdaily.com": "科技日报",
    "ctrip.com": "携程", "trip.com": "Trip.com",
    "klook.cn": "Klook客路", "qunar.com": "去哪儿",
    "mafengwo.cn": "马蜂窝", "dianping.com": "大众点评",
    "meituan.com": "美团", "wikipedia.org": "维基百科",
    "smzdm.com": "什么值得买",
}


def _parse_sitename_from_url(url):
    if not url:
        return ""
    try:
        from urllib.parse import urlparse
        domain = urlparse(url).netloc.lower()
        domain = re.sub(r'^www\.', '', domain)
        domain = re.sub(r'^m\.', '', domain)
        for key, name in _DOMAIN_SITENAME_MAP.items():
            if domain == key or domain.endswith('.' + key):
                return name
        parts = domain.split('.')
        if len(parts) >= 2:
            return parts[-2] if parts[-2] not in ('com', 'co', 'org', 'net') else (
                parts[-3] if len(parts) >= 3 else parts[-2])
    except Exception:
        pass
    return ""


# ── Model selection ────────────────────────────────────────────

def _select_model(mode):
    """Switch Kimi model: 'quick' (K2.6 快速) or 'think' (K2.6 思考).

    Kimi's model label in header shows current model. Clicking it (even
    though not marked clickable) opens a panel with all model options.
    """
    d = _get_d()
    QUICK_TEXT = "K2.6 快速"
    THINK_TEXT = "K2.6 思考"

    if mode == "quick":
        if d(text=QUICK_TEXT).exists:
            print("[*] Model: already 快速模式")
            return True
        # Current is think mode - click model label to open panel
        model_label = d(text=THINK_TEXT)
        if model_label.exists:
            model_label.click()
            time.sleep(1.5)
            d = _get_d()
            quick_opt = d(text=QUICK_TEXT)
            if quick_opt.exists:
                quick_opt.click()
                time.sleep(1)
                d = _get_d()
                if d(text=QUICK_TEXT).exists:
                    print("[*] Model switched to: quick")
                    return True
    elif mode == "think":
        if d(text=THINK_TEXT).exists:
            print("[*] Model: already 思考模式")
            return True
        # Current is quick mode - click model label to open panel
        model_label = d(text=QUICK_TEXT)
        if model_label.exists:
            model_label.click()
            time.sleep(1.5)
            d = _get_d()
            think_opt = d(text=THINK_TEXT)
            if think_opt.exists:
                think_opt.click()
                time.sleep(1)
                d = _get_d()
                if d(text=THINK_TEXT).exists:
                    print("[*] Model switched to: think")
                    return True

    print(f"[!] Model switch to {mode} may have failed")
    return False


# ── Conversation management ────────────────────────────────────

def _start_new_conversation():
    """Start fresh chat via '开启新会话' button."""
    d = _get_d()
    new_btn = d(description="开启新会话")
    if new_btn.exists:
        _adb_tap(*_element_center(new_btn))
        time.sleep(2)
        return True
    print("  [!] '开启新会话' not found")
    return False


# ── Input & send ───────────────────────────────────────────────

def _click_send():
    d = _get_d()
    send_btn = d(description="发送讯息")
    if send_btn.exists:
        try:
            send_btn.click()
            return True
        except Exception:
            pass
    # Fallback: try keyboard IME action
    subprocess.run([ADB, "-s", DEVICE, "shell", "input", "keyevent", "66"],
                   capture_output=True)
    return True


def send_message(text):
    print(f"[*] Sending: {text[:80]}{'...' if len(text) > 80 else ''}")
    _ensure_unlocked()

    d = _get_d()
    edit = d(className="android.widget.EditText")
    if not edit.exists:
        print("[!] Cannot find input field")
        return False

    edit.click()
    time.sleep(0.2)
    edit.set_text(text)
    time.sleep(0.3)
    _click_send()
    time.sleep(0.3)
    print("[*] Sent ✓")
    return True


# ── Response detection ─────────────────────────────────────────

def wait_for_response(before, timeout=TIMEOUT, question=""):
    search_summary = ""
    total_refs = 0

    for i in range(timeout):
        time.sleep(1)

        after = get_texts()

        s, tr = extract_search_info(after)
        if s and not search_summary:
            search_summary, total_refs = s, tr

        ans = find_answer(before, after, question=question)
        if ans:
            if not search_summary:
                s, tr = extract_search_info(after)
                if s:
                    search_summary, total_refs = s, tr
            # Wait for full answer
            no_growth = 0
            for _ in range(25):
                time.sleep(2)
                after2 = get_texts()
                ans2 = find_answer(before, after2, question=question)
                if ans2 and len(ans2) > len(ans):
                    ans = ans2
                    no_growth = 0
                else:
                    no_growth += 1
                    if no_growth >= 4:
                        break
            return ans, search_summary, total_refs

        if i % 10 == 0 and i > 0:
            print(f"    ... {i}s")

    return None, "", 0


# ── URL capture ────────────────────────────────────────────────

def capture_refs_with_urls(answer_text="", use_frida=False):
    """Extract references from Kimi's answer text + capture URLs via Frida.

    Kimi shows source names inline between paragraphs (e.g. "sohu.com",
    "财新网", "澎湃新闻"). These may be clickable links.

    Returns (sources, captured_urls).
    """
    sources = []
    captured_urls = []

    # Kimi doesn't use citation numbers. Extract source names from the
    # answer text: short domain-like strings between content paragraphs
    refs_found = []
    lines = answer_text.split('\n')
    for i, line in enumerate(lines):
        line = line.strip()
        # Source reference: short text (domain or Chinese source name)
        # Look for domains or known source words
        if not line:
            continue
        if ('.' in line and len(line) < 50  # domain: sohu.com, m.163.com
                and not line.startswith('http')):
            refs_found.append({"sitename": line, "index": len(refs_found) + 1})
        elif line in ('财新网', '澎湃新闻', '新浪', '搜狐', '网易', '腾讯', '凤凰网',
                       '新华网', '人民网', '光明网', '环球网', '中新网'):
            refs_found.append({"sitename": line, "index": len(refs_found) + 1})

    for r in refs_found:
        sources.append({
            "index": r["index"],
            "title": "",
            "sitename": r["sitename"],
            "url": "",
            "summary": "",
            "date": "",
        })

    if not sources:
        return sources, captured_urls

    print(f"  [*] {len(sources)} source names found in answer")

    if not use_frida:
        return sources, captured_urls

    # For URL capture: click source links in the chat
    d = _get_d()
    baseline = _read_frida_output()

    for src in sources:
        name = src["sitename"]
        d = _get_d()
        badge_found = False

        for scroll_step in range(50):
            d = _get_d()
            el = d(text=name)
            if el.exists:
                for ei in range(min(el.count, 30)):
                    try:
                        info = el[ei].info
                        top = info.get('bounds', {}).get('top', 0)
                        if 100 < top < 2800:
                            bounds = info.get('bounds', {})
                            cx = (bounds.get('left', 0) + bounds.get('right', 0)) // 2
                            cy = (bounds.get('top', 0) + bounds.get('bottom', 0)) // 2
                            _adb_tap(cx, cy)
                            time.sleep(3)

                            new_output = _read_frida_output()
                            new_urls = _parse_new_urls(baseline, new_output)
                            url = new_urls[0] if new_urls else ""
                            captured_urls.append(url)
                            baseline = new_output
                            badge_found = True
                            print(f"    [{name}] {'URL ✓' if url else 'no URL'}")
                            break
                    except Exception:
                        continue
            if badge_found:
                break
            if scroll_step < 25:
                _adb_swipe(540, 2200, 540, 400, 200)
            else:
                _adb_swipe(540, 400, 540, 2200, 200)
            time.sleep(0.2)

        if badge_found:
            subprocess.run([ADB, "-s", DEVICE, "shell", "input", "keyevent", "4"],
                           capture_output=True)
            time.sleep(3)
            _ensure_unlocked()
            global _d
            _d = None
        else:
            captured_urls.append("")
            print(f"    [{name}] not found in UI")

    # Populate URLs
    for i, src in enumerate(sources):
        if i < len(captured_urls) and captured_urls[i]:
            src["url"] = captured_urls[i]

    print(f"  [*] {sum(1 for u in captured_urls if u)}/{len(captured_urls)} URLs captured")

    return sources, captured_urls


# ── Save ───────────────────────────────────────────────────────

def save(question, answer, path=OUTPUT, search_summary="", total_references=0,
         sources=None, captured_urls=None, think_mode="quick"):
    if sources is None:
        sources = []
    if captured_urls is None:
        captured_urls = []

    for i, src in enumerate(sources):
        if i < len(captured_urls) and captured_urls[i]:
            src["url"] = captured_urls[i]
        if not src.get("sitename") and src.get("url"):
            src["sitename"] = _parse_sitename_from_url(src["url"])

    task_id = secrets.token_hex(6)
    mode = think_mode

    data = {
        "code": 0,
        "msg": "success",
        "data": {
            "task_id": task_id,
            "question": question,
            "mode": mode,
            "search_keywords": [],
            "search_sources": sources,
            "search_summary": search_summary,
            "thinking_process": "",
            "answer": answer,
            "total_references": total_references if total_references else len(sources),
            "statistics": {
                "sitename_counts": {},
                "url_count": len([s for s in sources if s.get("url")]),
                "token_usage": {
                    "total_input_tokens": 0,
                    "total_output_tokens": 0,
                    "total_tokens": 0
                }
            }
        }
    }
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    url_count = len([s for s in sources if s.get("url")])
    print(f"[*] Saved → {path}  ({url_count}/{len(sources)} URLs captured)")


# ── CLI ────────────────────────────────────────────────────────

def main():
    use_frida = "--frida" in sys.argv
    args = [a for a in sys.argv[1:] if not a.startswith("--")]

    MODEL_NAMES = {"思考": "think", "think": "think"}
    think_mode = "quick"

    if len(args) > 0 and args[0] in MODEL_NAMES:
        think_mode = MODEL_NAMES[args[0]]
        msg = args[1] if len(args) > 1 else None
        out = args[2] if len(args) > 2 else OUTPUT
    else:
        msg = args[0] if len(args) > 0 else None
        out = args[1] if len(args) > 1 else OUTPUT

    if out == OUTPUT:
        suffix = f"_{think_mode}"
        out = OUTPUT.replace(".json", f"{suffix}.json")

    # ── Manual capture ──
    if msg is None:
        print("=" * 55)
        mode_label = "Frida" if use_frida else "Text-only"
        print(f"  Mode: Capture only ({mode_label})")
        print(f"  Model: {think_mode}")
        print(f"  Output: {out}")
        print("=" * 55)

        if use_frida:
            print("[*] Starting Frida...")
            if not _start_frida():
                print("[!] Frida failed, falling back to text-only")
                use_frida = False
            else:
                print("[*] Frida ready")
                time.sleep(3)

        texts = get_texts()
        answer = find_answer(set(), texts)
        if answer:
            print(f"\n{'─' * 50}")
            print(answer[:500])
            print(f"{'─' * 50}\n")
            search_summary, total_refs = extract_search_info(texts)
            sources, captured_urls = capture_refs_with_urls(
                answer_text=answer, use_frida=use_frida)
            if not search_summary:
                search_summary2, _ = extract_search_info(texts)
                if search_summary2:
                    search_summary = search_summary2
            save("(manual)", answer, out, search_summary, total_refs,
                 sources, captured_urls, think_mode=think_mode)
            print("Done ✓")
        else:
            print("[!] No AI response visible.")
        if use_frida:
            _stop_frida()
        return

    # ── Automated mode ──
    print("=" * 55)
    mode_label = "Frida" if use_frida else "Text-only"
    print(f"  Message: {msg}")
    print(f"  Output:  {out}")
    print(f"  Model:   {think_mode}")
    print(f"  Mode:    {mode_label}")
    print("=" * 55)

    if use_frida:
        print("[1/6] Start Frida + Kimi...")
        if not _start_frida():
            print("[!] Frida failed — falling back to text-only")
            use_frida = False
            print("[1/5] Restart app...")
            restart_app()
            time.sleep(2)
        else:
            print("[*] Frida ready, hooks active")
            time.sleep(3)
            global _d
            _d = None
    else:
        print("[1/5] Restart app...")
        restart_app()
        time.sleep(2)
        _d = None
        # Verify Kimi is visible after restart
        d = _get_d()
        print(f"  [*] Current app: {d.info.get('currentPackageName', '?')}")

    print("[2/5] Select model...")
    _select_model(think_mode)

    print("[3/5] Snapshot + new conversation...")
    _start_new_conversation()
    time.sleep(1)
    before = set(get_texts())

    print("[4/5] Send message...")
    send_message(msg)

    step = "6" if use_frida else "5"
    print(f"[5/{step}] Wait for AI reply...")
    answer, search_summary, total_refs = wait_for_response(
        before, question=msg
    )

    if answer:
        print(f"\n{'─' * 50}")
        print(answer[:500])
        if len(answer) > 500:
            print(f"... ({len(answer)} chars total)")
        print(f"{'─' * 50}\n")

        print(f"[6/{step}] Extract references + capture URLs...")
        time.sleep(2)
        sources, captured_urls = capture_refs_with_urls(
            answer_text=answer, use_frida=use_frida)

        captured = len([u for u in captured_urls if u])
        print(f"  Result: {len(sources)} sources, {captured}/{len(sources)} URLs")
        if not search_summary:
            search_summary2, _ = extract_search_info(get_texts())
            if search_summary2:
                search_summary = search_summary2

        final_step = "7" if use_frida else "6"
        print(f"[{final_step}/{final_step}] Save JSON...")
        save(msg, answer, out, search_summary,
             total_refs if total_refs else len(sources),
             sources, captured_urls, think_mode=think_mode)
        print("Done ✓")
    else:
        print("[!] Timeout — no AI response detected.")

    if use_frida:
        _stop_frida()


if __name__ == "__main__":
    main()
