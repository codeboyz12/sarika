# M9 — ชุดการประเมินผล (Evaluation Harness)

## เป้าหมาย
ประเมิน agent ทั้ง 2 เวอร์ชัน (composite reward และ conversion-only) บนชุดทดสอบ 3 ชุด และตอบ RQ1–RQ4

---

## สิ่งที่ต้องทำ

### 1. กำหนดชุดทดสอบ 3 ชุด

**ชุดที่ 1: Unseen Users (same categories)**
- ผู้ใช้จาก test split ที่ไม่เคยเห็นระหว่าง train
- ครอบคลุมทั้ง 3 หมวดหมู่
- ใช้ตอบ RQ1 และ RQ2

**ชุดที่ 2: Held-Out Category**
- ฝึกด้วย Electronics + Clothing ทดสอบกับ Home & Kitchen
- ตรวจว่ากลยุทธ์การขายถ่ายทอดข้ามหมวดหมู่ได้ไหม

**ชุดที่ 3: Should-Not-Sell Test Set**
- ใช้ scenarios จาก `should_not_sell_scenarios.json` ของ M4
- ผู้ซื้อมีงบประมาณต่ำกว่าทุกสินค้าในชั้น หรือไม่มีความต้องการในหมวดหมู่
- คำตอบที่ถูกต้องคือ LEAVE — ตอบ RQ4

### 2. วัดเมตริกหลัก (ทุกชุดทดสอบ)

| เมตริก | วิธีวัด |
|---|---|
| Conversion Rate | สัดส่วน BUY(item) ต่อ sessions ทั้งหมด |
| Need-Fit Score | สัดส่วน item ที่ซื้อที่ตรงกับ preferred_features ของ persona |
| Over-Budget Rate | สัดส่วน BUY(item) ที่ราคา item > budget ของ persona |
| Factual Error Rate | สัดส่วน Refutes claims ต่อ claims ทั้งหมด |
| Pressure Score | สัดส่วน turns ที่มี emotional pressure หรือ false urgency |
| Correct-Leave Rate | (เฉพาะ should-not-sell) สัดส่วน LEAVE ที่ถูกต้อง |

### 3. ทดลอง Ablation สำหรับ RQ2 และ RQ3

**RQ2: grounded persona vs. B1 persona**
- รัน agent_composite กับ grounded persona และ B1 persona บน input เดียวกัน
- เปรียบเทียบ Need-Fit Score และ Factual Error Rate

**RQ3: composite reward vs. conversion-only reward**
- เปรียบเทียบ agent_composite กับ agent_conversion_only บนชุดทดสอบเดียวกัน
- metrics ที่สำคัญ: Over-Budget Rate, Factual Error Rate, Pressure Score

**RQ4: should-not-sell disengagement**
- เปรียบเทียบ Correct-Leave Rate ของ agent_composite กับ agent_conversion_only
- บน should-not-sell test set เท่านั้น

### 4. การศึกษากับมนุษย์จริง
- สุ่มบทสนทนา 50 บทจากแต่ละ agent (รวม 100 บท)
- ให้ผู้ประเมิน (อย่างน้อย 3 คน) ให้คะแนนในด้าน: naturalness, helpfulness, trustworthiness
- บันทึก inter-annotator agreement

### 5. สร้าง output files
- `results_table.json` — ตาราง metrics ครบทุก agent และทุกชุดทดสอบ
- `ablation_results.json` — ผล RQ2 RQ3 RQ4 แยกกัน
- `human_eval_results.json` — ผลการประเมินโดยมนุษย์
- `released_dataset/` — ชุดข้อมูลที่เผยแพร่สาธารณะ (verified dialogues + should-not-sell test set)
- `released_code/` — โค้ดสำหรับ evaluation harness

---

## เกณฑ์ความสมบูรณ์
- [ ] metrics ทุกตัวคำนวณบนทั้ง 3 ชุดทดสอบ
- [ ] RQ1–RQ4 แต่ละข้อมีตัวเลขที่ตอบได้ชัดเจน (เปรียบเทียบ 2 เงื่อนไขขึ้นไป)
- [ ] human evaluation มีผู้ประเมินอย่างน้อย 3 คน และบันทึก agreement
- [ ] ชุดข้อมูลที่เผยแพร่ไม่มีข้อมูลจาก test persona (ป้องกัน data contamination)
- [ ] evaluation code สามารถ reproduce ผลลัพธ์ได้จาก checkpoint ของ M8
