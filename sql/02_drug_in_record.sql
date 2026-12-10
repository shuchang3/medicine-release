-- 保留原药品ID，同时允许物理删除药品而不删除流水。
CREATE TABLE IF NOT EXISTS drug_in_record (
 id INT PRIMARY KEY AUTO_INCREMENT,
 drug_id INT NULL,
 original_drug_id INT NOT NULL,
 change_num INT NOT NULL,
 remark VARCHAR(200),
 create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
 INDEX idx_drug_record_original (original_drug_id),
 CONSTRAINT fk_drug_record_drug FOREIGN KEY (drug_id) REFERENCES drug(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
