# M3 — Design: Persona Builder

อ้างอิง: `requirement/M3/requirement.md`, `architecture.md` (§3, §4, §6–8), output ของ M1 v2 และ M2 v1 (`CHANGELOG.md`)

---

## 1. ขอบเขต
M3 สร้าง persona 3 ชั้นต่อผู้ใช้ 1 คน และ persona ชุดเปรียบเทียบ B1 ของคนเดียวกัน ให้ M4 (scenario) และ M7 (simulator) ใช้
- ทำเฉพาะผู้ใช้ **train และ val** (12,733 คน) โดย **ไม่แตะ test** เพราะ M7 จะสร้าง persona ของ test เองด้วยกระบวนการเดียวกัน (กฎ data leakage)
- **ใช้ LLM** เฉพาะ Layer 2 และ B1 อย่างละ 1 call ต่อคน ทุก call ผ่าน `CachedLLMClient`
- **ไม่ใช้ LLM** ใน Layer 1 (ดึงจากข้อมูล), Layer 3 (สุ่มจาก Twin-2K-500 ด้วย seed) และ `budget_condition` (กำหนดด้วย quota)
- M3 เป็นโมดูลแรกที่เรียก LLM จึงต้องสร้าง `src/common/llm_client.py` และ `llm_cache.py` ตาม architecture §4 ด้วย
- **โมเดลเลือกด้วย pilot เทียบโมเดล** กับชุดคำตอบอ้างอิงที่คนทำ (§4.8) ไม่เลือกล่วงหน้า

## 2. ข้อเท็จจริงที่วัดจากข้อมูลจริง (2026-12-15)

| | train | val |
|---|---:|---:|
| ผู้ใช้ | 10,486 | 2,247 |
| รายการซื้อต่อคน (min / median / p90 / max) | 5 / 11 / 34 / 600 | 5 / 11 / 34 / 176 |
| ความยาวรีวิวต่อคน, ตัวอักษร (median / p90 / max) | 1,814 / 7,805 / 176,775 | 1,854 / 7,904 / 76,849 |
| สินค้าที่มีราคาต่อคน (median) | 8 | 8 |
| **ผู้ใช้ที่ไม่มีสินค้ามีราคาเลย** | **30** | **1** |
| หมวดต่อคน (median / p90) | 1 / 3 | 1 / 3 |

- ไม่มีผู้ใช้ที่ซื้อ `parent_asin` เดียวกันซ้ำ
- **รีวิวอยู่ใน `users_*.json` ของ M1 แล้ว** (`review_id`, `title`, `text`, `rating`, `timestamp`) จึงไม่ต้องอ่านข้อมูลดิบ
- รีวิวสำหรับ Layer 2 ถ้าจำกัดไม่เกิน 12,000 ตัวอักษรต่อคน: train ราว 8.7M token (ถูกตัด 594 คน), val ราว 1.9M token (ถูกตัด 131 คน) โดยประมาณจากจำนวนตัวอักษร ÷ 4

### แหล่งการแจกแจงของ Layer 3
| แหล่ง | ขนาด | สิ่งที่ใช้ได้ | License |
|---|---|---|---|
| Twin-2K-500 (Toubia et al., 2025, *Marketing Science* 44(6)) | ผู้ตอบ 2,058 คน (ตัวอย่างตัวแทนของสหรัฐ), CSV 5.5 MB | tightwad–spendthrift (QID31, 1–11), Big Five แบบ BFI-44 (QID25), need for cognition (QID26, 18 ข้อ), maximization (QID239, 6 ข้อ) | CC BY 4.0 |
| OPeRA (Wang et al., ACL 2026) | ผู้ใช้ราว 51–66 คน | Big Five (IPIP-50), ข้อคำถามสไตล์การช้อป 12 ข้อ | CC BY 4.0, research only |

- **ไม่มีแหล่งใดวัด decision style (rational / dependent / intuitive) หรือ walk-away threshold โดยตรง** จึงต้องใช้ตัวแทน (proxy) และสมมติฐานที่ระบุชัดใน output (§4.4)
- ชื่อ scale ใน catalog ของ Twin เป็นการระบุจากข้อความคำถาม ไม่มี label เป็นทางการ และมี QID ซ้ำบางตัว ต้องตรวจชื่อคอลัมน์จริงตอนโหลด (T04)

## 3. Input และ Config

| รายการ | ที่อยู่ |
|---|---|
| ผู้ใช้และรีวิว | `{outputs}/m1/v{M1.version}/users_{train,val}.json` |
| ราคาและชื่อสินค้า | `{outputs}/m2/v{M2.version}/fact_sheet_index.json`, `fact_sheets/{asin}.json` |
| Twin-2K-500 | `{raw}/twin2k500/wave1_3_response.csv` |
| LLM cache | `{cache}/` (architecture §4) |

```json
"M3": {
  "version": 1,
  "m1_version": 2, "m2_version": 1,
  "splits": ["train", "val"],
  "llm_model": "<เลือกจาก pilot ใน T11>",
  "llm_provider": "<anthropic | openai_compatible>",
  "pilot_candidates": ["<open-weight checkpoint, D12>", "claude-haiku-5-5", "claude-sonnet-5-5"],
  "llm_effort": "low",
  "llm_concurrency": 8,
  "max_review_chars": 12000,
  "budget_ratio": {"tight": 0.3, "fit": 0.4, "loose": 0.3},
  "twin_file": "twin2k500/wave1_3_response.csv",
  "walk_away_ranges": {"high": [1.00, 1.10], "medium": [1.10, 1.25], "low": [1.25, 1.50]}
}
```

## 4. Processing Flow
```
ต่อผู้ใช้ (เรียงตาม user_id):
  Target   ซื้อล่าสุดที่ M2 มีราคา (ไม่มี → ตัดออกพร้อมเหตุผล)
  Layer 1  ดึงจาก M1 + M2 (ไม่มี LLM)
  Layer 2  รีวิวอื่นทั้งหมด ยกเว้นของ target → LLM → ตรวจ quote กับรีวิวจริง
  Layer 3  สุ่มผู้ตอบ Twin 1 คน (seed) → แปลงคำตอบเป็น trait ด้วย rule
  Budget   quota 30/40/30 สุ่มลำดับด้วย seed
  B1       LLM จาก category + target เท่านั้น
เขียนลง v{n}.tmp/ → validate → m3.done → rename เป็น v{n}/
```

### 4.1 Target item
- เลือก purchase ที่ `timestamp` ล่าสุด ซึ่ง `parent_asin` อยู่ใน fact sheet ของ M2 และ `has_price = true` (ถ้าเวลาเท่ากัน เรียงด้วย `review_id`)
- รีวิวทุกชิ้นที่ Layer 2 เห็นจึงเขียน **ก่อน** การซื้อ target ไม่มีข้อมูลจากอนาคต
- ผู้ใช้ที่ไม่มีสินค้ามีราคา (train 30, val 1) → ตัดออกด้วยเหตุผล `no_priced_purchase` (D5)

### 4.2 Layer 1 (ไม่มีการอนุมาน)
- `target_item`: `asin` (= `parent_asin` ตาม key ของ M2), `category`, `title` จาก fact sheet
- `reference_price`: ค่า `price` ของ fact sheet (USD, ทศนิยม 2 ตำแหน่ง) พร้อม `price_field_id` เพื่ออ้างอิงย้อนกลับ
- `purchase_count`: จำนวน purchase ทั้งหมดใน M1 (รวม target)
- `categories_purchased`: หมวดที่เคยซื้อ เรียงตามชื่อ

### 4.3 Layer 2 (LLM + หลักฐาน)
- **Input**:
  - รีวิวของผู้ใช้ทั้งหมด **ยกเว้นรีวิวของ target** เรียงจากใหม่ไปเก่า
  - ถ้ายาวเกิน `max_review_chars` ตัดรีวิวเก่าออกทั้งชิ้น ไม่ตัดกลางรีวิว
  - แต่ละรีวิวแสดง `review_id`, หมวด, ชื่อสินค้า (จาก M2 ถ้ามี), rating, title, text
  - ข้อความรีวิวถอด HTML entity และเปลี่ยนแท็ก `<br>`/`<br />` เป็นขึ้นบรรทัดใหม่ (8.8% ของรีวิวมีแท็กนี้, #56) ข้อความอื่นในวงเล็บแหลมคงไว้ — LLM, ตัวตรวจ quote และ annotator เห็นข้อความเดียวกัน
- **Output** (structured output ด้วย JSON schema) แต่ละ field ต่อไปนี้: `preferred_features`, `dislikes`, `typical_use_case`, `quality_priority`
  ```json
  {"value": "lightweight, long battery" | null,
   "confidence": "high" | "medium" | "low",
   "evidence": [{"review_id": "877bc0b2e30e0a99", "quote": "perfect for travel"}]}
  ```
- **ตรวจหลักฐานด้วยโค้ด** (ไม่เชื่อ LLM):
  - `review_id` ต้องอยู่ในรีวิวที่ส่งเข้าไป
  - `quote` ต้องเป็น substring ของ title หรือ text ของรีวิวนั้นจริง เทียบหลังรวมช่องว่างและไม่สนตัวพิมพ์
  - หลักฐานที่ไม่ผ่านถูกตัดทิ้ง ถ้า field ไม่เหลือหลักฐานเลย → `value: null`, `confidence: "low"` และนับใน report
- persona เก็บ `layer2_review_ids` (รีวิวที่ส่งเข้า LLM จริง) และ `layer2_truncated` เพื่อให้ validator ตรวจย้อนได้

### 4.4 Layer 3 (สุ่ม ไม่อนุมาน)
- **วิธีสุ่ม**: ต่อผู้ใช้ สุ่มผู้ตอบ Twin-2K-500 1 คน (`twin_pid`) จากผู้ที่ตอบข้อที่ใช้ครบ ด้วย `make_rng(seed, "m3.layer3|{user_id}")` แล้วแปลงคำตอบด้วย rule คงที่ ทำให้ trait ของ persona สัมพันธ์กันแบบคนจริง
- **Rule แปลงคำตอบ**:

  | trait | rule | ประเภทแหล่ง |
  |---|---|---|
  | `price_sensitivity` | QID31: 1–4 (tightwad) → high, 5–7 → medium, 8–11 (spendthrift) → low | วัดโดยตรง |
  | `openness_to_conversation` | ค่าเฉลี่ย extraversion 8 ข้อของ BFI-44 (กลับข้อ reverse): < 2.5 → low, 2.5–3.5 → medium, > 3.5 → high | proxy |
  | `decision_style` | need for cognition ≥ 3.5 → rational; ไม่ถึงแต่ maximization ≥ 3.0 → dependent (อยากได้ดีที่สุดแต่ไม่อยากคิดเอง จึงพึ่งคนอื่นหรือรีวิว); นอกนั้น → intuitive | **proxy ต้องอนุมัติ** (D3) |
  | `walk_away_threshold` | สุ่ม uniform ในช่วงตาม `price_sensitivity` (`walk_away_ranges`) ปัดทศนิยม 2 ตำแหน่ง | **สมมติฐานของ design** (D3) |

- **บันทึกที่มา**: เก็บ `distribution_source` แยกต่อ field เช่น `{"price_sensitivity": "Twin-2K-500:QID31", "walk_away_threshold": "design_assumption_v1"}` พร้อม `twin_pid` และ `seed` ตามเกณฑ์ "ทุก field ระบุ distribution_source และ seed"
- **การตรวจ**: ต้องรายงานสัดส่วนของแต่ละ trait ใน Twin ทั้งชุดเทียบกับใน persona ที่สุ่มได้

### 4.5 budget_condition
- แยกต่อ split: เรียง `user_id` → สลับด้วย `make_rng(seed, "m3.budget|{split}")` → 30% แรกเป็น tight, 40% ถัดไปเป็น fit, ที่เหลือเป็น loose
- **ไม่ใช้ราคาหรือประวัติใด ๆ** จึงบันทึก `budget_condition_rule: "quota_30_40_30_shuffled_seed{seed}"`

### 4.6 B1 baseline
- **Input ของ LLM**: เฉพาะ `category` และ target item (title, ราคา) ไม่มีประวัติการซื้อหรือรีวิว
- **Output**: field เดียวกับ Layer 2 (`value` ล้วน ไม่มี evidence) และระบุ `"source": "llm_generated_no_history"`
- **ส่วนที่เหมือน grounded persona**: B1 ใช้ target, `reference_price`, Layer 3 และ `budget_condition` **ชุดเดียวกัน** การทดลอง RQ1 จึงต่างกันเฉพาะความ grounded ของ Layer 2 (D7)

### 4.7 LLM infrastructure (`src/common/`)
- **`llm_client.py`**:
  - interface เดียว รองรับ 2 backend:
    - `anthropic`: ผ่าน Anthropic SDK (D9)
    - `openai_compatible`: HTTP ด้วย standard library ไปยังผู้ให้บริการโมเดล open-weight ไม่ต้องเพิ่ม dependency
  - backend เลือกจาก `llm_provider` ใน config **ต่างจาก architecture §4 และ CLAUDE.md ที่กำหนด Anthropic อย่างเดียว จะเปิด issue** (D13)
  - รองรับ structured output (JSON schema), effort และนับ token
  - โมดูลอื่นห้าม import SDK หรือเรียก HTTP เอง ต้องผ่าน `CachedLLMClient` เท่านั้น
- **`llm_cache.py`** (`CachedLLMClient`):
  - ทำตาม architecture §4 คือ append-only, เก็บ token, `stats.json`
  - **key เพิ่ม `params`** (schema, effort, max_tokens เป็น JSON เรียง key) ต่อท้าย model, system และ user เพื่อไม่ให้ใช้คำตอบเก่าเมื่อ schema เปลี่ยน ซึ่งต่างจาก architecture จะเปิด issue (D10)
- **Concurrency**:
  - ใช้ thread pool ขนาด `llm_concurrency`
  - เขียนผลทีละผู้ใช้ ถ้าหยุดกลางทาง รันใหม่จะได้จาก cache ไม่เสียเงินซ้ำ
- **Reproducibility**: LLM ไม่ deterministic แต่ cache ทำให้รันซ้ำได้ผลเดิม จึงบันทึกชื่อโมเดล, effort และ hash ของ prompt template ลง report

### 4.8 เลือกโมเดลด้วย pilot เทียบโมเดล (T11)
แนวทางตาม Spirling (2023, *Nature*) และ Törnberg (2024, *Sociologica*): ควรใช้โมเดล open-weight ที่ทำซ้ำได้ ถ้าใช้โมเดลปิดต้องมีเหตุผลชัด และต้อง validate กับคำตอบที่คนทำ

- **ผู้ใช้ pilot**: train 100 คน สุ่มด้วย seed แบ่งชั้นตามหมวดหลักและความยาวรีวิว ใช้ชุดเดียวกันทุกโมเดล
- **ชุดคำตอบอ้างอิง (gold)**: 40 คนจาก 100 คนนี้ ทำด้วยเครื่องมือ annotator แยก (`requirement/tools/annotator/`) โดยผู้ทำ **ไม่เห็นผลของโมเดล** และเห็นรีวิวชุดเดียวกับที่ LLM เห็น
- **Prompt stability**: ทุกโมเดลรัน 2 ถ้อยคำ prompt ที่ความหมายเดียวกัน
- **เกณฑ์ (ตั้งก่อนดูผล, ตัวเลขรออนุมัติ)**:

  | ตัววัด | วิธีคำนวณ | เกณฑ์ |
  |---|---|---:|
  | quote ใช้ได้ | quote ที่ผ่านการตรวจ substring ÷ quote ทั้งหมด | ≥ 95% |
  | ตัดสิน null ตรงกับ gold | field ที่ทั้งคู่ null หรือทั้งคู่มีค่า ÷ field ทั้งหมด | ≥ 80% |
  | หลักฐานระดับรีวิว | F1 ของชุด `review_id` ที่อ้างเทียบกับ gold | ≥ 0.6 |
  | ค่าของ field ถูกต้อง | ผู้ทำ gold ให้คะแนนแบบไม่รู้ว่าเป็นโมเดลไหน (ถูก / ถูกบางส่วน / ผิด) นับถูกและถูกบางส่วน | ≥ 80% |
  | Prompt stability | ตัดสิน null ตรงกันระหว่าง 2 prompt | ≥ 80% |

- **กติกาเลือก**: open-weight ผ่านทุกเกณฑ์ → ใช้ open-weight; ไม่ผ่าน → โมเดลปิดที่ถูกที่สุดที่ผ่าน พร้อมรายงานผลเทียบเป็นเหตุผล; ไม่มีโมเดลใดผ่าน → แก้ prompt แล้ว pilot ใหม่เป็นรอบที่ 2
- **การรายงาน**: ทุกตัววัดของทุกโมเดล รวมค่าที่ไม่ผ่าน และ agreement ของ gold เมื่อทำซ้ำ (§ annotator)

## 5. Output — `{outputs}/m3/v{version}/`
`personas/{user_id}.json`:
```json
{"user_id": "AE22...", "split": "train", "target_item": "B09QD7VFTF",
 "layer_1": {"target_item": {"asin": "B09QD7VFTF", "category": "Home_and_Kitchen", "title": "..."},
             "reference_price": "24.99", "price_field_id": "field_01",
             "purchase_count": 23, "categories_purchased": ["Clothing", "Home_and_Kitchen"]},
 "layer_2": {"preferred_features": {"value": "...", "confidence": "medium",
                                    "evidence": [{"review_id": "...", "quote": "..."}]},
             "dislikes": {...}, "typical_use_case": {...}, "quality_priority": {...},
             "layer2_review_ids": ["..."], "layer2_truncated": false, "model": "..."},
 "layer_3": {"decision_style": "rational", "openness_to_conversation": "medium",
             "price_sensitivity": "medium", "walk_away_threshold": 1.18,
             "distribution_source": {"decision_style": "Twin-2K-500:QID26+QID239(proxy)", "...": "..."},
             "twin_pid": "...", "seed": 42},
 "budget_condition": "fit", "budget_condition_rule": "quota_30_40_30_shuffled_seed42"}
```
- `personas_b1/{user_id}.json`: โครงเดียวกัน แต่ `layer_2` ไม่มี evidence และไม่มี `layer2_review_ids`
- `persona_index.json`: รายการผู้ใช้, split, target และ budget_condition
- `m3_report.json`: config, git commit, version ของ M1/M2, จำนวนต่อ split, `excluded`, สถิติหลักฐาน (field ที่เป็น null และ quote ที่ถูกตัด), สัดส่วน trait เทียบกับ Twin, สัดส่วน budget, token และค่าใช้จ่ายจริง, model และ hash ของ prompt

### ข้อตกลงกับโมดูลถัดไป
- M4 ใช้ `target_item` และ `reference_price` ตามนี้ ห้ามเลือก target ใหม่
- **M7 ต้อง import โค้ด M3 ชุดเดียวกัน** (target, Layer 1–3, prompt) เพื่อสร้าง persona ของ test โดยไม่แก้ logic
- รีวิวของ target ไม่อยู่ใน persona และไม่อยู่ใน prompt ใด ๆ

## 6. Validation (`validate.py`)
| เกณฑ์ | วิธีตรวจ |
|---|---|
| Layer 2 มี evidence หรือ confidence = low | ทุก field ที่ `value` ไม่ null ต้องมี evidence ≥ 1 ที่ `review_id` อยู่ใน `layer2_review_ids` และ quote เป็น substring ของรีวิวจริงใน M1; `value` null → confidence ต้องเป็น low |
| รีวิว target ไม่อยู่ใน input ของ Layer 2 | คำนวณ target จาก M1 + M2 ใหม่ แล้วตรวจว่า `review_id` ของ target ไม่อยู่ใน `layer2_review_ids` และไม่อยู่ใน evidence |
| Layer 3 ระบุ source และ seed | ครบ 4 trait, ค่าอยู่ในชุดที่กำหนด, `walk_away_threshold` อยู่ในช่วงของ price_sensitivity |
| budget มาจาก rule | ค่า rule ถูกต้อง และสัดส่วนต่อ split ตรง quota (คลาดได้ไม่เกิน 1 คนจากการปัดเศษ) |
| train มีทั้ง grounded และ B1 | ทุกผู้ใช้ใน split ที่ทำ มีทั้งสองไฟล์ หรือมีเหตุผลที่ตัดใน report |

เพิ่มเติม: ไม่มี user_id ของ test ใน output (leakage), target มี `has_price = true` และ `reference_price` ตรงกับ M2

## 7. Source layout — `src/m3_persona/` และ `src/common/`
| ไฟล์ | หน้าที่ | Pure / I/O |
|---|---|---|
| `common/llm_client.py` | interface เดียวสำหรับ Anthropic และ OpenAI-compatible | I/O |
| `m3_persona/pilot_eval.py` | เทียบผล pilot กับชุดคำตอบอ้างอิง (§4.8) | pure |
| `common/llm_cache.py` | `CachedLLMClient` | I/O |
| `target.py` | เลือก target + Layer 1 | pure |
| `twin.py` | อ่าน Twin CSV และคำนวณคะแนน scale | อ่านแยกจาก logic |
| `layer3.py` | สุ่มผู้ตอบ + rule แปลงเป็น trait, budget quota | pure |
| `layer2.py` | สร้าง prompt, schema, ตรวจ evidence | pure |
| `b1.py` | prompt และ schema ของ B1 | pure |
| `report.py` | index และ report | pure |
| `validate.py`, `run.py` | checklist / ประกอบทุกส่วน + thread pool | I/O |

## 8. ปริมาณการใช้ LLM และค่าใช้จ่าย (ประมาณ, ยืนยันจาก pilot ใน T11)
ผู้ใช้ที่เรียก LLM = 12,733 − 31 (D5) = **12,702 คน**

| | Layer 2 | B1 | รวม |
|---|---:|---:|---:|
| API call | 12,702 | 12,702 | **25,404** |
| input ต่อ call: prompt คงที่ (instruction + schema) | ~1,000 | ~600 | |
| input ต่อ call: ส่วนที่ต่างกันต่อผู้ใช้ | รีวิว median ~730, p90 ~2,000, สูงสุด ~3,000 | target ~100 | |
| output ต่อ call (JSON + thinking) | ~800 (ช่วง 400–1,500) | ~600 (ช่วง 300–1,000) | |
| **input รวม** | 23.3M (prompt คงที่ 12.7M + รีวิว 10.6M) | 8.9M | **~32M** |
| **output รวม** | 10.2M | 7.6M | **~18M** |

- ประมาณ token จากจำนวนตัวอักษร ÷ 4 ส่วนรีวิวสูงสุด ~3,000 token มาจากการจำกัดที่ 12,000 ตัวอักษร
- ตัวเลขที่ไม่แน่นอนที่สุดคือ thinking token ใน output เพราะโมเดลรุ่นปัจจุบันปิด thinking ไม่ได้ จึงตั้ง effort `low`
- **Prompt caching**: prompt คงที่ราว 20M จาก 32M ใช้ cache ได้ (อ่าน cache คิด 10% ของราคา) ถ้ายาวถึงขั้นต่ำที่โมเดลกำหนด ตารางด้านล่างจึงให้ทั้งกรณีมีและไม่มี cache
- **Pilot เทียบโมเดล**: 100 คน × 3 โมเดล × 2 ถ้อยคำ prompt = 1,200 call ราว 3M token ค่าใช้จ่ายรวมราว $10–15 (ส่วนใหญ่เป็นของ Sonnet) ผลของโมเดลที่ถูกเลือกอยู่ใน cache จึงไม่เสียเงินซ้ำตอนรันเต็ม

| โมเดล | ราคา / 1M token (input / output) | มี cache | ไม่มี cache | Batch API (−50%) |
|---|---|---:|---:|---:|
| Haiku 5.5 | $0.10 / $0.50 | ~$10 | ~$12 | ~$6 |
| Sonnet 5.5 | $2 / $10 | ~$205 | ~$240 | ~$120 |
| Opus 5.5 | $4 / $20 | ~$410 | ~$485 | ~$240 |

- **สัดส่วนค่าใช้จ่าย**: output คิดเป็น 75–90% ของค่าใช้จ่าย ถ้า thinking ยาวเป็น 2 เท่า ค่าใช้จ่ายจะเพิ่มเกือบ 2 เท่า
- **Batch API**: ถูกกว่าครึ่ง แต่ได้ผลภายใน 24 ชม. และต้องออกแบบ cache ให้รองรับ จึงยังไม่ใช้ในรอบแรก
- **เวลา**: 25,404 call ที่ 8 call พร้อมกัน ราว 5–10 ชั่วโมง ขึ้นกับ rate limit
- **ดิสก์**: persona ราว 3–5 KB ต่อไฟล์ รวม < 150 MB และ cache ราว 0.5–1 GB

## 9. การตัดสินใจ
| # | ประเด็น | ค่า | สถานะ |
|---|---|---|---|
| D1 | ผู้ใช้ที่ทำ | train + val (12,733 คน) ไม่ทำ test | **ผู้ใช้เลือก 2026-12-15** |
| D2 | target | ซื้อล่าสุดที่มีราคา | **ผู้ใช้เลือก 2026-12-15** |
| D3 | Layer 3 | สุ่มผู้ตอบ Twin-2K-500 แล้วแปลงด้วย rule | **ผู้ใช้อนุมัติแนวทาง 2026-12-15** (สุ่มผู้ตอบ Twin + rule แปลง + ติดป้ายที่มา); ตัวเลขของ rule อนุมัติหลังเห็นสัดส่วนจริงใน T04 |
| D4 | โมเดล LLM | เลือกด้วย pilot เทียบ open-weight, Haiku 5.5 และ Sonnet 5.5 กับชุดคำตอบอ้างอิง ตามเกณฑ์ §4.8 | **ผู้ใช้เลือกแนวทาง 2026-12-15**; เกณฑ์ตัวเลขรออนุมัติ |
| D5 | ผู้ใช้ไม่มีสินค้ามีราคา (31 คน) | ตัดออกพร้อมเหตุผล เพราะ Layer 1 ต้องมี `reference_price` และห้ามเดาราคา; ขัดกับเกณฑ์ "ทุกผู้ใช้ใน train มี persona" สำหรับ 30 คน | **ผู้ใช้อนุมัติ 2026-12-15** |
| D6 | ความยาวรีวิว | ไม่เกิน 12,000 ตัวอักษร ตัดรีวิวเก่าก่อน (กระทบ 5.7% ของผู้ใช้) | **ผู้ใช้อนุมัติ 2026-12-15** |
| D7 | B1 | ใช้ target, ราคา, Layer 3 และ budget ชุดเดียวกับ grounded ต่างแค่ Layer 2 | **ผู้ใช้อนุมัติ 2026-12-15** |
| D8 | OPeRA | ไม่ใช้ เพราะไม่มีข้อที่ตรงกับ trait และมีแค่ ~51 คน; requirement ระบุทั้งสองแหล่ง | **ผู้ใช้อนุมัติ 2026-12-15** |
| D9 | dependency | เพิ่ม `anthropic` (pin version) ใน `requirements.txt`; auth ด้วย `ANTHROPIC_API_KEY` ที่ส่งเข้า Docker ด้วย `-e` ไม่เก็บใน repo | **ผู้ใช้อนุมัติ 2026-12-15** |
| D10 | cache key | เพิ่ม `params` ใน key (ต่างจาก architecture §4) | **ผู้ใช้อนุมัติ 2026-12-15**; เปิด issue ตอน T02 |
| D12 | โมเดล open-weight ใน pilot | ระบุ checkpoint เป๊ะ เช่น ตระกูล Qwen หรือ Llama หรือ OLMo (เปิดข้อมูลเทรน) และผู้ให้บริการ API | รอผู้ใช้ |
| D13 | `llm_client` หลายผู้ให้บริการ | เพิ่ม backend `openai_compatible` (ต่างจาก architecture §4 และ CLAUDE.md) | **ผู้ใช้อนุมัติ 2026-12-15**; เปิด issue ตอน T01 |
| D11 | concurrency | thread pool 8 (architecture §9 ยังไม่ตัดสินใจเรื่องนี้สำหรับ M5) | **ผู้ใช้อนุมัติ 2026-12-15** |

## 10. License และจริยธรรม
- Twin-2K-500 เป็น CC BY 4.0 ต้องอ้างอิง Toubia et al. (2025) เมื่อเผยแพร่
- รีวิว Amazon ถูกส่งไปประมวลผลที่ API ของผู้ให้บริการ LLM ข้อมูลนี้ใช้เพื่องานวิจัย และ `user_id` เป็นรหัสสุ่มของ dataset อยู่แล้ว
- persona มี quote สั้น ๆ จากรีวิว จึงอยู่ใต้ข้อจำกัดเดียวกับ M2 คือใช้ภายในจนกว่าจะตัดสินใจขอบเขต `released_dataset/` ก่อน M9
