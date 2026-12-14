# 城市轨道交通客流分析与可视化平台（上海地铁8号线）

毕业设计配套的交互式客流分析平台，基于 2015-04-01 ~ 2015-04-23 共 23 天 AFC 刷卡记录（约 2076 万条原始记录，清洗后线内完整行程 350.4 万次）。

## 页面结构（7 个模块）

1. 数据管理 —— 数据规模、清洗口径、原始表预览与导出
2. 客流查询 —— 按日期 / 站点查询进出站量
3. 筛选 —— 工作日 / 周末 / 清明、站点多选
4. 时间序列 —— 全日分时曲线、早晚高峰识别
5. 热力图 —— 站点 × 时段客流强度
6. OD 流向图 —— 站点间客流弧线、TOP OD 对
7. 统计报表 —— 集中度、不均衡系数、断面客流等指标

## 本地运行

```
pip install -r requirements.txt
python -m streamlit run app.py
```

## 部署到 Streamlit Community Cloud

1. 在 GitHub 新建 public 仓库，把本目录全部文件（含 `data/` 下的 4 个 parquet）上传到仓库根目录；
2. 打开 https://share.streamlit.io ，用 GitHub 账号登录，点 **New app**；
3. Repository 选刚建的仓库，Branch 选 `main`，Main file path 填 `app.py`，点 **Deploy**；
4. 首次构建约 3~5 分钟（要装 duckdb、pyarrow 等依赖），完成后得到 `https://xxx.streamlit.app` 链接。

## 注意

- `data/trips.parquet` 约 16.4 MB（紧凑编码：日期序号 + 当日秒数，运行时由 `core.py` 还原为时间戳），全部文件均低于 GitHub 网页上传单文件 25 MB 的限制，可直接在网页拖拽上传；
- 免费版应用 7 天无人访问会自动休眠，再次打开需等 30 秒左右唤醒；
- 数据目录可用环境变量 `LINE8_DATA_DIR` 覆盖，默认取与本文件同级的 `data/`。