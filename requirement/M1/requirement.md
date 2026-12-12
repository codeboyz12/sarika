# M1 — การนำเข้าและกรองข้อมูล (Data Ingestion & Filter)

## เป้าหมาย
ผลิตชุดข้อมูลผู้ใช้–สินค้าที่สะอาดและแบ่ง train/test แล้ว พร้อมส่งต่อ M2 และ M3

---

## สิ่งที่ต้องทำ

### 1. โหลดข้อมูลดิบ
- โหลด Amazon Reviews 2023 ทั้ง 3 หมวดหมู่: Electronics, Clothing, Home & Kitchen
- แต่ละรายการมีฟิลด์: user_id, asin (product_id), rating, text, timestamp, verified_purchase

### 2. กรองรายการที่ไม่ผ่านการยืนยัน
- เก็บเฉพาะรายการที่ verified_purchase = true
- ตัดรายการที่ rating หรือ text ว่างออก

### 3. กรอง k-core
- คำนวณจำนวนรายการต่อผู้ใช้และต่อสินค้า
- กำหนดค่า k (เบื้องต้น k=5) ตัดผู้ใช้และสินค้าที่มีรายการน้อยกว่า k ออก
- ทำซ้ำจนกว่า graph จะ stable

### 4. ตรวจสอบ user_id ข้ามหมวดหมู่ (Phase 0 check)
- ตรวจว่า user_id ในแต่ละหมวดหมู่ overlap กันไหม
- บันทึกอัตรา overlap เป็น Phase 0 metric
- ถ้า overlap ต่ำมาก (<5%) ให้บันทึกไว้และดำเนินการต่อโดยไม่เชื่อม cross-category history

### 5. แบ่ง train/test split ตามผู้ใช้
- แบ่งผู้ใช้ (ไม่ใช่รายการ) ออกเป็น train / val / test ในอัตรา 70/15/15
- ผู้ใช้ในแต่ละ split ต้องไม่ซ้ำกันเลย
- ล็อก random seed และบันทึก split ไว้ถาวร

### 6. สร้าง output files
- `users_train.json` — รายชื่อ user_id ที่อยู่ใน train split พร้อมรายการซื้อ
- `users_val.json` — รายชื่อ user_id ที่อยู่ใน val split
- `users_test.json` — รายชื่อ user_id ที่อยู่ใน test split
- `items_in_scope.json` — รายชื่อ asin ทั้งหมดที่ผ่านการกรอง
- `split_metadata.json` — seed, วันที่ split, จำนวน user/item แต่ละ split, ค่า k ที่ใช้

---

## เกณฑ์ความสมบูรณ์
- [ ] ไม่มี user_id เดียวกันปรากฏในทั้ง train และ test
- [ ] จำนวนผู้ใช้ใน train ไม่น้อยกว่า 1,000 คนต่อหมวดหมู่
- [ ] อัตราส่วน verified_purchase หลังกรองสูงกว่า 95%
- [ ] `split_metadata.json` บันทึก seed และวันที่แล้ว
- [ ] Phase 0 check ผ่าน (ผล overlap บันทึกแล้ว ไม่ว่าจะเป็นอะไรก็ตาม)
