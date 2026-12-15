# Tool — Annotator: Tasks

อ้างอิง: `requirement/tools/annotator/design.md`
กติกาเหมือนโมดูลหลัก: 1 task = 1 branch = 1 PR, **≤ 2 ไฟล์, ≤ 300 บรรทัด** และใช้ prefix branch `tools/annotator-...`
**ต้องมีก่อน**: M3 T00b, T03 (target) และ T06 (`select_reviews`, `FIELD_DEFINITIONS`)

---

## A00 — Scaffold + config
- **ไฟล์**: `src/annotation/__init__.py`, `run_config.json`
- **ขอบเขต**: block `ANNOTATION` ดังนี้
  ```json
  {"set_id": "gold_v1", "n_pilot": 100, "n_gold": 40, "n_repeat": 4,
   "repeat_after": 20, "annotator": "A1", "port": 8765,
   "codebook_version": "v1", "m1_version": 2, "m2_version": 1}
  ```
- **ทดสอบ**: อ่าน config ได้; M1 และ M2 ยัง skip

## A01 — `sample.py`
- **ไฟล์**: `src/annotation/sample.py`, `src/tests/test_annotation_sample.py`
- **ขอบเขต**: `pilot_sample(users, price_index, seed, n)`, `gold_subset(pilot, seed, n, n_repeat, repeat_after)`, `build_manifest(...)` ซึ่งเก็บ `review_ids_shown` จาก `select_reviews`
- **ทดสอบ**:
  - seed เดิมได้ชุดเดิม และไม่ขึ้นกับลำดับ input
  - แบ่งชั้นครบ 9 ช่อง
  - gold อยู่ใน pilot และ repeat อยู่หลังลำดับที่ 20
  - ไม่มีผู้ใช้ val หรือ test
  - รีวิว target ไม่อยู่ใน `review_ids_shown`

## A02 — `store.py`
- **ไฟล์**: `src/annotation/store.py`, `src/tests/test_annotation_store.py`
- **ขอบเขต**: `save(set_dir, item, answer)` (เขียน atomic + เพิ่มบรรทัดใน `events.jsonl`), `load(...)`, `next_incomplete(...)`, `is_complete(answer) -> (bool, missing)`
- **ทดสอบ**:
  - บันทึกซ้ำได้คำตอบล่าสุด และ log เพิ่มทุกครั้ง
  - ไฟล์เสียกลางทาง → ไม่ทับของเดิม
  - คำตอบไม่ครบ → บอกว่าขาด field ไหน
  - คนที่ทำซ้ำแยกไฟล์

## A03 — `server.py`
- **ไฟล์**: `src/annotation/server.py`, `src/tests/test_annotation_server.py`
- **ขอบเขต**: API ตาม design §7, เสิร์ฟ `static/`, bind 127.0.0.1 และ CLI `--config`
- **ทดสอบ** (server จริงบน port สุ่ม + `urllib`):
  - GET/PUT ครบ
  - **คนที่ทำซ้ำไม่ได้รับคำตอบเดิม** (blind)
  - quote ที่ไม่ตรงกับข้อความ → 400
  - path traversal → 404

## A04 — UI โครงหน้า
- **ไฟล์**: `src/annotation/static/index.html`, `src/annotation/static/app.js`
- **ขอบเขต**: แสดงรีวิว + 4 การ์ด, เลือกข้อความเป็นหลักฐาน, ปุ่มลัด, กันพลาด, บันทึกอัตโนมัติ, progress และเวลา
  - ถ้าเกิน 300 บรรทัด ให้แยกไปทำใน A04b
- **ทดสอบ**:
  - test ฝั่ง server: หน้าโหลดได้ และไฟล์ JS ไม่มี syntax error (ตรวจด้วย parser ง่าย ๆ ไม่เพิ่ม dependency)
  - checklist ทดสอบมือใน PR
- **PR ต้องมี**: ภาพหน้าจอ

## A05 — `export.py`
- **ไฟล์**: `src/annotation/export.py`, `src/tests/test_annotation_export.py`
- **ขอบเขต**: ตรวจตาม design §6 → `gold.json`, `export_report.json` (agreement, เวลา, สัดส่วน null) → `{set_id}.done` + CLI
- **ทดสอบ**: แต่ละข้อตรวจมีกรณีผ่านและไม่ผ่าน และค่า agreement ตรงกับที่คำนวณมือ

## A06 — ทดลองใช้จริง 3 คน (ผู้ใช้ทำ)
- **ไฟล์**: ไม่มีการแก้โค้ด (ถ้าต้องแก้ UX ให้เปิด PR แยก)
- **ขอบเขต**: ผู้ใช้ทำ 3 คนแรก แล้ววัดเวลาและจดจุดที่ติด
- **ผลที่ต้องได้**: ปรับ UX หรือ codebook ก่อนทำครบ 44 รายการ ถ้า codebook เปลี่ยน ให้ขึ้นเป็น v2 และเริ่มชุดใหม่

## A07 — `rating.py` (ระยะ 2)
- **ไฟล์**: `src/annotation/rating.py`, `src/tests/test_annotation_rating.py`
- **ขอบเขต**: สร้างรายการจากผล pilot ของ M3 ทุกโมเดล + gold (ตัวควบคุม 10%) สลับด้วย seed แล้วเก็บชื่อโมเดลแยกใน `key.json` และรวมคะแนนต่อโมเดล
- **ทดสอบ**:
  - ไฟล์รายการไม่มีชื่อโมเดล
  - seed เดิมได้ลำดับเดิม
  - รวมคะแนนถูก

## A08 — UI ระยะ 2
- **ไฟล์**: `src/annotation/static/app.js`, `src/annotation/server.py`
- **ขอบเขต**: โหมดให้คะแนน (`1`/`2`/`3`) และ endpoint `/api/rating`
- **ทดสอบ**: test ฝั่ง server สำหรับ endpoint ใหม่ และ checklist ทดสอบมือ

---

## ลำดับ
```
(M3 T00b, T03, T06) → A00 → A01 → A02 → A03 → A04 → A05 → A06 → [ผู้ใช้ทำ gold 44 รายการ]
                                                         → (M3 T11 pilot) → A07 → A08 → [ผู้ใช้ให้คะแนน]
```
A00–A06 ไม่ต้องใช้งบ API ทำได้ระหว่างรองบ
