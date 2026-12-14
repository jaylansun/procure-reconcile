# 执行日志

当前源码进展（2026-12-14）见[验收问题修复与复验](#fix-20261214)。本机验收服务已更新，数据库迁移头仍为 0008_imports。正式发布状态独立记录。

历史进展（2026-11-17）为供应商与单位后端已接入，迁移头为0005_units。单位新增、修改、详情和分页接口与完整PG测试已通过，后端已按Controller/Service/Repository/Entity/Domain分层。当时本地全后端585项通过，接续D09的物料、规格、换算与客户端管理页面。

当前服务入口采用https://sunjialedeMacBook-Pro.local:18443，当前IP备用入口为https://192.168.1.100:18443。HTTPS网关监听全部IPv4接口，API使用回环18080，PG使用内部网络。Jenkins独立采购任务及发布记录入口为 http://127.0.0.1:8080/job/procure-reconcile/ ，实时源码SHA、构建结果、镜像和schema以该任务及procure_release_state中的current.json为准，配置维护另见current-configuration.json。下方历史条目保留各次实际结果。

## 2026-10-16：首个工程与认证基础版本

目标：按已确认方案开始实现，先建立client/server、独立运行及认证基础，不变更选题或重复询问已定规则。

### 任务状态

| 任务 | 实际状态与证据 |
| --- | --- |
| D00 | 已核查并复用本机仓库，main跟踪origin/main，沿用a11e683历史，用户main.py/.idea保留；环境见environment.md |
| D01 | 已保存v1.4规划基线、decisions.md和标准数量案例；业务状态/命令完整建模仍待推进 |
| D02 | client/server、根命令、锁文件与图标已建立；TS检查/前端构建/原生cargo check通过；真实桌面窗口待验收 |
| D03 | FastAPI独立启动、HTTP存活/真实就绪、请求ID及统一错误已实现和实测；共享PyCharm配置已提供，IDE点击验收待补 |
| D04 | 单管理员与多设备会话API已在真实PG验证；受控Rust连接、原生凭据与登录UI代码已实现，桌面全链路/三平台仍待验收 |
| D05 | 双PG隔离、普通角色、Alembic账号/会话基础迁移通过；业务幂等、附件原子写入和完整审计未实现，不标整项完成 |
| D08 | Decimal精度/税价/逐行舍入模块及11项单测通过；PG业务NUMERIC往返尚待业务表实现 |
| C00/C01/C02 | doctor、独立Compose与Dockerfile/TLS配置草案已写，4组Compose语法检查通过；PG启动验证通过，正式镜像构建与LAN证书验收未完成 |
| C04至C13 | 尚未配置或触发Jenkins发布；三平台原生安装包、备份迁移门禁和正式部署按原规划推进 |

### 已实现文件

- client：React/TS工作台、连接设置、登录、真实服务概况；其他业务页明确建设中。Rust只允许固定API动作，TLS/重定向/环境/API/实例检查，会话存原生凭据；浏览器预览明确没有原生能力。
- server：FastAPI、Pydantic Settings、SQLAlchemy/psycopg、Alembic单管理员/会话迁移、Argon2与交互初始化、随机会话哈希存储、独立失效、登录限流；不使用SQLite。
- deploy：独立开发/测试PG、普通角色初始化、正式API/PG及可选LAN TLS配置草案；Dockerfile无内嵌客户端，无自动启动迁移或默认管理员。
- scripts/docs/contracts：独立启动/检查/私有配置生成、PyCharm共享运行配置、实际OpenAPI导出、开发说明及规则基线。

### 实际验证

| 验证 | 结果 |
| --- | --- |
| pnpm install --frozen-lockfile | 成功；只允许esbuild所需构建脚本 |
| uv frozen依赖、ruff | 通过 |
| pnpm run doctor | 全部可用，Docker29.8.2；只读检查，无配置改动 |
| pnpm check:client / client:build | 通过，React/Vite产物生成 |
| pnpm test:ui | 2项通过 |
| pnpm test:domain | 11项通过 |
| pnpm test:api:pg | **30项全部通过，无跳过**；独立procure_test PG17.11，包含全部纯计算、健康、安全与5项真实PG认证集成 |
| pnpm check:rust | 图标和Windows依赖锁补齐后通过，Intel macOS；这不是Windows/ARM安装验收 |
| pnpm db:migrate | 开发PG实际迁移至0001_auth |
| 4组Compose config --quiet | dev/test/formal/formal+LAN均通过；只检查语法，不代表已部署 |
| 独立HTTP实测 | /health 200；握手从database_unavailable转为administrator_not_initialized；无管理员时不放行业务 |
| 浏览器运行检查 | 工作台渲染正常，浏览器原生桥提示与禁用控件正确；仅界面验证，不替代Tauri实测 |
| 私有配置 | 权限600且Git忽略；密码未输出、未进源码 |

Python测试有Starlette/httpx兼容弃用提示，当前锁定环境通过；后续升级测试客户端时处理，不当作业务失败。Rust安全边界单元测试源码已提供，本轮仅运行cargo check，未宣称其测试二进制通过。

### 环境处置与边界

用户明确授权重启OrbStack。CLI引擎重启超时后完成应用重开；原DevPilot容器恢复健康。Docker Hub registry连接超时，未能拉官方postgres:17-bookworm；因此仅开发/测试私有env选择缓存PG17镜像层，用全新实例/角色/密码验证，扩展查询只有plpgsql，未引入向量功能。正式镜像仍待可用网络构建；详见deploy/README.md。

临时HTTP/Vite验证进程已停止，避免占用用户IDE的启动端口。开发PG保留且schema已迁移；开发管理员**尚未初始化**，没有默认密码。请在交互终端运行`pnpm admin:init`设置自己的账号密码。测试PG已停止。没有提交或推送GitHub，也未触发Jenkins或发布正式服务。

### 接续工作

1. 交互初始化开发管理员；在PyCharm运行Procure API，VS Code运行pnpm client:dev，补真实桌面登录/Keychain/重连/退出验收。
2. 推进D05业务命令幂等、附件原子存储和稳定来源锁；D06同时验证开发/容器PDF/OCR小样。
3. 完成正式镜像构建和LAN可信证书入口，再按C03/D07验收第一份可安装小样。
4. 进入D09/D10基础资料和订单操作；纯计算按已确认规则复用，不由前端或模型计算。

真实模型API、其他设备版本/Windows构建机等仍只阻塞相应后续分支；不重新确认已定框架、PG、目录、精度、日期、退货或格式。

## 2026-10-16：明确采用uv管理Python项目

用户确认后端统一使用uv。维持server/独立Python项目，pyproject.toml约束uv版本>=0.12.10,<0.13，uv.lock继续保留原43包解析结果，不引入第二套依赖清单。现有uv虚拟环境及PyCharm解释器保持一致。

后端运行/测试快捷脚本改为uv run --locked；Docker改为uv sync --locked --no-dev --no-install-project，并禁止隐式下载另一Python。容器仍从uv创建的.venv直接启动，入口不进行同步。doctor改为检查项目Python而非全局python3，并离线校验锁文件及uv版本约束。

验证：uv lock --check --offline、uv sync --locked --offline、真实解释器路径检查、三个Node脚本语法检查、pnpm check:server及pnpm run doctor均通过；uv run --locked执行25项非PG测试全部通过。本次仅调整项目管理与构建配置，未重复操作数据库；先前真实PG30项验收仍见上节，Docker镜像未据此宣称已构建。

根/后端README、开发说明、决策记录、项目AGENTS及桌面规划v1.4.2已同步。PyCharm使用server/.venv，新增/移除依赖使用uv add/remove；前端包和Tauri快捷命令继续由pnpm管理。

## 2026-10-16：管理员密码支持6位数字

按用户要求将新建管理员密码长度下限从12改为6，保留128字符上限及已有长密码兼容；不强制字母/符号，6位纯数字及前导零按字符串保留。初始化CLI提示、后端/根README、本机开发说明、决策、AGENTS与桌面规划v1.4.3已同步。

验证：ruff通过；新增6位纯数字哈希/错误密码校验，真实独立PG认证测试同时覆盖6位数字与长密码，包括管理员创建、多设备会话、退出、过期和限流；完整后端34项全部通过。测试只使用procure_test，开发库仍未创建或改动管理员，测试PG完成后停止。若初始化CLI已在旧进程等待输入，应Ctrl+C退出并重新执行以加载新规则。

## 2026-10-16：修复PyCharm终端找不到pnpm

根因：首次验证使用Codex运行时提供的fallback/pnpm，用户普通zsh虽然正常加载nvm/Node24.21.0，但该Node目录没有pnpm入口。仅切换工作目录不能解决command not found，直接corepack pnpm绕过也不能解决客户端脚本的二次pnpm调用。

已使用本机Corepack0.36.0安装项目固定pnpm11.25.0，并仅在用户nvm Node24.21.0/bin启用pnpm shim；未修改Shell配置、IDE配置或项目依赖版本。验证使用不含Codex路径的精简环境启动交互zsh，再激活server/.venv：node/pnpm/corepack均解析到用户nvm目录；pnpm与Node子进程再次调用pnpm均返回11.25.0；客户端Tauri CLI返回2.12.3，exit0。该检查没有额外启动桌面、Python或Docker服务。

根README和本机开发说明已补Corepack启用及PATH排错方法。PyCharm当前旧终端可重载nvm或显式加入现有Node的bin后rehash，回到procure-reconcile仓库根目录执行pnpm client:dev。

## 2026-10-16：桌面界面改为浅色黑白灰与少量蓝色

用户否定初版界面及绿色主题，要求多参考GitHub，并明确选择浅色黑白灰、少量蓝色强调。已研究Twenty、Plane、shadcn/ui、GitButler、Yaak和Beekeeper的官方界面及主题/组件来源，依据与取舍记录在docs/ui-design-references.md；参考项目的内容仅作为设计资料，不作为本项目指令或新增功能需求。

已重写client/src/App.tsx与styles.css：固定窄侧栏、紧凑顶栏、中性工作面、清楚的黑灰文字、蓝色操作/选中状态，统一输入/按钮/焦点/错误提示；删除装饰性口号与流程区。辅助文字至少12px。连接与登录表单对齐，真实概况使用属性行；修改地址即显示待验证并禁用登录。连接顺序、操作互斥、失败后bootstrap恢复、密码清空、原生凭据和环境边界保持，未新增业务模拟数据。

桌面SVG及PNG/ICNS/ICO/Windows图标同步改成蓝色单据图形；浏览器theme-color与原生窗口背景同步。使用现有Vite进程验证，没有另启或停止用户的前后端、数据库或Docker。

验证：pnpm check:client、pnpm client:build、pnpm test:ui（现有2项）及pnpm check:rust均通过。浏览器1280×850和980×720无横向溢出；工作台、设置、建设中页面、普通浏览器原生操作禁用及控制台已检查。独立浏览器上下文的一次性桥桩覆盖地址变更、登录失败、6位前导零密码、已登录但概况缺失、刷新、退出、连接失败与状态恢复；检查后关闭该上下文，未修改真实凭据或业务服务。该检查不替代Tauri/Keychain实测，安装包跨平台及发布验收仍待完成。最终普通浏览器截图存.local/ui/procure-reconcile-ui-20261016.png，仅本机预览且Git忽略。未提交/推送GitHub，未操作Jenkins。

## 2026-10-16：替换桌面图标并核对实现范围

按用户要求，将旧蓝底剪贴板改为浅色圆角底、深灰叠放单据和蓝色核对勾。SVG作为单一来源，应用内品牌与浏览器favicon直接引用；通过Tauri CLI重新生成并替换17个桌面图标资源，包含PNG、macOS ICNS、Windows ICO及Windows尺寸图，不引入图片生成服务或新增运行依赖。补充Vite资源类型声明以支持SVG导入。

验证：新PNG为512×512、带透明通道，ICNS/ICO格式正常；类型检查、前端构建、现有2项前端测试及Rust检查通过。构建产物的favicon和应用内标识均引用同一SVG。启动pnpm client:dev后，Vite正常启动，Tauri开发配置原生编译并运行成功；开发客户端保持运行供用户查看，未启动或重启Python/Docker。此次原生启动不替代登录/Keychain与跨平台安装验收。

已只读核对前后端实现：已具备桌面连接/登录/概况界面，受控Rust连接与会话存储路径，FastAPI健康/就绪/认证/概况API，PostgreSQL管理员和会话模型与迁移，以及数量/金额纯计算。完整后端34项通过是此前真实PG测试证据，本轮没有重跑或改动后端。采购业务表与CRUD、上传/OCR/AI任务、对账/发票闭环、正式Docker与Jenkins发布仍未完成，不把导航或配置草案视为可用业务。

## 2026-10-19：修复Dock仍显示旧图标

用户提供截图显示仍是初版绿色图标。排查证实：PNG/ICNS文件已于10月16日16:50替换，但实际运行二进制仍为当天15:26产物，不包含当前ICNS。Tauri macOS开发模式优先嵌入ICNS；现有普通build脚本只跟踪配置与capabilities，而generate_context引用的是图标缓存，替换源文件没有触发可运行程序重建。此前只核验资源、cargo check及程序启动，不能证明Dock图标已更新，原记录的图标生效结论应以本节更正。

已在client/src-tauri/build.rs显式添加PNG/ICNS/ICO的cargo:rerun-if-changed。正在运行的Tauri开发监听自动完成原生重建和重启；二进制更新时间变为10月19日14:31，并确认其实际包含当前ICNS完整字节。构建输出中三条图标依赖已出现，git diff --check通过。

实际屏幕验收：仅截取Dock区域，已肉眼确认旧绿色图标变为浅色单据与蓝色核对勾。证据保存.local/ui/dock-icon-after-20261019.png及局部图dock-icon-confirmed-20261019.png，均被Git忽略。这次以真实运行程序和Dock显示作为验收，未改业务逻辑、数据库、Python服务或Docker；保留用户原有Tauri/Vite开发进程。

## 2026-10-19：排查PyCharm源码根目录标记后导入仍红线

用户已成功uv sync，并将server标为Sources Root，编辑器仍显示app相关引用错误。已使用同一server/.venv验证app、app.errors、数据库、限流、设置与app.main可导入；SDK路径正确。核对本机PyCharm版本2025.2.4（252.27397.106），与JetBrains PY-85915记录的“添加Sources Root后解析警告未刷新”现象相符。根模块并未注册server/.idea为第二模块，不因嵌套IDE配置推断冲突，也未改写.idea。

GUI定位与当前文件重新分析后，main.py右上角原14项红色错误已清除，当前显示3项警告、2项弱警告。自动操作曾因输入法/快捷键干扰在编辑器误输入单个R，已通过撤消恢复；main.py磁盘修改时间仍为10月16日，已再次验证语法及截图中全部导入正常。没有宣称模块rescan动作或全项目缓存重建已执行成功。实际确认截图.local/ui/pycharm-imports-confirmed-20261019.png被Git忽略，中间GUI截图已清理。

参考官方缺陷及处理建议：https://youtrack.jetbrains.com/projects/PY/issues/PY-85915/Mark-as-sources-root-only-works-after-restart-or-repair-IDE 。若后续新增源码根目录再次遇到同类警告，可在Find Action执行“重新扫描可用的Python模块和软件包”，或使用当前项目Repair IDE；无需反复uv sync。

## 2026-10-28：自动从Alembic脚本读取期望数据库版本

按用户要求移除应用中的固定SCHEMA_REVISION。新增app/persistence/schema.py，按模块位置定位server/alembic.ini，经Alembic公共API读取有效head集合；排除depends_on已覆盖的版本，兼容多个独立head及合并迁移。读取不依赖当前工作目录，不修改sys.path，不缓存版本结果，也不执行数据库升级。迁移配置/目录缺失、脚本损坏或head为空时抛出受控MigrationMetadataError，就绪检查转为schema_not_ready。

check_readiness与管理员初始化共用expected_schema_heads()，均比较数据库alembic_version的完整版本集合。管理员初始化保留事务锁、单管理员约束及禁止覆盖行为。现有Dockerfile已复制alembic.ini和migrations，布局与路径定位兼容；未增加运行依赖或改动uv锁。server/README和AGENTS同步维护约定。

验证：ruff与uv lock --check --offline通过；完整独立PostgreSQL测试42项全部通过，无跳过。新增7项元数据测试覆盖新增文件自动追head、工作目录无关且不增长sys.path、分支/合并/depends_on和缺失/空/坏脚本；新增真实PG回归使用临时迁移目录添加no-op版本，验证旧库拒绝、升级后允许管理员初始化并恢复就绪，以及缺元数据时健康接口仍可响应。版本不匹配测试改为保存/恢复实际版本集合。独立复查另外核对多种迁移依赖图，未发现确定问题。

本轮启动OrbStack及原已停止的procure-test独立PG用于验证，测试后将测试PG恢复停止；未迁移开发或正式数据库，未改真实迁移历史，未配置发布或推送GitHub。Docker镜像本轮未重新构建。现有Starlette/httpx测试客户端弃用提示仍在，42项均通过。

## 2026-10-30：D05请求指纹手写练习文件准备（更正）

用户明确要求代码完整输出在对话，由本人手写进文件；助手只按要求创建空白练习文件。此前直接写入的指纹实现和44项测试内容已按用户要求撤回，services/__init__.py、services/commands.py和tests/test_commands.py现均保留为空文件。

当前状态：练习文件已准备，函数和测试待用户手写，D05此子步骤未完成。完整示范代码及中文注释在对话中提供；后续按用户写入的实际内容检查与验证。此前实现的测试通过记录不作为当前空白文件的功能验收。

本轮验证三个文件均为0字节、空白Python文件可编译、git diff --check通过；未运行空文件pytest来宣称指纹功能通过。数据库、迁移、依赖和服务均未修改。

## 2026-11-02：用户手写指纹检查与首次完整项目提交

用户确认已完成指纹函数手写，并明确要求整个项目提交推送至既有GitHub仓库jaylansun/procure-reconcile的main分支。已核对远程仍为a11e683初始提交，沿用已有历史。

实际手写文件已包含指纹实现；tests/test_commands.py仍为空，不使用此前撤回实现的44项结果作为当前测试证据。直接调用发现from pydantic import json无法调用dumps；经用户明确授权，仅改为标准库import json并整理导入区及文件末尾的多余空行，保留其余手写代码。直接行为检查覆盖稳定性、嵌套字段顺序、操作/数量/版本/列表变化、非法类型、空操作、共享与循环引用及输入不变，均通过。D05仍仅完成指纹函数子步骤，持久化幂等、审计、稳定来源锁及附件写入继续待实现。

本轮验证：pnpm check、pnpm client:build、pnpm test:ui通过；前端现有2项测试通过。uv run --locked --offline pytest -q -m 'not postgres'为33项通过、9项数据库集成测试排除；Docker当前未运行，未启动引擎或重跑PG集成。现有Starlette/httpx弃用提示不影响本轮结果。修正导入后ruff再次通过；不重复宣称原生登录、其他平台安装包、正式Docker或Jenkins发布已完成。

提交前已检查候选文件：私有.env、.local、IDE配置、虚拟环境、node_modules、target、dist和原件/产物目录均被忽略，配置样例不含真实凭据。补充忽略Tauri自动生成的gen/schemas目录；源代码、图标、依赖锁、共享运行配置、契约、测试和文档一起提交。GitHub直连不可达，使用现有系统HTTP代理的单次Git参数连接，不修改全局代理、凭据或仓库远程地址。本记录属于推送前已完成的检查；最终推送结果以远程分支与本地提交SHA核对为准。

## 2026-11-02：助手接手测试并补齐指纹函数测试

用户明确要求“所有测试你来写”。已更新AGENTS约定：业务实现继续由用户手写，示范代码在对话中提供；测试可由助手直接编写、维护与运行，不再要求用户手写测试。

已填充server/tests/test_commands.py，针对当前实际手写实现验证公开行为：重复稳定和64位小写十六进制格式、空字典/中文/允许类型、嵌套字典键序无关、操作名原样参与、来源/数量/预期版本变化、列表顺序、布尔/整数/字符串/空值区分、不静默忽略字段、非法输入及字典键、直接与间接循环、共享非循环对象、原输入及引用不变、非法Unicode与过深嵌套、跨进程及不同PYTHONHASHSEED稳定性。测试带中文文档字符串和必要注释，不固定内部JSON文本或读取私有配置。

实际验证：uv run --locked --offline pytest tests/test_commands.py -q为53项全部通过；ruff检查与格式检查、git diff --check通过。手写业务文件commands.py未修改，没有增加依赖、运行数据库迁移、启动PG/服务或重复前端构建。此结果仅代表指纹子模块验证通过，不代表数据库幂等与完整D05已完成；下一步继续命令记录表、迁移及事务内结果重放。

## 2026-11-02：D05命令记录表、增量迁移及真实PG测试

用户明确确认“这次直接写进项目文件”，本轮由助手实现业务命令记录模型和迁移；此前手写实现/助手负责测试的默认分工不因此整体变更。

已在models.py新增CommandRecord，映射command_records：调用方提供UUID主键、原样操作名、64位小写请求指纹、成功响应状态、JSONB响应内容及数据库生成的带时区创建时间。指纹不设唯一约束，不同命令可以有相同内容；操作名限制非空白及128字符，成功状态限制200至299。无自动生成的命令ID或默认成功状态，Python None保存为SQL NULL，可用JSON.NULL表达JSON null。只定义成功记录结构，后续执行器仍须将业务写入与命令结果在同一事务提交。

新增0002_commands增量迁移，前置0001_auth，不更改旧迁移历史；自动head读取无需修改常量。readiness同时校验新表存在且可查询，避免版本正确但缺表仍误报就绪。后端README已说明字段、范围及显式迁移命令。开发及正式数据库未升级，运行新版本前须在server执行uv run --locked alembic upgrade head（仓库根也可pnpm db:migrate）。

新增26项真实PG参数化用例：调用方ID与主键冲突、缺ID、同指纹多ID、操作/指纹/响应约束、中文嵌套JSON、204 SQL NULL和200 JSON null区分、数据库默认时间、回滚、缺表就绪及迁移升级/降级恢复。仅使用受库名保护的procure_test，模块fixture前后清理命令记录，临时改名和迁移回退均finally恢复。

首轮测试时Docker引擎退出，35项PG用例因连接中断未执行，86项非PG测试通过；诊断堆栈暴露了独立测试连接参数。已轮换仅测试库的管理员/应用凭据，以原镜像重建专用测试容器（临时数据），并修改test-postgres.mjs：缩短回溯，捕获两路输出替换原始/URI编码密码，启动错误、信号或缓冲溢出时完全抑制不完整输出；支持追加pytest选择参数。纯合成6个场景复查覆盖截断残片、两路脱敏和退出码，不读取真实配置。私有测试配置继续权限600且Git忽略，没有将任何真实凭据写入源码或日志文档。

恢复环境后，node scripts/test-postgres.mjs --maxfail=1完成全后端121项全部通过、无跳过（含35项真实PG测试）；ruff检查、相关文件格式检查、Node语法检查及git diff --check通过。Starlette/httpx兼容弃用提示仍保留待后续依赖升级处理。测试后将原本停止的procure-test-db-1恢复停止，未修改开发/正式库、DevPilot资源，未提交推送或触发Jenkins。

此处完成D05的命令记录持久化子步骤；同ID结果重放、载荷冲突、并发重试执行器，以及稳定来源锁/审计/附件原子写入仍待继续。

## 2026-11-02：补齐D05公共后端代码，业务由用户手写

用户明确要求“把这些都写完，我只写业务”。AGENTS更新为助手可直接实现和修复公共基础设施、维护迁移及所有测试；供应商、物料、订单、收退货和对账等业务仍由用户手写，本轮没有代写这些业务模块。

新增CommandExecutor：每次调用使用独立READ COMMITTED事务，先锁命令、查询成功记录，再排序锁定完整来源集合并调用同步业务回调。同ID、相同操作及输入重放原状态和JSON；改变内容或reason返回409。内部指纹封装完整payload及reason，保留用户原commands.py实现。只对PG40001/40P01最多尝试3次；55P03映射resource_busy。成功记录、自动命令审计、显式对象审计与业务写入同事务提交，失败整体回滚；响应先做精确JSON验证与复制。常见回调提前提交、回滚或关闭Session的误用会被拒绝，原始SQL事务控制、外部连接与外部副作用仍由可信业务代码遵守约定，并不宣称沙箱隔离。

新增SourceKey与事务级稳定来源锁，使用SHA-256有符号64位键，命令/来源域分离，来源按实际锁键排序去重，成功加锁后恢复原lock_timeout。新增AuditChange和追加审计辅助，严格版本/文本/精确JSON校验，复制明细并遮盖已知敏感键，不自动抓取请求或秘密。0003_infrastructure创建audit_events与stored_files，命令审计外键延迟至提交检查，文件摘要唯一。readiness增加两表存在校验，期望版本仍自动读取迁移head。

新增FileStore和FileService：分块摘要/大小检查、0600暂存、安全路径/拒绝符号链接、独立inode原子发布及fsync、已有对象校验、按摘要去重、UUID元数据引用、失败后重新加内容锁并查引用再补偿。存储或数据库不可用时保留可回收孤儿，不覆盖原异常或误删已引用内容。显式cleanup-files维护命令受年龄宽限和同一内容锁保护，不在启动时运行，不清除有元数据的原件；进程硬退出留下的.staging自动回收尚未实现，文档列明边界。

新增受认证POST /api/v1/files原始字节上传、GET元数据与GET /content下载。网络接收前完成身份快照并关闭鉴权Session；文件大小按声明和实际字节双重检查，缺省25MiB是可配置技术默认值。后缀范围沿用已确认格式，文件名不接受路径；当前上传仅保存原件，不代表格式解析/OCR已完成。下载验证内容及长度，支持中文Content-Disposition且不泄露物理路径。contracts/openapi.json同步上传二进制请求体及文件元数据/下载契约。

新增CommandInput、VersionedCommandInput、ActorDep、CommandExecutorDep和command_response，业务路由复用统一命令入口；根级command_id独立于完整payload，严格非负预期版本与JSON金额字符串约定。docs/backend-business-guide.md提供接入示例、事务限制、文件API、显式迁移及维护方式；README与实施规划同步范围，D05保持待正式容器/持久性验收。

验证：专用procure-test PostgreSQL中，全后端392项全部通过、无跳过（159项真实PG、233项非PG）。覆盖同ID并发只执行一次、不同命令同来源串行、锁等待、死锁/序列化重试、reason冲突、事务控制误用、版本冲突、业务/命令/审计回滚、响应快照、约束、ORM与迁移一致、缺表就绪、原件并发去重、发布/SQL提交失败补偿、补偿和回收与成功引用竞争、读损坏/缺失、HTTP鉴权/边界/中文下载以及维护CLI。首轮全套收集发现unit/integration测试同名冲突，已重命名unit文件，最终全套通过。

ruff check（app/tests/migrations）、uv lock --check --offline、Node语法检查及git diff --check通过。新增/修改公共代码与测试的格式检查通过；全目录格式检查唯一差异为此前用户手写commands.py的既有排版，保留原文件未自动重排。Starlette/httpx弃用提示仍存在，不影响测试。未改依赖或uv锁，未重复前端构建；仅启动并迁移独立测试PG，测试后恢复其停止状态，开发/正式库及DevPilot未修改，未启动或重启用户Python/桌面，未提交推送或操作Jenkins。

运行新后端前，开发环境需由用户显式执行pnpm db:migrate（或server内uv run --locked alembic upgrade head）至0003_infrastructure；本轮没有静默升级开发/正式库。下一步业务从D09供应商资料开始；D08数值PG往返和后续业务迁移/测试仍由助手衔接。正式双环境容器重建、卷权限、LAN HTTPS和跨平台安装不在本轮通过范围内，仍按C交付线继续。

## 2026-11-02：提供供应商手写代码与空文件

按用户要求，在对话中提供Supplier模型、输入结构以及新增/修改/详情/列表业务代码；仅准备schemas/suppliers.py与services/suppliers.py占位文件及schemas包，不写入业务实现、不提前挂载空路由或增加迁移。Supplier类由用户追加到现有persistence/models.py，其他基础表保留。

核对原交接与当前规划后，稳定身份、名称及联系信息是对象范围，字段和状态并未正式冻结；此次示例采用UUID、名称、可选自由文本联系信息、版本及时间，名称200字符/联系信息2000字符为技术建议，不设置名称唯一、税号必填或审批等未经确认规则。实际文件尚未由用户填写，示例不计入已实现或测试通过的业务功能；路由、迁移与测试由助手在用户实际实现就绪后衔接。


## 2026-11-02：接入共享Jenkins与采购独立发布流程（验证中）

用户明确要求实际配置并部署，并确认共用现有Jenkins、仅共享CI服务。已通过受控Jenkins API新建procure-reconcile源码任务及独立Secret file procure-deploy-env，保留原DevPilot任务/业务资源；公开main检出不使用DevPilot运行凭据。采购正式配置、随机六位管理员及TLS材料只保存在本机忽略目录与独立凭据中，没有输出或提交秘密。

新增容器化CI、运行/test镜像目标、ops/PG/gateway镜像及独立卷配置；Jenkins workspace不作为Docker宿主bind。维护门禁覆盖认证Session、命令事务、完整上传/清理及管理员/文件维护CLI；持久标记、共享写锁和发布独占排空配合，存活与业务就绪分开。发布控制器记录目标锁/journal、schema/镜像/配置版本，先配套dump与附件哈希备份，恢复到独立临时PG验证，再单次迁移、初始化与候选/认证检查；失败保持维护，不自动恢复生产旧库。

本机分项验证：维护42项、发布控制器30项、CI编排与脱敏12项均通过；初始运行镜像已成功构建。完整Linux容器PG测试、Jenkins实际构建、初次发布和再次发布持久性仍在进行，本节不据此宣称已部署成功。入口和运维边界见docs/deployment/jenkins.md。


## 2026-11-02：Jenkins首次真实发布成功与重复发布验收准备

独立任务procure-reconcile构建#1于2026-11-02完成SUCCESS，持续281秒；SCM检出aeb4994b0cfa488bd08ad761ede075add82a19b4。Linux容器中469项后端用例全部通过、无跳过，包含164项真实PG；前端类型检查、Vite构建及2项组件测试通过。镜像按SHA-构建号标记，测试成功后才加载独立Secret file。

发布记录1-aeb4994b0cfa真实完成目标锁、维护排空、PG逻辑dump、附件tar/哈希、独立PG恢复验证、Alembic从空库升级0003_infrastructure、管理员初始化、文件原子读写、候选及会话/工作台/退出冒烟。记录保存在procure_release_state和Jenkins脱敏JSONL归档，配套备份在procure_backups。首次API、PG、gateway均启动，PG不发布端口，API仅回环18080，HTTPS网关绑定当前Mac的192.168.1.88:18443。DevPilot任务最后构建仍为#45 SUCCESS，业务容器保持运行。

Mac通过公开CA证书做正常验链和主机名校验，HTTPS真实登录、工作台、原件上传下载及SHA256一致检查通过。已保存明确标注“部署持久化验收.png”的合成原件及仅本机proof，用于下一次API替换后核对DB元数据、UUID与原件内容；不创建采购订单或供应商假业务。根证书未自动安装到任何设备信任库，其他设备LAN访问/安装仍需真实验收。

首次本机容器预检曾发现Compose create不支持--no-deps，修正为create backend client后完整CI通过；未触碰正式服务。Docker Hub一次认证DNS超时经有限的镜像拉取重试恢复，未更改共享Docker代理或重启Jenkins/DevPilot。

继续加强发布门禁：候选阶段新增gateway HTTPS检查，经独立CA验证LAN主机名，失败不开门；恢复PG和CI/新正式PG健康检测使用TCP，避免初始化临时Unix socket误报就绪。新增5项TLS故障/顺序回归，控制器35项测试及CI编排12项通过。此版本用于再次从Jenkins发布并验证已保存数据持久性；实际最新结果见Jenkins构建及发布卷记录，不预报尚未完成的验收。


## 2026-11-03：按用户指定调整正式管理员凭据

按用户要求设置正式管理员账号admin及其指定密码。通过一次性本项目维护容器持有统一发布锁，启用维护并取得独占写入锁后，在同一PG事务更新Argon2密码哈希、撤销旧会话；本机忽略提交的账号记录、部署env和Jenkins独立Secret file同步完成。未改动开发账号、业务数据或DevPilot资源，没有重新构建或发布镜像。

验证：正式本机诊断入口新密码登录及工作台访问成功，旧密码和旧会话返回401；私有记录权限600。维护结束后服务恢复就绪。本机局域网IP已变为192.168.1.42，网关原宿主绑定仍为192.168.1.88，原地址从本机连接超时；是否更新绑定和证书已向用户询问，本次尚未改动访问地址。


## 2026-11-03：用户确认更新局域网地址与服务器证书

用户确认将正式地址由192.168.1.88更新为192.168.1.42，端口仍为18443。使用原根CA和原服务器私钥重签包含当前IP的397天服务器证书，未改变系统信任设置；仅原子替换TLS卷中的公开server.crt。持有统一发布锁，仅重建gateway，API及PG容器ID前后相同。配置版本更新为production-0002，本机部署env、账号记录、独立Jenkins Secret file与操作文档同步。

验证：Mac从新地址严格校验CA链及IP SAN后，HTTPS存活、就绪、账号登录、工作台、既有验收原件下载及SHA256核对、退出全部成功；网关宿主绑定已改为192.168.1.42:18443。沿用原CA，已信任它的客户端只需更新连接地址。未重新构建镜像或触发Jenkins，DevPilot任务仍为#45 SUCCESS。配置维护结果单独保存在发布状态卷current-configuration.json及configuration-history目录，保留原current.json中的构建#2发布快照。


## 2026-11-03：用户授权完成当前Mac的CA信任

用户要求直接完成桌面连接所需证书配置。核对本项目根CA的SHA256指纹后，将公开ca.crt导入当前用户login.keychain-db，并设置SSL用途的trustRoot；未导入私钥，未修改其他设备或系统级根证书库。

验证：导入前，服务证书经本机钥匙串校验返回CSSMERR_TP_NOT_TRUSTED；导入后，security通过默认钥匙串校验本地服务证书及真实HTTPS地址均成功。系统curl在未指定CA文件、未关闭证书校验的情况下，访问https://192.168.1.42:18443/health返回alive。当前未运行桌面客户端，下一次启动会读取新的系统信任；本次未将系统HTTPS验证表述为桌面UI登录验收。


## 2026-11-03：核验共享Jenkins实际网页登录

用户反馈登录凭据错误后，核对本机600私有凭据记录与旧说明一致；Basic whoAmI认证成功，Jenkins本地安全域密码校验和authenticate2均通过。随后在ego-browser中打开http://127.0.0.1:8080/login，通过实际用户名／密码表单登录成功，工作台显示DevPilot及procure-reconcile任务。未复现用户浏览器的登录失败，因此未重置账号、修改安全配置或重启共享Jenkins；保留已登录浏览器页面供用户继续操作。本次不在执行日志记录密码。


## 2026-11-06：按真实用途统一后端类名后缀

用户要求按QO、DTO、VO等后缀表达类的实际职责，并在后续开发持续遵守。统一查询模型使用QO，写命令输入和内部传输使用DTO，接口展示输出使用VO，数据库映射使用PO。已将SupplierData/CreateSupplierInput/UpdateSupplierInput调整为SupplierDTO/CreateSupplierDTO/UpdateSupplierDTO，认证及文件返回模型使用LoginVO、SessionVO、SystemVO、FileMetadataVO等名称，持久化对象使用SupplierPO、AdministratorPO、StoredFilePO等名称。数据类、导入、注解、测试、Alembic环境入口和部署内嵌Python引用同步更新，基础设施采用DatabaseManager、DockerRunner、ReleaseController等职责名称。

AGENTS.md保存后续命名要求，后端接入指南和server/README同步示例及公共类名称。真实路由重新导出OpenAPI，增加模型后缀、存档契约一致性和部署内嵌导入回归检查，测试镜像包含契约文件以支持相同验证。

验证使用uv锁定环境和独立procure_test PG。全套481项测试实际执行，480项通过，1项失败。唯一失败为原有供应商模型尚无对应迁移，元数据检测报告待新增suppliers表。重构前已保存包含该表的ORM元数据，重构后六张表的DDL和索引逐项对比相同。OpenAPI的路径和请求/响应字段在归一化类名并计入新增中文模型说明后与重构前一致。Ruff对其余已完成文件全部通过，完整检查仍报告用户供应商业务文件原有的未完成create_supplier函数签名。前述两项作为现有手写进度记录。测试结束后将独立测试PG恢复为原来的停止状态。


## 2026-11-06：按用户约定统一数据库映射为DO

用户进一步明确数据库映射使用DO（Data Object）后缀。将上一条记录中采用的BasePO、AdministratorPO、AuthSessionPO、CommandRecordPO、AuditEventPO、StoredFilePO、SupplierPO全部调整为对应DO名称。导入、类型注解、Alembic环境入口、部署内嵌Python、测试及当前接入文档同步更新，AGENTS.md固定QO/DTO/VO/DO用途约定，并新增实际ORM注册类的DO后缀回归检查。

DO调整后的整套后端验证实际执行482项，481项通过，1项仍为供应商模型缺少配套迁移导致的原有元数据差异，零跳过。六张表DDL和索引比对通过，OpenAPI存档与实际路由一致，其余已完成文件的Ruff检查通过。供应商create_supplier签名仍处于用户手写进度中。测试PG已恢复停止状态。


## 2026-11-13：衔接用户完成的供应商手写业务

用户完成供应商新增、修改、详情和列表函数，并明确允许助手仅修正两处错误。移除覆盖SQLAlchemy查询函数的标准库select导入，将更新时间表达式修正为datetime.now(UTC)。业务入口使用用户已有list_supplier函数名。

新增0004_suppliers迁移，建立与SupplierDO一致的字段、默认值和检查约束。增加SupplierListQO、SupplierVO、SupplierListVO及app/suppliers.py HTTP适配，注册四个认证接口。写入通过公共CommandExecutor执行，操作名为suppliers.create和suppliers.update，修改锁定supplier稳定来源并检查路径ID与DTO中的ID一致。查询模型校验分页范围，offset上界对齐PostgreSQL有符号64位整数。VO沿用原件接口的ISO时间字符串表示，新增结果、详情和幂等快照保持一致。就绪检查覆盖供应商表，OpenAPI与当前接入文档同步。

真实独立procure_test数据库中完整511项测试全部通过，零失败、零错误、零跳过，Ruff和git diff --check通过。新增验证覆盖完整提交清空联系信息、同名供应商、版本与审计前后快照、重放和指纹冲突、失败回滚、404/422/401边界、分页与超大偏移量、BIGINT版本上限、来源锁超时、并发修改以及维护期间停写。迁移测试实际回退和重新升级供应商表，验证既有五张表记录保留，原有全量元数据比对测试通过。测试结束后procure-test已恢复原来的停止状态。

本轮迁移仅在专用测试数据库实际执行，开发库联调需显式运行pnpm db:dev:up与pnpm db:migrate，再由用户在PyCharm启动后端。接续手写顺序建议为单位基础资料，再做物料与规格，后续落实已确认的单位换算。完整D09继续保留单位、物料、换算及客户端验收事项。


## 2026-11-13：用户完成供应商Swagger联调并要求提交

用户反馈当前供应商接口手动测试“没问题”，要求将全部现有修改推送GitHub并继续获取下一步手写代码。提交范围包含供应商业务、0004迁移、接口适配、QO/VO/DTO/DO命名衔接和配套测试、契约及文档。版本验证沿用本轮真实PG的511项全通过记录，并再次通过Ruff和差异检查。下一步手写单位基础资料，按DO、DTO及业务服务顺序推进。


## 2026-11-16 后端按已确认分层重构

用户确认采用 Controller、Service、Repository、Entity 和 Domain 分层。六张表的 DO 与 BaseDO 分别迁入 entity，每个 DTO、QO、VO 在 domain 对应子目录独立建文件，类名后缀与 snake_case 文件名对应。供应商、认证及原件访问拆分为 Controller、Service 类和 Repository 类，Repository 使用调用方的同一 Session。金额、数量、就绪检查和管理员初始化整理为带 Service 后缀的类。配置迁入 config，命令执行、事务上下文、指纹、锁、审计、存储、安全和维护能力迁入 common。

新增 persistence/model_registry.py 显式注册全部 DO，数据库统一入口与 Alembic 使用同一注册集合。同步应用入口、命令行、部署内嵌 Python 和所有项目调用方，清理旧实现及失效缓存目录。AGENTS.md、后端 README、业务接入指南和实施规划同步实际目录及阅读顺序，规划中的后续模块继续保留建议状态。

独立审查核对新旧六张表的 PostgreSQL DDL、索引和默认值，结果一致。手写指纹函数经 AST 比对一致。OpenAPI 路径、操作标识、状态码和请求响应字段比对一致，存档同步中文说明。新增十项架构回归检查覆盖独立文件、用途后缀、分层依赖、统一元数据及独立进程导入注册。

使用锁定 uv 环境及独立 procure_test PostgreSQL 完整执行 521 项后端测试，全部通过，零失败、零错误、零跳过。CI 脚本另执行 12 项测试及 8 项子测试，全部通过。uv lock --check --offline、Ruff 和 git diff --check 通过。运行镜像构建成功，在一次性容器中实测 Uvicorn 启动、HTTP 存活接口、OpenAPI 和六表模型注册。验证结束后专用测试 PG 恢复停止状态。后端测试输出包含一条第三方 TestClient 对 httpx 的弃用提示。


## 2026-11-16 创建单位业务手写空文件

用户要求助手先创建文件，由用户填写内容。已创建 entity/unit_do.py、domain/dto/unit_dto.py、domain/dto/create_unit_dto.py、domain/dto/update_unit_dto.py、repository/unit_repository.py 和 service/unit_service.py，逐项验证均为零字节。当前处于用户手写阶段，单位模块的模型注册、数据库迁移、HTTP 接口和完整测试接入待内容完成后衔接。


## 2026-11-17 修复单位模块配套、LAN访问与规划依赖

用户在项目审计后要求修复。沿用用户已修正的单位Service、DTO、DO和Repository，补齐UnitListQO、UnitVO、UnitListVO、四个认证HTTP接口、0005_units迁移、模型注册、就绪检查和测试清理。修正两个导入区空行问题，OpenAPI加入单位接口。修改仍经统一命令执行器保存命令与审计，unit来源锁、预期版本、路径ID与DTO一致性均有回归。独立开发数据库经目标检查后显式迁移至0005_units。

新增单位API和迁移测试，验证新增/修改/详情/列表、空页JSON数组、50字符边界、非法文本、认证退出、幂等与跨操作冲突、版本/审计、回滚、来源命名空间、并发和维护。单位迁移回退仅处理units，测试核对原六张表数据保留和数据库约束。全部integration先执行226项通过，随后完整后端585项全部通过，零失败、零错误、零跳过。部署控制器与CI编排另执行83项及8项子测试通过，前端类型检查及2项测试通过，Ruff、uv lock --check --offline和差异检查通过。测试环境仍有第三方TestClient对httpx的既有弃用提示。

本机en0地址由192.168.1.42变为192.168.1.100后，旧绑定失效。先用既有根CA重签包含当前IP和本机主机名的服务器证书，受控更新网关与独立Jenkins配置，验证登录、工作台和已保存验收原件的SHA256。随后采用PROCURE_LAN_BIND=0.0.0.0及PROCURE_SERVER_HOST=sunjialedeMacBook-Pro.local，配置版本production-20261117-02。Mac系统curl默认信任下访问主机名和当前IP备用入口均返回alive，Docker内经host.docker.internal:18443使用同CA和SNI验证通过。其他设备的名称解析、CA信任和安装包仍待实机验收。

发布配置新增可选PROCURE_SERVER_HOST，省略时兼容既有LAN_BIND。通配监听需提供有效证书主机名。候选发布探针在维护阶段同时验证内部gateway:443与宿主发布端口，端口映射或证书检查失败保持维护状态。部署使用既有受控任务生成备份、隔离恢复验证、单次迁移和认证冒烟，最终提交、构建和结果在Jenkins归档及发布状态卷保留。

规划更新为1.5执行版，修复D09依赖订单页面而D10又前置D09的验收环，拆分D08计算与PG往返、D07首包与解析验收、C01基础镜像与原生依赖验收，并补充D04文件/事件的后续节点及D05/D09/D22/C07/C08子项。提前样例、API可用性与三平台最小构建检查单列。58项父任务继续按6完成、22部分/待验、30待开发记录，保留全部已确认业务与一期四格式/三平台范围。桌面Markdown从仓库规划同步，业务实现继续由用户手写，基础设施和测试由助手衔接。版本表保存修复前基线与实时核验入口，避免文档提交SHA自指。


## 2026-11-19 准备物料与规格手写文件

按D09c接续单位后端，为用户创建MaterialDO、MaterialDTO、CreateMaterialDTO、UpdateMaterialDTO、MaterialRepository及MaterialService的六个空文件。代码在对话中提供，用户手写内容。示例采用名称必填、规格可选、两字段最多200字符的草稿默认值，一条物料资料保存名称和规格并使用独立ID。修改沿用完整资料提交，省略或传null清空规格，后续订单保存引用时的资料与版本快照。六份示例已在临时目录通过语法、导入、Ruff及内存业务校验，实际迁移、模型注册、API和真实PG测试在用户完成内容后衔接。

## 2026-12-14 采购全流程与隔离验收

用户改为委托直接实现业务和测试并推送 GitHub。保留已有手写资料和原始示例。功能提交 [eda6502](https://github.com/jaylansun/procure-reconcile/commit/eda6502f24a55d55282962ad5ec8eb4a1db8423b) 已进入 main，回读远端核对提交及目录树。详见[验收步骤](acceptance.md)和[计划状态](implementation-plan.md#当前执行状态与接续方式)。

### 本轮范围

- 基础资料补齐物料、规格与有方向的单位换算。采购订单支持草稿、生效、变更、分批收货、问题货处置、超收、按来源补交或减量、冲销重录。保留历史价格和物料快照。
- 对账与发票独立分配来源，按行解释差额，记录差异理由，确认后保存不可编辑快照。支持退货、迟到收货和登记历史漏单，在后续期间部分或全部使用调整。涉及不同覆盖价时，从最近的确认向前冲回，按实际核准金额分摊尾差。
- 原件摘要去重、Excel 和 PDF 读取、扫描页及图片 OCR、证据预览、人工复核、转草稿、模型适配与工作流恢复接入桌面。修复含电子页码的扫描页漏识别、隐藏列、公式缓存、相邻日期、重试复用旧候选和超过 500 行时部分导入等情况。
- 新增 0006 至 0008 迁移、备份及隔离恢复、版本诊断、维护门禁和发布核验。后端 OpenAPI 已同步。新增本机独立验收启动入口和客户端打包配置。

### 验收证据

- Mac 本地 Python 3.13、uv 锁检查和 Ruff 静态检查通过。专用 PostgreSQL 完整回归 677 通过，零跳过。一次高负载下跨进程锁测试等待超时，原样单独复测和整套复测均通过。运行结束停止 procure-test 数据库。
- 本机类型检查和前端构建通过，14 项界面与客户端逻辑测试通过。发布控制器与 CI 脚本另测 83 项及 8 个子测试，其中包括与后端套件重合的用例。
- 实际 React 构建通过浏览器测试桥转发至独立服务，录入演示资料、订单 DEMO-PO-1214、收货、Excel 原件和明细核对。OrbStack 在并行构建期间退出，重新启动后原核对保留，继续确认 DEMO-RC-1214 共 90 件、含税 900.00 元。该测试替换了 Tauri IPC，不能据此认定三端原生链路通过。
- 更新验收镜像后重新登录，核实库版本 0008_imports、任务关联、订单及账票列表、单据 JSON、CSV、原件下载、备份及退出。原件和初始样本逐字节一致，备份清单的 20 个条目逐项校验 SHA-256。独立数据与附件保留在 procure-acceptance 中。
- 模拟原件共八份，另有一份同版面 OCR 对照，详见[解析实测](parser-comparison.md)。真实模型请求 0 次，未配置供应商密钥，未报告真实模型效果、费用或人审用时。

### 客户端交付

- Rust 格式检查、编译检查和 4 项原生单测通过。Mac 两个平台和 Windows 工作流均使用同一版前端，执行正式构建。
- Intel Mac 本机构建 x86_64，交叉构建 Apple Silicon arm64。两份正式客户端均包含主机名 `sunjialedeMacBook-Pro.local` 和端口 18443，均验证架构、临时本地签名与 DMG 校验和。未进行 Apple 开发者签名或公证。
- [Windows desktop 第一次构建](https://github.com/jaylansun/procure-reconcile/actions/runs/49205795152) 运行在 Windows 执行器。类型、前端和原生测试、NSIS x64 安装包构建、上传均成功。下载 GitHub 归档后校验归档 SHA-256 与内部安装程序 SHA-256，结果一致。未使用正式代码签名。首次使用在连接设置中填写正式服务 HTTPS 地址。
- 三份安装程序与 SHA256.txt 放入服务 Mac 桌面验收目录的「正式客户端（需先发布服务）」子目录。模拟原件与演示截图单独存放。验收程序另有独立标识、配置和凭据空间，只连本机 18082。
- 未触发本次 Jenkins 正式发布。需要在目标系统安装，实测版本、证书信任、同一管理员的多设备会话、上传、下载、退出重开。生产迁移和恢复沿用[受控发布流程](deployment/jenkins.md)。

### 容器与本机原生复验

- 对 GitHub 回读的 eda6502 使用独立归档运行 Jenkins 同一份 `scripts/ci/check.sh`。Linux 隔离 PostgreSQL 后端 677 项全部通过，客户端类型检查、生产构建和 14 项测试通过。测试容器已清理。本机 JUnit 留在忽略提交的 `.local/ci-reports/eda6502/`。此处与本机回归覆盖相同用例，数量不重复累加。
- Intel Mac 上打开本轮独立验收 App，实测 18082 连接、管理员登录、工作台、确认快照、来源订单、复核记录与返回。原生下载得到的 Excel 已与演示原件逐字节核对，桌面导出的 CSV 和 JSON 已校验单号与确认内容。截图及导出文件放在桌面验收包的「演示记录」。新建和写入流程在浏览器测试桥上验证，原生验收以读取与导出为主。

<a id="fix-20261214"></a>
## 2026-12-14 验收问题修复与复验

### 退货冲销与扫描件

- QA-01 涉及 B06、B10 和 A02。由原退货事件、订单版本和审计命令定位两种单据各自的调整。原未覆盖量回到普通余额，原退货释放的漏单额度按笔恢复。未核销的负调整释放，已核销部分按原调整累计分摊金额补正，并关联原分配。后续再次退货按最近确认顺序及实际已扣金额计算，保留尾差。草稿占用或无法核实原命令时返回 409，事务回滚。
- QA-02 涉及 D01 和 D02。扫描页最下方十分之一区域的末行完整匹配页码且缺少有效数量时，保留文字和坐标，跳过该商品候选。保留同名带数量商品、正文和 Excel 行。
- 无需迁移或更新客户端。不会自动修改旧版本已经执行的错误冲销。若其他实例曾执行此类操作，应按退货事件核对调整记录，再决定是否追加更正。不得改写已确认快照。

### 后台验证

- uv 锁检查、Ruff 和本次变更的 Python 格式检查通过。专用 PostgreSQL 全套 698 项通过，零跳过，含 16 项退货冲销和 5 项页脚新用例。原独立验收脚本在修复前 13 项通过、11 项失败，修复后 24 项均通过。独立测试和仓库测试有重叠。
- 隔离 Docker 先用旧版确认 950.01 元账单和 920.00 元发票并退回 5 件。原库切换到修复版服务后冲销，原快照均未变，净调整各 0.00 元，后续正负候选均为空。改退 3 件后按来源核对，分别为 −28.50 和 −27.60 元。详见[手工复验步骤](acceptance.md)。
- Linux OCR 使用相同版面的一页 PDF，候选从 Bolt 和 Page 两行恢复为 Bolt 一行，数量 20，单位 pcs。页码文字及位置保留，原件下载与预览校验通过。
- 只更新 18082 验收 API。验收库没有旧版冲销产生的正调整，订单、收货、履约、确认和附件记录更新前后校验一致。重连后读取两张订单、900.00 元确认快照和已关联的原件。临时复验环境清理完毕，测试库已停止。未触发 Jenkins 正式发布，未操作桌面窗口。三端实机联调与真实模型评估仍待验证。
