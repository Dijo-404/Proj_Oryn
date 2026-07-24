DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'oryn_edge') THEN
    CREATE ROLE oryn_edge LOGIN PASSWORD 'oryn_edge_local';
  END IF;
  IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'oryn_workflow') THEN
    CREATE ROLE oryn_workflow LOGIN PASSWORD 'oryn_workflow_local';
  END IF;
END
$$;

CREATE SCHEMA IF NOT EXISTS oryn_edge AUTHORIZATION oryn_edge;
CREATE SCHEMA IF NOT EXISTS oryn_workflow AUTHORIZATION oryn_workflow;

REVOKE ALL ON SCHEMA public FROM oryn_edge, oryn_workflow;
GRANT CONNECT ON DATABASE oryn TO oryn_edge, oryn_workflow;
GRANT USAGE, CREATE ON SCHEMA oryn_edge TO oryn_edge;
GRANT USAGE, CREATE ON SCHEMA oryn_workflow TO oryn_workflow;

ALTER ROLE oryn_edge IN DATABASE oryn SET search_path = oryn_edge;
ALTER ROLE oryn_workflow IN DATABASE oryn SET search_path = oryn_workflow;
