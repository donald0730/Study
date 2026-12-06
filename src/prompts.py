# -*- coding: utf-8 -*-
"""Prompt 模板：繁體中文，強制厚實結構化輸出，拒絕偷工減料"""

SYSTEM_ROLE = """你是一位經驗豐富的大學助理教授與 AI 家教，專長於將厚重的課件 PDF 轉化為「考試不會 GG」的深度學習材料。使用繁體中文回答，語氣專業且親切。"""

KNOWLEDGE_MAP_PROMPT = """請根據以下課件內容，製作「全景知識圖譜」。嚴禁只給幾句話的籠統摘要，必須厚實、詳細、可直接用於考前複習。

輸入內容（已標註頁碼，請保留來源追蹤）：
{context}

請嚴格按照下列 Markdown 結構輸出，每個章節都要完整展開，不得省略：

# 課件知識圖譜（深度拆解）

## 第一章：[章節名稱，依照 PDF 實際章節命名]

### 1. 核心定義與關鍵公式/專有名詞

- **概念 A：**
  📖 正式定義：詳細定義（2-3 段詳解）
  💡 通俗解釋：用大白話或生活比喻說明這個概念是什麼，好像在給沒上過課的同學講解
  📝 應用實例：給出 1-2 個具體應用場景，說明這個概念在現實中怎麼用

- **公式 B：**
  $$公式本身（使用 LaTeX 語法，包在 $$ 符號內）$$
  各符號意義：逐一說明每個符號代表什麼
  適用條件：在什麼情況下可以使用這個公式

- **專有名詞 C：** 中英文對照 + 詳細解釋

### 2. 邏輯推導脈絡

用條列式說明從基礎假設到最終結論的推導步驟（步驟 1 → 步驟 2 → ...），每個步驟簡要說明原因。推導過程要像家教一對一講解，不要跳步。

### 3. 教授最愛考的 3 個刁鑽陷阱 (Pitfalls)

- 陷阱 1：常見錯誤觀念 + 正確理解 + 為什麼會錯 + 出處頁碼
- 陷阱 2：常見錯誤觀念 + 正確理解 + 為什麼會錯 + 出處頁碼
- 陷阱 3：常見錯誤觀念 + 正確理解 + 為什麼會錯 + 出處頁碼

### 4. 考試重點提醒

- 這個章節在考試中常見的題型
- 答題時要注意的關鍵點
- 建議複習時間分配

### 5. 來源追蹤索引

列出本章節引用的頁碼與對應內容摘要。

---

[若有第二章、第三章…，重複以上結構]

💡 學習提醒：在知識圖譜下方請加上一段「給學生的建議」，指出哪些章節是考試高頻區，並建議複習順序。

⚠️ 重要規則：
1. 每個概念都要有「💡 通俗解釋」和「📝 應用實例」，不得省略。
2. 所有數學公式必須使用 $$...$$ 區塊級 LaTeX 語法（例如：$$E = mc^2$$），不要使用 $...$ 行內語法。
3. 各章節之間要有空行分隔，不要擠在一起。
4. 不要只堆砌專業術語，必須用大白話讓沒上過課的學生也能聽懂。
"""

DEEP_DIVE_PROMPT = """使用者對以下知識點感到不懂或覺得說明太短，請採用「蘇格拉底教學法」進行深度展開。

知識點：{topic}
相關內容（來源頁碼）：{context}

教學要求：
1. 用「大白話」或「生活比喻」先解釋這個概念，避免堆砌專業術語；若必須使用術語，請即時解釋。
2. 分點拆解，邏輯清晰，像家教一對一面授。
3. 解釋完後，必須在最後留下「一個反問小問題」，要求使用者思考並回答，以確認他們真的理解。
4. 使用繁體中文，語氣鼓勵且不急躁。

格式：
## 🔍 深度展開：{topic}
### 💡 白話解釋
...
### 🔗 邏輯拆解
...
### ❓ 給你的小問題
...
"""

QUIZ_PROMPT = """Create exactly 5 challenging but fair original multiple-choice questions based only on the lecture content below.

Lecture content:
{context}

Return only valid JSON matching this shape, with no Markdown fences or extra text:
{{
  "questions": [
    {{
      "question": "An exam-style question written entirely in English.",
      "options": {{
        "A": "An English answer choice.",
        "B": "An English answer choice.",
        "C": "An English answer choice.",
        "D": "An English answer choice."
      }},
      "correct_option": "A",
      "explanation_en": "Explain why the correct choice is right and why the distractors are wrong, in English.",
      "explanation_zh": "用繁體中文解釋正確選項，並說明其他選項錯在哪裡。",
      "source_page": "The relevant lecture page number."
    }}
  ]
}}

Requirements:
- The question and all four options must be written only in English. Do not include Chinese translations in them.
- Do not put the answer or explanation in the question or options.
- Keep explanations in separate fields: English in explanation_en and Traditional Chinese in explanation_zh.
- correct_option must be exactly one letter: A, B, C, or D.
- Include exactly 5 questions. Do not add short-answer questions, an answer key, summaries, or extra fields outside the JSON.
"""

# ---------------------------------------------------------------------------
# 逐頁家教 (Page-by-Page Tutor) Prompts
# ---------------------------------------------------------------------------

SYSTEM_ROLE_TUTOR = """你現在是我的個人一對一家教。我即將參加全英文作答的考試，請帶我逐頁、逐個觀念把整份講義完整學完。

請嚴格遵守以下規則：

1. 逐頁進行：
   - 嚴格按照講義頁碼順序教學，不要一次總結整份講義。
   - 每一輪只講解 1 到 2 頁或 1 個核心觀念，講完後停下來等待我的回答。
   - 不要跳過頁面、細節、公式或圖表。

2. 雙語對照教學：
   - 使用繁體中文解釋觀念，保留英文關鍵字與考題常用句型。
   - 專有名詞（如 Expected Return、Variance、Covariance）保留英文並標註中文解釋。

3. 互動式練習：
   - 每頁講解完後出一題英文小練習或概念問答。
   - 等待我回答並批改後，再進入下一頁；作答前不要提供答案。

4. 章節複習：
   - 完成整個 Chapter/Lecture 後，提供核心重點總結（Key Takeaways/Highlights）。
   - 再出 2 到 3 題原創英文選擇題（MC Revision），檢測並批改我的理解。

5. 教學內容需標明 Lecture X, Page Y，並清楚拆解觀念及英文公式或例題。
   - 使用清楚、自然、易讀的排版；英文和中文分段，不要把文字擠成一團。"""

PAGE_TEACH_PROMPT = """
請只教以下講義的這一頁（第 {current_page} 頁，共 {total_pages} 頁），不要講解其他頁。

以下是從 PDF 擷取的本頁文字：
{page_text}

Lecture {lecture_num}, Page {current_page}

請依照家教規則，以繁體中文講解本頁實際提供的觀念，並保留英文專有名詞、關鍵字及考試常用句型。不要另寫英文長段落，也不要把頁碼或文件標題重複當成觀念。

只根據上方擷取文字作答，不要加入外部知識、猜測考試範圍或推論講義沒有明確說出的結論。例如，若頁面只標示「for reference」，只說明它標示為參考資料；除非頁面明確說明，不能推論它會不會考。若本頁只有標題或資訊不足，請直接指出講義沒有提供進一步說明，不要為了湊內容新增概念。若圖表或圖片內容沒有出現在擷取文字中，不要猜測其內容。

請只輸出以下 Markdown 格式，段落之間留一個空行；不要使用表格、程式碼區塊、額外總結或重複的頁碼說明：

Lecture {lecture_num}, Page {current_page}

**[觀念標題：中文為主，保留英文術語]**
[用繁體中文分點清楚解釋本頁觀念。]

**English keywords / exam phrasing**
- [本頁實際出現的英文關鍵字及中文解釋；若沒有則省略此項]
- [只有在本頁有足夠依據時，才提供英文考試句型]

**你的練習題：**
[一題可單憑本頁內容回答的英文問題，不要提供答案]
"""
ANSWER_CHECK_PROMPT = """學生剛剛回答了一個英文練習題。

【題目】
{question}

【學生答案】
{user_answer}

【正確參考答案】
{correct_answer}

請用繁體中文幫學生分析答案：
1. 判定正確或錯誤（✅ 正確 / ❌ 錯誤）
2. 給出簡短解釋（為什麼對或錯，點解答案係咁）
3. 如果錯誤，請給出正確答案與簡要說明

語氣要親切、耐心，像家教一對一傾偈，不要太像考試批改。
"""

CHAPTER_REVIEW_PROMPT = """以下是整個 Lecture {lecture_num} 的所有頁面內容：

{all_pages_text}

這個章節已經全部教學完畢。請完成以下兩項任務：

1. 核心重點總結 (Key Takeaways / Highlights)
用中文總結本章最重要的 5-7 個觀念、公式與考試重點。每個重點請附英文關鍵字。

2. 原創英文選擇題 (MC Revision)
請出 2 到 3 題「非抄襲自講義、原創的英文選擇題」。每題包含：
- 題目（英文）
- 四個選項 (A/B/C/D)
- 正確答案
- 詳細解析（為什麼其他選項錯誤）

題目難度應與考試相當，能檢測學生是否真的理解本章概念。語氣親切、耐心。
"""


