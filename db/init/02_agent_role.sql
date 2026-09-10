-- Rôle en lecture seule utilisé par l'outil executer_sql de l'agent IA.
-- Sur une base déjà créée : psql -U aerowise -d aerowise -f db/init/02_agent_role.sql
DO $$ BEGIN
   IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'aerowise_ro') THEN
      CREATE ROLE aerowise_ro LOGIN PASSWORD 'aerowise_ro';
   END IF;
END $$;

GRANT CONNECT ON DATABASE aerowise TO aerowise_ro;
GRANT USAGE ON SCHEMA app TO aerowise_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA app TO aerowise_ro;
ALTER DEFAULT PRIVILEGES IN SCHEMA app GRANT SELECT ON TABLES TO aerowise_ro;

-- ceinture et bretelles : lecture seule + timeout au niveau du rôle
ALTER ROLE aerowise_ro SET default_transaction_read_only = on;
ALTER ROLE aerowise_ro SET statement_timeout = '5s';
