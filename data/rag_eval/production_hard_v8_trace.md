# 京东 FAQ RAG 失败样例 Trace

生成时间：2026-06-15 10:43:47

trace case 数：6

每个 case 展示 Planning、Dense Chunk、Model Rerank、Selection。用于判断正确 FAQ 是未召回，还是被模型重排降权。

## prod_hard_003

Query：售后入口灰了点不了，是不是过时间就完全没办法了

期望 FAQ：我的商品是否可以退换货？为什么我的商品无法退货？；为什么我不能退换货？

### Planning

| primary_query | category | keywords | needs_business_tool |
| --- | --- | --- | --- |
| 售后入口灰了点不了 是不是过时间就完全没办法了 | 售后政策 | 售后 | False |

### Dense Top5

| rank | faq_id | 标题 | 分类 | dense | bm25 | fusion | final | sources | reasons |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 0c045c5839412255 | 电脑类商品售后服务细则（自营） | 售后政策 | 0.579753041267395 | None | None | None | dense_chunk |  |
| 2 | ab99d2ede769a8eb | 汽车用品类商品售后服务细则（自营） | 售后政策 | 0.5648393034934998 | None | None | None | dense_chunk |  |
| 3 | 3a879e908967c4ac | 提交了的服务单，什么时候审核完？ | 售后政策 | 0.5578121542930603 | None | None | None | dense_chunk |  |
| 4 | f6670cf88fb87519 | 第三方商家商品售后服务总则 | 售后政策 | 0.5563763380050659 | None | None | None | dense_chunk |  |
| 5 | 3ea642a66e61e446 | 商家商品“破损包退换”服务须在什么时间申请？ | 售后政策 | 0.5559780597686768 | None | None | None | dense_chunk |  |

### Model Rerank Top5

| rank | faq_id | 标题 | 分类 | dense | bm25 | fusion | final | sources | reasons |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | c8bc32009065e420 | 第三方商品“坏损包退”服务说明 | 售后政策 | 0.5435985326766968 | None | None | 0.180924 | dense_chunk | model_rerank:0.180924 |
| 2 | 0c045c5839412255 | 电脑类商品售后服务细则（自营） | 售后政策 | 0.5395150184631348 | None | None | 0.161013 | dense_chunk | model_rerank:0.161013 |
| 3 | fe8196fa4ffd3cf5 | 工业品类商品售后服务细则（自营） | 售后政策 | 0.5426244735717773 | None | None | 0.158895 | dense_chunk | model_rerank:0.158895 |
| 4 | ab99d2ede769a8eb | 汽车用品类商品售后服务细则（自营） | 售后政策 | 0.5378562808036804 | None | None | 0.158175 | dense_chunk | model_rerank:0.158175 |
| 5 | da21c6e32d7d1e82 | 软件、办公类商品售后服务细则（自营） | 售后政策 | 0.5514745116233826 | None | None | 0.157658 | dense_chunk | model_rerank:0.157658 |

### Selection Top5

| rank | faq_id | 标题 | 分类 | dense | bm25 | fusion | final | sources | reasons |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | c8bc32009065e420 | 第三方商品“坏损包退”服务说明 | 售后政策 | 0.5435985326766968 | None | None | 0.180924 | dense_chunk | model_rerank:0.180924 |
| 2 | 0c045c5839412255 | 电脑类商品售后服务细则（自营） | 售后政策 | 0.5395150184631348 | None | None | 0.161013 | dense_chunk | model_rerank:0.161013 |
| 3 | fe8196fa4ffd3cf5 | 工业品类商品售后服务细则（自营） | 售后政策 | 0.5426244735717773 | None | None | 0.158895 | dense_chunk | model_rerank:0.158895 |
| 4 | ab99d2ede769a8eb | 汽车用品类商品售后服务细则（自营） | 售后政策 | 0.5378562808036804 | None | None | 0.158175 | dense_chunk | model_rerank:0.158175 |
| 5 | da21c6e32d7d1e82 | 软件、办公类商品售后服务细则（自营） | 售后政策 | 0.5514745116233826 | None | None | 0.157658 | dense_chunk | model_rerank:0.157658 |

## prod_hard_005

Query：不是质量问题，只是不想要了，拆了包装还能七天退吗

期望 FAQ：京东自营商品7天无理由退货标准；7天无理由退货规则说明（自营）

### Planning

| primary_query | category | keywords | needs_business_tool |
| --- | --- | --- | --- |
| 不是质量问题 只是不想要了 拆了包装还能七天退吗 | None |  | False |

### Dense Top5

| rank | faq_id | 标题 | 分类 | dense | bm25 | fusion | final | sources | reasons |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | e8d79a22031f4fe3 | 个护化妆类商品售后服务细则（自营） | 售后政策 | 0.7148153185844421 | None | None | None | dense_chunk |  |
| 2 | c0eb214e974bbbd4 | 个护化妆类商品退换货细则（三方） | 售后政策 | 0.7133315205574036 | None | None | None | dense_chunk |  |
| 3 | f6670cf88fb87519 | 第三方商家商品售后服务总则 | 售后政策 | 0.7126790285110474 | None | None | None | dense_chunk |  |
| 4 | 6f2ede1b6bbb4769 | 礼品箱包类商品售后服务细则（自营） | 售后政策 | 0.7106662392616272 | None | None | None | dense_chunk |  |
| 5 | f6670cf88fb87519 | 第三方商家商品售后服务总则 | 售后政策 | 0.7062705159187317 | None | None | None | dense_chunk |  |

### Model Rerank Top5

| rank | faq_id | 标题 | 分类 | dense | bm25 | fusion | final | sources | reasons |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 83753c864a60f70d | 家具、厨具、家装类商品售后服务细则（自营） | 售后政策 | 0.6941644549369812 | None | None | 0.303597 | dense_chunk | model_rerank:0.303597 |
| 2 | f6670cf88fb87519 | 第三方商家商品售后服务总则 | 售后政策 | 0.7126790285110474 | None | None | 0.296042 | dense_chunk | model_rerank:0.296042 |
| 3 | 0f20fd1658f78777 | 软件、电脑办公类商品售后服务细则（三方） | 售后政策 | 0.6770117878913879 | None | None | 0.284192 | dense_chunk | model_rerank:0.284192 |
| 4 | fe8196fa4ffd3cf5 | 工业品类商品售后服务细则（自营） | 售后政策 | 0.7029979825019836 | None | None | 0.278346 | dense_chunk | model_rerank:0.278346 |
| 5 | f6670cf88fb87519 | 第三方商家商品售后服务总则 | 售后政策 | 0.7062705159187317 | None | None | 0.267954 | dense_chunk | model_rerank:0.267954 |

### Selection Top5

| rank | faq_id | 标题 | 分类 | dense | bm25 | fusion | final | sources | reasons |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 83753c864a60f70d | 家具、厨具、家装类商品售后服务细则（自营） | 售后政策 | 0.6941644549369812 | None | None | 0.303597 | dense_chunk | model_rerank:0.303597 |
| 2 | f6670cf88fb87519 | 第三方商家商品售后服务总则 | 售后政策 | 0.7126790285110474 | None | None | 0.296042 | dense_chunk | model_rerank:0.296042 |
| 3 | 0f20fd1658f78777 | 软件、电脑办公类商品售后服务细则（三方） | 售后政策 | 0.6770117878913879 | None | None | 0.284192 | dense_chunk | model_rerank:0.284192 |
| 4 | fe8196fa4ffd3cf5 | 工业品类商品售后服务细则（自营） | 售后政策 | 0.7029979825019836 | None | None | 0.278346 | dense_chunk | model_rerank:0.278346 |
| 5 | f6670cf88fb87519 | 第三方商家商品售后服务总则 | 售后政策 | 0.7062705159187317 | None | None | 0.267954 | dense_chunk | model_rerank:0.267954 |

## prod_hard_017

Query：微信不够钱，剩下的能不能白条或者银行卡补上

期望 FAQ：什么是组合支付？；支持哪些支付方式组合？

### Planning

| primary_query | category | keywords | needs_business_tool |
| --- | --- | --- | --- |
| 微信不够钱 剩下的能不能白条或者银行卡补上 | 支付发票 | 白条 | False |

### Dense Top5

| rank | faq_id | 标题 | 分类 | dense | bm25 | fusion | final | sources | reasons |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 1efc236243aef86c | 订单取消或发生退货时，如何退款及恢复额度？ | 支付发票 | 0.635429859161377 | None | None | None | dense_chunk |  |
| 2 | 31fb0f3ffe9916ef | 京东白条额度是否可以提高？ | 支付发票 | 0.6277276277542114 | None | None | None | dense_chunk |  |
| 3 | 6e6b12c752c49170 | 在线支付时提示有“超过限额”，该怎么办？ | 支付发票 | 0.6220165491104126 | None | None | None | dense_chunk |  |
| 4 | 421b3aa091e66c31 | 我的余额/白条怎么查看？ | 账户管理 | 0.6031003594398499 | None | None | None | dense_chunk |  |
| 5 | 2c0b0d7826cdbcf1 | ​白条如何还款？/如何提前还白条？ | 支付发票 | 0.5986632704734802 | None | None | None | dense_chunk |  |

### Model Rerank Top5

| rank | faq_id | 标题 | 分类 | dense | bm25 | fusion | final | sources | reasons |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 6e6b12c752c49170 | 在线支付时提示有“超过限额”，该怎么办？ | 支付发票 | 0.6220165491104126 | None | None | 0.149727 | dense_chunk | model_rerank:0.149727 |
| 2 | 7c396c8b96f9cb3f | 为什么白条无法使用？ | 支付发票 | 0.5733388662338257 | None | None | 0.148339 | dense_chunk | model_rerank:0.148339 |
| 3 | 88ee67c409b679ad | 使用白条支付，已经退货了,怎么还有白条账单？ | 支付发票 | 0.5821716785430908 | None | None | 0.148048 | dense_chunk | model_rerank:0.148048 |
| 4 | 421b3aa091e66c31 | 我的余额/白条怎么查看？ | 账户管理 | 0.6031003594398499 | None | None | 0.144141 | dense_chunk | model_rerank:0.144141 |
| 5 | 6c9dee81cdb9598c | 想要咨询白条支付等金融问题怎么办？ | 支付发票 | 0.5754424929618835 | None | None | 0.143323 | dense_chunk | model_rerank:0.143323 |

### Selection Top5

| rank | faq_id | 标题 | 分类 | dense | bm25 | fusion | final | sources | reasons |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 6e6b12c752c49170 | 在线支付时提示有“超过限额”，该怎么办？ | 支付发票 | 0.6220165491104126 | None | None | 0.149727 | dense_chunk | model_rerank:0.149727 |
| 2 | 7c396c8b96f9cb3f | 为什么白条无法使用？ | 支付发票 | 0.5733388662338257 | None | None | 0.148339 | dense_chunk | model_rerank:0.148339 |
| 3 | 88ee67c409b679ad | 使用白条支付，已经退货了,怎么还有白条账单？ | 支付发票 | 0.5821716785430908 | None | None | 0.148048 | dense_chunk | model_rerank:0.148048 |
| 4 | 421b3aa091e66c31 | 我的余额/白条怎么查看？ | 账户管理 | 0.6031003594398499 | None | None | 0.144141 | dense_chunk | model_rerank:0.144141 |
| 5 | 6c9dee81cdb9598c | 想要咨询白条支付等金融问题怎么办？ | 支付发票 | 0.5754424929618835 | None | None | 0.143323 | dense_chunk | model_rerank:0.143323 |

## prod_hard_019

Query：公司账户打钱过去买东西，京东怎么认这笔款

期望 FAQ：如何使用公司转账？；企业网银公司转账说明

### Planning

| primary_query | category | keywords | needs_business_tool |
| --- | --- | --- | --- |
| 公司账户打钱过去买东西 京东怎么认这笔款 | 账户管理 |  | False |

### Dense Top5

| rank | faq_id | 标题 | 分类 | dense | bm25 | fusion | final | sources | reasons |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | a5fdc62870dddbdb | 线下公司转账说明 | 支付发票 | 0.7125647664070129 | None | None | None | dense_chunk |  |
| 2 | 32cd198908b8f3fb | 企业网银公司转账说明 | 支付发票 | 0.7012478113174438 | None | None | None | dense_chunk |  |
| 3 | 0273ca7323fa02fb | 收到京东支付异常扣款通知怎么办？ | 支付发票 | 0.6882663369178772 | None | None | None | dense_chunk |  |
| 4 | c9004d0c2ad4a36a | “京东支付”是什么？ | 支付发票 | 0.6831655502319336 | None | None | None | dense_chunk |  |
| 5 | 4a415eb87989a787 | 西安银行企业易支付支付步骤 | 支付发票 | 0.6794992089271545 | None | None | None | dense_chunk |  |

### Model Rerank Top5

| rank | faq_id | 标题 | 分类 | dense | bm25 | fusion | final | sources | reasons |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | a5fdc62870dddbdb | 线下公司转账说明 | 支付发票 | 0.7125647664070129 | None | None | 0.370004 | dense_chunk | model_rerank:0.370004 |
| 2 | c9004d0c2ad4a36a | “京东支付”是什么？ | 支付发票 | 0.6831655502319336 | None | None | 0.198752 | dense_chunk | model_rerank:0.198752 |
| 3 | 0273ca7323fa02fb | 收到京东支付异常扣款通知怎么办？ | 支付发票 | 0.6882663369178772 | None | None | 0.19608 | dense_chunk | model_rerank:0.196080 |
| 4 | 32cd198908b8f3fb | 企业网银公司转账说明 | 支付发票 | 0.7012478113174438 | None | None | 0.195547 | dense_chunk | model_rerank:0.195547 |
| 5 | c6a437f7741fcd0c | 货到付款说明 | 支付发票 | 0.6430665254592896 | None | None | 0.187082 | dense_chunk | model_rerank:0.187082 |

### Selection Top5

| rank | faq_id | 标题 | 分类 | dense | bm25 | fusion | final | sources | reasons |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | a5fdc62870dddbdb | 线下公司转账说明 | 支付发票 | 0.7125647664070129 | None | None | 0.370004 | dense_chunk | model_rerank:0.370004 |
| 2 | c9004d0c2ad4a36a | “京东支付”是什么？ | 支付发票 | 0.6831655502319336 | None | None | 0.198752 | dense_chunk | model_rerank:0.198752 |
| 3 | 0273ca7323fa02fb | 收到京东支付异常扣款通知怎么办？ | 支付发票 | 0.6882663369178772 | None | None | 0.19608 | dense_chunk | model_rerank:0.196080 |
| 4 | 32cd198908b8f3fb | 企业网银公司转账说明 | 支付发票 | 0.7012478113174438 | None | None | 0.195547 | dense_chunk | model_rerank:0.195547 |
| 5 | c6a437f7741fcd0c | 货到付款说明 | 支付发票 | 0.6430665254592896 | None | None | 0.187082 | dense_chunk | model_rerank:0.187082 |

## prod_hard_054

Query：为什么不让我注销，是不是还有订单没处理完

期望 FAQ：京东账号不符合注销条件怎么办？

### Planning

| primary_query | category | keywords | needs_business_tool |
| --- | --- | --- | --- |
| 为什么不让我注销 是不是还有订单没处理完 | None | 订单 | True |

### Dense Top5

| rank | faq_id | 标题 | 分类 | dense | bm25 | fusion | final | sources | reasons |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | cb8eac2ff7d5ff54 | 《京东账户注销须知》 | 账户管理 | 0.6349256038665771 | None | None | None | dense_chunk |  |
| 2 | 3b4a673bbd5c6e73 | 如何注销京东账号？ | 账户管理 | 0.6277524828910828 | None | None | None | dense_chunk |  |
| 3 | a16bcb1586baf140 | 注销账户后，还有实名信息吗？ | 账户管理 | 0.6265275478363037 | None | None | None | dense_chunk |  |
| 4 | 679bb3577cfdc11c | 注册了很多京东账户，现在不需要了可以注销吗？ | 账户管理 | 0.6238104104995728 | None | None | None | dense_chunk |  |
| 5 | ddf91618c42ac0df | 京东自营-厂商直送订单的取消/拒收及运费处理标准 | 物流配送 | 0.6232208013534546 | None | None | None | dense_chunk |  |

### Model Rerank Top5

| rank | faq_id | 标题 | 分类 | dense | bm25 | fusion | final | sources | reasons |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 3b4a673bbd5c6e73 | 如何注销京东账号？ | 账户管理 | 0.5973286628723145 | None | None | 0.189911 | dense_chunk | model_rerank:0.189911 |
| 2 | 679bb3577cfdc11c | 注册了很多京东账户，现在不需要了可以注销吗？ | 账户管理 | 0.6238104104995728 | None | None | 0.187252 | dense_chunk | model_rerank:0.187252 |
| 3 | cfae9e235daaf21e | 注销账户有什么影响？ | 账户管理 | 0.6064757108688354 | None | None | 0.183868 | dense_chunk | model_rerank:0.183868 |
| 4 | 3b4a673bbd5c6e73 | 如何注销京东账号？ | 账户管理 | 0.6277524828910828 | None | None | 0.17867 | dense_chunk | model_rerank:0.178670 |
| 5 | f2ad7f5bbc9e6af0 | 京东账号不符合注销条件怎么办？ | 账户管理 | 0.6186765432357788 | None | None | 0.177799 | dense_chunk | model_rerank:0.177799 |

### Selection Top5

| rank | faq_id | 标题 | 分类 | dense | bm25 | fusion | final | sources | reasons |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 3b4a673bbd5c6e73 | 如何注销京东账号？ | 账户管理 | 0.5973286628723145 | None | None | 0.189911 | dense_chunk | model_rerank:0.189911 |
| 2 | 679bb3577cfdc11c | 注册了很多京东账户，现在不需要了可以注销吗？ | 账户管理 | 0.6238104104995728 | None | None | 0.187252 | dense_chunk | model_rerank:0.187252 |
| 3 | cfae9e235daaf21e | 注销账户有什么影响？ | 账户管理 | 0.6064757108688354 | None | None | 0.183868 | dense_chunk | model_rerank:0.183868 |
| 4 | 3b4a673bbd5c6e73 | 如何注销京东账号？ | 账户管理 | 0.6277524828910828 | None | None | 0.17867 | dense_chunk | model_rerank:0.178670 |
| 5 | f2ad7f5bbc9e6af0 | 京东账号不符合注销条件怎么办？ | 账户管理 | 0.6186765432357788 | None | None | 0.177799 | dense_chunk | model_rerank:0.177799 |

## prod_hard_058

Query：证件快过期了，实名信息要不要重新弄

期望 FAQ：身份证有效期到期怎么办？

### Planning

| primary_query | category | keywords | needs_business_tool |
| --- | --- | --- | --- |
| 证件快过期了 实名信息要不要重新弄 | 账户管理 |  | False |

### Dense Top5

| rank | faq_id | 标题 | 分类 | dense | bm25 | fusion | final | sources | reasons |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 1a6cd8465fcbffb5 | 实名认证显示不是本人的信息怎么办？ | 账户管理 | 0.6701940894126892 | None | None | None | dense_chunk |  |
| 2 | b5cc2897846bda00 | 身份证有效期到期怎么办？ | 账户管理 | 0.6619852781295776 | None | None | None | dense_chunk |  |
| 3 | fff9df16db515854 | 提示身份被占用，无法继续实名怎么办？ | 账户管理 | 0.6515390276908875 | None | None | None | dense_chunk |  |
| 4 | a6da056d6d595240 | 实名认证目前支持哪些证件？ | 账户管理 | 0.6283435821533203 | None | None | None | dense_chunk |  |
| 5 | b9635109d49f724e | 如何修改实名认证？ | 账户管理 | 0.6188247799873352 | None | None | None | dense_chunk |  |

### Model Rerank Top5

| rank | faq_id | 标题 | 分类 | dense | bm25 | fusion | final | sources | reasons |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | a6da056d6d595240 | 实名认证目前支持哪些证件？ | 账户管理 | 0.6283435821533203 | None | None | 0.177799 | dense_chunk | model_rerank:0.177799 |
| 2 | 3f9235230965dadb | 为什么我已经实名，但仍然提示我去实名？ | 账户管理 | 0.6128236651420593 | None | None | 0.174194 | dense_chunk | model_rerank:0.174194 |
| 3 | b9635109d49f724e | 如何修改实名认证？ | 账户管理 | 0.6188247799873352 | None | None | 0.165971 | dense_chunk | model_rerank:0.165971 |
| 4 | 1a6cd8465fcbffb5 | 实名认证显示不是本人的信息怎么办？ | 账户管理 | 0.6701940894126892 | None | None | 0.165044 | dense_chunk | model_rerank:0.165044 |
| 5 | b5cc2897846bda00 | 身份证有效期到期怎么办？ | 账户管理 | 0.6619852781295776 | None | None | 0.160012 | dense_chunk | model_rerank:0.160012 |

### Selection Top5

| rank | faq_id | 标题 | 分类 | dense | bm25 | fusion | final | sources | reasons |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | a6da056d6d595240 | 实名认证目前支持哪些证件？ | 账户管理 | 0.6283435821533203 | None | None | 0.177799 | dense_chunk | model_rerank:0.177799 |
| 2 | 3f9235230965dadb | 为什么我已经实名，但仍然提示我去实名？ | 账户管理 | 0.6128236651420593 | None | None | 0.174194 | dense_chunk | model_rerank:0.174194 |
| 3 | b9635109d49f724e | 如何修改实名认证？ | 账户管理 | 0.6188247799873352 | None | None | 0.165971 | dense_chunk | model_rerank:0.165971 |
| 4 | 1a6cd8465fcbffb5 | 实名认证显示不是本人的信息怎么办？ | 账户管理 | 0.6701940894126892 | None | None | 0.165044 | dense_chunk | model_rerank:0.165044 |
| 5 | b5cc2897846bda00 | 身份证有效期到期怎么办？ | 账户管理 | 0.6619852781295776 | None | None | 0.160012 | dense_chunk | model_rerank:0.160012 |
