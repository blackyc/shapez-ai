# Shapez AI: Autonomous Cognitive Factory Builder & Orchestrator

[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](https://opensource.org/licenses/Apache-2.0)
[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![Protocol](https://img.shields.io/badge/Protocol-WebSocket_RPC-purple.svg)]()
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20Steam%20%7C%20Portable-success.svg)]()
[![Author](https://img.shields.io/badge/Architect-QXIK__mIJ-indigo.svg)]()

> **Shapez AI** — автономная когнитивная система проектирования, оптимизации и самовосстановления производственных линий для игры **Shapez**. Объединяет внутриигровой JavaScript-мод с интерактивным HUD, высокопроизводительное Python-ядро с детерминированным A*-маршрутизатором, модуль отказоустойчивости Production Watchdog и сервер Model Context Protocol (MCP).

---

## Fork notes / 本仓库改动

本仓库 fork 自 [`QXIKmIJ/shapez-ai`](https://github.com/QXIKmIJ/shapez-ai)（Apache-2.0，原作者 QXIK_mIJ）。
以下内容为本 fork 新增或改动，上游代码与许可保持不变：

- **界面汉化**：游戏内 HUD、编排器提示、监控面板、LLM 提示词全部中文化（`feat(i18n)`）。
- **设计知识库**（新增）：`knowledge/` — 设计元数据 + 可执行布局 + 校验/预览/部署工具，见
  [`knowledge/README.md`](knowledge/README.md) 与 [`docs/shapez_design_knowledge_architecture.md`](docs/shapez_design_knowledge_architecture.md)。
- **工具链**（新增）：`tools/` — `validate_knowledge.py` / `render_layout.py` / `apply_design.py` /
  `build_index.py` / `new_design.py` / `blueprint_store.py` / `dump_building_catalog.py`，
  以及单元测试 `python -m unittest discover -s tools/tests`。
- **社区模组**（新增）：`mods/` — 本项目验证时使用的模组集合与安装说明（`mods/README.md`、`mods/SOURCES.md`）。
- **策略包**（新增）：`knowledge/strategies/` — 速度激进 / 空间分布 / 传递效率三种可移植 JSON。
- **Agent 规范**：`docs/shapez_ai_agent_playbook.md`。
- **安全性**：移除"拥挤时清空全图"的破坏性兜底；写入类 RPC 在暂停状态下默认拒绝；
  知识库部署增加状态/版本/解锁/升级门禁。

> 目录结构在原有基础上新增 `knowledge/`、`tools/`、`docs/`；原有 `shapez-ai/mod`、`shapez-ai/python`
> 仍是运行时主体。

- **生产引擎（本 fork 重写）**：`shapez-ai/python/planner/`
  - `shape_analyzer`：目标形状分诊为 `raw / cut / chain / paint / mix_and_paint / cut_and_paint / assemble`。
    `chain` 支持多段「切割 → 旋转 → 切割」（如第 6 关 `Cu------`）；`assemble` 把多象限/多层目标
    拆成单象限原子并给出堆叠顺序（第 11 关 `CgScScCg` = 4 原子 / 3 次堆叠，第 12 关 = 8 原子 / 7 次堆叠）。
  - `router`：A* 布线 + 全部 16 个 Hub 收货口 + 并行产线 `plan_parallel_lines`（每格矿脉一台矿工、
    各自独立产线与 Hub 口）。隧道配对（sender `variant=0` / receiver 同朝向 `variant=1`）、
    分割/合流器（`plan_fanout`、`plan_splitter`/`plan_merger`，侧向带朝向已实机标定）、
    建筑占地 `footprint_tiles`（四朝向实测）。
  - `route_validator`：把计划当有向图静态校验——死路皮带、来向不符、机器输出无人接收、
    占地重叠、压 Hub、未配对隧道——在 preflight 之前拦住"能放但会堵死"的线。
  - `design_selector`：知识库设计优先，输入 GameState + 目标 + 解锁 + 升级 + 障碍，
    返回候选与**不匹配原因**（输出形状不符、缺建筑、矿工未落在矿点、落点冲突），无合适设计才回退程序化生成。
  - `blueprints`：线路建成后自动归档为可复用蓝图（`knowledge/blueprints/lines/`）。
  - `upgrades`：升级目标与关卡目标并列驱动——关卡目标暂时造不出来时，自动为最便宜的、本图矿脉可
    供的升级持续供料（Hub 存储是累加的，升级只看存储量）。
- **Watchdog 修复必须是「重放同一配方」**：产线注册时保存 plan recipe（含每条车道、染料对、链、
  堆叠顺序），修复时重放该配方而不是降级成「矿工→Hub」，并按机器节拍估算首件出厂时间，
  避免健康产线被误判卡住后反复重建。
- **设计图录工具**（新增）：`tools/ingest_inbox.py` — 把 `knowledge/inbox/*.json`（截图布局的
  尺寸/部件/说明）合并校验为 `knowledge/design_catalog.json` + `design_catalog.md`，
  测试 `python -m unittest tools.tests.test_ingest_inbox`。

## 快速上手 / How to use

```powershell
# 1) 安装游戏内桥接 mod（会写入 shapez 安装目录，需关闭游戏）
.\install_mod.ps1                       # 或双击 install_mod.bat

# 2) 启动编排器（默认 ws/http 8765，游戏内 mod 会自动重连）
cd shapez-ai\python; python main.py --port 8765

# 3) 打开游戏并进入存档，HUD 会显示 "SHAPEZ AI N-0.3.0"
#    暂停/恢复：HUD 按钮，或
curl -X POST http://127.0.0.1:8765/api/pause -d '{"paused": false}' -H 'Content-Type: application/json'
```

关键 HTTP 接口（`http://127.0.0.1:8765`）：`/api/session`、`/api/current_state`、
`/api/pause`、`/api/plan`、`/api/history`、`/api/monitor`、`/api/upgrades`，
以及通用 RPC `POST /api/rpc {"action": ..., "params": {...}, "timeout": 15}`。

测试：

```powershell
cd shapez-ai\python; python -m unittest discover -s tests -t .   # 编排器/规划器
python -m unittest discover -s tools\tests                        # 知识库工具
```

---

## Ключевые возможности

- **Автономный замкнутый цикл (Closed-Loop Autonomous Cycle):**
  $$\text{Планирование} \longrightarrow \text{Строительство} \longrightarrow \text{Проверка} \longrightarrow \text{Мониторинг} \longrightarrow \text{Диагностика} \longrightarrow \text{Исправление}$$
  Система непрерывно контролирует фактический приток целевых фигур в Хаб с учетом расчетной задержки транспортировки. При фиксации заторов, обрывов или снижения темпа производства автоматически выполняется диагностика и локальная перепрокладка проблемного участка.

- **Манхэттенская архитектура трассировки (Smart Manhattan Routing):**
  - Детерминированный A*-маршрутизатор с динамическими штрафами за повороты для формирования структурированных параллельных конвейерных шин.
  - Полноценная **4-сторонняя ориентация (`0°`, `90°`, `180°`, `270°`)** для всего технологического оборудования (`Cutter`, `Painter`, `Rotater`, `Trash`).
  - **Автоматическая inline-вставка ротаторов:** расчет требуемой пространственной ориентации полуформ (`default` — 90° CW, `rotate180` — 180°, `ccw` — 270° CCW) с автоматической врезкой ротатора в транспортную магистраль.
  - Поддержка многостадийных производственных комплексов: распил, колоризация, смешивание красителей (Mixer) и подача в целевые слоты Хаба.

- **Внутриигровой мост и интерфейс (In-Game Mod & Bridge):**
  - Мод `shapez-ai-bridge.js` подключается к игре через нативную архитектуру перехвата событий Shapez.
  - Двусторонний WebSocket RPC протокол (`ws://127.0.0.1:8765`) с поддержкой крупномасштабных срезов карты (буфер до 128 МБ).
  - Интерактивный перемещаемый HUD: отображает текущий статус агента, уровень, спецификацию целевой фигуры, производительность и расчетную траекторию действий.
  - Поддержка мгновенной приостановки работы (`Pause AI`), инспекции мира и ручной корректировки.

- **Подсистема мониторинга и самовосстановления (Production Watchdog):**
  - Непрерывный аудит темпа поставок и пропускной способности линий в реальном времени.
  - Автоматическое восстановление случайно удаленных компонентов за доли секунды.
  - Идентификация узких мест, некорректных компонентов и задержек с последующим автоматическим вызовом процедур самолечения.

- **Интеграция с Model Context Protocol (MCP):**
  - Модуль `mcp_server.py` предоставляет стандартный набор инструментов (`get_game_state`, `plan_and_build`, `inspect_tile`, `eval_code`) для прямого взаимодействия с Google Antigravity, Cursor, Claude Desktop или локальными большими языковыми моделями.

---

## Архитектура системы

```mermaid
flowchart TD
    subgraph Game ["Shapez Client (Steam / Portable / Web)"]
        G_ENGINE["Game Engine & Systems"]
        G_MOD["Shapez AI Bridge Mod (shapez-ai-bridge.js)"]
        G_HUD["Draggable In-Game HUD"]
        G_ENGINE <--> G_MOD
        G_MOD <--> G_HUD
    end

    subgraph Orchestrator ["Python AI Core (Port 8765)"]
        WS_SRV["WebSocket RPC Server (ws_server.py)"]
        WATCHDOG["Production Watchdog (watchdog.py)"]
        ROUTER["A* Manhattan Router (router.py)"]
        ANALYZER["Shape Analyzer & Transformer (shape_analyzer.py)"]
        SESSION["Session & History Manager (SQLite)"]
        MCP["MCP Server (mcp_server.py)"]

        WS_SRV <--> WATCHDOG
        WS_SRV <--> ROUTER
        ROUTER <--> ANALYZER
        WATCHDOG <--> SESSION
        MCP <--> WS_SRV
    end

    subgraph AI_Engines ["AI & LLM Integration"]
        LOCAL_LLM["Local LLM (llama-server / Qwen3.5)"]
        TACTICAL["Deterministic Tactical Planner (Fallback)"]
        EXT_AGENT["Antigravity / Cursor / Claude via MCP"]
    end

    G_MOD <== "WebSocket RPC (ws://127.0.0.1:8765)" ==> WS_SRV
    WS_SRV <--> LOCAL_LLM
    WS_SRV <--> TACTICAL
    MCP <--> EXT_AGENT
```

---

## Развертывание и запуск на новом компьютере

Система подготовлена для быстрого автономного развертывания на любом рабочем месте:

### 1. Клонирование репозитория

```bash
git clone https://github.com/blackyc/shapez-ai.git
cd shapez-ai
```

### 2. Установка зависимостей Python

Требуется интерпретатор Python версии 3.10 или выше:

```bash
pip install -r requirements.txt
```

### 3. Установка игрового мода

Выполните скрипт инсталляции:
- **Командная строка Windows:** Запустите `install_mod.bat`
- **PowerShell:** `.\install_mod.ps1`

Скрипт выполнит копирование файла `shapez-ai-bridge.js` в системный каталог модов игры:
`%APPDATA%\shapez.io\mods\shapez-ai-bridge.js`.

> [!NOTE]
> Мод совместим со всеми официальными изданиями Shapez: Steam, itch.io, а также с автономными портативными сборками.

### 4. Запуск управляющего ядра

- Запустите `start_shapez_ai.bat` (или `.\start_shapez_ai.ps1`).
- Оркестратор инициирует WebSocket RPC сервер на порту 8765 и перейдет в режим ожидания подключения клиента игры.
- При наличии запущенного сервиса `llama-server` подключается нейросетевой модуль рассуждений. При его отсутствии оркестратор работает на базе встроенного детерминированного алгоритмического ядра.

### 5. Запуск игры

Запустите исполняемый файл Shapez (через клиент Steam или локальный `shapez.exe`).
В интерфейсе игры появится оверлей `Shapez AI: Connected`, после чего управляющий контур приступит к анализу топологии карты и строительству производства.

---

## Конфигурация Model Context Protocol (MCP)

Shapez AI содержит встроенный MCP-сервер `shapez-ai/python/mcp_server.py`. Для подключения к внешним средам разработки и ассистентам внесите следующую конфигурацию в файл `mcp_config.json`:

```json
{
  "mcpServers": {
    "shapez-ai": {
      "command": "python",
      "args": [
        "c:/path/to/shapez-ai/shapez-ai/python/mcp_server.py"
      ]
    }
  }
}
```

### Доступные MCP-инструменты:
- `get_game_state` — Получение полного структурного среза игрового мира, прогресса уровня и координат объектов.
- `plan_and_build` — Расчет и синхронное возведение производственной линии целевой фигуры.
- `inspect_tile` — Инспекция отдельной клетки координатной сетки (здание, поворот, параметры ресурса).
- `eval_code` — Выполнение инструкций в контексте запущенного игрового процесса.
- `search_designs` — Поиск локальных структурированных проектов (категория / здание / статус / габарит / текст).
- `get_design` — Метаданные + `layout.json` + источник и статус проверки.
- `validate_design` — Статическая проверка схемы, границ, пересечений, пар туннелей и портов.
- `render_design` — SVG-превью раскладки.
- `apply_design` — Раскладка → сущности → preflight → атомарная партия → проверка (с гейтами deploy-policy).

---

## Структура репозитория

```
shapez-ai/
├── shapez-ai/
│   ├── mod/
│   │   └── shapez-ai-bridge.js       # Внутриигровой JavaScript-мод и оверлей управления
│   ├── python/
│   │   ├── bridge/
│   │   │   ├── protocol.py           # Модели структур данных и протокола обмена
│   │   │   └── ws_server.py          # WebSocket RPC сервер с поддержкой буфера до 128 МБ
│   │   ├── llm/
│   │   │   ├── client.py             # HTTP-клиент локальных и облачных нейросетевых моделей
│   │   │   └── prompts.py            # Инженерные спецификации и системные промпты
│   │   ├── mods/
│   │   │   └── mod_registry.py       # Реестр и спецификации совместимости сторонних модов
│   │   ├── planner/
│   │   │   ├── router.py             # Детерминированный A* маршрутизатор с 4-сторонней ориентацией
│   │   │   └── shape_analyzer.py     # Анализатор и декомпозитор геометрических кодов фигур
│   │   ├── supervisor/
│   │   │   ├── tools.py              # Исполнитель команд и служебных процедур
│   │   │   └── watchdog.py           # Подсистема контроля целостности и самовосстановления
│   │   ├── tests/                    # Набор модульных и интеграционных тестов
│   │   ├── main.py                   # Главный автономный цикл оркестратора
│   │   └── mcp_server.py             # Сервер интеграции по протоколу MCP
│   └── tests/
├── install_mod.bat                   # Пакетный установщик мода в %APPDATA%\shapez.io\mods
├── install_mod.ps1                   # PowerShell-скрипт установки мода
├── start_shapez_ai.bat               # Скрипт инициализации оркестратора с проверкой зависимостей
├── start_shapez_ai.ps1               # PowerShell-скрипт запуска оркестратора
├── requirements.txt                  # Спецификация зависимостей Python (aiohttp, pydantic, mcp)
├── README.md                         # Техническая документация проекта
├── NOTICE                            # Уведомление об авторстве и патентной защите
├── LICENSE                           # Текст лицензии Apache License 2.0
└── .gitignore                        # Правила исключения временных файлов и бинарных данных
```

---

## Лицензирование и авторские права

- **Автор и Главный Архитектор:** **QXIK_mIJ**
- **Лицензия:** [Apache License 2.0](LICENSE)

```
Copyright 2026 QXIK_mIJ

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0
```

> **Sovereign Attribution & Patent Protection:**
> Все архитектурные решения, алгоритмы трассировки, структуры когнитивного мониторинга и исходный код защищены патентом автора **QXIK_mIJ**. Любое частичное или полное использование в сторонних продуктах требует обязательного сохранения файлов `LICENSE` и `NOTICE` с сохранением исходного авторства.
