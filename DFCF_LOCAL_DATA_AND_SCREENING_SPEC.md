# 东方财富本地数据与条件选股集成调研规格

生成时间：2026-05-29  
调研范围：`H:\dfcf` 东方财富客户端目录，以及本项目 `H:\AH_market_review_summary` 的现有接入点。  
本阶段定位：理解与规格设计，不实施业务代码，不修改 `quant_lab`、`server`、`web` 模块。

## 1. 结论摘要

本项目已经具备东方财富本地日线数据读取雏形，核心入口是 `quant_lab/dfcf_local.py` 中的 `DfcfDayDataReader`。该读取器当前可解析 `H:\dfcf\data` 下的 A 股与板块日线聚合文件：

- `H:\dfcf\data\SHANGHAI\DayData_SH_V43.dat`
- `H:\dfcf\data\SHENZHEN\DayData_SZ_V43.dat`
- `H:\dfcf\data\BANKUAI\DayData_BK_V43.dat`

东方财富条件选股的高价值可读配置集中在 `H:\dfcf\config`：

- 指标字典：`HighStockPickingIndexConfig.xml`
- 系统条件选股方案：`HighStkPickingSysScheme.xml`
- 选股范围字典：`HighStkPickingRange.xml`
- 用户自定义条件：`User\3679395829474676\StockFilterSelfCondition.xml`
- 当前条件选股结果或会话数据：`User\3679395829474676\ConSelStocks.dat`

本地可直接使用的数据优先级建议如下：

1. A 股日线 OHLCV：`DayData_*_V43.dat`，现有读取器已验证可用，但需要补充代码有效期/股票主数据校验。
2. 股票主数据与搜索：`stock_alias.db`、`Stock_Former_Name_V2.dat`、`Stock_JianPin.dat`。
3. 除权除息数据：`fin\gss_cqcx.db`、`fin\fund_cqcx.db`。
4. 条件选股指标和系统方案：XML 可读，但编码与 XML 声明不完全一致，后续实现必须做编码探测。
5. 公式文件：`formula` 和 `formula.default` 是 OLE Compound File 二进制容器，不应作为第一批执行引擎来源。

## 2. 东方财富本地资源地图

### 2.1 `H:\dfcf\config`

| 路径 | 用途判断 | 格式/编码 | 可直接解析 | 集成价值 | 风险 |
|---|---|---|---|---|---|
| `HighStockPickingIndexConfig.xml` | 条件选股指标字典 | XML，UTF-8，文件头有注释 | 是 | 极高 | XML 声明前有注释，不能直接强转 `[xml]`，需先去注释或用容错解析 |
| `HighStkPickingSysScheme.xml` | 系统条件选股方案 | 实际 UTF-16 LE BOM，但声明 `encoding="utf-8"` | 是 | 极高 | 普通 XML parser 会因声明与实际编码不一致失败 |
| `HighStkPickingRange.xml` | 选股范围/市场板块字典 | XML，UTF-16 | 是 | 高 | 覆盖范围需要映射到项目股票池 |
| `formula` | 系统公式/指标配置容器 | OLE Compound File，头部 `D0 CF 11 E0 A1 B1 1A E1` | 暂不直接解析 | 中 | 需 OLE 解析或专门逆向，不建议第一期依赖 |
| `formula.default` | 默认系统公式容器 | 同 `formula` | 暂不直接解析 | 中 | 与 `formula` 结构一致 |
| `formula_carry.xml` | 可携带/迁移公式名单 | XML，UTF-8 | 是 | 中 | 只有名称清单，不是公式源码 |
| `StockSelectedTool.dat` | 条件选股工具状态或缓存 | 二进制/未知 | 待逆向 | 中 | 暂不能作为稳定接口 |
| `User\3679395829474676\StockFilterSelfCondition.xml` | 用户自定义条件 | XML，UTF-8 | 是 | 高 | 用户目录 ID 可能变化，需要从 `User\lastuser.ini` 或目录扫描发现 |
| `User\3679395829474676\ConSelStocks.dat` | 当前条件选股结果/会话数据 | 二进制/未知 | 待逆向 | 中 | 可作为后续验证对象，不应先假设结构 |
| `User\3679395829474676\self_stock.db` | 自选股本地库 | SQLite | 是 | 中 | 本阶段不是优先目标 |

### 2.2 `H:\dfcf\data`

| 路径 | 用途判断 | 格式/编码 | 可直接解析 | 集成价值 | 风险 |
|---|---|---|---|---|---|
| `SHANGHAI\DayData_SH_V43.dat` | 上海市场日线聚合缓存 | 二进制 V43 | 已有读取器可读 | 极高 | 需股票有效期校验 |
| `SHENZHEN\DayData_SZ_V43.dat` | 深圳市场日线聚合缓存 | 二进制 V43 | 已有读取器可读 | 极高 | 需股票有效期校验 |
| `BANKUAI\DayData_BK_V43.dat` | 板块日线聚合缓存 | 二进制 V43 | 读取器可发现 | 高 | 板块代码需要单独规范化 |
| `ClosedDownload\Data\*\DayData_*_V43.dat` | 下载数据中的聚合日线副本 | 二进制 V43 | 与主 DayData 类似 | 高 | 文件大小与主目录略有差异，需确认更新策略 |
| `ClosedDownload\day64\{sh,sz,bk}\YYYYMMDD.dat` | 按交易日分片下载缓存 | 二进制/未知 | 待解析 | 中高 | 文件小、适合增量，但格式尚未确认 |
| `ClosedDownload\month64\{sh,sz,bk}\YYYYMM.dat` | 按月分片下载缓存 | 二进制/未知 | 待解析 | 中 | 可用于增量校验 |
| `ClosedDownload\year64\{sh,sz,bk}\YYYY.dat` | 按年分片下载缓存 | 二进制/未知 | 待解析 | 中 | 可用于历史补全校验 |
| `stock_alias.db` | 股票别名/简称/拼音 | SQLite，文本含 GBK/GB18030 | 是 | 高 | `sqlite3` 默认 UTF-8 可能解码失败，需 bytes 后手动解码 |
| `Stock_Former_Name_V2.dat` | 历史简称/当前简称 | 文本，GB18030 | 已有读取器可读 | 高 | 名称字段需去重与有效期处理 |
| `Stock_JianPin.dat` | 股票拼音简写 | 文本，GB18030 | 已有读取器可读 | 高 | 只提供拼音，不提供名称 |
| `fin\gss_cqcx.db` | 股票/港股等除权除息 | SQLite | 是 | 高 | 市场码覆盖不只 A 股，需过滤 |
| `fin\fund_cqcx.db` | 基金除权除息 | SQLite | 是 | 中 | 默认不混入 A 股股票因子 |
| `other_bus\other_bus_data.db` | 券商业务信息、股指期货标的映射 | SQLite | 是 | 中 | 只有少量期货标的映射 |
| `fwd_index_component.dat` | 指数成分候选 | 文本/二进制混合迹象 | 现有代码粗略正则可读 | 中 | 需要精确结构确认 |
| `STOCK\TrendLine_Level1` | 分时/趋势线缓存 | 二进制 | 待解析 | 中 | 当前不作为第一期核心 |
| `STOCK\TickData` | Tick 数据缓存 | 二进制 | 待解析 | 低中 | 样本文件很小，覆盖有限 |

### 2.3 `H:\dfcf\data-1`

`data-1` 更像补充下载根目录，包含更多港股、指数、期货或全市场 K 线文件。已观察到：

- `ClosedDownload\hk\kline_dayk.dat`，大小约 214 MB，疑似港股日 K 聚合缓存。
- `STOCK\GssKlineFile_v5\116_9_00001.dat` 等大量港股个股 K 线文件。
- `STOCK\GssTrendFile_v3\220_IFM0.dat`，疑似股指期货主力或趋势文件。
- `STOCK\TrendLine_Level1\0_399001.dat`、`1_000001.dat`，指数分时或趋势线缓存。

建议后续默认仍以 `H:\dfcf\data` 作为 A 股主数据根目录，把 `data-1` 作为扩展源。若后续需要港股、指数、期货，再单独设计多根目录探测。

### 2.4 `H:\dfcf\LocalCache`

`LocalCache` 当前主要是 HSF10/Web 静态资源缓存：

- `pc_hsf10\index.html`
- `pc_hsf10\css`
- `pc_hsf10\js`
- `pc_hsf10\img`

这些文件对 F10 页面复现或 Web 接口逆向有参考价值，但不是第一批量化数据源。

## 3. 本地行情数据验证

### 3.1 `DayData_*_V43.dat` 元信息

使用现有 `DfcfDayDataReader(r"H:\dfcf\data").inspect()` 验证结果：

| 市场 | 文件 | 文件大小 | code_count | chunk_count | chunk_size | date_shift |
|---|---|---:|---:|---:|---:|---:|
| SH | `SHANGHAI\DayData_SH_V43.dat` | 363,808,048 | 2,510 | 22,093 | 20,000 | 0 |
| SZ | `SHENZHEN\DayData_SZ_V43.dat` | 445,088,048 | 3,463 | 27,173 | 20,000 | 12 |
| BK | `BANKUAI\DayData_BK_V43.dat` | 136,928,048 | 1,034 | 7,913 | 20,000 | 16 |

当前读取器关键假设：

- 文件头：48 字节，按 `<12I` 读取。
- 索引记录：516 字节。
- 代码字段：前 24 字节 ASCII。
- 日线记录：40 字节。
- 日线记录字段：`date`、`open`、`close`、`high`、`low`、`volume`。
- 输出字段会补齐项目价格表标准列：`as_of_date`、`tradable`、`is_st`、`limit_up`、`limit_down`、`industry`。

### 3.2 抽样读取结果

| 证券 | 市场 | 行数 | 日期范围 | 最新样本 |
|---|---|---:|---|---|
| `600000` | SH | 4,618 | 2002-07-15 至 2026-05-28 | 2026-05-28 收盘 8.53，成交量 6,630,303 |
| `000001` | SZ | 4,992 | 1995-08-03 至 2026-05-28 | 2026-05-28 收盘 9.94，成交量 4,922,400 |
| `300750` | SZ | 549 | 2018-08-27 至 2026-05-28 | 2026-05-28 收盘 25.08，成交量 8,124,473 |
| `688702` | SH | 500 | 1996-10-25 至 2001-10-08 | 明显异常，疑似代码复用或索引/有效期问题 |
| `BK1050` | BK | 0 | 未读出 | 板块代码标准化尚未接通 |

重要风险：

- `688702` 读出了 1996-2001 年数据，而科创板代码不应有该历史区间。这说明仅靠代码从 DayData 读取会遇到历史代码复用、退市/改名、索引残留或市场主数据有效期问题。
- 后续集成必须用 `Stock_Former_Name_V2.dat`、`stock_alias.db`、`Stock_DetailTypeV2.dat` 或其他主数据对代码有效期做过滤。
- 当前价格很可能是东方财富客户端缓存中的复权或内部显示值，适合本地研究验证，但不能直接宣称为交易所原始未复权价格。

### 3.3 `ClosedDownload` 目录判断

`ClosedDownload` 中存在三类下载缓存：

- `Data\{BANKUAI,SHANGHAI,SHENZHEN}\DayData_*_V43.dat`：与主目录同类的聚合日线文件。
- `day64\{bk,sh,sz}\YYYYMMDD.dat`：按交易日分片，例如 `20260528.dat`。
- `month64\{bk,sh,sz}\YYYYMM.dat`：按月分片。
- `year64\{bk,sh,sz}\YYYY.dat`：按年分片，上海从 1990 起，深圳从 1991 起。

建议：

- 第一阶段使用已验证的聚合 `DayData_*_V43.dat`。
- 第二阶段再解析 `day64/month64/year64`，用作增量更新、历史补全和与聚合文件交叉校验。

## 4. SQLite 数据验证

### 4.1 `stock_alias.db`

表：

- `StockAlias`
- `UpdateInfo`

`StockAlias` schema：

```sql
CREATE TABLE StockAlias (
  PrimaryID INTEGER PRIMARY KEY,
  Market INTEGER,
  Code TEXT,
  AliasName TEXT,
  AlialJP TEXT,
  UpdateDate INTEGER,
  UpdateTime INTEGER
)
```

样本：

| Market | Code | AliasName | AlialJP | UpdateDate |
|---:|---|---|---|---:|
| 0 | 000423 | 东阿阿胶 | DAAJ | 20220618 |
| 1 | 600052 | 浙江广厦 | ZJGX | 20220618 |
| 1 | 603776 | 永安行 | YAH | 20220618 |

注意：默认 SQLite 文本解码可能失败，需要 `con.text_factory = bytes` 后按 `utf-8`、`gb18030`、`gbk` 顺序解码。

### 4.2 `fin\gss_cqcx.db`

表：

- `gss_cqcx`，共 45,192 行。

核心字段：

- `Code`
- `Market`
- `UpdateDate`
- `UpdateTime`
- `Type`
- `ExDate`
- `Dividendtype`
- `PersendShareX`
- `PersendShareY`
- `Percashhkd`
- `SplitratioA`
- `SplitratioB`
- `OfferrateX`
- `OfferrateY`
- `Issueprice`
- `Percash`
- `Cashcurrency`
- `IsValid`

样本显示 `Market=116`、`Cashcurrency=HKD` 的记录，说明此库覆盖范围不只 A 股。后续接入 A 股因子时要明确市场过滤规则。

### 4.3 `fin\fund_cqcx.db`

表：

- `fund_cqcx`，共 5,637 行。

核心字段：

- `Code`
- `Market`
- `UpdateDate`
- `UpdateTime`
- `ExDivType`
- `NoticeDate`
- `NvcvtDate`
- `Diviratioa`
- `Diviratiob`
- `Remark`
- `IsValid`

建议作为基金相关扩展数据，不默认混入 A 股股票因子。

### 4.4 `other_bus\other_bus_data.db`

表：

- `broker_bus_info`，共 4,100 行。
- `fin_future_target`，共 3 行。

`fin_future_target` 样本：

| future_code | target_code | target_market |
|---|---|---:|
| IF | 000300 | 1 |
| IH | 000016 | 1 |
| IC | 000905 | 1 |

可用于股指期货标的映射，但不是条件选股第一阶段核心。

## 5. 条件选股指标字典

### 5.1 `HighStockPickingIndexConfig.xml`

该文件是条件选股指标字典。已成功抽取 951 个 `SECTIONITEM`。

顶层分类统计：

| 分类 | 指标数量 |
|---|---:|
| 财务报表（新准则） | 702 |
| 财务分析 | 90 |
| 基本资料 | 31 |
| 股东指标 | 30 |
| 首发（IPO）指标 | 25 |
| 配股指标 | 16 |
| 股本指标 | 15 |
| 分红指标 | 14 |
| 增发指标 | 13 |
| 融资融券 | 5 |
| 估值指标 | 5 |
| 盈利预测 | 5 |

字段含义：

- `NAME`：指标中文名。
- `INDICATORS_CODE`：旧指标代码，用于兼容旧方案。
- `INDICATORS_CODE_NEW`：新指标代码，系统方案主要使用这个字段。
- `DATA_TYPE`：数据类型。注释中说明 `0=string`、`1=数字`、`2=日期`、`3=市盈率类型排序`。
- `DECIMAL`：小数位。
- `UNIT_TYPE`：单位类型。注释中说明 `0=户数`、`1=金额`、`2=人数`、`3=股数`、`4=元`、`5=股`、`6=%`、`7=次`、`8=天`、`9=张`、`10=不可用`。
- `RETURN_TYPE`：返回值处理，如 `StockCode`、`Date`、`OADate`。
- `DLG_TYPE`：参数对话框类型，如 `EndDate`、`Year`、`TradeDate`、`ReportDate`。
- `PARAM_TYPE`：请求参数类型，如 `EndDate`、`Year`、`TradeDate`、`ReportDate`、`Class`。
- `DATA_RATIO`：数量级。

### 5.2 系统方案涉及的核心指标

| NEWFIELDCODE | 名称 | 旧代码 | 分类 | DATA_TYPE | UNIT_TYPE | DLG_TYPE | PARAM_TYPE |
|---|---|---|---|---:|---:|---|---|
| `100000000000045` | 总股本 | `TotalShare` | 股本指标 | 1 | 3 | EndDate | EndDate |
| `100000000000870` | 股票简称 | `SecurityName` | 基本资料/证券资料 | 0 | 10 |  |  |
| `100000000002934` | 每股收益EPS-基本 | `BasicEPS` | 财务分析/每股指标 | 1 | 4 | ReportDate | ReportDateNewCW |
| `100000000002940` | 每股净资产BPS | `NetAssetPerShare` | 财务分析/每股指标 | 1 | 4 | ReportDate | ReportDateNewCW |
| `100000000002944` | 每股资本公积 | `CapitalReservePerShare` | 财务分析/每股指标 | 1 | 4 | ReportDate | ReportDateNewCW |
| `100000000004679` | 基本每股收益（同比增长率） | `BasicEPSYOYGrowthRate` | 财务分析/成长能力（同比增长率） | 1 | 6 | ReportDate | ReportDateNewCW |
| `100000000004689` | 净资产收益率（同比增长率） | `ROEYOYGrowthRate` | 财务分析/成长能力（同比增长率） | 1 | 6 | ReportDate | ReportDateNewCW |
| `100000000004792` | 上市天数 | `ListedDateCount` | 首发（IPO）指标/首发上市表现 | 1 | 8 |  | TradeDate |
| `100000000021893` | 市净率 | `PBRatio` | 估值指标 | 1 | 10 | TradeDate | TradeDate |
| `100000000022049` | 动态市盈率 | `DynamicPERatio` | 估值指标 | 3 | 10 | TradeDate | TradeDate |

截图中的“市盈率 < 20”对应：

- 指标：动态市盈率。
- `NEWFIELDCODE`：`100000000022049`。
- 旧代码：`DynamicPERatio`。
- 分类：估值指标。
- 参数：`TradeDate`。
- 系统方案“低估值”中对应条件：`Operate=7`、`Value=20`、`Magnitude=1`。
- 结合 UI 展示，可初步将 `Operate=7` 解释为小于或小于等于族，最终符号需要更多 UI 样本确认。

## 6. 系统条件选股方案

### 6.1 编码注意事项

`HighStkPickingSysScheme.xml` 实际文件头为 UTF-16 LE BOM：

```text
FF FE 3C 00 3F 00 78 00 ...
```

但 XML 声明写的是：

```xml
<?xml version="1.0" encoding="utf-8"?>
```

因此普通 XML 解析器可能报错。后续实现必须按 BOM 或探测结果优先解码，不要盲信 XML declaration。

### 6.2 已解析系统方案

已确认 12 个系统方案：

| 方案 | 条件数 | 逻辑 | 人类可读还原 |
|---|---:|---|---|
| 新股 | 1 | `#1` | 上市天数 `Operate=8` 120 天 |
| 次新股 | 2 | `#1 and #2` | 上市天数 `Operate=7` 250 天，且上市天数 `Operate=5` 120 天 |
| 破净资产 | 2 | `#1 and #2` | 市净率 `Operate=7` 1，且市净率 `Operate=4` 0 |
| 低估值 | 4 | `#1 and #2 and #3 and #4` | 市净率 `Operate=7` 2，市净率 `Operate=4` 0，动态市盈率 `Operate=7` 20，动态市盈率 `Operate=4` 0 |
| 大盘蓝筹 | 4 | `#1 and #2 and #3 and #4` | 总股本 `Operate=5` 10 亿股，EPS `Operate=5` 0.3 元，动态市盈率 `Operate=8` 20，动态市盈率 `Operate=4` 0 |
| 小盘绩优 | 4 | `#1 and #2 and #3 and #4` | 总股本 `Operate=8` 3 亿股，EPS `Operate=5` 0.3 元，动态市盈率 `Operate=8` 30，动态市盈率 `Operate=4` 0 |
| 高成长 | 2 | `#1 and #2` | 基本每股收益同比增长率 `Operate=5` 50%，净资产收益率同比增长率 `Operate=5` 50% |
| 高分红高转送潜力股 | 1 | `#1` | 每股资本公积 `Operate=5` 3 元 |
| 低市净率 | 2 | `#1 and #2` | 市净率 `Operate=8` 2，且市净率 `Operate=4` 0 |
| 摘帽可能 | 3 | `#1 and #2 and #3` | 股票简称 `Operate=1` ST，EPS `Operate=5` 0 元，每股净资产BPS `Operate=4` 1 元 |
| 退市风险 | 2 | `#1 and #2` | 股票简称 `Operate=1` `*ST`，EPS `Operate=7` 0 元 |
| ST风险 | 3 | `#1 and #2 and #3` | 股票简称 `Operate=2` ST，上一报告年 EPS `Operate=7` 0 元，当前报告年 EPS `Operate=7` 0 元 |

### 6.3 操作符码初步推断

当前只基于系统方案和 UI 截图推断，不能作为最终执行规则：

| Operate | 初步含义 | 证据 |
|---:|---|---|
| 1 | 字符串包含或匹配 | “摘帽可能”“退市风险”使用股票简称匹配 `ST`/`*ST` |
| 2 | 字符串不包含或反向匹配 | “ST风险”使用股票简称与 `ST` |
| 4 | 大于或大于等于族 | 用于 PB/PE > 0、BPS > 1 等下界 |
| 5 | 大于或大于等于族 | 用于 EPS > 0.3、增长率 > 50、总股本 > 10 亿股 |
| 7 | 小于或小于等于族 | 用于 PB < 2、动态 PE < 20、EPS < 0 |
| 8 | 小于或小于等于族 | 截图“市盈率 < 20”使用该族或相近语义；系统方案中也用于上限 |

后续执行引擎实现前，需要通过更多 UI 样本确认 `4/5`、`7/8` 是否分别代表严格/包含边界。

## 7. 用户自定义条件

文件：

`H:\dfcf\config\User\3679395829474676\StockFilterSelfCondition.xml`

当前用户条件：

```text
Name: 买点
Conditions:
1. 市场(多选)
   NameEn: MARKET
   SubName: 沪深主板
   TransferCondition: "上交所主板","深交所主板"
2. KDJ金叉
   NameEn: KDJ_GOLDEN_FORK
   TransferCondition: (KDJ_GOLDEN_FORK="1")
3. MACD金叉
   NameEn: MACD_GOLDEN_FORK
   TransferCondition: (MACD_GOLDEN_FORK="1")
```

与本项目现有能力的关系：

- 项目已有 MACD/KDJ 指标计算：`quant_lab\technical_factors.py`、`server\services\data_service.py`。
- 项目已有逻辑操作符 `cross_above` / `cross_below`：`quant_lab\logic.py`。
- 因此用户“买点”方案未来可以映射为：
  - 市场过滤：上交所主板、深交所主板。
  - KDJ 金叉：`kdj_k` 上穿 `kdj_d`，或按东方财富 `KDJ_GOLDEN_FORK` 定义复现。
  - MACD 金叉：`dif` 上穿 `dea`，或 `macd_cross_strength` 从负转正。

本阶段不执行该条件，只记录为未来条件表达式 AST 的验收样例。

## 8. 公式文件与技术指标

### 8.1 `formula` / `formula.default`

两个文件大小均为 53,248 字节，文件头：

```text
D0 CF 11 E0 A1 B1 1A E1
```

这是 OLE Compound File Binary Format，不是普通 XML/JSON/CSV。简单字符串抽取可以看到一些中文词、`KDJ`、`macd` 等片段，但不能稳定得到完整公式源码。

结论：

- 暂不直接集成 `formula` / `formula.default`。
- 后续若需要，可使用 OLE 解析库枚举内部 stream，如 `fdict.xml`、`dynainfo.txt`、`finance.txt`、`funcinfo.txt`、`functype.txt`、`linecolor.txt`、`syntaxcolor.xml`、`wordlist.txt`、`version` 等可见 stream 名。
- 不建议逆向 `EmFmlCore.dll` 作为近期工作。

### 8.2 `formula_carry.xml`

该文件可读，包含公式名称清单，样例：

- `AMOUNT`
- `VOL`
- `VOLTV`
- `两融差额`
- `深股通持股变化`
- `沪股通持股变化`
- `港股通持股变化`
- `陆股通持股变化`
- `资金趋势`
- `内外盘差`
- `买卖力道`

它更像公式迁移/携带配置，不包含公式计算源码。可作为未来公式/指标名称映射参考。

### 8.3 与项目技术因子的对齐

本项目已有技术指标与策略模板，覆盖：

- MACD：`dif`、`dea`、`macd_hist`、`macd_cross_strength`。
- KDJ：`kdj_k`、`kdj_d`、`kdj_j`、`kdj_reversal`。
- 均线交叉：`sma_cross_*`、`ema_cross_*`。
- BOLL、RSI、ATR、OBV、SKDJ、形态类指标。
- 逻辑条件：`cross_above`、`cross_below`。

建议第一期不从东方财富公式二进制还原技术公式，而是用本项目已有因子计算复现东方财富常见指标，并通过样本截图/选股结果进行差异校验。

## 9. 未来集成边界设计

### 9.1 `dfcf_local` 扩展职责

建议未来把东方财富本地能力拆为以下边界：

- 本地资源探测：
  - 发现 `data`、`data-1`、用户目录、关键配置文件。
  - 输出可用性、文件大小、更新时间、解析能力。
- 行情读取：
  - 继续维护 `DayData_*_V43.dat` 读取。
  - 后续新增 `ClosedDownload` 分片读取和 `GssKlineFile_v5` 读取。
- 主数据读取：
  - 股票简称、拼音、别名、历史名称。
  - 证券有效期、市场、板块、ST/退市状态。
- 除权除息读取：
  - 股票除权除息表。
  - 基金除权表作为独立扩展。
- 条件选股配置读取：
  - 指标字典。
  - 系统方案。
  - 用户方案。
  - 选股范围字典。
- 条件表达式模型：
  - 字段码。
  - 操作符。
  - 阈值。
  - 单位倍率。
  - 报告期/交易日参数。
  - 逻辑表达式。

### 9.2 未来 API 形状

以下只是规格，不在本阶段实现：

```text
GET /data/dfcf/status
```

返回东方财富本地资源可用性、根目录、市场覆盖、文件更新时间、可解析表清单。

```text
GET /data/dfcf/indicators
```

返回条件选股指标字典，支持按分类、名称、旧代码、新代码搜索。

```text
GET /data/dfcf/schemes
```

返回系统方案与用户方案，包含原始条件和人类可读还原。

```text
POST /data/dfcf/screen/preview
```

未来用于预览条件选股执行结果。本阶段不实现。执行时必须明确数据源、交易日、股票池、复权/非复权假设、报告期选择、ST/停牌过滤规则。

## 10. 第一批可集成对象

建议第一批实现时只纳入高确定性对象：

1. `DayData_SH_V43.dat`、`DayData_SZ_V43.dat`：A 股日线 OHLCV。
2. `stock_alias.db`、`Stock_Former_Name_V2.dat`、`Stock_JianPin.dat`：股票主数据与搜索。
3. `fin\gss_cqcx.db`：A 股过滤后的除权除息。
4. `HighStockPickingIndexConfig.xml`：条件选股指标字典。
5. `HighStkPickingSysScheme.xml`：系统条件方案库。
6. `StockFilterSelfCondition.xml`：用户条件方案库。
7. `HighStkPickingRange.xml`：选股范围字典。

暂缓对象：

- `formula` / `formula.default`：需要 OLE 解析或进一步逆向。
- `ConSelStocks.dat`：当前结果/会话结构未知。
- `ClosedDownload\day64/month64/year64`：需要二进制结构确认。
- `data-1` 港股/期货/指数 K 线：先作为扩展源记录。

## 11. 验收样例

### 11.1 行情样例

实现阶段若读取 `600000`，应至少能得到：

- 市场：SH。
- 日期范围覆盖至 2026-05-28。
- 最新样本：2026-05-28，收盘约 8.53，成交量约 6,630,303。

实现阶段若读取 `000001`，应至少能得到：

- 市场：SZ。
- 日期范围覆盖至 2026-05-28。
- 最新样本：2026-05-28，收盘约 9.94，成交量约 4,922,400。

实现阶段必须把 `688702` 这类异常样本纳入测试：

- 不能仅因 DayData 可读就认为证券历史有效。
- 需要用主数据校验或至少在文档/API meta 中标注“未经有效期校验”。

### 11.2 条件选股样例

截图中的“市盈率 < 20”应还原为：

```text
指标：动态市盈率
NEWFIELDCODE：100000000022049
旧代码：DynamicPERatio
参数：TradeDate
阈值：20
操作符：小于族，待确认严格/含等号
```

系统“低估值”方案应还原为：

```text
市净率 < 2
市净率 > 0
动态市盈率 < 20
动态市盈率 > 0
逻辑：全部满足
```

用户“买点”方案应还原为：

```text
市场：上交所主板、深交所主板
KDJ_GOLDEN_FORK = 1
MACD_GOLDEN_FORK = 1
```

## 12. 实施风险与建议

- 编码风险：东方财富文件混用 UTF-8、UTF-16、GB18030、SQLite bytes 文本。后续实现必须集中封装容错解码。
- 证券有效期风险：`688702` 样本说明代码历史和当前证券可能冲突，必须做主数据有效期校验。
- 复权口径风险：`DayData_*_V43.dat` 价格口径像客户端缓存口径，需与东方财富 UI 或外部源抽样对照后再命名为前复权/后复权/不复权。
- 操作符风险：`Operate` 码尚未完全确认，不能直接执行真实筛选。
- 公式风险：二进制公式容器可见信息不足，第一期应使用项目自研技术指标实现 KDJ/MACD/均线等。
- 市场覆盖风险：`data` 与 `data-1` 覆盖市场不同，默认根目录应可配置，推荐沿用环境变量 `DFCF_DATA_ROOT`。

## 13. 推荐后续路线

1. 文档确认后，先实现只读解析层，不接 UI 执行：指标字典、系统方案、用户方案、范围字典。
2. 给 `DfcfDayDataReader` 增加主数据有效期/市场类型过滤，避免历史代码复用误读。
3. 新增除权除息读取器，只做查询与元信息展示，不先影响回测价格。
4. 将东方财富条件方案转换为项目内部条件 AST，但默认只预览，不直接交易或自动下单。
5. 用 5-10 个 UI 可见条件选股截图或导出结果验证 `Operate` 码和 KDJ/MACD 金叉定义。
6. 最后再考虑 `ClosedDownload` 分片和 `formula` OLE 容器解析。

