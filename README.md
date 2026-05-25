# AI Native 库存与产能辅助决策平台 MVP

这是一个端到端最小闭环版本，覆盖：

- Excel 数据上传
- 数据校验与导入
- BOM / 库存 / 供应 / 订单关联分析
- 缺料、齐套、可生产量、风险评分
- Dashboard 可视化
- AI Copilot 多轮问答
- 替代料模拟推演
- 预警中心

## 技术栈

- Backend：Python 3.11 + FastAPI + Pandas + SQLAlchemy
- Database：PostgreSQL
- Frontend：React + TypeScript + Ant Design + ECharts
- AI：OpenAI-compatible API，默认按 DeepSeek 配置

## 启动

先复制环境变量：

```bash
cp .env.example .env
```

然后编辑 `.env`：

```bash
LLM_API_KEY=你的 DeepSeek API Key
LLM_MODEL=deepseek-chat
LLM_BASE_URL=https://api.deepseek.com
```

启动：

```bash
docker compose up --build
```

访问：

- 前端：http://localhost:5173
- 后端健康检查：http://localhost:8000/api/health

## 样例 Excel

本机生成：

```bash
.venv/bin/python backend/scripts/create_sample_excel.py
```

Docker 后端容器生成：

```bash
docker compose exec backend python scripts/create_sample_excel.py
```

生成位置：

```text
backend/uploads/sample_inventory_mvp.xlsx
```

## Excel 上传

现在支持两种方式：

1. 固定模板：一个 `.xlsx` 内包含 `orders`、`bom`、`inventory`、`supply`。
2. 业务原始表：一次上传多个 `.xlsx`，例如 `car.xlsx`、`bom.xlsx`、`pc.xlsx`、`rdc.xlsx`。

系统会按字段自动识别：

- `car` / 整车产量：识别为订单需求
- `bom` / 整车对应 BOM 清单：识别为 BOM
- `pc` / PC+线边库存：识别为库存
- `rdc` / RDC库存：识别为库存和供应商信息

文件名、Sheet 名不需要完全固定，字段相近即可。字段别名和映射逻辑见 `backend/app/services/excel_service.py`。

## MVP 演示流程

1. 打开前端。
2. 上传样例 Excel 或自己的模板文件。
3. 点击“开始分析”。
4. 在 Dashboard 查看 KPI、缺料、齐套、产能、供应风险。
5. 在右侧 AI Copilot 询问当前风险和建议。
6. 进入“模拟推演”，运行替代料模拟。
7. 进入“预警中心”，查看缺料、安全库存、供应商和交付风险。

## 安全提醒

不要把真实 API Key 提交到 Git。`.env` 已加入 `.gitignore`。
