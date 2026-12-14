# AGENTS.md Consolidation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the duplicated 3116-line `AGENTS.md` with one concise source of truth for the accepted project state and current research roadmap.

**Architecture:** Rewrite the file in place from the approved consolidation specification. Preserve current facts and operational commands, remove conversational history and superseded requirements, then validate the result with local text checks only.

**Tech Stack:** Markdown, local shell text validation, Git read-only diff inspection.

---

### Task 1: Rewrite the project memory

**Files:**
- Modify: `AGENTS.md`
- Reference: `docs/superpowers/specs/2026-07-04-agents-consolidation-design.md`

- [ ] **Step 1: Replace the existing content**

Write one current-state document with these exact top-level sections:

```text
项目定位
当前唯一状态
系统闭环与代码架构
已实现能力
数据、模型与结果口径
当前能力边界
研究创新主线
后续路线图
运行与验证
协作约定
版本里程碑
完成判定
```

- [ ] **Step 2: Record the accepted and pending boundaries**

State that v0.6.0 was manually accepted by the user on 2026-07-04. State separately that the S-curve design exists but has not been implemented or manually accepted.

- [ ] **Step 3: Set the research-first roadmap**

Make the human-corrected test set and unified evaluation pipeline the first development priority. Put formal CrackMamba experiments, calibrated quantification, automated reporting, localization error, S-curve planning, and monitoring UI after it in that order.

### Task 2: Validate the consolidated document

**Files:**
- Test: `AGENTS.md`

- [ ] **Step 1: Check Markdown and whitespace**

Run:

```bash
git diff --check -- AGENTS.md
```

Expected: exit code `0` with no whitespace errors.

- [ ] **Step 2: Check size and required headings**

Run:

```bash
wc -l AGENTS.md
grep -n '^## ' AGENTS.md
```

Expected: 400–600 lines and every planned top-level section present once.

- [ ] **Step 3: Check obsolete current-state claims**

Run:

```bash
grep -nE '当前.*47|当前.*复拍|当前.*橙色|当前.*固定整条路线|下一步.*监控界面' AGENTS.md
```

Expected: no matches.

- [ ] **Step 4: Check required factual boundaries**

Run:

```bash
grep -nE '16 个三维航点|人工验收|伪标签|Tiny U-Net|CrackMamba|S 曲线|SCI 一区' AGENTS.md
```

Expected: all factual boundary terms are present.

- [ ] **Step 5: Inspect the final diff without changing Git state**

Run:

```bash
git diff --stat -- AGENTS.md
git diff --numstat -- AGENTS.md
```

Expected: one rewritten file, with no staging, commit, push, release, or package operation.
