# Wave 04 / P3 人工门禁 #3、门禁 #4 与基线分支裁决记录

- **裁决日期**：2027-01-02
- **裁决人**：人工 CTO（批复：`批准门禁 #3`）
- **关联契约草案与上游裁决**：[CONTRACT-PACKAGE-DRAFT.md](CONTRACT-PACKAGE-DRAFT.md) · [GATE1-DECISIONS.md](GATE1-DECISIONS.md) · [SUMMARY.md](SUMMARY.md)

## 已批准裁决清单

1. **人工门禁 #3（Wave 04 / P3 共享契约包 API / Schema / Event 变更）**：**已批准**
   - 批准《Wave 04 / P3 共享契约包草案》（`CCR-P3-05`–`CCR-P3-12`），授权在独立文档子分支 `chore/p3-contracts-and-cards` 正式落盘 `docs/01-prd/12-P3范围与规则人工裁决补充-v1.0.md`、`AGENTS.md` §6 索引、`docs/03-database/03-P3-schema.md`、`docs/04-api/03-P3-workflow.md`、架构/数据库/接口 README 与 基线同步说明，以及 `planning/issues/P3.md` 和 `T15.md`–`T20.md` 六张单任务卡。
2. **人工门禁 #4（启动 Wave 04 / P3 业务代码开发）**：**暂缓（分步放行）**
   - 本轮**仅落盘共享契约与单任务卡**（严禁编写 `src/**`、`migrations/**`、`tests/**`、`pyproject.toml`、`uv.lock` 任何代码或依赖变动）；待契约落盘 PR [#9](https://github.com/nieshengkang/opportunity-pilot/pull/9) 经人工 CTO 批准合入 `feat/w1-p0-p1` 后，再按批复启动 **门禁 #4（`T15`）**。
3. **契约落盘分支基线**：**已确认**
   - 基于当前 `feat/w1-p0-p1`（`775f629`）拉取 `chore/p3-contracts-and-cards`，向 `feat/w1-p0-p1` 提交 PR #9；暂不合入 `develop`，未发布 `main`，`OD-01`（`CODEOWNERS`）与 `OD-02`（真实财务规则）继续保持 `OPEN`。
