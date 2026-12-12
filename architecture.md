# Sarika — System Architecture

## 1. ภาพรวม

Pipeline ใช้รูปแบบ **Orchestrated Workflow** โดยมี orchestrator กลางที่รู้ dependency ระหว่าง module และรันแบบ parallel เมื่อเป็นไปได้ แต่ละ module เป็น Python package ที่รันภายใน Docker container เดียวกัน ข้อมูลกลางใช้ระบบไฟล์ที่ mount เป็น volume

```
┌─────────────────────────────────────────────────────┐
│                   Orchestrator                      │
│   รู้ DAG, รัน wave ที่ parallel ได้พร้อมกัน,       │
│   ตรวจ completion ก่อนเริ่ม module ถัดไป           │
└───────────┬─────────────────────────────────────────┘
            │ เรียก run_fn ของแต่ละ module
     ┌──────┴──────┐
     │  LLM Cache  │  ← layer กลางที่ทุก module ที่เรียก LLM ต้องผ่าน
     └──────┬──────┘
            │
     ┌──────┴──────────────────────────┐
     │          Module Layer           │
     │  M1  M2  M3  M4  M5  M6 ...   │
     └─────────────────────────────────┘
```

---

## 2. DAG และ Execution Waves

```
Wave 1:  M1
Wave 2:  M2 ║ M3        (parallel หลัง M1 เสร็จ)
Wave 3:  M4
Wave 4:  M5             (batch)
Wave 5:  M6
Wave 6:  M7
Wave 7:  M8
Wave 8:  M9
```

Orchestrator อ่าน DAG → คำนวณ wave → รัน wave ทีละชุด → ภายใน wave เดียวกันรัน module แบบ concurrent

**Completion check**: ก่อนรัน module ใด orchestrator ตรวจว่า dependency module มี `{module_id}.done` marker ใน `outputs/` ครบหรือยัง ถ้าครบข้ามไปได้ (resume support)

---

## 3. Data Layout

```
/data/                        ← bind-mount จาก host
├── raw/                      ← ข้อมูลดิบ (Amazon Reviews, ABO, Icecat) — read-only
└── outputs/
    ├── m1/v{n}/              ← output ของแต่ละ run แยก version
    │   ├── users_train.json
    │   ├── users_val.json
    │   ├── users_test.json
    │   ├── items_in_scope.json
    │   ├── split_metadata.json
    │   └── m1.done           ← marker ว่า module เสร็จและผ่าน completion check
    ├── m2/v{n}/
    │   ├── fact_sheets/
    │   ├── fact_sheet_index.json
    │   ├── completeness_report.json
    │   └── m2.done
    ├── m3/v{n}/
    ├── m4/v{n}/
    ├── m5/v{n}/
    ├── m6/v{n}/
    ├── m7/v{n}/
    ├── m8/v{n}/
    └── m9/v{n}/

/cache/                       ← bind-mount แยก (ใช้ข้ามรัน)
└── llm/
    ├── {hash[:2]}/
    │   └── {hash}.json       ← cached LLM response
    └── stats.json            ← hit rate, token saved
```

**Version**: ทุก module เขียนลง `v{n}/` โดย n = integer เพิ่มอัตโนมัติ — ไม่เขียนทับ output เดิม `run_config.json` ใน root ระบุว่า run นี้ใช้ version ไหนของแต่ละ module

---

## 4. LLM Cache Layer

เป้าหมาย: ป้องกัน LLM call ซ้ำโดยไม่จำเป็น ทุก module ที่เรียก LLM ต้องผ่าน cache เสมอ ห้ามเรียก LLM API ตรง ๆ

### Cache Key
```
key = SHA256(model_id + "|" + system_prompt + "|" + user_prompt)
```

### Cache Entry Schema
```json
{
  "key": "abc123...",
  "model": "claude-opus-4-7",
  "system_prompt": "...",
  "user_prompt": "...",
  "response": "...",
  "input_tokens": 1200,
  "output_tokens": 340,
  "cached_at": "2026-12-12T10:00:00Z"
}
```

### พฤติกรรม
- **Cache hit**: คืน `response` ทันที ไม่เรียก API
- **Cache miss**: เรียก API → เขียน cache → คืน response
- Cache เป็น **append-only** — ไม่มีการลบหรือแก้ไข entry เดิม
- Cache อยู่นอก `outputs/` และ นอก git เพื่อใช้ข้ามรัน

### ตำแหน่งใน codebase
```
src/common/llm_cache.py     ← CachedLLMClient class
src/common/llm_client.py    ← interface กับ Anthropic API
```

ทุก module import `CachedLLMClient` เท่านั้น — ไม่ import Anthropic SDK โดยตรง

---

## 5. M5 Batch Design

M5 สร้างบทสนทนาจำนวนมาก (10,000–15,000) การรัน scenario ทีละอันจะช้าและ error-prone จึงใช้ **batch + checkpoint** pattern

### Flow
```
อ่าน scenarios จาก M4 output
    ↓
กรอง scenarios ที่มี dialogue ใน output แล้ว (resume)
    ↓
แบ่งเป็น batch ขนาด N (เริ่มที่ N=50)
    ↓
สำหรับแต่ละ batch:
    สร้าง prompt ทุก scenario ในรอบนั้น
    เรียก LLM ผ่าน CachedLLMClient (ทีละ call, ไม่ใช่ async ในรอบแรก)
    เขียน output ทีละ scenario ทันทีที่ได้ (ไม่รอครบ batch)
    บันทึก checkpoint ว่า scenario ไหนเสร็จแล้ว
    ↓
สร้าง batch_summary.json (จำนวนสำเร็จ, ล้มเหลว, skip)
```

### Checkpoint File
```
outputs/m5/v{n}/
├── dialogues/
│   ├── SCN_001.json
│   └── SCN_002.json
├── checkpoint.json          ← {scenario_id: "done" | "failed"}
└── batch_summary.json
```

ถ้า process crash กลางทาง รันใหม่จะ skip scenario ที่มีใน checkpoint แล้ว

### ขนาด Batch
- Batch ใหญ่ขึ้น = overhead ต่อ scenario ต่ำลง แต่ recovery เมื่อ crash แย่ลง
- เริ่มที่ N=50 ปรับได้ผ่าน config โดยไม่แก้โค้ด

---

## 6. Source Code Layout

```
src/
├── common/
│   ├── llm_cache.py         ← CachedLLMClient
│   ├── llm_client.py        ← Anthropic API wrapper
│   ├── io_utils.py          ← load/save JSON, path helpers
│   ├── config.py            ← อ่าน run_config.json + env vars
│   └── seed.py              ← global seed management
├── m1_ingestion/
│   ├── __init__.py
│   ├── run.py               ← entry point: python -m src.m1_ingestion.run
│   ├── filter.py            ← kcore, verified_purchase filter
│   └── validate.py          ← completion checklist
├── m2_factsheet/
├── m3_persona/
├── m4_scenario/
├── m5_dialogue/
│   ├── __init__.py
│   ├── run.py               ← entry point
│   ├── batch.py             ← batch + checkpoint logic
│   ├── prompt.py            ← prompt builder สำหรับแต่ละ scenario
│   └── validate.py
├── m6_quality/
├── m7_simulator/
├── m8_training/
├── m9_eval/
└── orchestrator/
    ├── dag.py               ← MODULES list + execution_waves()
    └── runner.py            ← รัน pipeline ตาม DAG
```

---

## 7. Run Config

ทุกรันอ่าน `run_config.json` ที่ระบุ:
```json
{
  "run_id": "run_001",
  "seed": 42,
  "modules": {
    "M1": {"version": 1, "k_core": 5},
    "M3": {"version": 1, "layer2_model": "claude-opus-4-7"},
    "M5": {"version": 1, "batch_size": 50, "generator_model": "claude-opus-4-7"},
    "M6": {"version": 1, "judge_model": "claude-sonnet-4-6"}
  },
  "data_paths": {
    "raw": "/data/raw",
    "outputs": "/data/outputs",
    "cache": "/cache/llm"
  }
}
```

การเปลี่ยน parameter = เปลี่ยน config → รัน → output ไปใน version ใหม่ โดยไม่แก้โค้ด

---

## 8. Interfaces ระหว่าง Module

แต่ละ module export function เดียวสำหรับ orchestrator:

```python
def run(config: RunConfig, inputs: ModuleInputs) -> ModuleOutputs:
    ...
```

- **inputs**: path ไปยัง output ของ module ก่อนหน้า (อ่านจาก config)
- **outputs**: path ที่จะเขียน output ของ module นี้
- **ไม่มี global state** ระหว่าง module — ทุกอย่างผ่าน file

---

## 9. สิ่งที่ยังไม่ตัดสินใจ

| ประเด็น | ตัวเลือก | เมื่อต้องตัดสินใจ |
|---|---|---|
| Concurrency ใน M5 | Sequential / async / threading | เมื่อ implement M5 |
| M6 judge model | claude-sonnet-4-6 / claude-haiku-4-5 | เมื่อ implement M6 |
| M8 training framework | ขึ้นกับ GPU access | เมื่อถึง M8 |
| Orchestrator trigger | manual CLI / cron | เมื่อ pipeline ใช้จริง |
