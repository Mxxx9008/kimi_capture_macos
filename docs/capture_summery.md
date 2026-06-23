# Kimi 抓包项目进度总结

> 更新时间: 2026-06-23

## 总体进度

```
████████████░░░░░░░░  70%

已解决 ✅
├── AI 回答文本提取 ✅ (多节点合并)
├── 模型选择 (快速/思考) ✅
├── 新对话创建 ✅
├── 参考来源域名提取 ✅ (内联站点名)
├── uiautomator2 自动化 ✅
├── 锁屏自动解除 ✅
└── 系统通知过滤 ✅

进行中 ⚠️
├── 参考来源 URL (Frida) ⚠️
└── 思考模式稳定性 ⚠️

未完成 ❌
└── 参考内容 Summary ❌
```

## 一、已实现

### 1. 快速模式 (AI 回答 + 搜索)
- 默认模式，支持联网搜索
- 回答格式：多节点合并去重
- 来源格式：内联域名/站点名（如 "sohu.com"、"财新网"）
- CLI: `python3 kimi_capture.py "你的问题"`

### 2. 思考模式 (深度推理)
- `python3 kimi_capture.py "思考" "你的问题"`
- 多轮搜索 + 深度推理
- 回答更长、更深入
- 注意：生成时间 3-5 分钟，TIMEOUT=240s

### 3. 模型切换
- 通过 header 中的 "K2.6 快速"/"K2.6 思考" 标签检测
- 点击标签 → 面板弹出 → 选择目标模型
- 自动检测避免重复切换

### 4. 新对话创建
- `desc="开启新会话"` 按钮
- 每次运行创建全新对话

## 二、与豆包/DeepSeek 对比

| 功能 | 豆包 | DeepSeek | Kimi |
|------|:---:|:---:|:---:|
| 回答文本 | ✅ | ✅ | ✅ |
| 模型选择 | 快速/思考 | 快速/专家 | K2.6 快速/思考 |
| 新对话 | ✅ | ✅ | ✅ |
| 参考来源 | ✅ 卡片 | ✅ citation | ✅ 内联域名 |
| URL 捕获 | ✅ | ✅ | ⚠️ |
| Summary | ❌ | ❌ | ❌ |
| force-stop 兼容 | ✅ | ✅ | ❌ 严禁 |

## 三、环境

| 组件 | 状态 |
|------|------|
| Pixel 6 Pro (Android 16) | ✅ 测试设备 |
| ADB | ✅ |
| uiautomator2 | ✅ |
| Kimi App | ✅ com.moonshot.kimichat |
| Frida | ⚠️ 待调试 |

## 四、命令行

```bash
# 快速模式
cd ~/Desktop/kimi_capture && python3 kimi_capture.py "你的问题"

# 思考模式
cd ~/Desktop/kimi_capture && python3 kimi_capture.py "思考" "你的问题"

# URL 抓取
cd ~/Desktop/kimi_capture && python3 kimi_capture.py "你的问题" --frida
```

## 五、下一步

1. **Frida URL 捕获调试**: 解决 Kimi 反 Frida 检测，实现 URL 抓取
2. **思考模式稳定性**: 优化检测逻辑，处理长回答场景
3. **来源解析增强**: 内联域名到完整 URL 的转换
