# M2 — Tasks

อ้างอิง: `requirement/M2/design.md`
กติกา: 1 task = 1 branch = 1 PR, **≤ 2 ไฟล์, ≤ 300 บรรทัด (+/−)**, ทำตามลำดับ ติดตามสถานะจาก PR บน GitHub

คำสั่ง test มาตรฐาน:
```bash
docker run --rm -v "$PWD/src:/app/src" sarika python -m pytest src/tests -q
```
ทุก task ต้องผ่าน test เดิมทั้งหมดด้วย

---

## T00 — Scaffold + config
- **Branch**: `m2/scaffold`
- **Files**: `src/m2_factsheet/__init__.py`, `run_config.json`
- **Scope**: package ว่าง และ config `M2` ตาม design §3 (ไม่แตะค่าของ M1)
- **Test**: import package ได้; `load_config(...).module("M2")` ได้ค่าครบ; M1 ยัง skip เพราะมี `m1.done`

## T01 — `extract.py`
- **Branch**: `m2/extract`
- **Files**: `src/m2_factsheet/extract.py`, `src/tests/test_m2_extract.py`
- **Scope**: `extract_category(meta_path, scope, out_path) -> stats` + CLI `--config --category`
- **Tests**:
  - เก็บเฉพาะสินค้าใน scope; ตัด `images`, `videos`, `bought_together`
  - `parent_asin` ซ้ำ → เก็บรายการแรก และนับซ้ำ
  - stats มีจำนวนที่พบและไม่พบถูกต้อง
  - gzip เสียกลางไฟล์ → error และไม่มี output ค้าง
  - มี output แล้ว → skip

## T02 — `normalize.py`
- **Branch**: `m2/normalize`
- **Files**: `src/m2_factsheet/normalize.py`, `src/tests/test_m2_normalize.py`
- **Scope**: `field_name(key) -> str | None` (None = ไม่นำเข้า), `clean_value(v) -> str | None`, `split_unit(text) -> (value, unit | None)`
- **Tests**:
  - `Item Dimensions  LxWxH` (เว้นวรรคซ้ำ) และ `Item Dimensions LxWxH` → ชื่อเดียวกัน
  - `Best Sellers Rank` → None
  - `1.2 pounds` แยกได้; `10 x 15 x 6 inches; 2 Pounds`, `USB 3.0`, `2 in 1` คงข้อความเดิม
  - ค่าว่าง, ช่องว่าง, `None`, list/dict ว่าง → None

## T03 — `amazon.py`
- **Branch**: `m2/amazon-fields`
- **Files**: `src/m2_factsheet/amazon.py`, `src/tests/test_m2_amazon.py`
- **Scope**: `amazon_fields(record, currency) -> list[Field]` ตามลำดับใน design §4.2
- **Tests**:
  - record เต็ม → field, ลำดับ และ `source` ถูกต้อง
  - ราคา null, 0, ติดลบ หรือข้อความที่ไม่ใช่ราคาเดียว → ไม่มี `price`
  - `details` เป็น dict หรือ JSON string → ผลเท่ากัน
  - สลับลำดับ key ใน `details` → ผลเท่าเดิม
  - ไม่มีหน่วย → ไม่มี key `unit`

## T04 — `abo.py`: อ่านและแปลง
- **Branch**: `m2/abo-fields`
- **Files**: `src/m2_factsheet/abo.py`, `src/tests/test_m2_abo.py`
- **Scope**: `iter_listings(tar_path)`, `abo_fields(listing, via_child) -> list[Field]`
- **Tests**:
  - อ่าน tar ตัวอย่างที่สร้างใน `tmp_path` ได้
  - มีหลายภาษา → ใช้ `en_*`; ไม่มีภาษาอังกฤษ → ไม่สร้าง field ข้อความ
  - ขนาดและน้ำหนักมีค่าและหน่วยถูกต้อง
  - `via_child=True` → ไม่มี `color` และ `item_dimensions`

## T05 — `abo.py`: จับคู่
- **Branch**: `m2/abo-match`
- **Files**: `src/m2_factsheet/abo.py`, `src/tests/test_m2_abo.py`
- **Scope**: `match_abo(scope, children, listings) -> {parent_asin: (item_id, via_child)}`
- **Tests**: ตรง parent ได้ก่อน child; หลาย child → เลือกตัวเดิมเสมอแม้ input สลับลำดับ; ไม่ตรง → ไม่มีในผล

## T06 — `sheet.py`
- **Branch**: `m2/sheet`
- **Files**: `src/m2_factsheet/sheet.py`, `src/tests/test_m2_sheet.py`
- **Scope**: `merge_fields(primary, extra) -> (fields, conflicts)`, `build_sheet(asin, title, category, fields) -> dict`, `exclusion_reason(record, fields, min_fields) -> str | None`
- **Tests**:
  - ชื่อซ้ำ → เก็บค่า Amazon; ค่าต่างกันเท่านั้นที่นับเป็น conflict
  - ID เรียง `field_01`…; เกิน 99 fields ยังไม่ซ้ำ
  - **เพิ่มแหล่งเสริม → ID และค่าของ field Amazon ไม่เปลี่ยน**
  - 4 fields → `too_few_fields`; 5 → ผ่าน; ไม่มี record → `no_metadata`

## T07 — `report.py`
- **Branch**: `m2/report`
- **Files**: `src/m2_factsheet/report.py`, `src/tests/test_m2_report.py`
- **Scope**: `build_index(...)`, `match_stats(...)`, `build_completeness_report(...)`
- **Tests**: ตัวเลขต่อหมวดตรงกับที่คำนวณมือ; match 29.9% → alert, 30% → ไม่ alert; ตัวหารเป็น 0 ไม่ error; `use_icecat=false` → `not_used`

## T08 — `validate.py`
- **Branch**: `m2/validate`
- **Files**: `src/m2_factsheet/validate.py`, `src/tests/test_m2_validate.py`
- **Scope**: `validate_outputs(output_dir, scope, min_fields) -> ValidationReport` + CLI ใช้ `ValidationReport` ของ M1 โดย import (ไม่ย้ายไฟล์ใน task นี้)
- **Tests**: output ถูกต้อง → ผ่านทุกข้อ และกรณีไม่ผ่านข้อละ 1 แบบ ได้แก่ asin หาย, asin อยู่ทั้งสองรายการ, key `field_id` ซ้ำใน JSON, ชื่อ field ซ้ำ, field ไม่ถึงเกณฑ์, ค่าว่าง/null, ไม่มีอัตรา match, `has_price` ไม่ตรง

## T09 — `run.py` (end-to-end ไม่รวม Icecat)
- **Branch**: `m2/run`
- **Files**: `src/m2_factsheet/run.py`, `src/tests/test_m2_run.py`
- **Scope**: `run(config, inputs) -> ModuleOutputs` + CLI; ใช้ version dir, skip และ `.tmp` แบบเดียวกับ M1
- **Tests** (ข้อมูลสังเคราะห์ 3 หมวดใน `tmp_path`):
  - ได้ไฟล์ครบและ `m2.done`; ทุก asin มีผลลัพธ์
  - รันซ้ำ → skip; validate ไม่ผ่าน → ไม่มี `v1/` และ exit code ≠ 0
  - รัน 2 ครั้งต่าง directory → `fact_sheets/` เหมือนกันทุก byte
  - ไม่มี `m1.done` หรือยังไม่ extract → error ที่บอกวิธีแก้
  - ไม่มี `user_id` หรือข้อความรีวิวของ M1 ใน output

## T10 — Icecat (ต้องมีบัญชีก่อน)
- **เงื่อนไข**: ผู้ใช้สมัคร Open Icecat และตรวจเงื่อนไขการใช้และเผยแพร่แล้ว
- **T10a** `m2/icecat-match`: `icecat.py`, `test_m2_icecat.py` — อ่าน index และจับคู่ UPC / brand + model
  - **Tests**: ตัวพิมพ์และขีดต่างกันยังตรง; brand ตรงแต่ model ไม่ตรง → ไม่จับคู่; ตรงหลายรายการ → `ambiguous`
- **T10b** `m2/icecat-fields`: ไฟล์เดิม — แปลง spec เป็น fields (ชื่อ, ค่า, หน่วย)
- **T10c** `m2/icecat-run`: `run.py`, `test_m2_run.py` — เชื่อมเข้ากับ pipeline เมื่อ `use_icecat: true`
- ถ้ายังไม่มีบัญชี ข้ามไป T11 ได้ และทำเป็น v2 ภายหลัง

## T11 — รันข้อมูลจริง
- **Branch**: `m2/real-run-v1`
- **Files**: `CHANGELOG.md` (และ `run_config.json` ถ้าเปิดใช้ Icecat)
- **Scope**:
  1. โหลด metadata → extract → ตรวจ → ลบไฟล์ดิบ ทีละหมวด (design §8)
  2. วัดเวลาและขนาดจาก 1,000 รายการ ถ้าพื้นที่ไม่พอให้หยุดแจ้งผู้ใช้
  3. รันเต็มและ validate
- **Test**: มี `m2.done`, validator ผ่านทุกข้อ และสุ่มอ่าน fact sheet หมวดละ 10 รายการเทียบกับ metadata
- **PR description ต้องมี**: จำนวนผ่าน/ตัดต่อหมวดพร้อมเหตุผล, สัดส่วนที่มีราคา, อัตรา match, การกระจาย field count, เวลา, git commit
- **หลัง merge**: tag `m2-v1`

---

## ลำดับ
```
T00 → T01 → T02 → T03 → T04 → T05 → T06 → T07 → T08 → T09 → (T10a → T10b → T10c) → T11
```
