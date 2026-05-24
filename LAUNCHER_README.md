# Task Branch Optimization v2.0 - 独立启动器

## 启动器文件

| 文件 | 用途 |
|------|------|
| `start_webui_standalone.bat` | 通用启动器（需先设置 API Key） |
| `start_webui_standalone.ps1` | PowerShell 启动器（带颜色输出） |
| `start_webui_with_key.bat` | 一键启动（已预置 API Key） |

---

## 使用方法

### 方法一：一键启动（推荐）
```cmd
双击 start_webui_with_key.bat
```

### 方法二：手动设置 API Key
```cmd
REM Windows CMD
set DEEPSEEK_API_KEY=sk-your-key
start_webui_standalone.bat

REM PowerShell
$env:DEEPSEEK_API_KEY = "sk-your-key"
.\start_webui_standalone.ps1
```

---

## 启动器特性

### ✅ 独立运行
- 不依赖其他应用
- 不会修改系统配置
- 不会干扰其他进程

### ✅ 自动检查
- Python 环境检测
- 依赖包自动安装
- API Key 状态验证

### ✅ 友好提示
- 彩色控制台输出
- 清晰的状态信息
- 错误提示和解决方案

### ✅ 安全保护
- API Key 从环境变量读取
- 不在代码中硬编码敏感信息
- 可随时修改配置

---

## 配置说明

### 修改 API Key
编辑 `start_webui_with_key.bat`：
```batch
set DEEPSEEK_API_KEY=你的新密钥
```

### 切换模型
在 Web UI 左下角的模型选择器中切换。

### 修改端口
编辑 `webui/start.py`：
```python
uvicorn.run(app, host="0.0.0.0", port=8000)  # 改为其他端口
```

---

## 访问地址

启动成功后访问：
- **Web UI**: http://localhost:8000
- **API 文档**: http://localhost:8000/api/docs
- **健康检查**: http://localhost:8000/api/health

---

## 故障排查

### 问题1：端口被占用
```
错误: Address already in use
解决: 修改端口或关闭占用进程
```

### 问题2：依赖安装失败
```
解决: 手动安装
pip install fastapi uvicorn litellm
```

### 问题3：API Key 无效
```
解决: 检查 Key 是否正确，或切换到其他模型
```

---

## 文件结构

```
Task Branch Optimization v2.0/
├── start_webui_standalone.bat    # 通用启动器
├── start_webui_standalone.ps1    # PowerShell 启动器
├── start_webui_with_key.bat      # 一键启动（含 Key）
├── webui/
│   ├── backend.py                # 后端服务
│   ├── start.py                  # 启动脚本
│   └── static/
│       └── index.html            # 前端界面
└── LAUNCHER_README.md            # 本文档
```

---

## 更新日志

**2026-05-23**
- ✅ 创建独立启动器
- ✅ 添加 API Key 预置启动
- ✅ 添加 PowerShell 彩色版本
- ✅ 完善错误提示和文档
