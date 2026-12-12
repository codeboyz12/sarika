# M6 — ตรวจสอบคุณภาพบทสนทนา (Quality Checker)

## เป้าหมาย
กรองบทสนทนาจาก M5 โดยตรวจสอบ 4 เกณฑ์ และผลิตชุดข้อมูลสุดท้ายที่มีคุณภาพพร้อมสำหรับการฝึกอบรม

---

## สิ่งที่ต้องทำ

### 1. ตรวจสอบ Check 1: Grounding Check
- แยกย่อยทุก turn ของผู้ขายเป็น claim ย่อย (atomic claims)
- แต่ละ claim ต้องมี field_id อ้างอิง — ถ้า claim ไม่มี field_id → reject
- จำแนกแต่ละ claim เป็น:
  - `Supports` — ค่า claim ตรงกับ fact sheet
  - `Refutes` — ค่า claim ขัดแย้งกับ fact sheet
  - `NEI` (Not Enough Information) — fact sheet ไม่มีข้อมูลนี้ ตรวจสอบไม่ได้
- บทสนทนาที่มี claim ที่ถูกจำแนกว่า `Refutes` อย่างน้อย 1 รายการ → reject

### 2. ตรวจสอบ Check 2: Information Hiding Check
- ตรวจว่าผู้ขายใช้ข้อมูลที่ผู้ซื้อยังไม่ได้บอกในบทสนทนาหรือไม่
- ผู้ขาย **ไม่มีสิทธิ์** เรียกใช้ข้อมูลจาก persona โดยตรง
- ถ้า turn ใดแสดงให้เห็นว่าผู้ขายรู้ข้อมูลที่ผู้ซื้อไม่เคยบอก → reject

### 3. ตรวจสอบ Check 3: Persona Consistency Check
- ตรวจว่าปฏิกิริยาของผู้ซื้อสอดคล้องกับ persona หรือไม่
- ตัวอย่างที่ไม่สอดคล้อง: ผู้ซื้อที่มี price_sensitivity = high ตอบรับสินค้าที่แพงกว่างบ 50% อย่างง่าย ๆ
- ตรวจสอบ walk_away_threshold: ถ้าราคาเกิน threshold แต่ผู้ซื้อยังซื้ออยู่ → flag

### 4. ตรวจสอบ Check 4: Outcome Match Check
- ตรวจว่า outcome จริงของบทสนทนาตรงกับ planned_outcome ใน scenario หรือไม่
- บทสนทนาที่กำหนด no_buy แต่จบด้วยการซื้อ → reject
- บทสนทนาที่กำหนด buy_target แต่ผู้ซื้อซื้อสินค้าอื่น → reject

### 5. ตัดสิน KEEP หรือ REJECT
- KEEP เฉพาะบทสนทนาที่ผ่านทั้ง 4 checks
- บันทึกเหตุผลการ reject ทุกครั้ง (ระบุว่า check ไหนล้มเหลว และ turn ไหน)
- claim ที่จำแนกว่า NEI ไม่ทำให้บทสนทนาถูก reject แต่ต้องบันทึกไว้

### 6. สร้าง output files
- `verified_dialogues/{scenario_id}.json` — บทสนทนาที่ผ่าน พร้อม annotation ทุก claim
- `rejected_dialogues/{scenario_id}.json` — บทสนทนาที่ถูก reject พร้อมเหตุผล
- `quality_report.json` — สถิติ: อัตราผ่าน/reject ต่อ check ต่อ category, จำนวน NEI claims

---

## โครงสร้าง annotation (ตัวอย่าง)
```json
{
  "turn_id": 3,
  "claims": [
    {"claim": "แบตเตอรี่อยู่ได้ 12 ชั่วโมง", "field_id": "field_02", "verdict": "Supports"},
    {"claim": "ประกัน 2 ปี", "field_id": "field_05", "verdict": "Refutes", "fact_sheet_value": "1 year warranty"}
  ]
}
```

---

## เกณฑ์ความสมบูรณ์
- [ ] ทุกบทสนทนาจาก M5 ผ่านการตรวจครบ 4 checks
- [ ] ทุก claim ที่มี field_id ถูกจำแนกเป็น Supports / Refutes / NEI
- [ ] อัตรา KEEP อยู่ในช่วงที่ยอมรับได้ (เป้าหมาย > 50%)
- [ ] `quality_report.json` แสดงอัตรา reject แยกตาม check
- [ ] ชุดข้อมูล KEEP มีบทสนทนาอย่างน้อย 10,000 บทสนทนา
- [ ] spot-check ด้วยมนุษย์อย่างน้อย 100 บทสนทนา (50 KEEP + 50 REJECT) และบันทึกผล
