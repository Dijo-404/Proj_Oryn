DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'oryn_edge') THEN
    CREATE ROLE oryn_edge LOGIN PASSWORD 'oryn_edge_local';
  END IF;
  IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'oryn_workflow') THEN
    CREATE ROLE oryn_workflow LOGIN PASSWORD 'oryn_workflow_local';
  END IF;
  IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'oryn_generation') THEN
    CREATE ROLE oryn_generation LOGIN PASSWORD 'oryn_generation_local';
  END IF;
  IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'oryn_assembly') THEN
    CREATE ROLE oryn_assembly LOGIN PASSWORD 'oryn_assembly_local';
  END IF;
  IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'oryn_provenance') THEN
    CREATE ROLE oryn_provenance LOGIN PASSWORD 'oryn_provenance_local';
  END IF;
  IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'oryn_delivery') THEN
    CREATE ROLE oryn_delivery LOGIN PASSWORD 'oryn_delivery_local';
  END IF;
END
$$;

CREATE SCHEMA IF NOT EXISTS oryn_edge AUTHORIZATION oryn_edge;
CREATE SCHEMA IF NOT EXISTS oryn_workflow AUTHORIZATION oryn_workflow;
CREATE SCHEMA IF NOT EXISTS oryn_generation AUTHORIZATION oryn_generation;
CREATE SCHEMA IF NOT EXISTS oryn_assembly AUTHORIZATION oryn_assembly;
CREATE SCHEMA IF NOT EXISTS oryn_provenance AUTHORIZATION oryn_provenance;
CREATE SCHEMA IF NOT EXISTS oryn_delivery AUTHORIZATION oryn_delivery;

REVOKE ALL ON SCHEMA public FROM
  oryn_edge,
  oryn_workflow,
  oryn_generation,
  oryn_assembly,
  oryn_provenance,
  oryn_delivery;
GRANT CONNECT ON DATABASE oryn TO
  oryn_edge,
  oryn_workflow,
  oryn_generation,
  oryn_assembly,
  oryn_provenance,
  oryn_delivery;
GRANT USAGE, CREATE ON SCHEMA oryn_edge TO oryn_edge;
GRANT USAGE, CREATE ON SCHEMA oryn_workflow TO oryn_workflow;
GRANT USAGE, CREATE ON SCHEMA oryn_generation TO oryn_generation;
GRANT USAGE, CREATE ON SCHEMA oryn_assembly TO oryn_assembly;
GRANT USAGE, CREATE ON SCHEMA oryn_provenance TO oryn_provenance;
GRANT USAGE, CREATE ON SCHEMA oryn_delivery TO oryn_delivery;

ALTER ROLE oryn_edge IN DATABASE oryn SET search_path = oryn_edge;
ALTER ROLE oryn_workflow IN DATABASE oryn SET search_path = oryn_workflow;
ALTER ROLE oryn_generation IN DATABASE oryn SET search_path = oryn_generation;
ALTER ROLE oryn_assembly IN DATABASE oryn SET search_path = oryn_assembly;
ALTER ROLE oryn_provenance IN DATABASE oryn SET search_path = oryn_provenance;
ALTER ROLE oryn_delivery IN DATABASE oryn SET search_path = oryn_delivery;
