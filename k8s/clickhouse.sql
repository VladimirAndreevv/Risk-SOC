CREATE DATABASE IF NOT EXISTS risk_dwh;
CREATE TABLE IF NOT EXISTS risk_dwh.incident_facts (incident_id UInt64, transaction_id UInt64, event_time DateTime64(3,'UTC'), user_id UInt32, rule_id UInt16, risk_score UInt8, amount Decimal(15,2), currency String, reason String) ENGINE=ReplacingMergeTree ORDER BY incident_id;
