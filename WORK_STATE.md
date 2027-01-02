# 商机智航 · 当前研发状态

- **PROJECT**: `商机智航`
- **MODE**: `FULL`
- **STATE_VERSION**: `2.11`
- **UPDATED_AT**: `2027-01-02`
- **CURRENT_PHASE**: `W2_WAVE_IN_PROGRESS`
- **CURRENT_STATUS**: `T01–T16 已全部验收合入 feat/w1-p0-p1（累计 16/60 项，26.7%，PR #11 合并提交 2982b9e，CI 53292670706 全绿）；T17 已标记 READY，待在新对话中按门禁 #4 授权推进`
- **NEXT_PHASE**: `交接新对话推进 T17（T17-BE 接入 PostgresSaver 隔离连接、sales_review 中断/恢复图骨架、pg_try_advisory_lock、E08 送审协同与 GET /v1/runs/{run_id} + QA-T17 跨实例重启恢复真库测试 + 异源独立盲审）`
- **CURRENT_AUTHORIZATION**: `人工 CTO 已批准合并 PR #11 入 feat/w1-p0-p1（2982b9e）并核销 T16 DONE（16/60）；T17 已标记 READY（T18–T20 保持 BACKLOG；暂不合入 develop，未发布 main，OD-01/OD-02 保持 OPEN）。`
- **VERIFIED_BASELINE**: `2982b9e`

[首批任务](planning/FIRST_WAVE.md) · [状态台账](planning/ISSUE_CATALOG.csv) · [首批验收](planning/progress/2026-12-31/w1/VERIFICATION.md) · [分支交付](planning/progress/2026-12-31/w1/DELIVERY.md) · [前期验证](planning/progress/2026-12-31/w0/VERIFICATION.md) · [P3 规划汇总](planning/progress/2027-01-02/p3-prep/SUMMARY.md) · [P3 门禁 #4](planning/progress/2027-01-02/p3-prep/GATE4-DECISIONS.md) · [PR #10 盲审](planning/progress/2027-01-02/p3/T15/BLIND-REVIEW-PR10-R1.md) · [T15 合并核销](planning/progress/2027-01-02/p3/T15/MERGE-AND-CLOSE.md) · [PR #11 盲审](planning/progress/2027-01-02/p3/T16/BLIND-REVIEW-PR11-R1.md) · [T16 合并核销](planning/progress/2027-01-02/p3/T16/MERGE-AND-CLOSE.md)

[D01–D15 交互原型](docs/05-ui-design/README.md)与 `pilot-desk` / `atlas` 离线设计图册均单独登记为设计资产（[UI_ROUTES.csv](planning/UI_ROUTES.csv) 的 `code` 列仅关联已落地的 T10/T13/T14 `/web` 页面，离线原型不作为产品功能已交付依据）。[原型复核](planning/progress/2026-12-31/ui-agents/PROTOTYPE-REVIEW.md)单独登记。

W1 已确认首批范围。W2 已完成 T01–T14（P0–P2 本地销售闭环收官），累计 14/60 项（23.3%）。[CCR-T12](planning/ccr/CCR-T12-db-clock.md) 已批准，数据库时间判定与审批失效标记的[合入后复验](planning/progress/2027-01-01/p2/T12/CCR-MERGE-VERIFICATION.md)单独归档；[T14 合并与核销记录](planning/progress/2027-01-02/p2/T14/MERGE-AND-CLOSE.md)已归档。演示使用合成数据，审核人和真实财务规则见[待确认事项](planning/OPEN_DECISIONS.md)。
