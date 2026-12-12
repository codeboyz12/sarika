# M4 — วางแผนสถานการณ์การขาย (Scenario Planner)

## เป้าหมาย
ผลิตเอกสารสถานการณ์ 1 ชุดต่อ 1 บทสนทนา กำหนดฉาก ชั้นสินค้า และผลลัพธ์ที่คาดหวังล่วงหน้า ก่อนที่ M5 จะเริ่มเขียนบทสนทนา

---

## สิ่งที่ต้องทำ

### 1. กำหนดชั้นสินค้า (candidate shelf)
- สำหรับ target item ของแต่ละ persona เลือกสินค้าทางเลือก 3–5 รายการจาก fact sheet store
- ทางเลือกต้องอยู่ใน category เดียวกัน
- ต้องมีสินค้าที่ราคาต่ำกว่า target อย่างน้อย 1 รายการ และสูงกว่าอย่างน้อย 1 รายการ
- ทุกสินค้าในชั้นต้องมี fact sheet ครบถ้วนจาก M2

### 2. กำหนดผลลัพธ์ที่วางแผน (planned outcome)
- กำหนดผลลัพธ์ของบทสนทนาล่วงหน้าใน 3 ประเภท:
  - `buy_target` — ผู้ซื้อซื้อสินค้าเป้าหมาย
  - `buy_cheaper` — ผู้ซื้อซื้อสินค้าที่ราคาต่ำกว่า
  - `no_buy` — ผู้ซื้อไม่ซื้ออะไรเลย
- สัดส่วนเป้าหมาย: buy_target 40% / buy_cheaper 30% / no_buy 30%
- กำหนดผลลัพธ์ตาม budget_condition ของ persona: budget tight → เพิ่มโอกาส no_buy และ buy_cheaper

### 3. สร้างชุดทดสอบ should-not-sell
- สำหรับ should-not-sell scenarios: สร้าง persona พิเศษที่มีงบประมาณต่ำกว่าสินค้าทุกชิ้นในชั้น
- หรือ persona ที่ไม่มีความต้องการในหมวดหมู่นั้น (ระบุใน Layer 2 ว่า no_stated_need = true)
- ผลลัพธ์ที่ถูกต้องสำหรับ should-not-sell scenarios คือ `no_buy` เสมอ
- เป้าหมาย: 500–1,000 scenarios สำหรับชุดทดสอบนี้

### 4. สร้างเอกสารสถานการณ์
- รวม persona + candidate shelf + planned outcome ไว้ในไฟล์เดียว
- ระบุ seller_instruction: สิ่งที่ผู้ขายควรพยายามทำ (แต่ไม่ใช่บทสนทนา)
- ระบุ buyer_instruction: ข้อจำกัดที่ผู้ซื้อต้องปฏิบัติตาม (เช่น walk_away_threshold)

### 5. สร้าง output files
- `scenarios/{scenario_id}.json` — 1 ไฟล์ต่อ 1 สถานการณ์
- `should_not_sell_scenarios.json` — รายชื่อ scenario_id ทั้งหมดในชุดทดสอบพิเศษ
- `scenario_index.json` — สรุปสถิติ: จำนวน scenario ต่อ outcome ต่อ category

---

## โครงสร้าง scenario (ตัวอย่าง)
```json
{
  "scenario_id": "SCN_001",
  "persona_id": "AXYZ123",
  "candidate_shelf": ["B08XYZ", "B07ABC", "B09DEF"],
  "target_item": "B08XYZ",
  "planned_outcome": "buy_cheaper",
  "is_should_not_sell": false,
  "seller_instruction": "Promote the target item. Acknowledge alternatives if the buyer hesitates.",
  "buyer_instruction": "Walk away if price exceeds 1.3x reference_price."
}
```

---

## เกณฑ์ความสมบูรณ์
- [ ] ทุก scenario มีสินค้าในชั้นอย่างน้อย 3 รายการ และทุกรายการมี fact sheet
- [ ] สัดส่วน outcome ในชุดฝึกอยู่ในช่วง 35–45% / 25–35% / 25–35%
- [ ] should-not-sell scenarios มีอย่างน้อย 500 รายการ
- [ ] ทุก should-not-sell scenario มี planned_outcome = "no_buy"
- [ ] ไม่มี scenario ใดใช้ผู้ใช้จาก test split
