# 商机智航 · 当前研发状态

- **PROJECT**: `商机智航`
- **MODE**: `FULL`
- **STATE_VERSION**: `2.10`
- **UPDATED_AT**: `2027-01-02`
- **CURRENT_PHASE**: `W2_WAVE_IN_PROGRESS`
- **CURRENT_STATUS**: `T01–T15 已全部验收合入 feat/w1-p0-p1（累计 15/60 项，25.0%，PR #10 合并提交 f6b4ffd，CI 53281485212 全绿）；T16 已标记 READY，人工 CTO 已授权在交接新对话中启动 T16`
- **NEXT_PHASE**: `按门禁 #4 授权在新对话启动 T16（T16-BE 唯一依赖与 0004 迁移窗口 + jobs/inbox/outbox/租约/死信 CLI + QA-T16 真实 PostgreSQL 回归 + 异源独立盲审）`
- **CURRENT_AUTHORIZATION**: `人工 CTO 已批准合并 PR #10 入 feat/w1-p0-p1（f6b4ffd）并核销 T15 DONE（15/60），同时授权开启下一项 T16（T17–T20 保持 BACKLOG；暂不合入 develop，未发布 main，OD-01/OD-02 保持 OPEN）。`
- **VERIFIED_BASELINE**: `f6b4ffd`

[首批任务](planning/FIRST_WAVE.md) · [状态台账](planning/ISSUE_CATALOG.csv) · [首批验收](planning/progress/2026-12-31/w1/VERIFICATION.md) · [分支交付](planning/progress/2026-12-31/w1/DELIVERY.md) · [前期验证](planning/progress/2026-12-31/w0/VERIFICATION.md) · [P3 规划汇总](planning/progress/2027-01-02/p3-prep/SUMMARY.md) · [P3 门禁 #4](planning/progress/2027-01-02/p3-prep/GATE4-DECISIONS.md) · [PR #10 盲审](planning/progress/2027-01-02/p3/T15/BLIND-REVIEW-PR10-R1.md) · [T15 合并核销](planning/progress/2027-01-02/p3/T15/MERGE-AND-CLOSE.md)

[D01–D15 交互原型](docs/05-ui-design/README.md)与 `pilot-desk` / `atlas` 离线设计图册均单独登记为设计资产（[UI_ROUTES.csv](planning/UI_ROUTES.csv) 的 `code` 列仅关联已落地的 T10/T13/T14 `/web` 页面，离线原型不作为产品功能已交付依据）。[原型复核](planning/progress/2026-12-31/ui-agents/PROTOTYPE-REVIEW.md)单独登记。

W1 已确认首批范围。W2 已完成 T01–T14（P0–P2 本地销售闭环收官），累计 14/60 项（23.3%）。[CCR-T12](planning/ccr/CCR-T12-db-clock.md) 已批准，数据库时间判定与审批失效标记的[合入后复验](planning/progress/2027-01-01/p2/T12/CCR-MERGE-VERIFICATION.md)单独归档；[T14 合并与核销记录](planning/progress/2027-01-02/p2/T14/MERGE-AND-CLOSE.md)已归档。演示使用合成数据，审核人和真实财务规则见[待确认事项](planning/OPEN_DECISIONS.md)。
