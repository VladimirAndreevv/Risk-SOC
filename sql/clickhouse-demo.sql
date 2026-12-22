-- Выполнять в clickhouse-client, не в pgAdmin.
SHOW TABLES FROM risk_dwh;
SELECT count() AS incident_count FROM risk_dwh.incident_facts FINAL;
SELECT incident_id, transaction_id, event_time, user_id, risk_score, amount, currency, reason
FROM risk_dwh.incident_facts FINAL ORDER BY event_time DESC, incident_id DESC LIMIT 15;
SELECT reason, count() AS incidents FROM risk_dwh.incident_facts FINAL
GROUP BY reason ORDER BY incidents DESC;
SELECT toStartOfMinute(event_time) AS minute, count() AS incidents
FROM risk_dwh.incident_facts FINAL WHERE event_time >= now() - INTERVAL 15 MINUTE
GROUP BY minute ORDER BY minute;
