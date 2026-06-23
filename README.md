# Kimi Capture

> Mac + Android 设备环境下，自动化抓取 Kimi App 聊天内容（AI 回答 + 参考来源 + URL），输出结构化 JSON。

## 快速开始

```bash
# 1. 一次性环境初始化
pip install uiautomator2
python3 -m uiautomator2 init

# 2. 确认手机已连接 + USB 调试已开启
adb devices

# 3. 文本抓取（快速模式，默认）
cd ~/Desktop/kimi_capture
python3 kimi_capture.py "你的问题"

# 4. 思考模式（深度推理）
python3 kimi_capture.py "思考" "你的问题"

# 5. 文本 + URL 抓取（需 Frida + Magisk Root）
python3 kimi_capture.py "你的问题" --frida
```

**输出文件：**
- 快速模式 → `~/Desktop/kimi_capture_quick.json`
- 思考模式 → `~/Desktop/kimi_capture_think.json`

---

## 功能矩阵

| 功能 | 快速模式 | 思考模式 | 说明 |
|------|:---:|:---:|------|
| AI 回答文本 | ✅ | ✅ | 多节点合并去重 |
| 模型选择 | ✅ | ✅ | `"思考"` CLI 参数切换 |
| 新对话创建 | ✅ | ✅ | 每次运行自动开启全新对话 |
| 参考来源解析 | ✅ | ⚠️ | 内联域名/站点名识别 |
| 参考来源 URL | ⚠️ `--frida` | N/A | Frida WebView Hook（5 个拦截点） |
| 参考来源站点名 | ✅ | N/A | 答案内联域名提取 |
| 参考内容 Summary | ❌ | ❌ | 未实现 |

---

## CLI 完整用法

```bash
# 快速模式（文本 + 来源）
python3 kimi_capture.py "你的问题"

# 思考模式（深度推理，联网搜索）
python3 kimi_capture.py "思考" "你的问题"

# 快速模式 + URL 抓取（Frida）
python3 kimi_capture.py "你的问题" --frida

# 自定义输出路径
python3 kimi_capture.py "你的问题" /path/to/output.json

# 手动模式：仅抓取当前屏幕
python3 kimi_capture.py
```

---

## 技术架构

```
┌─────────────────────────────────────────────────────────┐
│                     Kimi Capture                         │
│                   kimi_capture.py                        │
├─────────────────────────────────────────────────────────┤
│                                                          │
│  Level A: UI 文本提取                                     │
│  ┌──────────────┐   ┌────────────────┐   ┌────────────┐ │
│  │ uiautomator2 │ → │ dump_hierarchy │ → │ 文本合并    │ │
│  │ (UI 自动化)   │   │ (XML 树)       │   │ + 去重     │ │
│  └──────────────┘   └────────────────┘   └────────────┘ │
│                                                          │
│  Level A+: 模型选择 & 新对话                                │
│  ┌──────────────┐   ┌────────────────┐   ┌────────────┐ │
│  │ text 选择器  │ → │ u2.click()    │ → │ K2.6 快速   │ │
│  │ (no res-id)  │   │ (text match)   │   │ / K2.6 思考 │ │
│  └──────────────┘   └────────────────┘   └────────────┘ │
│                                                          │
│  Level B: WebView URL 拦截                                │
│  ┌──────────────┐   ┌────────────────┐   ┌────────────┐ │
│  │ Frida 17.x   │ → │ WebView.loadUrl│ → │ URL 关联    │ │
│  │ (动态插桩)    │   │ + 4 个 hook    │   │ 内联域名    │ │
│  └──────────────┘   └────────────────┘   └────────────┘ │
│                                                          │
│  输出: ~/Desktop/kimi_capture_{mode}.json                 │
└─────────────────────────────────────────────────────────┘
```

---

## 工作原理

### 完整自动化流程

```
[1/5] 启动 Kimi
  ├── am start -n com.moonshot.kimichat/.MainActivity
  ├── wm dismiss-keyguard + swipe 解锁
  └── dump_hierarchy() 验证 Kimi 可见

[2/5] 选择模型
  ├── 检测 header 中当前模型（"K2.6 快速"/"K2.6 思考"）
  ├── 需要切换时：点击模型标签 → 面板弹出 → 点击目标模型
  └── 验证切换成功

[3/5] 快照 + 新对话
  ├── desc="开启新会话" 点击创建全新对话
  └── dump_hierarchy() 获取 baseline 文本

[4/5] 发送消息
  ├── EditText(className) → click + set_text()
  └── desc="发送讯息" → click

[5/5] 等待 AI 回复
  ├── 每秒 dump_hierarchy() + 文本 diff
  ├── 多节点合并 + 去重（Kimi 拆段回答）
  ├── 过滤系统通知、搜索查询文本
  ├── 连续 4 次（8s）无增长 → 判定完成
  └── 最长等待 240 秒
```

### 三国对比

| 维度 | 豆包 | DeepSeek | Kimi |
|------|------|----------|------|
| **包名** | `com.larus.nova` | `com.deepseek.chat` | `com.moonshot.kimichat` |
| **Resource ID** | ✅ 有 | ❌ 无 | ❌ 无 |
| **回答格式** | 单长文本 | 多节点 | 多节点 |
| **引用格式** | 可展开卡片 | `[citation:N]` badge | 内联域名/站点名 |
| **模型名称** | 快速/思考 | 快速/专家 | K2.6 快速/K2.6 思考 |
| **发送按钮** | `action_send` (id) | `desc="发送"` | `desc="发送讯息"` |
| **输入框** | 始终可见 | 点击后出现 | 始终可见 |
| **新对话** | `back_icon`→`right_img` | `desc="开启新对话"` | `desc="开启新会话"` |
| **ATX 兼容** | force-stop 安全 | force-stop 安全 | **禁止 force-stop** |

---

## 输出 JSON 格式

```json
{
  "code": 0,
  "msg": "success",
  "data": {
    "task_id": "85085eaa985f",
    "question": "推荐三个北京景点",
    "mode": "quick",
    "search_keywords": [],
    "search_sources": [
      {
        "index": 1,
        "title": "",
        "sitename": "sohu.com",
        "url": "",
        "summary": "",
        "date": ""
      }
    ],
    "search_summary": "",
    "thinking_process": "",
    "answer": "好的，为您推荐三个北京经典景点：…",
    "total_references": 1,
    "statistics": { ... }
  }
}
```

---

## 环境要求

| 组件 | 说明 |
|------|------|
| macOS | 开发与运行环境 |
| Python | 3.10+ |
| ADB | Android SDK Platform Tools |
| uiautomator2 | `pip install uiautomator2` |
| Frida | 17.x（Host + frida-server 版本一致） |
| Android 设备 | Pixel 6 Pro (Android 16)，Magisk Root（仅 Level B） |
| Kimi App | `com.moonshot.kimichat` |

---

## 踩坑记录

### 1. 严禁 force-stop

Kimi 的 UI 树通过 ATX Agent (uiautomator2) 读取。`am force-stop` 会导致 ATX Agent 失去对 Kimi 进程的可访问性跟踪，之后 `dump_hierarchy()` 返回空树（只有 systemui）。

**解决：** 使用 `am start -n .MainActivity` 冷启动，绝对不使用 `force-stop`。

### 2. 通知栏遮挡

锁屏解锁后 Android 通知栏遮挡了 Kimi 界面，导致 `dump_hierarchy()` 只看到 NotificationShade 而看不到 Kimi 的 UI。

**解决：** 在 `_ensure_unlocked()` 中增加向上 swipe 手势关闭通知栏。

### 3. monkey 随机事件干扰

`monkey -p PACKAGE 1` 会注入 1 个随机触摸事件（可能点到任意按钮），导致 Kimi 被导航到非预期页面。

**解决：** 改用 `am start -n .MainActivity` 精确启动。

### 4. 无 Resource ID — text/desc 定位

Kimi 完全没有 `resource-id` 属性，所有交互通过文本和 accessibility description 定位。

```python
d(description="发送讯息")     # 发送按钮
d(description="开启新会话")   # 新对话
d(text="K2.6 快速")          # 模型状态
d(className="android.widget.EditText")  # 输入框
```

### 5. 思考模式超时

Kimi 思考模式先进行多轮搜索（显示"搜索 2026年X月..."），然后才输出回答。这一过程可能需要 3-5 分钟。

**解决：** 增加 TIMEOUT 到 240s + 过滤搜索查询文本防止提前误判。

### 6. 多节点回答合并

与 DeepSeek 一样，Kimi 将回答拆分为小数十个 TextView 节点，需要收集、合并、去重。同时过滤 "K2.6 快速"、"Agent"、"PPT" 等 UI 标签。

### 7. 参考来源格式

Kimi 不使用 citation 编号，而是在回答中以内联域名/站点名（如 "sohu.com"、"财新网"、"澎湃新闻"）方式展示来源。URL 捕获通过点击这些文本元素触发 WebView。

### 8. Frida 兼容性

Kimi 有反 Frida 检测机制。使用 `--frida` 时需要确保 frida-server 二进制名称正确（`frida-server-17`），且附着到已运行的进程而非 force-stop 后重启的进程。

---

## 故障排查

### 消息未发送

```bash
# 检查 Kimi 是否在前台
adb shell dumpsys window | grep mCurrentFocus

# 手动启动
adb shell am start -n com.moonshot.kimichat/.MainActivity
```

### dump_hierarchy() 返回空

```bash
# 重新初始化 ATX Agent
python3 -m uiautomator2 init

# 检查通知栏是否遮挡
adb shell dumpsys window | grep NotificationShade
# 如果看到 NotificationShade，手动关闭:
adb shell input swipe 540 2900 540 100 300
```

### Frida 启动失败

```bash
# 确认 frida-server 版本
adb shell "su -c 'ls /data/local/tmp/frida*'"
# 应看到: frida-server-17

# 手动启动 frida-server
adb shell "su -c 'killall frida-server-17; nohup /data/local/tmp/frida-server-17 &'"
```

---

## 项目结构

```
kimi_capture/
├── kimi_capture.py          # 主抓取脚本
├── frida_webview_url.js      # Frida WebView URL Hook（5 个拦截点）
├── README.md                 # 本文件
├── docs/
│   └── capture_summery.md    # 项目进度总结
└── output/                   # 输出文件目录
```

## 相关项目

- **豆包抓取**: `doubao_capture` — 适配豆包 App (`com.larus.nova`)
- **DeepSeek 抓取**: `deepseek_capture` / `ds_capture_macos` — 适配 DeepSeek App
- **Frida Hook 脚本**: `frida_webview_url.js` — 5 个 WebView 拦截 Hook，三项目共用设计

---

## License

MIT
