# Tool — Annotator: เครื่องมือทำชุดคำตอบอ้างอิง (gold)

อ้างอิง: `requirement/M3/design.md` §4.3 และ §4.8 (pilot เทียบโมเดล), Törnberg (2024) *Best Practices for Text Annotation with LLMs*
สถานะ: **งานแยก ไม่ใช่ส่วนของ M1–M9** แต่ใช้กติกาเดียวกัน (โค้ดใน `src/`, รันใน Docker, ส่งงานผ่าน PR)

---

## 1. เป้าหมาย
- **ชุด gold ของ Layer 2**: ทำ 40 คนให้ใช้เทียบโมเดลใน M3 pilot ได้จริง ได้แก่ ค่าของ 4 field, หลักฐาน (review_id + quote) และ confidence
- **ให้คะแนน blind** (ระยะที่ 2): ให้คะแนนค่าที่โมเดลตอบ โดยไม่รู้ว่าเป็นโมเดลไหน
- **ใช้เวลาของผู้ทำน้อยที่สุด**: เป้าเดิม ≤ 4 นาทีต่อคน ไม่พอเมื่อทดลองจริง (A06, #60) — จะกำหนดเป้าและจำนวนคนใหม่หลังจับเวลา 3 คนแรกด้วย codebook v2 แบ่งทำหลายรอบได้

## 2. หลักที่ทำให้ gold ใช้ได้จริง
| หลัก | วิธีทำในเครื่องมือ |
|---|---|
| เห็น input เดียวกับ LLM | ใช้ `choose_target` (M3 T03) และ `select_reviews` (M3 T06) ตัวเดียวกัน จึงซ่อนรีวิว target และตัดความยาวแบบเดียวกัน |
| นิยามเดียวกับ prompt | คำอธิบาย field ใน UI อ่านจากค่าคงที่ `FIELD_DEFINITIONS` ใน `m3_persona/layer2.py` ซึ่ง prompt ใช้ด้วย |
| ไม่ถูกชี้นำ (blind) | ระยะ 1 ไม่แสดงผลของโมเดลใดเลย; ระยะ 2 ซ่อนชื่อโมเดลและสลับลำดับด้วย seed |
| หลักฐานต้องตรงตัวอักษร | เก็บ quote จาก **การลากเลือกข้อความ** ในรีวิว ไม่ต้องพิมพ์เอง จึงเป็น substring จริงเสมอ |
| วัดความน่าเชื่อถือได้ | มีผู้ทำคนเดียว จึงวัด intra-rater: แสดง 4 คน (10%) ซ้ำหลังทำคนอื่นไปแล้วอย่างน้อย 15 คน โดยไม่เห็นคำตอบเดิม แล้วรายงาน agreement |
| ตรวจย้อนได้ | บันทึกทุกการแก้ใน log แบบ append-only พร้อมเวลา, รุ่นของ codebook, git commit และเวอร์ชันของ M1/M2 |

## 3. Codebook v2 (ผู้ใช้อนุมัติ 2026-12-16, #60; v1 อนุมัติ 2026-12-15)
| field | นิยาม | ตัวอย่างค่า |
|---|---|---|
| `preferred_features` | คุณสมบัติสินค้าที่ผู้ใช้ชมหรือมองหา | "battery life; soft fabric; easy setup" |
| `dislikes` | คุณสมบัติที่ผู้ใช้บ่นหรือหลีกเลี่ยง | "cheap fabric; leaking lids" |
| `typical_use_case` | ผู้ใช้ใช้สินค้าทำอะไร ที่ไหน หรือให้ใคร | "travel; gifts for grandchildren" |
| `quality_priority` | มิติคุณภาพที่ให้ความสำคัญที่สุด | durability / comfort / performance / appearance / value (เลือก 1) |

- **value** (v2): คีย์เวิร์ดภาษาอังกฤษสั้น ๆ คั่นด้วย `; ` หนึ่งคำต่อความชอบหนึ่งเรื่อง สินค้าต่างประเภทวางคู่กันได้ — ใช้กติกาเดียวกับ `RULES` ใน prompt ของ M3
  - ทุก quote ที่ลากเลือกจะถูกต่อท้ายช่อง value ให้อัตโนมัติ (ยกเว้น `quality_priority`) ผู้ทำแค่ตัดให้เหลือคีย์เวิร์ด
  - เหตุผล: ตัววัดอัตโนมัติใน M3 §4.8 ใช้แค่การตัดสิน null และ `review_id` ของหลักฐาน ส่วน value ของ gold ใช้เป็นตัวควบคุมในระยะ 2 เท่านั้น (#60)
  - v1 ("วลีไม่เกิน 10 คำ") ทดลองใน `gold_v1` 2 คนแล้วช้าเกินไป จึงเก็บไว้แต่ไม่ใช้
- **confidence**:
  - high = มีหลักฐานชัดเจนจาก ≥ 2 รีวิว
  - medium = มีหลักฐานชัดเจน 1 รีวิว
  - low = มีแต่โดยนัย
  - นับเป็นจำนวน**รีวิว** ไม่ใช่จำนวน quote (3 quote จากรีวิวเดียว = medium)
  - field ที่มีหลายเรื่อง (เช่น `battery life; soft fabric`) ให้เลือกตามเรื่องที่หลักฐานแน่นที่สุด — กติกาเดียวกับ `RULES` ใน prompt (เพิ่ม 2026-12-16 ก่อนมีคำตอบ `done` ใน `gold_v2` จึงยังเป็น v2)
- **null**: ไม่มีข้อความที่สนับสนุนโดยตรง → กด "ไม่มีหลักฐาน" ระบบจะตั้ง `value: null`, `confidence: low` ตามกติกาของ M3
- **ข้ามได้**: ผู้ใช้ที่ทำไม่ได้ เช่น รีวิวไม่ใช่ภาษาอังกฤษ ต้องใส่เหตุผล และระบบจะเติมคนสำรองจาก pilot ให้

## 4. UX — ออกแบบให้ทำเร็ว
```
┌────────────────────────── 12 / 44 · เฉลี่ย 3.6 นาที/คน · เหลือ ~1.9 ชม. ── [ข้าม] [ถัดไป →] ┐
│ รีวิว (ใหม่ → เก่า)                          │ ① preferred_features   [high|MED|low] [ไม่มีหลักฐาน] │
│ ┌──────────────────────────────────────┐     │   value: lightweight, easy to pack____            │
│ │ ★★★★★ Home · "Rada paring knife"      │     │   ▸ 2daf8dc6 "The best knives I have ever used" × │
│ │ Love rada                             │     │ ② dislikes             ...                         │
│ │ I have been using rada for years. The │     │ ③ typical_use_case     ...                         │
│ │ ██best knives I have ever used██ ...  │     │ ④ quality_priority     ...                         │
│ └──────────────────────────────────────┘     │ นิยาม field (ย่อ/ขยายได้)                          │
└──────────────────────────────────────────────┴─────────────────────────────────────────────────────┘
```
- **ขั้นตอนต่อ field**: กด `1`–`4` เลือก field → ลากเลือกข้อความในรีวิว → ได้หลักฐานทันที (ข้อความไฮไลต์สีของ field นั้น) → พิมพ์ value → เลือก confidence
- **ปุ่มลัด** (เมื่อไม่ได้พิมพ์อยู่):
  - `1`–`4` เลือก field
  - `H`/`M`/`L` เลือก confidence
  - `N` = ไม่มีหลักฐาน
  - `Ctrl+Enter` ไปคนถัดไป
  - `Esc` ออกจากช่องพิมพ์
- **กันพลาด**: ปุ่มถัดไปกดได้เมื่อทุก field เป็น null หรือมี value + หลักฐาน ≥ 1 + confidence แล้ว ถ้ายังไม่ครบจะบอกว่าขาดอะไร
- **ไม่เสียงาน**: บันทึกอัตโนมัติทุกครั้งที่แก้ (หน่วง 0.5 วินาที) เปิดใหม่จะกลับไปที่คนแรกที่ยังไม่เสร็จ และย้อนกลับไปแก้คนก่อนหน้าได้
- **รีวิวยาว**: ย่อที่ 600 ตัวอักษร กดขยายได้ และแสดงชื่อสินค้าจาก M2 ช่วยให้เข้าใจบริบทเร็ว
- **เวลา**: จับเวลาเฉพาะตอนหน้าต่างเปิดอยู่ (หยุดเมื่อไม่มีการใช้งานเกิน 2 นาที) เพื่อรายงานแรงงานที่ใช้จริง
- **ระยะ 2 (ให้คะแนน)**:
  - หน้าจอแสดงรีวิวของผู้ใช้ + field + value + quote ที่อ้าง (ไฮไลต์)
  - กด `1` ถูก, `2` ถูกบางส่วน, `3` ผิด
  - มี value ของ gold แฝงอยู่ 10% เป็นตัวควบคุม โดยไม่บอกว่าเป็นของใคร

## 5. Data
**กลุ่มตัวอย่าง** (`sample.py`, seed จาก run_config)
- **pilot**: train 100 คน แบ่งชั้นตามหมวดหลัก (3) × ความยาวรีวิว (3 ช่วง) จากผู้ที่มีสินค้ามีราคา M3 T11 ต้องใช้ฟังก์ชันนี้เพื่อให้ได้ชุดเดียวกัน
- **gold**: 40 คนจาก pilot แบ่งชั้นเหมือนกัน + 4 คนทำซ้ำ (repeat) แทรกหลังลำดับที่ 20 รวม 44 รายการ
- ไม่ใช้ val และ test

**Output** — `{outputs}/annotation/{set_id}/` (เช่น `gold_v1`)

| ไฟล์ | เนื้อหา |
|---|---|
| `manifest.json` | รายชื่อและลำดับ, repeat, seed, codebook version, git commit, M1/M2 version, `review_ids_shown` ต่อคน |
| `annotations/{user_id}.json` | สถานะล่าสุดต่อคน (คนที่ทำซ้ำเก็บเป็น `{user_id}.repeat.json`) |
| `events.jsonl` | log การบันทึกทุกครั้ง (append-only) |
| `ratings/{batch}.json` | ระยะ 2: รายการที่ให้คะแนน (ชื่อโมเดลเก็บแยกใน `ratings/key.json`) |
| `gold.json`, `export_report.json` | ผล export หลังตรวจผ่าน และ `{set_id}.done` |

```json
{"user_id": "AE22...", "target_asin": "B09QD7VFTF", "codebook_version": "v1", "annotator": "A1",
 "status": "done", "skip_reason": null, "seconds_spent": 214,
 "fields": {"preferred_features": {"value": "lightweight, easy to pack", "confidence": "medium",
            "evidence": [{"review_id": "2daf8dc6540c2b10", "quote": "The best knives I have ever used",
                          "start": 36, "end": 68}]}, "...": "..."}}
```

## 6. การตรวจตอน export (`export.py`)
- **ครบทุกคน**: ทุกคนใน manifest มีสถานะ `done` หรือ `skipped` พร้อมเหตุผล และจำนวน `done` ≥ 40 หลังเติมคนสำรอง
- **null สอดคล้อง**: null ↔ ไม่มี evidence และ confidence = low
- **evidence ถูกต้อง**: `review_id` อยู่ใน `review_ids_shown`, quote ตรงกับข้อความที่ตำแหน่ง start/end และรีวิว target ไม่อยู่ในชุดที่แสดง
- **รายงาน**:
  - intra-rater agreement ของ 4 คนที่ทำซ้ำ (ตัดสิน null ตรงกัน และ F1 ของ review_id)
  - เวลารวม และเวลาต่อคน (median)
  - สัดส่วน null ต่อ field

## 7. เทคนิค
- **Server**: `http.server` (`ThreadingHTTPServer`) ของ standard library + หน้าเว็บ HTML/CSS/JS ล้วน ไม่มี framework และไม่มี build จึง**ไม่เพิ่ม dependency**
- **รันใน Docker** โดยเปิดเฉพาะเครื่องตัวเอง แล้วเปิด `http://localhost:8765`:
  ```bash
  docker run --rm -p 127.0.0.1:8765:8765 -v "$PWD/src:/app/src" -v "$PWD/run_config.json:/app/run_config.json:ro" \
    -v "$PWD/data/outputs:/data/outputs" sarika python -m src.annotation.server --config run_config.json --host 0.0.0.0
  ```
  - ใน container ต้องใช้ `--host 0.0.0.0` (ถ้าฟังที่ 127.0.0.1 เบราว์เซอร์บนเครื่องจะต่อไม่ได้) โดย `-p 127.0.0.1:8765:8765` ยังจำกัดให้เปิดได้จากเครื่องนี้เท่านั้น (#51) — รันนอก Docker ค่าเริ่มต้นคือ 127.0.0.1
- **API**:
  - `GET /api/manifest`
  - `GET /api/item/{i}` คืนรีวิวที่แสดง + คำตอบเดิม
  - `PUT /api/item/{i}` บันทึกแบบ atomic + เพิ่มบรรทัดใน `events.jsonl`
  - `GET /api/rating/...` และ `PUT /api/rating/...` สำหรับระยะ 2
- **ความปลอดภัย**: bind เฉพาะ 127.0.0.1 และข้อมูลไม่ออกนอกเครื่อง

| ไฟล์ (`src/annotation/`) | หน้าที่ | Pure / I/O |
|---|---|---|
| `sample.py` | สุ่ม pilot, gold, repeat และสร้าง manifest | pure |
| `store.py` | อ่าน/เขียนคำตอบแบบ atomic, events log, หาคนถัดไป | I/O |
| `server.py` | HTTP API + เสิร์ฟไฟล์ static | I/O |
| `static/index.html`, `static/app.js` | UI ระยะ 1 (+ ระยะ 2 ในหน้าเดียวกัน) | UI |
| `export.py` | ตรวจ, agreement และ export `gold.json` | pure + CLI |
| `rating.py` | สร้างรายการให้คะแนนแบบ blind และรวมคะแนน | pure |

## 8. การตัดสินใจ (ผู้ใช้อนุมัติทั้งหมด 2026-12-15)
| # | ประเด็น | ค่า |
|---|---|---|
| A1 | ขนาด gold | 40 คน + ทำซ้ำ 4 คน |
| A2 | ผู้ทำ | ผู้ใช้คนเดียว (`A1`) วัด intra-rater; ถ้าต้องการ inter-rater ค่อยเพิ่มผู้ทำคนที่ 2 ทีหลังโดยไม่ต้องแก้ schema |
| A3 | Codebook v1 | ตาม §3 (ภาษาอังกฤษ, ไม่เกิน 10 คำ, นิยาม confidence) |
| A4 | ลำดับงาน | ทำ M3 T00b, T03 และ T06 ก่อน เพราะ annotator ต้องใช้โค้ดเลือก target และรีวิวตัวเดียวกับ LLM |
