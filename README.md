# PPG Heart Rate Monitoring System (MVP)

基于光电容积脉搏波描记法 (PPG) 的高频心率数据采集、实时展示与历史分析平台。

## 🛠 技术栈
*   **模拟端**: Python (Numpy + Requests)
*   **服务端**: FastAPI + Pydantic + websockets (原生异步架构)
*   **数据库**: SQLite + SQLAlchemy (Asyncio / aiosqlite)
*   **前端层**: HTML5 + Vue3 (CDN) + TailwindCSS (CDN) + Apache ECharts

## 📂 项目结构
```text
PpgHeartrateSystem/
├── backend/                  # FastAPI 后端服务
│   ├── app/                  # 核心代码包
│   │   ├── __init__.py
│   │   ├── main.py           # FastAPI 实例与启动入口
│   │   ├── api.py            # REST 路由 (Start/Stop/List/Data)
│   │   ├── ws.py             # WebSocket 路由与 ConnectionManager
│   │   ├── models.py         # SQLAlchemy 数据表模型 (Async)
│   │   ├── schemas.py        # Pydantic 数据校验模型
│   │   └── config.py         # 全局配置 (基础路径、常量等)
│   ├── data/                 # 运行时产生的数据 (Git 忽略)
│   │   ├── heartrate.db      # SQLite 数据库文件
│   │   └── records/          # 存放生成的 CSV 文件
│   └── requirements.txt      # 后端依赖
├── frontend/                 # 纯静态前端 (CDN 模式)
│   ├── index.html            # 单页面 HTML
│   ├── app.js                # 核心交互逻辑与图表渲染
│   └── style.css             # 补充样式
├── simulator/                # 独立的数据模拟器
│   ├── sim_device.py         # PPG 信号生成与 HTTP 推送
│   └── requirements.txt      # 模拟器依赖
└── README.md                 # 项目全局参考文档
```

## 🗄️ 数据库设计
采用关系型元数据与时序文件分离的冷热分离架构。

1. User (用户表)

id: Integer (PK, AutoIncrement)

username: String (Unique)

created_at: DateTime

2. MeasurementRecord (测量记录)

id: Integer (PK, AutoIncrement)

user_id: Integer (FK -> User.id)

start_time: DateTime

end_time: DateTime

duration_sec: Integer

avg_bpm: Float

filename: String (仅存文件名，如 user1_170000.csv，严禁存相对/绝对路径)

## 🔌 API 接口规范
数据摄入 (内部网关)
POST /api/device/push

Payload: {"target_user_id": 1, "timestamp": 1234567, "data": [1023, 1024, ...]}

行为: 将数据按 user_id 路由推送至对应的 WebSocket 连接；若处于录制状态，追加至内存双端队列 (deque)。

实时通信管道
WS /ws/realtime/{user_id}

行为: 建立 WebSocket 订阅。心跳保活，接收实时 JSON 数据组。

业务控制台 (REST)
POST /api/record/start -> {"user_id": 1}

POST /api/record/stop -> {"user_id": 1} (触发异步 CSV 落盘与 DB 写入)

GET /api/record/list/{user_id} -> 返回历史记录列表

GET /api/record/data/{record_id} -> 解析 CSV 返回完整时序数组供前端重绘

## 🛡️ 系统防雷与设计约束 (核心规范)
数据隔离: 必须通过 ConnectionManager 实现基于 user_id 的轻量级 Pub/Sub。

内存熔断: 录制缓存必须使用 collections.deque(maxlen=180000) 防止内存溢出；单次录制上限 30 分钟。

异步 I/O: SQLite 必须使用 aiosqlite；CSV 落盘必须使用 asyncio.to_thread() 放入后台线程执行。

防路径穿越: 读取 CSV 时，使用 (BASE_DIR / filename).resolve() 校验基础路径。

弱网容错: 前端 WebSocket 必须实现指数退避重连机制。

## ⚡ Quick Start

按步骤在本机运行项目（假定已创建 conda 环境 `ppg`）：

1. 激活环境并安装依赖：
```powershell
conda activate ppg
pip install -r backend/requirements.txt
pip install -r simulator/requirements.txt
```

2. 启动后端（在项目根目录，保留该终端）：
```powershell
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

3. 启动模拟器（新终端）：
```powershell
conda activate ppg
python simulator/sim_device.py
```

4. 打开前端（直接打开或用简单 HTTP 服务）：
```powershell
cd frontend
python -m http.server 8080
# 浏览 http://localhost:8080/index.html
```

5. 快速自检命令：
```powershell
# 健康检查
curl http://127.0.0.1:8000/health

# 发送测试推送（python 一行）
python -c "import requests,time; print(requests.post('http://127.0.0.1:8000/api/device/push',json={'target_user_id':1,'timestamp':int(time.time()*1000),'data':[0.1,0.2,0.3]}).text)"
```

提示：若 `uvicorn` 控制台脚本不可用，使用 `python -m uvicorn ...` 运行可避免 PATH 问题。
