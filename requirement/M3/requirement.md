# M3 — สร้างโปรไฟล์ผู้ซื้อ (Persona Builder)

## เป้าหมาย
ผลิตโปรไฟล์ผู้ซื้อ 3 ชั้นต่อ 1 ผู้ใช้ โดยแต่ละชั้นระบุระดับความแน่ใจ ใช้โดย M4 (วางแผนสถานการณ์) และ M7 (สอบเทียบ simulator)

---

## สิ่งที่ต้องทำ

### 1. กำหนดสินค้าเป้าหมาย
- สำหรับผู้ใช้แต่ละคน เลือก 1 สินค้าจากประวัติการซื้อเป็น "สินค้าเป้าหมาย" (target item)
- ซ่อนรีวิวของสินค้าเป้าหมายก่อนสร้าง Layer 2 — ห้ามให้ LLM เห็นรีวิวของสินค้าที่กำลังจะขาย

### 2. สร้าง Layer 1: ข้อมูลที่สังเกตได้จากข้อมูลโดยตรง
- target item (asin, category, title)
- reference_price: ราคาของสินค้าเป้าหมาย
- purchase_count: จำนวนสินค้าที่ซื้อทั้งหมด
- categories_purchased: หมวดหมู่ที่เคยซื้อ
- ไม่มีการอนุมานใด ๆ ในชั้นนี้

### 3. สร้าง Layer 2: ข้อมูลที่อนุมานจากรีวิว (พร้อมหลักฐาน)
- ส่งรีวิวที่เหลือ (ไม่รวมรีวิวสินค้าเป้าหมาย) ให้ LLM สรุปเป็น preference fields
- fields ที่ต้องมี: preferred_features, dislikes, typical_use_case, quality_priority
- ทุก field ต้องอ้างอิง review_id และ quote จากรีวิวจริง
- ถ้า LLM ไม่มีหลักฐานพอ ให้ใส่ค่า null และ confidence = "low" แทนที่จะเดา

### 4. สร้าง Layer 3: ข้อมูลที่กำหนดจากการแจกแจงกลุ่มประชากร
- สุ่มค่าต่อไปนี้จากการแจกแจงที่สอบเทียบกับ OPeRA และ Twin-2K-500:
  - decision_style: rational / dependent / intuitive
  - openness_to_conversation: low / medium / high
  - price_sensitivity: low / medium / high
  - walk_away_threshold: อัตราส่วนเทียบกับ reference_price (เช่น 1.2x)
- บันทึกว่าสุ่มจาก distribution ไหนและ seed ที่ใช้

### 5. กำหนดเงื่อนไขงบประมาณ (budget_condition)
- กำหนด budget_condition เป็น: tight / fit / loose ตามสัดส่วนที่กำหนดไว้ล่วงหน้า (เช่น 30/40/30)
- ห้ามอนุมาน budget จากราคาสินค้าที่ซื้อ — กำหนดตรง ๆ และบันทึกว่ากำหนดด้วย rule ไหน

### 6. สร้างโปรไฟล์ชุดเปรียบเทียบ (Baseline B1)
- สร้างโปรไฟล์ทางเลือกสำหรับผู้ใช้คนเดิม โดยให้ LLM สร้างโปรไฟล์โดยไม่ใช้ประวัติการซื้อ
- ใช้เฉพาะ category และ target item เป็น input (เหมือนกับงานก่อนหน้า)
- เก็บคู่ (grounded persona, B1 persona) ไว้สำหรับการทดลอง RQ1

### 7. สร้าง output files
- `personas/{user_id}.json` — 1 ไฟล์ต่อ 1 ผู้ใช้
- `personas_b1/{user_id}.json` — baseline persona สำหรับผู้ใช้คนเดิม

---

## โครงสร้าง persona (ตัวอย่าง)
```json
{
  "user_id": "AXYZ123",
  "target_item": "B08XYZ",
  "layer_1": {
    "reference_price": 12900,
    "purchase_count": 23,
    "categories_purchased": ["Electronics", "Clothing"]
  },
  "layer_2": {
    "preferred_features": {"value": "lightweight, long battery", "evidence": "review_#12: 'perfect for travel'"},
    "dislikes": {"value": "bulky devices", "evidence": "review_#7: 'too heavy to carry'"},
    "quality_priority": {"value": "durability", "confidence": "medium", "evidence": "review_#15"}
  },
  "layer_3": {
    "decision_style": "rational",
    "price_sensitivity": "medium",
    "walk_away_threshold": 1.3,
    "distribution_source": "OPeRA_2024",
    "seed": 42
  },
  "budget_condition": "fit",
  "budget_condition_rule": "assigned_30_40_30_distribution"
}
```

---

## เกณฑ์ความสมบูรณ์
- [ ] ทุก Layer 2 field มี evidence อ้างอิง หรือ confidence = "low" ถ้าไม่มีหลักฐาน
- [ ] รีวิวของ target item ไม่ปรากฏใน input ของ Layer 2
- [ ] Layer 3 ทุก field ระบุ distribution_source และ seed
- [ ] budget_condition ระบุ rule ที่ใช้กำหนด ไม่ใช่อนุมานจากราคา
- [ ] ทุกผู้ใช้ใน train split มีทั้ง grounded persona และ B1 persona
