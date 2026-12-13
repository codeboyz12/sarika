# M1 — Design: Data Ingestion & Filter

อ้างอิง: `requirement/M1/requirement.md`, `architecture.md` (§3 Data Layout, §6 Source Layout, §7 Run Config, §8 Interfaces)

---

## 1. ขอบเขต
M1 อ่าน Amazon Reviews 2023 (3 หมวด) → กรอง verified/ค่าว่าง → k-core → Phase 0 overlap check → แบ่ง train/val/test ตามผู้ใช้ → เขียน output 5 ไฟล์ + `m1.done`
M1 **ไม่เรียก LLM** จึงไม่ใช้ LLM Cache Layer

## 2. Input

| รายการ | ที่อยู่ |
|---|---|
| Raw reviews | `{data_paths.raw}/amazon_reviews_2023/{file}` (`.jsonl` หรือ `.jsonl.gz`) |
| Config | `run_config.json` → `modules.M1` |

ชื่อหมวดในโปรเจกต์ → ไฟล์ในชุดข้อมูล (กำหนดใน config ไม่ hardcode):
`Electronics → Electronics.jsonl.gz`, `Clothing → Clothing_Shoes_and_Jewelry.jsonl.gz`, `Home_and_Kitchen → Home_and_Kitchen.jsonl.gz`

ฟิลด์ที่ใช้จากแต่ละบรรทัด: `user_id, asin, parent_asin, rating, title, text, timestamp (ms), verified_purchase`

### Config ของ M1
```json
"M1": {
  "version": 2,
  "k_core": 5,
  "split_ratio": [0.70, 0.15, 0.15],
  "item_key": "parent_asin",
  "max_users_per_category": 5000,
  "overlap_link_threshold": 0.05,
  "categories": {
    "Electronics": "Electronics.jsonl.gz",
    "Clothing": "Clothing_Shoes_and_Jewelry.jsonl.gz",
    "Home_and_Kitchen": "Home_and_Kitchen.jsonl.gz"
  }
}
```
`seed` และ `data_paths` อ่านจาก root ของ `run_config.json` ตาม architecture §7

ค่าเพิ่มเติมที่ไม่บังคับ: `min_train_users` (default 1000) = จำนวน train user ขั้นต่ำต่อหมวดที่ validator ใช้ (test ตั้งค่าต่ำเพื่อใช้ข้อมูลเล็ก)

## 3. Processing Flow

```
ต่อหมวด (ทีละหมวด เพื่อคุมหน่วยความจำ):
  Pass 1  stream ไฟล์ → normalize → filter (verified, rating/text ไม่ว่าง)
          → เก็บเฉพาะ (hash(user_id), hash(item)) เป็น numpy uint64 arrays
  k-core  dedupe คู่ (user,item) → วนตัด node ที่ degree < k จน stable
          → ได้ชุด user / item ที่รอด
รวมทุกหมวด:
  Phase 0 คำนวณ overlap ของ user ที่รอด k-core ข้ามหมวด
  Sample  (ถ้า max_users_per_category ไม่เป็น null) สุ่ม user ต่อหมวดด้วย seed
  Split   แบ่ง user ทั้งหมด (union ทุกหมวด) เป็น train/val/test 70/15/15
ต่อหมวด:
  Pass 2  stream ไฟล์อีกรอบ → เก็บ record ของ user ที่ถูกเลือก (ขอบเขตหมวดดู §3.3)
เขียน output → validate → เขียน m1.done
```

### 3.1 Normalize + Filter (requirement ข้อ 1–2)
- record ผ่านเมื่อ `verified_purchase is True` และ `rating` ไม่เป็น null และ `text` ไม่ว่างหลัง strip
- นับสถิติ: `total`, `dropped_unverified`, `dropped_empty`, `kept`, `dropped_unidentifiable` (ไม่มี user_id หรือ asin; ไม่นับใน `total`) → เก็บใน metadata
- `review_id = sha1(f"{user_id}|{asin}|{timestamp}")[:16]` — คงที่ข้ามรัน ให้ M3 ใช้อ้างอิง evidence
- user รีวิวสินค้าเดียวกันซ้ำ → นับเป็น 1 edge ใน k-core และใน Pass 2 เก็บรายการที่ timestamp เก่าสุด

### 3.2 k-core (requirement ข้อ 3)
- ทำ **แยกต่อหมวด** (เพราะยังไม่รู้ผล overlap และ history ข้ามหมวดอาจไม่ถูกเชื่อม)
- ใช้ numpy: `np.unique(..., return_inverse=True)` แปลงเป็น index → `np.bincount` นับ degree → mask ตัด → วนจนไม่มีอะไรเปลี่ยน
- เหตุผลที่ใช้ hash 64-bit + numpy: Electronics ดิบมี ~44M reviews / ~18M users — dict ของ string ใน Python ใช้ RAM หลาย GB; uint64 arrays ใช้ ~350MB ต่อ array
- k-core = induced subgraph ⇒ ใน Pass 2 record ผ่านถ้า user ∈ U_kept และ item ∈ I_kept (ไม่ต้องเก็บ set ของคู่)
- บันทึกจำนวนรอบที่วนและขนาดก่อน/หลังต่อหมวด

### 3.3 Phase 0 overlap (requirement ข้อ 4)
- `overlap_rate` = สัดส่วน user (union ทุกหมวด หลัง k-core) ที่ปรากฏ ≥ 2 หมวด
- บันทึกเพิ่ม: จำนวน user ต่อหมวด, จำนวนที่ซ้อนกันรายคู่หมวด, Jaccard รายคู่
- `cross_category_linked = overlap_rate >= overlap_link_threshold`
  - **linked**: 1 record ต่อ user, `purchases` รวมทุกหมวดที่ user ผ่าน k-core **แม้ถูกสุ่มมาจากหมวดอื่น** (v1 เก็บเฉพาะหมวดที่สุ่มได้ ซึ่งเป็นบั๊ก แก้ใน v2)
    - บันทึก `phase0.selected_multi_category_users` = จำนวน user ที่ถูกเลือกและอยู่ ≥ 2 หมวด นับก่อน Pass 2 ให้ validator เทียบกับไฟล์จริง
  - **not linked**: 1 record ต่อ (user, หมวด) — user คนเดียวกันอาจมีหลาย record แต่ **อยู่ split เดียวกันเสมอ**

### 3.4 Sampling + Split (requirement ข้อ 5)
- Sampling (ถ้าเปิด): ต่อหมวด เรียง user_id → `rng.sample(..., n)` ด้วย rng ที่ derive จาก seed + ชื่อหมวด
  - หมายเหตุ: หลัง sampling, item ไม่การันตี degree ≥ k อีกต่อไป (k-core การันตีบนกราฟเต็ม) → บันทึกไว้ใน metadata
  - `max_users_per_category` จำกัดจำนวนที่สุ่มจากแต่ละหมวด ไม่ได้จำกัดประวัติที่ดึงเพิ่ม ⇒ เมื่อ linked จำนวน user ต่อหมวดใน output เกินค่านี้ได้
- Split: user_id ทั้งหมด (union) → เรียง → shuffle ด้วย `rng(seed, "m1.split")` → ตัด 70/15/15
  - แบ่งที่ระดับ **user_id ทั่วทั้งชุด** ⇒ user เดียวกันไม่มีทางอยู่ 2 split แม้อยู่หลายหมวด
- การสุ่มทุกจุดใช้ `src/common/seed.py` (`make_rng(seed, namespace)`) ไม่ใช้ global `random`

## 4. Output — `{data_paths.outputs}/m1/v{version}/`

| ไฟล์ | เนื้อหา |
|---|---|
| `users_train.json` / `users_val.json` / `users_test.json` | JSON array ของ user record (schema เดียวกันทั้ง 3 split) |
| `items_in_scope.json` | `{"item_key": "parent_asin", "items": [{"asin", "category"}]}` — item ของ user ที่ถูกเลือก **ทุก split** (M2 ต้องทำ fact sheet ให้ test ด้วยเพื่อ M7/M9) |
| `split_metadata.json` | ดูด้านล่าง |
| `m1.done` | ผล validate ทุกข้อ (JSON) — เขียนเมื่อผ่านทั้งหมดเท่านั้น |

User record:
```json
{
  "user_id": "AXYZ123",
  "category": "Electronics",          // มีเฉพาะเมื่อ not linked
  "purchases": [
    {"review_id": "3f2a9c...", "asin": "B08XYZ", "parent_asin": "B08XYZ",
     "category": "Electronics", "rating": 5.0, "title": "...", "text": "...",
     "timestamp": 1588687728923, "verified_purchase": true}
  ]
}
```
users_val/test เก็บ `purchases` ด้วย เพราะ M7 ต้องสร้าง persona ของ test split ด้วยกระบวนการเดียวกับ M3

`split_metadata.json`:
```json
{
  "seed": 42, "split_date": "2026-12-12T10:00:00Z", "k_core": 5,
  "split_ratio": [0.7, 0.15, 0.15], "item_key": "parent_asin",
  "max_users_per_category": 5000, "git_commit": "abc1234", "config": {...},
  "filter_stats": {"Electronics": {"total": 0, "dropped_unverified": 0, "dropped_empty": 0, "kept": 0, "dropped_unidentifiable": 0}},
  "kcore_stats": {"Electronics": {"iterations": 0, "users_before": 0, "users_after": 0, "items_before": 0, "items_after": 0, "edges_before": 0, "edges_after": 0}},
  "phase0": {"overlap_rate": 0.0, "cross_category_linked": true, "selected_multi_category_users": 0, "pairwise": {...}},
  "counts": {"train": {"Electronics": {"users": 0, "items": 0, "purchases": 0}}, "val": {...}, "test": {...}}
}
```

### Versioning และ resume (architecture §2–3)
- เขียนลง `m1/v{version}.tmp/` ก่อน → validate ผ่าน → เขียน `m1.done` → rename เป็น `m1/v{version}/`
- ถ้า `m1/v{version}/m1.done` มีอยู่แล้ว → skip (resume) ไม่เขียนทับ
- ถ้ามี `v{version}.tmp/` ค้างจาก crash → ลบทิ้งแล้วรันใหม่ (ไม่ใช่ output ที่สมบูรณ์)
- `git_commit` มาจาก env `SARIKA_GIT_COMMIT` (container ไม่มี `.git`) — ถ้าไม่มี บันทึก `"unknown"`

## 5. Validation (`validate.py`) — map กับเกณฑ์ความสมบูรณ์

| เกณฑ์ | วิธีตรวจ |
|---|---|
| ไม่มี user_id ซ้ำข้าม split | intersection ของ user_id ทุกคู่ (train/val/test) ต้องว่าง |
| train ≥ 1,000 users ต่อหมวด | นับ user ที่มี purchase ในหมวดนั้นใน `users_train.json` |
| verified ratio > 95% | สัดส่วน purchase ที่ `verified_purchase == true` ในทุก split |
| metadata มี seed + วันที่ | `seed` เป็น int, `split_date` parse เป็น ISO-8601 ได้ |
| Phase 0 บันทึกแล้ว | `phase0.overlap_rate` และ `cross_category_linked` มีค่า |

เพิ่มเติม:
- item ของทุก purchase (ตาม `item_key`) ต้องอยู่ใน `items_in_scope.json`
- เมื่อ linked: จำนวน user ใน output ที่มี purchase ≥ 2 หมวด ต้องได้อย่างน้อย 99% ของ `phase0.selected_multi_category_users` (ไม่ใช่ 100% เพราะ item ที่อยู่สองหมวดถูกเก็บครั้งเดียว)

`validate.py` รันแยกได้: `python -m src.m1_ingestion.validate <output_dir>`

## 6. Interface (architecture §8)
```python
# src/m1_ingestion/run.py
def run(config: RunConfig, inputs: ModuleInputs) -> ModuleOutputs  # M1 ไม่มี upstream: inputs ว่าง
```
CLI: `python -m src.m1_ingestion.run --config /app/run_config.json`

## 7. Source layout

| ไฟล์ | หน้าที่ | Pure / I/O |
|---|---|---|
| `src/common/io_utils.py` | อ่าน jsonl(.gz), เขียน JSON แบบ atomic | I/O |
| `src/common/config.py` | `RunConfig`, `ModuleInputs`, `ModuleOutputs`, git commit | I/O บาง |
| `src/common/seed.py` | `make_rng(seed, namespace)` | pure |
| `src/m1_ingestion/loader.py` | normalize raw line → record, `review_id`, hashing | pure |
| `src/m1_ingestion/filter.py` | verified/empty filter + k-core (numpy) | pure |
| `src/m1_ingestion/phase0.py` | overlap metrics | pure |
| `src/m1_ingestion/split.py` | sampling + split | pure |
| `src/m1_ingestion/writer.py` | สร้าง user records, items, metadata | pure |
| `src/m1_ingestion/validate.py` | completion checklist | pure + CLI |
| `src/m1_ingestion/run.py` | ประกอบทุกส่วน, version dir, done marker | I/O |
| `src/tests/test_*.py` | unit/integration tests (pytest) | — |

`loader.py`, `phase0.py`, `split.py`, `writer.py` เพิ่มจาก architecture §6 เพื่อให้แต่ละไฟล์เล็กและ test แยกได้ — ไม่เปลี่ยนโครงสร้างหลัก
Tests อยู่ใน `src/tests/` (ตามกฎ "โค้ดทุกบรรทัดอยู่ใน `src/`") ชื่อไฟล์ไม่ซ้ำกันข้ามโมดูล

## 8. Dependencies (อนุมัติแล้ว — D4)
- `numpy` — k-core บนข้อมูลหลายสิบล้าน edge
- `pytest` — test runner
pin เวอร์ชันใน `requirements.txt`

## 9. ทรัพยากรและการรัน
- Docker Desktop ควรตั้ง memory ≥ 8 GB (Pass 1 ของหมวดใหญ่ที่สุด)
- คำสั่งรันจริง:
```bash
docker run --rm \
  -v "$PWD/src:/app/src" -v "$PWD/run_config.json:/app/run_config.json:ro" \
  -v "$PWD/data:/data" -v "$PWD/cache:/cache" \
  -e SARIKA_GIT_COMMIT="$(git rev-parse --short HEAD)" \
  sarika python -m src.m1_ingestion.run --config /app/run_config.json
```

## 10. การตัดสินใจ (ผู้ใช้อนุมัติตามที่เสนอทั้งหมด — 2026-12-12)
| # | ประเด็น | ค่าที่ใช้ | เหตุผล |
|---|---|---|---|
| D1 | item key: `asin` หรือ `parent_asin` | `parent_asin` | metadata ของ Amazon 2023 (ที่ M2 ใช้) ผูกกับ `parent_asin`; variant สี/ไซส์ถูกรวมเป็นสินค้าเดียว |
| D2 | จำกัดจำนวน user ต่อหมวด | 5,000 (null = ไม่จำกัด) | 5-core เต็มมีหลักล้าน user แต่ M3 ต้องสร้าง persona ด้วย LLM ให้ **ทุก** train user — ไม่จำกัดจะมีค่า LLM สูงมาก; 5,000 × 70% = 3,500 ≥ 1,000 ตามเกณฑ์ |
| D3 | นิยาม overlap ที่ใช้เทียบ 5% | สัดส่วน user ที่อยู่ ≥ 2 หมวด | requirement ไม่ได้ระบุสูตร |
| D4 | dependency `numpy`, `pytest` | อนุมัติ | ดู §8 |
| D5 | รูปแบบไฟล์ users_*.json | JSON array | ตรงตามชื่อไฟล์ใน requirement; ถ้าไม่จำกัด user (D2 = null) ควรเปลี่ยนเป็น JSONL |
