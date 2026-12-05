USE medicalinfo;
SET NAMES utf8mb4;
START TRANSACTION;
-- =====================================================
-- 第一组：药品库存数据（共25条）
-- 包含内服、外用、注射三种类别
-- 当 stock_num < warn_num 时触发库存预警
-- =====================================================

INSERT INTO `drug`
(`drug_name`, `spec`, `stock_num`, `warn_num`, `producer`, `category`)
VALUES
('阿莫西林胶囊',       '0.25g×24粒/盒',   320, 100, '华北制药股份有限公司',       '内服'),
('布洛芬缓释胶囊',     '0.3g×20粒/盒',    180,  50, '中美天津史克制药有限公司',   '内服'),
('对乙酰氨基酚片',     '0.5g×20片/盒',     35,  60, '华中药业股份有限公司',       '内服'),
('头孢克肟分散片',     '0.1g×12片/盒',    120,  50, '广州白云山医药集团股份有限公司', '内服'),
('奥美拉唑肠溶胶囊',   '20mg×14粒/盒',    210,  80, '山东罗欣药业集团股份有限公司', '内服'),
('盐酸二甲双胍片',     '0.5g×20片/盒',    260, 100, '中美上海施贵宝制药有限公司', '内服'),
('苯磺酸氨氯地平片',   '5mg×7片/盒',       28,  50, '辉瑞制药有限公司',           '内服'),
('氯雷他定片',         '10mg×6片/盒',      95,  30, '拜耳医药保健有限公司',       '内服'),
('蒙脱石散',           '3g×10袋/盒',       18,  40, '博福-益普生（天津）制药有限公司', '内服'),
('复方甘草片',         '100片/瓶',         150,  50, '国药集团工业有限公司',       '内服'),
('连花清瘟胶囊',       '0.35g×24粒/盒',   240,  80, '石家庄以岭药业股份有限公司', '内服'),
('维生素C片',          '0.1g×100片/瓶',   350, 100, '东北制药集团股份有限公司',   '内服'),
('盐酸西替利嗪片',     '10mg×12片/盒',      0,  30, '成都利尔药业有限公司',       '内服'),
('莫匹罗星软膏',       '5g/支',           110,  30, '中美天津史克制药有限公司',   '外用'),
('红霉素软膏',         '10g/支',           160,  50, '马应龙药业集团股份有限公司', '外用'),
('复方酮康唑软膏',     '10g/支',            12,  30, '滇虹药业集团股份有限公司',   '外用'),
('炉甘石洗剂',         '100ml/瓶',          85,  30, '上海运佳黄浦制药有限公司',   '外用'),
('双氯芬酸二乙胺乳胶剂','20g/支',          72,  25, '北京诺华制药有限公司',       '外用'),
('聚维酮碘溶液',       '100ml/瓶',         25,  50, '上海运佳黄浦制药有限公司',   '外用'),
('盐酸特比萘芬乳膏',   '15g/支',           90,  30, '北京诺华制药有限公司',       '外用'),
('氯化钠注射液',       '0.9% 250ml/瓶',   580, 200, '四川科伦药业股份有限公司',   '注射'),
('葡萄糖注射液',       '5% 250ml/瓶',     420, 150, '石家庄四药有限公司',         '注射'),
('注射用头孢曲松钠',   '1.0g/支',          45,  80, '齐鲁制药有限公司',           '注射'),
('盐酸利多卡因注射液', '5ml:0.1g/支',      60,  30, '上海禾丰制药有限公司',       '注射'),
('地塞米松磷酸钠注射液','1ml:5mg/支',      10,  40, '天津金耀药业有限公司',       '注射');

-- 获取本次批量插入的首条自增主键
-- 无须清空原表，也不要求药品ID从1开始
-- 适用于普通连续自增的MySQL表

SET @first_id = LAST_INSERT_ID();
SET @step = @@auto_increment_increment;

-- =====================================================
-- 第二组：药品出入库流水（共50条）
-- 每种药品对应2条流水记录
-- 正数表示入库，负数表示出库
-- 每种药品的流水净变化量等于当前库存量
-- original_drug_id 用于兼容之前生成的历史流水保留结构
-- =====================================================

INSERT INTO `drug_in_record`
(`drug_id`, `original_drug_id`, `change_num`, `remark`)
VALUES
-- 01 阿莫西林胶囊：当前库存320
(@first_id + 0*@step, @first_id + 0*@step,  400, '采购入库'),
(@first_id + 0*@step, @first_id + 0*@step,  -80, '病人领用'),

-- 02 布洛芬缓释胶囊：当前库存180
(@first_id + 1*@step, @first_id + 1*@step,  250, '采购入库'),
(@first_id + 1*@step, @first_id + 1*@step,  -70, '病人领用'),

-- 03 对乙酰氨基酚片：库存预警
(@first_id + 2*@step, @first_id + 2*@step,  100, '采购入库'),
(@first_id + 2*@step, @first_id + 2*@step,  -65, '病人领用'),

-- 04 头孢克肟分散片
(@first_id + 3*@step, @first_id + 3*@step,  200, '采购入库'),
(@first_id + 3*@step, @first_id + 3*@step,  -80, '病人领用'),

-- 05 奥美拉唑肠溶胶囊
(@first_id + 4*@step, @first_id + 4*@step,  300, '采购入库'),
(@first_id + 4*@step, @first_id + 4*@step,  -90, '病人领用'),

-- 06 盐酸二甲双胍片
(@first_id + 5*@step, @first_id + 5*@step,  400, '采购入库'),
(@first_id + 5*@step, @first_id + 5*@step, -140, '病人领用'),

-- 07 苯磺酸氨氯地平片：库存预警
(@first_id + 6*@step, @first_id + 6*@step,  100, '采购入库'),
(@first_id + 6*@step, @first_id + 6*@step,  -72, '病人领用'),

-- 08 氯雷他定片
(@first_id + 7*@step, @first_id + 7*@step,  100, '采购入库'),
(@first_id + 7*@step, @first_id + 7*@step,   -5, '盘点调整'),

-- 09 蒙脱石散：库存预警
(@first_id + 8*@step, @first_id + 8*@step,  100, '采购入库'),
(@first_id + 8*@step, @first_id + 8*@step,  -82, '病人领用'),

-- 10 复方甘草片
(@first_id + 9*@step, @first_id + 9*@step,  200, '采购入库'),
(@first_id + 9*@step, @first_id + 9*@step,  -50, '病人领用'),

-- 11 连花清瘟胶囊
(@first_id + 10*@step, @first_id + 10*@step,  300, '采购入库'),
(@first_id + 10*@step, @first_id + 10*@step,  -60, '病人领用'),

-- 12 维生素C片
(@first_id + 11*@step, @first_id + 11*@step,  500, '采购入库'),
(@first_id + 11*@step, @first_id + 11*@step, -150, '病人领用'),

-- 13 盐酸西替利嗪片：库存耗尽
(@first_id + 12*@step, @first_id + 12*@step,   80, '采购入库'),
(@first_id + 12*@step, @first_id + 12*@step,  -80, '病人领用'),

-- 14 莫匹罗星软膏
(@first_id + 13*@step, @first_id + 13*@step,  150, '采购入库'),
(@first_id + 13*@step, @first_id + 13*@step,  -40, '病人领用'),

-- 15 红霉素软膏
(@first_id + 14*@step, @first_id + 14*@step,  200, '采购入库'),
(@first_id + 14*@step, @first_id + 14*@step,  -40, '病人领用'),

-- 16 复方酮康唑软膏：库存预警
(@first_id + 15*@step, @first_id + 15*@step,   60, '采购入库'),
(@first_id + 15*@step, @first_id + 15*@step,  -48, '病人领用'),

-- 17 炉甘石洗剂
(@first_id + 16*@step, @first_id + 16*@step,  100, '采购入库'),
(@first_id + 16*@step, @first_id + 16*@step,  -15, '病人领用'),

-- 18 双氯芬酸二乙胺乳胶剂
(@first_id + 17*@step, @first_id + 17*@step,   70, '采购入库'),
(@first_id + 17*@step, @first_id + 17*@step,    2, '盘点调整'),

-- 19 聚维酮碘溶液：库存预警
(@first_id + 18*@step, @first_id + 18*@step,  100, '采购入库'),
(@first_id + 18*@step, @first_id + 18*@step,  -75, '病人领用'),

-- 20 盐酸特比萘芬乳膏
(@first_id + 19*@step, @first_id + 19*@step,  120, '采购入库'),
(@first_id + 19*@step, @first_id + 19*@step,  -30, '病人领用'),

-- 21 氯化钠注射液
(@first_id + 20*@step, @first_id + 20*@step,  800, '采购入库'),
(@first_id + 20*@step, @first_id + 20*@step, -220, '病人领用'),

-- 22 葡萄糖注射液
(@first_id + 21*@step, @first_id + 21*@step,  600, '采购入库'),
(@first_id + 21*@step, @first_id + 21*@step, -180, '病人领用'),

-- 23 注射用头孢曲松钠：库存预警
(@first_id + 22*@step, @first_id + 22*@step,  200, '采购入库'),
(@first_id + 22*@step, @first_id + 22*@step, -155, '病人领用'),

-- 24 盐酸利多卡因注射液
(@first_id + 23*@step, @first_id + 23*@step,   65, '采购入库'),
(@first_id + 23*@step, @first_id + 23*@step,   -5, '盘点调整'),

-- 25 地塞米松磷酸钠注射液：库存预警
(@first_id + 24*@step, @first_id + 24*@step,  100, '采购入库'),
(@first_id + 24*@step, @first_id + 24*@step,  -90, '病人领用');

COMMIT;

-- =====================================================
-- 数据验证
-- 本批次：25种药品、50条流水
-- 内服13种、外用7种、注射5种
-- 正常库存17种、预警库存8种（含零库存1种）
-- 药品与厂家搭配为演示数据，非实际采购记录
-- =====================================================

-- 查看本次新增药品及预警状态
SELECT
    `id`,
    `drug_name`,
    `spec`,
    `stock_num`,
    `warn_num`,
    `producer`,
    `category`,
    CASE
        WHEN `stock_num` = 0 THEN '库存耗尽'
        WHEN `stock_num` < `warn_num` THEN '库存预警'
        ELSE '库存正常'
    END AS `库存状态`
FROM `drug`
WHERE `id` BETWEEN @first_id AND @first_id + 24*@step
ORDER BY `id`;

-- 统计各类别药品及预警数量
SELECT
    `category` AS `药品类别`,
    COUNT(*) AS `药品数量`,
    SUM(`stock_num`) AS `库存总量`,
    SUM(CASE WHEN `stock_num` < `warn_num` THEN 1 ELSE 0 END) AS `预警数量`
FROM `drug`
WHERE `id` BETWEEN @first_id AND @first_id + 24*@step
GROUP BY `category`;

-- 查看新增出入库流水
SELECT
    r.`id`,
    d.`drug_name`,
    r.`change_num`,
    CASE
        WHEN r.`change_num` > 0 THEN '入库'
        WHEN r.`change_num` < 0 THEN '出库'
        ELSE '无变化'
    END AS `变动类型`,
    r.`remark`
FROM `drug_in_record` r
INNER JOIN `drug` d ON r.`drug_id` = d.`id`
WHERE d.`id` BETWEEN @first_id AND @first_id + 24*@step
ORDER BY r.`id` DESC;

-- 校验库存数量与流水净变化量是否一致
SELECT
    d.`id`,
    d.`drug_name`,
    d.`stock_num` AS `当前库存`,
    COUNT(r.`id`) AS `流水数量`,
    COALESCE(SUM(r.`change_num`), 0) AS `流水净变化量`,
    CASE
        WHEN d.`stock_num` = COALESCE(SUM(r.`change_num`), 0)
        THEN '一致'
        ELSE '异常'
    END AS `校验结果`
FROM `drug` d
LEFT JOIN `drug_in_record` r ON d.`id` = r.`drug_id`
WHERE d.`id` BETWEEN @first_id AND @first_id + 24*@step
GROUP BY d.`id`, d.`drug_name`, d.`stock_num`
ORDER BY d.`id`;
