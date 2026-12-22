-- Выполнять в базе risk_db в pgAdmin (запросы только на чтение).
SELECT current_database(), current_timestamp;
SELECT count(*) AS transactions FROM public.transactions;
SELECT count(*) AS decisions FROM public.decisions;
SELECT count(*) AS incidents FROM public.incidents;
SELECT transaction_id, event_time, user_id, amount, currency, new_device,
       velocity, scenario, published
FROM public.transactions ORDER BY transaction_id DESC LIMIT 15;
SELECT i.incident_id, i.transaction_id, i.user_id, t.amount, t.currency,
       i.risk_assessment, i.reason, i.status, i.exported, i.date_creation
FROM public.incidents i JOIN public.transactions t USING (transaction_id)
ORDER BY i.incident_id DESC LIMIT 15;
SELECT transaction_id, risk_score, rule_id, reason, decision, worker,
       round(latency_ms::numeric, 1) AS latency_ms, processed_at
FROM public.decisions ORDER BY processed_at DESC LIMIT 15;
SELECT worker, count(*) AS processed
FROM public.decisions WHERE processed_at >= now() - interval '5 minutes'
GROUP BY worker ORDER BY processed DESC;
SELECT (SELECT count(*) FROM transactions WHERE NOT published) AS not_published,
       (SELECT count(*) FROM transactions t LEFT JOIN decisions d USING(transaction_id)
         WHERE d.transaction_id IS NULL) AS pending_decisions,
       (SELECT count(*) FROM incidents WHERE NOT exported) AS pending_etl;
-- Ожидается 0 строк: уникальность инцидентов по transaction_id.
SELECT transaction_id, count(*) FROM incidents GROUP BY transaction_id HAVING count(*) > 1;
