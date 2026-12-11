# 智慧停车管理系统

基于 Django 4.2 + hyperlpr3 的校园/园区停车管理系统。入口与出口通过摄像头抓拍或上传图片识别车牌，自动判定入场/出场并按规则计费；支持车辆档案、月卡、停车记录、统计看板、异常台账与操作日志，识别错误时可人工纠正。

## 功能特性

- **登录认证**：用户名 + 密码 + 图片验证码，未登录访问业务页自动跳转登录
- **车辆入场**：摄像头抓拍或本地图片上传，hyperlpr3 识别车牌并自动建单；60 秒内重复识别幂等；重复入场、车位已满记入异常台账
- **车辆出场与计费**：自动匹配在场记录，计算时长与应收金额，保存出口抓拍图、计费明细；有效月卡免费
- **人工干预**：识别错误时可纠正车牌；已按错误车牌结算可在 10 分钟内撤销并重新计费；无入场记录可补录入场时间后结算
- **车辆档案**：车牌/车主/手机号搜索、分页、弹窗新增编辑、车牌格式校验、删除二次确认
- **月卡管理**：生效/到期日期校验，Excel 批量导入并统计成功/跳过/错误
- **停车记录**：按车牌、状态、日期区间筛选，分页保留条件，按筛选结果导出 Excel
- **统计看板**：今日入场/出场/在场/占用率/收入/待处理异常，ECharts 近 7 日收入趋势、车型分布、24 小时进场分布
- **异常台账**：无入场记录、重复入场、超时未出场、识别低置信、车位已满，可标记处理并记录处理人/时间
- **操作日志**：入场、出场结算、人工纠正、补录、月卡导入等操作留痕

## 技术栈

| 类别 | 技术 |
| --- | --- |
| 后端 | Python 3.10+（实测 3.12.5）、Django 4.2 |
| 数据库 | MySQL 8（默认），可切换 SQLite |
| 车牌识别 | hyperlpr3（ONNX Runtime，CPU 推理）、OpenCV |
| 前端 | Bootstrap 5、原生 JavaScript（Ajax）、ECharts 5（均为本地静态资源） |
| 其他 | Pillow（验证码/图片）、openpyxl（Excel 导入导出） |

## 快速开始

### 1. 安装依赖

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. 准备数据库

默认使用 MySQL：`root/123456 @ 127.0.0.1:3306`，库名 `parking_management`。

```sql
CREATE DATABASE parking_management CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

如需零配置运行，可切换 SQLite（PowerShell）：

```powershell
$env:DB_ENGINE="sqlite"
```

### 3. 初始化

```powershell
python manage.py migrate
python manage.py init_data      # 默认账号、车场、计费规则、示例车辆与月卡
python manage.py seed_records   # 可选：灌入近 7 天演示记录，便于看板展示
```

### 4. 启动

```powershell
python manage.py runserver 127.0.0.1:8000
```

浏览器访问：http://127.0.0.1:8000

> 摄像头需要安全上下文，请使用 `127.0.0.1` 或 `localhost` 访问；没有摄像头时可在入场/出场页上传本地图片识别。

### 默认账号

| 角色 | 用户名 | 密码 |
| --- | --- | --- |
| 管理员 | `admin` | `admin123456` |
| 收费员 | `collector` | `collector123456` |

## 使用流程

1. **入场**：进入「车辆入场」，打开摄像头抓拍或上传本地图片，识别成功后自动生成在场记录并保存入口抓拍图。
2. **出场**：进入「车辆出场」，抓拍或上传图片，系统自动匹配在场记录并结算；低置信或无入场记录时会提示人工处理。
3. **人工纠正**：
   - 入场识别错误：在页面左侧输入正确车牌提交，可纠正刚生成的记录，或直接人工录入入场。
   - 出场识别错误：点击「识别有误？人工更正」，修改为正确车牌并确认；若此前已误结算，系统会撤销误结算并按正确车牌重新计费。
   - 无入场记录：在人工结算弹窗中补录入场时间后结算。
4. **看板与台账**：在「统计看板」查看实时指标与图表，在「异常台账」处理待办异常。

## 计费规则

计费参数存放在 `billing_rule` 表中（可通过 Django Admin 修改），默认规则：

- 免费时长 15 分钟
- 首小时 5 元
- 之后 2 元/小时
- 按 15 分钟向上取整
- 单日封顶 30 元
- 跨自然日按天分别计算并各自封顶
- 有效期内月卡车辆免收停车费

示例：停车 75 分钟按 90 分钟计费，应收 7 元；跨天停车 25 小时，应收 30 + 5 = 35 元。

## 配置项

通过环境变量覆盖 `parking/settings.py` 中的默认值：

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `DB_ENGINE` | `mysql` | 设为 `sqlite` 使用 SQLite |
| `DB_NAME` | `parking_management` | 数据库名 |
| `DB_USER` / `DB_PASSWORD` | `root` / `123456` | 数据库账号 |
| `DB_HOST` / `DB_PORT` | `127.0.0.1` / `3306` | 数据库地址 |
| `SECRET_KEY` | 内置演示值 | 生产环境务必修改 |
| `DEBUG` | `1` | 设为 `0` 关闭调试 |
| `PLATE_CONFIDENCE_THRESHOLD` | `0.7` | 车牌识别置信度阈值 |
| `IDEMPOTENT_WINDOW_SECONDS` | `60` | 入场重复识别幂等窗口 |
| `PAGE_SIZE` | `10` | 列表默认分页大小 |

## 接口约定

所有 Ajax 接口统一返回：

```json
{"status": true, "data": {}, "error": null}
```

- 业务错误返回 HTTP 200，`status=false` 并带 `error`
- 表单校验失败额外返回 `errors`，字段名对应输入框
- 未登录调用 API 返回 HTTP 401 + `status=false`

主要接口：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/entry/recognize/` | 入场图片识别并建单 |
| POST | `/api/entry/manual/` | 入场人工录入 / 纠正车牌 |
| POST | `/api/exit/recognize/` | 出场识别与自动结算 |
| POST | `/api/exit/settle/` | 人工结算 / 纠正车牌 / 补录入场时间 |
| GET/POST/DELETE | `/api/vehicles/`、`/api/vehicles/<id>/` | 车辆档案 |
| GET/POST/DELETE | `/api/monthly/`、`/api/monthly/<id>/` | 月卡管理 |
| POST | `/api/monthly/import/` | 月卡 Excel 批量导入 |
| GET | `/api/records/`、`/api/records/export/` | 停车记录与导出 |
| GET | `/api/stats/summary/` | 看板聚合数据 |
| GET/POST | `/api/anomalies/`、`/api/anomalies/<id>/handle/` | 异常台账与处理 |
| GET | `/api/logs/` | 操作日志 |

## 测试

```powershell
$env:DB_ENGINE="sqlite"
python manage.py test parkingapp
```

共 41 个用例，覆盖计费边界、登录验证码、车辆 CRUD、月卡导入、进出场识别流程、幂等与异常、人工纠正、记录导出、看板聚合、异常处理与操作日志。

## 目录结构

```
parking/                  Django 配置（settings/urls/wsgi）
parkingapp/
  models.py               7 张业务表 + 用户角色扩展
  forms.py                车牌与月卡表单校验
  views/                  页面与 API 视图
  utils/
    billing.py            计费纯函数
    plate.py              hyperlpr3 识别封装
    services.py           车场/月卡/分页/异常/日志等共享逻辑
    response.py           统一 JSON 响应与异常兜底
    serializers.py        模型序列化
  management/commands/    init_data.py、seed_records.py
  tests.py                核心业务测试
templates/                页面模板
static/                   Bootstrap、ECharts、自定义 CSS/JS
requirements.txt
```

## 说明

- 首次调用识别会加载 hyperlpr3 模型，可能自动下载/缓存权重，建议提前联网执行一次
- 静态资源已全部本地化，断网仍可访问页面；识别依赖已缓存的模型权重
- 抓拍图与上传图片保存在 `media/` 目录
- 默认账号与数据库密码仅用于课程演示，部署到公网前请修改
