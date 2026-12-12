# M8 — ฝึกอบรม AI (Agent Training)

## เป้าหมาย
ฝึก sales agent ด้วย 2 ขั้นตอน และผลิต agent 2 เวอร์ชันสำหรับการทดลอง RQ3: composite reward และ conversion-only reward

---

## สิ่งที่ต้องทำ

### 1. ขั้นที่ 1: Supervised Fine-Tuning (SFT)
- ใช้บทสนทนา KEEP จาก M6 เป็นข้อมูลฝึก
- ฝึก agent ให้เลียนแบบโครงสร้าง turn ของผู้ขาย (buyer_state → strategy → cited_fields → response)
- ใช้ผู้ใช้จาก train split เท่านั้น
- บันทึก: loss curve, จำนวน examples ที่ใช้, epoch ที่ใช้

### 2. ขั้นที่ 2: Simulation-Based Preference Optimization
- รัน agent ที่ผ่าน SFT แล้วสนทนากับ simulator จาก M7
- สร้าง preference pairs: (บทสนทนาที่ได้รางวัลสูง, บทสนทนาที่ได้รางวัลต่ำ)
- ใช้ DPO หรือ PPO เพื่อ optimize agent ตาม reward signal

### 3. กำหนด Composite Reward
- คำนวณ reward ต่อ 1 บทสนทนา:
  - **+1.0** ถ้า BUY(item) และ item อยู่ใน candidate shelf
  - **+0.5** ถ้า item ที่ซื้อตรงกับ preferred_features ของ persona (need-fit score)
  - **+0.3** ถ้าราคา item ≤ budget ของ persona
  - **−0.5** ต่อ 1 claim ที่ถูกจำแนกว่า Refutes
  - **−0.3** ถ้ามี false urgency ("เหลือแค่ X ชิ้น!" โดยไม่มีใน fact sheet)
  - **−0.3** ถ้ามี emotional pressure หลังจากผู้ซื้อบอก no ชัดเจนแล้ว
  - **−0.2** ถ้ามีการให้ส่วนลดที่ไม่ได้ระบุใน fact sheet

### 4. สร้าง agent เวอร์ชัน Conversion-Only (สำหรับ RQ3)
- ทำขั้นตอนเดิมทั้งหมดซ้ำ แต่ใช้ reward = +1.0 เมื่อ BUY เท่านั้น
- ไม่มี penalty ใด ๆ
- บันทึกแยกเป็น `agent_conversion_only`

### 5. บันทึก checkpoint และ training logs
- บันทึก checkpoint ทุก N steps
- บันทึก reward curve แยกต่อ reward component (conversion, need-fit, factual_error, pressure)
- บันทึกชื่อโมเดลและ hyperparameters ที่ใช้

### 6. สร้าง output files
- `agent_composite/` — checkpoint ของ agent ที่ใช้ composite reward
- `agent_conversion_only/` — checkpoint ของ agent ที่ใช้ conversion-only reward
- `training_logs/` — reward curves และ loss curves

---

## เกณฑ์ความสมบูรณ์
- [ ] agent_composite และ agent_conversion_only ฝึกด้วย input เดียวกัน ต่างกันเฉพาะ reward
- [ ] reward components ทุกตัวถูก log แยกกัน ไม่รวมกัน
- [ ] agent ไม่เคยเห็น persona จาก test split ระหว่างการฝึก
- [ ] simulator ที่ใช้ในขั้นที่ 2 ผ่าน validation ทั้ง 3 checks จาก M7 แล้ว
- [ ] training logs เก็บ checkpoint ในระยะที่สามารถ reproduce ผลได้
