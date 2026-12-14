# 导入失败复现与修复记录

固定输入见 [标准答案与分组](../manifest.json)，生成器为 [samples.py](../../evals/samples.py)，版本 2026.12.1。除注明为受控模拟的故障外，OCR 现象来自 Intel Mac 实测。

| 编号 | 输入和预期 | 实际与定位 | 处理及回归 |
| --- | --- | --- | --- |
| OCR-01 | 04 第 1 页 Nut 行共一笔 | Vision 将文本和数字拆成不同框，固定高度分桶导致多行 | 按字高及基线分组。复测为一行。自动测试 test_ocr_adjacent_fragments_and_merged_digits_remain_untrusted |
| OCR-02 | 05 第 1 页单价 8，税率 13 | Vision 将相邻数字识别为 813，顺次填列造成错位 | 缺列时保留物料、单位与定位，数字留空，需人审。自动测试同上，原文识读仍待改善 |
| XLS-01 | 07 的 F5 没有缓存，禁止补零 | 读取器只返回公式表达式 | 保留单元格、表达式和空值，test_workbook_preserves_formula_merge_hidden_and_multisheet 通过 |
| AI-01 | 受控模拟无效证据 ID，禁止虚假定位 | 模拟模型返回不存在的引用 | 移除无效引用并告警，test_configured_text_and_image_contract_and_bad_reference 通过 |
| AI-02 | 受控模拟超时，不能虚报成功 | HTTP 模拟超时 | 保留规则候选并记录结果未知，test_timeout_never_returns_fake_model_success 通过 |
| JOB-01 | 过期和取消后旧运行不得覆盖新任务 | 主动构造旧尝试返回 | 提交时核验状态、尝试与版本，test_expired_worker_cancellation_and_retry 通过 |
| JOB-02 | 同一复核结果只能生成一份草稿 | 主动模拟恢复提交窗口、双击和命令变更 | 按检查点和任务已关联状态防重，test_interrupt_resume_save_link_once 通过 |
