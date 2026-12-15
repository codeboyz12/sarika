# M3 — Tasks

อ้างอิง: `requirement/M3/design.md`
กติกา: 1 task = 1 branch = 1 PR, **≤ 2 ไฟล์, ≤ 300 บรรทัด (+/−)** ทำตามลำดับ และทุก task ต้องผ่าน test เดิมทั้งหมด
ห้ามเรียก API จริงใน test (ใช้ client ปลอม) ยกเว้น T11–T12

```bash
docker run --rm -v "$PWD/src:/app/src" sarika python -m pytest src/tests -q
```

---

## T00 — Dependency
- **ไฟล์**: `requirements.txt`
- **ขอบเขต**: pin `anthropic` และ dependency ย่อยของมัน (D9)
- **ทดสอบ**: build image ได้; `import anthropic` ได้; test เดิมผ่าน

## T00b — Scaffold + config
- **ไฟล์**: `src/m3_persona/__init__.py`, `run_config.json`
- **ขอบเขต**: package ว่าง และ block `M3` ตาม design §3 โดยใส่ `llm_model` ตามที่ผู้ใช้เลือก (D4)
- **ทดสอบ**: `load_config(...).module("M3")` ได้ค่าครบ; M1 และ M2 ยัง skip เพราะมี `.done`

## T01 — `common/llm_client.py`
- **ไฟล์**: `src/common/llm_client.py`, `src/tests/test_llm_client.py`
- **ขอบเขต**:
  - `LLMClient.complete(model, system, user, params) -> LLMResult(text, input_tokens, output_tokens, cache_read_tokens)` รองรับ structured output และ effort
  - backend `anthropic` (SDK) และ `openai_compatible` (HTTP ด้วย standard library) เลือกจาก `llm_provider` (D13, **เปิด issue**)
- **ทดสอบ** (SDK และ HTTP ปลอม):
  - ส่งพารามิเตอร์ครบทั้งสอง backend
  - ผลของทั้งสอง backend อยู่ในรูป `LLMResult` เดียวกัน
  - `stop_reason` เป็น refusal หรือ max_tokens → error ที่ชัดเจน
  - ไม่มี key → error ที่บอกวิธีตั้ง

## T02 — `common/llm_cache.py`
- **ไฟล์**: `src/common/llm_cache.py`, `src/tests/test_llm_cache.py`
- **ขอบเขต**:
  - `CachedLLMClient` ตาม architecture §4 และ key ที่รวม `params` (D10, **เปิด issue**)
  - เขียน entry แบบ atomic, append-only และปลอดภัยเมื่อหลาย thread เขียนพร้อมกัน
  - เก็บ `stats.json`
- **ทดสอบ**:
  - hit → ไม่เรียก client
  - เปลี่ยน params → miss
  - entry เดิมไม่ถูกแก้
  - 8 thread เขียนพร้อมกันได้ไฟล์ครบ

## T03 — `target.py`
- **ไฟล์**: `src/m3_persona/target.py`, `src/tests/test_m3_target.py`
- **ขอบเขต**: `choose_target(purchases, price_index) -> purchase | None`, `build_layer1(user, target, sheet) -> dict`
- **ทดสอบ**:
  - เลือกตัวล่าสุดที่มีราคา และข้ามตัวที่ไม่มีราคา
  - เวลาเท่ากัน → เรียงด้วย `review_id`
  - ไม่มีราคาเลย → None
  - `purchase_count` และ `categories_purchased` ถูก
  - ราคาและ `price_field_id` ตรงกับ fact sheet

## T04 — โหลด Twin-2K-500 + `twin.py`
- **ไฟล์**: `src/m3_persona/twin.py`, `src/tests/test_m3_twin.py`
- **ขอบเขต**:
  - โหลด `wave1_3_response.csv` ลง `{raw}/twin2k500/` (ไม่อยู่ใน git)
  - ตรวจชื่อคอลัมน์จริงของ QID31, QID25, QID26, QID239 และข้อที่ต้องกลับคะแนน
  - `load_twin(path) -> [TwinRespondent(pid, tightwad, extraversion, nfc, maximization)]` ตัดผู้ตอบที่ข้อมูลไม่ครบ
- **ทดสอบ**: CSV จำลองคำนวณคะแนนถูกรวมข้อ reverse และแถวที่ไม่ครบถูกตัด
- **PR ต้องรายงาน**: จำนวนผู้ตอบที่ใช้ได้ และสัดส่วนของแต่ละ trait ตาม rule (ให้ผู้ใช้อนุมัติ rule ของ D3)

## T05 — `layer3.py`
- **ไฟล์**: `src/m3_persona/layer3.py`, `src/tests/test_m3_layer3.py`
- **ขอบเขต**: `to_traits(respondent, ranges, rng) -> dict`, `build_layer3(user_id, twin, config) -> dict`, `assign_budget(user_ids, ratio, seed, split) -> {user_id: condition}`
- **ทดสอบ**:
  - ขอบของ rule แต่ละ trait (4/5, 7/8, 2.5, 3.5)
  - walk-away อยู่ในช่วง
  - seed เดิมได้ผลเดิม และไม่ขึ้นกับลำดับ input
  - budget ตรง quota 30/40/30 (±1)
  - ทุก field มี `distribution_source`

## T06 — `layer2.py`
- **ไฟล์**: `src/m3_persona/layer2.py`, `src/tests/test_m3_layer2.py`
- **ขอบเขต**: `select_reviews(purchases, target, max_chars)`, `build_prompt(reviews, titles) -> (system, user, params)`, `parse_layer2(text, reviews) -> (layer2, stats)` และค่าคงที่ `FIELD_DEFINITIONS` ซึ่ง prompt กับ annotator ใช้ร่วมกัน
- **ทดสอบ**:
  - **รีวิว target ไม่อยู่ใน prompt**
  - ตัดรีวิวเก่าทั้งชิ้นเมื่อเกินความยาว
  - quote ปลอม หรือ `review_id` ที่ไม่ได้ส่ง → ถูกตัด และถ้า field ไม่เหลือหลักฐาน → null/low
  - quote ที่ต่างแค่ช่องว่างหรือตัวพิมพ์ → ผ่าน
  - JSON เสีย → error

## T07 — `b1.py`
- **ไฟล์**: `src/m3_persona/b1.py`, `src/tests/test_m3_b1.py`
- **ขอบเขต**: `build_b1_prompt(category, target_title, price)`, `parse_b1(text) -> dict`
- **ทดสอบ**:
  - prompt ไม่มีรีวิวหรือประวัติ (ตรวจว่าไม่มีคำจากรีวิวใน input)
  - schema ครบ 4 field และไม่มี evidence

## T08 — `report.py`
- **ไฟล์**: `src/m3_persona/report.py`, `src/tests/test_m3_report.py`
- **ขอบเขต**: `build_persona(...)`, `build_b1_persona(...)`, `build_index(...)`, `build_report(...)` รวมสถิติหลักฐาน, สัดส่วน trait เทียบ Twin, budget และ token/cost
- **ทดสอบ**: โครงตรง design §5, B1 ใช้ Layer 1/3/budget ชุดเดียวกับ grounded และตัวเลขใน report ถูก

## T09 — `validate.py`
- **ไฟล์**: `src/m3_persona/validate.py`, `src/tests/test_m3_validate.py`
- **ขอบเขต**: checklist ตาม design §6 + CLI
- **ทดสอบ**: แต่ละเกณฑ์มีกรณีผ่านและไม่ผ่าน เช่น quote ไม่อยู่ในรีวิว, target อยู่ใน input, budget ผิด quota, ไฟล์ B1 หาย หรือมี user ของ test

## T10 — `run.py`
- **ไฟล์**: `src/m3_persona/run.py`, `src/tests/test_m3_run.py`
- **ขอบเขต**:
  - ประกอบทุกส่วนด้วย thread pool → `v{n}.tmp/` → validate → `m3.done` → rename
  - `--limit N` สำหรับ pilot, `--dry-run` แสดงจำนวน call และ token โดยไม่เรียก API
- **ทดสอบ** (client ปลอม):
  - รันจบ
  - รันซ้ำไม่เรียก LLM ใหม่
  - validate ไม่ผ่าน → ไม่มี `v{n}/`
  - ไม่มีข้อมูลของ test split

## T10b — `pilot_eval.py`
- **ไฟล์**: `src/m3_persona/pilot_eval.py`, `src/tests/test_m3_pilot_eval.py`
- **ขอบเขต**:
  - อ่านผล pilot ของทุกโมเดล และ gold จาก annotator
  - คำนวณตัววัดทั้ง 5 ตัวตาม design §4.8
  - สร้างไฟล์สำหรับให้คะแนนค่าของ field แบบไม่รู้ว่าเป็นโมเดลไหน (สลับลำดับด้วย seed)
  - ตัดสินตามกติกาเลือก
- **ทดสอบ**: ตัวอย่างเล็กที่คำนวณมือได้ ทุกตัววัดถูก, ลำดับสลับไม่เปิดเผยชื่อโมเดล และกติกาเลือกครบทุกกรณี (open-weight ผ่าน, ไม่ผ่าน, ไม่มีใครผ่าน)

## T11 — Pilot เทียบโมเดล (API จริง)
- **ไฟล์**: ไม่มีการแก้โค้ด (ถ้าต้องแก้ prompt ให้เปิด PR แยก)
- **ต้องมีก่อน**: ชุด gold 40 คนจาก annotator และผู้ใช้อนุมัติเกณฑ์ใน design §4.8, D12 และงบประมาณ
- **ขอบเขต**:
  1. `--dry-run` เพื่อยืนยันจำนวน call
  2. รัน 100 คน (ชุดเดียวกับ `annotation.sample.pilot_sample`) × 3 โมเดล × 2 prompt
  3. ผู้ใช้ให้คะแนนค่าของ field แบบ blind
  4. `pilot_eval` คำนวณผล
- **รายงานให้ผู้ใช้**:
  - ตัววัดทุกตัวของทุกโมเดล
  - token และค่าใช้จ่ายจริงต่อ call และประมาณการรันเต็มใหม่
  - ตัวอย่างหลักฐานดีและแย่
- **ผู้ใช้ตัดสินใจ**: ยืนยันโมเดลตามกติกา แล้วตั้ง `llm_model` และ `llm_provider` ใน config (PR แยก)

## T12 — รันจริง
- **ไฟล์**: `CHANGELOG.md`
- **ขอบเขต**: รันเต็ม train + val → validate → สุ่มตรวจหมวดละ 10 คน
- **PR ต้องมี**:
  - จำนวนต่อ split และที่ตัดออก
  - สถิติหลักฐาน, สัดส่วน trait และ budget
  - token, ค่าใช้จ่าย, เวลา และ git commit
- **หลัง merge**: tag `m3-v1` และเขียน `reports/M3.md`

---

## ลำดับ
```
T00 → T00b → T01 → T02 → T03 → T04 → T05 → T06 → T07 → T08 → T09 → T10 → T10b → T11 → T12
```
T03–T07 ไม่ขึ้นต่อกัน สลับลำดับได้ แต่ต้องเสร็จก่อน T08

**ไม่ต้องใช้งบ API จนถึง T11** เพราะ T00–T10b ใช้ client ปลอมทั้งหมด จึงทำต่อได้ระหว่างรองบ

**annotator ใช้โค้ดของ T03 (target) และ T06 (เลือกรีวิว) จึงควรทำ T00b, T03, T06 ก่อน** เพื่อให้ annotator เห็นรีวิวชุดเดียวกับที่ LLM เห็น
