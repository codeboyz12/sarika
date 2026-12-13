# M2 — Design: Fact Sheet Builder

อ้างอิง: `requirement/M2/requirement.md`, `architecture.md` (§3, §6–8), output ของ M1 v2 (`CHANGELOG.md`)

---

## 1. ขอบเขต
M2 อ่านสินค้าใน `items_in_scope.json` ของ M1 → ดึง metadata จาก Amazon → เสริมจาก Icecat (Electronics) และ ABO (Home & Kitchen) → เขียน fact sheet ที่ทุก field มี `field_id`
M2 **ไม่เรียก LLM**: ทุกค่าคัดลอกหรือแปลงรูปแบบด้วย rule เพื่อให้ M5/M6 ใช้เป็นข้อเท็จจริงอ้างอิงได้ ไม่มีการสุ่ม จึงไม่ใช้ seed

## 2. ข้อเท็จจริงที่วัดจากข้อมูลจริง (2026-12-13)

| แหล่ง | ขนาด | การเข้าถึง |
|---|---:|---|
| Amazon metadata: Electronics / Clothing / Home_and_Kitchen | 1.31 / 4.05 / 2.96 GB (gz) | โหลดได้เลย |
| ABO listings | 87 MB | โหลดได้เลย, CC BY 4.0 (ต้องให้เครดิตเมื่อเผยแพร่ใน M9) |
| Open Icecat | ยังไม่ทราบ | ต้องมีบัญชี (ไม่มีรหัสได้ HTTP 401) และครอบคลุมเฉพาะแบรนด์ที่เป็น sponsor |

สินค้าใน scope ที่พบใน 25 MB แรกของแต่ละไฟล์ (**เป็นตัวอย่างจากต้นไฟล์ ไม่ใช่การสุ่ม**):

| หมวด | n | มีราคา | มี features | details (median) | Brand | model number |
|---|---:|---:|---:|---:|---:|---:|
| Electronics | 1,479 | 75% | 96% | 13 | 88% | 81% |
| Clothing | 4,717 | 89% | 100% | 4 | 2% | 45% |
| Home_and_Kitchen | 1,898 | 86% | 98% | 19 | 95% | 65% |

- **ABO จับคู่ Home & Kitchen ได้ 247 จาก 63,452 รายการ (0.39%)** คำนวณจาก ABO ทั้งชุดกับ scope ทั้งหมด
- UPC แทบไม่มีใน metadata (Electronics ในตัวอย่าง: 0 จาก 1,479) จึงต้องจับคู่ Icecat ด้วย brand + model

## 3. Input และ Config

| รายการ | ที่อยู่ |
|---|---|
| Scope และรายการซื้อ | `{outputs}/m1/v{M1.version}/items_in_scope.json`, `users_*.json` (ใช้เฉพาะคู่ `asin` → `parent_asin`) |
| Amazon metadata | `{raw}/amazon_meta_2023/meta_*.jsonl.gz` |
| ABO | `{raw}/abo/abo-listings.tar` |
| Icecat | `{raw}/icecat/` (รูปแบบไฟล์กำหนดใน T10 หลังได้บัญชี) |

```json
"M2": {
  "version": 1,
  "min_fields": 5,
  "currency": "USD",
  "icecat_match_alert": 0.30,
  "use_icecat": false,
  "metadata_files": {
    "Electronics": "meta_Electronics.jsonl.gz",
    "Clothing": "meta_Clothing_Shoes_and_Jewelry.jsonl.gz",
    "Home_and_Kitchen": "meta_Home_and_Kitchen.jsonl.gz"
  }
}
```
รหัส Icecat ส่งผ่าน environment variable เท่านั้น ห้ามอยู่ใน config, git หรือ metadata

## 4. Processing Flow
```
Extract  ต่อหมวด: stream metadata → เก็บเฉพาะ parent_asin ใน scope (ตัด images/videos)
         → {outputs}/m2/extract_m1v{n}/{category}.jsonl.gz
Build    ต่อสินค้า: Amazon fields → + Icecat หรือ ABO → ตัดชื่อซ้ำ → กำหนด field_id
Filter   ไม่มี metadata หรือ field < min_fields → ตัดออกพร้อมเหตุผล
เขียนลง v{n}.tmp/ → validate → m2.done → rename เป็น v{n}/ (แบบเดียวกับ M1)
```

### 4.1 Extract
- ค้นสินค้าในไฟล์ metadata ของหมวดเดียวกับที่ M1 ระบุ; `parent_asin` ซ้ำ → เก็บบรรทัดแรกและนับไว้
- เขียนไฟล์แบบ atomic และข้ามหมวดที่ทำเสร็จแล้ว จึง **ประมวลผลและลบไฟล์ดิบทีละหมวดได้** (§8)

### 4.2 Amazon fields (`source: amazon_metadata`)
ตามลำดับนี้:
1. `price` (unit = `currency`), `store`, `average_rating`, `rating_number`, `category_path`
2. `details` ทุก key: แปลงเป็น snake_case, รวมชื่อที่เขียนต่างกัน (เช่น `Item Dimensions  LxWxH` → `item_dimensions`), เรียงตามชื่อ
3. `feature_01`, `feature_02`, … (1 bullet ต่อ 1 field เพื่อให้อ้างอิงได้เจาะจง)
4. `description`

- ไม่นำเข้า: `Best Sellers Rank`, `Is Discontinued By Manufacturer` (เปลี่ยนตามเวลา), `Customer Reviews`, `ASIN`
- `store` ไม่ถูกเปลี่ยนชื่อเป็น `brand` เพราะร้านค้าไม่ใช่แบรนด์เสมอไป
- **ไม่เดาค่าที่หายไป**: ไม่มีราคา = ไม่มี field `price`
- แยก `value`/`unit` เฉพาะรูปแบบ "ตัวเลข + หน่วย" ที่ชัดเจน (`1.2 pounds`) นอกนั้นเก็บข้อความเดิม และ **ไม่ใส่ key `unit`** เมื่อไม่มีหน่วย (เกณฑ์ห้ามมี null)

### 4.3 ABO (Home_and_Kitchen)
- จับคู่ `item_id` กับ `parent_asin` ก่อน ถ้าไม่พบใช้ `asin` ที่ผู้ใช้ซื้อจริงใน M1 (มีหลายตัวเลือก → เรียงแล้วเลือกตัวแรก)
- ดึง `material`, `color`, `item_dimensions`, `item_weight` เฉพาะค่าภาษาอังกฤษ (`en_*`) หรือค่าตัวเลข
- จับคู่ผ่าน `asin` ลูก → ไม่ดึง `color` และ `item_dimensions` เพราะเป็นของ variant นั้น

### 4.4 Icecat (Electronics)
- จับคู่ด้วย UPC ก่อน แล้ว brand + model number ที่ normalize แล้ว (ตัวพิมพ์เล็ก ตัดอักขระพิเศษ) ต้องตรงทั้งคู่ ไม่ใช้ fuzzy match
- ตรงกับหลายสินค้า → ไม่จับคู่ และนับเป็น `ambiguous`
- อัตรา match < `icecat_match_alert` → ตั้ง `alert: true` และแสดงคำเตือน แต่ไม่ทำให้รันล้มเหลว
- `use_icecat: false` → รายงาน `status: "not_used"`, `rate: null` เพื่อไม่ให้เข้าใจผิดว่าลองจับคู่แล้วได้ 0%

### 4.5 รวม field และกำหนด field_id
- ลำดับแหล่ง: Amazon → Icecat/ABO ชื่อซ้ำ → **เก็บค่า Amazon** และนับค่าที่ขัดกันใน report
- `field_id` = `field_01`, `field_02`, … ตามลำดับข้างต้น input และโค้ดเดิมได้ ID เดิมเสมอ
- field จากแหล่งเสริมอยู่ท้ายสุด ดังนั้นเปิดใช้ Icecat ภายหลัง **ID ของ field Amazon ไม่เลื่อน**
- หลังมี `m2.done` ห้ามแก้ไฟล์ การเปลี่ยน logic ต้องเป็น version ใหม่ และ M4–M6 ต้องบันทึกว่าใช้ M2 version ใด

## 5. Output — `{outputs}/m2/v{version}/`
`fact_sheets/{asin}.json` ใช้ schema ตาม requirement:
```json
{"asin": "B08HDVZR4S", "title": "ASICS Women's GT-2000 9 Running Shoes", "category": "Clothing",
 "fields": {
   "field_01": {"name": "price", "value": "99.95", "unit": "USD", "source": "amazon_metadata"},
   "field_02": {"name": "store", "value": "ASICS", "source": "amazon_metadata"}}}
```
`fact_sheet_index.json`:
```json
{"items": [{"asin": "B08HDVZR4S", "category": "Clothing", "field_count": 17, "has_price": true}]}
```
`completeness_report.json`: config, git commit, M1 version, จำนวนผ่าน/ตัด/มีราคาต่อหมวด, สถิติ field count, ผลจับคู่ `icecat` และ `abo`, จำนวนค่าที่ขัดกัน และ
`excluded: [{"asin", "category", "reason", "field_count"}]` โดย reason คือ `no_metadata` หรือ `too_few_fields`

### ข้อตกลงกับโมดูลถัดไป
- **M3/M4 ต้องเลือกเฉพาะสินค้าที่ `has_price = true`** เป็น target และของในชั้น เพราะต้องใช้ `reference_price` และเทียบราคา
- fact sheet ครอบคลุมสินค้าของทุก split (M7/M9 ต้องใช้) แต่ไม่มีข้อมูลผู้ใช้หรือข้อความรีวิว
- `average_rating`, `rating_number` เป็นค่ารวมระดับสินค้า ให้ M5 ใช้เป็น social proof ที่อ้างอิงได้

## 6. Validation (`validate.py`)

| เกณฑ์ | วิธีตรวจ |
|---|---|
| ทุก asin มี fact sheet หรือเหตุผลที่ตัด | index ∪ excluded = scope และไม่ซ้อนกัน; ไฟล์ใน `fact_sheets/` ตรงกับ index |
| field_id ไม่ซ้ำ | อ่าน JSON โดยตรวจ key ซ้ำ; ID เรียงต่อเนื่องจาก `field_01`; `name` ไม่ซ้ำ |
| บันทึกอัตรา match | มี `icecat` และ `abo` พร้อม status, matched, total, rate (`rate` เป็น null ได้เฉพาะ `not_used`) |
| อย่างน้อย 5 fields | ทุกไฟล์มี field ≥ `min_fields` และตรงกับ `field_count` |
| ไม่มีค่าว่างหรือ null | ทุก key ของทุก field เป็น string ที่ไม่ว่าง |

เพิ่มเติม: `has_price` ตรงกับการมี field `price` จริง และราคา > 0

## 7. Source layout — `src/m2_factsheet/`

| ไฟล์ | หน้าที่ | Pure / I/O |
|---|---|---|
| `extract.py` | คัด metadata เฉพาะสินค้าใน scope + CLI | I/O |
| `normalize.py` | ชื่อ field, รายการที่ไม่นำเข้า, แยกค่า/หน่วย | pure |
| `amazon.py` | metadata 1 รายการ → fields | pure |
| `abo.py` / `icecat.py` | อ่าน, จับคู่, แปลงเป็น fields | อ่านแยกจาก logic |
| `sheet.py` | รวม fields, กำหนด field_id, ตัดสินผ่าน/ตัด | pure |
| `report.py` | สร้าง index และ completeness report | pure |
| `validate.py`, `run.py` | checklist / ประกอบทุกส่วน | I/O |

ไม่ต้องเพิ่ม dependency: ใช้ standard library ทั้งหมด

## 8. ทรัพยากร
- ดิสก์ว่างราว 11 GiB แต่ metadata รวม 8.3 GB จึง **โหลด → extract → ตรวจ → ลบไฟล์ดิบ ทีละหมวด** ใช้พื้นที่ชั่วคราวสูงสุดราว 4 GB
- ไม่ต้องลบรีวิวดิบ 22 GB ของ M1 เพื่อทำ M2
- output เป็นไฟล์เล็กราว 157,000 ไฟล์ จะวัดขนาดและเวลาจากตัวอย่าง 1,000 รายการก่อนรันเต็ม (T11)

## 9. การตัดสินใจ (รอผู้ใช้อนุมัติ)

| # | ประเด็น | ค่าที่เสนอ | เหตุผล |
|---|---|---|---|
| D1 | จำนวนสินค้า | ทำครบ 157,469 รายการ | requirement กำหนดทุก asin และไม่มีค่า LLM |
| D2 | สินค้าที่ไม่มีราคา | เก็บไว้ ตั้ง `has_price: false` ให้ M3/M4 กรอง | requirement ตัดตามจำนวน field เท่านั้น และห้ามเดาราคา |
| D3 | สกุลเงิน | USD ตามข้อมูลจริง ไม่แปลงเป็น THB | ตัวอย่าง THB ใน requirement เป็นแค่ตัวอย่าง การแปลงต้องเลือกอัตราและวันที่เอง |
| D4 | Icecat | สร้างส่วนอื่นก่อน แล้วเพิ่ม Icecat เมื่อมีบัญชี | ผู้ใช้ต้องสมัครและยอมรับเงื่อนไขเอง; ถ้ายังไม่มี รัน v1 โดยไม่ใช้ Icecat แล้วเพิ่มใน v2 (**requirement ข้อ 2 จะยังไม่ครบจนกว่าจะถึง v2**) |
| D5 | เพิ่ม `average_rating`, `rating_number`, `store`, `category_path` | เพิ่ม | อยู่นอกรายการใน requirement ข้อ 1 แต่ M5 ต้องมีหลักฐานสำหรับ social proof |
| D6 | ABO match เพียง 0.39% | ทำตาม requirement และรายงานค่าจริง | ช่วยข้อมูลได้น้อยมาก แต่ metadata ของหมวดนี้มี details ค่ากลาง 19 รายการอยู่แล้ว |
