# M2 — เอกสารข้อมูลสินค้า (Fact Sheet Builder)

## เป้าหมาย
ผลิต fact sheet 1 ชุดต่อ 1 สินค้า โดยทุก field มี ID ที่อ้างอิงได้ ใช้โดย M5 (ผู้ขายอ้างอิง) และ M6 (ตรวจสอบความถูกต้อง)

---

## สิ่งที่ต้องทำ

### 1. รวบรวม metadata จาก Amazon
- ดึง price, title, description, features (bullet points), details จาก Amazon item metadata
- เก็บเฉพาะ asin ที่อยู่ใน `items_in_scope.json` จาก M1

### 2. เสริมข้อมูลอิเล็กทรอนิกส์จาก Open Icecat
- จับคู่สินค้า Electronics กับ Open Icecat ผ่าน UPC หรือ brand+model
- บันทึกอัตรา match (Phase 0 metric) — ถ้าต่ำกว่า 30% ให้แจ้งเตือน
- ดึง spec fields เช่น battery_life, screen_size, processor_speed, weight

### 3. เสริมข้อมูลของใช้ในบ้านจาก Amazon Berkeley Objects (ABO)
- จับคู่สินค้า Home & Kitchen กับ ABO ผ่าน asin หรือ item_id
- ดึง fields เช่น material, color, item_dimensions, item_weight

### 4. สร้าง fact sheet แบบมีโครงสร้าง
- รวม fields ทั้งหมดเข้าด้วยกัน ไม่ซ้ำกัน
- กำหนด field_id ให้แต่ละ field เช่น `field_01: price = 1290`, `field_02: battery_life = 12h`
- field_id ต้องคงที่ตลอด — ห้ามเปลี่ยนหลังจากสร้างแล้ว

### 5. ตรวจสอบความสมบูรณ์
- นับจำนวน field ต่อสินค้า
- กำหนด threshold ขั้นต่ำ (เช่น ต้องมีอย่างน้อย 5 fields)
- สินค้าที่มี field น้อยกว่า threshold ให้ตัดออกจาก scope และบันทึกเหตุผล

### 6. สร้าง output files
- `fact_sheets/{asin}.json` — 1 ไฟล์ต่อ 1 สินค้า
- `fact_sheet_index.json` — รายชื่อ asin ทั้งหมดที่มี fact sheet พร้อม field count
- `completeness_report.json` — สถิติ: อัตรา Icecat match, อัตรา ABO match, จำนวนสินค้าที่ถูกตัด

---

## โครงสร้าง fact sheet (ตัวอย่าง)
```json
{
  "asin": "B08XYZ",
  "title": "Samsung Galaxy Tab S9",
  "category": "Electronics",
  "fields": {
    "field_01": {"name": "price", "value": "12900", "unit": "THB", "source": "amazon_metadata"},
    "field_02": {"name": "battery_life", "value": "12", "unit": "hours", "source": "icecat"},
    "field_03": {"name": "screen_size", "value": "11", "unit": "inch", "source": "icecat"}
  }
}
```

---

## เกณฑ์ความสมบูรณ์
- [ ] ทุก asin ใน `items_in_scope.json` มี fact sheet หรือมีเหตุผลที่ถูกตัดออก
- [ ] field_id ไม่ซ้ำกันภายใน fact sheet เดียวกัน
- [ ] `completeness_report.json` บันทึกอัตรา match ของ Icecat และ ABO
- [ ] สินค้าที่ผ่านต้องมีอย่างน้อย 5 fields
- [ ] ไม่มี field ที่ค่าว่างหรือ null ใน fact sheet ที่ผ่าน
