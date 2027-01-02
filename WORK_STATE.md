# 商机智航 · 当前研发状态

- **PROJECT**: `商机智航`
- **MODE**: `FULL`
- **STATE_VERSION**: `2.8`
- **UPDATED_AT**: `2027-01-02`
- **CURRENT_PHASE**: `W2_WAVE_IN_PROGRESS`
- **CURRENT_STATUS**: `P0–P2（T01–T14）已全部验收合入 feat/w1-p0-p1（累计 14/60 项，23.3%）；Wave 04（P3）契约与 T15–T20 任务卡 PR #9 已合入 feat/w1-p0-p1（f1908c8，CI 53278275939 全绿）；门禁 #4 已开启，正在推进 Wave 04 首项任务 T15（IN_PROGRESS）`
- **NEXT_PHASE**: `完成 T15（T15-ARCH + QA-T15）开发验证、提交 PR 并通过异源独立盲审，报人工 CTO 批准合入 feat/w1-p0-p1`
- **CURRENT_AUTHORIZATION**: `人工 CTO 已批准合并 PR #9 入 feat/w1-p0-p1（f1908c8）并在确认远端 CI 全绿后开启门禁 #4 推进 T15（T16–T20 保持 BACKLOG；暂不合入 develop，未发布 main，OD-01/OD-02 保持 OPEN）。`
- **VERIFIED_BASELINE**: `f1908c8`

[首批任务](planning/FIRST_WAVE.md) · [状态台账](planning/ISSUE_CATALOG.csv) · [首批验收](planning/progress/2026-12-31/w1/VERIFICATION.md) · [分支交付](planning/progress/2026-12-31/w1/DELIVERY.md) · [前期验证](planning/progress/2026-12-31/w0/VERIFICATION.md) · [P3 规划汇总](planning/progress/2027-01-02/p3-prep/SUMMARY.md) · [P3 门禁 #1](planning/progress/2027-01-02/p3-prep/GATE1-DECISIONS.md) · [P3 门禁 #3](planning/progress/2027-01-02/p3-prep/GATE3-DECISIONS.md) · [PR #9 盲审](planning/progress/2027-01-02/p3-prep/BLIND-REVIEW-PR9.md) · [P3 门禁 #4](planning/progress/2027-01-02/p3-prep/GATE4-DECISIONS.md)

[D01–D15 交互原型](docs/05-ui-design/README.md)与 `pilot-desk` / `atlas` 离线设计图册均单独登记为设计资产（[UI_ROUTES.csv](planning/UI_ROUTES.csv) 的 `code` 列仅关联已落地的 T10/T13/T14 `/web` 页面，离线原型不作为产品功能已交付依据）。[原型复核](planning/progress/2026-12-31/ui-agents/PROTOTYPE-REVIEW.md)单独登记。

W1 已确认首批范围。W2 已完成 T01–T14（P0–P2 本地销售闭环收官），累计 14/60 项（23.3%）。[CCR-T12](planning/ccr/CCR-T12-db-clock.md) 已批准，数据库时间判定与审批失效标记的[合入后复验](planning/progress/2027-01-01/p2/T12/CCR-MERGE-VERIFICATION.md)单独归档；[T14 合并与核销记录](planning/progress/2027-01-02/p2/T14/MERGE-AND-CLOSE.md)已归档。演示使用合成数据，审核人和真实财务规则见[待确认事项](planning/OPEN_DECISIONS.md)。
