# 商机智航 · 当前研发状态

- **PROJECT**: `商机智航`
- **MODE**: `FULL`
- **STATE_VERSION**: `2.5`
- **UPDATED_AT**: `2027-01-02`
- **CURRENT_PHASE**: `W4_NEXT_WAVE_PLANNING`
- **CURRENT_STATUS**: `P0–P2（T01–T14）已全部验收合入 feat/w1-p0-p1（累计 14/60 项，23.3%，PR #8 合并提交 ecdd109，CI 53272018967 全绿）；正在 W4 规划 Wave 04（P3 工作流与可靠恢复）契约与 T15–T20 任务拆解`
- **NEXT_PHASE**: `完成 Wave 04（P3）契约缺口人工裁决（门禁 #1/#3）并落盘 T15–T20 单任务卡，待门禁 #4 授权后启动 T15`
- **CURRENT_AUTHORIZATION**: `人工 CTO 已批准合并 PR #8 入 feat/w1-p0-p1（ecdd109）并核销 T14 DONE，同步纳管离线设计图册，现基于 feat/w1-p0-p1 执行 W4（Wave 04 / P3 契约差距审计与 T15–T20 任务拆解，不写 P3 业务代码；暂不合入 develop，未发布 main，OD-01/OD-02 保持 OPEN）。`
- **VERIFIED_BASELINE**: `ecdd109`

[首批任务](planning/FIRST_WAVE.md) · [状态台账](planning/ISSUE_CATALOG.csv) · [首批验收](planning/progress/2026-12-31/w1/VERIFICATION.md) · [分支交付](planning/progress/2026-12-31/w1/DELIVERY.md) · [前期验证](planning/progress/2026-12-31/w0/VERIFICATION.md) · [P3 规划草案](planning/progress/2027-01-02/p3-prep/SUMMARY.md)

[D01–D15 交互原型](docs/05-ui-design/README.md)与 `pilot-desk` / `atlas` 离线设计图册均单独登记为设计资产（[UI_ROUTES.csv](planning/UI_ROUTES.csv) 的 `code` 列仅关联已落地的 T10/T13/T14 `/web` 页面，离线原型不作为产品功能已交付依据）。[原型复核](planning/progress/2026-12-31/ui-agents/PROTOTYPE-REVIEW.md)单独登记。

W1 已确认首批范围。W2 已完成 T01–T14（P0–P2 本地销售闭环收官），累计 14/60 项（23.3%）。[CCR-T12](planning/ccr/CCR-T12-db-clock.md) 已批准，数据库时间判定与审批失效标记的[合入后复验](planning/progress/2027-01-01/p2/T12/CCR-MERGE-VERIFICATION.md)单独归档；[T14 合并与核销记录](planning/progress/2027-01-02/p2/T14/MERGE-AND-CLOSE.md)已归档。演示使用合成数据，审核人和真实财务规则见[待确认事项](planning/OPEN_DECISIONS.md)。
