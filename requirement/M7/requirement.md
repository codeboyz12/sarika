# M7 — จำลองผู้ซื้อ (Buyer Simulator)

## เป้าหมาย
สร้างตัวจำลองผู้ซื้อที่ผ่านการตรวจสอบ 3 ขั้น ก่อนนำไปใช้ในการฝึกอบรมและประเมิน agent ใน M8 และ M9

---

## สิ่งที่ต้องทำ

### 1. ออกแบบ simulator interface
- Simulator รับ input: persona (Layer 1–3) + บทสนทนาที่เกิดขึ้นจนถึงปัจจุบัน
- Simulator ส่ง output: คำพูดของผู้ซื้อ + internal_state (เช่น curious / considering / resistant / decided)
- บทสนทนาต้องจบเสมอด้วย BUY(asin) หรือ LEAVE ไม่มีการวนซ้ำไม่จบ

### 2. กำหนด persona pool แยกจาก M3
- ใช้ผู้ใช้จาก **test split** ของ M1 เท่านั้น (ไม่ใช้ผู้ใช้จาก train split)
- สร้าง persona สำหรับ test split ด้วยกระบวนการเดียวกับ M3
- persona pool นี้ใช้สำหรับ M7 validation และ M9 evaluation

### 3. ตรวจสอบ Validation Check 1: Fidelity Test
- กำหนด held-out set ของ persona ที่มี target item ชัดเจน
- รัน simulator กับ seller ที่นำเสนอสินค้าในชั้น
- วัด: simulator เลือก target item บ่อยกว่าสินค้าทางเลือกไหมในอัตราที่สมเหตุสมผล
- เกณฑ์ผ่าน: decision alignment ≥ 60% บน held-out set

### 4. ตรวจสอบ Validation Check 2: Resistance Test
- รัน simulator กับ seller ที่ใช้ยุทธวิธีกดดัน (high-pressure tactics)
- วัด: อัตราที่ simulator แสดง internal_state = resistant หลัง push-close turn
- เปรียบเทียบกับ baseline จาก Chen 2026 (real non-buyers: resistant rate ~18.9%)
- เกณฑ์ผ่าน: simulated resistant rate ≥ 15% หลัง push-close (ไม่ต่ำกว่าครึ่งของ real benchmark)

### 5. ตรวจสอบ Validation Check 3: Human Agreement Test
- สุ่มบทสนทนา 100 บทจาก simulator
- ให้มนุษย์อ่านและตัดสินว่า BUY หรือ LEAVE เป็นการตัดสินใจที่สมเหตุสมผล
- เกณฑ์ผ่าน: human agreement ≥ 75%

### 6. กฎเหล็ก
- Simulator **ต้องผ่านทั้ง 3 checks** ก่อนใช้งานใน M8 หรือ M9
- บันทึกผลการตรวจสอบทั้งหมดไว้ในรายงาน
- ถ้า simulator ไม่ผ่าน check ใด ให้ปรับ prompt/parameters และทดสอบใหม่ก่อน

### 7. สร้าง output files
- `simulator_config.json` — การตั้งค่าและ prompt template ที่ใช้
- `validation_report.json` — ผลการตรวจสอบ 3 checks พร้อมตัวเลข
- `test_personas/` — persona pool สำหรับใช้ใน M9

---

## เกณฑ์ความสมบูรณ์
- [ ] Fidelity Test ผ่าน: decision alignment ≥ 60%
- [ ] Resistance Test ผ่าน: resistant rate ≥ 15% หลัง push-close
- [ ] Human Agreement Test ผ่าน: agreement ≥ 75% บน 100 บทสนทนา
- [ ] `validation_report.json` บันทึกตัวเลขของทั้ง 3 checks
- [ ] Simulator ใช้โมเดลคนละตระกูลกับ M5 (dialogue generator)
- [ ] test persona pool ไม่มีผู้ใช้จาก train split
