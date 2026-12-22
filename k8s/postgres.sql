CREATE TABLE transactions(transaction_id BIGSERIAL PRIMARY KEY,event_time TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),user_id INTEGER NOT NULL,amount NUMERIC(15,2) NOT NULL,currency TEXT NOT NULL,new_device BOOLEAN NOT NULL,velocity INTEGER NOT NULL,scenario TEXT NOT NULL,published BOOLEAN NOT NULL DEFAULT false);
CREATE TABLE decisions(transaction_id BIGINT PRIMARY KEY REFERENCES transactions, risk_score INTEGER NOT NULL,reason TEXT NOT NULL,rule_id INTEGER NOT NULL,decision TEXT NOT NULL,latency_ms DOUBLE PRECISION NOT NULL,worker TEXT NOT NULL,processed_at TIMESTAMPTZ DEFAULT clock_timestamp());
CREATE TABLE incidents(incident_id BIGSERIAL PRIMARY KEY,transaction_id BIGINT UNIQUE REFERENCES transactions,risk_assessment INTEGER NOT NULL,reason TEXT NOT NULL,rule_id INTEGER NOT NULL,user_id INTEGER NOT NULL,status TEXT DEFAULT 'OPEN',date_creation TIMESTAMPTZ DEFAULT clock_timestamp(),exported BOOLEAN DEFAULT false);
CREATE INDEX ON transactions(transaction_id) WHERE NOT published;
CREATE INDEX ON decisions(processed_at);
CREATE INDEX ON incidents(incident_id) WHERE NOT exported;
