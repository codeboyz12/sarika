# Sarika — Grounded persona-driven dialogue data for sales persuasion agents

Research pipeline สำหรับสร้างและประเมิน **AI sales agent ที่ยึดหลักฐานและไม่กดดันผู้ซื้อ** บนข้อมูล Amazon Reviews 2023 (Electronics, Clothing, Home & Kitchen)

---

## ที่มาและความสำคัญ

ข้อมูลสำหรับฝึก AI ขายของในปัจจุบันมีจุดอ่อน 2 เรื่องที่วัดได้

- **ประมาณ 48%** ของประโยคที่ AI อ้างข้อมูลสินค้า มีการอ้างผิดอย่างน้อยหนึ่งจุด แม้ใช้วิธี in-context ที่ดีที่สุดที่เคยเผยแพร่ (Cite Before You Speak, Amazon Research, arXiv 2025)
- เมื่อให้ LLM อีกตัวสวมบทเป็นลูกค้าเพื่อทดสอบ AI ขายของ ลูกค้าปลอมนี้ **ปฏิเสธการขายน้อยกว่าลูกค้าจริงราวครึ่งหนึ่ง** ผลคือ AI ที่ฝึกกับลูกค้าปลอมเหล่านี้เห็นตัวเลขปิดการขายสูงกว่าที่จะเจอในสภาพจริง (Simulated Customers Never Walk Away, Chen et al., 2026)

ข้อมูลฝึกชุดเดิมมองไม่เห็นปัญหาทั้งสองนี้ AI จึงถูกฝึกจนรายงานว่าขายเก่ง ทั้งที่ยังพูดสิ่งที่ตรวจไม่ได้กับลูกค้าจำลองที่ยอมแพ้เร็วเกินจริง

**โครงการนี้สร้างชุดข้อมูลบทสนทนาการขายสาธารณะ** ที่แก้ทั้งสามจุดที่งานก่อนหน้ายังไม่เคยแก้พร้อมกัน ลูกค้ามาจากประวัติการซื้อจริง คำอ้างของผู้ขายถูกตรวจกับ fact sheet ที่ระดับประโยค และคะแนนรางวัลไม่ได้ให้แค่ตอนปิดการขาย

---

## คำถามวิจัย

| # | คำถาม | วิธีทดสอบ |
|---|---|---|
| **RQ1** | โปรไฟล์ลูกค้าจากประวัติการซื้อจริง หลากหลายและสมจริงกว่าโปรไฟล์ที่ LLM แต่งเองหรือไม่? | เทียบกับ Nemotron-Personas และ PersonaHub ผ่าน generator ตัวเดียวกัน + human rating |
| **RQ2** | การฝึกบนบทสนทนาที่ตรวจข้อเท็จจริงแล้ว ทำให้ตรงความต้องการลูกค้ามากขึ้นและข้อมูลผิดน้อยลง ที่ยอดปิดการขายเท่ากันหรือไม่? | เทียบกับ zero-shot LLM, CSI-style prompting และข้อมูลแบบ PersuGPT |
| **RQ3** | คะแนนที่วัดแค่ปิดการขายได้ ผลักให้ AI ขายเกินงบและเร่งเร้าปลอมหรือไม่? | Ablation โดยตรง: composite reward vs. conversion-only reward สถาปัตยกรรมและข้อมูลเดียวกัน |
| **RQ4** | กลยุทธ์ที่เรียนรู้ ใช้กับสินค้าหมวดใหม่ที่ไม่เคยเห็นตอนฝึกได้ไหม? | Leave-one-category-out ระหว่าง Electronics, Clothing, Home & Kitchen |

---

## Code ใน repository นี้ทำอะไร

Pipeline 9 โมดูลที่รันต่อเนื่องกัน แต่ละโมดูลอ่าน output ของโมดูลก่อนหน้า

| โมดูล | หน้าที่ | สถานะ |
|---|---|---|
| **M1** | Data ingestion & filtering — อ่านรีวิว Amazon → verified-purchase → k-core → แบ่ง train/val/test ตามผู้ใช้ | ✓ เสร็จ |
| **M2** | Fact sheet builder — สร้าง fact sheet ต่อ ASIN จาก metadata + ABO ทุก field มี `field_id` | ✓ เสร็จ |
| **M3** | Persona builder — โปรไฟล์ 3 ชั้น (สังเกต / อนุมานพร้อมหลักฐาน / กำหนดจาก OPeRA & Twin-2K-500) | กำลังทำ |
| **M4** | Scenario planner — เลือก target + candidate shelf + planned outcome | — |
| **M5** | Dialogue generator — สร้างบทสนทนาจาก scenario (batch) | — |
| **M6** | Quality checker — ตรวจทุก atomic claim: Supports / Refutes / NEI กับ fact sheet; Refutes → ตัด | — |
| **M7** | Buyer simulator — validate ก่อนใช้ ต้องผ่าน 3 checks (fidelity / resistance / human agreement) | — |
| **M8** | Agent training — SFT → simulation-based preference optimisation ด้วย composite reward vs. conversion-only | — |
| **M9** | Evaluation harness — intrinsic + extrinsic + human study + should-not-sell set | — |

**หลักการที่บังคับทั้ง pipeline**:
- รันทุกอย่างใน **Docker** — dependency, Python version, base image pin ไว้หมด
- ทุก LLM call ผ่าน `CachedLLMClient` — เรียกซ้ำได้ผลเดิม
- ทุก output มี metadata: git commit hash, seed, config, timestamp
- แบ่ง train/val/test ตาม**ผู้ใช้** — test users ห้ามปรากฏใน M3–M6 และ M8
- M5 generator, M6 judge, M7 simulator ต้องเป็นคนละ model family
- ทุกการเปลี่ยนแปลงผ่าน Pull Request ไม่ commit ตรงเข้า `main`

ผลลัพธ์ปัจจุบัน: ผู้ใช้ 14,980 คน, ประวัติการซื้อ 245,570 รายการ, fact sheet 157,253 ชิ้น (ครอบคลุม 99.86%)

---

## เอกสารประกอบ

- [`architecture.md`](architecture.md) — DAG, data layout, run config, source layout
- [`requirement/Mx/requirement.md`](requirement/) — spec ของแต่ละโมดูล
- [`reports/`](reports/) — รีพอร์ตสรุปแต่ละโมดูลที่เสร็จแล้ว
- [`CHANGELOG.md`](CHANGELOG.md) — การเปลี่ยนแปลงสำคัญของ pipeline

## การรัน

```bash
docker build -t sarika .
docker run --rm -v $(pwd)/data:/data sarika python -m src.orchestrator run --module M1
```

---

## ผู้พัฒนา

Chanut Sunatho — Applied Computer Science
ที่ปรึกษา: Asst. Prof. Dr. Peerasak Intarapaiboon
